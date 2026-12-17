"""Grilles de pondération par cohorte (C, W, D, G), constantes bayésiennes et seuils."""

from __future__ import annotations

from typing import Literal

Cohort = Literal["C", "W", "D", "G"]

# Detection du poste effectif (Document 2 - Section 1)
CENTER_FO60_MIN = 15.0
HYBRID_CENTER_FO60_MIN = 8.0

# Seuils d'inclusion dans mu/sigma et garde-fous echantillon
MIN_SKATER_TOI_5V5_MIN = 100.0
TEAM_GP_TOI_FACTOR = 2.5
MIN_GOALIE_XGA_COHORT = 25.0
MIN_GOALIE_STARTS_FLAG = 10
CONFIDENCE_PRIOR_MIN = 300.0
ROOKIE_PREV_TOI_MIN = 150.0

# Bornes de standardisation et projection Index OVR
Z_CLIP_ABS = 3.0
OVR_BASE = 55.0
OVR_SCALE = 15.0
OVR_MIN = 10
OVR_MAX = 99
PCT_MIN = 1
PCT_MAX = 99

# Constantes de regression bayesienne k (minutes 5v5 pour patineurs, xGA pour gardiens)
BAYESIAN_K_MINUTES: dict[str, float] = {
    "cf_pct": 200.0,
    "xgf_pct": 200.0,
    "oz_pct": 200.0,
    "dz_pct": 200.0,
    "oz_minus_dz_edge": 200.0,
    "bursts_20_60": 200.0,
    "ixg_60": 300.0,
    "xga_60": 300.0,
    "hdca_60": 300.0,
    "ihdcf_60": 300.0,
    "rel_xgf_pct": 300.0,
    "p1_60": 500.0,
    "p_60": 500.0,
    "p_en_adj_60": 500.0,
    "pen_net_60": 500.0,
    "fo_net_60": 500.0,
    "tka_minus_gva_60": 500.0,
    "blk_60": 500.0,
    "hits_60": 500.0,
    "g_minus_ixg_60": 900.0,
}
GOALIE_BAYESIAN_K_XGA = 120.0

# Poids des 5 sous-scores patineurs par cohorte (somme = 1.00 par bloc)
OFF_WEIGHTS: dict[str, dict[str, float]] = {
    "C": {"p1_60": 0.40, "p_en_adj_60": 0.15, "g_minus_ixg_60": 0.25, "pp_eff": 0.20},
    "W": {"p1_60": 0.40, "p_en_adj_60": 0.15, "g_minus_ixg_60": 0.25, "pp_eff": 0.20},
    "D": {"p1_60": 0.40, "p_en_adj_60": 0.25, "g_minus_ixg_60": 0.10, "pp_eff": 0.25},
}

CTRL_WEIGHTS: dict[str, dict[str, float]] = {
    "C": {"ixg_60": 0.35, "xgf_pct_sva": 0.25, "rapm_xgf": 0.20, "ihdcf_60": 0.10, "oz_pct_edge": 0.10},
    "W": {"ixg_60": 0.35, "xgf_pct_sva": 0.25, "rapm_xgf": 0.20, "ihdcf_60": 0.10, "oz_pct_edge": 0.10},
    "D": {"ixg_60": 0.20, "xgf_pct_sva": 0.30, "rapm_xgf": 0.25, "cf_pct_sva": 0.10, "oz_minus_dz_edge": 0.15},
}

DEF_WEIGHTS: dict[str, dict[str, float]] = {
    "C": {"xga_60_inv": 0.35, "rapm_xga_saved": 0.25, "hdca_60_inv": 0.15, "pk_eff": 0.15, "tka_minus_gva_60": 0.10},
    "W": {"xga_60_inv": 0.35, "rapm_xga_saved": 0.25, "hdca_60_inv": 0.20, "pk_eff": 0.10, "tka_minus_gva_60": 0.10},
    "D": {
        "xga_60_inv": 0.30,
        "rapm_xga_saved": 0.25,
        "hdca_60_inv": 0.20,
        "pk_eff": 0.15,
        "blk_60": 0.05,
        "tka_minus_gva_60": 0.05,
    },
}

DET_WEIGHTS: dict[str, dict[str, float]] = {
    "C": {"pen_net_60": 0.35, "fo_net_60": 0.25, "bursts_20_60": 0.25, "top_speed": 0.15},
    "W": {"pen_net_60": 0.40, "bursts_20_60": 0.30, "top_speed": 0.15, "hits_60": 0.15},
    "D": {"pen_net_60": 0.35, "bursts_20_60": 0.25, "hardest_shot": 0.20, "hits_60": 0.20},
}

LOAD_WEIGHTS: dict[str, float] = {
    "ev_toi_gp": 0.65,
    "st_toi_gp": 0.15,
    "dzs_pct": 0.20,
}

# Ponderation finale vers Index OVR (somme = 1.00 par cohorte)
OVR_WEIGHTS: dict[Cohort, dict[str, float]] = {
    # Calibration empirique V3.4 (compromis r?gularis? OOT t->t+1 + ?quilibre two-way)
    "C": {"off": 0.34, "ctrl": 0.18, "def_": 0.18, "det": 0.10, "load": 0.20},
    "W": {"off": 0.38, "ctrl": 0.20, "def_": 0.12, "det": 0.11, "load": 0.19},
    "D": {"off": 0.24, "ctrl": 0.24, "def_": 0.25, "det": 0.09, "load": 0.18},
    "G": {"shot_stopping": 0.45, "consistency": 0.20, "zone_coverage": 0.20, "rebounds_volume": 0.15},
}

# Dynamiques IRS (variance court terme) et ITS (trajectoire structurelle)
IRS_WEIGHTS: dict[str, float] = {"fin": 0.35, "oish": 0.30, "oisv": 0.20, "a2": 0.15}
IRS_REBOUND_THRESHOLD = 1.00
IRS_HOT_THRESHOLD = -1.00

ITS_WEIGHTS: dict[str, float] = {"process": 0.45, "edge": 0.30, "age": 0.25}
SKATER_AGE_CLIFF = 31
GOALIE_AGE_CLIFF = 32

# Multi-saison RAPM et 3Y True WAR
RAPM_SEASON_WEIGHTS: tuple[float, float, float] = (1.0, 0.60, 0.30)
WAR_3Y_WEIGHTS: tuple[float, float, float] = (0.50, 0.33, 0.17)