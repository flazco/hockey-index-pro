from __future__ import annotations

import json
import random
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import polars as pl

from engine.config import DATA_LAKE_DIR, NHL_API_WEB, NHL_HTML_REPORTS, PUBLIC_DATA_DIR

def _loc_val(v):
    if isinstance(v, dict):
        return str(v.get("default") or next(iter(v.values()), "")).strip()
    return str(v).strip() if v is not None else ""



def _txt(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        return str(val.get("default") or next(iter(val.values()), "") or "")
    return str(val)


def _fmt_clock(period_sec: int) -> str:
    sec = max(0, int(period_sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _parse_clock(clock: str) -> int:
    try:
        m, s = str(clock or "0:00").split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return 0


def _fmt_toi(seconds: int) -> str:
    sec = max(0, int(seconds))
    return f"{sec // 60}:{sec % 60:02d}"


def _norm_pct(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
    except Exception:
        return None
    if 0.0 < f <= 1.0:
        return round(f * 100.0, 1)
    return round(f, 1)


def _norm_sv_pct(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
    except Exception:
        return None
    return round(f / 100.0, 3) if f > 1.5 else round(f, 3)


def _fetch_json(url: str, timeout: float = 7.0) -> dict[str, Any] | None:
    req = urllib.request.Request(url, headers={"User-Agent": "FlorianAzconAnalytics/4.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def get_cached_gamecenter(season: str, game_id: int, fetch_api: bool = True) -> dict[str, Any]:
    """Charge ou telecharge (1 seule fois) landing + boxscore + right-rail NHL dans data_lake."""
    cache_dir = DATA_LAKE_DIR / season / "gamecenter_cache"
    cache_file = cache_dir / f"{int(game_id)}.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if data.get("landing") or data.get("boxscore"):
                return data
        except Exception:
            pass
    if not fetch_api:
        return {}
    landing = _fetch_json(f"{NHL_API_WEB}/gamecenter/{int(game_id)}/landing")
    boxscore = _fetch_json(f"{NHL_API_WEB}/gamecenter/{int(game_id)}/boxscore")
    right_rail = _fetch_json(f"{NHL_API_WEB}/gamecenter/{int(game_id)}/right-rail")
    bundle = {"landing": landing, "boxscore": boxscore, "right_rail": right_rail}
    if landing or boxscore:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(bundle, separators=(",", ":")), encoding="utf-8")
    return bundle


def _simulate_deserve_to_win(
    game_id: int,
    away_xgs: list[float],
    home_xgs: list[float],
    away_score: int,
    home_score: int,
    away_team: str,
    home_team: str,
    n_sims: int = 4000,
) -> dict[str, Any]:
    rng = random.Random(int(game_id))
    away_w = 0.0
    home_w = 0.0
    a_probs = [min(0.95, max(0.0, float(x))) for x in away_xgs]
    h_probs = [min(0.95, max(0.0, float(x))) for x in home_xgs]
    for _ in range(n_sims):
        ag = sum(1 for p in a_probs if rng.random() < p)
        hg = sum(1 for p in h_probs if rng.random() < p)
        if ag > hg:
            away_w += 1.0
        elif hg > ag:
            home_w += 1.0
        else:
            away_w += 0.5
            home_w += 0.5
    away_pct = round(100.0 * away_w / n_sims, 1)
    home_pct = round(100.0 - away_pct, 1)
    winner = home_team if home_score > away_score else away_team
    win_deserve = home_pct if winner == home_team else away_pct
    if win_deserve >= 62.0:
        verdict = f"Deserved Win ({winner})"
        tone = "dominant"
    elif win_deserve >= 45.0:
        verdict = "Coin Flip"
        tone = "balanced"
    else:
        verdict = f"Goalie Steal ({winner})"
        tone = "steal"
    return {
        "away_win_pct": away_pct,
        "home_win_pct": home_pct,
        "expected_away_goals": round(sum(a_probs), 2),
        "expected_home_goals": round(sum(h_probs), 2),
        "verdict": verdict,
        "tone": tone,
        "sims": n_sims,
    }


def _period_label(per: int, ptype: str = "") -> str:
    pt = str(ptype or "").upper()
    if pt in ("OT", "SO"):
        return pt
    if per == 4:
        return "OT"
    if per >= 5:
        return "SO"
    return f"P{per}"


def _build_single_boxscore(
    season: str,
    g: dict[str, Any],
    ev_rows: list[dict[str, Any]],
    shot_rows: list[dict[str, Any]],
    shift_rows: list[dict[str, Any]],
    roster_rows: list[dict[str, Any]],
    api_bundle: dict[str, Any],
) -> dict[str, Any]:
    game_id = int(g["game_id"])
    away_team = str(g["away_team"])
    home_team = str(g["home_team"])
    away_score = int(g.get("away_score") or 0)
    home_score = int(g.get("home_score") or 0)
    game_date = str(g["game_date"])
    period_type = str(g.get("period_type") or "REG")

    landing = api_bundle.get("landing") or {}
    boxscore = api_bundle.get("boxscore") or {}
    right_rail = api_bundle.get("right_rail") or {}
    has_api = bool(landing or boxscore)

    # 1. Roster local + headshots
    roster_map: dict[int, dict[str, Any]] = {}
    for r in roster_rows:
        pid = int(r["player_id"])
        roster_map[pid] = {
            "player_id": pid,
            "team": str(r["team"]),
            "name": str(r["name"]),
            "pos": str(r["pos"]),
            "is_goalie": bool(r["is_goalie"]),
            "sweater": str(r.get("sweater") or ""),
            "headshot": str(r.get("headshot") or f"https://assets.nhle.com/mugs/nhl/{season}/{r['team']}/{pid}.png"),
        }

    # 2. Shifts : TOI, nb shifts et presence sur glace (on-ice xG)
    toi_by_player: dict[int, int] = {}
    shifts_by_player: dict[int, int] = {}
    shifts_by_period: dict[int, list[tuple[int, str, int, int]]] = {}
    uses_game_sec = any(int(r.get("period") or 1) >= 2 and int(r.get("end_sec") or 0) > 1250 for r in shift_rows)
    for r in shift_rows:
        pid = int(r["player_id"])
        per = int(r.get("period") or 1)
        s0 = int(r.get("start_sec") or 0)
        s1 = int(r.get("end_sec") or 0)
        dur = int(r.get("duration_sec") or max(0, s1 - s0))
        team = str(r.get("team") or "")
        toi_by_player[pid] = toi_by_player.get(pid, 0) + dur
        shifts_by_player[pid] = shifts_by_player.get(pid, 0) + 1
        shifts_by_period.setdefault(per, []).append((pid, team, s0, s1))

    # 3. Shots xG : qualite tactique, HDC, on-ice xG et indexation des buts
    xg_by_event: dict[int, float] = {}
    shot_by_event: dict[int, dict[str, Any]] = {}
    goal_shots: list[dict[str, Any]] = []
    away_xgs: list[float] = []
    home_xgs: list[float] = []

    tactical = {
        away_team: {"xg": 0.0, "xg_5v5": 0.0, "hd": 0, "md": 0, "ld": 0, "slot": 0, "rush": 0, "rebound": 0, "royal_road": 0, "fenwick": 0, "avg_dist_sum": 0.0},
        home_team: {"xg": 0.0, "xg_5v5": 0.0, "hd": 0, "md": 0, "ld": 0, "slot": 0, "rush": 0, "rebound": 0, "royal_road": 0, "fenwick": 0, "avg_dist_sum": 0.0},
    }
    skater_xg: dict[int, dict[str, Any]] = {}
    goalie_xg: dict[int, dict[str, Any]] = {}
    on_ice_5v5: dict[int, dict[str, float]] = {}

    periods_seen = {1, 2, 3}
    for r in ev_rows:
        periods_seen.add(int(r.get("period") or 1))
    if landing.get("summary", {}).get("scoring"):
        for pb in landing["summary"]["scoring"]:
            pnum = int((pb.get("periodDescriptor") or {}).get("number") or 1)
            periods_seen.add(pnum)
    periods = sorted(p for p in periods_seen if p <= 4)

    ls_map: dict[int, dict[str, Any]] = {
        p: {
            "period": p, "label": _period_label(p),
            "away_goals": 0, "home_goals": 0,
            "away_sog": 0, "home_sog": 0,
            "away_xg": 0.0, "home_xg": 0.0,
            "away_hdc": 0, "home_hdc": 0,
        }
        for p in periods
    }

    for sr in shot_rows:
        eid = int(sr.get("event_id") or 0)
        xg = float(sr.get("xg_flurry") or 0.0)
        per = int(sr.get("period") or 1)
        psec = int(sr.get("period_sec") or 0)
        gsec = int(sr.get("game_sec") or psec)
        is_home = bool(sr.get("is_home_event"))
        team = str(sr.get("event_team") or (home_team if is_home else away_team))
        opp = away_team if is_home else home_team
        is_hd = xg >= 0.15
        is_md = 0.06 <= xg < 0.15
        is_5v5 = str(sr.get("xg_bucket") or "") == "5v5"

        xg_by_event[eid] = xg
        shot_by_event[eid] = sr
        if sr.get("is_goal"):
            goal_shots.append(sr)
        if is_home:
            home_xgs.append(xg)
        else:
            away_xgs.append(xg)

        if team in tactical:
            t = tactical[team]
            t["xg"] += xg
            if is_5v5:
                t["xg_5v5"] += xg
            t["fenwick"] += 1
            t["avg_dist_sum"] += float(sr.get("shot_distance") or 0.0)
            if is_hd:
                t["hd"] += 1
            elif is_md:
                t["md"] += 1
            else:
                t["ld"] += 1
            if sr.get("in_slot"):
                t["slot"] += 1
            if sr.get("is_rush"):
                t["rush"] += 1
            if sr.get("is_rebound"):
                t["rebound"] += 1
            if sr.get("crossed_royal_road_i"):
                t["royal_road"] += 1

        if per in ls_map:
            if is_home:
                ls_map[per]["home_xg"] = round(ls_map[per]["home_xg"] + xg, 2)
                if is_hd:
                    ls_map[per]["home_hdc"] += 1
            else:
                ls_map[per]["away_xg"] = round(ls_map[per]["away_xg"] + xg, 2)
                if is_hd:
                    ls_map[per]["away_hdc"] += 1

        sid = sr.get("shooter_id")
        if sid is not None:
            spid = int(sid)
            d = skater_xg.setdefault(spid, {"ixg": 0.0, "hdc": 0, "icf": 0})
            d["ixg"] += xg
            d["icf"] += 1
            if is_hd:
                d["hdc"] += 1

        gid_p = sr.get("goalie_id")
        if gid_p is not None:
            gpid = int(gid_p)
            gd = goalie_xg.setdefault(gpid, {"xga": 0.0, "hd_sa": 0, "hd_ga": 0, "sa_loc": 0, "ga_loc": 0})
            gd["xga"] += xg
            if sr.get("type_key") in ("shot-on-goal", "goal"):
                gd["sa_loc"] += 1
                if sr.get("is_goal"):
                    gd["ga_loc"] += 1
                if is_hd:
                    gd["hd_sa"] += 1
                    if sr.get("is_goal"):
                        gd["hd_ga"] += 1

        # On-ice 5v5 xGF / xGA depuis shifts.parquet
        if is_5v5 and per in shifts_by_period:
            t_ref = gsec if uses_game_sec else psec
            seen_on_ice: set[int] = set()
            for pid, pteam, s0, s1 in shifts_by_period[per]:
                if pid in seen_on_ice:
                    continue
                if (s0 < t_ref <= s1) or (t_ref == 0 and s0 == 0):
                    seen_on_ice.add(pid)
                    oi = on_ice_5v5.setdefault(pid, {"xgf": 0.0, "xga": 0.0})
                    if pteam == team:
                        oi["xgf"] += xg
                    elif pteam == opp:
                        oi["xga"] += xg

    for tm, t in tactical.items():
        t["xg"] = round(t["xg"], 2)
        t["xg_5v5"] = round(t["xg_5v5"], 2)
        t["avg_dist"] = round(t["avg_dist_sum"] / max(1, t["fenwick"]), 1)
        del t["avg_dist_sum"]

    # 4. Events locaux pour lignes de periode (SOG/Goals fallback) et stats collectives fallback
    loc_totals = {
        away_team: {"sog": 0, "pim": 0, "pp_goals": 0, "pp_opps": 0, "hits": 0, "blocks": 0, "takeaways": 0, "giveaways": 0, "fo_w": 0, "fo_t": 0},
        home_team: {"sog": 0, "pim": 0, "pp_goals": 0, "pp_opps": 0, "hits": 0, "blocks": 0, "takeaways": 0, "giveaways": 0, "fo_w": 0, "fo_t": 0},
    }
    loc_skater_ev: dict[int, dict[str, int]] = {}
    for row in ev_rows:
        tkey = str(row.get("type_key") or "")
        team = str(row.get("event_team") or "")
        is_home = bool(row.get("is_home_event"))
        per = int(row.get("period") or 1)
        sid = row.get("shooter_id")
        if tkey in ("shot-on-goal", "goal"):
            if per in ls_map:
                if is_home:
                    ls_map[per]["home_sog"] += 1
                    if tkey == "goal":
                        ls_map[per]["home_goals"] += 1
                else:
                    ls_map[per]["away_sog"] += 1
                    if tkey == "goal":
                        ls_map[per]["away_goals"] += 1
            if team in loc_totals:
                loc_totals[team]["sog"] += 1
            if sid is not None:
                d = loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})
                d["sog"] += 1
                if tkey == "goal":
                    d["g"] += 1
        elif tkey == "penalty" and team in loc_totals:
            loc_totals[team]["pim"] += 2
            opp = home_team if team == away_team else away_team
            loc_totals[opp]["pp_opps"] += 1
            if sid is not None:
                loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})["pim"] += 2
        elif tkey == "hit" and team in loc_totals:
            loc_totals[team]["hits"] += 1
            if sid is not None:
                loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})["hits"] += 1
        elif tkey == "blocked-shot" and team in loc_totals:
            loc_totals[team]["blocks"] += 1
            if sid is not None:
                loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})["blocks"] += 1
        elif tkey == "takeaway" and team in loc_totals:
            loc_totals[team]["takeaways"] += 1
            if sid is not None:
                loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})["tk"] += 1
        elif tkey == "giveaway" and team in loc_totals:
            loc_totals[team]["giveaways"] += 1
            if sid is not None:
                loc_skater_ev.setdefault(int(sid), {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})["gv"] += 1
        elif tkey == "faceoff" and team in loc_totals:
            loc_totals[team]["fo_w"] += 1
            loc_totals[away_team]["fo_t"] += 1
            loc_totals[home_team]["fo_t"] += 1

    # 5. Scoring Summary (API NHL prioritaire + fusion xG/tactique locale)
    scoring_summary: list[dict[str, Any]] = []
    a1_counts: dict[int, int] = {}
    a2_counts: dict[int, int] = {}
    used_goal_eids: set[int] = set()

    def match_local_goal(per: int, clock_sec: int, pid: int | None, team: str) -> dict[str, Any] | None:
        best = None
        best_dt = 999
        for gs in goal_shots:
            eid = int(gs.get("event_id") or 0)
            if eid in used_goal_eids or int(gs.get("period") or 0) != per:
                continue
            dt = abs(int(gs.get("period_sec") or 0) - clock_sec)
            same_p = pid is not None and gs.get("shooter_id") is not None and int(gs["shooter_id"]) == pid
            same_t = str(gs.get("event_team") or "") == team
            if (same_p and dt <= 10) or (same_t and dt <= 6):
                score = dt - (10 if same_p else 0)
                if score < best_dt:
                    best_dt = score
                    best = gs
        if best is not None:
            used_goal_eids.add(int(best.get("event_id") or 0))
        return best

    api_scoring = (landing.get("summary") or {}).get("scoring") or []
    if api_scoring:
        # Synchroniser les buts par periode depuis l'API
        for p_entry in ls_map.values():
            p_entry["away_goals"] = 0
            p_entry["home_goals"] = 0
        for pblock in [x for x in api_scoring if isinstance(x, dict)]:
            pdesc = pblock.get("periodDescriptor") or {}
            per = int(pdesc.get("number") or 1)
            ptype = str(pdesc.get("periodType") or "")
            if ptype.upper() == "SO":
                continue
            for gl in pblock.get("goals") or []:
                tm = _txt(gl.get("teamAbbrev"))
                pid = int(gl["playerId"]) if gl.get("playerId") is not None else None
                clock = str(gl.get("timeInPeriod") or "00:00")
                csec = _parse_clock(clock)
                st_raw = str(gl.get("strength") or "ev").upper()
                mod = str(gl.get("goalModifier") or "").lower()
                strength = f"{st_raw} · EN" if "empty" in mod else ("5v5" if st_raw == "EV" else st_raw)
                lg = match_local_goal(per, csec, pid, tm)
                tags: list[str] = []
                if lg:
                    if lg.get("in_slot"):
                        tags.append("Slot")
                    if lg.get("is_rush"):
                        tags.append("Rush")
                    if lg.get("is_rebound"):
                        tags.append("Rebound")
                    if lg.get("crossed_royal_road_i"):
                        tags.append("Royal Road")
                assists_out = []
                for idx_a, a in enumerate(gl.get("assists") or []):
                    apid = int(a["playerId"]) if a.get("playerId") is not None else None
                    if apid is not None:
                        if idx_a == 0:
                            a1_counts[apid] = a1_counts.get(apid, 0) + 1
                        else:
                            a2_counts[apid] = a2_counts.get(apid, 0) + 1
                    assists_out.append({
                        "player_id": apid,
                        "name": _txt(a.get("name")) or f"{_txt(a.get('firstName'))} {_txt(a.get('lastName'))}".strip(),
                        "to_date": a.get("assistsToDate"),
                    })
                if per in ls_map:
                    if tm == home_team:
                        ls_map[per]["home_goals"] += 1
                    else:
                        ls_map[per]["away_goals"] += 1
                scoring_summary.append({
                    "period": per,
                    "label": _period_label(per, ptype),
                    "clock": clock,
                    "team": tm,
                    "strength": strength,
                    "scorer_id": pid,
                    "scorer": _txt(gl.get("name")) or f"{_txt(gl.get('firstName'))} {_txt(gl.get('lastName'))}".strip(),
                    "headshot": str(gl.get("headshot") or (roster_map.get(pid, {}).get("headshot", "") if pid else "")),
                    "goals_to_date": gl.get("goalsToDate"),
                    "assists": assists_out,
                    "shot_type": str(gl.get("shotType") or (lg.get("shot_type") if lg else "") or ""),
                    "distance": round(float(lg["shot_distance"]), 0) if lg and lg.get("shot_distance") else None,
                    "xg": round(float(lg["xg_flurry"]), 2) if lg else 0.0,
                    "tags": tags,
                    "away_score": int(gl.get("awayScore") or 0),
                    "home_score": int(gl.get("homeScore") or 0),
                    "is_gwg": False,
                })
    else:
        ra, rh = 0, 0
        for row in ev_rows:
            if str(row.get("type_key") or "") != "goal":
                continue
            per = int(row.get("period") or 1)
            is_home = bool(row.get("is_home_event"))
            tm = str(row.get("event_team") or "")
            if is_home:
                rh += 1
            else:
                ra += 1
            pid = int(row["shooter_id"]) if row.get("shooter_id") is not None else None
            sr = shot_by_event.get(int(row.get("event_id") or 0))
            hs = int(row.get("home_skaters") or 5)
            aws = int(row.get("away_skaters") or 5)
            madv = (hs - aws) if is_home else (aws - hs)
            st = "PP" if madv > 0 else ("SH" if madv < 0 else str(row.get("strength_state") or "5v5"))
            if row.get("is_empty_net"):
                st = f"{st} · EN"
            tags = []
            if sr:
                if sr.get("in_slot"):
                    tags.append("Slot")
                if sr.get("is_rush"):
                    tags.append("Rush")
                if sr.get("is_rebound"):
                    tags.append("Rebound")
                if sr.get("crossed_royal_road_i"):
                    tags.append("Royal Road")
            scoring_summary.append({
                "period": per, "label": _period_label(per), "clock": _fmt_clock(int(row.get("period_sec") or 0)),
                "team": tm, "strength": st, "scorer_id": pid,
                "scorer": roster_map.get(pid, {}).get("name", "—") if pid else "—",
                "headshot": roster_map.get(pid, {}).get("headshot", "") if pid else "",
                "goals_to_date": None, "assists": [],
                "shot_type": str(row.get("shot_type") or ""),
                "distance": round(float(sr["shot_distance"]), 0) if sr and sr.get("shot_distance") else None,
                "xg": round(float(sr["xg_flurry"]), 2) if sr else 0.0,
                "tags": tags, "away_score": ra, "home_score": rh, "is_gwg": False,
            })

    # Detecter le but gagnant (GWG)
    if away_score != home_score and scoring_summary:
        winner = home_team if home_score > away_score else away_team
        loser_g = min(away_score, home_score)
        for sc in scoring_summary:
            w_cur = sc["home_score"] if winner == home_team else sc["away_score"]
            if sc["team"] == winner and w_cur == loser_g + 1:
                sc["is_gwg"] = True
                break

    # 6. Tirs de barrage (Shootout)
    shootout: list[dict[str, Any]] = []
    raw_so = (landing.get("summary") or {}).get("shootout")
    so_items = raw_so.get("events", []) if isinstance(raw_so, dict) else (raw_so if isinstance(raw_so, list) else [])
    for so in so_items:
        if not isinstance(so, dict):
            continue
        shootout.append({
            "sequence": int(so.get("sequence") or 0),
            "team": _txt(so.get("teamAbbrev")),
            "player": f"{_txt(so.get('firstName'))} {_txt(so.get('lastName'))}".strip() or _txt(so.get("name")),
            "headshot": str(so.get("headshot") or ""),
            "result": str(so.get("result") or ""),
            "shot_type": str(so.get("shotType") or ""),
            "game_winner": bool(so.get("gameWinner")),
        })

    # 7. Penalites (API prioritaire avec motif exact + joueur provoque)
    penalties: list[dict[str, Any]] = []
    drawn_by_name: dict[str, int] = {}
    api_pens = (landing.get("summary") or {}).get("penalties") or []
    if api_pens:
        for pblock in [x for x in api_pens if isinstance(x, dict)]:
            pdesc = pblock.get("periodDescriptor") or {}
            per = int(pdesc.get("number") or 1)
            ptype = str(pdesc.get("periodType") or "")
            for pen in pblock.get("penalties") or []:
                drawn = _txt(_loc_val(pen.get("drawnBy")))
                if drawn:
                    drawn_by_name[drawn.lower()] = drawn_by_name.get(drawn.lower(), 0) + 1
                desc = str(pen.get("descKey") or "").replace("-", " ").title()
                penalties.append({
                    "period": per,
                    "label": _period_label(per, ptype),
                    "clock": str(pen.get("timeInPeriod") or "00:00"),
                    "team": _txt(pen.get("teamAbbrev")),
                    "player": _txt(_loc_val(pen.get("committedByPlayer"))) or "Bench",
                    "drawn_by": drawn,
                    "infraction": desc or str(pen.get("type") or "Minor"),
                    "minutes": int(pen.get("duration") or 2),
                })
    else:
        for row in ev_rows:
            if str(row.get("type_key") or "") != "penalty":
                continue
            per = int(row.get("period") or 1)
            sid = row.get("shooter_id")
            penalties.append({
                "period": per, "label": _period_label(per), "clock": _fmt_clock(int(row.get("period_sec") or 0)),
                "team": str(row.get("event_team") or ""),
                "player": roster_map.get(int(sid), {}).get("name", "Team") if sid is not None else "Team",
                "drawn_by": "", "infraction": "Minor Penalty (2m)", "minutes": 2,
            })

    # 8. 3 Etoiles officielles NHL
    three_stars: list[dict[str, Any]] = []
    for st in [x for x in ((landing.get("summary") or {}).get("threeStars") or []) if isinstance(x, dict)]:
        stat_parts = []
        if st.get("position") == "G":
            if st.get("savePctg") is not None:
                stat_parts.append(f"{float(st['savePctg']):.3f} SV%")
            if st.get("goalsAgainstAverage") is not None:
                stat_parts.append(f"{float(st['goalsAgainstAverage']):.2f} GAA")
        else:
            if st.get("goals") is not None:
                stat_parts.append(f"{st['goals']}G")
            if st.get("assists") is not None:
                stat_parts.append(f"{st['assists']}A")
            if st.get("points") is not None:
                stat_parts.append(f"{st['points']}PTS")
        three_stars.append({
            "star": int(st.get("star") or 1),
            "player_id": st.get("playerId"),
            "name": _txt(st.get("name")),
            "team": _txt(st.get("teamAbbrev")),
            "pos": str(st.get("position") or ""),
            "sweater": str(st.get("sweaterNo") or ""),
            "headshot": str(st.get("headshot") or ""),
            "stat_line": " · ".join(stat_parts),
        })

    # 9. Team Stats officielles (right-rail teamGameStats prioritaire, sinon fallback local)
    team_stats: dict[str, dict[str, Any]] = {
        away_team: {
            "sog": loc_totals[away_team]["sog"],
            "fo_pct": round(100.0 * loc_totals[away_team]["fo_w"] / max(1, loc_totals[away_team]["fo_t"]), 1),
            "pp_str": f"{loc_totals[away_team]['pp_goals']}/{loc_totals[away_team]['pp_opps']}",
            "pp_pct": 0.0,
            "pim": loc_totals[away_team]["pim"],
            "hits": loc_totals[away_team]["hits"],
            "blocks": loc_totals[away_team]["blocks"],
            "takeaways": loc_totals[away_team]["takeaways"],
            "giveaways": loc_totals[away_team]["giveaways"],
        },
        home_team: {
            "sog": loc_totals[home_team]["sog"],
            "fo_pct": round(100.0 * loc_totals[home_team]["fo_w"] / max(1, loc_totals[home_team]["fo_t"]), 1),
            "pp_str": f"{loc_totals[home_team]['pp_goals']}/{loc_totals[home_team]['pp_opps']}",
            "pp_pct": 0.0,
            "pim": loc_totals[home_team]["pim"],
            "hits": loc_totals[home_team]["hits"],
            "blocks": loc_totals[home_team]["blocks"],
            "takeaways": loc_totals[home_team]["takeaways"],
            "giveaways": loc_totals[home_team]["giveaways"],
        },
    }
    for item in [x for x in (right_rail.get("teamGameStats") or []) if isinstance(x, dict)]:
        cat = str(item.get("category") or "")
        av = item.get("awayValue")
        hv = item.get("homeValue")
        if cat == "sog":
            team_stats[away_team]["sog"] = int(av or 0)
            team_stats[home_team]["sog"] = int(hv or 0)
        elif cat == "faceoffWinningPctg":
            team_stats[away_team]["fo_pct"] = _norm_pct(av) or 50.0
            team_stats[home_team]["fo_pct"] = _norm_pct(hv) or 50.0
        elif cat == "powerPlay":
            team_stats[away_team]["pp_str"] = str(av or "0/0")
            team_stats[home_team]["pp_str"] = str(hv or "0/0")
        elif cat == "powerPlayPctg":
            team_stats[away_team]["pp_pct"] = _norm_pct(av) or 0.0
            team_stats[home_team]["pp_pct"] = _norm_pct(hv) or 0.0
        elif cat == "pim":
            team_stats[away_team]["pim"] = int(av or 0)
            team_stats[home_team]["pim"] = int(hv or 0)
        elif cat == "hits":
            team_stats[away_team]["hits"] = int(av or 0)
            team_stats[home_team]["hits"] = int(hv or 0)
        elif cat == "blockedShots":
            team_stats[away_team]["blocks"] = int(av or 0)
            team_stats[home_team]["blocks"] = int(hv or 0)
        elif cat == "takeaways":
            team_stats[away_team]["takeaways"] = int(av or 0)
            team_stats[home_team]["takeaways"] = int(hv or 0)
        elif cat == "giveaways":
            team_stats[away_team]["giveaways"] = int(av or 0)
            team_stats[home_team]["giveaways"] = int(hv or 0)

    # 10. Event Summary (Boxscore Patineurs + Gardiens fusionne xG + On-Ice xGF% + Game Score)
    skaters_out: list[dict[str, Any]] = []
    goalies_out: list[dict[str, Any]] = []
    pbg = boxscore.get("playerByGameStats") or {}

    if pbg:
        for side_key, tm in (("awayTeam", away_team), ("homeTeam", home_team)):
            side = pbg.get(side_key) or {}
            for grp_key, grp_lbl in (("forwards", "F"), ("defense", "D")):
                for p in side.get(grp_key) or []:
                    pid = int(p["playerId"])
                    name = _txt(p.get("name")) or roster_map.get(pid, {}).get("name", f"#{pid}")
                    toi_str = str(p.get("toi") or _fmt_toi(toi_by_player.get(pid, 0)))
                    toi_sec = _parse_clock(toi_str)
                    g_val = int(p.get("goals") or 0)
                    a_val = int(p.get("assists") or 0)
                    pts_val = int(p.get("points") or (g_val + a_val))
                    sog_val = int(p.get("sog") or 0)
                    blk_val = int(p.get("blockedShots") or 0)
                    pim_val = int(p.get("pim") or 0)
                    sxg = skater_xg.get(pid, {"ixg": 0.0, "hdc": 0, "icf": 0})
                    oi = on_ice_5v5.get(pid, {"xgf": 0.0, "xga": 0.0})
                    oi_tot = oi["xgf"] + oi["xga"]
                    oi_pct = round(100.0 * oi["xgf"] / oi_tot, 1) if oi_tot > 0.05 else None
                    a1 = a1_counts.get(pid, 0)
                    a2 = max(0, a_val - a1)
                    p_drawn = drawn_by_name.get(name.lower(), 0)
                    gsc = round(
                        0.75 * g_val + 0.70 * a1 + 0.55 * a2 + 0.075 * sog_val + 0.05 * blk_val
                        + 0.15 * p_drawn - 0.15 * (pim_val / 2.0) + 0.45 * sxg["ixg"]
                        + 0.55 * (oi["xgf"] - oi["xga"]),
                        2,
                    )
                    skaters_out.append({
                        "player_id": pid, "team": tm, "group": grp_lbl,
                        "name": name, "pos": str(p.get("position") or grp_lbl),
                        "sweater": str(p.get("sweaterNumber") or roster_map.get(pid, {}).get("sweater", "")),
                        "headshot": roster_map.get(pid, {}).get("headshot") or f"https://assets.nhle.com/mugs/nhl/{season}/{tm}/{pid}.png",
                        "toi": toi_str, "toi_sec": toi_sec, "shifts": int(p.get("shifts") or shifts_by_player.get(pid, 0)),
                        "g": g_val, "a": a_val, "pts": pts_val, "plus_minus": int(p.get("plusMinus") or 0),
                        "pim": pim_val, "sog": sog_val, "ixg": round(sxg["ixg"], 2), "hdc": int(sxg["hdc"]),
                        "oi_xgf": round(oi["xgf"], 2), "oi_xga": round(oi["xga"], 2), "oi_xgf_pct": oi_pct,
                        "hits": int(p.get("hits") or 0), "blocks": blk_val,
                        "takeaways": int(p.get("takeaways") or 0), "giveaways": int(p.get("giveaways") or 0),
                        "fo_pct": _norm_pct(p.get("faceoffWinningPctg")),
                        "ppg": int(p.get("powerPlayGoals") or 0),
                        "game_score": gsc,
                    })
            for gk in side.get("goalies") or []:
                pid = int(gk["playerId"])
                toi_str = str(gk.get("toi") or "0:00")
                toi_sec = _parse_clock(toi_str)
                save_str = str(gk.get("saveShotsAgainst") or "0/0")
                try:
                    sv_i, sa_i = [int(x) for x in save_str.split("/")]
                except Exception:
                    sv_i, sa_i = 0, int(gk.get("shotsAgainst") or 0)
                ga_i = int(gk.get("goalsAgainst") or max(0, sa_i - sv_i))
                if sa_i == 0 and toi_sec == 0:
                    continue
                gxg = goalie_xg.get(pid, {"xga": 0.0, "hd_sa": 0, "hd_ga": 0})
                xga_v = round(gxg["xga"], 2)
                xsv = round(max(0.0, (sa_i - xga_v) / sa_i), 3) if sa_i > 0 else 0.0
                sv_p = _norm_sv_pct(gk.get("savePctg"))
                if sv_p is None:
                    sv_p = round(sv_i / sa_i, 3) if sa_i > 0 else 0.0
                goalies_out.append({
                    "player_id": pid, "team": tm,
                    "name": _txt(gk.get("name")) or roster_map.get(pid, {}).get("name", f"#{pid}"),
                    "sweater": str(gk.get("sweaterNumber") or roster_map.get(pid, {}).get("sweater", "")),
                    "headshot": roster_map.get(pid, {}).get("headshot") or f"https://assets.nhle.com/mugs/nhl/{season}/{tm}/{pid}.png",
                    "starter": bool(gk.get("starter")), "decision": str(gk.get("decision") or ""),
                    "toi": toi_str, "toi_sec": toi_sec,
                    "sa": sa_i, "sv": sv_i, "ga": ga_i, "sv_pct": sv_p,
                    "xsv_pct": xsv, "xga": xga_v, "gsax": round(xga_v - ga_i, 2),
                    "ev_sa": str(gk.get("evenStrengthShotsAgainst") or "?"),
                    "pp_sa": str(gk.get("powerPlayShotsAgainst") or "?"),
                    "sh_sa": str(gk.get("shorthandedShotsAgainst") or "?"),
                    "hd_sa": int(gxg["hd_sa"]), "hd_ga": int(gxg["hd_ga"]),
                })
    else:
        for pid, meta in roster_map.items():
            if meta["is_goalie"]:
                gxg = goalie_xg.get(pid, {"xga": 0.0, "hd_sa": 0, "hd_ga": 0, "sa_loc": 0, "ga_loc": 0})
                sa_i = int(gxg.get("sa_loc", 0))
                ga_i = int(gxg.get("ga_loc", 0))
                toi_sec = toi_by_player.get(pid, 0)
                if sa_i == 0 and toi_sec == 0:
                    continue
                xga_v = round(gxg["xga"], 2)
                sv_i = max(0, sa_i - ga_i)
                goalies_out.append({
                    "player_id": pid, "team": meta["team"], "name": meta["name"],
                    "sweater": meta["sweater"], "headshot": meta["headshot"],
                    "starter": toi_sec >= 1800, "decision": "",
                    "toi": _fmt_toi(toi_sec), "toi_sec": toi_sec,
                    "sa": sa_i, "sv": sv_i, "ga": ga_i,
                    "sv_pct": round(sv_i / sa_i, 3) if sa_i > 0 else 0.0,
                    "xsv_pct": round(max(0.0, (sa_i - xga_v) / sa_i), 3) if sa_i > 0 else 0.0,
                    "xga": xga_v, "gsax": round(xga_v - ga_i, 2),
                    "ev_sa": "—", "pp_sa": "—", "sh_sa": "—",
                    "hd_sa": int(gxg["hd_sa"]), "hd_ga": int(gxg["hd_ga"]),
                })
            else:
                lev = loc_skater_ev.get(pid, {"g": 0, "sog": 0, "hits": 0, "blocks": 0, "tk": 0, "gv": 0, "pim": 0})
                sxg = skater_xg.get(pid, {"ixg": 0.0, "hdc": 0, "icf": 0})
                oi = on_ice_5v5.get(pid, {"xgf": 0.0, "xga": 0.0})
                oi_tot = oi["xgf"] + oi["xga"]
                toi_sec = toi_by_player.get(pid, 0)
                gsc = round(0.75 * lev["g"] + 0.075 * lev["sog"] + 0.05 * lev["blocks"] + 0.45 * sxg["ixg"] + 0.55 * (oi["xgf"] - oi["xga"]), 2)
                skaters_out.append({
                    "player_id": pid, "team": meta["team"], "group": "D" if meta["pos"] == "D" else "F",
                    "name": meta["name"], "pos": meta["pos"], "sweater": meta["sweater"], "headshot": meta["headshot"],
                    "toi": _fmt_toi(toi_sec), "toi_sec": toi_sec, "shifts": shifts_by_player.get(pid, 0),
                    "g": lev["g"], "a": 0, "pts": lev["g"], "plus_minus": 0,
                    "pim": lev["pim"], "sog": lev["sog"], "ixg": round(sxg["ixg"], 2), "hdc": int(sxg["hdc"]),
                    "oi_xgf": round(oi["xgf"], 2), "oi_xga": round(oi["xga"], 2),
                    "oi_xgf_pct": round(100.0 * oi["xgf"] / oi_tot, 1) if oi_tot > 0.05 else None,
                    "hits": lev["hits"], "blocks": lev["blocks"],
                    "takeaways": lev["tk"], "giveaways": lev["gv"], "fo_pct": None, "ppg": 0, "game_score": gsc,
                })

    skaters_out.sort(key=lambda x: (-x["game_score"], -x["pts"], -x["toi_sec"]))
    goalies_out.sort(key=lambda x: (x["team"], -x["toi_sec"]))

    # 11. Infos officielles (Arena, arbitres, coachs, scratches)
    ginfo = right_rail.get("gameInfo") or {}
    away_info = ginfo.get("awayTeam") or {}
    home_info = ginfo.get("homeTeam") or {}
    game_meta = {
        "venue": _txt(landing.get("venue")),
        "venue_city": _txt(landing.get("venueLocation")),
        "away_record": str((landing.get("awayTeam") or {}).get("record") or ""),
        "home_record": str((landing.get("homeTeam") or {}).get("record") or ""),
        "referees": [_txt(x) for x in (ginfo.get("referees") or []) if _txt(x)],
        "linesmen": [_txt(x) for x in (ginfo.get("linesmen") or []) if _txt(x)],
        "away_coach": _txt(away_info.get("headCoach")),
        "home_coach": _txt(home_info.get("headCoach")),
        "away_scratches": [f"{_txt(x.get('firstName'))} {_txt(x.get('lastName'))}".strip() for x in (away_info.get("scratches") or [])],
        "home_scratches": [f"{_txt(x.get('firstName'))} {_txt(x.get('lastName'))}".strip() for x in (home_info.get("scratches") or [])],
        "enriched_nhl_api": has_api,
    }

    deserve = _simulate_deserve_to_win(game_id, away_xgs, home_xgs, away_score, home_score, away_team, home_team)
    official_reports = {
        "game_summary_url": f"{NHL_HTML_REPORTS}/{season}/GS{str(game_id)[-6:]}.HTM",
        "event_summary_url": f"{NHL_HTML_REPORTS}/{season}/ES{str(game_id)[-6:]}.HTM",
    }

    return {
        "game_id": game_id, "season": season, "game_date": game_date, "period_type": period_type,
        "away_team": away_team, "home_team": home_team,
        "away_score": away_score, "home_score": home_score,
        "meta": game_meta,
        "deserve_to_win": deserve,
        "three_stars": three_stars,
        "linescore": [ls_map[p] for p in periods],
        "scoring_summary": scoring_summary,
        "shootout": shootout,
        "penalties": penalties,
        "team_stats": team_stats,
        "tactical_xg": tactical,
        "skaters": skaters_out,
        "goalies": goalies_out,
        "official_reports": official_reports,
    }


