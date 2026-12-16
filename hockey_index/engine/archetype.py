"""Classification déterministe de l'archétype tactique, du déploiement et du diagnostic Scouting DNA."""

from __future__ import annotations

from typing import Any

from hockey_index.config.weights import Cohort


def classify_deployment(
    cohort: Cohort,
    qoc_pct: int,
    oz_pct: float,
    env_xga_60: float = 2.75,
    ev_toi_gp: float = 0.0,
) -> str:
    """Étiquette de déploiement tactique unifiée (patineurs et gardiens)."""
    if cohort == "G":
        if env_xga_60 >= 2.95:
            return "HIGH-VOLUME WORKLOAD"
        if env_xga_60 <= 2.45:
            return "SHELTERED STRUCTURE"
        return "BALANCED ENVIRONMENT"

    if qoc_pct >= 55 and oz_pct >= 52.0:
        return "TOP-LINE WORKHORSE"
    if qoc_pct >= 55 and oz_pct < 52.0:
        return "SHUTDOWN MATCHUP"
    if qoc_pct < 55 and oz_pct >= 52.0:
        return "OFFENSIVE SHELTERED"
    if cohort == "D" and ev_toi_gp >= 17.5:
        return "TOP-4 BALANCED"
    if cohort in ("C", "W") and ev_toi_gp >= 14.0:
        return "TOP-6 BALANCED"
    return "DEPTH / SUPPORT"


def classify_archetype(
    cohort: Cohort,
    index_ovr: int,
    blocks: dict[str, dict[str, Any]],
    true_war_3y: float,
) -> str:
    """Détermine l'archétype tactique déterministe selon la cohorte et les sous-scores."""
    if cohort == "G":
        if index_ovr >= 80 or true_war_3y >= 2.8:
            return "Franchise Vezina Starter"
        if index_ovr >= 65 or true_war_3y >= 1.4:
            return "Quality NHL Starter"
        if index_ovr >= 50:
            return "Tandem / 1B Goaltender"
        return "Backup / Replacement"

    off_p = int(blocks["off"]["pct"])
    ctrl_p = int(blocks["ctrl"]["pct"])
    def_p = int(blocks["def_"]["pct"])

    if cohort == "D":
        if index_ovr >= 85:
            return "Franchise #1 Two-Way Defenseman"
        if off_p >= 78 and def_p >= 65:
            return "Top-Pair Two-Way Defenseman"
        if off_p >= 80 and index_ovr >= 60 and ctrl_p >= 45:
            return "Offensive Quarterback"
        if def_p >= 78 and ctrl_p >= 55:
            return "Shutdown Matchup Defenseman"
        if index_ovr >= 55:
            return "Top-4 Balanced Defenseman"
        if off_p >= 75:
            return "Offensive-Minded Depth Defenseman"
        return "Depth / Third-Pair Defenseman"

    role_noun = "Center" if cohort == "C" else "Winger"
    if index_ovr >= 88:
        return f"Generational Playdriving {role_noun}"
    if off_p >= 80 and def_p >= 72:
        return f"Two-Way First-Line {role_noun}"
    if off_p >= 82 and ctrl_p >= 75:
        return f"Dynamic Scoring {role_noun}"
    if def_p >= 80:
        return f"Shutdown Two-Way {role_noun}"
    if ctrl_p >= 75:
        return f"Possession Playdriving {role_noun}"
    if index_ovr >= 58:
        return f"Top-Six {role_noun}"
    return f"Middle-Six / Depth {role_noun}"


def build_scouting_dna_text(
    cohort: Cohort,
    index_ovr: int,
    ovr_ci: float,
    cohort_pct: int,
    deployment_tag: str,
    xgf_pct: float = 50.0,
    rel_xgf_pct: float = 0.0,
    hd_sv_pct: float = 83.0,
    rebound_ctrl: float = 0.0,
    true_war_3y: float = 0.0,
) -> str:
    """Produit le paragraphe exécutif Scouting DNA 100 % anglais, zéro emoji."""
    if cohort == "G":
        return (
            f"Grades at {index_ovr} OVR ({cohort_pct}th pct among G, CI +/-{ovr_ci:.1f}) with "
            f"{true_war_3y:+.1f} 3Y True WAR, {hd_sv_pct:.1f}% high-danger SV% and "
            f"{rebound_ctrl * 100:+.0f}% rebound control in {deployment_tag.lower()}."
        )

    return (
        f"Grades at {index_ovr} OVR ({cohort_pct}th pct among {cohort}, CI +/-{ovr_ci:.1f}) with "
        f"{xgf_pct:.1f}% 5v5 xGF ({rel_xgf_pct:+.1f}% RelTM) in {deployment_tag.lower()} usage."
    )