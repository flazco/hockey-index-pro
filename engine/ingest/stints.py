from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import defaultdict
from typing import Any

import polars as pl

from engine.config import DATA_LAKE_DIR, SEASON_ID

STINT_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "period": pl.Int32,
    "start_sec": pl.Int32,
    "end_sec": pl.Int32,
    "duration_sec": pl.Int32,
    "home_team": pl.Utf8,
    "away_team": pl.Utf8,
    "home_skaters": pl.List(pl.Int64),
    "away_skaters": pl.List(pl.Int64),
    "home_goalie": pl.Int64,
    "away_goalie": pl.Int64,
    "home_skater_count": pl.Int32,
    "away_skater_count": pl.Int32,
    "strength_state": pl.Utf8,
    "is_5v5": pl.Boolean,
    "score_diff_home": pl.Int32,
    "home_zone_start": pl.Utf8,
    "home_cf": pl.Int32,
    "away_cf": pl.Int32,
    "home_gf": pl.Int32,
    "away_gf": pl.Int32,
}


def _invert_zone(zone: str | None) -> str:
    if zone == "O":
        return "D"
    if zone == "D":
        return "O"
    if zone == "N":
        return "N"
    return "F"


def build_game_stints(
    game_id: int,
    season: str,
    home_team: str,
    away_team: str,
    events: list[dict[str, Any]],
    shifts: list[dict[str, Any]],
    goalie_ids: set[int],
) -> list[dict[str, Any]]:
    """Reconstruit tous les stints sur glace d'un match à partir des shifts et événements."""
    if not shifts:
        return []

    shifts_by_per: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for sh in shifts:
        shifts_by_per[int(sh["period"])].append(sh)

    events_by_per: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        events_by_per[int(ev["period"])].append(ev)

    stints: list[dict[str, Any]] = []
    home_goals = 0
    away_goals = 0

    for period in sorted(shifts_by_per.keys()):
        p_shifts = shifts_by_per[period]
        p_events = sorted(events_by_per.get(period, []), key=lambda e: (e["period_sec"], e["event_id"]))

        # Indexation des mises au jeu (perspective équipe à domicile) et des tirs/buts
        faceoff_zone: dict[int, str] = {}
        shot_times: list[int] = []
        shot_rows: list[dict[str, Any]] = []
        goal_times: set[int] = set()

        for ev in p_events:
            sec = int(ev["period_sec"])
            if ev["type_key"] == "faceoff":
                zc = ev.get("zone_code")
                faceoff_zone[sec] = (zc if zc in {"O", "D", "N"} else "N") if ev["is_home_event"] else _invert_zone(zc)
            if ev["is_shot"]:
                shot_times.append(sec)
                shot_rows.append(ev)
            if ev["is_goal"]:
                goal_times.add(sec)

        # Balayage temporel (sweep-line) sur toutes les bornes de shifts et de buts
        deltas: dict[int, list[tuple[str, int, int]]] = defaultdict(list)
        boundaries: set[int] = set(goal_times)
        for sh in p_shifts:
            t0, t1 = int(sh["start_sec"]), int(sh["end_sec"])
            if t1 <= t0:
                continue
            tm, pid = str(sh["team"]), int(sh["player_id"])
            deltas[t0].append((tm, pid, 1))
            deltas[t1].append((tm, pid, -1))
            boundaries.add(t0)
            boundaries.add(t1)

        times = sorted(boundaries)
        if len(times) < 2:
            continue

        active_home: dict[int, int] = defaultdict(int)
        active_away: dict[int, int] = defaultdict(int)
        ev_cursor = 0
        n_shots = len(shot_times)

        for i in range(len(times) - 1):
            t0, t1 = times[i], times[i + 1]
            for tm, pid, d in deltas.get(t0, ()):
                if tm == home_team:
                    active_home[pid] += d
                    if active_home[pid] <= 0:
                        active_home.pop(pid, None)
                elif tm == away_team:
                    active_away[pid] += d
                    if active_away[pid] <= 0:
                        active_away.pop(pid, None)

            dur = t1 - t0
            if dur <= 0:
                continue

            h_on = sorted(active_home.keys())
            a_on = sorted(active_away.keys())
            h_sk = [pid for pid in h_on if pid not in goalie_ids]
            a_sk = [pid for pid in a_on if pid not in goalie_ids]
            h_g = [pid for pid in h_on if pid in goalie_ids]
            a_g = [pid for pid in a_on if pid in goalie_ids]

            # Attribution des tirs/buts appartenant à l'intervalle (t0, t1] (ou t=0 pour le 1er intervalle)
            next_cursor = bisect_right(shot_times, t1, lo=ev_cursor)
            home_cf = away_cf = home_gf = away_gf = 0
            for j in range(ev_cursor, next_cursor):
                se = shot_rows[j]
                if se["is_home_event"]:
                    home_cf += 1
                    if se["is_goal"]:
                        home_gf += 1
                else:
                    away_cf += 1
                    if se["is_goal"]:
                        away_gf += 1
            ev_cursor = next_cursor

            if h_sk or a_sk:
                stints.append(
                    {
                        "game_id": game_id,
                        "season": season,
                        "period": period,
                        "start_sec": t0,
                        "end_sec": t1,
                        "duration_sec": dur,
                        "home_team": home_team,
                        "away_team": away_team,
                        "home_skaters": h_sk,
                        "away_skaters": a_sk,
                        "home_goalie": h_g[0] if h_g else None,
                        "away_goalie": a_g[0] if a_g else None,
                        "home_skater_count": len(h_sk),
                        "away_skater_count": len(a_sk),
                        "strength_state": f"{len(h_sk)}v{len(a_sk)}",
                        "is_5v5": len(h_sk) == 5 and len(a_sk) == 5 and len(h_g) == 1 and len(a_g) == 1,
                        "score_diff_home": home_goals - away_goals,
                        "home_zone_start": faceoff_zone.get(t0, "F"),
                        "home_cf": home_cf,
                        "away_cf": away_cf,
                        "home_gf": home_gf,
                        "away_gf": away_gf,
                    }
                )

            home_goals += home_gf
            away_goals += away_gf

        # Sécurité : compter d'éventuels buts restants au-delà du dernier shift de la période
        while ev_cursor < n_shots:
            se = shot_rows[ev_cursor]
            if se["is_goal"]:
                if se["is_home_event"]:
                    home_goals += 1
                else:
                    away_goals += 1
            ev_cursor += 1

    return stints


