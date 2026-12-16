"""Agrégations PBP depuis stints_xg.parquet et shots_xg.parquet (SSOT géométrique & WOWY)."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
import math
from typing import Any

import polars as pl

ZONE_NAMES = ("crease", "inner_slot", "high_slot", "left_flank", "right_flank", "point")


def _parse_score_diff(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(round(val))
    s = str(val).strip().lower()
    mapping = {
        "0": 0, "tied": 0, "tie": 0, "even": 0,
        "+1": 1, "1": 1, "up1": 1, "-1": -1, "down1": -1,
        "+2": 2, "2": 2, "up2": 2, "-2": -2, "down2": -2,
    }
    if s in mapping:
        return mapping[s]
    try:
        return int(round(float(s)))
    except ValueError:
        return 0


def _classify_zone(x: float, y: float) -> str:
    ay = abs(y)
    if x >= 80.0 and ay <= 11.0:
        return "crease"
    if x >= 69.0 and ay <= 15.0:
        return "inner_slot"
    if x >= 54.0 and ay <= 16.0:
        return "high_slot"
    if x >= 54.0:
        return "left_flank" if y < 0 else "right_flank"
    return "point"


def _bucket_shot_type(raw: str) -> str:
    s = raw.lower()
    if "wrist" in s:
        return "wrist"
    if "slap" in s:
        return "slap"
    if "snap" in s:
        return "snap"
    return "other"


def pct_breakdown(counts: dict[str, int]) -> dict[str, int]:
    tot = max(1, sum(counts.values()))
    w = int(round(100.0 * counts["wrist"] / tot))
    sn = int(round(100.0 * counts["snap"] / tot))
    sl = int(round(100.0 * counts["slap"] / tot))
    return {"wrist": w, "snap": sn, "slap": sl, "other": max(0, 100 - w - sn - sl)}


def _build_stint_time_index(
    stints_df: pl.DataFrame | None,
) -> tuple[dict[tuple[int, int], tuple[list[float], list[tuple[float, float, list[int], list[int]]]]], bool]:
    """Indexe les présences 5v5 par (game_id, period) pour retrouver les 5 défenseurs sur chaque tir."""
    if stints_df is None or stints_df.height == 0:
        return {}, False
    needed = {"game_id", "period", "start_sec", "end_sec", "is_5v5", "home_skaters", "away_skaters"}
    if not needed.issubset(set(stints_df.columns)):
        return {}, False

    p2 = stints_df.filter(pl.col("period") == 2)
    use_game_sec = bool(p2.height > 0 and float(p2["start_sec"].min() or 0.0) >= 1000.0)

    raw_idx: dict[tuple[int, int], list[tuple[float, float, list[int], list[int]]]] = defaultdict(list)
    sub = stints_df.filter((pl.col("is_5v5") == True) & (pl.col("duration_sec") > 0)).select(
        ["game_id", "period", "start_sec", "end_sec", "home_skaters", "away_skaters"]
    )
    for gid, per, s0, s1, h_sk, a_sk in sub.iter_rows():
        if gid is None or per is None or not h_sk or not a_sk:
            continue
        raw_idx[(int(gid), int(per))].append(
            (float(s0), float(s1), [int(x) for x in h_sk], [int(x) for x in a_sk])
        )

    out: dict[tuple[int, int], tuple[list[float], list[tuple[float, float, list[int], list[int]]]]] = {}
    for key, lst in raw_idx.items():
        lst.sort(key=lambda t: t[0])
        out[key] = ([t[0] for t in lst], lst)
    return out, use_game_sec


def aggregate_stints(
    stints_df: pl.DataFrame,
    war_lookup: dict[int, float],
    team_lookup: dict[int, str],
) -> dict[str, Any]:
    """Agrège les présences 5v5/PP/PK, les paires WOWY, QoC/QoT et totaux d'équipe."""
    st_cols = list(stints_df.columns)
    st_low = {c.lower(): c for c in st_cols}
    has_ha = "home_score" in st_low and "away_score" in st_low
    sc_col = next((c for c in st_cols if any(t in c.lower() for t in ("score_state", "score_diff", "home_diff", "goal_diff"))), None)

    sel = [
        "duration_sec", "is_5v5", "home_skater_count", "away_skater_count",
        "home_goalie", "away_goalie", "home_skaters", "away_skaters",
        "home_zone_start", "home_xgf", "away_xgf", "home_cf", "away_cf", "home_gf", "away_gf",
    ]
    if has_ha:
        sel.extend([st_low["home_score"], st_low["away_score"]])
    elif sc_col:
        sel.append(sc_col)

    oi: dict[int, dict[str, float]] = defaultdict(
        lambda: {
            "toi5_sec": 0.0, "pp_sec": 0.0, "pk_sec": 0.0,
            "xgf": 0.0, "xga": 0.0, "cf": 0.0, "ca": 0.0, "gf": 0.0, "ga": 0.0,
            "c_xgf": 0.0, "c_xga": 0.0, "lead_xgf": 0.0, "lead_xga": 0.0,
            "tied_xgf": 0.0, "tied_xga": 0.0, "trail_xgf": 0.0, "trail_xga": 0.0,
            "oz": 0.0, "dz": 0.0, "qoc_num": 0.0, "qot_num": 0.0,
        }
    )
    team_5v5: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    pairs: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    g_env: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])

    for r in stints_df.filter(pl.col("duration_sec") > 0).select(sel).iter_rows():
        dur, is_5v5 = float(r[0]), bool(r[1])
        h_cnt, a_cnt = int(r[2]), int(r[3])
        h_g, a_g = r[4], r[5]
        h_sk, a_sk = [int(x) for x in r[6]], [int(x) for x in r[7]]
        hz = str(r[8] or "F")
        h_xg, a_xg, h_cf, a_cf, h_gf, a_gf = float(r[9]), float(r[10]), float(r[11]), float(r[12]), float(r[13]), float(r[14])

        h_diff = (int(r[15] or 0) - int(r[16] or 0)) if has_ha else (_parse_score_diff(r[15]) if sc_col else 0)
        is_close = abs(h_diff) <= 1

        if h_g is not None:
            g_env[int(h_g)][0] += dur
            g_env[int(h_g)][1] += a_xg
        if a_g is not None:
            g_env[int(a_g)][0] += dur
            g_env[int(a_g)][1] += h_xg

        if is_5v5 and h_sk and a_sk:
            for side_sk, opp_sk, xgf_s, xga_s, cf_s, ca_s, gf_s, ga_s, diff_s, oz_flag, dz_flag in (
                (h_sk, a_sk, h_xg, a_xg, h_cf, a_cf, h_gf, a_gf, h_diff, hz == "O", hz == "D"),
                (a_sk, h_sk, a_xg, h_xg, a_cf, h_cf, a_gf, h_gf, -h_diff, hz == "D", hz == "O"),
            ):
                tm = next((team_lookup[p] for p in side_sk if p in team_lookup), "")
                if tm:
                    t5 = team_5v5[tm]
                    t5[0] += dur
                    t5[1] += xgf_s
                    t5[2] += xga_s
                s_wars = [war_lookup.get(p, 0.0) for p in side_sk]
                o_mean = sum(war_lookup.get(p, 0.0) for p in opp_sk) / len(opp_sk)
                for idx_p, pid in enumerate(side_sk):
                    d = oi[pid]
                    d["toi5_sec"] += dur
                    d["xgf"] += xgf_s
                    d["xga"] += xga_s
                    d["cf"] += cf_s
                    d["ca"] += ca_s
                    d["gf"] += gf_s
                    d["ga"] += ga_s
                    if is_close:
                        d["c_xgf"] += xgf_s
                        d["c_xga"] += xga_s
                    if diff_s > 0:
                        d["lead_xgf"] += xgf_s
                        d["lead_xga"] += xga_s
                    elif diff_s < 0:
                        d["trail_xgf"] += xgf_s
                        d["trail_xga"] += xga_s
                    else:
                        d["tied_xgf"] += xgf_s
                        d["tied_xga"] += xga_s
                    d["qoc_num"] += o_mean * dur
                    if len(side_sk) > 1:
                        d["qot_num"] += ((sum(s_wars) - s_wars[idx_p]) / (len(side_sk) - 1)) * dur
                    if oz_flag:
                        d["oz"] += 1.0
                    elif dz_flag:
                        d["dz"] += 1.0
                    for mate in side_sk:
                        if mate != pid:
                            pa = pairs[pid][mate]
                            pa[0] += dur
                            pa[1] += xgf_s
                            pa[2] += xga_s
        elif h_g is not None and a_g is not None and h_cnt != a_cnt:
            pp_sk, pk_sk = (h_sk, a_sk) if h_cnt > a_cnt else (a_sk, h_sk)
            for pid in pp_sk:
                oi[pid]["pp_sec"] += dur
            for pid in pk_sk:
                oi[pid]["pk_sec"] += dur

    tot_hrs = sum(v["toi5_sec"] for v in oi.values()) / 3600.0
    lg_cf_60 = (sum(v["cf"] for v in oi.values()) / max(1.0, tot_hrs)) if tot_hrs > 10 else 56.0
    lg_ca_60 = (sum(v["ca"] for v in oi.values()) / max(1.0, tot_hrs)) if tot_hrs > 10 else 56.0
    return {"oi": oi, "team_5v5": team_5v5, "pairs": pairs, "goalie_env": g_env, "lg_cf_60": lg_cf_60, "lg_ca_60": lg_ca_60}


