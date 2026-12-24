"""Boston Bruins Vault 1924 ? All-Time Franchise Records, Rafters & Active Climb.

Uses official NHL Records API (records.nhl.com, franchiseId=6) + NHL Web API
(api-web.nhle.com) to build `web/public/data/vault_1924.json` reliably without
CANONICAL_ORDER rejections.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine.hockey_ref_bridge import load_hr_cache

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "web" / "public" / "data" / "vault_1924.json"
UA = "FLAZCO-HockeyIndexPro/4.2 (+https://github.com/flazco/hockey-index-pro)"

# ---------------------------------------------------------------------------
# Curated Verified Bruins Heritage (1924-2027)
# ---------------------------------------------------------------------------
STANLEY_CUPS: list[dict[str, Any]] = [
    {
        "season": "1928-29",
        "year": 1929,
        "opponent": "New York Rangers",
        "series": "2-0",
        "captain": "Lionel Hitchman",
        "coach": "Art Ross",
        "highlight": "First Stanley Cup in franchise history; Tiny Thompson posted 3 playoff shutouts.",
    },
    {
        "season": "1938-39",
        "year": 1939,
        "opponent": "Toronto Maple Leafs",
        "series": "4-1",
        "captain": "Cooney Weiland",
        "coach": "Art Ross",
        "highlight": "Rookie Frank Brimsek ('Mr. Zero') led Boston past Toronto in five games.",
    },
    {
        "season": "1940-41",
        "year": 1941,
        "opponent": "Detroit Red Wings",
        "series": "4-0",
        "captain": "Dit Clapper",
        "coach": "Cooney Weiland",
        "highlight": "Kraut Line dominance (Schmidt-Bauer-Dumart) capped by a 4-game Finals sweep.",
    },
    {
        "season": "1969-70",
        "year": 1970,
        "opponent": "St. Louis Blues",
        "series": "4-0",
        "captain": "No Captain",
        "coach": "Harry Sinden",
        "highlight": "Bobby Orr's iconic flying OT Cup-winner in Game 4 ended a 29-year drought.",
    },
    {
        "season": "1971-72",
        "year": 1972,
        "opponent": "New York Rangers",
        "series": "4-2",
        "captain": "No Captain",
        "coach": "Tom Johnson",
        "highlight": "Big Bad Bruins repeat; Bobby Orr captured his second Conn Smythe Trophy.",
    },
    {
        "season": "2010-11",
        "year": 2011,
        "opponent": "Vancouver Canucks",
        "series": "4-3",
        "captain": "Zdeno Chara",
        "coach": "Claude Julien",
        "highlight": "Three Game 7 wins, Tim Thomas's historic Conn Smythe (.940 SV%), 4-0 Game 7 shutout.",
    },
]

RETIRED_NUMBERS: list[dict[str, Any]] = [
    {"number": 2, "name": "Eddie Shore", "pos": "D", "years": "1926-40", "retired_date": "1947-01-01", "hhof": True, "cups": 2, "note": "Four-time Hart Trophy winner; defined physical two-way defense."},
    {"number": 3, "name": "Lionel Hitchman", "pos": "D", "years": "1925-34", "retired_date": "1934-02-22", "hhof": False, "cups": 1, "note": "First Bruins number ever retired; captain of the 1929 Stanley Cup team."},
    {"number": 4, "name": "Bobby Orr", "pos": "D", "years": "1966-76", "retired_date": "1979-01-09", "hhof": True, "cups": 2, "note": "8 straight Norris Trophies, 3 Harts, 2 Art Ross, 2 Conn Smythes. Revolutionized hockey."},
    {"number": 5, "name": "Dit Clapper", "pos": "D/RW", "years": "1927-47", "retired_date": "1947-02-12", "hhof": True, "cups": 3, "note": "First NHL player to play 20 seasons; All-Star at both forward and defense."},
    {"number": 7, "name": "Phil Esposito", "pos": "C", "years": "1967-75", "retired_date": "1987-12-03", "hhof": True, "cups": 2, "note": "First 100-point scorer in NHL history; 5 Art Ross & 2 Hart Trophies in Boston."},
    {"number": 8, "name": "Cam Neely", "pos": "RW", "years": "1986-96", "retired_date": "2004-01-12", "hhof": True, "cups": 0, "note": "Prototypical power forward (50 goals in 44 games in 1993-94); Bruins President."},
    {"number": 9, "name": "Johnny Bucyk", "pos": "LW", "years": "1957-78", "retired_date": "1980-03-13", "hhof": True, "cups": 2, "note": "Chief ? franchise all-time leader in goals (545) and 21 seasons in Black & Gold."},
    {"number": 15, "name": "Milt Schmidt", "pos": "C", "years": "1936-55", "retired_date": "1957-03-13", "hhof": True, "cups": 2, "note": "Center of the Kraut Line; player, captain, coach, and two-time Cup-winning GM."},
    {"number": 16, "name": "Rick Middleton", "pos": "RW", "years": "1976-88", "retired_date": "2018-11-29", "hhof": False, "cups": 0, "note": "Nifty ? 402 goals and 898 points in 881 Bruins games; five straight 40-goal seasons."},
    {"number": 22, "name": "Willie O'Ree", "pos": "LW", "years": "1958-61", "retired_date": "2022-01-18", "hhof": True, "cups": 0, "note": "Broke the NHL color barrier on Jan 18, 1958; Hockey Hall of Fame Builder."},
    {"number": 24, "name": "Terry O'Reilly", "pos": "RW", "years": "1971-85", "retired_date": "2002-10-24", "hhof": False, "cups": 0, "note": "Heart and soul of the Lunch Pail A.C.; franchise leader in penalty minutes (2,095)."},
    {"number": 33, "name": "Zdeno Chara", "pos": "D", "years": "2006-20", "retired_date": "2026-01-15", "hhof": True, "cups": 1, "note": "14-season captain, 2009 Norris winner, 2011 Cup champion; 2025 HHOF inductee."},
    {"number": 37, "name": "Patrice Bergeron", "pos": "C", "years": "2003-23", "retired_date": "2026-12-01", "hhof": True, "cups": 1, "note": "NHL-record 6 Selke Trophies, 1,294 GP, 1,040 PTS all in Boston; 2026 HHOF inductee."},
    {"number": 77, "name": "Ray Bourque", "pos": "D", "years": "1979-00", "retired_date": "2001-10-04", "hhof": True, "cups": 0, "note": "Franchise leader in games (1,518), assists (1,111), and points (1,506); 5 Norris Trophies."},
]

TROPHY_ROOM: list[dict[str, Any]] = [
    {"trophy": "Stanley Cup", "category": "Team", "count": 6, "last_season": "2010-11", "notables": "1929, 1939, 1941, 1970, 1972, 2011"},
    {"trophy": "Prince of Wales Trophy", "category": "Team", "count": 18, "last_season": "2018-19", "notables": "Conference / Regular-Season supremacy across 9 decades"},
    {"trophy": "Presidents' Trophy", "category": "Team", "count": 4, "last_season": "2022-23", "notables": "1989-90, 2013-14, 2019-20, 2022-23 (NHL-record 65W / 135 PTS)"},
    {"trophy": "James Norris Memorial Trophy", "category": "Individual", "count": 14, "last_season": "2008-09", "notables": "Bobby Orr (8), Ray Bourque (5), Zdeno Chara (1)"},
    {"trophy": "Hart Memorial Trophy", "category": "Individual", "count": 12, "last_season": "1973-74", "notables": "Eddie Shore (4), Bobby Orr (3), Phil Esposito (2), Bill Cowley (2), Milt Schmidt (1)"},
    {"trophy": "Vezina Trophy", "category": "Individual", "count": 11, "last_season": "2022-23", "notables": "Tiny Thompson (4), Frank Brimsek (2), Tim Thomas (2), Tuukka Rask (1), Linus Ullmark (1), Pete Peeters (1)"},
    {"trophy": "Art Ross Trophy", "category": "Individual", "count": 10, "last_season": "1974-75", "notables": "Phil Esposito (5), Bobby Orr (2), Milt Schmidt, Bill Cowley, Herb Cain"},
    {"trophy": "Calder Memorial Trophy", "category": "Individual", "count": 8, "last_season": "2001-02", "notables": "Frank Brimsek, Bobby Orr, Ray Bourque, Andrew Raycroft, Sergei Samsonov"},
    {"trophy": "Frank J. Selke Trophy", "category": "Individual", "count": 7, "last_season": "2022-23", "notables": "Patrice Bergeron (NHL-record 6), Steve Kasper (1)"},
    {"trophy": "Lady Byng Memorial Trophy", "category": "Individual", "count": 8, "last_season": "1973-74", "notables": "Johnny Bucyk (2), Bobby Bauer (3), Don McKenney, Woody Dumart"},
    {"trophy": "William M. Jennings Trophy", "category": "Individual", "count": 4, "last_season": "2022-23", "notables": "Linus Ullmark & Jeremy Swayman (2022-23), Tuukka Rask & Jaroslav Halak (2019-20)"},
    {"trophy": "Conn Smythe Trophy", "category": "Individual", "count": 3, "last_season": "2010-11", "notables": "Bobby Orr (1970, 1972), Tim Thomas (2011)"},
    {"trophy": "Jack Adams Award", "category": "Coach", "count": 4, "last_season": "2022-23", "notables": "Jim Montgomery (2023), Bruce Cassidy (2020), Claude Julien (2009), Pat Burns (1998)"},
    {"trophy": "Maurice 'Rocket' Richard Trophy", "category": "Individual", "count": 1, "last_season": "2019-20", "notables": "David Pastrnak (48 goals, co-winner 2019-20)"},
]

ACTIVE_HONORS: list[dict[str, Any]] = [
    {"player": "David Pastrnak", "pos": "RW", "honors": ["Maurice 'Rocket' Richard Trophy (2019-20)", "4x NHL All-Star", "Bruins Captain (named Sept 29, 2026)", "Hart Trophy Finalist (2022-23)"]},
    {"player": "Jeremy Swayman", "pos": "G", "honors": ["William M. Jennings Trophy (2022-23)", "NHL All-Rookie Team (2021-22)", "NHL All-Star (2024)"]},
    {"player": "Charlie McAvoy", "pos": "D", "honors": ["NHL Second All-Star Team (2021-22)", "Norris Trophy Top-5 Finish (2021-22)", "Bruins Alternate Captain"]},
    {"player": "Elias Lindholm", "pos": "C", "honors": ["Selke Trophy Runner-Up (2021-22)", "42-Goal Two-Way Season (2021-22)"]},
]

FRANCHISE_ERAS: list[dict[str, Any]] = [
    {"era": "1924-1945", "title": "Founding, Eddie Shore & The Kraut Line", "cups": 3, "pillars": "Art Ross, Eddie Shore, Dit Clapper, Tiny Thompson, Milt Schmidt", "summary": "First US-based NHL franchise (debut Dec 1, 1924). Three Stanley Cups established Boston as a foundational Original Six powerhouse."},
    {"era": "1946-1966", "title": "Original Six Grit & Willie O'Ree's Debut", "cups": 0, "pillars": "Johnny Bucyk, Fern Flaman, Willie O'Ree, Leo Boivin", "summary": "Hard-nosed transitional decades highlighted by Willie O'Ree breaking the NHL color barrier in 1958 and the arrival of Chief Bucyk."},
    {"era": "1967-1979", "title": "Big Bad Bruins & The Bobby Orr Revolution", "cups": 2, "pillars": "Bobby Orr, Phil Esposito, Johnny Bucyk, Gerry Cheevers, Derek Sanderson", "summary": "The most electrifying offense and swagger of the expansion era ? two Cups, iconic flying goal, and Don Cherry's Lunch Pail A.C."},
    {"era": "1980-2005", "title": "Ray Bourque, Cam Neely & Two Finals Runs", "cups": 0, "pillars": "Ray Bourque, Cam Neely, Rick Middleton, Adam Oates, Joe Thornton", "summary": "29 consecutive playoff appearances (NHL record) anchored by Ray Bourque's 21-year mastery and Cam Neely's thunderous scoring."},
    {"era": "2006-2023", "title": "The Chara-Bergeron Standard & 2011 Cup", "cups": 1, "pillars": "Zdeno Chara, Patrice Bergeron, Brad Marchand, David Krejci, Tuukka Rask, Tim Thomas", "summary": "17 years of elite two-way culture: 2011 Stanley Cup, three Finals trips, and an NHL-record 65-win / 135-point regular season in 2022-23."},
    {"era": "2024-2027", "title": "Centennial Legacy & The Pastrnak Captaincy", "cups": 0, "pillars": "David Pastrnak (C), Charlie McAvoy, Jeremy Swayman, Fraser Minten, James Hagens", "summary": "Numbers #33 (Chara) and #37 (Bergeron) raised to the TD Garden rafters in 2026 as Captain David Pastrnak leads the next Boston wave."},
]

CAPTAINS_LINEAGE: list[dict[str, str]] = [
    {"captain": "David Pastrnak", "span": "2026-Present", "era": "Centennial & Next Wave"},
    {"captain": "Brad Marchand", "span": "2023-2025", "era": "Centennial"},
    {"captain": "Patrice Bergeron", "span": "2021-2023", "era": "65-Win Standard"},
    {"captain": "Zdeno Chara", "span": "2006-2020", "era": "2011 Cup Era (14 yrs)"},
    {"captain": "Joe Thornton", "span": "2002-2005", "era": "Early 2000s"},
    {"captain": "Ray Bourque", "span": "1985-2000", "era": "Bourque & Neely"},
    {"captain": "Terry O'Reilly", "span": "1983-1985", "era": "Lunch Pail A.C."},
    {"captain": "Wayne Cashman", "span": "1977-1983", "era": "Late 70s"},
    {"captain": "Johnny Bucyk", "span": "1966-67, 1973-77", "era": "Big Bad Bruins"},
    {"captain": "Milt Schmidt", "span": "1947-1954", "era": "Kraut Line"},
    {"captain": "Dit Clapper", "span": "1932-33, 1939-44", "era": "1941 Cup"},
    {"captain": "Lionel Hitchman", "span": "1928-1931", "era": "1929 Cup"},
    {"captain": "Sprague Cleghorn", "span": "1925-1928", "era": "First Captain"},
]

ICONIC_DATES: list[dict[str, Any]] = [
    {"mmdd": "12-01", "year": 1924, "title": "First NHL Game & Victory", "detail": "Boston Bruins defeat the Montreal Maroons 2-1 at Boston Arena; Smokey Harris scores the first goal in franchise history."},
    {"mmdd": "12-01", "year": 2026, "title": "Patrice Bergeron's #37 Retired", "detail": "Patrice Bergeron becomes the 14th Bruin raised to the TD Garden rafters following his first-ballot HHOF induction."},
    {"mmdd": "12-03", "year": 1987, "title": "Phil Esposito's #7 Retired", "detail": "Ray Bourque dramatically unbuttons his #7 jersey to reveal #77 during Phil Esposito's ceremony at Boston Garden."},
    {"mmdd": "12-16", "year": 1973, "title": "Phil Esposito's 4-Goal Night", "detail": "Esposito erupts for 4 goals en route to his 68-goal, 145-point MVP campaign."},
    {"mmdd": "12-21", "year": 1974, "title": "Bobby Orr Records 6-Point Night", "detail": "Bobby Orr dazzles Boston Garden during his final full Norris-Art Ross season."},
    {"mmdd": "12-23", "year": 1979, "title": "Bruins Climb the Glass at MSG", "detail": "Mike Milbury, Terry O'Reilly, and the Bruins famously enter the stands at Madison Square Garden after a 4-3 win over the Rangers."},
    {"mmdd": "12-28", "year": 1960, "title": "Ray Bourque Born in Saint-Laurent", "detail": "Future all-time Bruins leader in games (1,518), assists (1,111), and points (1,506) is born."},
    {"mmdd": "01-09", "year": 1979, "title": "Bobby Orr's #4 Raised to the Rafters", "detail": "Boston Garden honors #4 with an unforgettable standing ovation."},
    {"mmdd": "01-15", "year": 2026, "title": "Zdeno Chara's #33 Retired", "detail": "Big Zee becomes the 13th Bruin in the rafters prior to facing Seattle at TD Garden."},
    {"mmdd": "01-18", "year": 1958, "title": "Willie O'Ree Breaks the NHL Color Barrier", "detail": "Willie O'Ree debuts for Boston against the Montreal Canadiens at the Forum."},
    {"mmdd": "05-10", "year": 1970, "title": "The Goal ? Bobby Orr Flies Through the Air", "detail": "40 seconds into Game 4 OT, Orr scores past Glenn Hall to clinch the 1970 Stanley Cup."},
    {"mmdd": "06-15", "year": 2011, "title": "Game 7 Shutout in Vancouver", "detail": "Patrice Bergeron scores twice and Tim Thomas pitches a 37-save shutout to bring the Cup back to Boston."},
]

RETIRED_BY_NAME: dict[str, int] = {r["name"].lower(): r["number"] for r in RETIRED_NUMBERS}
HHOF_NAMES: set[str] = {
    r["name"].lower() for r in RETIRED_NUMBERS if r["hhof"]
} | {
    "adam oates", "tiny thompson", "frank brimsek", "gerry cheevers", "joe thornton",
    "bill cowley", "woody dumart", "bobby bauer", "fern flaman", "brad park",
    "johnny mckenzie", "terry sawchuk", "jacques plante", "paul coffey", "brian leetch",
    "jarome iginla", "mark recchi", "marcel dionne", "bernard parent", "rogie vachon",
}


def _http_json(url: str, timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_records_api(
    endpoint: str,
    franchise_id: int = 6,
    extra_cayenne: str = "",
) -> list[dict[str, Any]]:
    cay = f"franchiseId={franchise_id}" + (f" and {extra_cayenne}" if extra_cayenne else "")
    q = urllib.parse.urlencode({"cayenneExp": cay}, quote_via=urllib.parse.quote)
    base_url = f"https://records.nhl.com/site/api/{endpoint}?{q}"
    payload = _http_json(base_url, timeout=25)
    rows = list(payload.get("data") or [])
    total = int(payload.get("total") or len(rows))
    if rows and len(rows) < total:
        page_size = len(rows)
        start = page_size
        while start < total and start < 5000:
            chunk = list(_http_json(f"{base_url}&start={start}&limit={page_size}", timeout=20).get("data") or [])
            if not chunk:
                break
            rows.extend(chunk)
            start += len(chunk)
    return rows


def _fetch_records_first_ok(endpoints: list[str], franchise_id: int = 6) -> tuple[str, list[dict[str, Any]]]:
    last_err: Exception | None = None
    for ep in endpoints:
        try:
            rows = _fetch_records_api(ep, franchise_id=franchise_id)
            if rows:
                return ep, rows
        except Exception as exc:
            last_err = exc
    if last_err:
        raise last_err
    return endpoints[0], []


def _extract_name(r: dict[str, Any], fallback: str) -> str:
    def _s(v: Any) -> str:
        if isinstance(v, dict):
            return str(v.get("default") or "").strip()
        return str(v or "").strip()

    fn = _s(r.get("firstName"))
    ln = _s(r.get("lastName"))
    if fn or ln:
        return f"{fn} {ln}".strip()
    for key in ("playerName", "fullName", "skaterFullName", "goalieFullName", "name"):
        val = _s(r.get(key))
        if val:
            return val
    return fallback


def _fetch_player_landing_bos(pid: int) -> dict[str, Any] | None:
    try:
        d = _http_json(f"https://api-web.nhle.com/v1/player/{pid}/landing", timeout=12)
    except Exception:
        return None

    draft = d.get("draftDetails") or {}
    reg_gp = reg_g = reg_a = reg_pts = reg_gwg = reg_pm = 0
    po_gp = po_g = po_a = po_pts = po_gwg = 0
    reg_w = reg_l = reg_t = reg_otl = reg_so = 0
    po_w = po_so = 0
    gaa_num = gaa_den = 0.0
    sv_num = sv_den = 0.0

    for st in d.get("seasonTotals", []) or []:
        if st.get("leagueAbbrev") != "NHL":
            continue
        tname = ((st.get("teamName") or {}).get("default") or "").lower()
        tcom = ((st.get("teamCommonName") or {}).get("default") or "").lower()
        if "bruins" not in tname and "bruins" not in tcom:
            continue
        gt = int(st.get("gameTypeId") or 0)
        gp = int(st.get("gamesPlayed") or 0)
        if gt == 2:
            reg_gp += gp
            reg_g += int(st.get("goals") or 0)
            reg_a += int(st.get("assists") or 0)
            reg_pts += int(st.get("points") or 0)
            reg_gwg += int(st.get("gameWinningGoals") or 0)
            reg_pm += int(st.get("plusMinus") or 0)
            reg_w += int(st.get("wins") or 0)
            reg_l += int(st.get("losses") or 0)
            reg_t += int(st.get("ties") or 0)
            reg_otl += int(st.get("otLosses") or 0)
            reg_so += int(st.get("shutouts") or 0)
            if st.get("goalsAgainstAvg") is not None and gp > 0:
                gaa_num += float(st["goalsAgainstAvg"]) * gp
                gaa_den += gp
            if st.get("savePctg") is not None and gp > 0:
                sv_num += float(st["savePctg"]) * gp
                sv_den += gp
        elif gt == 3:
            po_gp += gp
            po_g += int(st.get("goals") or 0)
            po_a += int(st.get("assists") or 0)
            po_pts += int(st.get("points") or 0)
            po_gwg += int(st.get("gameWinningGoals") or 0)
            po_w += int(st.get("wins") or 0)
            po_so += int(st.get("shutouts") or 0)

    return {
        "player_id": pid,
        "birth_date": d.get("birthDate"),
        "country": d.get("birthCountry"),
        "headshot": d.get("headshot"),
        "sweater": d.get("sweaterNumber"),
        "draft_year": draft.get("year"),
        "draft_overall": draft.get("overallPick"),
        "reg_gwg": reg_gwg,
        "reg_pm": reg_pm,
        "po_gp": po_gp,
        "po_g": po_g,
        "po_a": po_a,
        "po_pts": po_pts,
        "po_gwg": po_gwg,
        "po_w": po_w,
        "po_so": po_so,
        "gaa": round(gaa_num / gaa_den, 2) if gaa_den > 0 else 0.0,
        "sv_pct": round(sv_num / sv_den, 3) if sv_den > 0 else 0.0,
    }


def _next_round_milestone(val: int, steps: list[int]) -> int | None:
    for s in steps:
        if s > val:
            return s
    return None


def _find_next_target(rows_sorted: list[dict[str, Any]], my_id: int, metric: str) -> dict[str, Any] | None:
    my_idx = next((i for i, r in enumerate(rows_sorted) if r["player_id"] == my_id), None)
    if my_idx is None or my_idx == 0:
        return None
    my_val = int(rows_sorted[my_idx][metric])
    for j in range(my_idx - 1, -1, -1):
        cand = rows_sorted[j]
        c_val = int(cand[metric])
        if c_val > my_val:
            return {"name": cand["name"], "rank": j + 1, "value": c_val, "gap": c_val - my_val}
    return None


def build_vault_1924(season: str = "20262027", out_path: Path = OUT_PATH) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    today_mmdd = now.strftime("%m-%d")

    # 1. Active BOS roster & current-season pace
    roster_raw = _http_json("https://api-web.nhle.com/v1/roster/BOS/current")
    active_meta: dict[int, dict[str, Any]] = {}
    for grp in ("forwards", "defensemen", "goalies"):
        for p in roster_raw.get(grp, []) or []:
            pid = int(p["id"])
            fn = (p.get("firstName") or {}).get("default", "")
            ln = (p.get("lastName") or {}).get("default", "")
            active_meta[pid] = {
                "name": f"{fn} {ln}".strip(),
                "sweater": p.get("sweaterNumber"),
                "pos": p.get("positionCode") or ("G" if grp == "goalies" else "F"),
                "headshot": p.get("headshot"),
                "birth_date": p.get("birthDate"),
                "country": p.get("birthCountry"),
            }

    club_skater_pace: dict[int, dict[str, Any]] = {}
    club_goalie_pace: dict[int, dict[str, Any]] = {}
    try:
        club_now = _http_json("https://api-web.nhle.com/v1/club-stats/BOS/now")
        for s in club_now.get("skaters", []) or []:
            club_skater_pace[int(s["playerId"])] = {
                "gp": int(s.get("gamesPlayed") or 0),
                "g": int(s.get("goals") or 0),
                "a": int(s.get("assists") or 0),
                "pts": int(s.get("points") or 0),
            }
        for g in club_now.get("goalies", []) or []:
            club_goalie_pace[int(g["playerId"])] = {
                "gp": int(g.get("gamesPlayed") or 0),
                "w": int(g.get("wins") or 0),
                "so": int(g.get("shutouts") or 0),
            }
    except Exception:
        pass

    # 2. All-Time Franchise Totals (records.nhl.com)
    ft_reg: dict[str, Any] = {"gp": 0, "w": 0, "l": 0, "t": 0, "otl": 0, "pts": 0, "pts_pct": 0.0, "gf": 0, "cups": 6}
    ft_po: dict[str, Any] = {"gp": 0, "w": 0, "l": 0, "cups": 6}
    for row in _fetch_records_api("franchise-team-totals", 6):
        gt = int(row.get("gameTypeId") or 0)
        if gt == 2:
            ft_reg["gp"] += int(row.get("gamesPlayed") or 0)
            ft_reg["w"] += int(row.get("wins") or 0)
            ft_reg["l"] += int(row.get("losses") or 0)
            ft_reg["t"] += int(row.get("ties") or 0)
            ft_reg["otl"] += int(row.get("overtimeLosses") or 0)
            ft_reg["pts"] += int(row.get("points") or 0)
            ft_reg["gf"] += int(row.get("goalsFor") or 0)
        elif gt == 3:
            ft_po["gp"] += int(row.get("gamesPlayed") or 0)
            ft_po["w"] += int(row.get("wins") or 0)
            ft_po["l"] += int(row.get("losses") or 0)
    if ft_reg["gp"] > 0:
        ft_reg["pts_pct"] = round(ft_reg["pts"] / (ft_reg["gp"] * 2.0), 4)

    # 3. All-Time Bruins Skaters (Reg + Playoffs) & Goalies via verified records.nhl.com endpoints
    _, sk_records_raw = _fetch_records_first_ok(["skater-career-scoring-regular-season"], 6)
    try:
        _, sk_po_raw = _fetch_records_first_ok(["skater-career-scoring-playoffs"], 6)
    except Exception:
        sk_po_raw = []
    _, gl_records_raw = _fetch_records_first_ok(
        ["goalie-career-totals-by-franchise", "goalie-career-stats"], 6
    )

    po_by_id: dict[int, dict[str, Any]] = {}
    for r in sk_po_raw:
        raw_pid = r.get("playerId") or r.get("id")
        if raw_pid is None:
            continue
        pid = int(raw_pid)
        gp = int(r.get("gamesPlayed") or 0)
        if pid in po_by_id and po_by_id[pid]["gp"] >= gp:
            continue
        po_by_id[pid] = {
            "gp": gp,
            "g": int(r.get("goals") or 0),
            "a": int(r.get("assists") or 0),
            "pts": int(r.get("points") or 0),
            "gwg": int(r.get("gameWinningGoals") or 0),
        }

    sk_by_id: dict[int, dict[str, Any]] = {}
    for r in sk_records_raw:
        raw_pid = r.get("playerId") or r.get("id")
        if raw_pid is None:
            continue
        pid = int(raw_pid)
        gp = int(r.get("gamesPlayed") or 0)
        if pid in sk_by_id and sk_by_id[pid]["gp"] >= gp:
            continue
        am = active_meta.get(pid)
        name = _extract_name(r, am["name"] if am else f"Player {pid}")
        g = int(r.get("goals") or 0)
        a = int(r.get("assists") or 0)
        pts = int(r.get("points") or (g + a))
        po = po_by_id.get(pid, {})
        sk_by_id[pid] = {
            "player_id": pid,
            "name": name,
            "pos": str(r.get("positionCode") or r.get("position") or (am["pos"] if am else "F")),
            "active": pid in active_meta,
            "sweater": am.get("sweater") if am else RETIRED_BY_NAME.get(name.lower()),
            "retired_number": RETIRED_BY_NAME.get(name.lower()),
            "hhof": name.lower() in HHOF_NAMES,
            "headshot": am.get("headshot") if am else None,
            "birth_date": r.get("birthDate") or (am.get("birth_date") if am else None),
            "country": r.get("birthCountry") or (am.get("country") if am else None),
            "draft_year": r.get("draftYear"),
            "draft_overall": r.get("overallPickNumber") or r.get("draftOverall"),
            "gp": gp,
            "g": g,
            "a": a,
            "pts": pts,
            "ppg": round(pts / gp, 2) if gp > 0 else 0.0,
            "pim": int(r.get("penaltyMinutes") or 0),
            "gwg": int(r.get("gameWinningGoals") or 0),
            "plus_minus": int(r.get("plusMinus") or 0),
            "po_gp": int(po.get("gp") or r.get("playoffGamesPlayed") or 0),
            "po_g": int(po.get("g") or r.get("playoffGoals") or 0),
            "po_a": int(po.get("a") or r.get("playoffAssists") or 0),
            "po_pts": int(po.get("pts") or r.get("playoffPoints") or 0),
            "po_gwg": int(po.get("gwg") or 0),
        }

    for pid, am in active_meta.items():
        if am["pos"] == "G" or pid in sk_by_id:
            continue
        pce = club_skater_pace.get(pid, {})
        gp = int(pce.get("gp") or 0)
        g = int(pce.get("g") or 0)
        a = int(pce.get("a") or 0)
        pts = int(pce.get("pts") or 0)
        po = po_by_id.get(pid, {})
        sk_by_id[pid] = {
            "player_id": pid,
            "name": am["name"],
            "pos": am["pos"],
            "active": True,
            "sweater": am.get("sweater"),
            "retired_number": None,
            "hhof": False,
            "headshot": am.get("headshot"),
            "birth_date": am.get("birth_date"),
            "country": am.get("country"),
            "draft_year": None,
            "draft_overall": None,
            "gp": gp,
            "g": g,
            "a": a,
            "pts": pts,
            "ppg": round(pts / gp, 2) if gp > 0 else 0.0,
            "pim": 0,
            "gwg": 0,
            "plus_minus": 0,
            "po_gp": int(po.get("gp") or 0),
            "po_g": int(po.get("g") or 0),
            "po_a": int(po.get("a") or 0),
            "po_pts": int(po.get("pts") or 0),
            "po_gwg": int(po.get("gwg") or 0),
        }

    # Goalies: certains endpoints separent gameTypeId=2 et gameTypeId=3, d'autres renvoient reg+playoff sur une ligne
    gl_po_by_id: dict[int, dict[str, int]] = {}
    for r in gl_records_raw:
        if int(r.get("gameTypeId") or 2) != 3:
            continue
        raw_pid = r.get("playerId") or r.get("id")
        if raw_pid is None:
            continue
        pid = int(raw_pid)
        gl_po_by_id[pid] = {
            "po_gp": int(r.get("gamesPlayed") or 0),
            "po_w": int(r.get("wins") or 0),
            "po_so": int(r.get("shutouts") or 0),
        }

    gl_by_id: dict[int, dict[str, Any]] = {}
    for r in gl_records_raw:
        if r.get("gameTypeId") is not None and int(r.get("gameTypeId") or 2) != 2:
            continue
        raw_pid = r.get("playerId") or r.get("id")
        if raw_pid is None:
            continue
        pid = int(raw_pid)
        gp = int(r.get("gamesPlayed") or 0)
        if pid in gl_by_id and gl_by_id[pid]["gp"] >= gp:
            continue
        am = active_meta.get(pid)
        name = _extract_name(r, am["name"] if am else f"Goalie {pid}")
        gpo = gl_po_by_id.get(pid, {})
        gl_by_id[pid] = {
            "player_id": pid,
            "name": name,
            "pos": "G",
            "active": pid in active_meta,
            "sweater": am.get("sweater") if am else None,
            "hhof": name.lower() in HHOF_NAMES,
            "headshot": am.get("headshot") if am else None,
            "birth_date": r.get("birthDate") or (am.get("birth_date") if am else None),
            "country": r.get("birthCountry") or (am.get("country") if am else None),
            "gp": gp,
            "w": int(r.get("wins") or 0),
            "l": int(r.get("losses") or 0),
            "t": int(r.get("ties") or 0),
            "otl": int(r.get("overtimeLosses") or r.get("otLosses") or 0),
            "so": int(r.get("shutouts") or 0),
            "gaa": round(float(r.get("goalsAgainstAverage") or r.get("goalsAgainstAvg") or 0.0), 2),
            "sv_pct": round(float(r.get("savePct") or r.get("savePctg") or 0.0), 3),
            "po_gp": int(gpo.get("po_gp") or r.get("playoffGamesPlayed") or 0),
            "po_w": int(gpo.get("po_w") or r.get("playoffWins") or 0),
            "po_so": int(gpo.get("po_so") or r.get("playoffShutouts") or 0),
        }

    for pid, am in active_meta.items():
        if am["pos"] != "G" or pid in gl_by_id:
            continue
        pce = club_goalie_pace.get(pid, {})
        gl_by_id[pid] = {
            "player_id": pid,
            "name": am["name"],
            "pos": "G",
            "active": True,
            "sweater": am.get("sweater"),
            "hhof": False,
            "headshot": am.get("headshot"),
            "birth_date": am.get("birth_date"),
            "country": am.get("country"),
            "gp": int(pce.get("gp") or 0),
            "w": int(pce.get("w") or 0),
            "l": 0,
            "t": 0,
            "otl": 0,
            "so": int(pce.get("so") or 0),
            "gaa": 0.0,
            "sv_pct": 0.0,
            "po_gp": 0,
            "po_w": 0,
            "po_so": 0,
        }

    all_skaters = list(sk_by_id.values())
    all_goalies = list(gl_by_id.values())

    # 4. Parallel enrichment via api-web.nhle.com/v1/player/{id}/landing for active roster + top legends
    top_sk_ids = [s["player_id"] for s in sorted(all_skaters, key=lambda x: -x["pts"])[:45]]
    top_gl_ids = [g["player_id"] for g in sorted(all_goalies, key=lambda x: -x["w"])[:25]]
    enrich_ids = list(dict.fromkeys(list(active_meta.keys()) + top_sk_ids + top_gl_ids))

    enriched: dict[int, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(_fetch_player_landing_bos, pid): pid for pid in enrich_ids}
        for fut in concurrent.futures.as_completed(futs):
            res = fut.result()
            if res:
                enriched[res["player_id"]] = res

    for s in all_skaters:
        e = enriched.get(s["player_id"])
        if not e:
            continue
        s["birth_date"] = s["birth_date"] or e["birth_date"]
        s["country"] = s["country"] or e["country"]
        s["headshot"] = s["headshot"] or e["headshot"]
        s["draft_year"] = e["draft_year"]
        s["draft_overall"] = e["draft_overall"]
        if s["gwg"] == 0 and e["reg_gwg"] > 0:
            s["gwg"] = e["reg_gwg"]
        if s["plus_minus"] == 0 and e["reg_pm"] != 0:
            s["plus_minus"] = e["reg_pm"]
        if e["po_gp"] > 0:
            s["po_gp"] = e["po_gp"]
            s["po_g"] = e["po_g"]
            s["po_a"] = e["po_a"]
            s["po_pts"] = e["po_pts"]
            s["po_gwg"] = e["po_gwg"]

    for g in all_goalies:
        e = enriched.get(g["player_id"])
        if not e:
            continue
        g["birth_date"] = g["birth_date"] or e["birth_date"]
        g["country"] = g["country"] or e["country"]
        g["headshot"] = g["headshot"] or e["headshot"]
        if g["gaa"] == 0.0 and e["gaa"] > 0:
            g["gaa"] = e["gaa"]
        if g["sv_pct"] == 0.0 and e["sv_pct"] > 0:
            g["sv_pct"] = e["sv_pct"]
        if e["po_gp"] > 0:
            g["po_gp"] = e["po_gp"]
            g["po_w"] = e["po_w"]
            g["po_so"] = e["po_so"]

    # 5. Compute exact All-Time Ranks & Next Legend Targets
    by_pts = sorted(all_skaters, key=lambda x: (-x["pts"], -x["g"], x["gp"]))
    by_g = sorted(all_skaters, key=lambda x: (-x["g"], -x["pts"], x["gp"]))
    by_a = sorted(all_skaters, key=lambda x: (-x["a"], -x["pts"], x["gp"]))
    by_gp = sorted(all_skaters, key=lambda x: (-x["gp"], -x["pts"]))

    for idx, item in enumerate(by_pts, 1):
        item["rank_pts"] = idx
    for idx, item in enumerate(by_g, 1):
        item["rank_g"] = idx
    for idx, item in enumerate(by_a, 1):
        item["rank_a"] = idx
    for idx, item in enumerate(by_gp, 1):
        item["rank_gp"] = idx

    for item in by_pts:
        if item["active"]:
            item["next_pts_target"] = _find_next_target(by_pts, item["player_id"], "pts")
            item["next_g_target"] = _find_next_target(by_g, item["player_id"], "g")
            item["next_a_target"] = _find_next_target(by_a, item["player_id"], "a")
            item["next_gp_target"] = _find_next_target(by_gp, item["player_id"], "gp")

    gl_by_w = sorted(all_goalies, key=lambda x: (-x["w"], -x["gp"]))
    gl_by_gp = sorted(all_goalies, key=lambda x: (-x["gp"], -x["w"]))
    gl_by_so = sorted(all_goalies, key=lambda x: (-x["so"], -x["w"]))
    for idx, item in enumerate(gl_by_w, 1):
        item["rank_w"] = idx
    for idx, item in enumerate(gl_by_gp, 1):
        item["rank_gp"] = idx
    for idx, item in enumerate(gl_by_so, 1):
        item["rank_so"] = idx
    for item in gl_by_w:
        if item["active"]:
            item["next_w_target"] = _find_next_target(gl_by_w, item["player_id"], "w")
            item["next_so_target"] = _find_next_target(gl_by_so, item["player_id"], "so")
            item["next_gp_target"] = _find_next_target(gl_by_gp, item["player_id"], "gp")

    po_skaters_sorted = sorted(
        [
            {
                "player_id": s["player_id"],
                "name": s["name"],
                "pos": s["pos"],
                "active": s["active"],
                "retired_number": s["retired_number"],
                "gp": s["po_gp"],
                "g": s["po_g"],
                "a": s["po_a"],
                "pts": s["po_pts"],
                "gwg": s["po_gwg"],
                "ppg": round(s["po_pts"] / max(1, s["po_gp"]), 2),
            }
            for s in all_skaters
            if s["po_gp"] > 0
        ],
        key=lambda x: (-x["pts"], -x["g"], x["gp"]),
    )
    for idx, item in enumerate(po_skaters_sorted, 1):
        item["rank_po_pts"] = idx

    # 6. Active Bruins Climbing Radar
    active_climb: list[dict[str, Any]] = []
    for s in by_pts:
        if not s["active"]:
            continue
        pace = club_skater_pace.get(s["player_id"], {})
        s_gp = max(1, int(pace.get("gp") or 0))
        pts_per_g = (pace.get("pts", 0) / s_gp) if pace.get("gp", 0) >= 3 else s["ppg"]
        g_per_g = (pace.get("g", 0) / s_gp) if pace.get("gp", 0) >= 3 else (s["g"] / max(1, s["gp"]))

        climbs: list[dict[str, Any]] = []
        if s.get("next_pts_target"):
            t = s["next_pts_target"]
            eta_gp = round(t["gap"] / pts_per_g) if pts_per_g > 0.05 else None
            climbs.append(
                {
                    "kind": "legend",
                    "metric": "PTS",
                    "current": s["pts"],
                    "target": t["value"],
                    "gap": t["gap"],
                    "label": f"Pass {t['name']} (#{t['rank']} All-Time PTS)",
                    "pct": round(min(99.5, (s["pts"] / max(1, t["value"])) * 100), 1),
                    "eta_gp": eta_gp,
                }
            )
        if s.get("next_g_target") and s["g"] >= 20:
            t = s["next_g_target"]
            eta_gp = round(t["gap"] / g_per_g) if g_per_g > 0.03 else None
            climbs.append(
                {
                    "kind": "legend",
                    "metric": "G",
                    "current": s["g"],
                    "target": t["value"],
                    "gap": t["gap"],
                    "label": f"Pass {t['name']} (#{t['rank']} All-Time Goals)",
                    "pct": round(min(99.5, (s["g"] / max(1, t["value"])) * 100), 1),
                    "eta_gp": eta_gp,
                }
            )
        nxt_pts_ms = _next_round_milestone(s["pts"], [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1100, 1200])
        if nxt_pts_ms and (nxt_pts_ms - s["pts"]) <= 95:
            gap = nxt_pts_ms - s["pts"]
            eta_gp = round(gap / pts_per_g) if pts_per_g > 0.05 else None
            climbs.append(
                {
                    "kind": "milestone",
                    "metric": "PTS",
                    "current": s["pts"],
                    "target": nxt_pts_ms,
                    "gap": gap,
                    "label": f"{nxt_pts_ms:,} Bruins Points Milestone",
                    "pct": round(min(99.5, (s["pts"] / nxt_pts_ms) * 100), 1),
                    "eta_gp": eta_gp,
                }
            )
        nxt_gp_ms = _next_round_milestone(s["gp"], [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000])
        if nxt_gp_ms and (nxt_gp_ms - s["gp"]) <= 45:
            gap = nxt_gp_ms - s["gp"]
            climbs.append(
                {
                    "kind": "milestone",
                    "metric": "GP",
                    "current": s["gp"],
                    "target": nxt_gp_ms,
                    "gap": gap,
                    "label": f"{nxt_gp_ms:,} Bruins Games Played",
                    "pct": round(min(99.5, (s["gp"] / nxt_gp_ms) * 100), 1),
                    "eta_gp": gap,
                }
            )
        if climbs:
            active_climb.append(
                {
                    "player_id": s["player_id"],
                    "name": s["name"],
                    "pos": s["pos"],
                    "sweater": s["sweater"],
                    "headshot": s["headshot"],
                    "line": f"{s['g']}-{s['a']}\u2014{s['pts']} in {s['gp']} GP",
                    "rank_label": f"#{s['rank_pts']} All-Time PTS \u00b7 #{s['rank_g']} G",
                    "climbs": climbs[:3],
                    "priority": s["pts"],
                }
            )

    for g in gl_by_w:
        if not g["active"]:
            continue
        climbs_g: list[dict[str, Any]] = []
        if g.get("next_w_target"):
            t = g["next_w_target"]
            climbs_g.append(
                {
                    "kind": "legend",
                    "metric": "W",
                    "current": g["w"],
                    "target": t["value"],
                    "gap": t["gap"],
                    "label": f"Pass {t['name']} (#{t['rank']} All-Time Goalie Wins)",
                    "pct": round(min(99.5, (g["w"] / max(1, t["value"])) * 100), 1),
                    "eta_gp": None,
                }
            )
        nxt_w = _next_round_milestone(g["w"], [10, 25, 50, 100, 150, 200, 250, 300])
        if nxt_w and (nxt_w - g["w"]) <= 35:
            climbs_g.append(
                {
                    "kind": "milestone",
                    "metric": "W",
                    "current": g["w"],
                    "target": nxt_w,
                    "gap": nxt_w - g["w"],
                    "label": f"{nxt_w} Bruins Career Wins",
                    "pct": round(min(99.5, (g["w"] / nxt_w) * 100), 1),
                    "eta_gp": None,
                }
            )
        if climbs_g:
            active_climb.append(
                {
                    "player_id": g["player_id"],
                    "name": g["name"],
                    "pos": "G",
                    "sweater": g["sweater"],
                    "headshot": g["headshot"],
                    "line": f"{g['w']}W-{g['l']}L ({g['so']} SO) in {g['gp']} GP",
                    "rank_label": f"#{g['rank_w']} All-Time Wins \u00b7 #{g['rank_so']} SO",
                    "climbs": climbs_g[:2],
                    "priority": g["w"] * 5,
                }
            )

    active_climb.sort(key=lambda x: -x["priority"])

    # 7. On This Day Birthdays (today + next 21 days from enriched active & legend bios)
    window_mmdds = [(now + timedelta(days=d)).strftime("%m-%d") for d in range(22)]
    today_birthdays: list[dict[str, Any]] = []
    upcoming_birthdays: list[dict[str, Any]] = []

    def _collect_bdays(pool: list[dict[str, Any]], is_goalie: bool = False) -> None:
        for item in pool:
            bd = item.get("birth_date")
            if not bd or len(str(bd)) < 10:
                continue
            mmdd = str(bd)[5:10]
            if mmdd not in window_mmdds:
                continue
            year = int(str(bd)[:4])
            entry = {
                "player_id": item["player_id"],
                "name": item["name"],
                "pos": item["pos"],
                "active": item["active"],
                "birth_date": str(bd)[:10],
                "mmdd": mmdd,
                "age": now.year - year,
                "stat_line": (
                    f"{item['w']}W, {item['so']} SO in {item['gp']} GP"
                    if is_goalie
                    else f"{item['g']}-{item['a']}\u2014{item['pts']} in {item['gp']} GP"
                ),
                "sort_val": item["w"] * 5 if is_goalie else item["pts"],
            }
            if mmdd == today_mmdd:
                today_birthdays.append(entry)
            else:
                upcoming_birthdays.append(entry)

    _collect_bdays(all_skaters, False)
    _collect_bdays(all_goalies, True)
    today_birthdays.sort(key=lambda x: -x["sort_val"])
    upcoming_birthdays.sort(key=lambda x: (window_mmdds.index(x["mmdd"]), -x["sort_val"]))

    today_events = [e for e in ICONIC_DATES if e["mmdd"] == today_mmdd]
    month_prefix = today_mmdd[:2]
    featured_events = today_events + [e for e in ICONIC_DATES if e["mmdd"] != today_mmdd and e["mmdd"].startswith(month_prefix)]
    if len(featured_events) < 4:
        featured_events.extend([e for e in ICONIC_DATES if e not in featured_events][: 4 - len(featured_events)])

    # Compact output tables: Top 120 all-time skaters + ALL active skaters
    keep_skaters = []
    seen_sk: set[int] = set()
    for item in by_pts[:120] + [s for s in by_pts if s["active"]]:
        if item["player_id"] not in seen_sk:
            seen_sk.add(item["player_id"])
            keep_skaters.append(item)

    keep_goalies = []
    seen_gl: set[int] = set()
    for item in gl_by_w[:60] + [g for g in gl_by_w if g["active"]]:
        if item["player_id"] not in seen_gl:
            seen_gl.add(item["player_id"])
            keep_goalies.append(item)

    hr_cache = load_hr_cache()
    otd_games_today = list((hr_cache.get("otd_games_by_mmdd") or {}).get(today_mmdd) or [])
    otd_record = {
        "gp": len(otd_games_today),
        "w": sum(1 for g in otd_games_today if g.get("res") == "W"),
        "l": sum(1 for g in otd_games_today if g.get("res") == "L"),
        "t": sum(1 for g in otd_games_today if g.get("res") == "T"),
        "otl": sum(1 for g in otd_games_today if g.get("res") == "OTL"),
    }

    artifact = {
        "season": season,
        "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today_mmdd": today_mmdd,
        "today_label": now.strftime("%B %d, %Y"),
        "franchise_totals": {
            "founded": 1924,
            "seasons_count": int(season[:4]) - 1924 + 1,
            "regular_season": ft_reg,
            "playoffs": ft_po,
            "total_skaters_all_time": len(all_skaters),
            "total_goalies_all_time": len(all_goalies),
            "cups": len(STANLEY_CUPS),
            "retired_numbers_count": len(RETIRED_NUMBERS),
        },
        "on_this_day": {
            "mmdd": today_mmdd,
            "birthdays": today_birthdays[:12],
            "upcoming_birthdays": upcoming_birthdays[:12],
            "events": featured_events[:6],
            "games": otd_games_today[:16],
            "games_record": otd_record,
        },
        "active_climb": active_climb[:14],
        "skater_records": keep_skaters,
        "goalie_records": keep_goalies,
        "playoff_skaters": po_skaters_sorted[:80],
        "rafters": {
            "cups": STANLEY_CUPS,
            "retired_numbers": RETIRED_NUMBERS,
            "trophy_room": TROPHY_ROOM,
            "active_honors": ACTIVE_HONORS,
        },
        "eras": FRANCHISE_ERAS,
        "captains": CAPTAINS_LINEAGE,
        "hr_sources": hr_cache.get("sources") or {},
        "single_season_records": hr_cache.get("single_season_records") or {},
        "point_shares": hr_cache.get("point_shares") or {},
        "season_history": hr_cache.get("season_history") or [],
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact


def export_vault_1924(season: str = "20262027", out_path: Path = OUT_PATH) -> Path | None:
    """Safe wrapper for daily pipeline & offline tests."""
    if os.environ.get("HOCKEY_OFFLINE") == "1" and out_path.exists():
        return out_path
    try:
        build_vault_1924(season=season, out_path=out_path)
        return out_path
    except Exception as exc:
        print(f"[WARN] vault_1924 live refresh skipped ({exc}); keeping existing artifact if present.")
        return out_path if out_path.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Bruins Vault 1924 artifact.")
    ap.add_argument("--season", default="20262027")
    args = ap.parse_args()
    art = build_vault_1924(season=args.season)
    ft = art["franchise_totals"]
    print(
        f"[OK] vault_1924.json built -> {ft['total_skaters_all_time']} skaters, "
        f"{ft['total_goalies_all_time']} goalies, {len(art['playoff_skaters'])} playoff leaders, "
        f"{len(art['active_climb'])} active climbs"
    )
    for c in art["active_climb"][:4]:
        top = c["climbs"][0]["label"] if c["climbs"] else ""
        print(f"  - {c['name']} ({c['line']} | {c['rank_label']}) -> {top}")


if __name__ == "__main__":
    main()
