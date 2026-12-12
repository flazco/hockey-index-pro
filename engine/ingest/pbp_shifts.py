from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Any

import polars as pl
from bs4 import BeautifulSoup

from engine.config import DATA_LAKE_DIR, NHL_TEAMS, SEASON_ID
from engine.ingest.nhl_client import NHLClient

SHOT_EVENTS = {"goal", "shot-on-goal", "missed-shot", "blocked-shot"}
TRACKED_EVENTS = SHOT_EVENTS | {
    "faceoff",
    "hit",
    "giveaway",
    "takeaway",
    "penalty",
    "stoppage",
}
POS_MAP = {"C": "C", "L": "LW", "LW": "LW", "R": "RW", "RW": "RW", "D": "D", "G": "G"}

GAME_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "game_date": pl.Utf8,
    "away_team": pl.Utf8,
    "home_team": pl.Utf8,
    "away_score": pl.Int32,
    "home_score": pl.Int32,
    "period_type": pl.Utf8,
    "shift_source": pl.Utf8,
}

ROSTER_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "team": pl.Utf8,
    "player_id": pl.Int64,
    "name": pl.Utf8,
    "pos": pl.Utf8,
    "is_goalie": pl.Boolean,
    "sweater": pl.Int32,
    "headshot": pl.Utf8,
}

EVENT_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "event_id": pl.Int64,
    "period": pl.Int32,
    "period_sec": pl.Int32,
    "game_sec": pl.Int32,
    "type_key": pl.Utf8,
    "is_shot": pl.Boolean,
    "is_goal": pl.Boolean,
    "event_team": pl.Utf8,
    "is_home_event": pl.Boolean,
    "situation_code": pl.Utf8,
    "strength_state": pl.Utf8,
    "home_skaters": pl.Int32,
    "away_skaters": pl.Int32,
    "is_empty_net": pl.Boolean,
    "score_diff_for": pl.Int32,
    "shooter_id": pl.Int64,
    "goalie_id": pl.Int64,
    "shot_type": pl.Utf8,
    "zone_code": pl.Utf8,
    "x_raw": pl.Float64,
    "y_raw": pl.Float64,
    "x_norm": pl.Float64,
    "y_norm": pl.Float64,
    "shot_distance": pl.Float64,
    "shot_angle": pl.Float64,
    "prev_event_type": pl.Utf8,
    "prev_same_team": pl.Boolean,
    "dt_since_prev": pl.Int32,
    "dist_from_prev": pl.Float64,
    "is_rebound": pl.Boolean,
    "is_rush": pl.Boolean,
}

SHIFT_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "team": pl.Utf8,
    "player_id": pl.Int64,
    "period": pl.Int32,
    "start_sec": pl.Int32,
    "end_sec": pl.Int32,
    "duration_sec": pl.Int32,
}


def parse_mmss(clock: str | None) -> int:
    """Convertit 'MM:SS' en secondes écoulées."""
    if not clock or ":" not in clock:
        return 0
    parts = clock.strip().split(":")
    try:
        return int(parts[0]) * 60 + int(parts[1])
    except ValueError:
        return 0


def parse_situation_code(code: str | None, is_home_event: bool) -> tuple[int, int, str, bool]:
    """Décode situationCode NHL ('AG_AS_HS_HG', ex: '1551' = 5v5 avec deux gardiens)."""
    if not code or len(code) != 4 or not code.isdigit():
        return 5, 5, "5v5", False
    away_g, away_s, home_s, home_g = int(code[0]), int(code[1]), int(code[2]), int(code[3])
    if is_home_event:
        state = f"{home_s}v{away_s}"
        empty_net = away_g == 0
    else:
        state = f"{away_s}v{home_s}"
        empty_net = home_g == 0
    return home_s, away_s, state, empty_net


def normalize_coords(
    x_raw: float | None,
    y_raw: float | None,
    is_home_event: bool,
    home_defending_side: str | None,
) -> tuple[float | None, float | None, float | None, float | None]:
    """Normalise (x, y) pour que l'équipe attaquante tire toujours vers la cage (+89, 0)."""
    if x_raw is None or y_raw is None:
        return None, None, None, None

    if home_defending_side == "left":
        attacks_pos_x = is_home_event
    elif home_defending_side == "right":
        attacks_pos_x = not is_home_event
    else:
        attacks_pos_x = x_raw >= 0

    x_norm = float(x_raw) if attacks_pos_x else -float(x_raw)
    y_norm = float(y_raw) if attacks_pos_x else -float(y_raw)

    dx = 89.0 - x_norm
    dist = round(math.hypot(dx, y_norm), 2)
    angle = round(math.degrees(math.atan2(abs(y_norm), dx)), 2)
    return x_norm, y_norm, dist, angle


