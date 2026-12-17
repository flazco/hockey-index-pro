"""Isolation spatiale 5v5 multi-saisons (6 zones de patinoire) — niveau HockeyViz."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timezone
import json
from typing import Any

import numpy as np
import polars as pl
from scipy import sparse
from sklearn.model_selection import GroupKFold

from engine.config import DATA_LAKE_DIR, SEASON_ID
from engine.models.rapm import (
    COV_NAMES,
    SCORE_DIFF_TO_COL,
    ZONE_TO_COL,
    _invert_zone,
    _solve_ridge_gram,
    compute_b2b_flags,
)

ZONES: tuple[str, ...] = (
    "crease",
    "inner_slot",
    "high_slot",
    "left_flank",
    "right_flank",
    "point",
)
SLOT_ZONE_INDICES: tuple[int, ...] = (0, 1, 2)
SPATIAL_ALPHA_GRID: tuple[float, ...] = (4.0, 10.0, 20.0, 40.0, 80.0, 140.0, 240.0, 400.0)


def classify_zone_idx(x_norm: float, y_norm: float) -> int:
    """Partition stricte de la glace offensive en 6 zones (identique au triptyque V2.2)."""
    ay = abs(y_norm)
    if x_norm >= 80.0 and ay <= 11.0:
        return 0  # crease
    if x_norm >= 69.0 and ay <= 15.0:
        return 1  # inner_slot
    if x_norm >= 54.0 and ay <= 16.0:
        return 2  # high_slot
    if x_norm >= 54.0 and y_norm > 16.0:
        return 3  # left_flank
    if x_norm >= 54.0 and y_norm < -16.0:
        return 4  # right_flank
    return 5  # point


def attach_zone_xg_to_stints_5v5(
    stints_5v5: pl.DataFrame,
    shots_5v5: pl.DataFrame,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Rattache le xG flurry par zone (6 secteurs) à chaque stint 5v5 selon (t0, t1].
    Renvoie deux matrices (n_stints, 6) : home_zone_xg et away_zone_xg.
    """
    n_stints = stints_5v5.height
    n_z = len(ZONES)
    home_z = np.zeros((n_stints, n_z), dtype=np.float64)
    away_z = np.zeros((n_stints, n_z), dtype=np.float64)

    xg_col = "xg_flurry" if "xg_flurry" in shots_5v5.columns else "xg_raw"
    shots_clean = shots_5v5.filter(
        (pl.col("is_empty_net") == False)
        & (pl.col("strength_state") == "5v5")
        & pl.col("x_norm").is_not_null()
        & pl.col("y_norm").is_not_null()
    ).sort(["game_id", "period", "period_sec", "event_id"])

    shots_by_gp: dict[tuple[int, int], list[tuple[int, bool, int, float]]] = defaultdict(list)
    for gid, per, sec, is_home, xn, yn, xg_v in shots_clean.select(
        ["game_id", "period", "period_sec", "is_home_event", "x_norm", "y_norm", xg_col]
    ).iter_rows():
        z_idx = classify_zone_idx(float(xn), float(yn))
        shots_by_gp[(int(gid), int(per))].append((int(sec), bool(is_home), z_idx, float(xg_v or 0.0)))

    stints_by_gp: dict[tuple[int, int], list[tuple[int, int, int]]] = defaultdict(list)
    for idx, (gid, per, s0, s1) in enumerate(
        stints_5v5.select(["game_id", "period", "start_sec", "end_sec"]).iter_rows()
    ):
        stints_by_gp[(int(gid), int(per))].append((int(s0), int(s1), idx))

    for key, s_list in stints_by_gp.items():
        sh_list = shots_by_gp.get(key)
        if not sh_list:
            continue
        s_list.sort(key=lambda x: (x[0], x[1]))
        sh_times = [s[0] for s in sh_list]
        n_sh = len(sh_times)
        cursor = 0
        for t0, t1, row_idx in s_list:
            # Sauter les tirs antérieurs au début du stint (pénalités intermédiaires exclues)
            while cursor < n_sh and sh_times[cursor] < t0:
                cursor += 1
            nxt = bisect_right(sh_times, t1, lo=cursor)
            for j in range(cursor, nxt):
                _sec, is_home, z_idx, xgv = sh_list[j]
                if is_home:
                    home_z[row_idx, z_idx] += xgv
                else:
                    away_z[row_idx, z_idx] += xgv
            cursor = nxt

    return home_z, away_z


