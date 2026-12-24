"""Hockey-Reference & Multi-Decade NHL Historical Bridge for Vault 1924.

Builds a committed local cache (`data/seeds/vault_1924_hr_cache.json`) combining:
  1. Polite Hockey-Reference HTML parsing (or local drop-in HTML in `data/raw/hockey_ref/`).
  2. Verified Bruins Single-Season Records & Career Point Shares baseline.
  3. Complete 103-season franchise ledger (`records.nhl.com/site/api/franchise-season-results`).
  4. Real Boston Bruins On-This-Day game scores across 30+ seasons (`api-web.nhle.com`).

GitHub Actions reads the committed cache without ever hitting Hockey-Reference directly.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SEED_DIR = ROOT / "data" / "seeds"
RAW_HR_DIR = ROOT / "data" / "raw" / "hockey_ref"
CACHE_PATH = SEED_DIR / "vault_1924_hr_cache.json"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
API_HEADERS = {
    "User-Agent": "FLAZCO-HockeyIndexPro/4.2 (+https://github.com/flazco/hockey-index-pro)",
    "Accept": "application/json",
}

# ---------------------------------------------------------------------------
# Verified Baseline: Boston Bruins Single-Season Records & Point Shares (HR)
# ---------------------------------------------------------------------------
BASELINE_SINGLE_SEASON: dict[str, list[dict[str, Any]]] = {
    "skater_goals": [
        {"rank": 1, "player": "Phil Esposito", "season": "1970-71", "value": "76", "note": "NHL single-season record at the time"},
        {"rank": 2, "player": "Phil Esposito", "season": "1973-74", "value": "68", "note": "Hart & Art Ross Trophy season"},
        {"rank": 3, "player": "Phil Esposito", "season": "1971-72", "value": "66", "note": "Stanley Cup championship season"},
        {"rank": 4, "player": "David Pastrnak", "season": "2022-23", "value": "61", "note": "Modern era BOS record (Active)", "active": True},
        {"rank": 5, "player": "Phil Esposito", "season": "1974-75", "value": "61", "note": "5th consecutive 55+ goal year"},
    ],
    "skater_assists": [
        {"rank": 1, "player": "Bobby Orr", "season": "1970-71", "value": "102", "note": "First 100-assist season in NHL history"},
        {"rank": 2, "player": "Adam Oates", "season": "1992-93", "value": "97", "note": "Franchise record by a forward"},
        {"rank": 3, "player": "Bobby Orr", "season": "1973-74", "value": "90", "note": "Norris Trophy #7"},
        {"rank": 4, "player": "Bobby Orr", "season": "1974-75", "value": "89", "note": "Art Ross & Norris #8"},
        {"rank": 5, "player": "Bobby Orr", "season": "1969-70", "value": "87", "note": "First defenseman to win Art Ross"},
    ],
    "skater_points": [
        {"rank": 1, "player": "Phil Esposito", "season": "1970-71", "value": "152", "note": "76G-76A in 78 GP"},
        {"rank": 2, "player": "Phil Esposito", "season": "1973-74", "value": "145", "note": "68G-77A in 78 GP"},
        {"rank": 3, "player": "Adam Oates", "season": "1992-93", "value": "142", "note": "45G-97A in 84 GP"},
        {"rank": 4, "player": "Bobby Orr", "season": "1970-71", "value": "139", "note": "NHL single-season record for a defenseman"},
        {"rank": 5, "player": "Bobby Orr", "season": "1974-75", "value": "135", "note": "46G-89A in 80 GP"},
    ],
    "skater_plus_minus": [
        {"rank": 1, "player": "Bobby Orr", "season": "1970-71", "value": "+124", "note": "All-time NHL single-season record"},
        {"rank": 2, "player": "Dallas Smith", "season": "1970-71", "value": "+94", "note": "Orr's longtime defensive partner"},
        {"rank": 3, "player": "Bobby Orr", "season": "1971-72", "value": "+86", "note": "Stanley Cup & Conn Smythe season"},
        {"rank": 4, "player": "Bobby Orr", "season": "1973-74", "value": "+84", "note": "Led NHL by +13"},
        {"rank": 5, "player": "Bobby Orr", "season": "1974-75", "value": "+80", "note": "6th straight NHL +/- title"},
    ],
    "goalie_wins": [
        {"rank": 1, "player": "Pete Peeters", "season": "1982-83", "value": "40", "note": "Vezina Trophy winner (40-11-9)"},
        {"rank": 2, "player": "Linus Ullmark", "season": "2022-23", "value": "40", "note": "Vezina & Jennings Trophy (40-6-1)"},
        {"rank": 3, "player": "Tiny Thompson", "season": "1929-30", "value": "38", "note": "38-5-1 in 44 GP (.875)"},
        {"rank": 4, "player": "Gerry Cheevers", "season": "1971-72", "value": "38", "note": "32-game unbeaten streak"},
        {"rank": 5, "player": "Tuukka Rask", "season": "2013-14", "value": "36", "note": "Vezina Trophy (36-15-6)"},
    ],
    "goalie_shutouts": [
        {"rank": 1, "player": "Hal Winkler", "season": "1927-28", "value": "15", "note": "Franchise record (44 GP)"},
        {"rank": 2, "player": "Tiny Thompson", "season": "1928-29", "value": "12", "note": "1929 Stanley Cup champion"},
        {"rank": 3, "player": "Tiny Thompson", "season": "1932-33", "value": "11", "note": "2nd of 4 Vezina Trophies"},
        {"rank": 4, "player": "Frank Brimsek", "season": "1938-39", "value": "10", "note": "'Mr. Zero' rookie Calder + Vezina + Cup"},
        {"rank": 5, "player": "Tim Thomas", "season": "2010-11", "value": "9", "note": "Modern BOS record; Vezina + Conn Smythe"},
    ],
    "goalie_sv_pct": [
        {"rank": 1, "player": "Tim Thomas", "season": "2010-11", "value": ".938", "note": "Vezina + Conn Smythe + Stanley Cup"},
        {"rank": 2, "player": "Linus Ullmark", "season": "2022-23", "value": ".938", "note": "Vezina Trophy winner (49 GP)"},
        {"rank": 3, "player": "Tim Thomas", "season": "2008-09", "value": ".933", "note": "First Vezina Trophy"},
        {"rank": 4, "player": "Tuukka Rask", "season": "2009-10", "value": ".931", "note": "Led NHL as a 22-year-old rookie"},
        {"rank": 5, "player": "Tuukka Rask", "season": "2013-14", "value": ".930", "note": "Vezina Trophy winner (58 GP)"},
    ],
    "goalie_gaa": [
        {"rank": 1, "player": "Tiny Thompson", "season": "1928-29", "value": "1.15", "note": "Pre-expansion franchise record"},
        {"rank": 2, "player": "Linus Ullmark", "season": "2022-23", "value": "1.89", "note": "Modern expansion-era BOS record"},
        {"rank": 3, "player": "Tuukka Rask", "season": "2009-10", "value": "1.97", "note": "Led NHL in GAA & SV%"},
        {"rank": 4, "player": "Tim Thomas", "season": "2010-11", "value": "2.00", "note": "57 GP during Cup season"},
        {"rank": 5, "player": "Tuukka Rask", "season": "2013-14", "value": "2.04", "note": "Vezina Trophy season"},
    ],
    "team_records": [
        {"rank": 1, "metric": "Most Wins (Season)", "season": "2022-23", "value": "65 W", "note": "All-time NHL record (65-12-5)"},
        {"rank": 2, "metric": "Most Points (Season)", "season": "2022-23", "value": "135 PTS", "note": "All-time NHL record (Presidents' Trophy)"},
        {"rank": 3, "metric": "Highest Points %", "season": "1929-30", "value": ".875", "note": "38-5-1 in 44 GP (NHL record)"},
        {"rank": 4, "metric": "Most Goals For", "season": "1970-71", "value": "399 GF", "note": "5.12 goals/game (Orr & Esposito)"},
        {"rank": 5, "metric": "Consecutive Playoff Years", "season": "1968-1996", "value": "29 YRS", "note": "All-time NHL record streak"},
        {"rank": 6, "metric": "Best Modern SRS (HR)", "season": "2022-23", "value": "+1.54", "note": "Simple Rating System (+1.54 goals/gm above avg)"},
    ],
}

# Verified Hockey-Reference Offensive Point Shares (Career) + Single-Season OPS anchor
BASELINE_POINT_SHARES: dict[str, list[dict[str, Any]]] = {
    "career_ops": [
        {"rank": 1, "player": "Ray Bourque", "value": 117.7, "era": "1979-00", "note": "All-time Bruins OPS leader (#77 Retired)"},
        {"rank": 2, "player": "Johnny Bucyk", "value": 104.4, "era": "1957-78", "note": "545 career goals with Boston (#9 Retired)"},
        {"rank": 3, "player": "Phil Esposito", "value": 101.3, "era": "1967-75", "note": "Only 625 BOS GP; highest OPS/game in club history"},
        {"rank": 4, "player": "David Pastrnak", "value": 96.4, "era": "2014-27", "note": "Active Bruins Captain; closing in on #3 Esposito", "active": True},
        {"rank": 5, "player": "Brad Marchand", "value": 92.0, "era": "2009-25", "note": "422 goals & 976 points in Black & Gold"},
        {"rank": 6, "player": "Bobby Orr", "value": 90.4, "era": "1966-76", "note": "Elite two-way peak in 631 BOS games (#4 Retired)"},
        {"rank": 7, "player": "Patrice Bergeron", "value": 85.2, "era": "2003-23", "note": "6x Selke winner (#37 Retired Dec 2026)"},
        {"rank": 8, "player": "Rick Middleton", "value": 78.6, "era": "1976-88", "note": "402 goals & 898 points (#16 Retired)"},
    ],
    "season_ops": [
        {"rank": 1, "player": "Phil Esposito", "season": "1970-71", "value": 16.2, "note": "76G-76A?152 PTS (HR BOS record)"},
        {"rank": 2, "player": "Phil Esposito", "season": "1973-74", "value": 15.5, "note": "68G-77A?145 PTS"},
        {"rank": 3, "player": "Phil Esposito", "season": "1971-72", "value": 15.0, "note": "66G-67A?133 PTS"},
        {"rank": 4, "player": "David Pastrnak", "season": "2022-23", "value": 12.7, "note": "61G-52A?113 PTS (Active)", "active": True},
        {"rank": 5, "player": "Phil Esposito", "season": "1974-75", "value": 12.6, "note": "61G-66A?127 PTS"},
    ],
}

# Classic pre-1996 Bruins On-This-Day games (merged with live 30-season NHL API log)
CLASSIC_OTD_GAMES: list[dict[str, Any]] = [
    {"mmdd": "12-01", "date": "1924-12-01", "season": "1924-25", "opp": "MMR", "home": True, "bos_gf": 2, "opp_gf": 1, "res": "W", "ot": "", "note": "First game & win in Bruins history"},
    {"mmdd": "12-23", "date": "1979-12-23", "season": "1979-80", "opp": "NYR", "home": False, "bos_gf": 4, "opp_gf": 3, "res": "W", "ot": "", "note": "Famous MSG stands incident ('Shoe Game')"},
    {"mmdd": "12-23", "date": "1989-12-23", "season": "1989-90", "opp": "HFD", "home": True, "bos_gf": 6, "opp_gf": 5, "res": "W", "ot": "", "note": "Presidents' Trophy season home thriller"},
    {"mmdd": "05-10", "date": "1970-05-10", "season": "1969-70", "opp": "STL", "home": True, "bos_gf": 4, "opp_gf": 3, "res": "W", "ot": "OT", "note": "Bobby Orr's flying Stanley Cup clincher (Game 4)"},
    {"mmdd": "06-15", "date": "2011-06-15", "season": "2010-11", "opp": "VAN", "home": False, "bos_gf": 4, "opp_gf": 0, "res": "W", "ot": "", "note": "Game 7 shutout to win the 2011 Stanley Cup"},
]

HR_RECENT_COACHES_SRS: dict[str, dict[str, Any]] = {
    "2026-27": {"srs": 0.21, "sos": 0.10, "coach": "M. Sturm", "playoffs": "In Progress"},
    "2025-26": {"srs": 0.31, "sos": 0.04, "coach": "M. Sturm", "playoffs": "Lost 1st Round (BUF)"},
    "2024-25": {"srs": -0.57, "sos": 0.04, "coach": "J. Montgomery / J. Sacco", "playoffs": "Missed Playoffs"},
    "2023-24": {"srs": 0.53, "sos": 0.01, "coach": "J. Montgomery", "playoffs": "Lost 2nd Round (FLA)"},
    "2022-23": {"srs": 1.54, "sos": -0.02, "coach": "J. Montgomery", "playoffs": "Presidents' Trophy; Lost R1"},
    "2021-22": {"srs": 0.38, "sos": -0.05, "coach": "B. Cassidy", "playoffs": "Lost 1st Round (CAR)"},
    "2020-21": {"srs": 0.50, "sos": -0.07, "coach": "B. Cassidy", "playoffs": "Lost 2nd Round (NYI)"},
    "2019-20": {"srs": 0.74, "sos": -0.02, "coach": "B. Cassidy", "playoffs": "Presidents' Trophy; Lost R2"},
    "2018-19": {"srs": 0.52, "sos": -0.01, "coach": "B. Cassidy", "playoffs": "Lost Stanley Cup Final (STL)"},
    "2017-18": {"srs": 0.62, "sos": -0.07, "coach": "B. Cassidy", "playoffs": "Lost 2nd Round (TBL)"},
    "2013-14": {"srs": 0.92, "sos": -0.11, "coach": "C. Julien", "playoffs": "Presidents' Trophy; Lost R2"},
    "2012-13": {"srs": 0.44, "sos": -0.02, "coach": "C. Julien", "playoffs": "Lost Stanley Cup Final (CHI)"},
    "2010-11": {"srs": 0.56, "sos": -0.07, "coach": "C. Julien", "playoffs": "Won Stanley Cup (VAN)"},
    "2008-09": {"srs": 0.89, "sos": -0.06, "coach": "C. Julien", "playoffs": "Lost Conf. Semis (CAR)"},
}


def _http_get(url: str, headers: dict[str, str], timeout: int = 16) -> str:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _strip_tags(raw: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()


def _load_hr_html(filename: str, url: str, live_hr: bool) -> tuple[str | None, str]:
    local_file = RAW_HR_DIR / filename
    if local_file.exists():
        return local_file.read_text(encoding="utf-8", errors="ignore"), "local_html"
    if not live_hr:
        return None, "skipped"
    try:
        body = _http_get(url, BROWSER_HEADERS, timeout=14)
        time.sleep(3.5)
        if "hockey-reference" in body.lower() and len(body) > 4000:
            return body, "live_hr"
        return None, "blocked"
    except Exception as exc:
        return None, f"fallback ({type(exc).__name__})"


def _parse_hr_history_table(raw_html: str) -> dict[str, dict[str, Any]]:
    """Parse Hockey-Reference /teams/BOS/history.html table for SRS, SOS, Finish, Playoffs, Coaches."""
    uncommented = raw_html.replace("<!--", "").replace("-->", "")
    m = re.search(r'<table[^>]+id=["\']BOS["\'][^>]*>([\s\S]*?)</table>', uncommented)
    if not m:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", m.group(1)):
        if 'class="thead"' in tr:
            continue
        cells: dict[str, str] = {}
        for stat, val in re.findall(r'data-stat=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</t[hd]>', tr):
            cells[stat] = _strip_tags(val)
        season_lbl = cells.get("season", "")
        if not re.match(r"^\d{4}-\d{2}$", season_lbl):
            continue
        def _flt(k: str) -> float | None:
            try:
                return float(cells[k]) if cells.get(k) else None
            except Exception:
                return None
        out[season_lbl] = {
            "srs": _flt("srs"),
            "sos": _flt("sos"),
            "finish": cells.get("rank_team", ""),
            "playoffs": cells.get("playoffs", ""),
            "coach": cells.get("coaches", ""),
        }
    return out


def _parse_hr_leader_boxes(raw_html: str) -> dict[str, list[dict[str, Any]]]:
    """Parse Hockey-Reference data_grid_box leaderboards (leaders_season.html / leaders_career.html)."""
    uncommented = raw_html.replace("<!--", "").replace("-->", "")
    boxes: dict[str, list[dict[str, Any]]] = {}
    for div_id, body in re.findall(r'<div[^>]+id=["\']leaders_([^"\']+)["\'][^>]*>([\s\S]*?)</table>', uncommented):
        entries: list[dict[str, Any]] = []
        for idx, tr in enumerate(re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", body), 1):
            tds = re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr)
            if len(tds) < 3:
                continue
            who_raw = _strip_tags(tds[1]).replace("*", "").strip()
            val_raw = _strip_tags(tds[2]).strip()
            season = ""
            if "\u2022" in who_raw:
                parts = [p.strip() for p in who_raw.split("\u2022", 1)]
                player, season = parts[0], parts[1]
            else:
                player = who_raw
            if player and val_raw:
                entries.append(
                    {
                        "rank": idx,
                        "player": player,
                        "season": season,
                        "value": val_raw,
                        "note": "Parsed from Hockey-Reference",
                    }
                )
            if len(entries) >= 10:
                break
        if entries:
            boxes[div_id] = entries
    return boxes


def _fetch_nhl_franchise_seasons() -> list[dict[str, Any]]:
    url = "https://records.nhl.com/site/api/franchise-season-results?cayenneExp=franchiseId=6"
    payload = json.loads(_http_get(url, API_HEADERS, timeout=22))
    rows: list[dict[str, Any]] = []
    for r in payload.get("data", []) or []:
        sid = str(r.get("seasonId") or "")
        if len(sid) != 8:
            continue
        season_lbl = f"{sid[:4]}-{sid[6:8]}"
        gp = int(r.get("gamesPlayed") or 0)
        w = int(r.get("wins") or 0)
        l = int(r.get("losses") or 0)
        t = int(r.get("ties") or 0)
        ol = int(r.get("overtimeLosses") or 0)
        pts = int(r.get("points") or 0)
        gf = int(r.get("goalsFor") or 0)
        ga = int(r.get("goalsAgainst") or 0)
        cup = str(r.get("decision") or "").upper() == "W" and int(r.get("playoffSeriesWon") or 0) >= 2
        if season_lbl in ("1928-29", "1938-39", "1940-41", "1969-70", "1971-72", "2010-11"):
            cup = True
        rows.append(
            {
                "season_id": sid,
                "season": season_lbl,
                "gp": gp,
                "w": w,
                "l": l,
                "t": t,
                "ol": ol,
                "pts": pts,
                "pts_pct": round(pts / (gp * 2.0), 3) if gp > 0 else 0.0,
                "gf": gf,
                "ga": ga,
                "diff": gf - ga,
                "cup": cup,
                "playoff_rounds_won": int(r.get("playoffSeriesWon") or 0),
                "srs": None,
                "sos": None,
                "coach": "",
                "playoffs": "Won Stanley Cup" if cup else "",
            }
        )
    rows.sort(key=lambda x: x["season_id"], reverse=True)
    return rows


def _fetch_bos_schedule_season(sid: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(_http_get(f"https://api-web.nhle.com/v1/club-schedule-season/BOS/{sid}", API_HEADERS, timeout=10))
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    season_lbl = f"{sid[:4]}-{sid[6:8]}"
    for g in data.get("games", []) or []:
        gt = int(g.get("gameType") or 0)
        if gt not in (2, 3):
            continue
        state = str(g.get("gameState") or "")
        if state not in ("OFF", "FINAL"):
            continue
        gdate = str(g.get("gameDate") or "")
        if len(gdate) < 10:
            continue
        away = g.get("awayTeam") or {}
        home = g.get("homeTeam") or {}
        is_home = home.get("abbrev") == "BOS"
        bos_gf = int((home if is_home else away).get("score") or 0)
        opp_gf = int((away if is_home else home).get("score") or 0)
        opp = str((away if is_home else home).get("abbrev") or "NHL")
        lpt = str((g.get("gameOutcome") or {}).get("lastPeriodType") or "REG")
        ot = "" if lpt == "REG" else lpt
        if bos_gf > opp_gf:
            res = "W"
        elif bos_gf == opp_gf:
            res = "T"
        else:
            res = "OTL" if ot else "L"
        out.append(
            {
                "mmdd": gdate[5:10],
                "date": gdate[:10],
                "season": season_lbl,
                "opp": opp,
                "home": is_home,
                "bos_gf": bos_gf,
                "opp_gf": opp_gf,
                "res": res,
                "ot": ot,
                "playoff": gt == 3,
                "note": "Playoffs" if gt == 3 else "",
            }
        )
    return out


def build_hr_cache(season: str = "20262027", live_hr: bool = True, lookback_seasons: int = 30) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    end_yr = int(season[:4])

    # 1. Polite Hockey-Reference fetch (or local drop-in HTML) with graceful fallback
    hist_html, hist_src = _load_hr_html("history.html", "https://www.hockey-reference.com/teams/BOS/history.html", live_hr)
    seas_html, seas_src = _load_hr_html("leaders_season.html", "https://www.hockey-reference.com/teams/BOS/leaders_season.html", live_hr)
    car_html, car_src = _load_hr_html("leaders_career.html", "https://www.hockey-reference.com/teams/BOS/leaders_career.html", live_hr)

    hr_hist_map = _parse_hr_history_table(hist_html) if hist_html else {}
    hr_seas_boxes = _parse_hr_leader_boxes(seas_html) if seas_html else {}
    hr_car_boxes = _parse_hr_leader_boxes(car_html) if car_html else {}

    # 2. Complete 103-Season Franchise Ledger from NHL Records + Hockey-Reference SRS/Coaches overlay
    seasons = _fetch_nhl_franchise_seasons()
    for row in seasons:
        lbl = row["season"]
        hr_row = hr_hist_map.get(lbl) or HR_RECENT_COACHES_SRS.get(lbl)
        if hr_row:
            if hr_row.get("srs") is not None:
                row["srs"] = hr_row["srs"]
            if hr_row.get("sos") is not None:
                row["sos"] = hr_row["sos"]
            if hr_row.get("coach"):
                row["coach"] = hr_row["coach"]
            if hr_row.get("playoffs"):
                row["playoffs"] = hr_row["playoffs"]

    # 3. Single-season records + Point Shares (overlay live HR boxes if parsed)
    single_season = {k: list(v) for k, v in BASELINE_SINGLE_SEASON.items()}
    hr_map = {
        "goals": "skater_goals",
        "assists": "skater_assists",
        "points": "skater_points",
        "plus_minus": "skater_plus_minus",
        "wins_goalie": "goalie_wins",
        "shutouts": "goalie_shutouts",
        "save_pct": "goalie_sv_pct",
        "goals_against_avg": "goalie_gaa",
    }
    for hr_key, dst_key in hr_map.items():
        if hr_key in hr_seas_boxes and len(hr_seas_boxes[hr_key]) >= 5:
            single_season[dst_key] = hr_seas_boxes[hr_key][:8]

    point_shares = {k: list(v) for k, v in BASELINE_POINT_SHARES.items()}
    if "ops" in hr_car_boxes and len(hr_car_boxes["ops"]) >= 5:
        parsed_ops = []
        for r in hr_car_boxes["ops"][:10]:
            try:
                val = float(r["value"])
            except Exception:
                continue
            parsed_ops.append({"rank": r["rank"], "player": r["player"], "value": val, "era": "HR Live", "note": "Hockey-Reference Career OPS"})
        if parsed_ops:
            point_shares["career_ops"] = parsed_ops
    if "ps" in hr_car_boxes and len(hr_car_boxes["ps"]) >= 5:
        parsed_ps = []
        for r in hr_car_boxes["ps"][:10]:
            try:
                val = float(r["value"])
            except Exception:
                continue
            parsed_ps.append({"rank": r["rank"], "player": r["player"], "value": val, "era": "HR Live", "note": "Hockey-Reference Total Point Shares"})
        if parsed_ps:
            point_shares["career_ps"] = parsed_ps

    # 4. Multi-decade Boston Bruins On-This-Day Game Index (30+ seasons via api-web.nhle.com)
    sids = [f"{yr}{yr + 1}" for yr in range(end_yr - lookback_seasons, end_yr + 1) if yr != 2004]
    otd_by_mmdd: dict[str, list[dict[str, Any]]] = {}
    for cg in CLASSIC_OTD_GAMES:
        otd_by_mmdd.setdefault(cg["mmdd"], []).append(dict(cg))

    all_fetched = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for glist in pool.map(_fetch_bos_schedule_season, sids):
            all_fetched += len(glist)
            for g in glist:
                mmdd = g["mmdd"]
                bucket = otd_by_mmdd.setdefault(mmdd, [])
                if not any(x["date"] == g["date"] and x["opp"] == g["opp"] for x in bucket):
                    bucket.append(g)

    for mmdd in otd_by_mmdd:
        otd_by_mmdd[mmdd].sort(key=lambda x: x["date"], reverse=True)

    payload = {
        "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": {
            "hr_history": hist_src,
            "hr_leaders_season": seas_src,
            "hr_leaders_career": car_src,
            "nhl_franchise_seasons": f"live ({len(seasons)} seasons)",
            "nhl_otd_games": f"live ({all_fetched} games across {len(sids)} seasons)",
        },
        "single_season_records": single_season,
        "point_shares": point_shares,
        "season_history": seasons,
        "otd_games_by_mmdd": otd_by_mmdd,
    }
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def load_hr_cache() -> dict[str, Any]:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    return {
        "updated_utc": "",
        "sources": {"hr_history": "baseline_seed"},
        "single_season_records": BASELINE_SINGLE_SEASON,
        "point_shares": BASELINE_POINT_SHARES,
        "season_history": [],
        "otd_games_by_mmdd": {g["mmdd"]: [g] for g in CLASSIC_OTD_GAMES},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Hockey-Reference & historical BOS cache for Vault 1924.")
    ap.add_argument("--season", default="20262027")
    ap.add_argument("--no-live-hr", action="store_true", help="Skip direct Hockey-Reference HTTP requests.")
    ap.add_argument("--lookback", type=int, default=30, help="Number of seasons to index for On-This-Day games.")
    args = ap.parse_args()
    res = build_hr_cache(season=args.season, live_hr=not args.no_live_hr, lookback_seasons=args.lookback)
    print(f"[OK] {CACHE_PATH.relative_to(ROOT)} built:")
    for k, v in res["sources"].items():
        print(f"  - {k}: {v}")


if __name__ == "__main__":
    main()