def build_game_boxscore(season: str, game_id: int, fetch_api: bool = True) -> dict[str, Any]:
    season_dir = DATA_LAKE_DIR / season
    gdf = pl.read_parquet(season_dir / "games.parquet").filter(pl.col("game_id") == game_id)
    if gdf.is_empty():
        raise ValueError(f"Match {game_id} introuvable dans {season}/games.parquet")
    ev = pl.read_parquet(season_dir / "events.parquet").filter(pl.col("game_id") == game_id).sort(["period", "period_sec", "event_id"]).to_dicts()
    sh_p = season_dir / "shots_xg.parquet"
    sh = pl.read_parquet(sh_p).filter(pl.col("game_id") == game_id).to_dicts() if sh_p.exists() else []
    sf_p = season_dir / "shifts.parquet"
    sf = pl.read_parquet(sf_p).filter(pl.col("game_id") == game_id).to_dicts() if sf_p.exists() else []
    ro = pl.read_parquet(season_dir / "rosters.parquet").filter(pl.col("game_id") == game_id).unique(subset=["player_id"]).to_dicts()
    api = get_cached_gamecenter(season, game_id, fetch_api=fetch_api)
    return _build_single_boxscore(season, gdf.row(0, named=True), ev, sh, sf, ro, api)


def export_game_summaries(
    season: str,
    game_ids: list[int],
    out_root: Path = PUBLIC_DATA_DIR / "game_summaries",
    fetch_api: bool = True,
    max_workers: int = 6,
) -> int:
    """Exporte en batch ultra-rapide (lecture unique des Parquets + cache API NHL parallele)."""
    unique_ids = sorted({int(x) for x in game_ids})
    if not unique_ids:
        return 0
    season_dir = DATA_LAKE_DIR / season
    out_dir = out_root / season
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Pre-charger le cache API NHL en parallele
    api_map: dict[int, dict[str, Any]] = {}
    if fetch_api:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(get_cached_gamecenter, season, gid, True): gid for gid in unique_ids}
            for fut in as_completed(futs):
                gid = futs[fut]
                try:
                    api_map[gid] = fut.result()
                except Exception:
                    api_map[gid] = {}
    else:
        for gid in unique_ids:
            api_map[gid] = get_cached_gamecenter(season, gid, fetch_api=False)

    # 2. Charger les Parquets 1 seule fois pour toute la saison
    gdf = pl.read_parquet(season_dir / "games.parquet").filter(pl.col("game_id").is_in(unique_ids))
    ev_df = pl.read_parquet(season_dir / "events.parquet").filter(pl.col("game_id").is_in(unique_ids)).sort(["game_id", "period", "period_sec", "event_id"])
    sh_p = season_dir / "shots_xg.parquet"
    sh_df = pl.read_parquet(sh_p).filter(pl.col("game_id").is_in(unique_ids)) if sh_p.exists() else pl.DataFrame()
    sf_p = season_dir / "shifts.parquet"
    sf_df = pl.read_parquet(sf_p).filter(pl.col("game_id").is_in(unique_ids)) if sf_p.exists() else pl.DataFrame()
    ro_df = pl.read_parquet(season_dir / "rosters.parquet").filter(pl.col("game_id").is_in(unique_ids)).unique(subset=["game_id", "player_id"])

    def group_rows(df: pl.DataFrame) -> dict[int, list[dict[str, Any]]]:
        out: dict[int, list[dict[str, Any]]] = {}
        if df.is_empty():
            return out
        for r in df.iter_rows(named=True):
            out.setdefault(int(r["game_id"]), []).append(r)
        return out

    ev_by = group_rows(ev_df)
    sh_by = group_rows(sh_df)
    sf_by = group_rows(sf_df)
    ro_by = group_rows(ro_df)

    count = 0
    api_hits = 0
    for g in gdf.iter_rows(named=True):
        gid = int(g["game_id"])
        api = api_map.get(gid, {})
        if api.get("landing") or api.get("boxscore"):
            api_hits += 1
        payload = _build_single_boxscore(
            season, g, ev_by.get(gid, []), sh_by.get(gid, []), sf_by.get(gid, []), ro_by.get(gid, []), api
        )
        (out_dir / f"{gid}.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        count += 1
    print(f"  [MatchCenter] {season}: {count} matchs exportes (API NHL enrichie: {api_hits}/{count})")
    return count
