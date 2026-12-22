"""Moteur de scoring V2 : régression bayésienne, Z-Scores par cohorte et Index OVR (55 + 15*Z)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from hockey_index.config.weights import (
    BAYESIAN_K_MINUTES,
    CTRL_WEIGHTS,
    DEF_WEIGHTS,
    DET_WEIGHTS,
    GOALIE_BAYESIAN_K_XGA,
    LOAD_WEIGHTS,
    MIN_GOALIE_XGA_COHORT,
    MIN_SKATER_TOI_5V5_MIN,
    OFF_WEIGHTS,
    OVR_BASE,
    OVR_MAX,
    OVR_MIN,
    OVR_SCALE,
    OVR_WEIGHTS,
    PCT_MAX,
    PCT_MIN,
    TEAM_GP_TOI_FACTOR,
    Z_CLIP_ABS,
    Cohort,
)

SPECIAL_TEAMS_MIN_TOI = 15.0
SPECIAL_TEAMS_FULL_TOI = 40.0


def norm_cdf_pct(z: float) -> int:
    """Convertit un Z-Score en percentile entier strictement borné [1, 99]."""
    cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return int(max(PCT_MIN, min(PCT_MAX, round(100.0 * cdf))))


def ovr_from_z(z_final: float) -> int:
    """Projection analytique étendue : clip(55 + 15 * Z_final, 10, 99)."""
    return int(max(OVR_MIN, min(OVR_MAX, round(OVR_BASE + OVR_SCALE * z_final))))


def bayesian_shrink(obs: float, n_exposure: float, mu_cohort: float, k_prior: float) -> float:
    """Régression bayésienne : (n * X_obs + k * mu) / (n + k)."""
    n = max(0.0, n_exposure)
    if k_prior <= 0.0:
        return obs
    return (n * obs + k_prior * mu_cohort) / (n + k_prior)


def special_team_effective_z(z_raw: float, toi_st_min: float) -> float:
    """Unités spéciales neutres à 0 si non utilisées (< 15 min), puis montée progressive."""
    if toi_st_min < SPECIAL_TEAMS_MIN_TOI:
        return 0.0
    weight = min(1.0, toi_st_min / SPECIAL_TEAMS_FULL_TOI)
    return float(np.clip(z_raw * weight, -Z_CLIP_ABS, Z_CLIP_ABS))


def _cohort_mean_std(values: list[float], qualified_mask: list[bool]) -> tuple[float, float]:
    qual = [v for v, ok in zip(values, qualified_mask) if ok]
    arr = np.array(qual if len(qual) >= 3 else values, dtype=np.float64)
    if arr.size == 0:
        return 0.0, 1.0
    mu = float(np.mean(arr))
    sd = float(np.std(arr))
    return mu, (sd if sd > 1e-6 else 1.0)


def _standardize_metric_map(
    rows: list[dict[str, Any]],
    qual_mask: list[bool],
    metric_key: str,
    exposure_key: str,
    k_prior: float,
    invert: bool = False,
    positive_only: bool = False,
) -> list[float]:
    raw_vals = [float(r.get(metric_key, 0.0)) for r in rows]
    eff_mask = [ok and (v > 0.0 if positive_only else True) for v, ok in zip(raw_vals, qual_mask)]
    mu_raw, _ = _cohort_mean_std(raw_vals, eff_mask)
    shrunk = [
        bayesian_shrink(
            mu_raw if (positive_only and float(r.get(metric_key, 0.0)) <= 0.0) else float(r.get(metric_key, mu_raw)),
            float(r.get(exposure_key, 0.0)),
            mu_raw,
            k_prior,
        )
        for r in rows
    ]
    mu_s, sd_s = _cohort_mean_std(shrunk, eff_mask)
    sign = -1.0 if invert else 1.0
    return [float(np.clip(sign * ((v - mu_s) / sd_s), -Z_CLIP_ABS, Z_CLIP_ABS)) for v in shrunk]


def _restandardize_block(raw_scores: list[float], qual_mask: list[bool]) -> tuple[list[float], list[int]]:
    mu, sd = _cohort_mean_std(raw_scores, qual_mask)
    z_list = [float(np.clip((v - mu) / sd, -Z_CLIP_ABS, Z_CLIP_ABS)) for v in raw_scores]
    pct_list = [norm_cdf_pct(z) for z in z_list]
    return z_list, pct_list


def _weighted_sum(z_cols: dict[str, list[float]], weights: dict[str, float], idx: int) -> float:
    return sum(w * z_cols[k][idx] for k, w in weights.items())


def goals_vs_avg_from_z(z_block: float, scale_goals: float) -> tuple[float, str]:
    """Convertit le Z-Score d'un bloc en Buts au-dessus/dessous de la moyenne NHL."""
    g_val = round(float(np.clip(z_block, -2.5, 2.5)) * scale_goals, 1)
    if abs(g_val) < 0.05:
        return 0.0, "0.0 G"
    return g_val, f"{g_val:+.1f} G"


