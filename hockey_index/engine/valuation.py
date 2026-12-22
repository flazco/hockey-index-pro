"""Valorisation contractuelle ($M, Surplus 3 ans, ELC), Style Comps complets et géométrie WOWY."""

from __future__ import annotations
from hockey_index.config.seasons import season_short_label

import math
from typing import Any

import numpy as np

from hockey_index.config.tokens import WOWY_MIN_LABEL_GAP_PX
from hockey_index.config.weights import Cohort
from hockey_index.schemas.payload import (
    StyleCompItem,
    TrajectoryPoint,
    Valuation3Y,
    WowyDumbbellItem,
    YearlyValuation,
)

DEFAULT_MIN_SALARY_M = 0.85
DEFAULT_DOLLARS_PER_WAR_M = 2.05
ELC_MAX_CAP_M = 1.05
ELC_MAX_AGE = 24


def compute_fair_value_m(war_84: float, cohort: Cohort) -> float:
    """Calcule la valeur marchande annuelle ($M) sur la base du WAR projeté 84 MJ."""
    if war_84 <= 0.0:
        return DEFAULT_MIN_SALARY_M
    is_g = cohort == "G"
    d_per_war = DEFAULT_DOLLARS_PER_WAR_M * (0.78 if is_g else 1.0)
    base_val = DEFAULT_MIN_SALARY_M + war_84 * d_per_war
    star_premium = (0.08 if is_g else 0.09) * (max(0.0, war_84 - 3.0) ** 2)
    return round(min(18.5, max(DEFAULT_MIN_SALARY_M, base_val + star_premium)), 2)


def detect_elc(age: int, cap_hit_m: float, expiry_status: str, explicit_elc: bool = False) -> bool:
    """Détecte un contrat d'entrée (ELC) : <= 23 ans dans la fourchette ELC ou 24 ans RFA."""
    if explicit_elc:
        return True
    if cap_hit_m <= 0.0:
        return False
    if age <= 23 and 0.70 <= cap_hit_m <= ELC_MAX_CAP_M:
        return True
    return age <= ELC_MAX_AGE and cap_hit_m <= ELC_MAX_CAP_M and str(expiry_status or "").upper() in ("RFA", "")


def build_valuation_3y(
    cohort: Cohort,
    age: int,
    true_war_3y: float,
    trajectory: list[TrajectoryPoint],
    cap_hit_m: float,
    cap_hit_net_m: float,
    years_left: int,
    expiry_year: int,
    expiry_status: str,
    clause: str,
    salary_cap_m: float,
    explicit_elc: bool = False,
) -> Valuation3Y:
    """Construit le bloc contractuel unique SSOT (mêmes arrondis sur Slides 01 et 03)."""
    p27_war = next((pt.war for pt in trajectory if pt.season == "27-28P" and pt.war is not None), true_war_3y)
    p28_war = next((pt.war for pt in trajectory if pt.season == "28-29P" and pt.war is not None), p27_war)

    fv_26 = compute_fair_value_m(true_war_3y, cohort)
    fv_27 = compute_fair_value_m(p27_war, cohort)
    fv_28 = compute_fair_value_m(p28_war, cohort)

    eff_cap = round(max(0.0, cap_hit_net_m if cap_hit_net_m > 0 else cap_hit_m), 2)
    raw_cap = round(max(0.0, cap_hit_m), 2)
    cap_pct = round(100.0 * raw_cap / max(1.0, salary_cap_m), 1) if raw_cap > 0 else 0.0
    surplus = round(fv_26 - eff_cap, 2) if eff_cap > 0 else 0.0
    is_elc = detect_elc(age, raw_cap, expiry_status, explicit_elc=explicit_elc)

    yearly: list[YearlyValuation] = []
    for idx, (season_lbl, fv_y) in enumerate([(season_short_label(offset=0), fv_26), (season_short_label(offset=1), fv_27), (season_short_label(offset=2), fv_28)]):
        signed = eff_cap > 0 and idx < max(1, years_left)
        ch_y = eff_cap if signed else 0.0
        yearly.append(
            YearlyValuation(
                season=season_lbl,
                fair_value_m=fv_y,
                cap_hit_m=ch_y,
                surplus_m=round(fv_y - ch_y, 2) if signed else None,
                signed=signed,
            )
        )

    return Valuation3Y(
        cap_hit_m=raw_cap,
        cap_hit_net_m=eff_cap,
        cap_pct=cap_pct,
        fair_value_m=fv_26,
        surplus_m=surplus,
        value_3y_m=round(fv_26 + fv_27 + fv_28, 1),
        years_left=max(0, int(years_left)),
        expiry_year=max(0, int(expiry_year)),
        expiry_status=str(expiry_status or ""),
        clause=str(clause or ""),
        is_elc=is_elc,
        yearly=yearly,
    )


