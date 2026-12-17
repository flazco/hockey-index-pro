"""Modèle xG V3.2 : séquentiel (t-1/t-2), vitesse angulaire gardien, pression OZ et fatigue réelle de présence."""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timezone
import json
from typing import Any

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from engine.config import DATA_LAKE_DIR, SEASON_ID

FENWICK_TYPES = ["goal", "shot-on-goal", "missed-shot"]
CORSI_TYPES = {"goal", "shot-on-goal", "missed-shot", "blocked-shot"}

SHOT_TYPE_MAP = {
    "wrist": 1,
    "snap": 2,
    "slap": 3,
    "backhand": 4,
    "tip-in": 5,
    "deflected": 6,
    "wrap-around": 7,
    "bat": 8,
    "poke": 9,
}

PREV_EVENT_MAP = {
    "faceoff": 1,
    "shot-on-goal": 2,
    "missed-shot": 3,
    "blocked-shot": 4,
    "hit": 5,
    "giveaway": 6,
    "takeaway": 7,
    "penalty": 8,
}

FEATURE_COLS = [
    # Géométrie & mécanique de tir
    "x_norm",
    "abs_y",
    "shot_distance",
    "shot_angle",
    "is_behind_net",
    "angle_per_dist",
    "in_slot",
    "shot_type_code",
    # Séquentiel t-1 (strictement causal, orienté vers le filet)
    "is_rebound_i",
    "is_rush_i",
    "is_forecheck_i",
    "prev_same_team_i",
    "prev_event_code",
    "dt_prev_clipped",
    "dist_prev_filled",
    "dx_from_prev",
    "abs_dy_prev",
    "crossed_royal_road_i",
    "speed_from_prev",
    "delta_angle_deg",
    "goalie_ang_speed",
    # Séquentiel t-2 & pression soutenue OZ
    "prev2_event_code",
    "dt_prev2_clipped",
    "dx_from_prev2",
    "play_elapsed_sec",
    "oz_shots_last_15s",
    # Fatigue réelle des unités sur la glace (shifts x stints)
    "def_shift_mean_sec",
    "def_shift_max_sec",
    "shift_fatigue_diff_sec",
    # Contexte de match
    "shooter_skaters",
    "defender_skaters",
    "man_adv",
    "score_diff_clamped",
    "is_home_i",
    "period_capped",
]

BUCKET_LGB_PARAMS: dict[str, dict[str, Any]] = {
    "5v5": {
        "n_estimators": 360,
        "learning_rate": 0.03,
        "num_leaves": 31,
        "max_depth": 6,
        "min_child_samples": 80,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 1.5,
        "reg_lambda": 8.0,
    },
    "special_teams": {
        "n_estimators": 220,
        "learning_rate": 0.03,
        "num_leaves": 20,
        "max_depth": 5,
        "min_child_samples": 60,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 2.0,
        "reg_lambda": 10.0,
    },
    "empty_net": {
        "n_estimators": 90,
        "learning_rate": 0.04,
        "num_leaves": 7,
        "max_depth": 3,
        "min_child_samples": 25,
        "subsample": 0.85,
        "subsample_freq": 1,
        "colsample_bytree": 0.85,
        "reg_alpha": 2.0,
        "reg_lambda": 10.0,
    },
}


def _map_cat_expr(col: str, mapping: dict[str, int], default: int = 0) -> pl.Expr:
    expr: pl.Expr = pl.lit(default, dtype=pl.Int32)
    c = pl.col(col).fill_null("").str.to_lowercase()
    for key, code in mapping.items():
        expr = pl.when(c == key).then(pl.lit(code, dtype=pl.Int32)).otherwise(expr)
    return expr


def _compute_oz_pressure_15s(
    game_ids: np.ndarray,
    periods: np.ndarray,
    seq_ids: np.ndarray,
    secs: np.ndarray,
    teams: np.ndarray,
    types: np.ndarray,
) -> np.ndarray:
    """Compte, en O(N), les tirs tentés (Corsi) par la même équipe dans les 15s précédentes de la séquence."""
    n = len(secs)
    out = np.zeros(n, dtype=np.int32)
    cur_key: tuple[int, int, int] = (-1, -1, -1)
    recent: list[tuple[int, str]] = []

    for i in range(n):
        key = (int(game_ids[i]), int(periods[i]), int(seq_ids[i]))
        t = int(secs[i])
        tm = str(teams[i] or "")
        tk = str(types[i] or "")
        if key != cur_key:
            cur_key = key
            recent = []
        else:
            cutoff = t - 15
            if recent and recent[0][0] < cutoff:
                recent = [x for x in recent if x[0] >= cutoff]

        if tk in CORSI_TYPES:
            out[i] = sum(1 for _rt, rtm in recent if rtm == tm)
            recent.append((t, tm))
    return out