def aggregate_shots(
    shots_df: pl.DataFrame,
    stints_df: pl.DataFrame | None = None,
) -> dict[str, Any]:
    """Agrège les tirs : géographie, origine xG (Cycle/Rush/Rebound), On-Ice 6 zones D et 6 zones G."""
    stint_idx, use_game_sec = _build_stint_time_index(stints_df)

    cols = list(shots_df.columns)
    low = {c.lower(): c for c in cols}
    xg_col = "xg_flurry" if "xg_flurry" in cols else "xg_raw"
    st_col = next((c for c in ("shot_type", "shot_type_raw", "shotType") if c in cols), None)
    reb_c = next((low[k] for k in ("is_rebound", "rebound", "shot_rebound") if k in low), None)
    rush_c = next((low[k] for k in ("is_rush", "rush", "shot_rush") if k in low), None)
    rr_c = next((low[k] for k in ("crossed_royal_road_i", "is_royal_road", "royal_road", "is_cross_ice") if k in low), None)
    sd_c = next((low[k] for k in ("score_diff_for", "score_state", "score_diff", "home_score_diff") if k in low), None)
    str_c = "strength_state" if "strength_state" in cols else None
    sec_col = ("game_sec" if (use_game_sec and "game_sec" in cols) else ("period_sec" if "period_sec" in cols else None))
    dt_col = "dt_since_prev" if "dt_since_prev" in cols else None
    dist_col = "dist_from_prev" if "dist_from_prev" in cols else ("dist_from_prev_filled" if "dist_from_prev_filled" in cols else None)

    sel = ["shooter_id", "goalie_id", "is_goal", "is_empty_net", "type_key", "x_norm", "y_norm", xg_col]
    opt: dict[str, int] = {}
    for k, c in (
        ("stype", st_col),
        ("gid", "game_id" if "game_id" in cols else None),
        ("per", "period" if "period" in cols else None),
        ("tsec", sec_col),
        ("is_home", "is_home_event" if "is_home_event" in cols else None),
        ("reb", reb_c),
        ("rush", rush_c),
        ("rr", rr_c),
        ("sdiff", sd_c),
        ("str_st", str_c),
        ("dt", dt_col),
        ("dp", dist_col),
    ):
        if c:
            opt[k] = len(sel)
            sel.append(c)

    sk_shots: dict[int, list[list[Any]]] = defaultdict(list)
    sk_sp: dict[int, dict[str, float]] = defaultdict(
        lambda: {
            "ixg": 0.0, "rush_xg": 0.0, "reb_xg": 0.0, "cycle_xg": 0.0,
            "non_en_g": 0.0, "en_g": 0.0, "fenwick": 0.0, "slot": 0.0, "hd": 0.0,
            "dist_sum": 0.0, "rr": 0.0, "rush": 0.0, "reb": 0.0,
        }
    )
    sk_zfin: dict[int, dict[str, list[float]]] = defaultdict(lambda: {"slot": [0.0, 0.0, 0.0], "flanks": [0.0, 0.0, 0.0], "point": [0.0, 0.0, 0.0]})
    sk_glog: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    sk_stypes: dict[int, dict[str, int]] = defaultdict(lambda: {"wrist": 0, "slap": 0, "snap": 0, "other": 0})
    g_stypes: dict[int, dict[str, int]] = defaultdict(lambda: {"wrist": 0, "slap": 0, "snap": 0, "other": 0})

    oi_def_zxg: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in ZONE_NAMES})
    oi_def_zcnt: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in ZONE_NAMES})

    lg_zsog = {z: 0.0 for z in ZONE_NAMES}
    lg_zg = {z: 0.0 for z in ZONE_NAMES}
    g_zsog: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in ZONE_NAMES})
    g_zg: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in ZONE_NAMES})
    g_tot: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    g_spec: dict[int, dict[str, list[float]]] = defaultdict(lambda: {"rush": [0.0, 0.0], "reb": [0.0, 0.0], "close": [0.0, 0.0]})
    g_glog: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))

    can_join_stints = bool(stint_idx) and all(k in opt for k in ("gid", "per", "tsec", "is_home"))

    for r in shots_df.select(sel).iter_rows():
        sid, gid = r[0], r[1]
        is_g, is_en = bool(r[2]), bool(r[3])
        is_sog = str(r[4]) in ("goal", "shot-on-goal")
        xn, yn, xg = float(r[5]), float(r[6]), float(r[7] or 0.0)
        stype = str(r[opt["stype"]] or "") if "stype" in opt else ""
        game_v = int(r[opt["gid"]] or 0) if "gid" in opt else 0
        is_reb = bool(r[opt["reb"]]) if "reb" in opt else False
        is_rush_raw = bool(r[opt["rush"]]) if "rush" in opt else False
        dt_prev = float(r[opt["dt"]]) if ("dt" in opt and r[opt["dt"]] is not None) else 99.0
        dist_prev = float(r[opt["dp"]]) if ("dp" in opt and r[opt["dp"]] is not None) else 0.0
        is_rush = is_rush_raw or (not is_reb and 0.0 < dt_prev <= 5.0 and dist_prev >= 50.0)
        is_rr = bool(r[opt["rr"]]) if "rr" in opt else False
        sh_close = abs(_parse_score_diff(r[opt["sdiff"]])) <= 1 if "sdiff" in opt else True
        is_5v5_sh = (str(r[opt["str_st"]]).lower() == "5v5") if "str_st" in opt else True

        if is_en:
            if sid is not None and is_g:
                sk_sp[int(sid)]["en_g"] += 1.0
            continue

        dist = math.hypot(89.0 - xn, yn)
        in_slot = xn >= 69.0 and abs(yn) <= 15.0
        zone_k = _classify_zone(xn, yn) if xn >= 25.0 else None

        # Jointure temporelle 5v5 tir -> stint pour la carte spatiale On-Ice Defenseurs
        if can_join_stints and is_5v5_sh and zone_k is not None and game_v > 0:
            per_v = int(r[opt["per"]] or 0)
            t_v = float(r[opt["tsec"]] or -1.0)
            entry = stint_idx.get((game_v, per_v))
            if entry is not None and t_v >= 0.0:
                starts, st_list = entry
                pos = bisect_right(starts, t_v) - 1
                if 0 <= pos < len(st_list):
                    s0, s1, h_sk, a_sk = st_list[pos]
                    if s0 - 0.5 <= t_v <= s1 + 0.5:
                        def_list = a_sk if bool(r[opt["is_home"]]) else h_sk
                        for dpid in def_list:
                            oi_def_zxg[dpid][zone_k] += xg
                            oi_def_zcnt[dpid][zone_k] += 1.0

        if sid is not None:
            p = int(sid)
            sp = sk_sp[p]
            sp["ixg"] += xg
            if is_reb:
                sp["reb_xg"] += xg
                sp["reb"] += 1.0
            elif is_rush:
                sp["rush_xg"] += xg
                sp["rush"] += 1.0
            else:
                sp["cycle_xg"] += xg
            sp["non_en_g"] += 1.0 if is_g else 0.0
            sp["fenwick"] += 1.0
            sp["dist_sum"] += dist
            if in_slot:
                sp["slot"] += 1.0
            if xg >= 0.15:
                sp["hd"] += 1.0
            if is_rr:
                sp["rr"] += 1.0
            if xn >= 25.0:
                sk_shots[p].append([round(xn, 1), round(yn, 1), round(xg, 3), 1 if is_g else 0, 1 if is_sog else 0])
                fz = "slot" if (xn >= 54.0 and abs(yn) <= 16.0) else ("flanks" if xn >= 54.0 else "point")
                zb = sk_zfin[p][fz]
                zb[0] += 1.0
                zb[1] += 1.0 if is_g else 0.0
                zb[2] += xg
            if game_v > 0:
                gl = sk_glog[p][game_v]
                gl[0] += xg
                gl[1] += 1.0 if is_g else 0.0
                gl[2] += 1.0 if is_sog else 0.0
            sk_stypes[p][_bucket_shot_type(stype)] += 1

        if gid is not None:
            gp_id = int(gid)
            g_tot[gp_id][0] += xg
            g_tot[gp_id][1] += 1.0 if is_g else 0.0
            if game_v > 0:
                glg = g_glog[gp_id][game_v]
                glg[0] += 1.0 if is_sog else 0.0
                glg[1] += 1.0 if is_g else 0.0
                glg[2] += xg
            if is_g:
                g_stypes[gp_id][_bucket_shot_type(stype)] += 1
            if is_sog:
                if in_slot:
                    g_tot[gp_id][2] += 1.0
                gs = g_spec[gp_id]
                if is_rush or is_rr:
                    gs["rush"][0] += 1.0
                    gs["rush"][1] += 1.0 if is_g else 0.0
                if is_reb:
                    gs["reb"][0] += 1.0
                    gs["reb"][1] += 1.0 if is_g else 0.0
                if sh_close:
                    gs["close"][0] += 1.0
                    gs["close"][1] += 1.0 if is_g else 0.0
                if zone_k is not None:
                    lg_zsog[zone_k] += 1.0
                    lg_zg[zone_k] += 1.0 if is_g else 0.0
                    g_zsog[gp_id][zone_k] += 1.0
                    g_zg[gp_id][zone_k] += 1.0 if is_g else 0.0

    lg_zsv = {z: round(100.0 * (1.0 - lg_zg[z] / max(1.0, lg_zsog[z])), 1) for z in ZONE_NAMES}
    return {
        "sk_shots": sk_shots, "sk_sp": sk_sp, "sk_zfin": sk_zfin, "sk_glog": sk_glog, "sk_stypes": sk_stypes,
        "g_stypes": g_stypes, "g_zsog": g_zsog, "g_zg": g_zg, "g_tot": g_tot, "g_spec": g_spec, "g_glog": g_glog,
        "lg_zsv": lg_zsv, "lg_zsog": lg_zsog, "lg_zg": lg_zg,
        "oi_def_zxg": oi_def_zxg, "oi_def_zcnt": oi_def_zcnt,
    }