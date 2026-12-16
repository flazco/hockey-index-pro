"""Attribution du poste effectif (C/W/D/G), statuts de ligne et garde-fous d'échantillon."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Literal

from hockey_index.config.weights import (
    CENTER_FO60_MIN,
    CONFIDENCE_PRIOR_MIN,
    HYBRID_CENTER_FO60_MIN,
    MIN_GOALIE_STARTS_FLAG,
    MIN_SKATER_TOI_5V5_MIN,
    Cohort,
)

EffectivePos = Literal["C", "LW", "RW", "C/LW", "C/RW", "LD", "RD", "G"]


@dataclass(frozen=True)
class CohortAssignment:
    cohort: Cohort
    effective_pos: EffectivePos
    fo_5v5_per_60: float


def resolve_cohort_and_pos(
    raw_pos: str,
    shoots_catches: str,
    fo_5v5_total: float,
    toi_5v5_min: float,
) -> CohortAssignment:
    """
    Applique la règle stricte des 4 cohortes (Document 2 - Section 1) :
      - C : Attaquant avec FO/60 à 5v5 >= 15.0
      - W : Attaquant < 15.0 FO/60 ; étiquette hybride C/LW ou C/RW entre 8.0 et 14.9
      - D : Tous défenseurs (LD/RD selon côté déclaré ou tir)
      - G : Tous gardiens
    """
    pos = str(raw_pos or "C").strip().upper()
    hand = str(shoots_catches or "L").strip().upper()
    fo60 = (60.0 * fo_5v5_total / toi_5v5_min) if toi_5v5_min >= 5.0 else 0.0

    if pos == "G":
        return CohortAssignment("G", "G", 0.0)

    if pos in ("D", "LD", "RD"):
        eff_d: EffectivePos = "RD" if (pos == "RD" or (pos == "D" and hand == "R")) else "LD"
        return CohortAssignment("D", eff_d, round(fo60, 2))

    # Attaquants (C, LW, RW, L, R, F)
    wing_side: Literal["LW", "RW"] = "RW" if (pos in ("RW", "R") or (pos not in ("LW", "L") and hand == "R")) else "LW"

    # Si l'echantillon 5v5 est trop faible pour juger les mises en jeu, on respecte le poste API
    if toi_5v5_min < 20.0:
        if pos == "C":
            return CohortAssignment("C", "C", round(fo60, 2))
        return CohortAssignment("W", wing_side, round(fo60, 2))

    if fo60 >= CENTER_FO60_MIN:
        return CohortAssignment("C", "C", round(fo60, 2))

    if fo60 >= HYBRID_CENTER_FO60_MIN:
        hybrid: EffectivePos = "C/RW" if wing_side == "RW" else "C/LW"
        return CohortAssignment("W", hybrid, round(fo60, 2))

    return CohortAssignment("W", wing_side, round(fo60, 2))


def assign_line_tags_by_team(players: list[dict[str, Any]]) -> dict[int, list[str]]:
    """
    Calcule les statuts de ligne (L1..L4, D1..D3, G1/G2, PP1/PP2, PK1/PK2)
    exclusivement au sein du club actuel du joueur.
    """
    by_team: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in players:
        by_team[str(p["team_code"])].append(p)

    tags_by_pid: dict[int, list[str]] = {}
    for _team, roster in by_team.items():
        # Classement EV TOI/GP par groupe positionnel
        fwds = sorted([p for p in roster if p["cohort"] in ("C", "W")], key=lambda x: x["ev_toi_gp"], reverse=True)
        defs = sorted([p for p in roster if p["cohort"] == "D"], key=lambda x: x["ev_toi_gp"], reverse=True)
        glis = sorted([p for p in roster if p["cohort"] == "G"], key=lambda x: x.get("goalie_starts", 0), reverse=True)

        pp_skaters = sorted(
            [p for p in roster if p["cohort"] != "G" and p.get("pp_toi_gp", 0.0) >= 0.75],
            key=lambda x: x.get("pp_toi_gp", 0.0),
            reverse=True,
        )
        pk_skaters = sorted(
            [p for p in roster if p["cohort"] != "G" and p.get("pk_toi_gp", 0.0) >= 0.65],
            key=lambda x: x.get("pk_toi_gp", 0.0),
            reverse=True,
        )

        pp1_ids = {int(p["nhl_id"]) for p in pp_skaters[:5]}
        pp2_ids = {int(p["nhl_id"]) for p in pp_skaters[5:10]}
        pk1_ids = {int(p["nhl_id"]) for p in pk_skaters[:4]}
        pk2_ids = {int(p["nhl_id"]) for p in pk_skaters[4:8]}

        for idx, p in enumerate(fwds):
            pid = int(p["nhl_id"])
            line_idx = min(4, (idx // 3) + 1)
            tags = [f"L{line_idx}"]
            if pid in pp1_ids:
                tags.append("PP1")
            elif pid in pp2_ids:
                tags.append("PP2")
            if pid in pk1_ids:
                tags.append("PK1")
            elif pid in pk2_ids:
                tags.append("PK2")
            tags_by_pid[pid] = tags

        for idx, p in enumerate(defs):
            pid = int(p["nhl_id"])
            pair_idx = min(3, (idx // 2) + 1)
            tags = [f"D{pair_idx}"]
            if pid in pp1_ids:
                tags.append("PP1")
            elif pid in pp2_ids:
                tags.append("PP2")
            if pid in pk1_ids:
                tags.append("PK1")
            elif pid in pk2_ids:
                tags.append("PK2")
            tags_by_pid[pid] = tags

        for idx, p in enumerate(glis):
            pid = int(p["nhl_id"])
            tags_by_pid[pid] = ["G1"] if idx == 0 else ["G2"]

    return tags_by_pid


def compute_sample_guard(
    cohort: Cohort,
    toi_5v5_min: float,
    games_played: int,
    goalie_starts: int = 0,
    goalie_xga_faced: float = 0.0,
) -> dict[str, Any]:
    """Calcule le score de fiabilité C = n / (n + 300) et le drapeau LOW SAMPLE."""
    if cohort == "G":
        n_eff = max(0.0, goalie_xga_faced * 7.5)
        low_sample = goalie_starts < MIN_GOALIE_STARTS_FLAG
    else:
        n_eff = max(0.0, toi_5v5_min)
        low_sample = toi_5v5_min < MIN_SKATER_TOI_5V5_MIN

    confidence = round(n_eff / (n_eff + CONFIDENCE_PRIOR_MIN), 3) if n_eff > 0 else 0.0
    return {
        "toi_5v5_min": round(max(0.0, toi_5v5_min), 1),
        "games_played": int(max(0, games_played)),
        "goalie_starts": int(max(0, goalie_starts)),
        "goalie_xga_faced": round(max(0.0, goalie_xga_faced), 1),
        "confidence_score": confidence,
        "low_sample_flag": bool(low_sample),
    }


def cohort_display_name(cohort: Cohort) -> str:
    """Libellé dynamique de cohorte pour les sous-titres du Gradeboard."""
    return {"C": "NHL CENTERS", "W": "NHL WINGERS", "D": "NHL DEFENSEMEN", "G": "NHL GOALIES"}[cohort]