def _build_spatial_design(
    stints_5v5: pl.DataFrame,
    home_z: np.ndarray,
    away_z: np.ndarray,
    b2b_flags: dict[tuple[int, str], bool],
    season_weights: dict[str, float],
) -> dict[str, Any]:
    """Construit la matrice creuse X et la cible multi-zones Y (n_obs, 6) en xG/60."""
    stint_rows = list(
        stints_5v5.select(
            [
                "game_id",
                "season",
                "duration_sec",
                "home_team",
                "away_team",
                "home_skaters",
                "away_skaters",
                "score_diff_home",
                "home_zone_start",
            ]
        ).iter_rows()
    )

    seasons_sorted = sorted({str(r[1]) for r in stint_rows})
    extra_seasons = seasons_sorted[:-1]
    season_to_cov = {s: len(COV_NAMES) + i for i, s in enumerate(extra_seasons)}
    cov_names = COV_NAMES + [f"season_{s}" for s in extra_seasons]
    n_cov = len(cov_names)

    player_toi_sec: dict[int, float] = defaultdict(float)
    raw_on_slot_def: dict[int, float] = defaultdict(float)
    team_toi_sec: dict[str, float] = defaultdict(float)
    team_slot_xga: dict[str, float] = defaultdict(float)

    for idx, r in enumerate(stint_rows):
        dur = float(r[2])
        if dur <= 0:
            continue
        h_tm, a_tm = str(r[3]), str(r[4])
        h_slot_xga = float(away_z[idx, SLOT_ZONE_INDICES].sum())
        a_slot_xga = float(home_z[idx, SLOT_ZONE_INDICES].sum())
        team_toi_sec[h_tm] += dur
        team_toi_sec[a_tm] += dur
        team_slot_xga[h_tm] += h_slot_xga
        team_slot_xga[a_tm] += a_slot_xga
        for pid in r[5]:
            ip = int(pid)
            player_toi_sec[ip] += dur
            raw_on_slot_def[ip] += h_slot_xga
        for pid in r[6]:
            ip = int(pid)
            player_toi_sec[ip] += dur
            raw_on_slot_def[ip] += a_slot_xga

    player_ids = sorted(player_toi_sec.keys())
    pid_to_idx = {pid: i for i, pid in enumerate(player_ids)}
    n_players = len(player_ids)
    n_cols = n_cov + 2 * n_players
    n_z = len(ZONES)

    row_idx: list[int] = []
    col_idx: list[int] = []
    data: list[float] = []
    obs_weights: list[float] = []
    obs_games: list[int] = []
    y_rows: list[np.ndarray] = []

    obs = 0
    for idx, r in enumerate(stint_rows):
        gid = int(r[0])
        season = str(r[1])
        dur = float(r[2])
        if dur <= 0:
            continue
        h_tm, a_tm = str(r[3]), str(r[4])
        h_sk = [pid_to_idx[int(p)] for p in r[5]]
        a_sk = [pid_to_idx[int(p)] for p in r[6]]
        sd_home = int(r[7])
        hz = str(r[8] or "F")

        hrs = dur / 3600.0
        w = hrs * season_weights.get(season, 1.0)
        h_b2b = b2b_flags.get((gid, h_tm), False)
        a_b2b = b2b_flags.get((gid, a_tm), False)
        s_col = season_to_cov.get(season)

        pair = (
            (1, h_sk, a_sk, sd_home, hz, h_b2b, a_b2b, home_z[idx] / hrs),
            (0, a_sk, h_sk, -sd_home, _invert_zone(hz), a_b2b, h_b2b, away_z[idx] / hrs),
        )
        for is_home, att_sk, def_sk, sd_att, zs_att, att_b2b, def_b2b, y_vec in pair:
            row_idx.append(obs)
            col_idx.append(0)
            data.append(1.0)
            if is_home:
                row_idx.append(obs)
                col_idx.append(1)
                data.append(1.0)
            sd_clamped = max(-3, min(3, sd_att))
            if sd_clamped in SCORE_DIFF_TO_COL:
                row_idx.append(obs)
                col_idx.append(SCORE_DIFF_TO_COL[sd_clamped])
                data.append(1.0)
            if zs_att in ZONE_TO_COL:
                row_idx.append(obs)
                col_idx.append(ZONE_TO_COL[zs_att])
                data.append(1.0)
            if att_b2b:
                row_idx.append(obs)
                col_idx.append(11)
                data.append(1.0)
            if def_b2b:
                row_idx.append(obs)
                col_idx.append(12)
                data.append(1.0)
            if s_col is not None:
                row_idx.append(obs)
                col_idx.append(s_col)
                data.append(1.0)

            for p_i in att_sk:
                row_idx.append(obs)
                col_idx.append(n_cov + p_i)
                data.append(1.0)
            for p_i in def_sk:
                row_idx.append(obs)
                col_idx.append(n_cov + n_players + p_i)
                data.append(1.0)

            obs_weights.append(w)
            obs_games.append(gid)
            y_rows.append(y_vec)
            obs += 1

    X = sparse.csr_matrix(
        (
            np.asarray(data, dtype=np.float64),
            (np.asarray(row_idx, dtype=np.int32), np.asarray(col_idx, dtype=np.int32)),
        ),
        shape=(obs, n_cols),
    )
    Y = np.vstack(y_rows) if y_rows else np.zeros((0, n_z), dtype=np.float64)
    team_slot_xga_60 = {
        tm: team_slot_xga[tm] / max(1e-6, team_toi_sec[tm] / 3600.0) for tm in team_toi_sec
    }
    return {
        "X": X,
        "Y": Y,
        "weights": np.asarray(obs_weights, dtype=np.float64),
        "games": np.asarray(obs_games, dtype=np.int64),
        "player_ids": player_ids,
        "player_toi_sec": player_toi_sec,
        "raw_on_slot_def": raw_on_slot_def,
        "team_slot_xga_60": team_slot_xga_60,
        "n_cov": n_cov,
        "n_players": n_players,
    }