def extract_roster_spots(pbp: dict[str, Any], season: str) -> list[dict[str, Any]]:
    """Extrait l'alignement officiel d'un match (noms, postes normalisés, gardiens, portraits)."""
    game_id = int(pbp["id"])
    home_id = int(pbp["homeTeam"]["id"])
    home_abbrev = pbp["homeTeam"]["abbrev"]
    away_abbrev = pbp["awayTeam"]["abbrev"]

    rows: list[dict[str, Any]] = []
    for spot in pbp.get("rosterSpots", []):
        pid = spot.get("playerId")
        tid = spot.get("teamId")
        if pid is None or tid is None:
            continue
        fn = spot.get("firstName")
        ln = spot.get("lastName")
        first = fn.get("default", "") if isinstance(fn, dict) else str(fn or "")
        last = ln.get("default", "") if isinstance(ln, dict) else str(ln or "")
        name = f"{first} {last}".strip() or f"Player {pid}"
        pos = POS_MAP.get(str(spot.get("positionCode") or "C").upper(), "C")
        rows.append(
            {
                "game_id": game_id,
                "season": season,
                "team": home_abbrev if int(tid) == home_id else away_abbrev,
                "player_id": int(pid),
                "name": name,
                "pos": pos,
                "is_goalie": pos == "G",
                "sweater": int(spot.get("sweaterNumber") or 0),
                "headshot": str(spot.get("headshot") or ""),
            }
        )
    return rows


def extract_pbp_events(pbp: dict[str, Any], season: str) -> list[dict[str, Any]]:
    """Extrait les événements structurés et les features séquentielles pré-tir d'un match."""
    game_id = int(pbp["id"])
    home_id = int(pbp["homeTeam"]["id"])
    home_abbrev = pbp["homeTeam"]["abbrev"]
    away_abbrev = pbp["awayTeam"]["abbrev"]

    rows: list[dict[str, Any]] = []
    home_goals = 0
    away_goals = 0

    prev_period = 0
    prev_sec = 0
    prev_type: str | None = None
    prev_team: str | None = None
    prev_x: float | None = None
    prev_y: float | None = None

    for play in pbp.get("plays", []):
        type_key = play.get("typeDescKey", "")
        if type_key not in TRACKED_EVENTS:
            continue

        pdesc = play.get("periodDescriptor") or {}
        period = int(pdesc.get("number") or 1)
        if pdesc.get("periodType") == "SO":
            continue

        period_sec = parse_mmss(play.get("timeInPeriod"))
        game_sec = (period - 1) * 1200 + period_sec

        details = play.get("details") or {}
        owner_id = details.get("eventOwnerTeamId")
        is_home_ev = (int(owner_id) == home_id) if owner_id is not None else False
        event_team = home_abbrev if is_home_ev else (away_abbrev if owner_id is not None else "")

        score_diff_for = (home_goals - away_goals) if is_home_ev else (away_goals - home_goals)
        sit_code = str(play.get("situationCode") or "")
        home_s, away_s, strength, is_en = parse_situation_code(sit_code, is_home_ev)

        x_raw = details.get("xCoord")
        y_raw = details.get("yCoord")
        x_norm, y_norm, dist, angle = normalize_coords(
            float(x_raw) if x_raw is not None else None,
            float(y_raw) if y_raw is not None else None,
            is_home_ev,
            play.get("homeTeamDefendingSide"),
        )

        same_period = prev_period == period and prev_type is not None
        dt_prev = (period_sec - prev_sec) if same_period else None
        prev_same = (prev_team == event_team and bool(event_team)) if same_period else False
        dist_prev: float | None = None
        if same_period and prev_x is not None and prev_y is not None and x_raw is not None and y_raw is not None:
            dist_prev = round(math.hypot(float(x_raw) - prev_x, float(y_raw) - prev_y), 2)

        is_shot = type_key in SHOT_EVENTS
        is_goal = type_key == "goal"
        is_rebound = bool(
            is_shot
            and same_period
            and dt_prev is not None
            and 0 <= dt_prev <= 3
            and prev_type in {"shot-on-goal", "missed-shot", "blocked-shot"}
            and prev_same
        )
        is_rush = bool(
            is_shot
            and same_period
            and dt_prev is not None
            and 0 <= dt_prev <= 4
            and prev_x is not None
            and x_raw is not None
            and (prev_x * float(x_raw) < 0 or abs(prev_x) < 25)
        )

        shooter_id = details.get("scoringPlayerId") if is_goal else details.get("shootingPlayerId")
        goalie_id = details.get("goalieInNetId")

        rows.append(
            {
                "game_id": game_id,
                "season": season,
                "event_id": int(play.get("eventId") or 0),
                "period": period,
                "period_sec": period_sec,
                "game_sec": game_sec,
                "type_key": type_key,
                "is_shot": is_shot,
                "is_goal": is_goal,
                "event_team": event_team,
                "is_home_event": is_home_ev,
                "situation_code": sit_code,
                "strength_state": strength,
                "home_skaters": home_s,
                "away_skaters": away_s,
                "is_empty_net": is_en,
                "score_diff_for": score_diff_for,
                "shooter_id": int(shooter_id) if shooter_id is not None else None,
                "goalie_id": int(goalie_id) if goalie_id is not None else None,
                "shot_type": details.get("shotType"),
                "zone_code": details.get("zoneCode"),
                "x_raw": float(x_raw) if x_raw is not None else None,
                "y_raw": float(y_raw) if y_raw is not None else None,
                "x_norm": x_norm,
                "y_norm": y_norm,
                "shot_distance": dist,
                "shot_angle": angle,
                "prev_event_type": prev_type if same_period else None,
                "prev_same_team": prev_same,
                "dt_since_prev": dt_prev,
                "dist_from_prev": dist_prev,
                "is_rebound": is_rebound,
                "is_rush": is_rush,
            }
        )

        if is_goal:
            if is_home_ev:
                home_goals += 1
            else:
                away_goals += 1

        if type_key == "stoppage":
            prev_type = None
        else:
            prev_period = period
            prev_sec = period_sec
            prev_type = type_key
            prev_team = event_team
            prev_x = float(x_raw) if x_raw is not None else None
            prev_y = float(y_raw) if y_raw is not None else None

    return rows