def compute_style_comps_v2(
    cohort: Cohort,
    players: list[dict[str, Any]],
    top_k: int = 3,
) -> dict[int, list[StyleCompItem]]:
    """Comparables de style (60 % Cosinus + 40 % WAR) filtrés sur Cap Hit > 0."""
    if len(players) < 2:
        return {int(p["nhl_id"]): [] for p in players}

    feats = np.array([p["style_vector"] for p in players], dtype=np.float64)
    wars = np.array([float(p["true_war_3y"]) for p in players], dtype=np.float64)
    mu = np.mean(feats, axis=0)
    sd = np.where(np.std(feats, axis=0) > 1e-6, np.std(feats, axis=0), 1.0)
    z = (feats - mu) / sd
    norms = np.linalg.norm(z, axis=1, keepdims=True)
    norms = np.where(norms > 1e-6, norms, 1.0)
    cos_mat = (z / norms) @ (z / norms).T

    sigma_war = 1.35 if cohort == "G" else 1.75
    eligible_idx = [i for i, p in enumerate(players) if p.get("qualified", True) and float(p.get("cap_hit_m", 0.0)) > 0.0]

    out: dict[int, list[StyleCompItem]] = {}
    for i, p in enumerate(players):
        cands: list[tuple[float, StyleCompItem]] = []
        for j in eligible_idx:
            if i == j:
                continue
            cos_01 = 0.5 * (float(cos_mat[i, j]) + 1.0)
            lvl_01 = math.exp(-0.5 * ((float(wars[i] - wars[j]) / sigma_war) ** 2))
            hybrid = 0.60 * cos_01 + 0.40 * lvl_01
            sim_pct = int(round(max(55.0, min(99.0, 42.0 + 57.0 * hybrid))))
            other = players[j]
            cands.append(
                (
                    hybrid,
                    StyleCompItem(
                        nhl_id=int(other["nhl_id"]),
                        name=str(other["name"]),
                        team_code=str(other["team_code"]),
                        ovr=int(other["index_ovr"]),
                        true_war_3y=round(float(other["true_war_3y"]), 1),
                        cap_hit_m=round(float(other["cap_hit_m"]), 2),
                        similarity_pct=sim_pct,
                    ),
                )
            )
        cands.sort(key=lambda x: x[0], reverse=True)
        out[int(p["nhl_id"])] = [item for _, item in cands[:top_k]]
    return out


def layout_wowy_dumbbells(
    raw_rows: list[dict[str, Any]],
    chart_left_px: float = 104.0,
    chart_right_px: float = 416.0,
) -> list[WowyDumbbellItem]:
    """Calcule la géométrie WOWY anti-chevauchement (écart minimal 28 px)."""
    if not raw_rows:
        return []

    vals = [42.0, 58.0]
    for r in raw_rows:
        vals.append(float(r["tog_xgf_pct"]))
        if r.get("player_wo_xgf_pct") is not None:
            vals.append(float(r["player_wo_xgf_pct"]))
        if r.get("mate_wo_xgf_pct") is not None:
            vals.append(float(r["mate_wo_xgf_pct"]))

    min_x = max(25.0, math.floor((min(vals) - 4.0) / 5.0) * 5.0)
    max_x = min(75.0, math.ceil((max(vals) + 4.0) / 5.0) * 5.0)
    span = max(15.0, max_x - min_x)

    def to_px(v: float) -> float:
        clamped = max(min_x, min(max_x, v))
        return round(chart_left_px + ((clamped - min_x) / span) * (chart_right_px - chart_left_px), 1)

    items: list[WowyDumbbellItem] = []
    for r in raw_rows:
        tog_x = to_px(float(r["tog_xgf_pct"]))
        p_wo = r.get("player_wo_xgf_pct")
        m_wo = r.get("mate_wo_xgf_pct")
        p_x = to_px(float(p_wo)) if p_wo is not None else None
        m_x = to_px(float(m_wo)) if m_wo is not None else None

        p_off_y, m_off_y = -11, 15
        if p_x is not None and m_x is not None and abs(p_x - m_x) < WOWY_MIN_LABEL_GAP_PX:
            p_off_y, m_off_y = -13, 16

        items.append(
            WowyDumbbellItem(
                mate_name=str(r["mate_name"]),
                tog_min=int(r["tog_min"]),
                tog_xgf_pct=round(float(r["tog_xgf_pct"]), 1),
                player_wo_xgf_pct=round(float(p_wo), 1) if p_wo is not None else None,
                mate_wo_xgf_pct=round(float(m_wo), 1) if m_wo is not None else None,
                tog_x_px=tog_x,
                player_wo_x_px=p_x,
                mate_wo_x_px=m_x,
                player_wo_offset_y=p_off_y,
                mate_wo_offset_y=m_off_y,
            )
        )
    return items