def fit_spatial_isolated_from_stints(
    stints_df: pl.DataFrame,
    shots_df: pl.DataFrame,
    games_df: pl.DataFrame,
    rosters_df: pl.DataFrame,
    season_weights: dict[str, float] | None = None,
    n_splits: int = 5,
    alphas: tuple[float, ...] = SPATIAL_ALPHA_GRID,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """
    Estime l'impact spatial isolé (Off & Def) dans 6 zones de la glace par Sparse Ridge
    multi-cibles avec validation croisée GroupKFold séparée par zone.
    """
    stints_5v5 = stints_df.filter(pl.col("is_5v5") & (pl.col("duration_sec") > 0))
    if stints_5v5.height == 0:
        raise ValueError("Aucun stint 5v5 valide trouvé.")

    home_z, away_z = attach_zone_xg_to_stints_5v5(stints_5v5, shots_df)
    b2b_flags = compute_b2b_flags(games_df)
    design = _build_spatial_design(stints_5v5, home_z, away_z, b2b_flags, season_weights or {})

    X: sparse.csr_matrix = design["X"]
    Y: np.ndarray = design["Y"]
    w: np.ndarray = design["weights"]
    g: np.ndarray = design["games"]
    n_cov: int = design["n_cov"]
    n_players: int = design["n_players"]
    w_sum = float(w.sum())

    W_all = sparse.diags(w, format="csr")
    XtW_all = X.T @ W_all
    G_total = (XtW_all @ X).toarray()
    B_total = XtW_all @ Y  # shape (p, 6)

    unique_games = np.unique(g)
    k = min(n_splits, len(unique_games))
    best_alphas: dict[str, float] = {}
    cv_summary: dict[str, dict[str, Any]] = {}

    if k >= 2:
        gkf = GroupKFold(n_splits=k)
        folds: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        for _tr, va in gkf.split(X, Y[:, 0], g):
            X_va = X[va]
            w_va = w[va]
            XtW_va = X_va.T @ sparse.diags(w_va, format="csr")
            folds.append((va, (XtW_va @ X_va).toarray(), XtW_va @ Y[va]))

        cv_mse = {z: {a: 0.0 for a in alphas} for z in ZONES}
        fold_w_total = 0.0
        for va, G_va, B_va in folds:
            X_va = X[va]
            Y_va = Y[va]
            w_va = w[va]
            fold_w_total += float(w_va.sum())
            G_tr = G_total - G_va
            B_tr = B_total - B_va
            for a in alphas:
                beta_a, _ = _solve_ridge_gram(G_tr, B_tr, alpha=a, n_cov=n_cov, compute_inv=False)
                err2 = (Y_va - (X_va @ beta_a)) ** 2
                for z_idx, z_name in enumerate(ZONES):
                    cv_mse[z_name][a] += float(np.dot(w_va, err2[:, z_idx]))

        for z_idx, z_name in enumerate(ZONES):
            scores = {a: cv_mse[z_name][a] / fold_w_total for a in alphas}
            best_a = min(scores, key=scores.get)
            best_alphas[z_name] = float(best_a)
            y_mean = float(np.dot(w, Y[:, z_idx]) / w_sum)
            null_mse = float(np.dot(w, (Y[:, z_idx] - y_mean) ** 2) / w_sum)
            cv_summary[z_name] = {
                "best_alpha": float(best_a),
                "league_xg60": round(y_mean, 4),
                "cv_wmse": round(scores[best_a], 5),
                "r2_oos_pct": round(100.0 * (1.0 - scores[best_a] / null_mse), 3) if null_mse > 0 else 0.0,
            }
    else:
        for z_idx, z_name in enumerate(ZONES):
            y_mean = float(np.dot(w, Y[:, z_idx]) / max(1e-6, w_sum))
            best_alphas[z_name] = 40.0
            cv_summary[z_name] = {"best_alpha": 40.0, "league_xg60": round(y_mean, 4), "cv_wmse": None, "r2_oos_pct": None}

    # Ajustement final zone par zone avec son alpha optimal propre
    off_mat = np.zeros((n_players, len(ZONES)), dtype=np.float64)
    def_mat = np.zeros((n_players, len(ZONES)), dtype=np.float64)
    league_base = np.zeros(len(ZONES), dtype=np.float64)

    for z_idx, z_name in enumerate(ZONES):
        beta_z, _ = _solve_ridge_gram(G_total, B_total[:, z_idx], alpha=best_alphas[z_name], n_cov=n_cov, compute_inv=False)
        off_mat[:, z_idx] = beta_z[n_cov : n_cov + n_players]
        def_mat[:, z_idx] = -beta_z[n_cov + n_players :]  # > 0 : concède MOINS que la moyenne
        league_base[z_idx] = max(0.05, float(cv_summary[z_name]["league_xg60"]))

    meta_df = (
        rosters_df.sort("game_id")
        .group_by("player_id")
        .agg(
            pl.col("name").last().alias("name"),
            pl.col("team").last().alias("team"),
            pl.col("pos").last().alias("pos"),
        )
    )
    meta_map = {int(r["player_id"]): r for r in meta_df.iter_rows(named=True)}

    player_ids = design["player_ids"]
    toi_sec_map = design["player_toi_sec"]
    raw_slot_map = design["raw_on_slot_def"]
    team_slot_map = design["team_slot_xga_60"]

    rows: list[dict[str, Any]] = []
    d_raw_vs_tm: list[tuple[float, float]] = []
    d_iso_vs_tm: list[tuple[float, float]] = []

    for i, pid in enumerate(player_ids):
        m = meta_map.get(pid, {})
        tm = str(m.get("team", "UNK"))
        pos = str(m.get("pos", "C"))
        toi_min = toi_sec_map[pid] / 60.0
        slot_off = float(off_mat[i, SLOT_ZONE_INDICES].sum())
        slot_def = float(def_mat[i, SLOT_ZONE_INDICES].sum())
        raw_slot_xga60 = raw_slot_map[pid] / max(1e-6, toi_sec_map[pid] / 3600.0)

        if pos == "D" and toi_min >= 300.0 and tm in team_slot_map:
            d_raw_vs_tm.append((raw_slot_xga60, team_slot_map[tm]))
            d_iso_vs_tm.append((-slot_def, team_slot_map[tm]))

        rec: dict[str, Any] = {
            "player_id": pid,
            "name": m.get("name", f"Player {pid}"),
            "team": tm,
            "pos": pos,
            "toi_5v5_min": round(toi_min, 1),
            "slot_off_xg60": round(slot_off, 4),
            "slot_def_xg60": round(slot_def, 4),
            "slot_net_xg60": round(slot_off + slot_def, 4),
            "raw_slot_xga60": round(raw_slot_xga60, 4),
        }
        for z_idx, z_name in enumerate(ZONES):
            o_v = float(off_mat[i, z_idx])
            d_v = float(def_mat[i, z_idx])
            rec[f"off_{z_name}_xg60"] = round(o_v, 4)
            rec[f"def_{z_name}_xg60"] = round(d_v, 4)
            rec[f"off_{z_name}_pct"] = round(100.0 * o_v / league_base[z_idx], 1)
            rec[f"def_{z_name}_pct"] = round(100.0 * d_v / league_base[z_idx], 1)
        rows.append(rec)

    def _corr(pairs: list[tuple[float, float]]) -> float | None:
        if len(pairs) < 10:
            return None
        a = np.array([x[0] for x in pairs], dtype=np.float64)
        b = np.array([x[1] for x in pairs], dtype=np.float64)
        if np.std(a) < 1e-9 or np.std(b) < 1e-9:
            return None
        return round(float(np.corrcoef(a, b)[0, 1]), 3)

    out_df = pl.DataFrame(rows).sort("slot_net_xg60", descending=True)
    metrics = {
        "version": "v3.3a_spatial_isolated_6zone",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stints_5v5": int(stints_5v5.height),
        "skaters": int(n_players),
        "zones_cv": cv_summary,
        "team_bias_audit_defensemen": {
            "n_defensemen_300m": len(d_raw_vs_tm),
            "corr_raw_onice_vs_team_slot_xga": _corr(d_raw_vs_tm),
            "corr_isolated_vs_team_slot_xga": _corr(d_iso_vs_tm),
        },
    }
    return out_df, metrics


def run_spatial_isolated_pipeline(
    target_season: str = SEASON_ID,
    seasons: list[str] | None = None,
    annual_decay: float = 0.65,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Exécute l'isolation spatiale 6 zones (mono ou multi-saisons) et écrit spatial_isolated_5v5.parquet."""
    used_seasons = sorted(seasons or [target_season])
    latest_idx = len(used_seasons) - 1
    season_weights = {s: annual_decay ** (latest_idx - i) for i, s in enumerate(used_seasons)}

    stints_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "stints_xg.parquet") for s in used_seasons], how="vertical")
    shots_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "shots_xg.parquet") for s in used_seasons], how="vertical")
    games_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "games.parquet") for s in used_seasons], how="vertical")
    rosters_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "rosters.parquet") for s in used_seasons], how="vertical")

    sp_df, metrics = fit_spatial_isolated_from_stints(
        stints_df, shots_df, games_df, rosters_df, season_weights=season_weights
    )
    metrics["seasons"] = used_seasons
    metrics["season_weights"] = season_weights

    out_dir = DATA_LAKE_DIR / target_season
    sp_df.write_parquet(out_dir / "spatial_isolated_5v5.parquet", compression="zstd")
    (out_dir / "spatial_isolated_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return sp_df, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fit 6-Zone Spatial Isolated Impact (5v5 Ridge RAPM)")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--seasons", nargs="+", default=None)
    args = parser.parse_args()

    df, rep = run_spatial_isolated_pipeline(target_season=args.season, seasons=args.seasons)
    print(f"\n[Spatial Isolated 6-Zone · {args.season}] {rep['stints_5v5']} stints | {rep['skaters']} patineurs")
    for z, m in rep["zones_cv"].items():
        print(
            f"  - {z:11s} : base={m['league_xg60']:.3f} xG/60 | alpha*={m['best_alpha']:5.1f} | R² OOS={m['r2_oos_pct']}%"
        )

    tb = rep["team_bias_audit_defensemen"]
    print(
        f"\n  [Preuve anti-biais d'équipe · {tb['n_defensemen_300m']} D >= 300m] "
        f"Corr(On-Ice brut vs Équipe) = {tb['corr_raw_onice_vs_team_slot_xga']} "
        f"-> Corr(Spatial Isolé vs Équipe) = {tb['corr_isolated_vs_team_slot_xga']}"
    )

    print("\n  Top 8 Défenseurs — Suppression Isolée dans le Slot (>= 500 min) :")
    top_d = df.filter((pl.col("pos") == "D") & (pl.col("toi_5v5_min") >= 500.0)).sort("slot_def_xg60", descending=True).head(8)
    for rk, r in enumerate(top_d.iter_rows(named=True), start=1):
        print(
            f"   {rk}. {r['name']:22s} ({r['team']}) | Slot Def {r['slot_def_xg60']:+.3f} "
            f"[Crease {r['def_crease_pct']:+5.1f}% · Inner {r['def_inner_slot_pct']:+5.1f}% · High {r['def_high_slot_pct']:+5.1f}%]"
        )

    print("\n  Top 8 Attaquants — Création Isolée dans le Slot (>= 500 min) :")
    top_f = df.filter((pl.col("pos") != "D") & (pl.col("toi_5v5_min") >= 500.0)).sort("slot_off_xg60", descending=True).head(8)
    for rk, r in enumerate(top_f.iter_rows(named=True), start=1):
        print(
            f"   {rk}. {r['name']:22s} ({r['team']} {r['pos']}) | Slot Off {r['slot_off_xg60']:+.3f} "
            f"[Crease {r['off_crease_pct']:+5.1f}% · Inner {r['off_inner_slot_pct']:+5.1f}% · High {r['off_high_slot_pct']:+5.1f}%]"
        )