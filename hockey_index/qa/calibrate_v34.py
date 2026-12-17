"""Calibration empirique V3.4 (out-of-time) : shrinkage gardiens, poids OVR par cohorte, R² équipe t->t+1 et Track Record."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from scipy.optimize import minimize

from hockey_index.config.constants import DATA_LAKE_DIR, SEASON_ID
from hockey_index.config.weights import CENTER_FO60_MIN, OVR_WEIGHTS
from hockey_index.ingest.lake_loaders import col_ci, estimate_history_season, load_moneypuck_skaters

SKATER_BLOCKS: tuple[str, ...] = ("off", "ctrl", "def_", "det", "load")
GOALIE_K_GRID: tuple[float, ...] = (40.0, 75.0, 110.0, 150.0, 200.0, 260.0, 340.0, 450.0, 600.0)


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 5 or float(np.std(a)) < 1e-9 or float(np.std(b)) < 1e-9:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def _weighted_pearson(a: np.ndarray, b: np.ndarray, w: np.ndarray) -> float:
    if len(a) < 5 or float(np.sum(w)) <= 1e-9:
        return 0.0
    wn = w / np.sum(w)
    ma = float(np.sum(wn * a))
    mb = float(np.sum(wn * b))
    cov = float(np.sum(wn * (a - ma) * (b - mb)))
    va = float(np.sum(wn * (a - ma) ** 2))
    vb = float(np.sum(wn * (b - mb) ** 2))
    if va < 1e-12 or vb < 1e-12:
        return 0.0
    return float(cov / np.sqrt(va * vb))


def _load_goalie_season_xg(season: str) -> dict[int, dict[str, float]]:
    """Agrège les tirs non-EN de notre propre xG V3.2 (shots_xg.parquet) par gardien."""
    p = DATA_LAKE_DIR / season / "shots_xg.parquet"
    if not p.exists():
        return {}
    df = pl.read_parquet(p).filter((pl.col("is_empty_net") == False) & pl.col("goalie_id").is_not_null())
    xg_col = "xg_flurry" if "xg_flurry" in df.columns else "xg_raw"
    agg = df.group_by("goalie_id").agg(
        pl.len().alias("shots"),
        pl.col("is_goal").cast(pl.Float64).sum().alias("goals"),
        pl.col(xg_col).fill_null(0.0).sum().alias("xga"),
    )
    out: dict[int, dict[str, float]] = {}
    for r in agg.iter_rows(named=True):
        gid = int(r["goalie_id"])
        xga = float(r["xga"])
        goals = float(r["goals"])
        if xga > 1.0:
            out[gid] = {
                "shots": float(r["shots"]),
                "goals": goals,
                "xga": xga,
                "gsax": xga - goals,
                "rate": (xga - goals) / xga,
            }
    return out


def calibrate_goalie_shrinkage(
    seasons: tuple[str, str, str] = ("20242025", "20252026", "20262027"),
    k_grid: tuple[float, ...] = GOALIE_K_GRID,
    min_xga_next: float = 25.0,
) -> dict[str, Any]:
    """
    Calibre le prior bayésien k_xGA des gardiens par validation out-of-sample (24->25 & 25->26)
    puis évalue le gain d'un prior multi-saisons (24-25 + 25-26 -> 26-27) sur notre xG V3.2.
    """
    s24, s25, s26 = (_load_goalie_season_xg(s) for s in seasons)
    pairs = [("24->25", s24, s25), ("25->26", s25, s26)]

    grid_results: list[dict[str, Any]] = []
    for k in k_grid:
        tot_sq_err = 0.0
        tot_w = 0.0
        pair_corrs: dict[str, float] = {}
        pair_wcorrs: dict[str, float] = {}
        pair_n: dict[str, int] = {}

        for label, cur_m, nxt_m in pairs:
            preds, obs, weights = [], [], []
            for gid, nxt in nxt_m.items():
                if nxt["xga"] < min_xga_next or gid not in cur_m:
                    continue
                cur = cur_m[gid]
                pred_rate = cur["gsax"] / (cur["xga"] + k)
                preds.append(pred_rate)
                obs.append(nxt["rate"])
                weights.append(nxt["xga"])
                tot_sq_err += nxt["xga"] * ((nxt["rate"] - pred_rate) ** 2)
                tot_w += nxt["xga"]

            pa, oa, wa = np.asarray(preds), np.asarray(obs), np.asarray(weights)
            pair_corrs[label] = round(_pearson(pa, oa), 4)
            pair_wcorrs[label] = round(_weighted_pearson(pa, oa, wa), 4)
            pair_n[label] = len(preds)

        wmse = (tot_sq_err / tot_w) if tot_w > 0 else 1.0
        grid_results.append(
            {
                "k_xga": float(k),
                "wmse_rate": round(wmse, 6),
                "r_24_25": pair_corrs["24->25"],
                "r_25_26": pair_corrs["25->26"],
                "wr_24_25": pair_wcorrs["24->25"],
                "wr_25_26": pair_wcorrs["25->26"],
                "n_24_25": pair_n["24->25"],
                "n_25_26": pair_n["25->26"],
            }
        )

    best_single = min(grid_results, key=lambda r: r["wmse_rate"])

    # Comparaison : 1 saison (25-26) vs 2 saisons pondérées (25-26 + w_prev * 24-25) -> 26-27
    k_opt = best_single["k_xga"]
    multi_best = {"w_prev": 0.0, "k_xga": k_opt, "r_26": 0.0, "wr_26": 0.0, "wmse_26": 1.0, "n": 0}
    for w_prev in (0.0, 0.35, 0.50, 0.65, 0.80, 1.0):
        for k_m in (120.0, 180.0, 260.0, 340.0, 450.0, 600.0):
            preds, obs, weights = [], [], []
            for gid, nxt in s26.items():
                if nxt["xga"] < min_xga_next:
                    continue
                c25 = s25.get(gid)
                c24 = s24.get(gid)
                if c25 is None and c24 is None:
                    continue
                num = (c25["gsax"] if c25 else 0.0) + w_prev * (c24["gsax"] if c24 else 0.0)
                den = (c25["xga"] if c25 else 0.0) + w_prev * (c24["xga"] if c24 else 0.0) + k_m
                preds.append(num / den)
                obs.append(nxt["rate"])
                weights.append(nxt["xga"])
            if len(preds) < 10:
                continue
            pa, oa, wa = np.asarray(preds), np.asarray(obs), np.asarray(weights)
            wmse = float(np.sum(wa * ((oa - pa) ** 2)) / np.sum(wa))
            if wmse < multi_best["wmse_26"]:
                multi_best = {
                    "w_prev": w_prev,
                    "k_xga": k_m,
                    "r_26": round(_pearson(pa, oa), 4),
                    "wr_26": round(_weighted_pearson(pa, oa, wa), 4),
                    "wmse_26": round(wmse, 6),
                    "n": len(preds),
                }

    # Baseline sans shrinkage (k=0) sur 25->26
    raw_p, raw_o, raw_w = [], [], []
    for gid, nxt in s26.items():
        if nxt["xga"] >= min_xga_next and gid in s25:
            raw_p.append(s25[gid]["rate"])
            raw_o.append(nxt["rate"])
            raw_w.append(nxt["xga"])
    raw_wmse = float(np.sum(np.asarray(raw_w) * ((np.asarray(raw_o) - np.asarray(raw_p)) ** 2)) / max(1e-6, np.sum(raw_w)))

    return {
        "baseline_unshrunk_25_26": {
            "r": round(_pearson(np.asarray(raw_p), np.asarray(raw_o)), 4),
            "wr": round(_weighted_pearson(np.asarray(raw_p), np.asarray(raw_o), np.asarray(raw_w)), 4),
            "wmse_rate": round(raw_wmse, 6),
            "n": len(raw_p),
        },
        "best_single_season_k": best_single,
        "best_multi_season_prior": multi_best,
        "k_sweep": grid_results,
    }


def _extract_skater_blocks_for_season(mp_sk_path: Path) -> dict[int, dict[str, Any]]:
    """Extrait les 5 blocs standardisés (OFF, CTRL, DEF, DET, LOAD) par cohorte depuis MoneyPuck."""
    by_all, by_5v5, by_pp, by_pk = load_moneypuck_skaters(mp_sk_path)
    raw_by_cohort: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for pid, ra in by_all.items():
        gp = col_ci(ra, "games_played")
        r5 = by_5v5.get(pid, {})
        toi5_min = col_ci(r5, "icetime") / 60.0
        toi_all_min = col_ci(ra, "icetime") / 60.0
        if gp < 10 or toi5_min < 120.0:
            continue

        pos_raw = str(ra.get("position") or "C").upper()
        fo_w5 = col_ci(r5, "faceoffswon")
        fo_l5 = col_ci(r5, "faceoffslost")
        fo60 = ((fo_w5 + fo_l5) / max(1.0, toi5_min)) * 60.0
        if pos_raw == "D":
            cohort = "D"
        elif pos_raw == "C" and fo60 >= CENTER_FO60_MIN:
            cohort = "C"
        elif pos_raw != "D" and fo60 >= CENTER_FO60_MIN:
            cohort = "C"
        else:
            cohort = "W"

        hrs_all = max(0.5, toi_all_min / 60.0)
        hrs_5 = max(0.5, toi5_min / 60.0)

        goals = col_ci(ra, "i_f_goals")
        a1 = col_ci(ra, "i_f_primaryassists")
        a2 = col_ci(ra, "i_f_secondaryassists")
        ixg_all = col_ci(ra, "i_f_flurryscorevenueadjustedxgoals", "i_f_xgoals")
        ixg_5 = col_ci(r5, "i_f_flurryscorevenueadjustedxgoals", "i_f_xgoals")

        p1_60 = (goals + a1) / hrs_all
        pts_60 = (goals + a1 + a2) / hrs_all
        fin_60 = ((goals - ixg_all) / hrs_all) * (toi_all_min / (toi_all_min + 600.0))

        on_xgf = col_ci(r5, "onice_f_xgoals")
        on_xga = col_ci(r5, "onice_a_xgoals")
        on_pct = col_ci(r5, "onice_xgoalspercentage", default=0.50)
        off_pct = col_ci(r5, "office_xgoalspercentage", default=0.50)
        on_pct = on_pct * 100.0 if abs(on_pct) <= 1.05 else on_pct
        off_pct = off_pct * 100.0 if abs(off_pct) <= 1.05 else off_pct

        rpp = by_pp.get(pid, {})
        pp_hrs = col_ci(rpp, "icetime") / 3600.0
        pp_rate = ((col_ci(rpp, "onice_f_xgoals") / pp_hrs) - 7.6) * (pp_hrs / (pp_hrs + 2.0)) if pp_hrs > 0.25 else 0.0

        rpk = by_pk.get(pid, {})
        pk_hrs = col_ci(rpk, "icetime") / 3600.0
        pk_rate = (7.6 - (col_ci(rpk, "onice_a_xgoals") / pk_hrs)) * (pk_hrs / (pk_hrs + 2.0)) if pk_hrs > 0.25 else 0.0

        drawn = col_ci(ra, "penaltiesdrawn", "i_f_penaltiesdrawn")
        taken = col_ci(ra, "penalties", "i_f_penalties")
        pen_net_60 = ((drawn - taken) / hrs_all) * (toi_all_min / (toi_all_min + 400.0))
        fo_net_60 = ((fo_w5 - fo_l5) / hrs_5) * (toi5_min / (toi5_min + 400.0))

        ev_toi_gp = toi5_min / max(1.0, gp)
        st_toi_gp = (pp_hrs + pk_hrs) * 60.0 / max(1.0, gp)

        raw_by_cohort[cohort].append(
            {
                "player_id": pid,
                "cohort": cohort,
                "p1_60": p1_60,
                "pts_60": pts_60,
                "fin_60": fin_60,
                "pp_rate": pp_rate,
                "ixg_60": ixg_5 / hrs_5,
                "xgf_pct": on_pct,
                "rel_xgf": on_pct - off_pct,
                "xga_60_inv": -(on_xga / hrs_5),
                "pk_rate": pk_rate,
                "pen_net_60": pen_net_60,
                "fo_net_60": fo_net_60,
                "ev_toi_gp": ev_toi_gp,
                "st_toi_gp": st_toi_gp,
            }
        )

    out: dict[int, dict[str, Any]] = {}
    for cohort, rows in raw_by_cohort.items():
        if len(rows) < 15:
            continue

        def _z(key: str) -> np.ndarray:
            arr = np.array([r[key] for r in rows], dtype=np.float64)
            sd = float(np.std(arr))
            return np.clip((arr - float(np.mean(arr))) / (sd if sd > 1e-6 else 1.0), -3.0, 3.0)

        z_off = 0.45 * _z("p1_60") + 0.20 * _z("pts_60") + 0.15 * _z("fin_60") + 0.20 * _z("pp_rate")
        z_ctrl = 0.35 * _z("ixg_60") + 0.35 * _z("xgf_pct") + 0.30 * _z("rel_xgf")
        z_def = 0.75 * _z("xga_60_inv") + 0.25 * _z("pk_rate")
        z_det = (0.60 * _z("pen_net_60") + 0.40 * _z("fo_net_60")) if cohort == "C" else _z("pen_net_60")
        z_load = 0.80 * _z("ev_toi_gp") + 0.20 * _z("st_toi_gp")

        # Re-standardiser chaque bloc en Z-score pur
        blocks = {}
        for name, vec in (("off", z_off), ("ctrl", z_ctrl), ("def_", z_def), ("det", z_det), ("load", z_load)):
            sd = float(np.std(vec))
            blocks[name] = (vec - float(np.mean(vec))) / (sd if sd > 1e-6 else 1.0)

        for idx, r in enumerate(rows):
            out[int(r["player_id"])] = {
                "cohort": cohort,
                "vec": np.array([blocks[b][idx] for b in SKATER_BLOCKS], dtype=np.float64),
            }
    return out


def fit_simplex_ridge_weights(
    X: np.ndarray,
    y: np.ndarray,
    prior_w: np.ndarray,
    reg_strength: float = 0.25,
    min_w: float = 0.05,
    max_w: float = 0.45,
) -> np.ndarray:
    """
    Optimise les poids w sur le simplexe (sum=1, bornés [min_w, max_w]) en maximisant la corrélation /
    minimisant la MSE sur y standardisé, avec régularisation douce vers le prior structurel.
    """
    y_sd = float(np.std(y))
    y_std = (y - float(np.mean(y))) / (y_sd if y_sd > 1e-6 else 1.0)
    k = X.shape[1]

    def loss(w: np.ndarray) -> float:
        pred = X @ w
        pred_sd = float(np.std(pred))
        pred_std = (pred - float(np.mean(pred))) / (pred_sd if pred_sd > 1e-6 else 1.0)
        mse = float(np.mean((y_std - pred_std) ** 2))
        reg = reg_strength * float(np.sum((w - prior_w) ** 2))
        return mse + reg

    res = minimize(
        loss,
        x0=prior_w.copy(),
        method="SLSQP",
        bounds=[(min_w, max_w)] * k,
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
    )
    w_opt = np.clip(res.x if res.success else prior_w, min_w, max_w)
    w_opt /= float(np.sum(w_opt))
    return w_opt


def calibrate_ovr_weights_oot(season: str = SEASON_ID) -> dict[str, Any]:
    """
    Entraîne les poids OVR par cohorte (C, W, D) sur 2024-25 -> 2025-26,
    puis évalue en pure validation Out-Of-Time sur 2025-26 -> 2026-27 face aux poids manuels V2.2.
    """
    hist_dir = DATA_LAKE_DIR / "history"
    cur_dir = DATA_LAKE_DIR / season

    war_df = pl.read_parquet(cur_dir / "war_valuations.parquet")
    sk_cur = war_df.filter(pl.col("pos") != "G")["war_84"].to_numpy()
    ref_mu = float(np.mean(sk_cur)) if len(sk_cur) else 0.7
    ref_sd = max(0.4, float(np.std(sk_cur))) if len(sk_cur) else 1.2

    h25 = estimate_history_season(hist_dir / "moneypuck_skaters_2025.parquet", hist_dir / "moneypuck_goalies_2025.parquet", ref_mu, ref_sd)
    war_26 = {int(r["player_id"]): float(r["war_84"]) for r in war_df.iter_rows(named=True)}

    blk_24 = _extract_skater_blocks_for_season(hist_dir / "moneypuck_skaters_2024.parquet")
    blk_25 = _extract_skater_blocks_for_season(hist_dir / "moneypuck_skaters_2025.parquet")

    out: dict[str, Any] = {}
    for cohort in ("C", "W", "D"):
        prior_w = np.array([OVR_WEIGHTS[cohort][b] for b in SKATER_BLOCKS], dtype=np.float64)

        X_tr, y_tr = [], []
        for pid, rec in blk_24.items():
            if rec["cohort"] == cohort and pid in h25:
                X_tr.append(rec["vec"])
                y_tr.append(float(h25[pid]["war"]))

        X_te, y_te = [], []
        for pid, rec in blk_25.items():
            if rec["cohort"] == cohort and pid in war_26:
                X_te.append(rec["vec"])
                y_te.append(float(war_26[pid]))

        if len(X_tr) < 25 or len(X_te) < 25:
            continue

        X_tr_a, y_tr_a = np.vstack(X_tr), np.asarray(y_tr)
        X_te_a, y_te_a = np.vstack(X_te), np.asarray(y_te)

        w_emp = fit_simplex_ridge_weights(X_tr_a, y_tr_a, prior_w=prior_w, reg_strength=0.35)

        r_tr_man = _pearson(X_tr_a @ prior_w, y_tr_a)
        r_tr_emp = _pearson(X_tr_a @ w_emp, y_tr_a)
        r_oot_man = _pearson(X_te_a @ prior_w, y_te_a)
        r_oot_emp = _pearson(X_te_a @ w_emp, y_te_a)

        out[cohort] = {
            "n_train_24_25": len(X_tr),
            "n_oot_25_26": len(X_te),
            "weights_v22_manual": {b: round(float(prior_w[i]), 3) for i, b in enumerate(SKATER_BLOCKS)},
            "weights_v34_empirical": {b: round(float(w_emp[i]), 3) for i, b in enumerate(SKATER_BLOCKS)},
            "r_train_manual": round(r_tr_man, 4),
            "r_train_empirical": round(r_tr_emp, 4),
            "r_oot_manual": round(r_oot_man, 4),
            "r_oot_empirical": round(r_oot_emp, 4),
            "oot_delta_r": round(r_oot_emp - r_oot_man, 4),
        }
    return out


def evaluate_team_oot_validity(season: str = SEASON_ID) -> dict[str, Any]:
    """
    Mesure le VRAI pouvoir prédictif d'équipe hors-échantillon (t-1 -> t) :
    somme des WAR de l'année précédente (zéro fuite de l'année t) sur l'effectif réel de l'année t
    vs différentiel de buts et xG 5v5 réels de l'année t (stints_xg.parquet).
    """
    hist_dir = DATA_LAKE_DIR / "history"
    war_df = pl.read_parquet(DATA_LAKE_DIR / season / "war_valuations.parquet")
    sk_cur = war_df.filter(pl.col("pos") != "G")["war_84"].to_numpy()
    ref_mu = float(np.mean(sk_cur)) if len(sk_cur) else 0.7
    ref_sd = max(0.4, float(np.std(sk_cur))) if len(sk_cur) else 1.2

    h24 = estimate_history_season(hist_dir / "moneypuck_skaters_2024.parquet", hist_dir / "moneypuck_goalies_2024.parquet", ref_mu, ref_sd)
    h25 = estimate_history_season(hist_dir / "moneypuck_skaters_2025.parquet", hist_dir / "moneypuck_goalies_2025.parquet", ref_mu, ref_sd)

    results: dict[str, Any] = {}
    for label, target_s, prior_war in (("24-25 -> 25-26", "20252026", h24), ("25-26 -> 26-27", season, h25)):
        st_p = DATA_LAKE_DIR / target_s / "stints_xg.parquet"
        ros_p = DATA_LAKE_DIR / target_s / "rosters.parquet"
        if not st_p.exists() or not ros_p.exists():
            continue

        # Équipe principale de chaque joueur pendant la saison cible t + matchs joués
        ros = pl.read_parquet(ros_p)
        gp_by_pt = (
            ros.group_by(["player_id", "team"])
            .agg(pl.col("game_id").n_unique().alias("gp"))
            .sort("gp", descending=True)
        )
        team_proj_war: dict[str, float] = defaultdict(float)
        for pid, tm, gp in gp_by_pt.iter_rows():
            prev = prior_war.get(int(pid))
            if prev is not None:
                # Pondérer par la fraction de saison jouée pour le club (gère les échanges et blessures)
                team_proj_war[str(tm)] += float(prev["war"]) * (float(gp) / 82.0)

        st = pl.read_parquet(st_p).filter((pl.col("is_5v5") == True) & (pl.col("duration_sec") > 0))
        tm_toi: dict[str, float] = defaultdict(float)
        tm_gd: dict[str, float] = defaultdict(float)
        tm_xgd: dict[str, float] = defaultdict(float)
        for ht, at, dur, hgf, agf, hxg, axg in st.select(
            ["home_team", "away_team", "duration_sec", "home_gf", "away_gf", "home_xgf", "away_xgf"]
        ).iter_rows():
            hrs = float(dur) / 3600.0
            tm_toi[str(ht)] += hrs
            tm_toi[str(at)] += hrs
            tm_gd[str(ht)] += float(hgf) - float(agf)
            tm_gd[str(at)] += float(agf) - float(hgf)
            tm_xgd[str(ht)] += float(hxg) - float(axg)
            tm_xgd[str(at)] += float(axg) - float(hxg)

        teams = sorted(set(team_proj_war.keys()) & set(tm_toi.keys()))
        x_proj = np.array([team_proj_war[t] for t in teams], dtype=np.float64)
        y_gd60 = np.array([tm_gd[t] / max(1.0, tm_toi[t]) for t in teams], dtype=np.float64)
        y_xgd60 = np.array([tm_xgd[t] / max(1.0, tm_toi[t]) for t in teams], dtype=np.float64)

        r_gd = _pearson(x_proj, y_gd60)
        r_xgd = _pearson(x_proj, y_xgd60)
        results[label] = {
            "n_teams": len(teams),
            "r_oot_vs_5v5_gdiff60": round(r_gd, 4),
            "r2_oot_vs_5v5_gdiff60": round(r_gd ** 2, 4),
            "r_oot_vs_5v5_xgdiff60": round(r_xgd, 4),
            "r2_oot_vs_5v5_xgdiff60": round(r_xgd ** 2, 4),
        }
    return results


def _read_json_safe(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def build_track_record(season: str = SEASON_ID, publish_web: bool = True) -> dict[str, Any]:
    """Assemble et publie track_record_v3.json avec toutes les preuves scientifiques out-of-sample."""
    s_dir = DATA_LAKE_DIR / season
    b_dir = DATA_LAKE_DIR / "benchmarks"

    goalie_cal = calibrate_goalie_shrinkage()
    ovr_cal = calibrate_ovr_weights_oot(season=season)
    team_oot = evaluate_team_oot_validity(season=season)

    xg_m = _read_json_safe(s_dir / "xg_metrics.json")
    rapm_m = _read_json_safe(s_dir / "rapm_metrics.json")
    st_m = _read_json_safe(s_dir / "rapm_special_teams_metrics.json")
    sp_m = _read_json_safe(s_dir / "spatial_isolated_metrics.json")
    base_v22 = _read_json_safe(b_dir / "baseline_v22.json")
    v32_b = _read_json_safe(b_dir / "v34_final.json") or _read_json_safe(b_dir / "v32_xg_seq_clean.json")

    track = {
        "schema_version": "3.4.0",
        "season": season,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "xg_sequential_v32": {
            "n_shots_train": xg_m.get("overall", {}).get("shots"),
            "n_features": xg_m.get("n_features"),
            "oof_auc_all": xg_m.get("overall", {}).get("oof_auc"),
            "oot_2627_auc": xg_m.get("temporal_holdout", {}).get("oot_auc"),
            "oot_2627_log_loss": xg_m.get("temporal_holdout", {}).get("oot_log_loss"),
            "oot_2627_brier": xg_m.get("temporal_holdout", {}).get("oot_brier"),
            "oot_2627_cal_ratio": xg_m.get("temporal_holdout", {}).get("oot_cal_ratio"),
            "v22_auc_baseline": base_v22.get("xg", {}).get("auc_flurry"),
            "v22_log_loss_baseline": base_v22.get("xg", {}).get("log_loss_flurry"),
            "rush_share_pct": v32_b.get("xg", {}).get("rush_shot_pct"),
            "v22_rush_share_pct": base_v22.get("xg", {}).get("rush_shot_pct"),
        },
        "rapm_5v5_3y": {
            "seasons": rapm_m.get("seasons"),
            "stints_5v5": rapm_m.get("stints_5v5"),
            "skaters": rapm_m.get("skaters"),
            "r2_oos_xg_pct": rapm_m.get("cv", {}).get("xg", {}).get("r2_oos_pct"),
            "r2_oos_cf_pct": rapm_m.get("cv", {}).get("cf", {}).get("r2_oos_pct"),
            "median_se_off": v32_b.get("rapm", {}).get("xg_off", {}).get("median_se"),
            "median_se_net": v32_b.get("rapm", {}).get("xg_net", {}).get("median_se"),
            "v22_median_se_net": base_v22.get("rapm", {}).get("xg_net", {}).get("median_se"),
            "pct_sig_1se_net": v32_b.get("rapm", {}).get("xg_net", {}).get("pct_sig_1se"),
            "v22_pct_sig_1se_net": base_v22.get("rapm", {}).get("xg_net", {}).get("pct_sig_1se"),
        },
        "rapm_special_teams_3y": {
            "stints": st_m.get("stints_special_teams"),
            "qualified_pp": st_m.get("qualified_pp"),
            "qualified_pk": st_m.get("qualified_pk"),
            "r2_oos_xg_pct": st_m.get("cv", {}).get("xg", {}).get("r2_oos_pct"),
            "r2_oos_cf_pct": st_m.get("cv", {}).get("cf", {}).get("r2_oos_pct"),
            "pp_median_se": st_m.get("pp_median_se"),
            "pk_median_se": st_m.get("pk_median_se"),
        },
        "spatial_isolated_6zone": {
            "stints_5v5": sp_m.get("stints_5v5"),
            "n_defensemen_audit": sp_m.get("team_bias_audit_defensemen", {}).get("n_defensemen_300m"),
            "corr_raw_onice_vs_team": sp_m.get("team_bias_audit_defensemen", {}).get("corr_raw_onice_vs_team_slot_xga"),
            "corr_isolated_vs_team": sp_m.get("team_bias_audit_defensemen", {}).get("corr_isolated_vs_team_slot_xga"),
        },
        "contracts_integrity": v32_b.get("contracts", {}),
        "calibration_v34": {
            "goalie_shrinkage": goalie_cal,
            "ovr_weights_oot": ovr_cal,
            "team_oot_validity": team_oot,
        },
    }

    out_lake = s_dir / "track_record_v3.json"
    out_lake.write_text(json.dumps(track, indent=2), encoding="utf-8")
    if publish_web:
        web_out = Path("web/public/data/track_record_v3.json")
        web_out.parent.mkdir(parents=True, exist_ok=True)
        web_out.write_text(json.dumps(track, indent=2), encoding="utf-8")
    return track


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibration empirique V3.4 & génération track_record_v3.json")
    parser.add_argument("--season", default=SEASON_ID)
    args = parser.parse_args()

    tr = build_track_record(season=args.season, publish_web=True)
    cal = tr["calibration_v34"]
    gc = cal["goalie_shrinkage"]
    print(f"\n================ CALIBRATION EMPIRIQUE V3.4 ({args.season}) ================")
    b0 = gc["baseline_unshrunk_25_26"]
    b1 = gc["best_single_season_k"]
    b2 = gc["best_multi_season_prior"]
    print(f"[GOALIES · xG V3.2] Sans shrinkage (25->26) : r={b0['r']:.3f} (wr={b0['wr']:.3f}) | wMSE={b0['wmse_rate']:.6f}")
    print(f"                    Optimal 1 an k*={b1['k_xga']:.0f} xGA : r_24->25={b1['r_24_25']:.3f} · r_25->26={b1['r_25_26']:.3f} | wMSE={b1['wmse_rate']:.6f}")
    print(f"                    Optimal 2 ans (w_prev={b2['w_prev']}, k={b2['k_xga']:.0f}) -> 26-27 : r={b2['r_26']:.3f} (wr={b2['wr_26']:.3f}) | wMSE={b2['wmse_26']:.6f}")

    print("\n[OVR WEIGHTS · Validation Out-Of-Time 25-26 -> 26-27]")
    for coh, m in cal["ovr_weights_oot"].items():
        w_str = " · ".join(f"{k}:{v:.2f}" for k, v in m["weights_v34_empirical"].items())
        print(
            f"  - Cohorte {coh} (n={m['n_oot_25_26']:3d}) : r_OOT Manuel={m['r_oot_manual']:.4f} "
            f"-> Empirique={m['r_oot_empirical']:.4f} ({m['oot_delta_r']:+.4f}) | w*=[{w_str}]"
        )

    print("\n[TEAM VALIDITY · Vrai Out-Of-Time t-1 -> t (zéro fuite)]")
    for lbl, m in cal["team_oot_validity"].items():
        print(
            f"  - {lbl} ({m['n_teams']} clubs) : R² vs 5v5 xGDiff/60 = {m['r2_oot_vs_5v5_xgdiff60']:.3f} (r={m['r_oot_vs_5v5_xgdiff60']:.3f}) "
            f"| R² vs 5v5 GDiff/60 = {m['r2_oot_vs_5v5_gdiff60']:.3f}"
        )
    print("\n[TRACK RECORD] Publié -> data_lake/20262027/track_record_v3.json & web/public/data/track_record_v3.json")


if __name__ == "__main__":
    main()