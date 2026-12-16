from __future__ import annotations

import argparse
import time
from collections import defaultdict
from datetime import date
from typing import Any

import httpx
import polars as pl

from engine.config import DATA_LAKE_DIR, NHL_TEAMS, SEASON_ID

NHL_API_BASE = "https://api-web.nhle.com/v1"


def _compute_age(birth_date_str: str | None, ref_date: date | None = None) -> int:
    if not birth_date_str:
        return 26
    try:
        bd = date.fromisoformat(birth_date_str[:10])
    except ValueError:
        return 26
    today = ref_date or date.today()
    years = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
    return max(17, min(48, years))


def _fmt_height(inches: int | None) -> str:
    if not inches or inches <= 0:
        return "—"
    return f"{inches // 12}'{inches % 12}\""


def _get_json(client: httpx.Client, url: str, retries: int = 3) -> dict[str, Any]:
    for attempt in range(retries):
        try:
            resp = client.get(url)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429:
                time.sleep(0.8 * (attempt + 1))
                continue
        except httpx.HTTPError:
            time.sleep(0.4 * (attempt + 1))
    return {}


def fetch_season_player_meta(season: str = SEASON_ID, pause_sec: float = 0.04) -> pl.DataFrame:
    """
    Télécharge et consolide la bio officielle (roster) et le box-score complet (club-stats)
    pour l'ensemble des 32 équipes NHL, avec agrégation propre pour les joueurs échangés.
    """
    bio_by_pid: dict[int, dict[str, Any]] = {}
    skater_acc: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "gp": 0,
            "goals": 0,
            "assists": 0,
            "points": 0,
            "plus_minus": 0,
            "pim": 0,
            "pp_goals": 0,
            "sh_goals": 0,
            "gw_goals": 0,
            "shots": 0,
            "toi_total_sec": 0.0,
            "fo_num": 0.0,
            "fo_den": 0.0,
        }
    )
    goalie_acc: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "gp": 0,
            "gs": 0,
            "wins": 0,
            "losses": 0,
            "otl": 0,
            "shutouts": 0,
            "shots_against": 0,
            "saves": 0,
            "goals_against": 0,
            "toi_total_sec": 0.0,
        }
    )

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        for team in sorted(NHL_TEAMS.keys()):
            # 1. Roster officiel (bio complète)
            roster_data = _get_json(client, f"{NHL_API_BASE}/roster/{team}/{season}")
            for grp in ("forwards", "defensemen", "goalies"):
                for p in roster_data.get(grp, []) or []:
                    pid = int(p.get("id", 0))
                    if pid <= 0:
                        continue
                    bio_by_pid[pid] = {
                        "team_roster": team,
                        "sweater": int(p["sweaterNumber"]) if p.get("sweaterNumber") is not None else 0,
                        "shoots": str(p.get("shootsCatches") or "—"),
                        "height_in": int(p.get("heightInInches") or 0),
                        "height_str": _fmt_height(p.get("heightInInches")),
                        "weight_lbs": int(p.get("weightInPounds") or 0),
                        "birth_date": str(p.get("birthDate") or ""),
                        "age": _compute_age(p.get("birthDate")),
                        "country": str(p.get("birthCountry") or ""),
                        "headshot": str(p.get("headshot") or ""),
                    }
            time.sleep(pause_sec)

            # 2. Club stats officielles (saison régulière = /2)
            stats_data = _get_json(client, f"{NHL_API_BASE}/club-stats/{team}/{season}/2")
            for s in stats_data.get("skaters", []) or []:
                pid = int(s.get("playerId", 0))
                if pid <= 0:
                    continue
                gp = int(s.get("gamesPlayed") or 0)
                avg_toi = float(s.get("avgTimeOnIcePerGame") or 0.0)
                acc = skater_acc[pid]
                acc["gp"] += gp
                acc["goals"] += int(s.get("goals") or 0)
                acc["assists"] += int(s.get("assists") or 0)
                acc["points"] += int(s.get("points") or 0)
                acc["plus_minus"] += int(s.get("plusMinus") or 0)
                acc["pim"] += int(s.get("penaltyMinutes") or 0)
                acc["pp_goals"] += int(s.get("powerPlayGoals") or 0)
                acc["sh_goals"] += int(s.get("shorthandedGoals") or 0)
                acc["gw_goals"] += int(s.get("gameWinningGoals") or 0)
                acc["shots"] += int(s.get("shots") or 0)
                acc["toi_total_sec"] += gp * avg_toi
                if s.get("faceoffWinPctg") is not None and gp > 0:
                    acc["fo_num"] += float(s["faceoffWinPctg"]) * gp
                    acc["fo_den"] += gp
                if pid not in bio_by_pid and s.get("headshot"):
                    bio_by_pid[pid] = {
                        "team_roster": team,
                        "sweater": 0,
                        "shoots": "—",
                        "height_in": 0,
                        "height_str": "—",
                        "weight_lbs": 0,
                        "birth_date": "",
                        "age": 26,
                        "country": "",
                        "headshot": str(s.get("headshot") or ""),
                    }

            for g in stats_data.get("goalies", []) or []:
                pid = int(g.get("playerId", 0))
                if pid <= 0:
                    continue
                acc = goalie_acc[pid]
                acc["gp"] += int(g.get("gamesPlayed") or 0)
                acc["gs"] += int(g.get("gamesStarted") or 0)
                acc["wins"] += int(g.get("wins") or 0)
                acc["losses"] += int(g.get("losses") or 0)
                acc["otl"] += int(g.get("overtimeLosses") or 0)
                acc["shutouts"] += int(g.get("shutouts") or 0)
                acc["shots_against"] += int(g.get("shotsAgainst") or 0)
                acc["saves"] += int(g.get("saves") or 0)
                acc["goals_against"] += int(g.get("goalsAgainst") or 0)
                acc["toi_total_sec"] += float(g.get("timeOnIce") or 0.0)
            time.sleep(pause_sec)

    all_pids = sorted(set(bio_by_pid.keys()) | set(skater_acc.keys()) | set(goalie_acc.keys()))
    rows: list[dict[str, Any]] = []

    for pid in all_pids:
        bio = bio_by_pid.get(pid, {})
        is_g = pid in goalie_acc and pid not in skater_acc
        if is_g:
            ga = goalie_acc[pid]
            gp = ga["gp"]
            sa = ga["shots_against"]
            sv = ga["saves"]
            toi_sec = ga["toi_total_sec"]
            sv_pct = round(sv / sa, 4) if sa > 0 else 0.0
            gaa = round((ga["goals_against"] * 3600.0) / toi_sec, 2) if toi_sec > 0 else 0.0
            rows.append(
                {
                    "player_id": pid,
                    "is_goalie_meta": True,
                    "sweater": int(bio.get("sweater", 0)),
                    "age": int(bio.get("age", 26)),
                    "shoots": str(bio.get("shoots", "—")),
                    "height_str": str(bio.get("height_str", "—")),
                    "weight_lbs": int(bio.get("weight_lbs", 0)),
                    "country": str(bio.get("country", "")),
                    "headshot": str(bio.get("headshot", "")),
                    "gp": gp,
                    "goals": 0,
                    "assists": 0,
                    "points": 0,
                    "plus_minus": 0,
                    "pim": 0,
                    "pp_goals": 0,
                    "sh_goals": 0,
                    "shots": 0,
                    "sh_pct": 0.0,
                    "toi_pg_min": round((toi_sec / max(1, gp)) / 60.0, 2),
                    "fo_pct": 0.0,
                    "g_gs": ga["gs"],
                    "g_wins": ga["wins"],
                    "g_losses": ga["losses"],
                    "g_otl": ga["otl"],
                    "g_shutouts": ga["shutouts"],
                    "g_sa": sa,
                    "g_ga": ga["goals_against"],
                    "g_sv_pct": sv_pct,
                    "g_gaa": gaa,
                }
            )
        else:
            sk = skater_acc.get(pid)
            gp = sk["gp"] if sk else 0
            shots = sk["shots"] if sk else 0
            goals = sk["goals"] if sk else 0
            toi_sec = sk["toi_total_sec"] if sk else 0.0
            fo_pct = round(100.0 * (sk["fo_num"] / sk["fo_den"]), 1) if sk and sk["fo_den"] > 0 else 0.0
            rows.append(
                {
                    "player_id": pid,
                    "is_goalie_meta": False,
                    "sweater": int(bio.get("sweater", 0)),
                    "age": int(bio.get("age", 26)),
                    "shoots": str(bio.get("shoots", "—")),
                    "height_str": str(bio.get("height_str", "—")),
                    "weight_lbs": int(bio.get("weight_lbs", 0)),
                    "country": str(bio.get("country", "")),
                    "headshot": str(bio.get("headshot", "")),
                    "gp": gp,
                    "goals": goals,
                    "assists": sk["assists"] if sk else 0,
                    "points": sk["points"] if sk else 0,
                    "plus_minus": sk["plus_minus"] if sk else 0,
                    "pim": sk["pim"] if sk else 0,
                    "pp_goals": sk["pp_goals"] if sk else 0,
                    "sh_goals": sk["sh_goals"] if sk else 0,
                    "shots": shots,
                    "sh_pct": round(100.0 * goals / shots, 1) if shots > 0 else 0.0,
                    "toi_pg_min": round((toi_sec / max(1, gp)) / 60.0, 2) if gp > 0 else 0.0,
                    "fo_pct": fo_pct,
                    "g_gs": 0,
                    "g_wins": 0,
                    "g_losses": 0,
                    "g_otl": 0,
                    "g_shutouts": 0,
                    "g_sa": 0,
                    "g_ga": 0,
                    "g_sv_pct": 0.0,
                    "g_gaa": 0.0,
                }
            )

    df = pl.DataFrame(rows)
    out_dir = DATA_LAKE_DIR / season
    out_dir.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_dir / "player_meta.parquet", compression="zstd")
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch official NHL rosters & club-stats into player_meta.parquet")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    args = parser.parse_args()

    meta_df = fetch_season_player_meta(season=args.season)
    sk_cnt = meta_df.filter(~pl.col("is_goalie_meta")).height
    g_cnt = meta_df.filter(pl.col("is_goalie_meta")).height
    print(f"\n[Player Meta NHL — {args.season}] {meta_df.height} fiches consolidées ({sk_cnt} patineurs, {g_cnt} gardiens)")
    top5 = meta_df.filter(~pl.col("is_goalie_meta")).sort("points", descending=True).head(5)
    for r in top5.iter_rows(named=True):
        print(
            f"  #{r['sweater']:2d} pid={r['player_id']} | {r['age']}y {r['height_str']} {r['weight_lbs']}lb ({r['shoots']}) | "
            f"{r['gp']}GP {r['goals']}G-{r['assists']}A-{r['points']}P | {r['toi_pg_min']:.1f} TOI/GP"
        )