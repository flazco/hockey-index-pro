"""RAPM Unités Spéciales (PP 5v4/5v3/4v3 vs PK 4v5/3v5/3v4) — Sparse Ridge multi-saisons avec SE exactes."""

from __future__ import annotations

import argparse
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
    _invert_zone,
    _percentiles_against_pool,
    _solve_ridge_gram,
    compute_b2b_flags,
)

ST_ALPHA_GRID: tuple[float, ...] = (1.0, 2.0, 4.0, 8.0, 15.0, 25.0, 45.0, 80.0, 140.0)
VALID_PP_PAIRS = {(5, 4), (5, 3), (4, 3)}

ST_COV_NAMES = [
    "intercept",
    "is_home_pp",
    "sd_-2",
    "sd_-1",
    "sd_+1",
    "sd_+2",
    "zs_O",
    "zs_D",
    "zs_N",
    "is_5v3",
    "is_4v3",
    "pp_b2b",
    "pk_b2b",
]
ST_SD_TO_COL = {-2: 2, -1: 3, 1: 4, 2: 5}
ST_ZONE_TO_COL = {"O": 6, "D": 7, "N": 8}


def _extract_special_teams_rows(stints_df: pl.DataFrame) -> list[dict[str, Any]]:
    """Extrait les stints PP vs PK valides (5v4, 5v3, 4v3, hors filet désert) sous une forme orientée PP->PK."""
    cols = set(stints_df.columns)
    has_en = "is_empty_net" in cols
    has_goalies = "home_goalie" in cols and "away_goalie" in cols

    base = stints_df.filter(pl.col("duration_sec") > 0)
    if has_en:
        base = base.filter(pl.col("is_empty_net") == False)
    if has_goalies:
        base = base.filter(pl.col("home_goalie").is_not_null() & pl.col("away_goalie").is_not_null())

    req_cols = [
        "game_id",
        "season",
        "duration_sec",
        "home_team",
        "away_team",
        "home_skaters",
        "away_skaters",
        "score_diff_home",
        "home_zone_start",
        "home_xgf",
        "away_xgf",
        "home_cf",
        "away_cf",
        "home_gf",
        "away_gf",
    ]
    obs_list: list[dict[str, Any]] = []
    for r in base.select(req_cols).iter_rows():
        h_sk = [int(p) for p in (r[5] or [])]
        a_sk = [int(p) for p in (r[6] or [])]
        hn, an = len(h_sk), len(a_sk)

        if (hn, an) in VALID_PP_PAIRS:
            obs_list.append(
                {
                    "game_id": int(r[0]),
                    "season": str(r[1]),
                    "duration_sec": float(r[2]),
                    "is_home_pp": 1,
                    "pp_team": str(r[3]),
                    "pk_team": str(r[4]),
                    "pp_skaters": h_sk,
                    "pk_skaters": a_sk,
                    "pp_n": hn,
                    "pk_n": an,
                    "sd_pp": int(r[7]),
                    "zs_pp": str(r[8] or "F"),
                    "xgf": float(r[9]),
                    "cf": float(r[11]),
                    "gf": float(r[13]),
                }
            )
        elif (an, hn) in VALID_PP_PAIRS:
            obs_list.append(
                {
                    "game_id": int(r[0]),
                    "season": str(r[1]),
                    "duration_sec": float(r[2]),
                    "is_home_pp": 0,
                    "pp_team": str(r[4]),
                    "pk_team": str(r[3]),
                    "pp_skaters": a_sk,
                    "pk_skaters": h_sk,
                    "pp_n": an,
                    "pk_n": hn,
                    "sd_pp": -int(r[7]),
                    "zs_pp": _invert_zone(str(r[8] or "F")),
                    "xgf": float(r[10]),
                    "cf": float(r[12]),
                    "gf": float(r[14]),
                }
            )
    return obs_list


