from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

import numpy as np
import polars as pl
from scipy import sparse
from scipy.linalg import cho_factor, cho_solve
from sklearn.model_selection import GroupKFold

from engine.config import DATA_LAKE_DIR, SEASON_ID

ALPHA_GRID = (2.0, 4.0, 8.0, 14.0, 22.0, 35.0, 55.0, 85.0, 130.0, 200.0, 320.0)
COVARIATE_PENALTY = 1e-3
INTERCEPT_PENALTY = 1e-6

# Covariables de contexte (perspective de l'équipe attaquante)
COV_NAMES = [
    "intercept",
    "is_home_att",
    "sd_-3",
    "sd_-2",
    "sd_-1",
    "sd_+1",
    "sd_+2",
    "sd_+3",
    "zs_O",
    "zs_D",
    "zs_N",
    "att_b2b",
    "def_b2b",
]
SCORE_DIFF_TO_COL = {-3: 2, -2: 3, -1: 4, 1: 5, 2: 6, 3: 7}
ZONE_TO_COL = {"O": 8, "D": 9, "N": 10}


def _invert_zone(zone: str | None) -> str:
    if zone == "O":
        return "D"
    if zone == "D":
        return "O"
    if zone == "N":
        return "N"
    return "F"


def compute_b2b_flags(games_df: pl.DataFrame) -> dict[tuple[int, str], bool]:
    """Identifie les équipes jouant un deuxième match en deux jours (Back-to-Back)."""
    team_games: dict[str, list[tuple[date, int]]] = defaultdict(list)
    for r in games_df.select(["game_id", "game_date", "home_team", "away_team"]).iter_rows():
        gid, gdate_str, h_tm, a_tm = int(r[0]), str(r[1]), str(r[2]), str(r[3])
        try:
            gd = date.fromisoformat(gdate_str[:10])
        except ValueError:
            continue
        team_games[h_tm].append((gd, gid))
        team_games[a_tm].append((gd, gid))

    flags: dict[tuple[int, str], bool] = {}
    for tm, entries in team_games.items():
        entries.sort(key=lambda x: (x[0], x[1]))
        prev_d: date | None = None
        for gd, gid in entries:
            flags[(gid, tm)] = prev_d is not None and (gd - prev_d).days == 1
            prev_d = gd
    return flags


def _build_design_matrix(
    stints_5v5: pl.DataFrame,
    b2b_flags: dict[tuple[int, str], bool],
    season_weights: dict[str, float],
) -> dict[str, Any]:
    """
    Construit la matrice creuse (2 observations par stint 5v5 : Home Off vs Away Def, puis Away Off vs Home Def).
    """
    rows_raw = stints_5v5.select(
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
            "home_xgf",
            "away_xgf",
            "home_cf",
            "away_cf",
            "home_gf",
            "away_gf",
        ]
    ).iter_rows()

    stint_list = list(rows_raw)
    seasons_sorted = sorted({str(r[1]) for r in stint_list})
    extra_seasons = seasons_sorted[:-1]  # La saison la plus récente sert de référence (0)
    season_to_cov = {s: len(COV_NAMES) + i for i, s in enumerate(extra_seasons)}
    cov_names = COV_NAMES + [f"season_{s}" for s in extra_seasons]
    n_cov = len(cov_names)

    # Indexation des patineurs + cumul de TOI 5v5 (en secondes)
    player_toi_sec: dict[int, float] = defaultdict(float)
    player_stints: dict[int, int] = defaultdict(int)
    for r in stint_list:
        dur = float(r[2])
        if dur <= 0:
            continue
        for pid in r[5]:
            player_toi_sec[int(pid)] += dur
            player_stints[int(pid)] += 1
        for pid in r[6]:
            player_toi_sec[int(pid)] += dur
            player_stints[int(pid)] += 1

    player_ids = sorted(player_toi_sec.keys())
    pid_to_idx = {pid: i for i, pid in enumerate(player_ids)}
    n_players = len(player_ids)
    n_cols = n_cov + 2 * n_players

    row_idx: list[int] = []
    col_idx: list[int] = []
    data: list[float] = []

    obs_weights: list[float] = []
    obs_games: list[int] = []
    y_xg: list[float] = []
    y_cf: list[float] = []
    y_gf: list[float] = []

    obs = 0
    for r in stint_list:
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
        h_xg, a_xg = float(r[9]), float(r[10])
        h_cf, a_cf = float(r[11]), float(r[12])
        h_gf, a_gf = float(r[13]), float(r[14])

        hrs = dur / 3600.0
        w = hrs * season_weights.get(season, 1.0)
        h_b2b = b2b_flags.get((gid, h_tm), False)
        a_b2b = b2b_flags.get((gid, a_tm), False)
        s_col = season_to_cov.get(season)

        # Observation 1 : Home attaque vs Away défend ; Observation 2 : Away attaque vs Home défend
        pair = (
            (1, h_sk, a_sk, sd_home, hz, h_b2b, a_b2b, h_xg, h_cf, h_gf),
            (0, a_sk, h_sk, -sd_home, _invert_zone(hz), a_b2b, h_b2b, a_xg, a_cf, a_gf),
        )
        for is_home, att_sk, def_sk, sd_att, zs_att, att_b2b, def_b2b, ev_xg, ev_cf, ev_gf in pair:
            # Intercept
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
            y_xg.append(ev_xg / hrs)
            y_cf.append(ev_cf / hrs)
            y_gf.append(ev_gf / hrs)
            obs += 1

    X = sparse.csr_matrix(
        (np.asarray(data, dtype=np.float64), (np.asarray(row_idx, dtype=np.int32), np.asarray(col_idx, dtype=np.int32))),
        shape=(obs, n_cols),
    )
    Y = np.column_stack([y_xg, y_cf, y_gf]).astype(np.float64)
    return {
        "X": X,
        "Y": Y,
        "weights": np.asarray(obs_weights, dtype=np.float64),
        "games": np.asarray(obs_games, dtype=np.int64),
        "player_ids": player_ids,
        "player_toi_sec": player_toi_sec,
        "player_stints": player_stints,
        "cov_names": cov_names,
        "n_cov": n_cov,
        "n_players": n_players,
    }


