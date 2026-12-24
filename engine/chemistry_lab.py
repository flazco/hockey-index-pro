"""Boston Bruins 03 ? Chemistry & Lineup Lab Engine (Milestone 4).

Computes 5v5 Forward Trios, Defense Pairs, Special Teams units (PP/PK),
full 5v5 WOWY (With Or Without You) matrix, deployment (OZS%/DZS%),
objective ATT/DEF grades, and Assistant GM tactical notes directly from
`data_lake/{season}/stints_xg.parquet` using Polars.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
DATA_LAKE = ROOT / "data_lake"
OUT_DIR = ROOT / "web" / "public" / "data"

API_HEADERS = {
    "User-Agent": "FLAZCO-HockeyIndexPro/4.2 (+https://github.com/flazco/hockey-index-pro)",
    "Accept": "application/json",
}


def _http_json(url: str, timeout: int = 14) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=API_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _parse_ids(val: Any) -> list[int]:
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [int(x) for x in val if x is not None]
    if isinstance(val, str):
        return [int(x) for x in re.findall(r"\d+", val)]
    return []


def _empty_bucket() -> dict[str, float]:
    return {
        "toi": 0.0,
        "cf": 0.0,
        "ca": 0.0,
        "ff": 0.0,
        "fa": 0.0,
        "gf": 0.0,
        "ga": 0.0,
        "xgf": 0.0,
        "xga": 0.0,
        "ozs": 0.0,
        "dzs": 0.0,
        "nzs": 0.0,
    }


def _add_bucket(b: dict[str, float], dur: float, cf: float, ca: float, ff: float, fa: float, gf: float, ga: float, xgf: float, xga: float, zs: str) -> None:
    b["toi"] += dur
    b["cf"] += cf
    b["ca"] += ca
    b["ff"] += ff
    b["fa"] += fa
    b["gf"] += gf
    b["ga"] += ga
    b["xgf"] += xgf
    b["xga"] += xga
    if zs == "O":
        b["ozs"] += 1.0
    elif zs == "D":
        b["dzs"] += 1.0
    elif zs == "N":
        b["nzs"] += 1.0


def _sub_bucket(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
    return {k: max(0.0, a.get(k, 0.0) - b.get(k, 0.0)) for k in _empty_bucket()}


def _pct(num: float, den: float) -> float:
    return round(100.0 * num / den, 1) if den > 0 else 50.0


def _per60(val: float, toi_sec: float) -> float:
    return round(val * 3600.0 / toi_sec, 2) if toi_sec > 0 else 0.0


def _att_grade(xgf60: float) -> str:
    if xgf60 >= 3.35:
        return "A+"
    if xgf60 >= 3.05:
        return "A"
    if xgf60 >= 2.80:
        return "A-"
    if xgf60 >= 2.60:
        return "B+"
    if xgf60 >= 2.40:
        return "B"
    if xgf60 >= 2.20:
        return "B-"
    if xgf60 >= 1.95:
        return "C+"
    if xgf60 >= 1.70:
        return "C"
    return "D"


def _def_grade(xga60: float) -> str:
    if xga60 <= 1.75:
        return "A+"
    if xga60 <= 1.95:
        return "A"
    if xga60 <= 2.15:
        return "A-"
    if xga60 <= 2.35:
        return "B+"
    if xga60 <= 2.55:
        return "B"
    if xga60 <= 2.75:
        return "B-"
    if xga60 <= 2.95:
        return "C+"
    if xga60 <= 3.25:
        return "C"
    return "D"


def _trio_identity(xgf_pct: float, xgf60: float, xga60: float, ozs_pct: float) -> str:
    if xgf60 >= 2.85 and xga60 <= 2.40:
        return "DOMINANT TOP LINE"
    if xgf60 >= 2.75:
        return "SCORING LINE"
    if xga60 <= 2.15 and ozs_pct <= 48.0:
        return "SHUTDOWN LINE"
    if xgf_pct >= 52.0:
        return "TWO-WAY DRIVERS"
    if ozs_pct < 44.0:
        return "CHECKING LINE"
    return "ENERGY / DEPTH LINE"


def _pair_identity(xgf_pct: float, xgf60: float, xga60: float, ozs_pct: float) -> str:
    if xgf_pct >= 54.0 and xga60 <= 2.30:
        return "TOP-PAIR DRIVERS"
    if xga60 <= 2.15:
        return "SHUTDOWN PAIR"
    if xgf60 >= 2.65:
        return "PUCK-MOVING PAIR"
    if xgf_pct >= 50.0:
        return "TWO-WAY PAIR"
    if ozs_pct < 45.0:
        return "HEAVY D-ZONE PAIR"
    return "DEPTH / SHELTERED"


def _format_metrics(b: dict[str, float]) -> dict[str, Any]:
    toi = b["toi"]
    xgf_pct = _pct(b["xgf"], b["xgf"] + b["xga"])
    cf_pct = _pct(b["cf"], b["cf"] + b["ca"])
    ff_pct = _pct(b["ff"], b["ff"] + b["fa"])
    ozs_pct = _pct(b["ozs"], b["ozs"] + b["dzs"]) if (b["ozs"] + b["dzs"]) > 0 else 50.0
    xgf60 = _per60(b["xgf"], toi)
    xga60 = _per60(b["xga"], toi)
    return {
        "toi_min": round(toi / 60.0, 1),
        "cf": int(round(b["cf"])),
        "ca": int(round(b["ca"])),
        "cf_pct": cf_pct,
        "ff_pct": ff_pct,
        "gf": int(round(b["gf"])),
        "ga": int(round(b["ga"])),
        "xgf": round(b["xgf"], 2),
        "xga": round(b["xga"], 2),
        "xgf_pct": xgf_pct,
        "xgf60": xgf60,
        "xga60": xga60,
        "ozs": int(round(b["ozs"])),
        "dzs": int(round(b["dzs"])),
        "ozs_pct": ozs_pct,
        "att_grade": _att_grade(xgf60),
        "def_grade": _def_grade(xga60),
    }


def _load_bos_metadata(season: str) -> dict[int, dict[str, Any]]:
    meta: dict[int, dict[str, Any]] = {}

    def _ensure(pid: int) -> dict[str, Any]:
        if pid not in meta:
            meta[pid] = {
                "player_id": pid,
                "name": f"Player {pid}",
                "pos": "F",
                "pos_group": "F",
                "shoots": "L",
                "sweater": None,
                "headshot": None,
                "active": False,
                "ovr": 50,
                "archetype": "",
                "gp": 0,
                "g": 0,
                "a": 0,
                "pts": 0,
                "plus_minus": 0,
                "cap_hit": None,
            }
        return meta[pid]

    # 1. Local rosters.parquet (if present in data_lake)
    for rpath in (DATA_LAKE / season / "rosters.parquet", DATA_LAKE / "20252026" / "rosters.parquet"):
        if not rpath.exists():
            continue
        try:
            rdf = pl.read_parquet(rpath)
            cols = set(rdf.columns)
            if "team" in cols:
                rdf = rdf.filter(pl.col("team") == "BOS")
            elif "team_abbrev" in cols:
                rdf = rdf.filter(pl.col("team_abbrev") == "BOS")
            for row in rdf.iter_rows(named=True):
                raw_pid = row.get("player_id") or row.get("id")
                if raw_pid is None:
                    continue
                m = _ensure(int(raw_pid))
                nm = row.get("name") or row.get("full_name") or row.get("player_name")
                if nm and m["name"].startswith("Player "):
                    m["name"] = str(nm)
                pos = str(row.get("position") or row.get("pos") or row.get("position_code") or "").upper()
                if pos in ("C", "L", "R", "LW", "RW", "D", "G"):
                    m["pos"] = "L" if pos == "LW" else ("R" if pos == "RW" else pos)
                    m["pos_group"] = "D" if m["pos"] == "D" else ("G" if m["pos"] == "G" else "F")
                sh = str(row.get("shoots") or row.get("shoots_catches") or "").upper()
                if sh in ("L", "R"):
                    m["shoots"] = sh
                if row.get("sweater") or row.get("sweater_number"):
                    m["sweater"] = int(row.get("sweater") or row.get("sweater_number"))
        except Exception:
            pass

    # 2. war_board.json (OVR, archetype, cap_hit, roles, names)
    wb_path = OUT_DIR / "war_board.json"
    if wb_path.exists():
        try:
            wb = json.loads(wb_path.read_text(encoding="utf-8"))
            plist = wb.get("players") or wb.get("rows") or wb.get("skaters") or (wb if isinstance(wb, list) else [])
            for p in plist:
                if str(p.get("team") or p.get("team_abbrev") or "BOS").upper() != "BOS":
                    continue
                raw_pid = p.get("player_id") or p.get("id")
                if raw_pid is None:
                    continue
                m = _ensure(int(raw_pid))
                if p.get("name"):
                    m["name"] = str(p["name"])
                pos = str(p.get("position") or p.get("pos") or "").upper()
                if pos in ("C", "L", "R", "LW", "RW", "D", "G"):
                    m["pos"] = "L" if pos == "LW" else ("R" if pos == "RW" else pos)
                    m["pos_group"] = "D" if m["pos"] == "D" else ("G" if m["pos"] == "G" else "F")
                raw_ovr = p.get("ovr") if p.get("ovr") is not None else (p.get("ovr_score") if p.get("ovr_score") is not None else p.get("overall"))
                if raw_ovr is not None:
                    m["ovr"] = int(round(float(raw_ovr)))
                if p.get("archetype") or p.get("role_label") or p.get("role"):
                    m["archetype"] = str(p.get("archetype") or p.get("role_label") or p.get("role"))
                if p.get("headshot"):
                    m["headshot"] = str(p["headshot"])
                if p.get("sweater") is not None:
                    m["sweater"] = int(p["sweater"])
                if p.get("cap_hit") is not None:
                    m["cap_hit"] = float(p["cap_hit"])
                if p.get("shoots") in ("L", "R"):
                    m["shoots"] = str(p["shoots"])
        except Exception:
            pass

    # 3. player_cards_v2.json (additional OVR, archetype, stats, shoots)
    pc_path = OUT_DIR / "player_cards_v2.json"
    if pc_path.exists():
        try:
            pc = json.loads(pc_path.read_text(encoding="utf-8"))
            cards = pc.get("players") or pc.get("cards") or (pc if isinstance(pc, dict) else {})
            iterable = cards.values() if isinstance(cards, dict) else cards
            for p in iterable:
                if not isinstance(p, dict):
                    continue
                if str(p.get("team") or p.get("team_abbrev") or "").upper() != "BOS":
                    continue
                raw_pid = p.get("player_id") or p.get("id")
                if raw_pid is None:
                    continue
                m = _ensure(int(raw_pid))
                if p.get("name"):
                    m["name"] = str(p["name"])
                pos = str(p.get("position") or p.get("pos") or "").upper()
                if pos in ("C", "L", "R", "LW", "RW", "D", "G"):
                    m["pos"] = "L" if pos == "LW" else ("R" if pos == "RW" else pos)
                    m["pos_group"] = "D" if m["pos"] == "D" else ("G" if m["pos"] == "G" else "F")
                if p.get("ovr") is not None and m["ovr"] == 50:
                    m["ovr"] = int(round(float(p["ovr"])))
                if (p.get("archetype") or p.get("role_label")) and not m["archetype"]:
                    m["archetype"] = str(p.get("archetype") or p.get("role_label"))
                if p.get("shoots") in ("L", "R"):
                    m["shoots"] = str(p["shoots"])
                if p.get("headshot") and not m["headshot"]:
                    m["headshot"] = str(p["headshot"])
        except Exception:
            pass

    # 4. Live NHL API Active Roster (authoritative active list, shootsCatches, sweaters, headshots)
    try:
        r_api = _http_json("https://api-web.nhle.com/v1/roster/BOS/current", timeout=12)
        for group_key, grp in (("forwards", "F"), ("defensemen", "D"), ("goalies", "G")):
            for p in r_api.get(group_key) or []:
                pid = int(p["id"])
                m = _ensure(pid)
                fn = (p.get("firstName") or {}).get("default", "")
                ln = (p.get("lastName") or {}).get("default", "")
                if fn or ln:
                    m["name"] = f"{fn} {ln}".strip()
                pc_code = str(p.get("positionCode") or grp).upper()
                m["pos"] = "L" if pc_code == "LW" else ("R" if pc_code == "RW" else pc_code)
                m["pos_group"] = grp
                if p.get("shootsCatches") in ("L", "R"):
                    m["shoots"] = str(p["shootsCatches"])
                if p.get("sweaterNumber") is not None:
                    m["sweater"] = int(p["sweaterNumber"])
                if p.get("headshot"):
                    m["headshot"] = str(p["headshot"])
                m["active"] = True
    except Exception:
        pass

    # 5. Live NHL Club Stats for current season (GP, G, A, PTS, +/-)
    try:
        cs = _http_json(f"https://api-web.nhle.com/v1/club-stats/BOS/{season}/2", timeout=12)
        for p in cs.get("skaters") or []:
            pid = int(p["playerId"])
            m = _ensure(pid)
            fn = (p.get("firstName") or {}).get("default", "")
            ln = (p.get("lastName") or {}).get("default", "")
            if (fn or ln) and m["name"].startswith("Player "):
                m["name"] = f"{fn} {ln}".strip()
            pc_code = str(p.get("positionCode") or "").upper()
            if pc_code in ("C", "L", "R", "LW", "RW", "D"):
                m["pos"] = "L" if pc_code == "LW" else ("R" if pc_code == "RW" else pc_code)
                m["pos_group"] = "D" if m["pos"] == "D" else "F"
            if p.get("headshot") and not m["headshot"]:
                m["headshot"] = str(p["headshot"])
            m["gp"] = int(p.get("gamesPlayed") or 0)
            m["g"] = int(p.get("goals") or 0)
            m["a"] = int(p.get("assists") or 0)
            m["pts"] = int(p.get("points") or 0)
            m["plus_minus"] = int(p.get("plusMinus") or 0)
    except Exception:
        pass

    return meta


def _fallback_archetype(m: dict[str, Any], stats: dict[str, Any]) -> str:
    if m.get("archetype"):
        return str(m["archetype"])
    xgf60 = float(stats.get("xgf60") or 2.3)
    xga60 = float(stats.get("xga60") or 2.4)
    if m["pos_group"] == "D":
        if xgf60 >= 2.65 and xga60 <= 2.35:
            return "Two-Way Top-Pair D"
        if xgf60 >= 2.60:
            return "Puck-Moving D"
        if xga60 <= 2.25:
            return "Shutdown Specialist"
        return "Balanced Defenseman"
    if m["pos"] == "C":
        if xgf60 >= 2.75 and xga60 <= 2.35:
            return "Two-Way Driver"
        if xga60 <= 2.25:
            return "Shutdown Center"
        return "Middle-Six Center"
    if xgf60 >= 2.85:
        return "Scoring Winger"
    if xga60 <= 2.25:
        return "Two-Way Winger"
    return "Depth / Energy Winger"


def _order_trio(ids: list[int], meta: dict[int, dict[str, Any]]) -> list[int]:
    """Order 3 forwards as [LW, C, RW]."""
    pool = list(ids)
    center = next((p for p in pool if meta.get(p, {}).get("pos") == "C"), None)
    if center is not None:
        pool.remove(center)
    left = next((p for p in pool if meta.get(p, {}).get("pos") == "L"), None)
    if left is None and pool:
        left = next((p for p in pool if meta.get(p, {}).get("shoots") == "L"), pool[0])
    if left is not None and left in pool:
        pool.remove(left)
    right = pool[0] if pool else None
    if center is None and len(pool) > 1:
        center = pool[1]
    res = [x for x in (left, center, right) if x is not None]
    for p in ids:
        if p not in res:
            res.append(p)
    return res[:3]


def _order_pair(ids: list[int], meta: dict[int, dict[str, Any]]) -> list[int]:
    """Order 2 defensemen as [LD (L), RD (R)]."""
    if len(ids) != 2:
        return ids
    a, b = ids
    sa = meta.get(a, {}).get("shoots", "L")
    sb = meta.get(b, {}).get("shoots", "R")
    if sa == "R" and sb == "L":
        return [b, a]
    return [a, b]



def _short_name(pid: int, meta: dict[int, dict[str, Any]]) -> str:
    full = meta.get(pid, {}).get("name", f"#{pid}").strip()
    parts = full.split()
    if len(parts) < 2:
        return full
    last = parts[-1]
    same_last = sum(1 for m in meta.values() if m.get("name", "").split()[-1:] == [last])
    return f"{parts[0][0]}. {last}" if same_last > 1 else last

def _build_tactical_notes(
    f_lines: list[dict[str, Any]],
    d_pairs: list[dict[str, Any]],
    wowy_pairs: list[dict[str, Any]],
    meta: dict[int, dict[str, Any]],
) -> list[dict[str, str]]:
    notes: list[dict[str, str]] = []
    if f_lines:
        top_f = max(f_lines, key=lambda x: x["metrics"]["xgf_pct"] if x["metrics"]["toi_min"] >= 15 else 0)
        if top_f["metrics"]["toi_min"] >= 15:
            names = " - ".join(_short_name(p, meta) for p in top_f["players"])
            notes.append({
                "tag": "ENGINE LINE",
                "tone": "gold",
                "text": f"{top_f['slot']} ({names}) drives Boston at 5v5: {top_f['metrics']['xgf_pct']:.1f}% xGF% ({top_f['metrics']['gf']}-{top_f['metrics']['ga']} GF-GA) across {top_f['metrics']['toi_min']:.0f} min.",
            })
    for dp in d_pairs:
        hands = [meta[p].get("shoots", "L") for p in dp["players"]]
        names = " - ".join(_short_name(p, meta) for p in dp["players"])
        if len(hands) == 2 and hands[0] == hands[1]:
            notes.append({
                "tag": "HANDEDNESS ALERT",
                "tone": "warn",
                "text": f"{dp['slot']} ({names}) is a same-hand {hands[0]}/{hands[1]} defense pair ? watch weak-side breakout pressure against heavy forechecks.",
            })
        archs = " ".join(meta[p].get("archetype", "").lower() for p in dp["players"])
        if "puck" not in archs and "offensive" not in archs and "two-way top" not in archs and dp["metrics"]["xgf60"] < 2.25:
            notes.append({
                "tag": "TRANSITION GAP",
                "tone": "brown",
                "text": f"{dp['slot']} ({names}) lacks a primary puck-mover ({dp['metrics']['xgf60']:.2f} xGF/60) ? best deployed on neutral/D-zone resets.",
            })
    if len(f_lines) >= 4:
        b6_avg = (f_lines[2]["metrics"]["xgf60"] + f_lines[3]["metrics"]["xgf60"]) / 2.0
        if b6_avg < 2.15:
            notes.append({
                "tag": "BOTTOM-6 OFFENSE",
                "tone": "warn",
                "text": f"Bottom-6 forward lines average {b6_avg:.2f} xGF/60 at 5v5 ? secondary scoring support is a key lever ahead of the Trade Deadline.",
            })
    if wowy_pairs:
        best_syn = max(
            (w for w in wowy_pairs if w["together"]["toi_min"] >= 40 and w["a_without_b"]["toi_min"] >= 20 and w["b_without_a"]["toi_min"] >= 20),
            key=lambda x: x["synergy_delta"],
            default=None,
        )
        if best_syn:
            notes.append({
                "tag": "TOP 5v5 SYNERGY",
                "tone": "pos",
                "text": f"{best_syn['player_a_name']} + {best_syn['player_b_name']} generate +{best_syn['synergy_delta']:.1f}% xGF% synergy when paired ({best_syn['together']['xgf_pct']:.1f}% xGF% in {best_syn['together']['toi_min']:.0f} min).",
            })
    if not notes:
        notes.append({
            "tag": "LINEUP BALANCED",
            "tone": "gold",
            "text": "Boston's 5v5 combinations show balanced territorial control across top-six forwards and top-four defensemen.",
        })
    return notes


def build_chemistry_lab(season: str = "20262027") -> dict[str, Any]:
    stints_path = DATA_LAKE / season / "stints_xg.parquet"
    if not stints_path.exists():
        # Fallback to latest available season parquet
        cands = sorted(DATA_LAKE.rglob("stints_xg.parquet"))
        if not cands:
            raise FileNotFoundError(f"No stints_xg.parquet found under {DATA_LAKE}")
        stints_path = cands[-1]
        season = stints_path.parent.name

    meta = _load_bos_metadata(season)

    df = pl.read_parquet(stints_path).filter(
        (pl.col("home_team") == "BOS") | (pl.col("away_team") == "BOS")
    )

    team_5v5 = _empty_bucket()
    team_pp = _empty_bucket()
    team_pk = _empty_bucket()

    indiv_5v5: dict[int, dict[str, float]] = defaultdict(_empty_bucket)
    indiv_pp: dict[int, dict[str, float]] = defaultdict(_empty_bucket)
    indiv_pk: dict[int, dict[str, float]] = defaultdict(_empty_bucket)

    trio_5v5: dict[tuple[int, int, int], dict[str, float]] = defaultdict(_empty_bucket)
    pair_5v5: dict[tuple[int, int], dict[str, float]] = defaultdict(_empty_bucket)
    wowy_5v5: dict[tuple[int, int], dict[str, float]] = defaultdict(_empty_bucket)
    pp_unit_5: dict[tuple[int, ...], dict[str, float]] = defaultdict(_empty_bucket)
    pk_unit_4: dict[tuple[int, ...], dict[str, float]] = defaultdict(_empty_bucket)

    bos_games: set[int] = set()

    for row in df.iter_rows(named=True):
        dur = float(row.get("duration_sec") or 0.0)
        if dur <= 0:
            continue
        gid = row.get("game_id")
        if gid is not None:
            bos_games.add(int(gid))

        is_home = row.get("home_team") == "BOS"
        bos_skaters = _parse_ids(row.get("home_skaters") if is_home else row.get("away_skaters"))
        bos_goalie = row.get("home_goalie") if is_home else row.get("away_goalie")
        opp_goalie = row.get("away_goalie") if is_home else row.get("home_goalie")
        bos_cnt = int(row.get("home_skater_count") if is_home else row.get("away_skater_count") or len(bos_skaters))
        opp_cnt = int(row.get("away_skater_count") if is_home else row.get("home_skater_count") or 5)

        cf = float((row.get("home_cf") if is_home else row.get("away_cf")) or 0.0)
        ca = float((row.get("away_cf") if is_home else row.get("home_cf")) or 0.0)
        ff = float((row.get("home_ff") if is_home else row.get("away_ff")) or 0.0)
        fa = float((row.get("away_ff") if is_home else row.get("home_ff")) or 0.0)
        gf = float((row.get("home_gf") if is_home else row.get("away_gf")) or 0.0)
        ga = float((row.get("away_gf") if is_home else row.get("home_gf")) or 0.0)
        xgf = float((row.get("home_xgf") if is_home else row.get("away_xgf")) or 0.0)
        xga = float((row.get("away_xgf") if is_home else row.get("home_xgf")) or 0.0)

        raw_zs = str(row.get("home_zone_start") or "").upper()
        if is_home:
            zs = raw_zs if raw_zs in ("O", "D", "N") else ""
        else:
            zs = "D" if raw_zs == "O" else ("O" if raw_zs == "D" else ("N" if raw_zs == "N" else ""))

        is_5v5 = bool(row.get("is_5v5")) or str(row.get("strength_state") or "") == "5v5"

        if is_5v5:
            _add_bucket(team_5v5, dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            uniq_sk = sorted(set(bos_skaters))
            for pid in uniq_sk:
                _add_bucket(indiv_5v5[pid], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            for a, b in itertools.combinations(uniq_sk, 2):
                _add_bucket(wowy_5v5[(a, b)], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)

            fwds = [p for p in uniq_sk if meta.get(p, {}).get("pos_group", "F") == "F"]
            defs = [p for p in uniq_sk if meta.get(p, {}).get("pos_group") == "D"]
            if len(fwds) == 3:
                _add_bucket(trio_5v5[(fwds[0], fwds[1], fwds[2])], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            if len(defs) == 2:
                _add_bucket(pair_5v5[(defs[0], defs[1])], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)

        elif bos_goalie is not None and opp_goalie is not None and bos_cnt > opp_cnt:
            _add_bucket(team_pp, dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            uniq_sk = sorted(set(bos_skaters))
            for pid in uniq_sk:
                _add_bucket(indiv_pp[pid], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            if len(uniq_sk) == 5:
                _add_bucket(pp_unit_5[tuple(uniq_sk)], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)

        elif bos_goalie is not None and opp_goalie is not None and bos_cnt < opp_cnt:
            _add_bucket(team_pk, dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            uniq_sk = sorted(set(bos_skaters))
            for pid in uniq_sk:
                _add_bucket(indiv_pk[pid], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)
            if len(uniq_sk) == 4:
                _add_bucket(pk_unit_4[tuple(uniq_sk)], dur, cf, ca, ff, fa, gf, ga, xgf, xga, zs)

    # Enrich skater profiles with 5v5 / PP / PK stats
    skaters_out: list[dict[str, Any]] = []
    all_pids = set(indiv_5v5.keys()) | {pid for pid, m in meta.items() if m["active"] and m["pos_group"] != "G"}
    for pid in all_pids:
        m = meta.get(pid)
        if m is None:
            m = {
                "player_id": pid,
                "name": f"Player {pid}",
                "pos": "F",
                "pos_group": "F",
                "shoots": "L",
                "sweater": None,
                "headshot": None,
                "active": False,
                "ovr": 50,
                "archetype": "",
                "gp": 0,
                "g": 0,
                "a": 0,
                "pts": 0,
                "plus_minus": 0,
                "cap_hit": None,
            }
            meta[pid] = m
        if m["pos_group"] == "G":
            continue
        s5 = _format_metrics(indiv_5v5[pid])
        spp = _format_metrics(indiv_pp[pid])
        spk = _format_metrics(indiv_pk[pid])
        m["archetype"] = _fallback_archetype(m, s5)
        skaters_out.append({
            **m,
            "s5": s5,
            "pp_toi_min": spp["toi_min"],
            "pp_xgf60": spp["xgf60"],
            "pk_toi_min": spk["toi_min"],
            "pk_xga60": spk["xga60"],
        })

    skaters_out.sort(key=lambda x: (not x["active"], -x["s5"]["toi_min"]))

    # If live NHL roster failed (0 active flagged), mark top 20 skaters by 5v5 TOI as active
    if not any(s["active"] for s in skaters_out):
        for s in skaters_out[:20]:
            s["active"] = True
            meta[s["player_id"]]["active"] = True

    # Forward Trios (min 5 min together)
    trios_out: list[dict[str, Any]] = []
    for key, b in sorted(trio_5v5.items(), key=lambda kv: kv[1]["toi"], reverse=True):
        if b["toi"] < 300.0:
            continue
        ordered = _order_trio(list(key), meta)
        met = _format_metrics(b)
        trios_out.append({
            "key": "-".join(str(p) for p in sorted(ordered)),
            "players": ordered,
            "names": [meta[p]["name"] for p in ordered],
            "all_active": all(meta[p]["active"] for p in ordered),
            "identity": _trio_identity(met["xgf_pct"], met["xgf60"], met["xga60"], met["ozs_pct"]),
            "metrics": met,
        })

    # Defense Pairs (min 5 min together)
    pairs_out: list[dict[str, Any]] = []
    for key, b in sorted(pair_5v5.items(), key=lambda kv: kv[1]["toi"], reverse=True):
        if b["toi"] < 300.0:
            continue
        ordered = _order_pair(list(key), meta)
        met = _format_metrics(b)
        hands = f"{meta[ordered[0]].get('shoots', 'L')}-{meta[ordered[1]].get('shoots', 'R')}"
        pairs_out.append({
            "key": "-".join(str(p) for p in sorted(ordered)),
            "players": ordered,
            "names": [meta[p]["name"] for p in ordered],
            "handedness": hands,
            "all_active": all(meta[p]["active"] for p in ordered),
            "identity": _pair_identity(met["xgf_pct"], met["xgf60"], met["xga60"], met["ozs_pct"]),
            "metrics": met,
        })

    # Full 5v5 WOWY Matrix (min 12 min together)
    wowy_out: list[dict[str, Any]] = []
    for (a, b), bk in sorted(wowy_5v5.items(), key=lambda kv: kv[1]["toi"], reverse=True):
        if bk["toi"] < 720.0:
            continue
        if a not in meta or b not in meta:
            continue
        tog = _format_metrics(bk)
        a_wo = _format_metrics(_sub_bucket(indiv_5v5[a], bk))
        b_wo = _format_metrics(_sub_bucket(indiv_5v5[b], bk))
        d_a = round(tog["xgf_pct"] - a_wo["xgf_pct"], 1) if a_wo["toi_min"] >= 5 else 0.0
        d_b = round(tog["xgf_pct"] - b_wo["xgf_pct"], 1) if b_wo["toi_min"] >= 5 else 0.0
        syn = round((d_a + d_b) / 2.0, 1)
        wowy_out.append({
            "a": a,
            "b": b,
            "player_a_name": meta[a]["name"],
            "player_b_name": meta[b]["name"],
            "pos_pair": f"{meta[a]['pos_group']}-{meta[b]['pos_group']}",
            "together": tog,
            "a_without_b": a_wo,
            "b_without_a": b_wo,
            "delta_a": d_a,
            "delta_b": d_b,
            "synergy_delta": syn,
        })

    # Build Default Non-Overlapping Lineup (F1-F4, D1-D3, Scratches, PP1-PP2, PK1-PK2)
    active_fwds = [s["player_id"] for s in skaters_out if s["active"] and s["pos_group"] == "F"]
    active_defs = [s["player_id"] for s in skaters_out if s["active"] and s["pos_group"] == "D"]

    used_f: set[int] = set()
    f_lines: list[dict[str, Any]] = []
    for tr in trios_out:
        if len(f_lines) >= 4:
            break
        if tr["all_active"] and not any(p in used_f for p in tr["players"]):
            used_f.update(tr["players"])
            f_lines.append({
                "slot": f"F{len(f_lines) + 1}",
                "players": tr["players"],
                "identity": tr["identity"],
                "metrics": tr["metrics"],
                "estimated": False,
            })

    rem_f = [p for p in active_fwds if p not in used_f]
    while len(f_lines) < 4 and len(rem_f) >= 3:
        chunk = _order_trio(rem_f[:3], meta)
        rem_f = rem_f[3:]
        used_f.update(chunk)
        # Check if exact trio exists even under 5 min, else blend individual 5v5
        tkey = tuple(sorted(chunk))
        if tkey in trio_5v5 and trio_5v5[tkey]["toi"] >= 180.0:
            met = _format_metrics(trio_5v5[tkey])
            est = False
        else:
            avg_xgf60 = round(sum(_format_metrics(indiv_5v5[p])["xgf60"] for p in chunk) / 3.0, 2)
            avg_xga60 = round(sum(_format_metrics(indiv_5v5[p])["xga60"] for p in chunk) / 3.0, 2)
            avg_ozs = round(sum(_format_metrics(indiv_5v5[p])["ozs_pct"] for p in chunk) / 3.0, 1)
            avg_cf = round(sum(_format_metrics(indiv_5v5[p])["cf_pct"] for p in chunk) / 3.0, 1)
            xgf_p = _pct(avg_xgf60, avg_xgf60 + avg_xga60)
            met = {
                "toi_min": round(trio_5v5[tkey]["toi"] / 60.0, 1) if tkey in trio_5v5 else 0.0,
                "cf": 0, "ca": 0, "cf_pct": avg_cf, "ff_pct": avg_cf,
                "gf": 0, "ga": 0, "xgf": 0.0, "xga": 0.0,
                "xgf_pct": xgf_p, "xgf60": avg_xgf60, "xga60": avg_xga60,
                "ozs": 0, "dzs": 0, "ozs_pct": avg_ozs,
                "att_grade": _att_grade(avg_xgf60), "def_grade": _def_grade(avg_xga60),
            }
            est = True
        f_lines.append({
            "slot": f"F{len(f_lines) + 1}",
            "players": chunk,
            "identity": _trio_identity(met["xgf_pct"], met["xgf60"], met["xga60"], met["ozs_pct"]),
            "metrics": met,
            "estimated": est,
        })

    # Sort F1-F4 by combined OVR + TOI weight so top line is F1
    f_lines.sort(key=lambda l: sum(meta[p]["ovr"] * 3 + _format_metrics(indiv_5v5[p])["toi_min"] * 0.4 for p in l["players"]), reverse=True)
    for idx, fl in enumerate(f_lines, 1):
        fl["slot"] = f"F{idx}"

    used_d: set[int] = set()
    d_pairs: list[dict[str, Any]] = []
    for pr in pairs_out:
        if len(d_pairs) >= 3:
            break
        if pr["all_active"] and not any(p in used_d for p in pr["players"]):
            used_d.update(pr["players"])
            d_pairs.append({
                "slot": f"D{len(d_pairs) + 1}",
                "players": pr["players"],
                "handedness": pr["handedness"],
                "identity": pr["identity"],
                "metrics": pr["metrics"],
                "estimated": False,
            })

    rem_d = [p for p in active_defs if p not in used_d]
    while len(d_pairs) < 3 and len(rem_d) >= 2:
        chunk = _order_pair(rem_d[:2], meta)
        rem_d = rem_d[2:]
        used_d.update(chunk)
        pkey = tuple(sorted(chunk))
        if pkey in pair_5v5 and pair_5v5[pkey]["toi"] >= 180.0:
            met = _format_metrics(pair_5v5[pkey])
            est = False
        else:
            avg_xgf60 = round(sum(_format_metrics(indiv_5v5[p])["xgf60"] for p in chunk) / 2.0, 2)
            avg_xga60 = round(sum(_format_metrics(indiv_5v5[p])["xga60"] for p in chunk) / 2.0, 2)
            avg_ozs = round(sum(_format_metrics(indiv_5v5[p])["ozs_pct"] for p in chunk) / 2.0, 1)
            avg_cf = round(sum(_format_metrics(indiv_5v5[p])["cf_pct"] for p in chunk) / 2.0, 1)
            xgf_p = _pct(avg_xgf60, avg_xgf60 + avg_xga60)
            met = {
                "toi_min": round(pair_5v5[pkey]["toi"] / 60.0, 1) if pkey in pair_5v5 else 0.0,
                "cf": 0, "ca": 0, "cf_pct": avg_cf, "ff_pct": avg_cf,
                "gf": 0, "ga": 0, "xgf": 0.0, "xga": 0.0,
                "xgf_pct": xgf_p, "xgf60": avg_xgf60, "xga60": avg_xga60,
                "ozs": 0, "dzs": 0, "ozs_pct": avg_ozs,
                "att_grade": _att_grade(avg_xgf60), "def_grade": _def_grade(avg_xga60),
            }
            est = True
        d_pairs.append({
            "slot": f"D{len(d_pairs) + 1}",
            "players": chunk,
            "handedness": f"{meta[chunk[0]].get('shoots', 'L')}-{meta[chunk[1]].get('shoots', 'R')}",
            "identity": _pair_identity(met["xgf_pct"], met["xgf60"], met["xga60"], met["ozs_pct"]),
            "metrics": met,
            "estimated": est,
        })

    d_pairs.sort(key=lambda l: sum(meta[p]["ovr"] * 3 + _format_metrics(indiv_5v5[p])["toi_min"] * 0.4 for p in l["players"]), reverse=True)
    for idx, dp in enumerate(d_pairs, 1):
        dp["slot"] = f"D{idx}"

    scratches = [p for p in (active_fwds + active_defs) if p not in used_f and p not in used_d]

    # Special Teams Units (PP1 / PP2 and PK1 / PK2)
    pp_ranked_f = sorted(active_fwds, key=lambda p: indiv_pp[p]["toi"], reverse=True)
    pp_ranked_d = sorted(active_defs, key=lambda p: indiv_pp[p]["toi"], reverse=True)
    pp1_ids = (pp_ranked_f[:4] + pp_ranked_d[:1])[:5]
    pp2_ids = (pp_ranked_f[4:8] + pp_ranked_d[1:2])[:5]

    def _pp_unit_stats(slot: str, pids: list[int]) -> dict[str, Any]:
        ukey = tuple(sorted(pids))
        if ukey in pp_unit_5 and pp_unit_5[ukey]["toi"] >= 120.0:
            met = _format_metrics(pp_unit_5[ukey])
            exact = True
        else:
            toi_avg = round(sum(indiv_pp[p]["toi"] for p in pids) / max(1, len(pids)) / 60.0, 1)
            xgf60 = round(sum(_per60(indiv_pp[p]["xgf"], indiv_pp[p]["toi"]) for p in pids) / max(1, len(pids)), 2)
            cf60 = round(sum(_per60(indiv_pp[p]["cf"], indiv_pp[p]["toi"]) for p in pids) / max(1, len(pids)), 1)
            gf_sum = int(round(sum(indiv_pp[p]["gf"] for p in pids) / max(1, len(pids))))
            met = {"toi_min": toi_avg, "xgf60": xgf60, "cf60": cf60, "gf": gf_sum, "xga60": 0.0, "ga": 0}
            exact = False
        return {"slot": slot, "players": pids, "exact_unit": exact, "metrics": met}

    pk_ranked_f = sorted(active_fwds, key=lambda p: indiv_pk[p]["toi"], reverse=True)
    pk_ranked_d = sorted(active_defs, key=lambda p: indiv_pk[p]["toi"], reverse=True)
    pk1_ids = (pk_ranked_f[:2] + pk_ranked_d[:2])[:4]
    pk2_ids = (pk_ranked_f[2:4] + pk_ranked_d[2:4])[:4]

    def _pk_unit_stats(slot: str, pids: list[int]) -> dict[str, Any]:
        ukey = tuple(sorted(pids))
        if ukey in pk_unit_4 and pk_unit_4[ukey]["toi"] >= 120.0:
            met = _format_metrics(pk_unit_4[ukey])
            exact = True
        else:
            toi_avg = round(sum(indiv_pk[p]["toi"] for p in pids) / max(1, len(pids)) / 60.0, 1)
            xga60 = round(sum(_per60(indiv_pk[p]["xga"], indiv_pk[p]["toi"]) for p in pids) / max(1, len(pids)), 2)
            ca60 = round(sum(_per60(indiv_pk[p]["ca"], indiv_pk[p]["toi"]) for p in pids) / max(1, len(pids)), 1)
            ga_sum = int(round(sum(indiv_pk[p]["ga"] for p in pids) / max(1, len(pids))))
            met = {"toi_min": toi_avg, "xga60": xga60, "ca60": ca60, "ga": ga_sum, "xgf60": 0.0, "gf": 0}
            exact = False
        return {"slot": slot, "players": pids, "exact_unit": exact, "metrics": met}

    tactical_notes = _build_tactical_notes(f_lines, d_pairs, wowy_out, meta)

    artifact = {
        "season": season,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "games_indexed": len(bos_games),
        "team_5v5": _format_metrics(team_5v5),
        "team_pp": _format_metrics(team_pp),
        "team_pk": _format_metrics(team_pk),
        "tactical_notes": tactical_notes,
        "default_lineup": {
            "forwards": f_lines,
            "defense": d_pairs,
            "scratches": scratches,
            "pp": [_pp_unit_stats("PP1", pp1_ids), _pp_unit_stats("PP2", pp2_ids)],
            "pk": [_pk_unit_stats("PK1", pk1_ids), _pk_unit_stats("PK2", pk2_ids)],
        },
        "skaters": skaters_out,
        "trios": trios_out[:60],
        "pairs": pairs_out[:45],
        "wowy": wowy_out[:240],
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUT_DIR / "chemistry_lab.json"
    out_file.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Bruins 03 ? Chemistry & Lineup Lab JSON artifact.")
    ap.add_argument("--season", default="20262027")
    args = ap.parse_args()
    art = build_chemistry_lab(season=args.season)
    print(
        f"[OK] web/public/data/chemistry_lab.json built -> "
        f"{art['games_indexed']} BOS GP | {len(art['skaters'])} skaters | "
        f"{len(art['trios'])} 5v5 trios | {len(art['pairs'])} 5v5 pairs | {len(art['wowy'])} WOWY duos"
    )


if __name__ == "__main__":
    main()