def _build_st_design(
    obs_list: list[dict[str, Any]],
    b2b_flags: dict[tuple[int, str], bool],
    season_weights: dict[str, float],
) -> dict[str, Any]:
    """Construit la matrice creuse X (cov + joueurs PP + joueurs PK) et Y (xG/60, CF/60, GF/60)."""
    seasons_sorted = sorted({o["season"] for o in obs_list})
    extra_seasons = seasons_sorted[:-1]
    season_to_cov = {s: len(ST_COV_NAMES) + i for i, s in enumerate(extra_seasons)}
    cov_names = ST_COV_NAMES + [f"season_{s}" for s in extra_seasons]
    n_cov = len(cov_names)

    pp_toi_sec: dict[int, float] = defaultdict(float)
    pk_toi_sec: dict[int, float] = defaultdict(float)
    for o in obs_list:
        dur = o["duration_sec"]
        for pid in o["pp_skaters"]:
            pp_toi_sec[pid] += dur
        for pid in o["pk_skaters"]:
            pk_toi_sec[pid] += dur

    pp_ids = sorted(pp_toi_sec.keys())
    pk_ids = sorted(pk_toi_sec.keys())
    pp_to_idx = {pid: i for i, pid in enumerate(pp_ids)}
    pk_to_idx = {pid: i for i, pid in enumerate(pk_ids)}
    n_pp = len(pp_ids)
    n_pk = len(pk_ids)
    n_cols = n_cov + n_pp + n_pk

    row_idx: list[int] = []
    col_idx: list[int] = []
    data: list[float] = []
    weights: list[float] = []
    games: list[int] = []
    y_xg: list[float] = []
    y_cf: list[float] = []
    y_gf: list[float] = []

    for obs_i, o in enumerate(obs_list):
        gid = o["game_id"]
        season = o["season"]
        hrs = o["duration_sec"] / 3600.0
        w = hrs * season_weights.get(season, 1.0)

        row_idx.append(obs_i)
        col_idx.append(0)
        data.append(1.0)
        if o["is_home_pp"]:
            row_idx.append(obs_i)
            col_idx.append(1)
            data.append(1.0)

        sd_c = max(-2, min(2, o["sd_pp"]))
        if sd_c in ST_SD_TO_COL:
            row_idx.append(obs_i)
            col_idx.append(ST_SD_TO_COL[sd_c])
            data.append(1.0)

        if o["zs_pp"] in ST_ZONE_TO_COL:
            row_idx.append(obs_i)
            col_idx.append(ST_ZONE_TO_COL[o["zs_pp"]])
            data.append(1.0)

        if (o["pp_n"], o["pk_n"]) == (5, 3):
            row_idx.append(obs_i)
            col_idx.append(9)
            data.append(1.0)
        elif (o["pp_n"], o["pk_n"]) == (4, 3):
            row_idx.append(obs_i)
            col_idx.append(10)
            data.append(1.0)

        if b2b_flags.get((gid, o["pp_team"]), False):
            row_idx.append(obs_i)
            col_idx.append(11)
            data.append(1.0)
        if b2b_flags.get((gid, o["pk_team"]), False):
            row_idx.append(obs_i)
            col_idx.append(12)
            data.append(1.0)

        s_col = season_to_cov.get(season)
        if s_col is not None:
            row_idx.append(obs_i)
            col_idx.append(s_col)
            data.append(1.0)

        for pid in o["pp_skaters"]:
            row_idx.append(obs_i)
            col_idx.append(n_cov + pp_to_idx[pid])
            data.append(1.0)
        for pid in o["pk_skaters"]:
            row_idx.append(obs_i)
            col_idx.append(n_cov + n_pp + pk_to_idx[pid])
            data.append(1.0)

        weights.append(w)
        games.append(gid)
        y_xg.append(o["xgf"] / hrs)
        y_cf.append(o["cf"] / hrs)
        y_gf.append(o["gf"] / hrs)

    X = sparse.csr_matrix(
        (np.asarray(data, dtype=np.float64), (np.asarray(row_idx, dtype=np.int32), np.asarray(col_idx, dtype=np.int32))),
        shape=(len(obs_list), n_cols),
    )
    Y = np.column_stack([y_xg, y_cf, y_gf]).astype(np.float64)
    return {
        "X": X,
        "Y": Y,
        "weights": np.asarray(weights, dtype=np.float64),
        "games": np.asarray(games, dtype=np.int64),
        "pp_ids": pp_ids,
        "pk_ids": pk_ids,
        "pp_toi_sec": pp_toi_sec,
        "pk_toi_sec": pk_toi_sec,
        "cov_names": cov_names,
        "n_cov": n_cov,
        "n_pp": n_pp,
        "n_pk": n_pk,
    }


