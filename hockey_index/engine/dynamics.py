"""Dynamiques de variance court terme (IRS), trajectoire structurelle (ITS) et WAR 5 ans."""

from __future__ import annotations
from hockey_index.config.seasons import season_short_label

from typing import Literal

import numpy as np

from hockey_index.config.weights import (
    GOALIE_AGE_CLIFF,
    IRS_HOT_THRESHOLD,
    IRS_REBOUND_THRESHOLD,
    IRS_WEIGHTS,
    ITS_WEIGHTS,
    ROOKIE_PREV_TOI_MIN,
    SKATER_AGE_CLIFF,
    Z_CLIP_ABS,
    Cohort,
)
from hockey_index.schemas.payload import IrsDynamics, ItsDynamics, TrajectoryPoint


def compute_irs(
    z_fin: float,
    z_oish: float,
    z_oisv: float,
    z_a2: float,
    pdo: float | None = None,
    sh_diff: float | None = None,
) -> IrsDynamics:
    """Indice de Regression Court Terme (IRS)."""
    raw = -(
        IRS_WEIGHTS["fin"] * float(np.clip(z_fin, -Z_CLIP_ABS, Z_CLIP_ABS))
        + IRS_WEIGHTS["oish"] * float(np.clip(z_oish, -Z_CLIP_ABS, Z_CLIP_ABS))
        + IRS_WEIGHTS["oisv"] * float(np.clip(z_oisv, -Z_CLIP_ABS, Z_CLIP_ABS))
        + IRS_WEIGHTS["a2"] * float(np.clip(z_a2, -Z_CLIP_ABS, Z_CLIP_ABS))
    )
    z_irs = round(float(np.clip(raw, -Z_CLIP_ABS, Z_CLIP_ABS)), 2)

    if z_irs >= IRS_REBOUND_THRESHOLD:
        status: Literal["DUE FOR REBOUND", "SUSTAINABLE", "RUNNING HOT"] = "DUE FOR REBOUND"
    elif z_irs <= IRS_HOT_THRESHOLD:
        status = "RUNNING HOT"
    else:
        status = "SUSTAINABLE"

    parts: list[str] = []
    if pdo is not None:
        parts.append(f"PDO {pdo:.3f}")
    if sh_diff is not None:
        parts.append(f"SH% {sh_diff:+.1f}% vs xSH%")
    note = " · ".join(parts) if parts else f"IRS {z_irs:+.2f} SD vs baseline"
    return IrsDynamics(z_score=z_irs, status=status, note=note)


def _age_curve_component(cohort: Cohort, age: int) -> float:
    """Composante d'âge structurelle normalisée dans [-2.0, +1.5] pour l'ITS."""
    cliff = GOALIE_AGE_CLIFF if cohort == "G" else SKATER_AGE_CLIFF
    if age <= 22:
        return 1.35
    if age <= 25:
        return 0.85
    if age <= 28:
        return 0.15
    if age <= cliff:
        return -0.35
    return max(-2.0, -0.55 - 0.35 * (age - cliff))


def compute_its(
    cohort: Cohort,
    age: int,
    z_process_delta: float,
    z_edge_delta: float,
    prev_season_toi_min: float,
    prev_2y_toi_min: float = 0.0,
    proj_slope: float | None = None,
) -> ItsDynamics:
    """
    Indice de Trajectoire Structurelle (ITS) :
      - Mode YEAR 1 uniquement si TOI_t-1 ET TOI_t-2 < 150 min.
      - AGING / DECLINE RISK strictement réservé aux joueurs >= 30 ans.
    """
    c_age = _age_curve_component(cohort, age)
    if max(prev_season_toi_min, prev_2y_toi_min) < ROOKIE_PREV_TOI_MIN:
        z_its = round(float(np.clip(c_age, -Z_CLIP_ABS, Z_CLIP_ABS)), 2)
        return ItsDynamics(z_score=z_its, mode="YEAR 1 (AGE CURVE)", label="YEAR 1 PROJECTION")

    raw = (
        ITS_WEIGHTS["process"] * float(np.clip(z_process_delta, -Z_CLIP_ABS, Z_CLIP_ABS))
        + ITS_WEIGHTS["edge"] * float(np.clip(z_edge_delta, -Z_CLIP_ABS, Z_CLIP_ABS))
        + ITS_WEIGHTS["age"] * c_age
    )
    z_its = round(float(np.clip(raw, -Z_CLIP_ABS, Z_CLIP_ABS)), 2)
    cliff = GOALIE_AGE_CLIFF if cohort == "G" else SKATER_AGE_CLIFF

    if proj_slope is not None and age >= cliff and proj_slope <= -0.35:
        z_its = round(min(z_its, max(-2.2, proj_slope * 0.55)), 2)
        lbl = "AGING / DECLINE RISK" if proj_slope <= -0.75 else "VETERAN PLATEAU"
        return ItsDynamics(z_score=z_its, mode="STANDARD", label=lbl)

    if z_its >= 0.75 and (proj_slope is None or proj_slope >= -0.25):
        lbl = "ASCENDING TRAJECTORY"
    elif z_its <= -0.75:
        lbl = "AGING / DECLINE RISK" if age >= 30 else "DOWNWARD TREND"
    else:
        lbl = "PRIME PLATEAU"
    return ItsDynamics(z_score=z_its, mode="STANDARD", label=lbl)