def _solve_ridge_gram(
    gram: np.ndarray,
    rhs: np.ndarray,
    alpha: float,
    n_cov: int,
    compute_inv: bool = False,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Résout (X^T W X + diag(lambda)) beta = X^T W y par factorisation de Cholesky."""
    p = gram.shape[0]
    pen = np.full(p, alpha, dtype=np.float64)
    pen[0] = INTERCEPT_PENALTY
    pen[1:n_cov] = COVARIATE_PENALTY

    mat = gram.copy()
    mat[np.arange(p), np.arange(p)] += pen
    c_fac = cho_factor(mat, lower=True, check_finite=False)
    beta = cho_solve(c_fac, rhs, check_finite=False)
    inv_mat = cho_solve(c_fac, np.eye(p, dtype=np.float64), check_finite=False) if compute_inv else None
    return beta, inv_mat


def _percentiles_against_pool(values: np.ndarray, qualified_mask: np.ndarray) -> np.ndarray:
    """Calcule les percentiles [1..99] de chaque joueur par rapport au pool qualifié."""
    ref = np.sort(values[qualified_mask]) if np.any(qualified_mask) else np.sort(values)
    if len(ref) == 0:
        return np.full(len(values), 50, dtype=np.int32)
    ranks = np.searchsorted(ref, values, side="left") + 0.5 * (
        np.searchsorted(ref, values, side="right") - np.searchsorted(ref, values, side="left")
    )
    pct = np.rint(100.0 * ranks / len(ref)).astype(np.int32)
    return np.clip(pct, 1, 99)


def fit_rapm_from_stints(
    stints_df: pl.DataFrame,
    games_df: pl.DataFrame,
    rosters_df: pl.DataFrame,
    season_weights: dict[str, float] | None = None,
    n_splits: int = 5,
    alphas: tuple[float, ...] = ALPHA_GRID,
    min_toi_pct_min: float = 60.0,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """
    Estime le 5v5 Sparse Ridge RAPM (xG/60, CF/60, GF/60) avec validation croisée
    séparée par métrique (GroupKFold sur game_id) et erreurs types postérieures exactes.
    """
    stints_5v5 = stints_df.filter(pl.col("is_5v5") & (pl.col("duration_sec") > 0))
    if stints_5v5.height == 0:
        raise ValueError("Aucun stint 5v5 valide trouvé dans stints_xg.parquet")

    b2b_flags = compute_b2b_flags(games_df)
    design = _build_design_matrix(stints_5v5, b2b_flags, season_weights or {})

    X: sparse.csr_matrix = design["X"]
    Y: np.ndarray = design["Y"]  # colonnes: [0=xg, 1=cf, 2=gf]
    w: np.ndarray = design["weights"]
    g: np.ndarray = design["games"]
    n_cov: int = design["n_cov"]
    n_players: int = design["n_players"]
    cov_names: list[str] = design["cov_names"]

    n_obs = X.shape[0]
    w_sum = float(w.sum())

    # Pré-calcul de la matrice de Gram totale et des sous-blocs par fold (accélération x20)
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
            G_va = (XtW_va @ X_va).toarray()
            B_va = XtW_va @ Y[va]
            folds.append((va, G_va, B_va))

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
                pred_va = X_va @ beta_a
                err2 = (Y_va - pred_va) ** 2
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
                "cv_wmse": round(scores[best_a], 5),
                "null_wmse": round(null_mse, 5),
                "r2_oos_pct": round(100.0 * (1.0 - scores[best_a] / null_mse), 3) if null_mse > 0 else 0.0,
            }
    else:
        for m_key in metric_keys:
            best_alphas[m_key] = 35.0
            cv_summary[m_key] = {"best_alpha": 35.0, "cv_wmse": None, "null_wmse": None, "r2_oos_pct": None}

    # Ajustement final sur 100 % des stints avec l'alpha optimal propre à chaque cible
    betas: dict[str, np.ndarray] = {}
    cov_effects: dict[str, dict[str, float]] = {}
    xg_se_off = np.zeros(n_players, dtype=np.float64)
    xg_se_def = np.zeros(n_players, dtype=np.float64)
    xg_se_net = np.zeros(n_players, dtype=np.float64)

    for m_idx, m_key in enumerate(metric_keys):
        a_opt = best_alphas[m_key]
        want_inv = m_key == "xg"
        beta_m, inv_mat = _solve_ridge_gram(G_total, B_total[:, m_idx], alpha=a_opt, n_cov=n_cov, compute_inv=want_inv)
        betas[m_key] = beta_m
        cov_effects[m_key] = {cov_names[i]: round(float(beta_m[i]), 4) for i in range(n_cov)}

        if want_inv and inv_mat is not None:
            resid = Y[:, m_idx] - (X @ beta_m)
            sigma2 = float(np.dot(w, resid**2) / max(1, n_obs))
            for i in range(n_players):
                o_c = n_cov + i
                d_c = n_cov + n_players + i
                v_o = max(1e-9, sigma2 * float(inv_mat[o_c, o_c]))
                v_d = max(1e-9, sigma2 * float(inv_mat[d_c, d_c]))
                v_net = max(1e-9, sigma2 * float(inv_mat[o_c, o_c] + inv_mat[d_c, d_c] - 2.0 * inv_mat[o_c, d_c]))
                xg_se_off[i] = float(np.sqrt(v_o))
                xg_se_def[i] = float(np.sqrt(v_d))
                xg_se_net[i] = float(np.sqrt(v_net))

    # Métadonnées joueurs (dernier match joué pour refléter d'éventuels échanges)
    meta_df = (
        rosters_df.sort("game_id")
        .group_by("player_id")
        .agg(
            pl.col("name").last().alias("name"),
            pl.col("team").last().alias("team"),
            pl.col("pos").last().alias("pos"),
            pl.col("headshot").last().alias("headshot"),
        )
    )
    meta_map = {int(r["player_id"]): r for r in meta_df.iter_rows(named=True)}

    player_ids = design["player_ids"]
    toi_min = np.array([design["player_toi_sec"][pid] / 60.0 for pid in player_ids], dtype=np.float64)
    stints_cnt = np.array([design["player_stints"][pid] for pid in player_ids], dtype=np.int32)

    # Convention d'impact :
    #   off_60 > 0 : génère PLUS que la moyenne
    #   def_60 > 0 : concède MOINS que la moyenne (= -coef_def)
    #   net_60 = off_60 + def_60
    xg_off = betas["xg"][n_cov : n_cov + n_players]
    xg_def = -betas["xg"][n_cov + n_players :]
    xg_net = xg_off + xg_def

    cf_off = betas["cf"][n_cov : n_cov + n_players]
    cf_def = -betas["cf"][n_cov + n_players :]
    cf_net = cf_off + cf_def

    gf_off = betas["gf"][n_cov : n_cov + n_players]
    gf_def = -betas["gf"][n_cov + n_players :]
    gf_net = gf_off + gf_def

    qual_mask = toi_min >= min_toi_pct_min
    xg_off_pct = _percentiles_against_pool(xg_off, qual_mask)
    xg_def_pct = _percentiles_against_pool(xg_def, qual_mask)
    xg_net_pct = _percentiles_against_pool(xg_net, qual_mask)

    out_rows = []
    for i, pid in enumerate(player_ids):
        m = meta_map.get(pid, {})
        out_rows.append(
            {
                "player_id": pid,
                "name": m.get("name", f"Player {pid}"),
                "team": m.get("team", "UNK"),
                "pos": m.get("pos", "C"),
                "headshot": m.get("headshot", ""),
                "toi_5v5_min": round(float(toi_min[i]), 1),
                "stints_5v5": int(stints_cnt[i]),
                "xg_off_60": round(float(xg_off[i]), 4),
                "xg_def_60": round(float(xg_def[i]), 4),
                "xg_net_60": round(float(xg_net[i]), 4),
                "xg_se_off": round(float(xg_se_off[i]), 4),
                "xg_se_def": round(float(xg_se_def[i]), 4),
                "xg_se_net": round(float(xg_se_net[i]), 4),
                "xg_off_pct": int(xg_off_pct[i]),
                "xg_def_pct": int(xg_def_pct[i]),
                "xg_net_pct": int(xg_net_pct[i]),
                "cf_off_60": round(float(cf_off[i]), 3),
                "cf_def_60": round(float(cf_def[i]), 3),
                "cf_net_60": round(float(cf_net[i]), 3),
                "gf_off_60": round(float(gf_off[i]), 4),
                "gf_def_60": round(float(gf_def[i]), 4),
                "gf_net_60": round(float(gf_net[i]), 4),
            }
        )

    rapm_df = pl.DataFrame(out_rows).sort("xg_net_60", descending=True)

    metrics = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stints_5v5": int(stints_5v5.height),
        "observations": int(n_obs),
        "skaters": int(n_players),
        "qualified_skaters": int(qual_mask.sum()),
        "cv": cv_summary,
        "covariates": cov_effects,
    }
    return rapm_df, metrics


def run_rapm_pipeline(
    target_season: str = SEASON_ID,
    seasons: list[str] | None = None,
    annual_decay: float = 0.65,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Exécute le modèle RAPM 5v5 (mono ou multi-saisons) et sauvegarde rapm_5v5.parquet."""
    used_seasons = sorted(seasons or [target_season])
    latest_idx = len(used_seasons) - 1
    season_weights = {s: annual_decay ** (latest_idx - i) for i, s in enumerate(used_seasons)}

    stints_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "stints_xg.parquet") for s in used_seasons], how="vertical")
    games_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "games.parquet") for s in used_seasons], how="vertical")
    rosters_df = pl.concat([pl.read_parquet(DATA_LAKE_DIR / s / "rosters.parquet") for s in used_seasons], how="vertical")

    rapm_df, metrics = fit_rapm_from_stints(stints_df, games_df, rosters_df, season_weights=season_weights)
    metrics["seasons"] = used_seasons
    metrics["season_weights"] = season_weights

    out_dir = DATA_LAKE_DIR / target_season
    rapm_df.write_parquet(out_dir / "rapm_5v5.parquet", compression="zstd")
    (out_dir / "rapm_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return rapm_df, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fit 5v5 Sparse Ridge RAPM with per-metric GroupKFold CV")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--seasons", nargs="+", default=None, help="Saisons multi-années (pondération exponentielle)")
    args = parser.parse_args()

    rapm_df, report = run_rapm_pipeline(target_season=args.season, seasons=args.seasons)
    print(f"\n[5v5 Ridge RAPM — {args.season}] {report['stints_5v5']} stints | {report['skaters']} patineurs ({report['qualified_skaters']} >= 60 min)")
    for m, s in report["cv"].items():
        print(f"  - {m.upper():3s} : alpha*={s['best_alpha']:5.1f} | CV wMSE={s['cv_wmse']} vs null={s['null_wmse']} (R² OOS={s['r2_oos_pct']}%)")

    cov_xg = report["covariates"]["xg"]
    print(
        f"  - Effets contexte xG/60 : Base={cov_xg['intercept']:.2f} | Home={cov_xg['is_home_att']:+.3f} | "
        f"OZ={cov_xg['zs_O']:+.3f} | DZ={cov_xg['zs_D']:+.3f} | AttB2B={cov_xg['att_b2b']:+.3f}"
    )

    top10 = rapm_df.filter(pl.col("toi_5v5_min") >= 120.0).head(10)
    print("\n  Top 10 True 5v5 RAPM (>= 120 min) :")
    for rank, r in enumerate(top10.iter_rows(named=True), start=1):
        print(
            f"   {rank:2d}. {r['name']:22s} ({r['team']} {r['pos']:2s}) | {r['toi_5v5_min']:5.1f}m | "
            f"Net {r['xg_net_60']:+.3f} (±{r['xg_se_net']:.3f}) [Off {r['xg_off_60']:+.3f} / Def {r['xg_def_60']:+.3f}]"
        )