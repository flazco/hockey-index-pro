"""Point d'entrée CLI Hockey Index Pro V2 (< 80 lignes)."""

from __future__ import annotations

import argparse
from pathlib import Path

from engine.config import DATA_LAKE_DIR, SEASON_ID
from hockey_index.engine.builder import build_v2_artifact


def _print_spotcheck(artifact: dict) -> None:
    s = artifact["summary"]
    sz_kb = (DATA_LAKE_DIR / artifact["season"] / "player_cards_v2.json").stat().st_size / 1024.0
    print(f"\n[HI PRO V2 - {artifact['season']}] {s['total_players']} profils audites QA (0 erreur) | {sz_kb:.0f} Ko")
    print(f"  Cohortes : C={s['cohorts']['C']} | W={s['cohorts']['W']} | D={s['cohorts']['D']} | G={s['cohorts']['G']}")
    print(f"  Contrats : {s['contract_match_stats']}")

    by_name = {f"{p['identity']['first_name']} {p['identity']['last_name']}": p for p in artifact["players"]}
    for name in ("Connor McDavid", "David Pastrnak", "Sebastian Aho", "Connor Hellebuyck"):
        p = by_name.get(name)
        if not p:
            continue
        ident, ov, log = p["identity"], p["overview"], p["full_log"]
        comps = ", ".join(f"{c['name']} ({c['similarity_pct']}%, ${c['cap_hit_m']:.2f}M)" for c in log["style_comps"])
        print(
            f"\n  OVR {ov['index_ovr']:>2} ({ov['cohort_pct']}th {ident['cohort']}) | "
            f"{name} ({ident['team_code']} {ident['effective_pos']} | {ident['nationality_iso3']} | {' '.join(ident['line_tags'])})"
        )
        print(f"    WAR 3Y : {ov['true_war_3y']:+.2f} | IRS : {ov['irs_dynamics']['status']} ({ov['irs_dynamics']['z_score']:+.2f}) | ITS : {ov['its_dynamics']['label']}")
        print(f"    Cap    : ${ov['valuation_3y']['cap_hit_m']:.2f}M | Fair : ${ov['valuation_3y']['fair_value_m']:.2f}M | ELC={ov['valuation_3y']['is_elc']}")
        print(f"    Comps  : {comps}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build & audit Hockey Index Pro V2 Triptyque payload")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--publish", action="store_true", help="Publie aussi dans web/public/data/player_cards_v2.json")
    args = parser.parse_args()

    artifact = build_v2_artifact(season=args.season, publish_web=args.publish)
    _print_spotcheck(artifact)
    if args.publish:
        pub_path = Path("web") / "public" / "data" / "player_cards_v2.json"
        print(f"\n[Publication V2 OK] -> {pub_path}")


if __name__ == "__main__":
    main()