def score_skater_cohort(cohort: Cohort, rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Calcule les 5 blocs (OFF/CTRL/DEF/DET/LOAD), percentiles et Index OVR pour C, W ou D."""
    if not rows:
        return {}

    qual_mask = [
        float(r.get("toi_5v5_min", 0.0)) >= max(MIN_SKATER_TOI_5V5_MIN, TEAM_GP_TOI_FACTOR * float(r.get("team_gp", 30.0)))
        for r in rows
    ]

    z: dict[str, list[float]] = {
        "p1_60": _standardize_metric_map(rows, qual_mask, "p1_60", "toi_all_min", BAYESIAN_K_MINUTES["p1_60"]),
        "p_en_adj_60": _standardize_metric_map(rows, qual_mask, "p_en_adj_60", "toi_all_min", BAYESIAN_K_MINUTES["p_en_adj_60"]),
        "g_minus_ixg_60": _standardize_metric_map(rows, qual_mask, "g_minus_ixg_60", "toi_all_min", BAYESIAN_K_MINUTES["g_minus_ixg_60"]),
        "ixg_60": _standardize_metric_map(rows, qual_mask, "ixg_60", "toi_5v5_min", BAYESIAN_K_MINUTES["ixg_60"]),
        "xgf_pct_sva": _standardize_metric_map(rows, qual_mask, "xgf_pct_sva", "toi_5v5_min", BAYESIAN_K_MINUTES["xgf_pct"]),
        "cf_pct_sva": _standardize_metric_map(rows, qual_mask, "cf_pct_sva", "toi_5v5_min", BAYESIAN_K_MINUTES["cf_pct"]),
        "ihdcf_60": _standardize_metric_map(rows, qual_mask, "ihdcf_60", "toi_5v5_min", BAYESIAN_K_MINUTES["ihdcf_60"]),
        "oz_pct_edge": _standardize_metric_map(rows, qual_mask, "oz_pct_edge", "toi_5v5_min", BAYESIAN_K_MINUTES["oz_pct"]),
        "oz_minus_dz_edge": _standardize_metric_map(rows, qual_mask, "oz_minus_dz_edge", "toi_5v5_min", BAYESIAN_K_MINUTES["oz_minus_dz_edge"]),
        "xga_60_inv": _standardize_metric_map(rows, qual_mask, "xga_60", "toi_5v5_min", BAYESIAN_K_MINUTES["xga_60"], invert=True),
        "hdca_60_inv": _standardize_metric_map(rows, qual_mask, "hdca_60", "toi_5v5_min", BAYESIAN_K_MINUTES["hdca_60"], invert=True),
        "tka_minus_gva_60": _standardize_metric_map(rows, qual_mask, "tka_minus_gva_60", "toi_5v5_min", BAYESIAN_K_MINUTES["tka_minus_gva_60"]),
        "blk_60": _standardize_metric_map(rows, qual_mask, "blk_60", "toi_5v5_min", BAYESIAN_K_MINUTES["blk_60"]),
        "pen_net_60": _standardize_metric_map(rows, qual_mask, "pen_net_60", "toi_all_min", BAYESIAN_K_MINUTES["pen_net_60"]),
        "fo_net_60": _standardize_metric_map(rows, qual_mask, "fo_net_60", "toi_5v5_min", BAYESIAN_K_MINUTES["fo_net_60"]),
        "bursts_20_60": _standardize_metric_map(rows, qual_mask, "bursts_20_60", "toi_all_min", BAYESIAN_K_MINUTES["bursts_20_60"]),
        "top_speed": _standardize_metric_map(rows, qual_mask, "top_speed_mph", "toi_all_min", 0.0),
        "hardest_shot": _standardize_metric_map(rows, qual_mask, "hardest_shot_mph", "toi_all_min", 0.0),
        "hits_60": _standardize_metric_map(rows, qual_mask, "hits_60", "toi_5v5_min", BAYESIAN_K_MINUTES["hits_60"]),
        "ev_toi_gp": _standardize_metric_map(rows, qual_mask, "ev_toi_gp", "toi_5v5_min", 0.0),
        "st_toi_gp": _standardize_metric_map(rows, qual_mask, "st_toi_gp", "toi_all_min", 0.0),
        "dzs_pct": _standardize_metric_map(rows, qual_mask, "dzs_pct", "toi_5v5_min", BAYESIAN_K_MINUTES["dz_pct"]),
        "rapm_xgf": _standardize_metric_map(rows, qual_mask, "rapm_xgf_60", "toi_5v5_min", 0.0),
        "rapm_xga_saved": _standardize_metric_map(rows, qual_mask, "rapm_xga_saved_60", "toi_5v5_min", 0.0),
    }

    has_rapm_pp = sum(1 for r in rows if r.get("has_st_rapm_pp")) >= 3
    has_rapm_pk = sum(1 for r in rows if r.get("has_st_rapm_pk")) >= 3

    if has_rapm_pp:
        pp_mask = [
            ok and bool(r.get("has_st_rapm_pp")) and float(r.get("toi_pp_min", 0.0)) >= SPECIAL_TEAMS_MIN_TOI
            for ok, r in zip(qual_mask, rows)
        ]
        if sum(pp_mask) < 3:
            pp_mask = [bool(r.get("has_st_rapm_pp")) for r in rows]
        z_pp_raw = _standardize_metric_map(rows, pp_mask, "rapm_pp_xg_60", "toi_pp_min", 0.0)
        z["pp_eff"] = [
            special_team_effective_z(zv, float(r.get("toi_pp_min", 0.0))) if r.get("has_st_rapm_pp") else 0.0
            for zv, r in zip(z_pp_raw, rows)
        ]
    else:
        pp_mask = [ok and float(r.get("toi_pp_min", 0.0)) >= SPECIAL_TEAMS_MIN_TOI for ok, r in zip(qual_mask, rows)]
        if sum(pp_mask) < 3:
            pp_mask = qual_mask
        z_pp_raw = _standardize_metric_map(rows, pp_mask, "pp_xgf_60", "toi_pp_min", 0.0)
        z["pp_eff"] = [special_team_effective_z(zv, float(r.get("toi_pp_min", 0.0))) for zv, r in zip(z_pp_raw, rows)]

    if has_rapm_pk:
        pk_mask = [
            ok and bool(r.get("has_st_rapm_pk")) and float(r.get("toi_pk_min", 0.0)) >= SPECIAL_TEAMS_MIN_TOI
            for ok, r in zip(qual_mask, rows)
        ]
        if sum(pk_mask) < 3:
            pk_mask = [bool(r.get("has_st_rapm_pk")) for r in rows]
        z_pk_raw = _standardize_metric_map(rows, pk_mask, "rapm_pk_xga_saved_60", "toi_pk_min", 0.0)
        z["pk_eff"] = [
            special_team_effective_z(zv, float(r.get("toi_pk_min", 0.0))) if r.get("has_st_rapm_pk") else 0.0
            for zv, r in zip(z_pk_raw, rows)
        ]
    else:
        pk_mask = [ok and float(r.get("toi_pk_min", 0.0)) >= SPECIAL_TEAMS_MIN_TOI for ok, r in zip(qual_mask, rows)]
        if sum(pk_mask) < 3:
            pk_mask = qual_mask
        z_pk_raw = _standardize_metric_map(rows, pk_mask, "pk_xga_60", "toi_pk_min", 0.0, invert=True)
        z["pk_eff"] = [special_team_effective_z(zv, float(r.get("toi_pk_min", 0.0))) for zv, r in zip(z_pk_raw, rows)]

    n = len(rows)
    z_off, p_off = _restandardize_block([_weighted_sum(z, OFF_WEIGHTS[cohort], i) for i in range(n)], qual_mask)
    z_ctrl, p_ctrl = _restandardize_block([_weighted_sum(z, CTRL_WEIGHTS[cohort], i) for i in range(n)], qual_mask)
    z_def, p_def = _restandardize_block([_weighted_sum(z, DEF_WEIGHTS[cohort], i) for i in range(n)], qual_mask)
    z_det, p_det = _restandardize_block([_weighted_sum(z, DET_WEIGHTS[cohort], i) for i in range(n)], qual_mask)
    z_load, p_load = _restandardize_block([_weighted_sum(z, LOAD_WEIGHTS, i) for i in range(n)], qual_mask)

    w_ovr = OVR_WEIGHTS[cohort]
    raw_final = [
        w_ovr["off"] * z_off[i]
        + w_ovr["ctrl"] * z_ctrl[i]
        + w_ovr["def_"] * z_def[i]
        + w_ovr["det"] * z_det[i]
        + w_ovr["load"] * z_load[i]
        for i in range(n)
    ]
    z_final, p_final = _restandardize_block(raw_final, qual_mask)

    out: dict[int, dict[str, Any]] = {}
    for i, r in enumerate(rows):
        pid = int(r["nhl_id"])
        metric_pcts: dict[str, int | None] = {k: norm_cdf_pct(vals[i]) for k, vals in z.items()}
        if float(r.get("toi_pp_min", 0.0)) < SPECIAL_TEAMS_MIN_TOI:
            metric_pcts["pp_eff"] = None
        if float(r.get("toi_pk_min", 0.0)) < SPECIAL_TEAMS_MIN_TOI:
            metric_pcts["pk_eff"] = None

        out[pid] = {
            "index_ovr": ovr_from_z(z_final[i]),
            "cohort_pct": p_final[i],
            "z_final": round(z_final[i], 3),
            "blocks": {
                "off": {"z": round(z_off[i], 3), "pct": p_off[i], "g_vs_avg": goals_vs_avg_from_z(z_off[i], 7.5)},
                "ctrl": {"z": round(z_ctrl[i], 3), "pct": p_ctrl[i], "g_vs_avg": goals_vs_avg_from_z(z_ctrl[i], 6.5)},
                "def_": {"z": round(z_def[i], 3), "pct": p_def[i], "g_vs_avg": goals_vs_avg_from_z(z_def[i], 6.0)},
                "det": {"z": round(z_det[i], 3), "pct": p_det[i], "g_vs_avg": goals_vs_avg_from_z(z_det[i], 3.5)},
                "load": {"z": round(z_load[i], 3), "pct": p_load[i], "g_vs_avg": goals_vs_avg_from_z(z_load[i], 2.5)},
            },
            "metric_pcts": metric_pcts,
        }
    return out


def score_goalie_cohort(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Calcule les 4 blocs gardiens + percentiles individuels sur les 12 dimensions."""
    if not rows:
        return {}

    qual_mask = [float(r.get("goalie_xga_faced", 0.0)) >= MIN_GOALIE_XGA_COHORT for r in rows]
    k_g = GOALIE_BAYESIAN_K_XGA

    z: dict[str, list[float]] = {
        "gsax_60": _standardize_metric_map(rows, qual_mask, "gsax_60", "goalie_xga_faced", k_g),
        "dsv_pct": _standardize_metric_map(rows, qual_mask, "dsv_pct", "goalie_xga_faced", k_g),
        "sv_pct": _standardize_metric_map(rows, qual_mask, "sv_pct", "goalie_xga_faced", k_g, positive_only=True),
        "qs_pct": _standardize_metric_map(rows, qual_mask, "qs_pct", "goalie_xga_faced", k_g),
        "rbs_inv": _standardize_metric_map(rows, qual_mask, "rbs_pct", "goalie_xga_faced", k_g, invert=True),
        "close_sv_pct": _standardize_metric_map(rows, qual_mask, "close_sv_pct", "goalie_xga_faced", k_g, positive_only=True),
        "hd_sv_pct": _standardize_metric_map(rows, qual_mask, "hd_sv_pct", "goalie_xga_faced", k_g),
        "mr_sv_pct": _standardize_metric_map(rows, qual_mask, "mr_sv_pct", "goalie_xga_faced", k_g),
        "perim_sv_pct": _standardize_metric_map(rows, qual_mask, "perim_sv_pct", "goalie_xga_faced", k_g, positive_only=True),
        "rebound_ctrl": _standardize_metric_map(rows, qual_mask, "rebound_ctrl", "goalie_xga_faced", k_g),
        "xga_volume": _standardize_metric_map(rows, qual_mask, "goalie_xga_faced", "goalie_xga_faced", 0.0),
        "pk_sv_pct": _standardize_metric_map(rows, qual_mask, "pk_sv_pct", "goalie_xga_faced", k_g, positive_only=True),
    }

    n = len(rows)
    z_stop, p_stop = _restandardize_block([0.60 * z["gsax_60"][i] + 0.40 * z["dsv_pct"][i] for i in range(n)], qual_mask)
    z_cons, p_cons = _restandardize_block([0.60 * z["qs_pct"][i] + 0.40 * z["rbs_inv"][i] for i in range(n)], qual_mask)
    z_zone, p_zone = _restandardize_block([0.65 * z["hd_sv_pct"][i] + 0.35 * z["mr_sv_pct"][i] for i in range(n)], qual_mask)
    z_rebv, p_rebv = _restandardize_block([0.65 * z["rebound_ctrl"][i] + 0.35 * z["xga_volume"][i] for i in range(n)], qual_mask)

    w = OVR_WEIGHTS["G"]
    raw_final = [
        w["shot_stopping"] * z_stop[i]
        + w["consistency"] * z_cons[i]
        + w["zone_coverage"] * z_zone[i]
        + w["rebounds_volume"] * z_rebv[i]
        for i in range(n)
    ]
    z_final, p_final = _restandardize_block(raw_final, qual_mask)

    out: dict[int, dict[str, Any]] = {}
    for i, r in enumerate(rows):
        pid = int(r["nhl_id"])
        mp: dict[str, int | None] = {k: norm_cdf_pct(vals[i]) for k, vals in z.items()}
        if float(r.get("pk_sv_pct", 0.0)) <= 0.0:
            mp["pk_sv_pct"] = None
        out[pid] = {
            "index_ovr": ovr_from_z(z_final[i]),
            "cohort_pct": p_final[i],
            "z_final": round(z_final[i], 3),
            "blocks": {
                "shot_stopping": {"z": round(z_stop[i], 3), "pct": p_stop[i], "g_vs_avg": goals_vs_avg_from_z(z_stop[i], 8.5)},
                "consistency": {"z": round(z_cons[i], 3), "pct": p_cons[i], "g_vs_avg": goals_vs_avg_from_z(z_cons[i], 5.5)},
                "zone_coverage": {"z": round(z_zone[i], 3), "pct": p_zone[i], "g_vs_avg": goals_vs_avg_from_z(z_zone[i], 6.5)},
                "rebounds_volume": {"z": round(z_rebv[i], 3), "pct": p_rebv[i], "g_vs_avg": goals_vs_avg_from_z(z_rebv[i], 4.5)},
            },
            "metric_pcts": mp,
        }
    return out