def build_season_stints(season: str = SEASON_ID) -> dict[str, int]:
    """Génère data_lake/{season}/stints.parquet à partir des fichiers Parquet ingérés."""
    season_dir = DATA_LAKE_DIR / season
    games_df = pl.read_parquet(season_dir / "games.parquet")
    rosters_df = pl.read_parquet(season_dir / "rosters.parquet")
    events_df = pl.read_parquet(season_dir / "events.parquet")
    shifts_df = pl.read_parquet(season_dir / "shifts.parquet")

    goalie_ids = set(rosters_df.filter(pl.col("is_goalie"))["player_id"].unique().to_list())

    events_by_game: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in events_df.iter_rows(named=True):
        events_by_game[int(row["game_id"])].append(row)

    shifts_by_game: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in shifts_df.iter_rows(named=True):
        shifts_by_game[int(row["game_id"])].append(row)

    all_stints: list[dict[str, Any]] = []
    for g in games_df.iter_rows(named=True):
        gid = int(g["game_id"])
        all_stints.extend(
            build_game_stints(
                game_id=gid,
                season=season,
                home_team=g["home_team"],
                away_team=g["away_team"],
                events=events_by_game.get(gid, []),
                shifts=shifts_by_game.get(gid, []),
                goalie_ids=goalie_ids,
            )
        )

    stints_df = pl.DataFrame(all_stints, schema=STINT_SCHEMA)
    out_path = season_dir / "stints.parquet"
    stints_df.write_parquet(out_path, compression="zstd")

    n_5v5 = int(stints_df.filter(pl.col("is_5v5")).height)
    toi_5v5_min = round(float(stints_df.filter(pl.col("is_5v5"))["duration_sec"].sum() or 0) / 60.0, 1)
    return {
        "games": int(games_df.height),
        "total_stints": int(stints_df.height),
        "stints_5v5": n_5v5,
        "toi_5v5_min": toi_5v5_min,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build on-ice stints Parquet from shifts & PBP")
    parser.add_argument("--season", default=SEASON_ID, help="Saison NHL (ex: 20262027)")
    args = parser.parse_args()
    stats = build_season_stints(season=args.season)
    print(f"[{args.season}] Stints générés : {stats}")