def parse_shifts_api(raw_shifts: list[dict[str, Any]], game_id: int, season: str) -> list[dict[str, Any]]:
    """Parse la réponse shiftcharts JSON (en filtrant les marqueurs d'événements typeCode != 517)."""
    rows: list[dict[str, Any]] = []
    for s in raw_shifts:
        if s.get("typeCode") not in (None, 517):
            continue
        start_sec = parse_mmss(s.get("startTime"))
        end_sec = parse_mmss(s.get("endTime"))
        dur = parse_mmss(s.get("duration")) or max(0, end_sec - start_sec)
        if dur <= 0 or end_sec <= start_sec:
            continue
        pid = s.get("playerId")
        if pid is None:
            continue
        rows.append(
            {
                "game_id": game_id,
                "season": season,
                "team": str(s.get("teamAbbrev") or ""),
                "player_id": int(pid),
                "period": int(s.get("period") or 1),
                "start_sec": start_sec,
                "end_sec": end_sec,
                "duration_sec": dur,
            }
        )
    return rows


def parse_shifts_html_fallback(
    html_text: str,
    game_id: int,
    season: str,
    team_abbrev: str,
    sweater_to_pid: dict[int, int],
) -> list[dict[str, Any]]:
    """Fallback HTML officiel NHL (TH/TV) si l'API shiftcharts renvoie une liste vide."""
    soup = BeautifulSoup(html_text, "lxml")
    rows: list[dict[str, Any]] = []
    current_pid: int | None = None

    for tr in soup.find_all("tr"):
        heading = tr.find("td", class_=re.compile("playerHeading"))
        if heading:
            m = re.match(r"^\s*(\d+)\s+", heading.get_text(" ", strip=True))
            current_pid = sweater_to_pid.get(int(m.group(1))) if m else None
            continue

        if current_pid is None:
            continue
        cls = " ".join(tr.get("class") or [])
        if "oddColor" not in cls and "evenColor" not in cls:
            continue

        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(tds) < 5:
            continue

        per_txt = tds[1].upper()
        period = 4 if per_txt == "OT" else (int(per_txt) if per_txt.isdigit() else 0)
        if period == 0:
            continue

        start_sec = parse_mmss(tds[2].split("/")[0])
        end_sec = parse_mmss(tds[3].split("/")[0])
        dur = parse_mmss(tds[4]) or max(0, end_sec - start_sec)
        if dur <= 0 or end_sec <= start_sec:
            continue

        rows.append(
            {
                "game_id": game_id,
                "season": season,
                "team": team_abbrev,
                "player_id": current_pid,
                "period": period,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "duration_sec": dur,
            }
        )
    return rows


def discover_completed_games(client: NHLClient, season: str) -> list[dict[str, Any]]:
    """Liste dédupliquée de tous les matchs de saison régulière terminés (gameType=2)."""
    seen: dict[int, dict[str, Any]] = {}
    for team in sorted(NHL_TEAMS.keys()):
        for g in client.get_club_schedule(team, season):
            gid = int(g.get("id", 0))
            if g.get("gameType") != 2 or g.get("gameState") not in {"OFF", "FINAL"}:
                continue
            if gid not in seen:
                seen[gid] = {
                    "game_id": gid,
                    "season": season,
                    "game_date": str(g.get("gameDate", "")),
                    "away_team": g["awayTeam"]["abbrev"],
                    "home_team": g["homeTeam"]["abbrev"],
                    "away_score": int(g["awayTeam"].get("score", 0)),
                    "home_score": int(g["homeTeam"].get("score", 0)),
                    "period_type": str((g.get("gameOutcome") or {}).get("lastPeriodType", "REG")),
                }
    return sorted(seen.values(), key=lambda x: (x["game_date"], x["game_id"]))


