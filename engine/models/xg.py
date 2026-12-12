from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from engine.config import DATA_LAKE_DIR, SEASON_ID

FENWICK_TYPES = ["goal", "shot-on-goal", "missed-shot"]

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
    "x_norm",
    "abs_y",
    "shot_distance",
    "shot_angle",
    "is_behind_net",
    "angle_per_dist",
    "in_slot",
    "shot_type_code",
    "is_rebound_i",
    "is_rush_i",
    "prev_same_team_i",
    "prev_event_code",
    "dt_prev_clipped",
    "dist_prev_filled",
    "abs_dy_prev",
    "crossed_royal_road_i",
    "speed_from_prev",
    "shooter_skaters",
    "defender_skaters",
    "man_adv",
    "score_diff_clamped",
    "is_home_i",
    "period_capped",
]

BUCKET_LGB_PARAMS: dict[str, dict[str, Any]] = {
    "5v5": {
        "n_estimators": 240,
        "learning_rate": 0.03,
        "num_leaves": 23,
        "max_depth": 5,
        "min_child_samples": 60,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 1.0,
        "reg_lambda": 6.0,
    },
    "special_teams": {
        "n_estimators": 160,
        "learning_rate": 0.03,
        "num_leaves": 15,
        "max_depth": 4,
        "min_child_samples": 45,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 1.5,
        "reg_lambda": 8.0,
    },
    "empty_net": {
        "n_estimators": 80,
        "learning_rate": 0.04,
        "num_leaves": 7,
        "max_depth": 3,
        "min_child_samples": 20,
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


def build_shot_features(events_df: pl.DataFrame) -> pl.DataFrame:
    """
    Construit la matrice de tirs non bloqués (Fenwick) et les variables séquentielles
    pré-tir (déplacement East-West, Royal Road, vitesse de transition, état de jeu).
    """
    ordered = events_df.sort(["game_id", "period", "period_sec", "event_id"])

    # Contexte de l'événement immédiatement précédent dans la même période (avant filtrage)
    with_prev = ordered.with_columns(
        pl.col("type_key").shift(1).over(["game_id", "period"]).alias("_prev_type_raw"),
        pl.col("y_raw").shift(1).over(["game_id", "period"]).alias("_prev_y_raw"),
        pl.col("period_sec").shift(1).over(["game_id", "period"]).alias("_prev_sec_raw"),
    )

    shots = with_prev.filter(
        pl.col("type_key").is_in(FENWICK_TYPES)
        & pl.col("x_norm").is_not_null()
        & pl.col("y_norm").is_not_null()
        & pl.col("shot_distance").is_not_null()
    )

    valid_prev = pl.col("_prev_type_raw").is_not_null() & (pl.col("_prev_type_raw") != "stoppage")
    dt_clean = pl.col("dt_since_prev").fill_null(30).clip(0, 30).cast(pl.Float64)
    dist_clean = pl.col("dist_from_prev").fill_null(0.0).clip(0.0, 220.0).cast(pl.Float64)

    abs_dy_prev = (
        pl.when(valid_prev & pl.col("_prev_y_raw").is_not_null() & pl.col("y_raw").is_not_null())
        .then((pl.col("y_raw") - pl.col("_prev_y_raw")).abs())
        .otherwise(0.0)
        .clip(0.0, 85.0)
    )
    crossed_royal_road = (
        valid_prev
        & (dt_clean <= 4.0)
        & pl.col("_prev_y_raw").is_not_null()
        & pl.col("y_raw").is_not_null()
        & ((pl.col("y_raw") * pl.col("_prev_y_raw")) < 0.0)
        & (abs_dy_prev >= 6.0)
    )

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

    return shots.with_columns(
        xg_bucket.alias("xg_bucket"),
        pl.col("y_norm").abs().alias("abs_y"),
        (pl.col("x_norm") > 89.0).cast(pl.Int32).alias("is_behind_net"),
        (pl.col("shot_angle") / (pl.col("shot_distance") + 1.0)).alias("angle_per_dist"),
        ((pl.col("x_norm") >= 69.0) & (pl.col("x_norm") <= 89.0) & (pl.col("y_norm").abs() <= 15.0))
        .cast(pl.Int32)
        .alias("in_slot"),
        _map_cat_expr("shot_type", SHOT_TYPE_MAP).alias("shot_type_code"),
        pl.col("is_rebound").fill_null(False).cast(pl.Int32).alias("is_rebound_i"),
        pl.col("is_rush").fill_null(False).cast(pl.Int32).alias("is_rush_i"),
        pl.col("prev_same_team").fill_null(False).cast(pl.Int32).alias("prev_same_team_i"),
        _map_cat_expr("prev_event_type", PREV_EVENT_MAP).alias("prev_event_code"),
        dt_clean.alias("dt_prev_clipped"),
        dist_clean.alias("dist_prev_filled"),
        abs_dy_prev.alias("abs_dy_prev"),
        crossed_royal_road.fill_null(False).cast(pl.Int32).alias("crossed_royal_road_i"),
        (dist_clean / (dt_clean + 1.0)).alias("speed_from_prev"),
        shooter_sk.alias("shooter_skaters"),
        defender_sk.alias("defender_skaters"),
        (shooter_sk - defender_sk).alias("man_adv"),
        pl.col("score_diff_for").fill_null(0).clip(-3, 3).cast(pl.Int32).alias("score_diff_clamped"),
        pl.col("is_home_event").fill_null(False).cast(pl.Int32).alias("is_home_i"),
        pl.col("period").fill_null(1).clip(1, 4).cast(pl.Int32).alias("period_capped"),
    ).drop(["_prev_type_raw", "_prev_y_raw", "_prev_sec_raw"])


def apply_flurry_adjustment(
    game_ids: np.ndarray,
    periods: np.ndarray,
    period_secs: np.ndarray,
    teams: np.ndarray,
    is_goals: np.ndarray,
    xg_raw: np.ndarray,
    max_gap_sec: int = 3,
) -> np.ndarray:
    """
    Ajuste les rafales de tirs (flurry) : p_flurry(k) = p(k) * prod_{j<k}(1 - p(j))
    pour des tirs consécutifs de la même équipe en <= 3 s (sans but intermédiaire).
    """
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


def score_shots_oof(shots_df: pl.DataFrame, n_splits: int = 5) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Entraîne les 3 modèles LightGBM en GroupKFold OOF et renvoie le DataFrame scoré + métriques."""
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

    has_both_all = len(np.unique(y_all)) == 2
    metrics = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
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
    }
    return scored, metrics


def attach_xg_to_stints(stints_df: pl.DataFrame, shots_xg_df: pl.DataFrame) -> pl.DataFrame:
    """
    Rattache les tirs non bloqués (Fenwick) et leurs xG (brut + flurry) à chaque stint
    selon la même règle temporelle (t0, t1] que le constructeur de stints.
    """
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


def run_xg_pipeline(target_season: str = SEASON_ID, train_seasons: list[str] | None = None) -> dict[str, Any]:
    """Entraîne xG v2 sur 1 ou plusieurs saisons, score et enrichit stints_xg.parquet."""
    seasons = train_seasons or [target_season]
    dfs = [pl.read_parquet(DATA_LAKE_DIR / s / "events.parquet") for s in seasons]
    all_events = pl.concat(dfs, how="vertical")

    shots_feat = build_shot_features(all_events)
    scored_all, metrics = score_shots_oof(shots_feat, n_splits=5)

    out_dir = DATA_LAKE_DIR / target_season
    target_shots = scored_all.filter(pl.col("season") == target_season)
    target_shots.write_parquet(out_dir / "shots_xg.parquet", compression="zstd")

    stints_path = out_dir / "stints.parquet"
    if stints_path.exists():
        stints_df = pl.read_parquet(stints_path)
        stints_xg = attach_xg_to_stints(stints_df, target_shots)
        stints_xg.write_parquet(out_dir / "stints_xg.parquet", compression="zstd")
        metrics["stints_5v5_xg_total"] = round(
            float(
                stints_xg.filter(pl.col("is_5v5"))
                .select((pl.col("home_xgf") + pl.col("away_xgf")).sum())
                .item()
            ),
            2,
        )

    (out_dir / "xg_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train & score xG v2 (LightGBM multi-state + flurry)")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument(
        "--train-seasons",
        nargs="+",
        default=None,
        help="Saisons d'entraînement (par défaut la saison cible)",
    )
    args = parser.parse_args()
    report = run_xg_pipeline(target_season=args.season, train_seasons=args.train_seasons)

    ov = report["overall"]
    print(
        f"\n[xG v2 — {args.season}] {ov['shots']} Fenwick shots | {ov['goals']} goals | "
        f"AUC={ov['oof_auc']} | Brier={ov['oof_brier']} | LogLoss={ov['oof_log_loss']} | Cal={ov['cal_ratio_raw']}"
    )
    for b, m in report["buckets"].items():
        print(
            f"  - {b:13s}: {m['shots']:6d} shots | {m['goals']:4d} G | "
            f"xG={m['xg_sum']:7.1f} (cal={m['cal_ratio']}) | AUC={m['oof_auc']} | Brier={m['oof_brier']}"
        )
    if "stints_5v5_xg_total" in report:
        print(f"  -> stints_xg.parquet généré | Total 5v5 xG (flurry) = {report['stints_5v5_xg_total']}")