def _compute_shift_fatigue(
    shots_df: pl.DataFrame,
    shifts_df: pl.DataFrame | None,
    stints_df: pl.DataFrame | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Calcule la fatigue r?elle (s ?coul?es) STRICTEMENT pr?-tir : stint (s0, s1] et sonde t_probe = max(s0, t-1)."""
    n = shots_df.height
    def_mean = np.full(n, 25.0, dtype=np.float32)
    def_max = np.full(n, 35.0, dtype=np.float32)
    diff_arr = np.zeros(n, dtype=np.float32)

    if shifts_df is None or stints_df is None or shifts_df.height == 0 or stints_df.height == 0:
        return def_mean, def_max, diff_arr

    needed_st = {"game_id", "period", "start_sec", "end_sec", "home_skaters", "away_skaters"}
    needed_sh = {"game_id", "period", "player_id", "start_sec", "end_sec"}
    if not needed_st.issubset(set(stints_df.columns)) or not needed_sh.issubset(set(shifts_df.columns)):
        return def_mean, def_max, diff_arr

    # 1. Indexer les stints (duration > 0) par end_sec pour respecter strictement (s0, s1]
    st_raw: dict[tuple[int, int], list[tuple[int, int, list[int], list[int]]]] = defaultdict(list)
    for gid, per, s0, s1, h_sk, a_sk in stints_df.filter(pl.col("duration_sec") > 0).select(
        ["game_id", "period", "start_sec", "end_sec", "home_skaters", "away_skaters"]
    ).iter_rows():
        if gid is None or per is None or not h_sk or not a_sk or int(s1) <= int(s0):
            continue
        st_raw[(int(gid), int(per))].append((int(s0), int(s1), [int(x) for x in h_sk], [int(x) for x in a_sk]))

    st_idx: dict[tuple[int, int], tuple[list[int], list[tuple[int, int, list[int], list[int]]]]] = {}
    for key, lst in st_raw.items():
        lst.sort(key=lambda x: (x[1], x[0]))
        st_idx[key] = ([x[1] for x in lst], lst)

    # 2. Indexer les shifts (end_sec > start_sec) par end_sec
    sh_raw: dict[tuple[int, int, int], list[tuple[int, int]]] = defaultdict(list)
    for gid, per, pid, s0, s1 in shifts_df.select(
        ["game_id", "period", "player_id", "start_sec", "end_sec"]
    ).iter_rows():
        if gid is None or per is None or pid is None or int(s1) <= int(s0):
            continue
        sh_raw[(int(gid), int(per), int(pid))].append((int(s0), int(s1)))

    sh_idx: dict[tuple[int, int, int], tuple[list[int], list[int]]] = {}
    for key, lst in sh_raw.items():
        lst.sort(key=lambda x: (x[1], x[0]))
        sh_idx[key] = ([x[0] for x in lst], [x[1] for x in lst])

    def _elapsed_before(gid: int, per: int, pid: int, t_shot: int, t_probe: int) -> float | None:
        entry = sh_idx.get((gid, per, pid))
        if entry is None:
            return None
        starts, ends = entry
        pos = bisect_left(ends, t_probe)
        if 0 <= pos < len(starts) and starts[pos] <= t_probe <= ends[pos]:
            return float(min(180, max(0, t_shot - starts[pos])))
        return None

    for i, (gid_v, per_v, t_v, is_home_v) in enumerate(
        shots_df.select(["game_id", "period", "period_sec", "is_home_event"]).iter_rows()
    ):
        gid, per, t = int(gid_v), int(per_v), int(t_v)
        st_entry = st_idx.get((gid, per))
        if st_entry is None:
            continue
        ends, lst = st_entry
        pos = bisect_left(ends, t)
        if not (0 <= pos < len(lst)):
            continue
        s0, s1, h_sk, a_sk = lst[pos]
        if not (s0 <= t <= s1):
            continue

        # Sonde strictement ant?rieure ? t (jamais dans le stint/shift post-but qui d?marre ? t)
        t_probe = max(s0, t - 1)
        att_sk, def_sk = (h_sk, a_sk) if bool(is_home_v) else (a_sk, h_sk)
        d_el = [v for p in def_sk if (v := _elapsed_before(gid, per, p, t, t_probe)) is not None]
        a_el = [v for p in att_sk if (v := _elapsed_before(gid, per, p, t, t_probe)) is not None]
        if d_el:
            dm = float(sum(d_el) / len(d_el))
            def_mean[i] = dm
            def_max[i] = float(max(d_el))
            if a_el:
                diff_arr[i] = float(np.clip(dm - (sum(a_el) / len(a_el)), -90.0, 90.0))

    return def_mean, def_max, diff_arr

def build_shot_features(
    events_df: pl.DataFrame,
    shifts_df: pl.DataFrame | None = None,
    stints_df: pl.DataFrame | None = None,
) -> pl.DataFrame:
    """
    Construit la matrice de tirs Fenwick V3.2 sans aucune fuite post-but :
      - Tri causal strict à seconde égale (les mises au jeu post-but & stoppages passent toujours APRÈS le but)
      - Cloisonnement par séquence active (aucune variable ne traverse un arrêt de jeu ou un but)
      - Mémoire t-1 / t-2 orientée dans le repère du tir + vitesse angulaire gardien + pression OZ 15s
      - Taxonomie Rebound / Rush / Forecheck / Cycle + fatigue réelle de présence
    """
    cols = set(events_df.columns)
    has_raw = "x_raw" in cols and "y_raw" in cols

    base = events_df.with_row_index("_orig_idx")
    if not has_raw:
        base = base.with_columns(
            pl.col("x_norm").alias("x_raw"),
            pl.col("y_norm").alias("y_raw"),
        )

    is_center_ice = (pl.col("x_raw").fill_null(99.0).abs() <= 2.0) & (pl.col("y_raw").fill_null(99.0).abs() <= 2.0)
    has_goal_at_sec = (pl.col("type_key") == "goal").any().over(["game_id", "period", "period_sec"])
    has_stop_at_sec = (pl.col("type_key") == "stoppage").any().over(["game_id", "period", "period_sec"])

    # Ordre causal physique à seconde égale (élimine la fuite NHL 2024-25 des faceoffs post-but)
    same_sec_rank = (
        pl.when((pl.col("type_key") == "faceoff") & (has_goal_at_sec & is_center_ice | has_stop_at_sec))
        .then(pl.lit(5, dtype=pl.Int8))
        .when(pl.col("type_key") == "stoppage")
        .then(pl.lit(4, dtype=pl.Int8))
        .when(pl.col("type_key") == "penalty")
        .then(pl.lit(3, dtype=pl.Int8))
        .when(pl.col("type_key") == "goal")
        .then(pl.lit(2, dtype=pl.Int8))
        .when(pl.col("type_key") == "faceoff")
        .then(pl.lit(0, dtype=pl.Int8))
        .otherwise(pl.lit(1, dtype=pl.Int8))
    )

    ordered = base.with_columns(same_sec_rank.alias("_sec_rank")).sort(
        ["game_id", "period", "period_sec", "_sec_rank", "_orig_idx"]
    )

    # Cloisonnement par séquence active (coupure stricte après chaque stoppage ou but)
    seq_df = ordered.with_columns(
        pl.col("type_key")
        .shift(1)
        .over(["game_id", "period"])
        .is_in(["stoppage", "goal"])
        .fill_null(False)
        .cast(pl.Int32)
        .cum_sum()
        .over(["game_id", "period"])
        .alias("_play_seq_id")
    )

    # Pression soutenue en zone offensive (Corsi même équipe dans les 15s précédentes)
    oz_press_15s = _compute_oz_pressure_15s(
        game_ids=seq_df["game_id"].to_numpy(),
        periods=seq_df["period"].to_numpy(),
        seq_ids=seq_df["_play_seq_id"].to_numpy(),
        secs=seq_df["period_sec"].to_numpy(),
        teams=seq_df["event_team"].to_numpy(),
        types=seq_df["type_key"].to_numpy(),
    )

    # Extraction causale des lags t-1 et t-2 strictement dans la même séquence active
    grp = ["game_id", "period", "_play_seq_id"]
    with_lags = seq_df.with_columns(
        pl.Series("oz_shots_last_15s", oz_press_15s),
        pl.col("period_sec").first().over(grp).alias("_seq_start_sec"),
        pl.col("type_key").shift(1).over(grp).alias("_p1_type"),
        pl.col("event_team").shift(1).over(grp).alias("_p1_team"),
        pl.col("period_sec").shift(1).over(grp).alias("_p1_sec"),
        pl.col("x_raw").shift(1).over(grp).alias("_p1_x"),
        pl.col("y_raw").shift(1).over(grp).alias("_p1_y"),
        pl.col("type_key").shift(2).over(grp).alias("_p2_type"),
        pl.col("period_sec").shift(2).over(grp).alias("_p2_sec"),
        pl.col("x_raw").shift(2).over(grp).alias("_p2_x"),
    )

    shots = with_lags.filter(
        pl.col("type_key").is_in(FENWICK_TYPES)
        & pl.col("x_norm").is_not_null()
        & pl.col("y_norm").is_not_null()
        & pl.col("shot_distance").is_not_null()
    )

    # Orientation de tous les événements précédents dans le repère offensif du tir courant (filet à +89, 0)
    shot_flip = (
        pl.when(pl.col("x_raw").is_not_null() & (pl.col("x_raw").abs() >= 1.0))
        .then(pl.when((pl.col("x_raw") * pl.col("x_norm")) >= 0.0).then(1.0).otherwise(-1.0))
        .when(pl.col("y_raw").is_not_null() & (pl.col("y_raw").abs() >= 1.0))
        .then(pl.when((pl.col("y_raw") * pl.col("y_norm")) >= 0.0).then(1.0).otherwise(-1.0))
        .otherwise(1.0)
    )

    has_p1 = pl.col("_p1_type").is_not_null()
    has_p2 = pl.col("_p2_type").is_not_null()

    p1_x_al = (pl.col("_p1_x") * shot_flip).cast(pl.Float64)
    p1_y_al = (pl.col("_p1_y") * shot_flip).cast(pl.Float64)
    p2_x_al = (pl.col("_p2_x") * shot_flip).cast(pl.Float64)

    dt1_raw = pl.when(has_p1).then((pl.col("period_sec") - pl.col("_p1_sec")).clip(0, 60)).otherwise(None)
    dt1_clip = dt1_raw.fill_null(30).clip(0, 30).cast(pl.Float64)
    dt2_clip = (
        pl.when(has_p2)
        .then((pl.col("period_sec") - pl.col("_p2_sec")).clip(0, 45))
        .otherwise(45)
        .cast(pl.Float64)
    )

    has_p1_xy = has_p1 & p1_x_al.is_not_null() & p1_y_al.is_not_null()
    dx1 = pl.when(has_p1_xy).then(pl.col("x_norm") - p1_x_al).otherwise(0.0).clip(-180.0, 180.0)
    abs_dy1 = pl.when(has_p1_xy).then((pl.col("y_norm") - p1_y_al).abs()).otherwise(0.0).clip(0.0, 85.0)
    dist1 = pl.when(has_p1_xy).then((dx1.pow(2) + abs_dy1.pow(2)).sqrt()).otherwise(0.0).clip(0.0, 220.0)
    dx2 = pl.when(has_p2 & p2_x_al.is_not_null()).then(pl.col("x_norm") - p2_x_al).otherwise(0.0).clip(-180.0, 180.0)

    p1_same_team = (has_p1 & (pl.col("_p1_team") == pl.col("event_team"))).fill_null(False)

    crossed_royal_road = (
        has_p1_xy
        & (dt1_clip <= 4.0)
        & ((pl.col("y_norm") * p1_y_al) < 0.0)
        & (abs_dy1 >= 6.0)
    ).fill_null(False)

    # Taxonomie structurelle V3.2 : Rebound > Rush > Forecheck > Cycle
    is_reb_v3 = (
        has_p1
        & p1_same_team
        & (dt1_clip <= 3.0)
        & pl.col("_p1_type").is_in(["shot-on-goal", "missed-shot", "blocked-shot"])
    ).fill_null(False)

    is_rush_v3 = (
        (~is_reb_v3)
        & (
            (has_p1_xy & (dt1_clip <= 7.0) & ((p1_x_al < 25.0) | (dx1 >= 45.0)))
            | (has_p2 & p2_x_al.is_not_null() & (dt2_clip <= 9.0) & (p2_x_al < 25.0) & (dx2 >= 55.0))
        )
    ).fill_null(False)

    is_forecheck_v3 = (
        (~is_reb_v3)
        & (~is_rush_v3)
        & has_p1_xy
        & (dt1_clip <= 5.0)
        & (p1_x_al >= 25.0)
        & (
            (pl.col("_p1_type") == "takeaway")
            | (pl.col("_p1_type") == "hit")
            | ((pl.col("_p1_type") == "giveaway") & (~p1_same_team))
        )
    ).fill_null(False)

    shooter_sk = (
        pl.when(pl.col("is_home_event"))
        .then(pl.col("home_skaters"))
        .otherwise(pl.col("away_skaters"))
        .clip(3, 6)
        .cast(pl.Int32)
    )
    defender_sk = (
        pl.when(pl.col("is_home_event"))
        .then(pl.col("away_skaters"))
        .otherwise(pl.col("home_skaters"))
        .clip(3, 6)
        .cast(pl.Int32)
    )

    xg_bucket = (
        pl.when(pl.col("is_empty_net"))
        .then(pl.lit("empty_net"))
        .when(pl.col("strength_state") == "5v5")
        .then(pl.lit("5v5"))
        .otherwise(pl.lit("special_teams"))
    )

    shots_core = shots.with_columns(
        xg_bucket.alias("xg_bucket"),
        pl.col("y_norm").abs().alias("abs_y"),
        (pl.col("x_norm") > 89.0).cast(pl.Int32).alias("is_behind_net"),
        (pl.col("shot_angle") / (pl.col("shot_distance") + 1.0)).alias("angle_per_dist"),
        ((pl.col("x_norm") >= 69.0) & (pl.col("x_norm") <= 89.0) & (pl.col("y_norm").abs() <= 15.0))
        .cast(pl.Int32)
        .alias("in_slot"),
        _map_cat_expr("shot_type", SHOT_TYPE_MAP).alias("shot_type_code"),
        is_reb_v3.alias("is_rebound"),
        is_rush_v3.alias("is_rush"),
        is_forecheck_v3.alias("is_forecheck"),
        is_reb_v3.cast(pl.Int32).alias("is_rebound_i"),
        is_rush_v3.cast(pl.Int32).alias("is_rush_i"),
        is_forecheck_v3.cast(pl.Int32).alias("is_forecheck_i"),
        p1_same_team.cast(pl.Int32).alias("prev_same_team_i"),
        _map_cat_expr("_p1_type", PREV_EVENT_MAP).alias("prev_event_code"),
        _map_cat_expr("_p2_type", PREV_EVENT_MAP).alias("prev2_event_code"),
        dt1_raw.cast(pl.Int32).alias("dt_since_prev"),
        dist1.round(2).alias("dist_from_prev"),
        dt1_clip.alias("dt_prev_clipped"),
        dt2_clip.alias("dt_prev2_clipped"),
        dist1.alias("dist_prev_filled"),
        dx1.alias("dx_from_prev"),
        dx2.alias("dx_from_prev2"),
        abs_dy1.alias("abs_dy_prev"),
        crossed_royal_road.cast(pl.Int32).alias("crossed_royal_road_i"),
        (dist1 / (dt1_clip + 1.0)).alias("speed_from_prev"),
        (pl.col("period_sec") - pl.col("_seq_start_sec")).clip(0, 180).cast(pl.Float64).alias("play_elapsed_sec"),
        p1_x_al.alias("_p1_x_al"),
        p1_y_al.alias("_p1_y_al"),
        has_p1_xy.alias("_has_p1_xy"),
        shooter_sk.alias("shooter_skaters"),
        defender_sk.alias("defender_skaters"),
        (shooter_sk - defender_sk).alias("man_adv"),
        pl.col("score_diff_for").fill_null(0).clip(-3, 3).cast(pl.Int32).alias("score_diff_clamped"),
        pl.col("is_home_event").fill_null(False).cast(pl.Int32).alias("is_home_i"),
        pl.col("period").fill_null(1).clip(1, 4).cast(pl.Int32).alias("period_capped"),
    )

    # Vitesse angulaire imposée au gardien (deg et deg/s)
    xn = shots_core["x_norm"].to_numpy().astype(np.float64)
    yn = shots_core["y_norm"].to_numpy().astype(np.float64)
    px = shots_core["_p1_x_al"].fill_null(0.0).to_numpy().astype(np.float64)
    py = shots_core["_p1_y_al"].fill_null(0.0).to_numpy().astype(np.float64)
    hp = shots_core["_has_p1_xy"].fill_null(False).to_numpy().astype(bool)
    dt_np = shots_core["dt_prev_clipped"].to_numpy().astype(np.float64)

    ang_cur = np.degrees(np.arctan2(yn, 89.0 - xn))
    ang_prev = np.degrees(np.arctan2(py, 89.0 - px))
    d_ang = np.where(hp, np.abs(ang_cur - ang_prev), 0.0)
    d_ang = np.minimum(d_ang, 360.0 - d_ang)
    d_ang = np.clip(d_ang, 0.0, 180.0)
    g_ang_spd = np.clip(d_ang / (dt_np + 0.5), 0.0, 180.0)

    # Fatigue réelle des défenseurs & attaquants sur la glace
    def_m, def_mx, sh_diff = _compute_shift_fatigue(shots_core, shifts_df, stints_df)

    drop_cols = [
        "_orig_idx", "_sec_rank", "_play_seq_id", "_seq_start_sec",
        "_p1_type", "_p1_team", "_p1_sec", "_p1_x", "_p1_y",
        "_p2_type", "_p2_sec", "_p2_x", "_p1_x_al", "_p1_y_al", "_has_p1_xy",
    ]
    return shots_core.with_columns(
        pl.Series("delta_angle_deg", np.round(d_ang, 2)),
        pl.Series("goalie_ang_speed", np.round(g_ang_spd, 2)),
        pl.Series("def_shift_mean_sec", np.round(def_m, 1)),
        pl.Series("def_shift_max_sec", np.round(def_mx, 1)),
        pl.Series("shift_fatigue_diff_sec", np.round(sh_diff, 1)),
    ).drop([c for c in drop_cols if c in shots_core.columns])


def apply_flurry_adjustment(
    game_ids: np.ndarray,
    periods: np.ndarray,
    period_secs: np.ndarray,
    teams: np.ndarray,
    is_goals: np.ndarray,
    xg_raw: np.ndarray,
    max_gap_sec: int = 3,
) -> np.ndarray:
    """Ajuste les rafales de tirs (flurry) : p_flurry(k) = p(k) * prod_{j<k}(1 - p(j)) en <= 3 s."""
    n = len(xg_raw)
    out = np.empty(n, dtype=np.float64)
    surv = 1.0

    for i in range(n):
        p = float(xg_raw[i])
        same_flurry = (
            i > 0
            and not bool(is_goals[i - 1])
            and game_ids[i] == game_ids[i - 1]
            and periods[i] == periods[i - 1]
            and teams[i] == teams[i - 1]
            and 0 <= (int(period_secs[i]) - int(period_secs[i - 1])) <= max_gap_sec
        )
        if same_flurry:
            out[i] = p * surv
            surv *= 1.0 - p
        else:
            out[i] = p
            surv = 1.0 - p
    return out


def _fit_oof_bucket(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    bucket: str,
    n_splits: int = 5,
) -> np.ndarray:
    """Prédictions 100 % hors-échantillon (GroupKFold par game_id) pour un état de jeu."""
    n = len(y)
    if n == 0:
        return np.empty(0, dtype=np.float64)

    base_rate = float(np.clip(np.mean(y), 1e-4, 1.0 - 1e-4))
    n_unique_games = len(np.unique(groups))
    k = min(n_splits, n_unique_games)
    if k < 2 or int(y.sum()) < k or int((1 - y).sum()) < k:
        return np.full(n, base_rate, dtype=np.float64)

    params = {
        "objective": "binary",
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
        **BUCKET_LGB_PARAMS[bucket],
    }

    oof = np.empty(n, dtype=np.float64)
    gkf = GroupKFold(n_splits=k)
    for tr_idx, va_idx in gkf.split(X, y, groups):
        y_tr = y[tr_idx]
        if y_tr.sum() == 0 or y_tr.sum() == len(y_tr):
            oof[va_idx] = base_rate
            continue
        model = lgb.LGBMClassifier(**params)
        model.fit(X[tr_idx], y_tr)
        oof[va_idx] = model.predict_proba(X[va_idx])[:, 1]

    return np.clip(oof, 1e-5, 0.999)


def _eval_temporal_holdout(shots_df: pl.DataFrame, target_season: str) -> dict[str, Any] | None:
    """Validation temporelle pure (train strictement sur saisons < target_season -> test sur target_season)."""
    if "season" not in shots_df.columns:
        return None
    tr_df = shots_df.filter(pl.col("season") != target_season)
    te_df = shots_df.filter((pl.col("season") == target_season) & (pl.col("is_empty_net") == False))
    if tr_df.height < 5000 or te_df.height < 1000:
        return None

    X_tr = tr_df.select(FEATURE_COLS).to_numpy().astype(np.float32)
    y_tr = tr_df["is_goal"].to_numpy().astype(np.int32)
    b_tr = tr_df["xg_bucket"].to_numpy()

    X_te = te_df.select(FEATURE_COLS).to_numpy().astype(np.float32)
    y_te = te_df["is_goal"].to_numpy().astype(np.int32)
    b_te = te_df["xg_bucket"].to_numpy()

    preds = np.zeros(len(y_te), dtype=np.float64)
    for bucket in ("5v5", "special_teams"):
        m_tr = b_tr == bucket
        m_te = b_te == bucket
        if not np.any(m_tr) or not np.any(m_te):
            continue
        params = {
            "objective": "binary",
            "random_state": 42,
            "n_jobs": -1,
            "verbose": -1,
            **BUCKET_LGB_PARAMS[bucket],
        }
        model = lgb.LGBMClassifier(**params)
        model.fit(X_tr[m_tr], y_tr[m_tr])
        preds[m_te] = np.clip(model.predict_proba(X_te[m_te])[:, 1], 1e-5, 0.999)

    return {
        "train_shots": int(tr_df.height),
        "test_shots_non_en": int(len(y_te)),
        "test_goals_non_en": int(y_te.sum()),
        "oot_auc": round(float(roc_auc_score(y_te, preds)), 4),
        "oot_log_loss": round(float(log_loss(y_te, preds)), 5),
        "oot_brier": round(float(brier_score_loss(y_te, preds)), 5),
        "oot_cal_ratio": round(float(y_te.sum() / max(1e-6, preds.sum())), 4),
    }


def score_shots_oof(shots_df: pl.DataFrame, n_splits: int = 5) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Entraîne les 3 modèles LightGBM V3.2 en GroupKFold OOF et renvoie le DataFrame scoré + métriques."""
    ordered = shots_df.sort(["game_id", "period", "period_sec", "event_id"]).with_row_index("_row_idx")
    n = ordered.height
    xg_raw = np.zeros(n, dtype=np.float64)

    X_all = ordered.select(FEATURE_COLS).to_numpy().astype(np.float32)
    y_all = ordered["is_goal"].to_numpy().astype(np.int32)
    g_all = ordered["game_id"].to_numpy()
    buckets_all = ordered["xg_bucket"].to_numpy()

    bucket_metrics: dict[str, dict[str, Any]] = {}
    for bucket in ("5v5", "special_teams", "empty_net"):
        mask = buckets_all == bucket
        if not np.any(mask):
            continue
        preds = _fit_oof_bucket(X_all[mask], y_all[mask], g_all[mask], bucket=bucket, n_splits=n_splits)
        xg_raw[mask] = preds
        yb = y_all[mask]
        has_both = len(np.unique(yb)) == 2
        bucket_metrics[bucket] = {
            "shots": int(mask.sum()),
            "goals": int(yb.sum()),
            "xg_sum": round(float(preds.sum()), 2),
            "cal_ratio": round(float(preds.sum() / yb.sum()), 4) if yb.sum() > 0 else None,
            "oof_auc": round(float(roc_auc_score(yb, preds)), 4) if has_both else None,
            "oof_brier": round(float(brier_score_loss(yb, preds)), 5),
            "oof_log_loss": round(float(log_loss(yb, preds)), 5) if has_both else None,
        }

    xg_flurry = apply_flurry_adjustment(
        game_ids=g_all,
        periods=ordered["period"].to_numpy(),
        period_secs=ordered["period_sec"].to_numpy(),
        teams=ordered["event_team"].to_numpy(),
        is_goals=y_all,
        xg_raw=xg_raw,
    )

    scored = ordered.drop("_row_idx").with_columns(
        pl.Series("xg_raw", np.round(xg_raw, 6)),
        pl.Series("xg_flurry", np.round(xg_flurry, 6)),
    )

    season_metrics: dict[str, dict[str, Any]] = {}
    if "season" in scored.columns:
        non_en = scored.filter(pl.col("is_empty_net") == False)
        for s_val in sorted(non_en["season"].unique().to_list()):
            sub = non_en.filter(pl.col("season") == s_val)
            ys = sub["is_goal"].to_numpy().astype(np.int32)
            ps = sub["xg_raw"].to_numpy().astype(np.float64)
            if len(np.unique(ys)) == 2:
                season_metrics[str(s_val)] = {
                    "shots_non_en": int(len(ys)),
                    "goals_non_en": int(ys.sum()),
                    "oof_auc_non_en": round(float(roc_auc_score(ys, ps)), 4),
                    "oof_log_loss_non_en": round(float(log_loss(ys, ps)), 5),
                    "cal_ratio": round(float(ys.sum() / max(1e-6, ps.sum())), 4),
                    "rush_pct": round(100.0 * float(sub["is_rush"].mean() or 0.0), 2),
                }

    has_both_all = len(np.unique(y_all)) == 2
    metrics = {
        "version": "v3.2_sequential_fatigue",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_features": len(FEATURE_COLS),
        "overall": {
            "shots": int(n),
            "goals": int(y_all.sum()),
            "xg_raw_sum": round(float(xg_raw.sum()), 2),
            "xg_flurry_sum": round(float(xg_flurry.sum()), 2),
            "cal_ratio_raw": round(float(xg_raw.sum() / y_all.sum()), 4) if y_all.sum() > 0 else None,
            "oof_auc": round(float(roc_auc_score(y_all, xg_raw)), 4) if has_both_all else None,
            "oof_brier": round(float(brier_score_loss(y_all, xg_raw)), 5),
            "oof_log_loss": round(float(log_loss(y_all, xg_raw)), 5) if has_both_all else None,
        },
        "buckets": bucket_metrics,
        "by_season": season_metrics,
    }
    return scored, metrics


def attach_xg_to_stints(stints_df: pl.DataFrame, shots_xg_df: pl.DataFrame) -> pl.DataFrame:
    """Rattache les tirs Fenwick et leurs xG (brut + flurry) à chaque stint selon (t0, t1]."""
    n_stints = stints_df.height
    home_ff = np.zeros(n_stints, dtype=np.int32)
    away_ff = np.zeros(n_stints, dtype=np.int32)
    home_xg_raw = np.zeros(n_stints, dtype=np.float64)
    away_xg_raw = np.zeros(n_stints, dtype=np.float64)
    home_xg = np.zeros(n_stints, dtype=np.float64)
    away_xg = np.zeros(n_stints, dtype=np.float64)

    shots_by_gp: dict[tuple[int, int], list[tuple[int, bool, float, float]]] = defaultdict(list)
    for r in shots_xg_df.sort(["game_id", "period", "period_sec", "event_id"]).iter_rows(named=True):
        shots_by_gp[(int(r["game_id"]), int(r["period"]))].append(
            (int(r["period_sec"]), bool(r["is_home_event"]), float(r["xg_raw"]), float(r["xg_flurry"]))
        )

    stints_by_gp: dict[tuple[int, int], list[tuple[int, int, int]]] = defaultdict(list)
    for idx, r in enumerate(stints_df.select(["game_id", "period", "start_sec", "end_sec"]).iter_rows()):
        stints_by_gp[(int(r[0]), int(r[1]))].append((int(r[2]), int(r[3]), idx))

    for key, s_list in stints_by_gp.items():
        sh_list = shots_by_gp.get(key)
        if not sh_list:
            continue
        s_list.sort(key=lambda x: (x[0], x[1]))
        sh_times = [s[0] for s in sh_list]
        cursor = 0
        for _t0, t1, row_idx in s_list:
            nxt = bisect_right(sh_times, t1, lo=cursor)
            for j in range(cursor, nxt):
                _sec, is_home, xr, xf = sh_list[j]
                if is_home:
                    home_ff[row_idx] += 1
                    home_xg_raw[row_idx] += xr
                    home_xg[row_idx] += xf
                else:
                    away_ff[row_idx] += 1
                    away_xg_raw[row_idx] += xr
                    away_xg[row_idx] += xf
            cursor = nxt

    return stints_df.with_columns(
        pl.Series("home_ff", home_ff),
        pl.Series("away_ff", away_ff),
        pl.Series("home_xgf_raw", np.round(home_xg_raw, 6)),
        pl.Series("away_xgf_raw", np.round(away_xg_raw, 6)),
        pl.Series("home_xgf", np.round(home_xg, 6)),
        pl.Series("away_xgf", np.round(away_xg, 6)),
    )


def run_xg_pipeline(
    target_season: str = SEASON_ID,
    train_seasons: list[str] | None = None,
    write_all_seasons: bool = False,
) -> dict[str, Any]:
    """Entraîne xG V3.2 sur 1+ saisons (avec shifts & stints), score et écrit shots_xg + stints_xg."""
    seasons = sorted(set(train_seasons or [target_season]))
    feat_parts: list[pl.DataFrame] = []
    for s in seasons:
        s_dir = DATA_LAKE_DIR / s
        ev = pl.read_parquet(s_dir / "events.parquet")
        sh = pl.read_parquet(s_dir / "shifts.parquet") if (s_dir / "shifts.parquet").exists() else None
        st = pl.read_parquet(s_dir / "stints.parquet") if (s_dir / "stints.parquet").exists() else None
        feat_parts.append(build_shot_features(ev, shifts_df=sh, stints_df=st))

    shots_feat = pl.concat(feat_parts, how="vertical")
    scored_all, metrics = score_shots_oof(shots_feat, n_splits=5)

    oot = _eval_temporal_holdout(shots_feat, target_season=target_season)
    if oot is not None:
        metrics["temporal_holdout"] = oot

    seasons_to_write = seasons if write_all_seasons else [target_season]
    for s in seasons_to_write:
        out_dir = DATA_LAKE_DIR / s
        s_shots = scored_all.filter(pl.col("season") == s)
        s_shots.write_parquet(out_dir / "shots_xg.parquet", compression="zstd")

        stints_path = out_dir / "stints.parquet"
        if stints_path.exists():
            stints_df = pl.read_parquet(stints_path)
            stints_xg = attach_xg_to_stints(stints_df, s_shots)
            stints_xg.write_parquet(out_dir / "stints_xg.parquet", compression="zstd")
            if s == target_season:
                metrics["stints_5v5_xg_total"] = round(
                    float(
                        stints_xg.filter(pl.col("is_5v5"))
                        .select((pl.col("home_xgf") + pl.col("away_xgf")).sum())
                        .item()
                    ),
                    2,
                )

    (DATA_LAKE_DIR / target_season / "xg_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train & score xG V3.2 (sequential + goalie angle speed + fatigue)")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--train-seasons", nargs="+", default=None, help="Saisons d'entraînement empilées")
    parser.add_argument("--write-all", action="store_true", help="Réécrit shots_xg + stints_xg pour toutes les saisons d'entraînement")
    args = parser.parse_args()
    report = run_xg_pipeline(target_season=args.season, train_seasons=args.train_seasons, write_all_seasons=args.write_all)

    ov = report["overall"]
    print(
        f"\n[xG V3.2 · {args.season}] {ov['shots']} Fenwick shots | {ov['goals']} goals | "
        f"AUC={ov['oof_auc']} | Brier={ov['oof_brier']} | LogLoss={ov['oof_log_loss']} | Cal={ov['cal_ratio_raw']}"
    )
    for s_key, sm in report.get("by_season", {}).items():
        print(
            f"  [Saison {s_key}] non-EN={sm['shots_non_en']:6d} | G={sm['goals_non_en']:4d} "
            f"| AUC={sm['oof_auc_non_en']:.4f} | LogLoss={sm['oof_log_loss_non_en']:.5f} "
            f"| Cal={sm['cal_ratio']:.4f} | Rush={sm['rush_pct']:.2f}%"
        )
    if "temporal_holdout" in report:
        oot = report["temporal_holdout"]
        print(
            f"  [Out-Of-Time -> {args.season}] AUC={oot['oot_auc']:.4f} | LogLoss={oot['oot_log_loss']:.5f} "
            f"| Brier={oot['oot_brier']:.5f} | Cal={oot['oot_cal_ratio']:.4f}"
        )