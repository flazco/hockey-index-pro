"""Audit de calibration V2 : corrélation t->t+1, Top/Bottom par poste et profils ingrats."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from engine.config import DATA_LAKE_DIR, SEASON_ID


def _corr(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 5:
        return 0.0
    return float(np.corrcoef(np.array(xs, dtype=float), np.array(ys, dtype=float))[0, 1])


def _war_by_season(player: dict, season_lbl: str) -> float | None:
    for pt in player["overview"]["war_trajectory_5y"]:
        if pt["season"] == season_lbl:
            return pt["war"]
    return None


def _fmt_row(p: dict) -> str:
    i, ov, sg = p["identity"], p["overview"], p["sample_guard"]
    name = f"{i['first_name']} {i['last_name']}"
    vol = f"{sg['goalie_xga_faced']:.0f}xGA" if i["cohort"] == "G" else f"{sg['toi_5v5_min']:.0f}m"
    return (
        f"OVR {ov['index_ovr']:>2} | {name:<22} ({i['team_code']} {i['effective_pos']:<4} {i['age']}y) "
        f"| 3Y {ov['true_war_3y']:+.1f} | 26-27 {ov['season_war']:+.1f} | {vol:>6} | {ov['its_dynamics']['label']}"
    )


def run_audit(season: str = SEASON_ID, top_n: int = 10) -> None:
    path = DATA_LAKE_DIR / season / "player_cards_v2.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    players = data["players"]

    print(f"\n================ AUDIT CALIBRATION HI PRO ({season}) ================")
    print(f"Total joueurs audites : {len(players)}")

    # 1. Backtest correlation t -> t+1
    p24_25_x, p24_25_y = [], []
    p25_26_x, p25_26_y = [], []
    ovr_next_x, ovr_next_y = [], []
    for p in players:
        w24 = _war_by_season(p, "24-25")
        w25 = _war_by_season(p, "25-26")
        w26 = p["overview"]["season_war"]
        if w24 is not None and w25 is not None:
            p24_25_x.append(w24)
            p24_25_y.append(w25)
        if w25 is not None:
            p25_26_x.append(w25)
            p25_26_y.append(w26)
            ovr_next_x.append(p["overview"]["index_ovr"])
            ovr_next_y.append(w25)

    print("\n[1] BACKTEST STABILITE & CORRELATION (t -> t+1)")
    print(f"  WAR 24-25 -> 25-26 : r = {_corr(p24_25_x, p24_25_y):.3f} (n={len(p24_25_x)})")
    print(f"  WAR 25-26 -> 26-27 : r = {_corr(p25_26_x, p25_26_y):.3f} (n={len(p25_26_x)})")
    print(f"  OVR 26-27 vs WAR25 : r = {_corr(ovr_next_x, ovr_next_y):.3f} (n={len(ovr_next_x)})")

    # 2. Top N & Bottom N qualifies par cohorte
    print(f"\n[2] TOP {top_n} & BOTTOM {top_n} PAR COHORTE (QUALIFIES)")
    for coh in ("C", "W", "D", "G"):
        qual = [
            p for p in players
            if p["identity"]["cohort"] == coh and not p["sample_guard"]["low_sample_flag"]
        ]
        qual.sort(key=lambda x: (x["overview"]["index_ovr"], x["overview"]["true_war_3y"]), reverse=True)
        print(f"\n  --- COHORTE {coh} (n={len(qual)} qualifies) ---")
        print("  TOP :")
        for p in qual[:top_n]:
            print("    ", _fmt_row(p))
        print("  BOTTOM :")
        for p in qual[-top_n:]:
            print("    ", _fmt_row(p))

    # 3. Profils ingrats (stress tests de credibilite)
    print("\n[3] STRESS-TEST PROFILS INGRATS")
    shutdown_d = [
        p for p in players
        if p["identity"]["cohort"] == "D"
        and p["sample_guard"]["toi_5v5_min"] >= 300
        and int(p["full_log"]["production_table"].get("PTS", 99)) <= 10
    ]
    shutdown_d.sort(key=lambda x: x["overview"]["index_ovr"], reverse=True)

    dz_centers = [
        p for p in players
        if p["identity"]["cohort"] == "C"
        and p["sample_guard"]["toi_5v5_min"] >= 250
        and float(p["role_dna"]["usage_quadrant_or_landscape"].get("oz_pct", 50)) <= 43.0
    ]
    dz_centers.sort(key=lambda x: x["overview"]["index_ovr"], reverse=True)

    rookies = [p for p in players if p["sample_guard"]["low_sample_flag"] and p["sample_guard"]["games_played"] >= 6]
    rookies.sort(key=lambda x: x["overview"]["index_ovr"], reverse=True)

    bad_def_g = [
        p for p in players
        if p["identity"]["cohort"] == "G"
        and not p["sample_guard"]["low_sample_flag"]
        and float(p["role_dna"]["usage_quadrant_or_landscape"].get("env_xga_60", 0)) >= 2.95
    ]
    bad_def_g.sort(key=lambda x: x["overview"]["index_ovr"], reverse=True)

    vet_anomalies = [
        p for p in players
        if p["identity"]["age"] >= 33
        and p["overview"]["its_dynamics"]["label"] == "ASCENDING TRAJECTORY"
    ]

    for title, bucket in (
        ("Defenseurs shutdown (<=10 pts, >=300m 5v5)", shutdown_d[:5]),
        ("Centres zone defensive (OZ% <=43%, >=250m)", dz_centers[:5]),
        ("Recrues / Low Sample (6+ GP, flag actif)", rookies[:5]),
        ("Gardiens derriere mauvaise defense (xGA/60 >= 2.95)", bad_def_g[:5]),
    ):
        print(f"\n  * {title} :")
        for p in bucket:
            print("    ", _fmt_row(p))

    print(f"\n  * Anomalies veterans 33+ en ASCENDING TRAJECTORY : {len(vet_anomalies)}")
    for p in vet_anomalies[:5]:
        print("    ", _fmt_row(p))


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest & stress-test Hockey Index Pro V2")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--top", type=int, default=10, help="Nombre de joueurs en Top/Bottom (ex: 25)")
    args = parser.parse_args()
    run_audit(season=args.season, top_n=args.top)


if __name__ == "__main__":
    main()