def fit_special_teams_rapm(
    stints_df: pl.DataFrame,
    games_df: pl.DataFrame,
    rosters_df: pl.DataFrame,
    season_weights: dict[str, float] | None = None,
    n_splits: int = 5,
    alphas: tuple[float, ...] = ST_ALPHA_GRID,
    min_toi_pct_min: float = 30.0,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Estime le RAPM Unités Spéciales (PP Off & PK Def) par Sparse Ridge avec CV GroupKFold et SE exactes."""
    obs_list = _extract_special_teams_rows(stints_df)
    if not obs_list:
        raise ValueError("Aucun stint PP/PK valide (5v4/5v3/4v3) trouvé dans stints_xg.parquet")

    b2b_flags = compute_b2b_flags(games_df)
    design = _build_st_design(obs_list, b2b_flags, season_weights or {})

    X: sparse.csr_matrix = design["X"]
    Y: np.ndarray = design["Y"]
    w: np.ndarray = design["weights"]
    g: np.ndarray = design["games"]
    n_cov: int = design["n_cov"]
    n_pp: int = design["n_pp"]
    n_pk: int = design["n_pk"]
    cov_names: list[str] = design["cov_names"]

    n_obs = X.shape[0]
    w_sum = float(w.sum())

    W_all = sparse.diags(w, format="csr")
    XtW_all = X.T @ W_all
    G_total = (XtW_all @ X).toarray()
    B_total = XtW_all @ Y

    unique_games = np.unique(g)
    k = min(n_splits, len(unique_games))
    metric_keys = ("xg", "cf", "gf")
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

        cv_mse = {m: {a: 0.0 for a in alphas} for m in metric_keys}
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
                for m_idx, m_key in enumerate(metric_keys):
                    cv_mse[m_key][a] += float(np.dot(w_va, err2[:, m_idx]))

        for m_idx, m_key in enumerate(metric_keys):
            scores = {a: cv_mse[m_key][a] / fold_w_total for a in alphas}
            best_a = min(scores, key=scores.get)
            best_alphas[m_key] = float(best_a)
            y_mean = float(np.dot(w, Y[:, m_idx]) / w_sum)
            null_mse = float(np.dot(w, (Y[:, m_idx] - y_mean) ** 2) / w_sum)
            cv_summary[m_key] = {
                "best_alpha": float(best_a),
                "league_base_60": round(y_mean, 3),
                "cv_wmse": round(scores[best_a], 4),
                "null_wmse": round(null_mse, 4),
                "r2_oos_pct": round(100.0 * (1.0 - scores[best_a] / null_mse), 3) if null_mse > 0 else 0.0,
            }
    else:
        for m_idx, m_key in enumerate(metric_keys):
            y_mean = float(np.dot(w, Y[:, m_idx]) / max(1e-6, w_sum))
            best_alphas[m_key] = 15.0
            cv_summary[m_key] = {"best_alpha": 15.0, "league_base_60": round(y_mean, 3), "cv_wmse": None, "r2_oos_pct": None}

    betas: dict[str, np.ndarray] = {}
    cov_effects: dict[str, dict[str, float]] = {}
    pp_xg_se = np.zeros(n_pp, dtype=np.float64)
    pk_xg_se = np.zeros(n_pk, dtype=np.float64)

    for m_idx, m_key in enumerate(metric_keys):
        want_inv = m_key == "xg"
        beta_m, inv_mat = _solve_ridge_gram(
            G_total, B_total[:, m_idx], alpha=best_alphas[m_key], n_cov=n_cov, compute_inv=want_inv
        )
        betas[m_key] = beta_m
        cov_effects[m_key] = {cov_names[i]: round(float(beta_m[i]), 4) for i in range(n_cov)}

        if want_inv and inv_mat is not None:
            resid = Y[:, m_idx] - (X @ beta_m)
            sigma2 = float(np.dot(w, resid**2) / max(1, n_obs))
            for i in range(n_pp):
                c_i = n_cov + i
                pp_xg_se[i] = float(np.sqrt(max(1e-9, sigma2 * float(inv_mat[c_i, c_i]))))
            for j in range(n_pk):
                c_j = n_cov + n_pp + j
                pk_xg_se[j] = float(np.sqrt(max(1e-9, sigma2 * float(inv_mat[c_j, c_j]))))

    pp_ids: list[int] = design["pp_ids"]
    pk_ids: list[int] = design["pk_ids"]
    pp_toi_min = np.array([design["pp_toi_sec"][pid] / 60.0 for pid in pp_ids], dtype=np.float64)
    pk_toi_min = np.array([design["pk_toi_sec"][pid] / 60.0 for pid in pk_ids], dtype=np.float64)

    pp_xg_off = betas["xg"][n_cov : n_cov + n_pp]
    pk_xg_def = -betas["xg"][n_cov + n_pp :]  # > 0 : concède MOINS en PK que la moyenne
    pp_cf_off = betas["cf"][n_cov : n_cov + n_pp]
    pk_cf_def = -betas["cf"][n_cov + n_pp :]
    pp_gf_off = betas["gf"][n_cov : n_cov + n_pp]
    pk_gf_def = -betas["gf"][n_cov + n_pp :]

    pp_pct = _percentiles_against_pool(pp_xg_off, pp_toi_min >= min_toi_pct_min)
    pk_pct = _percentiles_against_pool(pk_xg_def, pk_toi_min >= min_toi_pct_min)

    pp_map = {
        pid: {
            "pp_toi_min": round(float(pp_toi_min[i]), 1),
            "pp_xg_off_60": round(float(pp_xg_off[i]), 4),
            "pp_xg_se": round(float(pp_xg_se[i]), 4),
            "pp_xg_pct": int(pp_pct[i]),
            "pp_cf_off_60": round(float(pp_cf_off[i]), 3),
            "pp_gf_off_60": round(float(pp_gf_off[i]), 4),
        }
        for i, pid in enumerate(pp_ids)
    }
    pk_map = {
        pid: {
            "pk_toi_min": round(float(pk_toi_min[j]), 1),
            "pk_xg_def_60": round(float(pk_xg_def[j]), 4),
            "pk_xg_se": round(float(pk_xg_se[j]), 4),
            "pk_xg_pct": int(pk_pct[j]),
            "pk_cf_def_60": round(float(pk_cf_def[j]), 3),
            "pk_gf_def_60": round(float(pk_gf_def[j]), 4),
        }
        for j, pid in enumerate(pk_ids)
    }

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

    all_pids = sorted(set(pp_ids) | set(pk_ids))
    rows: list[dict[str, Any]] = []
    for pid in all_pids:
        m = meta_map.get(pid, {})
        pp = pp_map.get(pid, {})
        pk = pk_map.get(pid, {})
        rows.append(
            {
                "player_id": pid,
                "name": m.get("name", f"Player {pid}"),
                "team": m.get("team", "UNK"),
                "pos": m.get("pos", "C"),
                "pp_toi_min": float(pp.get("pp_toi_min", 0.0)),
                "pp_xg_off_60": float(pp.get("pp_xg_off_60", 0.0)),
                "pp_xg_se": pp.get("pp_xg_se"),
                "pp_xg_pct": int(pp.get("pp_xg_pct", 50)),
                "pp_cf_off_60": float(pp.get("pp_cf_off_60", 0.0)),
                "pp_gf_off_60": float(pp.get("pp_gf_off_60", 0.0)),
                "pk_toi_min": float(pk.get("pk_toi_min", 0.0)),
                "pk_xg_def_60": float(pk.get("pk_xg_def_60", 0.0)),
                "pk_xg_se": pk.get("pk_xg_se"),
                "pk_xg_pct": int(pk.get("pk_xg_pct", 50)),
                "pk_cf_def_60": float(pk.get("pk_cf_def_60", 0.0)),
                "pk_gf_def_60": float(pk.get("pk_gf_def_60", 0.0)),
            }
        )

    out_df = pl.DataFrame(rows, infer_schema_length=None).sort("pp_xg_off_60", descending=True)
    metrics = {
        "version": "v3.3b_rapm_special_teams",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stints_special_teams": int(len(obs_list)),
        "pp_skaters": int(n_pp),
        "pk_skaters": int(n_pk),
        "qualified_pp": int(np.sum(pp_toi_min >= min_toi_pct_min)),
        "qualified_pk": int(np.sum(pk_toi_min >= min_toi_pct_min)),
        "pp_median_se": round(float(np.median(pp_xg_se[pp_toi_min >= min_toi_pct_min])), 4)
        if np.any(pp_toi_min >= min_toi_pct_min)
        else None,
        "pk_median_se": round(float(np.median(pk_xg_se[pk_toi_min >= min_toi_pct_min])), 4)
        if np.any(pk_toi_min >= min_toi_pct_min)
        else None,
        "cv": cv_summary,
        "covariates": cov_effects,
    }
    return out_df, metrics


def run_special_teams_rapm_pipeline(
    target_season: str = SEASON_ID,
    seasons: list[str] | None = None,
    annual_decay: float = 0.65,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Exécute le RAPM Unités Spéciales multi-saisons et écrit rapm_special_teams.parquet."""
    used_seasons = sorted(seasons or [target_season])
    latest_idx = len(used_seasons) - 1
    season_weights = {s: annual_decay ** (latest_idx - i) for i, s in enumerate(used_seasons)}

    stints_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "stints_xg.parquet") for s in used_seasons], how="vertical")
    games_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "games.parquet") for s in used_seasons], how="vertical")
    rosters_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "rosters.parquet") for s in used_seasons], how="vertical")

    st_df, metrics = fit_special_teams_rapm(stints_df, games_df, rosters_df, season_weights=season_weights)
    metrics["seasons"] = used_seasons
    metrics["season_weights"] = season_weights

    out_dir = DATA_LAKE_DIR / target_season
    st_df.write_parquet(out_dir / "rapm_special_teams.parquet", compression="zstd")
    (out_dir / "rapm_special_teams_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return st_df, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fit Special Teams (PP/PK) Sparse Ridge RAPM")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--seasons", nargs="+", default=None)
    args = parser.parse_args()

    df, rep = run_special_teams_rapm_pipeline(target_season=args.season, seasons=args.seasons)
    print(
        f"\n[Special Teams RAPM · {args.season}] {rep['stints_special_teams']} stints | "
        f"PP={rep['pp_skaters']} ({rep['qualified_pp']} >=30m, MedSE={rep['pp_median_se']}) | "
        f"PK={rep['pk_skaters']} ({rep['qualified_pk']} >=30m, MedSE={rep['pk_median_se']})"
    )
    for m, s in rep["cv"].items():
        print(
            f"  - {m.upper():3s} : base={s['league_base_60']} /60 | alpha*={s['best_alpha']:5.1f} | R² OOS={s['r2_oos_pct']}%"
        )

    print("\n  Top 8 Power Play RAPM (>= 150 min PP) :")
    top_pp = df.filter(pl.col("pp_toi_min") >= 150.0).sort("pp_xg_off_60", descending=True).head(8)
    for rk, r in enumerate(top_pp.iter_rows(named=True), start=1):
        print(
            f"   {rk}. {r['name']:22s} ({r['team']} {r['pos']:2s}) | {r['pp_toi_min']:5.1f}m PP | "
            f"PP xG/60 {r['pp_xg_off_60']:+.3f} (+/-{r['pp_xg_se']:.3f}) | CF {r['pp_cf_off_60']:+.1f}"
        )

    print("\n  Top 8 Penalty Kill RAPM (>= 150 min PK) :")
    top_pk = df.filter(pl.col("pk_toi_min") >= 150.0).sort("pk_xg_def_60", descending=True).head(8)
    for rk, r in enumerate(top_pk.iter_rows(named=True), start=1):
        print(
            f"   {rk}. {r['name']:22s} ({r['team']} {r['pos']:2s}) | {r['pk_toi_min']:5.1f}m PK | "
            f"PK xGA Saved/60 {r['pk_xg_def_60']:+.3f} (+/-{r['pk_xg_se']:.3f}) | CA {r['pk_cf_def_60']:+.1f}"
        )