def _upsert_parquet(path: Path, new_df: pl.DataFrame, key_col: str = "game_id") -> pl.DataFrame:
    if path.exists():
        old_df = pl.read_parquet(path)
        new_ids = new_df[key_col].unique().to_list()
        merged = pl.concat([old_df.filter(~pl.col(key_col).is_in(new_ids)), new_df], how="vertical")
    else:
        merged = new_df
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.write_parquet(path, compression="zstd")
    return merged


def ingest_season(season: str = SEASON_ID, limit: int | None = None) -> dict[str, int]:
    """Ingère incrémentalement les nouveaux matchs terminés vers data_lake/{season}/."""
    out_dir = DATA_LAKE_DIR / season
    games_path = out_dir / "games.parquet"
    rosters_path = out_dir / "rosters.parquet"
    events_path = out_dir / "events.parquet"
    shifts_path = out_dir / "shifts.parquet"

    existing_ids: set[int] = set()
    if games_path.exists() and rosters_path.exists():
        existing_ids = set(pl.read_parquet(games_path, columns=["game_id"])["game_id"].to_list())

    with NHLClient() as client:
        all_done = discover_completed_games(client, season)
        todo = [g for g in all_done if g["game_id"] not in existing_ids]
        if limit is not None:
            todo = todo[:limit]

        print(f"[{season}] {len(all_done)} matchs terminés | {len(existing_ids)} déjà indexés | {len(todo)} à ingérer")
        if not todo:
            return {"new_games": 0, "new_rosters": 0, "new_events": 0, "new_shifts": 0}

        new_games: list[dict[str, Any]] = []
        new_rosters: list[dict[str, Any]] = []
        new_events: list[dict[str, Any]] = []
        new_shifts: list[dict[str, Any]] = []

        for idx, g in enumerate(todo, start=1):
            gid = g["game_id"]
            pbp = client.get_play_by_play(gid)
            ros_rows = extract_roster_spots(pbp, season)
            ev_rows = extract_pbp_events(pbp, season)

            raw_sh = client.get_shifts_api(gid)
            sh_rows = parse_shifts_api(raw_sh, gid, season)
            shift_src = "api"

            if not sh_rows:
                home_map = {r["sweater"]: r["player_id"] for r in ros_rows if r["team"] == g["home_team"] and r["sweater"] > 0}
                away_map = {r["sweater"]: r["player_id"] for r in ros_rows if r["team"] == g["away_team"] and r["sweater"] > 0}
                th_html = client.get_shift_report_html(season, gid, is_home=True)
                tv_html = client.get_shift_report_html(season, gid, is_home=False)
                if th_html:
                    sh_rows.extend(parse_shifts_html_fallback(th_html, gid, season, g["home_team"], home_map))
                if tv_html:
                    sh_rows.extend(parse_shifts_html_fallback(tv_html, gid, season, g["away_team"], away_map))
                shift_src = "html" if sh_rows else "missing"

            new_games.append({**g, "shift_source": shift_src})
            new_rosters.extend(ros_rows)
            new_events.extend(ev_rows)
            new_shifts.extend(sh_rows)

            if idx % 15 == 0 or idx == len(todo):
                print(
                    f"  -> {idx}/{len(todo)} | {gid} ({g['away_team']}@{g['home_team']}) "
                    f"| {len(ros_rows)} ros | {len(ev_rows)} ev | {len(sh_rows)} shifts ({shift_src})"
                )

    _upsert_parquet(games_path, pl.DataFrame(new_games, schema=GAME_SCHEMA))
    _upsert_parquet(rosters_path, pl.DataFrame(new_rosters, schema=ROSTER_SCHEMA))
    _upsert_parquet(events_path, pl.DataFrame(new_events, schema=EVENT_SCHEMA))
    _upsert_parquet(shifts_path, pl.DataFrame(new_shifts, schema=SHIFT_SCHEMA))

    return {
        "new_games": len(new_games),
        "new_rosters": len(new_rosters),
        "new_events": len(new_events),
        "new_shifts": len(new_shifts),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest NHL PBP, Rosters & Shifts to Parquet Data Lake")
    parser.add_argument("--season", default=SEASON_ID, help="Saison NHL (ex: 20262027)")
    parser.add_argument("--limit", type=int, default=None, help="Limiter le nombre de nouveaux matchs")
    args = parser.parse_args()
    summary = ingest_season(season=args.season, limit=args.limit)
    print(f"Terminé : {summary}")