def _asymmetric_aging_step(cohort: Cohort, target_age: int) -> float:
    """Delta WAR annuel asymétrique : décroissance franche après 31 ans (patineur) / 32 ans (gardien)."""
    if cohort == "G":
        if target_age <= 26:
            return 0.20
        if target_age <= 30:
            return 0.04
        if target_age <= GOALIE_AGE_CLIFF:
            return -0.12
        return -0.24 - 0.08 * (target_age - GOALIE_AGE_CLIFF)

    if cohort == "D":
        if target_age <= 24:
            return 0.26
        if target_age <= 28:
            return 0.07
        if target_age <= SKATER_AGE_CLIFF:
            return -0.10
        return -0.24 - 0.09 * (target_age - SKATER_AGE_CLIFF)

    if target_age <= 23:
        return 0.28
    if target_age <= 26:
        return 0.09
    if target_age <= 29:
        return -0.05
    if target_age <= SKATER_AGE_CLIFF:
        return -0.16
    return -0.30 - 0.10 * (target_age - SKATER_AGE_CLIFF)


def build_war_trajectory_5y(
    cohort: Cohort,
    age: int,
    y24_war: float | None,
    y25_war: float | None,
    season_war: float,
    true_war_3y: float,
    ovr_ci: float,
) -> list[TrajectoryPoint]:
    """Construit la courbe 5 ans (24-25 -> 28-29P) avec cône P10-P90 et verrou vétéran."""
    cliff = GOALIE_AGE_CLIFF if cohort == "G" else SKATER_AGE_CLIFF
    is_veteran = age >= cliff

    if is_veteran:
        anchor = min(season_war, true_war_3y) if season_war < true_war_3y else (0.75 * true_war_3y + 0.25 * season_war)
        p27_raw = anchor * 0.90 + _asymmetric_aging_step(cohort, age + 1)
        p27 = round(min(season_war - 0.05, p27_raw) if season_war <= true_war_3y else p27_raw, 2)
        p28_raw = p27 * 0.90 + _asymmetric_aging_step(cohort, age + 2)
        p28 = round(min(p27 - 0.05, p28_raw), 2)
    else:
        p27 = round(true_war_3y * 0.92 + _asymmetric_aging_step(cohort, age + 1), 2)
        p28 = round(p27 * 0.92 + _asymmetric_aging_step(cohort, age + 2), 2)

    war_sd = max(0.35, min(1.35, ovr_ci / 4.2))
    return [
        TrajectoryPoint(season=season_short_label(offset=-2), war=round(y24_war, 2) if y24_war is not None else None),
        TrajectoryPoint(season=season_short_label(offset=-1), war=round(y25_war, 2) if y25_war is not None else None),
        TrajectoryPoint(season=season_short_label(offset=0), war=round(season_war, 2)),
        TrajectoryPoint(
            season=season_short_label(offset=1, projected=True),
            war=p27,
            p10=round(p27 - 1.15 * war_sd, 2),
            p90=round(p27 + 1.15 * war_sd, 2),
            projected=True,
        ),
        TrajectoryPoint(
            season=season_short_label(offset=2, projected=True),
            war=p28,
            p10=round(p28 - 1.55 * war_sd, 2),
            p90=round(p28 + 1.55 * war_sd, 2),
            projected=True,
        ),
    ]
