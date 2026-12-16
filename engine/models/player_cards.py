from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from engine.config import DATA_LAKE_DIR, GAMES_PER_SEASON, SALARY_CAP_MILLIONS, SEASON_ID
from engine.models.war import DOLLARS_PER_WAR_M, GOALS_PER_WIN, MIN_SALARY_M

W_CUR = 0.50
W_Y1 = 0.33
W_Y2 = 0.17


def _pos_group(pos: str) -> str:
    if pos == "G":
        return "G"
    if pos == "D":
        return "D"
    return "F"


def _norm_name(name: str) -> str:
    txt = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", txt.lower())


def _clamp_pct(val: float | int | None) -> int | None:
    if val is None:
        return None
    try:
        return int(max(1, min(99, round(float(val)))))
    except (TypeError, ValueError):
        return None


def _col_ci(row: dict[str, Any], *names: str, default: float = 0.0) -> float:
    for n in names:
        if n in row and row[n] is not None:
            try:
                return float(row[n])
            except (TypeError, ValueError):
                pass
    return default


def _fair_value_v8(war_84: float, is_goalie: bool) -> float:
    if war_84 <= 0.0:
        return MIN_SALARY_M
    d_per_war = DOLLARS_PER_WAR_M * (0.78 if is_goalie else 1.0)
    base_val = MIN_SALARY_M + war_84 * d_per_war
    star_premium = (0.08 if is_goalie else 0.09) * (max(0.0, war_84 - 3.0) ** 2)
    return round(min(18.5, max(MIN_SALARY_M, base_val + star_premium)), 2)


def _aging_delta(pos: str, age: int) -> float:
    if pos == "G":
        if age <= 25:
            return 0.22
        if age <= 29:
            return 0.05
        if age <= 32:
            return -0.14
        return -0.30
    if pos == "D":
        if age <= 23:
            return 0.28
        if age <= 27:
            return 0.08
        if age <= 30:
            return -0.08
        if age <= 33:
            return -0.24
        return -0.40
    if age <= 22:
        return 0.30
    if age <= 25:
        return 0.10
    if age <= 28:
        return -0.06
    if age <= 31:
        return -0.22
    if age <= 34:
        return -0.38
    return -0.52


def _project_future_war(talent_war: float, pos: str, age: int, ovr_ci: float) -> dict[str, float]:
    w1 = round(talent_war * 0.92 + _aging_delta(pos, age + 1), 2)
    w2 = round(w1 * 0.92 + _aging_delta(pos, age + 2), 2)
    war_sd = max(0.35, min(1.35, ovr_ci / 4.2))
    return {
        "p27": w1,
        "p27_lo": round(w1 - 1.15 * war_sd, 2),
        "p27_hi": round(w1 + 1.15 * war_sd, 2),
        "p28": w2,
        "p28_lo": round(w2 - 1.55 * war_sd, 2),
        "p28_hi": round(w2 + 1.55 * war_sd, 2),
    }


def _parse_home_score_diff(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(round(val))
    s = str(val).strip().lower()
    if s in ("0", "tied", "tie", "even"):
        return 0
    if s in ("+1", "1", "up1", "lead1"):
        return 1
    if s in ("-1", "down1", "trail1"):
        return -1
    if s in ("+2", "2", "up2", "lead2", "lead", "up"):
        return 2
    if s in ("-2", "down2", "trail2", "trail", "down"):
        return -2
    try:
        return int(round(float(s)))
    except ValueError:
        return 0


def _load_mp_index(
    path: Path,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    by_all: dict[int, dict[str, Any]] = {}
    by_5v5: dict[int, dict[str, Any]] = {}
    by_pp: dict[int, dict[str, Any]] = {}
    by_pk: dict[int, dict[str, Any]] = {}
    if not path.exists():
        return by_all, by_5v5, by_pp, by_pk

    df = pl.read_parquet(path)
    cols_low = {c.lower(): c for c in df.columns}
    pid_c = cols_low.get("playerid")
    sit_c = cols_low.get("situation")
    if not pid_c or not sit_c:
        return by_all, by_5v5, by_pp, by_pk

    for row in df.iter_rows(named=True):
        pid = row.get(pid_c)
        if pid is None:
            continue
        pid_i = int(pid)
        low_row = {k.lower(): v for k, v in row.items()}
        sit = str(row.get(sit_c) or "").lower()
        if sit == "all":
            by_all[pid_i] = low_row
        elif sit == "5on5":
            by_5v5[pid_i] = low_row
        elif sit == "5on4":
            by_pp[pid_i] = low_row
        elif sit == "4on5":
            by_pk[pid_i] = low_row
    return by_all, by_5v5, by_pp, by_pk


def _load_mp_goalies_by_sit(
    path: Path,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    g_all: dict[int, dict[str, Any]] = {}
    g_5v5: dict[int, dict[str, Any]] = {}
    g_pk: dict[int, dict[str, Any]] = {}
    if not path.exists():
        return g_all, g_5v5, g_pk
    df = pl.read_parquet(path)
    cols_low = {c.lower(): c for c in df.columns}
    pid_c = cols_low.get("playerid")
    sit_c = cols_low.get("situation")
    if not pid_c:
        return g_all, g_5v5, g_pk
    for row in df.iter_rows(named=True):
        pid = row.get(pid_c)
        if pid is None:
            continue
        pid_i = int(pid)
        low = {k.lower(): v for k, v in row.items()}
        sit = str(row.get(sit_c) or "all").lower() if sit_c else "all"
        if sit == "all":
            g_all[pid_i] = low
        elif sit == "5on5":
            g_5v5[pid_i] = low
        elif sit == "4on5":
            g_pk[pid_i] = low
    return g_all, g_5v5, g_pk


def _estimate_hist_profile_from_mp(
    sk_path: Path,
    g_path: Path,
    ref_sk_mean: float,
    ref_sk_std: float,
) -> dict[int, dict[str, float]]:
    out: dict[int, dict[str, float]] = {}
    by_all, by_5v5, by_pp, by_pk = _load_mp_index(sk_path)

    team_xga_num: dict[str, float] = defaultdict(float)
    team_toi_den: dict[str, float] = defaultdict(float)
    for _pid, r5 in by_5v5.items():
        tm = str(r5.get("team") or "")
        hrs = _col_ci(r5, "icetime") / 3600.0
        if tm and hrs > 0.1:
            team_xga_num[tm] += _col_ci(r5, "onice_a_xgoals")
            team_toi_den[tm] += hrs
    team_xga60_map = {tm: team_xga_num[tm] / max(1.0, team_toi_den[tm]) for tm in team_toi_den}
    lg_xga60 = sum(team_xga_num.values()) / max(1.0, sum(team_toi_den.values())) if team_toi_den else 2.55

    raw_sk: list[tuple[int, float, float, float, dict[str, float]]] = []
    for pid, r_all in by_all.items():
        gp = _col_ci(r_all, "games_played")
        if gp < 5:
            continue
        pos = str(r_all.get("position") or "C").upper()
        is_d = pos == "D"
        scale_84 = GAMES_PER_SEASON / max(20.0, gp)

        r5 = by_5v5.get(pid, {})
        tm = str(r5.get("team") or r_all.get("team") or "")
        toi5_hrs = max(0.05, _col_ci(r5, "icetime") / 3600.0)
        on_xgf = _col_ci(r5, "onice_f_xgoals")
        on_xga = _col_ci(r5, "onice_a_xgoals")
        on_pct = _col_ci(r5, "onice_xgoalspercentage", default=0.50)
        off_pct = _col_ci(r5, "office_xgoalspercentage", default=0.50)
        rel_xg_pct = (on_pct - off_pct) * (100.0 if abs(on_pct) <= 1.05 else 1.0)

        on_xga60 = on_xga / toi5_hrs
        tm_xga60 = team_xga60_map.get(tm, lg_xga60)
        def_raw = (0.55 * (lg_xga60 - on_xga60) + 0.45 * (tm_xga60 - on_xga60)) * (toi5_hrs / (toi5_hrs + 4.0))

        goals = _col_ci(r_all, "i_f_goals")
        ixg = _col_ci(r_all, "i_f_flurryscorevenueadjustedxgoals", "i_f_xgoals")
        a1 = _col_ci(r_all, "i_f_primaryassists")
        a2 = _col_ci(r_all, "i_f_secondaryassists")
        tot_hrs = max(0.2, _col_ci(r_all, "icetime") / 3600.0)
        off_raw = (on_xgf / toi5_hrs - lg_xga60) * 0.35 + ((ixg + 0.7 * a1 + 0.35 * a2) / tot_hrs) * 0.65

        fin_gar = (goals - ixg) * (ixg / (ixg + 35.0)) if ixg > 0 else 0.0
        play_gar = ((a1 + 0.5 * a2) - gp * (0.14 if is_d else 0.19)) * 0.38
        net_xg_gar = (on_xgf - on_xga) * 0.35 + (rel_xg_pct / 100.0) * max(1.0, toi5_hrs) * 0.90

        pp_row = by_pp.get(pid, {})
        pp_hrs = _col_ci(pp_row, "icetime") / 3600.0
        pp_gar = ((_col_ci(pp_row, "onice_f_xgoals") - 7.5 * pp_hrs) * 0.35 + 0.16 * pp_hrs) if pp_hrs > 0.2 else 0.0
        pp_war = (pp_gar * scale_84) / GOALS_PER_WIN

        pk_row = by_pk.get(pid, {})
        pk_hrs = _col_ci(pk_row, "icetime") / 3600.0
        pk_gar = ((7.5 * pk_hrs - _col_ci(pk_row, "onice_a_xgoals")) * 0.35 + 0.16 * pk_hrs) if pk_hrs > 0.2 else 0.0
        pk_war = (pk_gar * scale_84) / GOALS_PER_WIN

        drawn = _col_ci(r_all, "penaltiesdrawn", "i_f_penaltiesdrawn")
        taken = _col_ci(r_all, "penalties", "i_f_penalties")
        pen_gar = 0.16 * (drawn - taken) * ((drawn + taken) / (drawn + taken + 14.0)) if (drawn + taken) > 0 else 0.0
        pen_war = (pen_gar * scale_84) / GOALS_PER_WIN
        fin_war = (fin_gar * scale_84) / GOALS_PER_WIN

        repl_gar = (0.34 if is_d else 0.38) * toi5_hrs
        raw_war = ((net_xg_gar + fin_gar + play_gar + pp_gar + pk_gar + pen_gar + repl_gar) * scale_84) / GOALS_PER_WIN
        rel = round(min(1.0, gp / 60.0), 3)

        raw_sk.append(
            (
                pid,
                raw_war,
                off_raw,
                def_raw,
                {
                    "rel": rel,
                    "fin_war": round(fin_war, 3),
                    "pp_war": round(pp_war, 3),
                    "pk_war": round(pk_war, 3),
                    "pen_war": round(pen_war, 3),
                },
            )
        )

    if raw_sk:
        war_arr = np.array([x[1] for x in raw_sk], dtype=np.float64)
        off_arr = np.array([x[2] for x in raw_sk], dtype=np.float64)
        def_arr = np.array([x[3] for x in raw_sk], dtype=np.float64)
        w_mu, w_sd = float(np.mean(war_arr)), max(0.25, float(np.std(war_arr)))
        o_mu, o_sd = float(np.mean(off_arr)), max(0.15, float(np.std(off_arr)))
        d_mu, d_sd = float(np.mean(def_arr)), max(0.10, float(np.std(def_arr)))
        for pid, rw, orw, drw, info in raw_sk:
            info["war"] = round(float(np.clip(ref_sk_mean + ((rw - w_mu) / w_sd) * ref_sk_std, -2.5, 7.5)), 2)
            info["off_rate"] = round(float(0.75 + ((orw - o_mu) / o_sd) * 0.45), 3)
            info["def_rate"] = round(float(np.clip(((drw - d_mu) / d_sd) * 0.08, -0.35, 0.35)), 3)
            out[pid] = info

    g_all, _g5, _gpk = _load_mp_goalies_by_sit(g_path)
    for pid, rg in g_all.items():
        gp = _col_ci(rg, "games_played")
        xga = _col_ci(rg, "xgoals")
        ga = _col_ci(rg, "goals")
        if gp < 5 or xga <= 5.0:
            continue
        gsax_shrunk = (xga - ga) * (xga / (xga + 95.0))
        scale_84 = min(2.2, 55.0 / max(22.0, gp))
        gar_84 = (gsax_shrunk + 0.032 * xga) * scale_84
        out[pid] = {"war": round(float(np.clip(gar_84 / GOALS_PER_WIN, -2.5, 5.5)), 2), "rel": round(min(1.0, gp / 40.0), 3)}

    return out


def _blend_3y(cur_val: float, cur_rel: float, h25: dict[str, float] | None, h24: dict[str, float] | None, key: str) -> float:
    w_c = W_CUR * max(0.35, cur_rel)
    num, den = w_c * cur_val, w_c
    if h25 is not None and key in h25:
        w1 = W_Y1 * float(h25.get("rel", 0.7))
        num += w1 * float(h25[key])
        den += w1
    if h24 is not None and key in h24:
        w2 = W_Y2 * float(h24.get("rel", 0.7))
        num += w2 * float(h24[key])
        den += w2
    return num / max(0.01, den)


def _classify_shot_zone(x: float, y: float) -> str:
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


def _compute_positional_percentiles(
    records: list[dict[str, Any]],
    extractor,
    eligible_fn=None,
    higher_is_better: bool = True,
) -> dict[int, int | None]:
    out: dict[int, int | None] = {}
    for grp in ("F", "D", "G"):
        sub = [r for r in records if r["_grp"] == grp]
        if not sub:
            continue
        vals = np.array([float(extractor(r)) for r in sub], dtype=np.float64)
        if not higher_is_better:
            vals = -vals
        qual = np.array(
            [bool(r["_qual"]) and (True if eligible_fn is None else bool(eligible_fn(r))) for r in sub],
            dtype=bool,
        )
        ref = np.sort(vals[qual]) if np.any(qual) else np.sort(vals)
        left = np.searchsorted(ref, vals, side="left")
        right = np.searchsorted(ref, vals, side="right")
        ranks = left + 0.5 * (right - left)
        pcts = np.clip(np.rint(100.0 * ranks / max(1, len(ref))).astype(int), 1, 99)
        for r, p in zip(sub, pcts):
            pid = int(r["player_id"])
            out[pid] = None if (eligible_fn is not None and not eligible_fn(r)) else int(p)
    return out


def _compute_style_comps_v8(records: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Style Comps v2 : 60 % Similarité Cosinus (style) + 40 % Proximité de niveau (3Y WAR)."""
    out: dict[int, list[dict[str, Any]]] = {}
    for grp in ("F", "D", "G"):
        sub = [r for r in records if r["_grp"] == grp]
        if len(sub) < 5:
            continue
        feats = []
        wars = np.array([float(r["talent_war_84"]) for r in sub], dtype=np.float64)
        for r in sub:
            if grp == "G":
                g = r["goalie"]
                feats.append([g["hd_sv_pct"], g["md_sv_pct"], g["perim_sv_pct"], g["rebound_ctrl"] * 10.0, g["qs_pct"], g["env_xga_60"]])
            else:
                ed = r["edge"]
                feats.append(
                    [
                        r["_off_3y"],
                        r["_def_3y"],
                        r["box"]["p60"],
                        r["spatial"]["slot_pct"],
                        r["spatial"]["avg_dist"],
                        float(ed["max_speed_pct"] or 50.0),
                        float(ed["shot_speed_pct"] or 50.0),
                        float(ed["oz_pct_rank"] or 50.0),
                        r["on_ice"]["oz_pct"],
                    ]
                )
        mat = np.array(feats, dtype=np.float64)
        mu = np.mean(mat, axis=0)
        sd = np.where(np.std(mat, axis=0) > 1e-6, np.std(mat, axis=0), 1.0)
        z = (mat - mu) / sd
        norms = np.linalg.norm(z, axis=1, keepdims=True)
        norms = np.where(norms > 1e-6, norms, 1.0)
        u = z / norms
        cos_mat = u @ u.T

        sigma_war = 1.35 if grp == "G" else 1.75
        qual_idx = [i for i, r in enumerate(sub) if r["_qual"]]
        for i, r in enumerate(sub):
            cands = []
            for j in qual_idx:
                if i == j:
                    continue
                cos_01 = 0.5 * (float(cos_mat[i, j]) + 1.0)
                lvl_01 = math.exp(-0.5 * ((float(wars[i] - wars[j]) / sigma_war) ** 2))
                hybrid = 0.60 * cos_01 + 0.40 * lvl_01
                pct_sim = int(round(max(55.0, min(99.0, 42.0 + 57.0 * hybrid))))
                cands.append((hybrid, pct_sim, sub[j]["name"], sub[j]["team"]))
            cands.sort(key=lambda x: x[0], reverse=True)
            out[int(r["player_id"])] = [{"name": c[2], "team": c[3], "sim": c[1]} for c in cands[:3]]
    return out


def _compute_sustainability(rec: dict[str, Any]) -> dict[str, Any]:
    if rec["pos"] == "G":
        diff_war = rec["season_war_84"] - rec["talent_war_84"]
        if diff_war >= 1.1:
            return {"status": "RUNNING HOT", "tone": "warn", "note": f"+{diff_war:.1f} WAR above 3Y baseline"}
        if diff_war <= -0.9:
            return {"status": "BOUNCEBACK", "tone": "up", "note": f"{diff_war:.1f} WAR below 3Y baseline"}
        return {"status": "SUSTAINABLE", "tone": "ok", "note": "Save profile aligned with 3Y baseline"}

    bx = rec["box"]
    oi = rec["on_ice"]
    sh_diff = bx["sh_pct"] - bx["xsh_pct"]
    gf_diff = oi["gf_pct"] - oi["xgf_pct"]
    war_diff = rec["season_war_84"] - rec["talent_war_84"]
    pdo_delta = (oi["pdo"] - 1.0) * 100.0 if oi["has_nst"] else 0.0
    heat = sh_diff * 0.40 + gf_diff * 0.30 + war_diff * 1.6 + pdo_delta * 0.85
    pdo_prefix = f"PDO {oi['pdo']:.3f} · " if oi["has_nst"] else ""

    if heat >= 4.5:
        return {"status": "RUNNING HOT", "tone": "warn", "note": f"{pdo_prefix}SH% {sh_diff:+.1f}% vs xSH · GF% {gf_diff:+.1f}% vs xGF%"}
    if heat <= -4.5:
        return {"status": "BOUNCEBACK", "tone": "up", "note": f"{pdo_prefix}SH% {sh_diff:+.1f}% vs xSH · Positive regression due"}
    return {"status": "SUSTAINABLE", "tone": "ok", "note": f"{pdo_prefix}Underlying xG ({oi['xgf_pct']:.1f}%) supports output"}


def _usage_quadrant_label(qoc_pct: int, oz_pct: float) -> str:
    if qoc_pct >= 55 and oz_pct >= 52.0:
        return "TOP-LINE WORKHORSE"
    if qoc_pct >= 55 and oz_pct < 52.0:
        return "SHUTDOWN MATCHUP"
    if qoc_pct < 55 and oz_pct >= 52.0:
        return "OFFENSIVE SHELTERED"
    return "DEPTH / SUPPORT"


def _g_vs_avg_from_pct(pct: int | None, scale_goals: float) -> tuple[float | None, str | None]:
    """
    Convertit le percentile d'un domaine en Buts au-dessus/dessous de la moyenne NHL (G vs AVG).
    Garantit un alignement signe/couleur à 100 % : >50 = positif (+G), <50 = négatif (-G), 50 = 0.0 G.
    """
    if pct is None:
        return None, None
    # Transformation inverse-normale approchée (probit) bornée à [-2.3, +2.3] écarts-types
    p = max(0.01, min(0.99, pct / 100.0))
    z = max(-2.3, min(2.3, math.sqrt(2.0) * _erfinv_approx(2.0 * p - 1.0)))
    g_val = round(z * scale_goals, 1)
    if abs(g_val) < 0.05:
        g_val = 0.0
    lbl = f"{g_val:+.1f} G" if g_val != 0.0 else "0.0 G"
    return g_val, lbl


def _erfinv_approx(x: float) -> float:
    a = 0.147
    sgn = -1.0 if x < 0 else 1.0
    ln = math.log(max(1e-9, 1.0 - x * x))
    t1 = 2.0 / (math.pi * a) + ln / 2.0
    t2 = ln / a
    return sgn * math.sqrt(max(0.0, math.sqrt(max(0.0, t1 * t1 - t2)) - t1))


def _weighted_avg_pct(pairs: list[tuple[int | None, float]]) -> int | None:
    num = den = 0.0
    for val, w in pairs:
        if val is not None:
            num += float(val) * w
            den += w
    if den <= 0:
        return None
    return _clamp_pct(num / den)


def _build_12_domains_v8(rec: dict[str, Any], p: dict[str, int | None]) -> list[dict[str, Any]]:
    """
    Matrice V8 (4 Domaines × 3 Sous-Indices = 12 notes 1–99) :
      - Zéro doublon avec NHL EDGE (patineurs) ni avec le panneau droit (gardiens).
      - Défense honnête centrée sur RAPM DEF isolé (55 %) + Slot Protection (25 %) + Puck Mgmt (20 %).
      - Badge G vs AVG (+X.X G / -X.X G) strictement cohérent avec la note.
    """
    if rec["pos"] == "G":
        g = rec["goalie"]
        ed = rec["edge"]
        d1 = _weighted_avg_pct([(p["war"], 0.45), (p["gsax"], 0.30), (p["sv_pct"], 0.25)])
        d2 = _weighted_avg_pct([(p["hd_sv"], 0.45), (p["md_sv"], 0.25), (p["perim_sv"], 0.30)])
        d3 = _weighted_avg_pct([(p["rebound"], 0.40), (p["g_rush_sv"], 0.30), (p["g_close_sv"], 0.30)])
        d4 = _weighted_avg_pct([(p["g_ev"], 0.40), (p["g_pk"], 0.30), (p["consistency"], 0.30)])

        g1, l1 = _g_vs_avg_from_pct(d1, 9.0)
        g2, l2 = _g_vs_avg_from_pct(d2, 7.0)
        g3, l3 = _g_vs_avg_from_pct(d3, 5.5)
        g4, l4 = _g_vs_avg_from_pct(d4, 6.0)

        return [
            {
                "key": "stopping",
                "title": "SHOT-STOPPING (3Y)",
                "avg_pct": d1,
                "vs_avg_goals": g1,
                "vs_avg_label": l1,
                "items": [
                    {"key": "war3y", "label": "3Y True Talent", "pct": p["war"], "detail": f"{rec['talent_war_84']:+.2f} WAR"},
                    {"key": "gsax", "label": "Season GSAx", "pct": p["gsax"], "detail": f"{g['gsax_raw']:+.1f}"},
                    {"key": "sv", "label": "All-Sit SV%", "pct": p["sv_pct"], "detail": f"{g['sv_pct']:.3f}"},
                ],
            },
            {
                "key": "zones",
                "title": "ZONE COVERAGE",
                "avg_pct": d2,
                "vs_avg_goals": g2,
                "vs_avg_label": l2,
                "items": [
                    {"key": "hd", "label": "Crease & Slot", "pct": p["hd_sv"], "detail": f"{g['hd_sv_pct']:.1f}%"},
                    {"key": "md", "label": "High Slot", "pct": p["md_sv"], "detail": f"{g['md_sv_pct']:.1f}%"},
                    {"key": "perim", "label": "Perimeter & Pt", "pct": p["perim_sv"], "detail": f"{g['perim_sv_pct']:.1f}%"},
                ],
            },
            {
                "key": "tech",
                "title": "TECHNICAL & PRESSURE",
                "avg_pct": d3,
                "vs_avg_goals": g3,
                "vs_avg_label": l3,
                "items": [
                    {"key": "reb", "label": "Rebound Ctrl", "pct": p["rebound"], "detail": f"{g['rebound_ctrl'] * 100:+.0f}%"},
                    {"key": "rush", "label": "Rush & Clean", "pct": p["g_rush_sv"], "detail": f"{g['rush_sv_pct']:.1f}%"},
                    {"key": "close", "label": "Close ±1 SV%", "pct": p["g_close_sv"], "detail": f"{g['close_sv_pct']:.1f}%"},
                ],
            },
            {
                "key": "situational",
                "title": "SITUATIONAL & FORM",
                "avg_pct": d4,
                "vs_avg_goals": g4,
                "vs_avg_label": l4,
                "items": [
                    {"key": "ev5", "label": "5v5 Goaltending", "pct": p["g_ev"], "detail": f"{g['ev_sv_pct']:.3f}" if g["ev_sv_pct"] > 0 else "—"},
                    {"key": "pk", "label": "PK Goaltending", "pct": p["g_pk"], "detail": f"{g['pk_sv_pct']:.3f}" if g["pk_sv_pct"] > 0 else "—"},
                    {
                        "key": "cons",
                        "label": "Consistency",
                        "pct": p["consistency"],
                        "detail": f"QS {g['qs_pct']:.0f}% · >900 {ed['g_above_900']:.0f}%" if ed["g_above_900"] is not None else f"QS {g['qs_pct']:.0f}%",
                    },
                ],
            },
        ]

    bx = rec["box"]
    oi = rec["on_ice"]
    mc = rec["micro"]
    rp = rec["rapm"]
    pos = rec["pos"]

    d_off = _weighted_avg_pct([(p["d_playdrive"], 0.40), (p["d_creation"], 0.35), (p["d_finishing"], 0.25)])
    d_def = _weighted_avg_pct([(p["d_rapm_def"], 0.55), (p["d_slot_def"], 0.25), (p["d_puck"], 0.20)])
    d_prod = _weighted_avg_pct([(p["p60"], 0.40), (p["d_ixg60"], 0.30), (p["d_p1_60"], 0.30)])
    d_st = _weighted_avg_pct([(p["pp"], 0.40), (p["pk"], 0.30), (p["pen"], 0.30)])

    g_off, l_off = _g_vs_avg_from_pct(d_off, 10.5)
    g_def, l_def = _g_vs_avg_from_pct(d_def, 7.0)
    g_prod, l_prod = _g_vs_avg_from_pct(d_prod, 9.5)
    g_st, l_st = _g_vs_avg_from_pct(d_st, 4.5)

    role_sub = (
        f"PEN {mc['pen_net']:+d} · FO {mc['fo_pct']:.0f}%"
        if (pos == "C" and mc["fo_pct"] > 0)
        else (f"PEN {mc['pen_net']:+d} · BH {mc['blk_hit_60']:.1f}" if pos == "D" else f"PEN {mc['pen_drawn']}/{mc['pen_taken']} ({mc['pen_net']:+d})")
    )

    return [
        {
            "key": "offense",
            "title": "OFFENSIVE ENGINE",
            "avg_pct": d_off,
            "vs_avg_goals": g_off,
            "vs_avg_label": l_off,
            "items": [
                {"key": "playdrive", "label": "5v5 Playdriving", "pct": p["d_playdrive"], "detail": f"xGF {oi['xgf_pct']:.1f}% ({oi['rel_xgf_pct']:+.1f})"},
                {"key": "creation", "label": "Chance Creation", "pct": p["d_creation"], "detail": f"iHDCF {bx['ihdcf60']:.1f}/60"},
                {"key": "finishing", "label": "Finishing (3Y)", "pct": p["d_finishing"], "detail": f"G−xG {bx['g_minus_xg']:+.1f}"},
            ],
        },
        {
            "key": "defense",
            "title": "ISOLATED DEFENSE",
            "avg_pct": d_def,
            "vs_avg_goals": g_def,
            "vs_avg_label": l_def,
            "items": [
                {"key": "rapm_def", "label": "Isolated RAPM", "pct": p["d_rapm_def"], "detail": f"DEF {(rp['def_60'] or 0.0):+.2f} xG/60"},
                {"key": "slot_def", "label": "Slot Protection", "pct": p["d_slot_def"], "detail": f"HDCA {oi['hdca_60']:.1f}/60"},
                {"key": "puck", "label": "Puck Mgmt", "pct": p["d_puck"], "detail": f"TK {mc['takeaways']}/dGV {mc['dz_giveaways']}"},
            ],
        },
        {
            "key": "production",
            "title": "PRODUCTION & THREAT",
            "avg_pct": d_prod,
            "vs_avg_goals": g_prod,
            "vs_avg_label": l_prod,
            "items": [
                {"key": "p60", "label": "Scoring Rate", "pct": p["p60"], "detail": f"{bx['p60']:.2f} P/60"},
                {"key": "ixg60", "label": "Shot Threat", "pct": p["d_ixg60"], "detail": f"{bx['ixg60']:.2f} ixG/60"},
                {"key": "p1_60", "label": "Primary Pts/60", "pct": p["d_p1_60"], "detail": f"{bx['p1_60']:.2f} (A1 {mc['a1_share']}%)"},
            ],
        },
        {
            "key": "special",
            "title": "SPECIAL TEAMS & DISC",
            "avg_pct": d_st,
            "vs_avg_goals": g_st,
            "vs_avg_label": l_st,
            "items": [
                {"key": "pp", "label": "Power Play", "pct": p["pp"], "detail": f"{oi['toi_pp']:.0f}m · {oi['pp_xgf_60']:.1f}" if (p["pp"] is not None and oi["pp_xgf_60"] > 0) else (f"{oi['toi_pp']:.0f}m" if p["pp"] is not None else "<15m")},
                {"key": "pk", "label": "Penalty Kill", "pct": p["pk"], "detail": f"{oi['toi_pk']:.0f}m · {oi['pk_xga_60']:.1f}" if (p["pk"] is not None and oi["pk_xga_60"] > 0) else (f"{oi['toi_pk']:.0f}m" if p["pk"] is not None else "<15m")},
                {"key": "disc", "label": "Discipline", "pct": p["pen"], "detail": role_sub},
            ],
        },
    ]


def _build_6_pillars_v8(rec: dict[str, Any], domains: list[dict[str, Any]], p: dict[str, int | None]) -> list[dict[str, Any]]:
    """6 axes 100 % synchronisés avec les domaines V8 (aucune contradiction possible)."""
    if rec["pos"] == "G":
        return [
            {"key": "stopping", "short": "STOP", "label": "Shot-Stopping", "pct": domains[0]["avg_pct"], "metric_line": ""},
            {"key": "slot", "short": "SLOT", "label": "Slot / HD", "pct": p["hd_sv"], "metric_line": ""},
            {"key": "perimeter", "short": "PERIM", "label": "Perimeter", "pct": p["perim_sv"], "metric_line": ""},
            {"key": "rebound", "short": "REB", "label": "Rebound Ctrl", "pct": p["rebound"], "metric_line": ""},
            {"key": "consistency", "short": "CONS", "label": "Consistency", "pct": p["consistency"], "metric_line": ""},
            {"key": "situational", "short": "SIT", "label": "5v5 / PK", "pct": domains[3]["avg_pct"], "metric_line": ""},
        ]

    ed = rec["edge"]
    edge_avg = _weighted_avg_pct([(ed["max_speed_pct"], 0.40), (ed["bursts_20_pct"], 0.30), (ed["oz_pct_rank"], 0.30)])
    return [
        {"key": "offense", "short": "OFF", "label": "Offense", "pct": domains[0]["avg_pct"], "metric_line": ""},
        {"key": "defense", "short": "DEF", "label": "Defense", "pct": domains[1]["avg_pct"], "metric_line": ""},
        {"key": "production", "short": "PROD", "label": "Production", "pct": domains[2]["avg_pct"], "metric_line": ""},
        {"key": "transition", "short": "EDGE", "label": "Skating / EDGE", "pct": edge_avg, "metric_line": ""},
        {"key": "special", "short": "ST", "label": "Special Teams", "pct": p["pillar_st"], "metric_line": ""},
        {"key": "discipline", "short": "DISC", "label": "Discipline", "pct": p["pen"], "metric_line": ""},
    ]


def _build_scouting_dna_v8(rec: dict[str, Any], domains: list[dict[str, Any]], pillars: list[dict[str, Any]]) -> tuple[list[str], list[str], str]:
    strengths: list[str] = []
    watchouts: list[str] = []
    dmap = {d["key"]: d["avg_pct"] for d in domains}
    pmap = {pl_i["key"]: pl_i["pct"] for pl_i in pillars}
    dget = lambda k: dmap[k] if dmap.get(k) is not None else -1
    pget = lambda k: pmap[k] if pmap.get(k) is not None else -1

    if rec["pos"] == "G":
        if dget("stopping") >= 82:
            strengths.append("ELITE SHOT-STOPPER")
        if pget("slot") >= 74:
            strengths.append("STRONG SLOT WALL")
        if pget("rebound") >= 75:
            strengths.append("ELITE REBOUND CTRL")
        if pget("consistency") >= 75 and len(strengths) < 3:
            strengths.append("HIGH CONSISTENCY")
        if 0 <= pget("slot") <= 28:
            watchouts.append("SLOT EXPOSURE")
        if 0 <= pget("rebound") <= 25:
            watchouts.append("REBOUND LEAKS")
        g = rec["goalie"]
        verdict = (
            f"3Y True Talent {rec['talent_war_84']:+.1f} WAR ({rec['ovr']} OVR, {rec['war_pct']}th pct) · "
            f"{g['hd_sv_pct']:.1f}% Slot SV% and {g['rebound_ctrl'] * 100:+.0f}% rebound control."
        )
        return strengths[:3], watchouts[:2], verdict

    if dget("offense") >= 85:
        strengths.append("ELITE OFFENSIVE ENGINE")
    if dget("defense") >= 80:
        strengths.append("SHUTDOWN ISOLATED DEF")
    if pget("transition") >= 85:
        strengths.append("ELITE SKATING / EDGE")
    if dget("production") >= 85 and len(strengths) < 3:
        strengths.append("HIGH-RATE SCORER")
    if pget("special") >= 85 and len(strengths) < 3:
        strengths.append("SPECIAL TEAMS WEAPON")

    if 0 <= dget("defense") <= 30:
        watchouts.append("D-ZONE EXPOSURE")
    if 0 <= pget("discipline") <= 22:
        watchouts.append("PENALTY RISK")
    if 0 <= pget("transition") <= 28 and len(watchouts) < 2:
        watchouts.append("BELOW-AVG FOOTSPEED")

    oi = rec["on_ice"]
    hd_txt = f" · {oi['hdcf_pct']:.1f}% HDCF" if oi["has_nst"] else ""
    verdict = (
        f"Ranks {rec['war_pct']}th pct among {rec['pos']} ({rec['ovr']} OVR ±{rec['ovr_ci']}) · "
        f"{oi['xgf_pct']:.1f}% 5v5 xGF ({oi['rel_xgf_pct']:+.1f}% Rel{hd_txt}) in {oi['usage_label'].lower()} role."
    )
    return strengths[:3], watchouts[:2], verdict


def build_player_cards_artifact(season: str = SEASON_ID) -> dict[str, Any]:
    season_dir = DATA_LAKE_DIR / season
    hist_dir = DATA_LAKE_DIR / "history"

    war_df = pl.read_parquet(season_dir / "war_valuations.parquet")
    rapm_df = pl.read_parquet(season_dir / "rapm_5v5.parquet")
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    stints_df = pl.read_parquet(season_dir / "stints_xg.parquet")
    meta_df = pl.read_parquet(season_dir / "player_meta.parquet") if (season_dir / "player_meta.parquet").exists() else pl.DataFrame()
    cap_df = pl.read_parquet(season_dir / "cap_hits.parquet") if (season_dir / "cap_hits.parquet").exists() else pl.DataFrame()

    nst_sk_map: dict[int, dict[str, Any]] = {}
    if (season_dir / "nst_skaters_5v5.parquet").exists():
        for r in pl.read_parquet(season_dir / "nst_skaters_5v5.parquet").iter_rows(named=True):
            nst_sk_map[int(r["player_id"])] = r
    nst_g_map: dict[int, dict[str, Any]] = {}
    if (season_dir / "nst_goalies.parquet").exists():
        for r in pl.read_parquet(season_dir / "nst_goalies.parquet").iter_rows(named=True):
            nst_g_map[int(r["player_id"])] = r

    mp_all, mp_5v5, _mp_pp, _mp_pk = _load_mp_index(season_dir / "moneypuck_skaters.parquet")
    mp_g_all, mp_g_5v5, mp_g_pk = _load_mp_goalies_by_sit(season_dir / "moneypuck_goalies.parquet")

    edge_sk_map: dict[int, dict[str, Any]] = {}
    if (season_dir / "edge_skaters.parquet").exists():
        for r in pl.read_parquet(season_dir / "edge_skaters.parquet").iter_rows(named=True):
            edge_sk_map[int(r["player_id"])] = r
    edge_g_map: dict[int, dict[str, Any]] = {}
    if (season_dir / "edge_goalies.parquet").exists():
        for r in pl.read_parquet(season_dir / "edge_goalies.parquet").iter_rows(named=True):
            edge_g_map[int(r["player_id"])] = r

    # Matching contrats robuste : par player_id + fallback par nom normalisé
    cap_by_pid: dict[int, dict[str, Any]] = {}
    cap_by_name: dict[str, dict[str, Any]] = {}
    if cap_df.height > 0:
        cap_cols = set(cap_df.columns)
        nm_col = next((c for c in ("name", "player", "player_name") if c in cap_cols), None)
        for r in cap_df.iter_rows(named=True):
            if r.get("player_id") is not None:
                cap_by_pid[int(r["player_id"])] = r
            if nm_col and r.get(nm_col):
                cap_by_name[_norm_name(str(r[nm_col]))] = r

    sk_cur_wars = war_df.filter(pl.col("pos") != "G")["war_84"].to_numpy()
    ref_mu = float(np.mean(sk_cur_wars)) if len(sk_cur_wars) else 0.7
    ref_sd = max(0.4, float(np.std(sk_cur_wars))) if len(sk_cur_wars) else 1.2

    hist_2024 = _estimate_hist_profile_from_mp(
        hist_dir / "moneypuck_skaters_2024.parquet",
        hist_dir / "moneypuck_goalies_2024.parquet",
        ref_mu,
        ref_sd,
    )
    hist_2025 = _estimate_hist_profile_from_mp(
        hist_dir / "moneypuck_skaters_2025.parquet",
        hist_dir / "moneypuck_goalies_2025.parquet",
        ref_mu,
        ref_sd,
    )

    rapm_map = {int(r["player_id"]): r for r in rapm_df.iter_rows(named=True)}
    meta_map = {int(r["player_id"]): r for r in meta_df.iter_rows(named=True)} if meta_df.height > 0 else {}
    war_lookup = {int(r["player_id"]): float(r["war_84"]) for r in war_df.iter_rows(named=True)}
    name_lookup = {int(r["player_id"]): str(r["name"]) for r in war_df.iter_rows(named=True)}
    team_lookup = {int(r["player_id"]): str(r["team"]) for r in war_df.iter_rows(named=True)}

    # 1. Stints 5v5 : Splits Score-State + WOWY + QoC/QoT + Totaux d'équipe (pour WITH vs WITHOUT)
    st_cols = list(stints_df.columns)
    st_low = {c.lower(): c for c in st_cols}
    has_ha_score = "home_score" in st_low and "away_score" in st_low
    score_col = next(
        (c for c in st_cols if any(tok in c.lower() for tok in ("score_state", "score_diff", "home_diff", "goal_diff", "score_margin"))),
        None,
    )

    sel_st = [
        "duration_sec", "is_5v5", "home_skater_count", "away_skater_count",
        "home_goalie", "away_goalie", "home_skaters", "away_skaters",
        "home_zone_start", "home_xgf", "away_xgf", "home_cf", "away_cf", "home_gf", "away_gf",
    ]
    if has_ha_score:
        sel_st.extend([st_low["home_score"], st_low["away_score"]])
    elif score_col:
        sel_st.append(score_col)

    oi_acc: dict[int, dict[str, float]] = defaultdict(
        lambda: {
            "toi5_sec": 0.0, "pp_sec": 0.0, "pk_sec": 0.0,
            "xgf": 0.0, "xga": 0.0, "cf": 0.0, "ca": 0.0, "gf": 0.0, "ga": 0.0,
            "c_xgf": 0.0, "c_xga": 0.0,
            "lead_xgf": 0.0, "lead_xga": 0.0,
            "tied_xgf": 0.0, "tied_xga": 0.0,
            "trail_xgf": 0.0, "trail_xga": 0.0,
            "oz": 0.0, "dz": 0.0, "qoc_num": 0.0, "qot_num": 0.0,
        }
    )
    team_5v5_acc: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])  # [sec, xgf, xga]
    pair_acc: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    goalie_env_acc: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])

    for r in stints_df.filter(pl.col("duration_sec") > 0).select(sel_st).iter_rows():
        dur = float(r[0])
        is_5v5 = bool(r[1])
        h_cnt, a_cnt = int(r[2]), int(r[3])
        h_g, a_g = r[4], r[5]
        h_sk, a_sk = [int(x) for x in r[6]], [int(x) for x in r[7]]
        hz = str(r[8] or "F")
        h_xg, a_xg = float(r[9]), float(r[10])
        h_cf, a_cf = float(r[11]), float(r[12])
        h_gf, a_gf = float(r[13]), float(r[14])

        if has_ha_score:
            h_diff = int(r[15] or 0) - int(r[16] or 0)
        elif score_col:
            h_diff = _parse_home_score_diff(r[15])
        else:
            h_diff = 0
        is_close = abs(h_diff) <= 1

        if h_g is not None:
            ge = goalie_env_acc[int(h_g)]
            ge[0] += dur
            ge[1] += a_xg
        if a_g is not None:
            ge = goalie_env_acc[int(a_g)]
            ge[0] += dur
            ge[1] += h_xg

        if is_5v5 and h_sk and a_sk:
            h_tm = next((team_lookup[p] for p in h_sk if p in team_lookup), "")
            a_tm = next((team_lookup[p] for p in a_sk if p in team_lookup), "")
            if h_tm:
                t5 = team_5v5_acc[h_tm]
                t5[0] += dur
                t5[1] += h_xg
                t5[2] += a_xg
            if a_tm:
                t5 = team_5v5_acc[a_tm]
                t5[0] += dur
                t5[1] += a_xg
                t5[2] += h_xg

            h_wars = [war_lookup.get(p, 0.0) for p in h_sk]
            a_wars = [war_lookup.get(p, 0.0) for p in a_sk]
            h_mean = sum(h_wars) / len(h_wars)
            a_mean = sum(a_wars) / len(a_wars)

            for idx_p, pid in enumerate(h_sk):
                d = oi_acc[pid]
                d["toi5_sec"] += dur
                d["xgf"] += h_xg
                d["xga"] += a_xg
                d["cf"] += h_cf
                d["ca"] += a_cf
                d["gf"] += h_gf
                d["ga"] += a_gf
                if is_close:
                    d["c_xgf"] += h_xg
                    d["c_xga"] += a_xg
                if h_diff > 0:
                    d["lead_xgf"] += h_xg
                    d["lead_xga"] += a_xg
                elif h_diff < 0:
                    d["trail_xgf"] += h_xg
                    d["trail_xga"] += a_xg
                else:
                    d["tied_xgf"] += h_xg
                    d["tied_xga"] += a_xg
                d["qoc_num"] += a_mean * dur
                if len(h_sk) > 1:
                    d["qot_num"] += ((sum(h_wars) - h_wars[idx_p]) / (len(h_sk) - 1)) * dur
                if hz == "O":
                    d["oz"] += 1.0
                elif hz == "D":
                    d["dz"] += 1.0
                for mate in h_sk:
                    if mate != pid:
                        pa = pair_acc[pid][mate]
                        pa[0] += dur
                        pa[1] += h_xg
                        pa[2] += a_xg

            for idx_p, pid in enumerate(a_sk):
                d = oi_acc[pid]
                d["toi5_sec"] += dur
                d["xgf"] += a_xg
                d["xga"] += h_xg
                d["cf"] += a_cf
                d["ca"] += h_cf
                d["gf"] += a_gf
                d["ga"] += h_gf
                if is_close:
                    d["c_xgf"] += a_xg
                    d["c_xga"] += h_xg
                if h_diff < 0:
                    d["lead_xgf"] += a_xg
                    d["lead_xga"] += h_xg
                elif h_diff > 0:
                    d["trail_xgf"] += a_xg
                    d["trail_xga"] += h_xg
                else:
                    d["tied_xgf"] += a_xg
                    d["tied_xga"] += h_xg
                d["qoc_num"] += h_mean * dur
                if len(a_sk) > 1:
                    d["qot_num"] += ((sum(a_wars) - a_wars[idx_p]) / (len(a_sk) - 1)) * dur
                if hz == "D":
                    d["oz"] += 1.0
                elif hz == "O":
                    d["dz"] += 1.0
                for mate in a_sk:
                    if mate != pid:
                        pa = pair_acc[pid][mate]
                        pa[0] += dur
                        pa[1] += a_xg
                        pa[2] += h_xg

        elif h_g is not None and a_g is not None and h_cnt != a_cnt:
            if h_cnt > a_cnt:
                for pid in h_sk:
                    oi_acc[pid]["pp_sec"] += dur
                for pid in a_sk:
                    oi_acc[pid]["pk_sec"] += dur
            else:
                for pid in a_sk:
                    oi_acc[pid]["pp_sec"] += dur
                for pid in h_sk:
                    oi_acc[pid]["pk_sec"] += dur

    # 2. Shots : Géographie + Finition par zone + Forme glissante 10 GP
    sh_cols = list(shots_df.columns)
    sh_low = {c.lower(): c for c in sh_cols}
    st_type_col = next((c for c in ("shot_type", "shot_type_raw", "shotType") if c in sh_cols), None)
    reb_col = next((sh_low[k] for k in ("is_rebound", "rebound", "shot_rebound") if k in sh_low), None)
    rush_col = next((sh_low[k] for k in ("is_rush", "rush", "shot_rush") if k in sh_low), None)
    rr_col = next((sh_low[k] for k in ("is_royal_road", "royal_road", "is_cross_ice", "cross_ice") if k in sh_low), None)
    sh_score_col = next((sh_low[k] for k in ("score_state", "score_diff", "home_score_diff") if k in sh_low), None)
    has_gid_col = "game_id" in sh_cols

    sel_sh = ["shooter_id", "goalie_id", "is_goal", "is_empty_net", "type_key", "x_norm", "y_norm", "xg_raw"]
    opt_idx: dict[str, int] = {}
    for key_opt, col_opt in (
        ("stype", st_type_col),
        ("gid", "game_id" if has_gid_col else None),
        ("reb", reb_col),
        ("rush", rush_col),
        ("rr", rr_col),
        ("sdiff", sh_score_col),
    ):
        if col_opt:
            opt_idx[key_opt] = len(sel_sh)
            sel_sh.append(col_opt)

    skater_shots: dict[int, list[list[Any]]] = defaultdict(list)
    skater_spatial: dict[int, dict[str, float]] = defaultdict(
        lambda: {"ixg": 0.0, "non_en_g": 0.0, "en_g": 0.0, "fenwick": 0.0, "slot": 0.0, "hd": 0.0, "dist_sum": 0.0, "rr_cnt": 0.0, "rush_cnt": 0.0, "reb_cnt": 0.0}
    )
    skater_zone_fin: dict[int, dict[str, list[float]]] = defaultdict(
        lambda: {"slot": [0.0, 0.0, 0.0], "flanks": [0.0, 0.0, 0.0], "point": [0.0, 0.0, 0.0]}
    )
    skater_game_log: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    skater_shot_types: dict[int, dict[str, int]] = defaultdict(lambda: {"wrist": 0, "slap": 0, "snap": 0, "other": 0})
    goalie_ga_types: dict[int, dict[str, int]] = defaultdict(lambda: {"wrist": 0, "slap": 0, "snap": 0, "other": 0})

    zone_names = ("crease", "inner_slot", "high_slot", "left_flank", "right_flank", "point")
    lg_zone_sog: dict[str, float] = {z: 0.0 for z in zone_names}
    lg_zone_g: dict[str, float] = {z: 0.0 for z in zone_names}
    g_zone_sog: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in zone_names})
    g_zone_g: dict[int, dict[str, float]] = defaultdict(lambda: {z: 0.0 for z in zone_names})
    goalie_tot: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    goalie_special: dict[int, dict[str, list[float]]] = defaultdict(lambda: {"rush": [0.0, 0.0], "reb": [0.0, 0.0], "close": [0.0, 0.0]})
    goalie_game_log: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))

    def _bucket_st(s: str) -> str:
        if "wrist" in s:
            return "wrist"
        if "slap" in s:
            return "slap"
        if "snap" in s:
            return "snap"
        return "other"

    for r in shots_df.select(sel_sh).iter_rows():
        sid, gid = r[0], r[1]
        is_g = bool(r[2])
        is_en = bool(r[3])
        is_sog = str(r[4]) in ("goal", "shot-on-goal")
        xn, yn, xg = float(r[5]), float(r[6]), float(r[7])
        stype = str(r[opt_idx["stype"]] or "").lower() if "stype" in opt_idx else ""
        game_id_v = int(r[opt_idx["gid"]] or 0) if "gid" in opt_idx else 0
        is_reb = bool(r[opt_idx["reb"]]) if "reb" in opt_idx else False
        is_rush = bool(r[opt_idx["rush"]]) if "rush" in opt_idx else False
        is_rr = bool(r[opt_idx["rr"]]) if "rr" in opt_idx else False
        sh_close = abs(_parse_home_score_diff(r[opt_idx["sdiff"]])) <= 1 if "sdiff" in opt_idx else True

        if is_en:
            if sid is not None and is_g:
                skater_spatial[int(sid)]["en_g"] += 1.0
            continue

        dist = math.hypot(89.0 - xn, yn)
        in_slot = xn >= 69.0 and abs(yn) <= 15.0

        if sid is not None:
            p = int(sid)
            sp = skater_spatial[p]
            sp["ixg"] += xg
            sp["non_en_g"] += 1.0 if is_g else 0.0
            sp["fenwick"] += 1.0
            if in_slot:
                sp["slot"] += 1.0
            if xg >= 0.15:
                sp["hd"] += 1.0
            if is_rr:
                sp["rr_cnt"] += 1.0
            if is_rush:
                sp["rush_cnt"] += 1.0
            if is_reb:
                sp["reb_cnt"] += 1.0
            sp["dist_sum"] += dist

            if xn >= 25.0:
                skater_shots[p].append([round(xn, 1), round(yn, 1), round(xg, 3), 1 if is_g else 0, 1 if is_sog else 0])
                fz = "slot" if (xn >= 54.0 and abs(yn) <= 16.0) else ("flanks" if xn >= 54.0 else "point")
                zb = skater_zone_fin[p][fz]
                zb[0] += 1.0
                zb[1] += 1.0 if is_g else 0.0
                zb[2] += xg

            if game_id_v > 0:
                sgl = skater_game_log[p][game_id_v]
                sgl[0] += xg
                if is_g:
                    sgl[1] += 1.0
                if is_sog:
                    sgl[2] += 1.0
            skater_shot_types[p][_bucket_st(stype)] += 1

        if gid is not None:
            gp_id = int(gid)
            goalie_tot[gp_id][0] += xg
            goalie_tot[gp_id][1] += 1.0 if is_g else 0.0
            if game_id_v > 0:
                glg = goalie_game_log[gp_id][game_id_v]
                glg[2] += xg
                if is_sog:
                    glg[0] += 1.0
                if is_g:
                    glg[1] += 1.0
            if is_g:
                goalie_ga_types[gp_id][_bucket_st(stype)] += 1
            if is_sog:
                if in_slot:
                    goalie_tot[gp_id][2] += 1.0
                gs = goalie_special[gp_id]
                if is_rush or is_rr:
                    gs["rush"][0] += 1.0
                    gs["rush"][1] += 1.0 if is_g else 0.0
                if is_reb:
                    gs["reb"][0] += 1.0
                    gs["reb"][1] += 1.0 if is_g else 0.0
                if sh_close:
                    gs["close"][0] += 1.0
                    gs["close"][1] += 1.0 if is_g else 0.0
                if xn >= 25.0:
                    z = _classify_shot_zone(xn, yn)
                    lg_zone_sog[z] += 1.0
                    lg_zone_g[z] += 1.0 if is_g else 0.0
                    g_zone_sog[gp_id][z] += 1.0
                    g_zone_g[gp_id][z] += 1.0 if is_g else 0.0

    lg_zone_sv = {z: round(100.0 * (1.0 - lg_zone_g[z] / max(1.0, lg_zone_sog[z])), 1) for z in zone_names}
    lg_hd_sv = round(100.0 * (1.0 - (lg_zone_g["crease"] + lg_zone_g["inner_slot"]) / max(1.0, lg_zone_sog["crease"] + lg_zone_sog["inner_slot"])), 1)
    lg_md_sv = lg_zone_sv["high_slot"]
    lg_perim_sv = round(
        100.0
        * (
            1.0
            - (lg_zone_g["left_flank"] + lg_zone_g["right_flank"] + lg_zone_g["point"])
            / max(1.0, lg_zone_sog["left_flank"] + lg_zone_sog["right_flank"] + lg_zone_sog["point"])
        ),
        1,
    )

    tot_toi5_hrs_lg = sum(v["toi5_sec"] for v in oi_acc.values()) / 3600.0
    lg_cf_60 = (sum(v["cf"] for v in oi_acc.values()) / max(1.0, tot_toi5_hrs_lg)) if tot_toi5_hrs_lg > 10 else 56.0
    lg_ca_60 = (sum(v["ca"] for v in oi_acc.values()) / max(1.0, tot_toi5_hrs_lg)) if tot_toi5_hrs_lg > 10 else 56.0

    # 3. Assemblage des profils V8
    records: list[dict[str, Any]] = []
    for row in war_df.iter_rows(named=True):
        pid = int(row["player_id"])
        nm_full = str(row["name"])
        tm_code = str(row["team"])
        pos = str(row["pos"])
        grp = _pos_group(pos)
        is_g = pos == "G"

        m = meta_map.get(pid, {})
        rapm = rapm_map.get(pid, {})
        oi = oi_acc.get(pid, {})
        mp_a = mp_all.get(pid, {})
        mp_5 = mp_5v5.get(pid, {})
        mp_g = mp_g_all.get(pid, {})
        mp_g5 = mp_g_5v5.get(pid, {})
        mp_gpk = mp_g_pk.get(pid, {})
        es = edge_sk_map.get(pid, {})
        eg = edge_g_map.get(pid, {})
        cap_rec = cap_by_pid.get(pid) or cap_by_name.get(_norm_name(nm_full)) or {}
        nst_sk = nst_sk_map.get(pid, {})
        nst_g = nst_g_map.get(pid, {})
        has_nst = bool(nst_sk) and not is_g

        gp = int(m.get("gp") or _col_ci(mp_a, "games_played") or _col_ci(mp_g, "games_played") or 0)
        age = int(m.get("age") or row["age"])
        toi5_sec_raw = float(oi.get("toi5_sec", 0.0))
        toi5_min = toi5_sec_raw / 60.0
        pp_min = float(oi.get("pp_sec", 0.0)) / 60.0
        pk_min = float(oi.get("pk_sec", 0.0)) / 60.0
        toi5_hrs = max(0.25, toi5_min / 60.0)
        total_toi_hrs = (
            max(0.05, (gp * float(m.get("toi_pg_min") or 0.0)) / 60.0)
            if gp > 0
            else max(0.05, (toi5_min + pp_min + pk_min) / 60.0)
        )

        season_war = float(row["war_84"])
        cur_rel = min(1.0, (gp / 30.0) if not is_g else (gp / 22.0))
        h25 = hist_2025.get(pid)
        h24 = hist_2024.get(pid)

        talent_war = round(_blend_3y(season_war, cur_rel, h25, h24, "war"), 2)
        hist_cnt = int(h25 is not None) + int(h24 is not None)
        ci_factor = 0.78 if hist_cnt == 2 else (0.88 if hist_cnt == 1 else 1.05)
        ovr_ci = round(max(0.8, min(9.5, float(row["ovr_ci"]) * ci_factor)), 1)

        market_val = _fair_value_v8(talent_war, is_goalie=is_g)
        proj = _project_future_war(talent_war, pos, age, ovr_ci)
        trend_delta = round(season_war - float(h25["war"]), 2) if h25 is not None else 0.0

        cap_hit = round(float(cap_rec.get("cap_hit_m") or row["cap_hit_m"] or 0.0), 2)
        surplus = round(market_val - cap_hit, 2) if cap_hit > 0 else 0.0
        fv_27 = _fair_value_v8(proj["p27"], is_g)
        fv_28 = _fair_value_v8(proj["p28"], is_g)
        val_3y = round(market_val + fv_27 + fv_28, 1)
        years_left = int(cap_rec.get("years_left") or 0)
        cap_3y = round(cap_hit * min(3, max(1, years_left)), 1) if cap_hit > 0 else 0.0
        surplus_3y = round(val_3y - cap_hit * 3.0, 1) if cap_hit > 0 else 0.0

        yearly_contract = []
        for idx_y, (s_lbl, fv_y) in enumerate([("26–27", market_val), ("27–28", fv_27), ("28–29", fv_28)]):
            signed = cap_hit > 0 and idx_y < max(1, years_left)
            ch_y = cap_hit if signed else 0.0
            yearly_contract.append(
                {
                    "season": s_lbl,
                    "fair_m": fv_y,
                    "cap_m": ch_y,
                    "surplus_m": round(fv_y - ch_y, 2) if signed else None,
                    "signed": signed,
                }
            )

        # Splits On-Ice 5v5 + Score States + WITH vs WITHOUT
        xgf_sum, xga_sum = float(oi.get("xgf", 0.0)), float(oi.get("xga", 0.0))
        cf_sum, ca_sum = float(oi.get("cf", 0.0)), float(oi.get("ca", 0.0))
        gf_sum, ga_sum = float(oi.get("gf", 0.0)), float(oi.get("ga", 0.0))
        c_xgf, c_xga = float(oi.get("c_xgf", 0.0)), float(oi.get("c_xga", 0.0))
        ld_xgf, ld_xga = float(oi.get("lead_xgf", 0.0)), float(oi.get("lead_xga", 0.0))
        ti_xgf, ti_xga = float(oi.get("tied_xgf", 0.0)), float(oi.get("tied_xga", 0.0))
        tr_xgf, tr_xga = float(oi.get("trail_xgf", 0.0)), float(oi.get("trail_xga", 0.0))
        oz_cnt, dz_cnt = float(oi.get("oz", 0.0)), float(oi.get("dz", 0.0))

        on_xgf_pct = round(100.0 * xgf_sum / (xgf_sum + xga_sum), 1) if (xgf_sum + xga_sum) > 0 else 50.0
        on_cf_pct = round(100.0 * cf_sum / (cf_sum + ca_sum), 1) if (cf_sum + ca_sum) > 0 else 50.0
        on_gf_pct = round(100.0 * gf_sum / (gf_sum + ga_sum), 1) if (gf_sum + ga_sum) > 0 else 50.0
        close_xgf_pct = round(100.0 * c_xgf / (c_xgf + c_xga), 1) if (c_xgf + c_xga) > 0.5 else on_xgf_pct
        lead_xgf_pct = round(100.0 * ld_xgf / (ld_xgf + ld_xga), 1) if (ld_xgf + ld_xga) > 0.5 else on_xgf_pct
        tied_xgf_pct = round(100.0 * ti_xgf / (ti_xgf + ti_xga), 1) if (ti_xgf + ti_xga) > 0.5 else on_xgf_pct
        trail_xgf_pct = round(100.0 * tr_xgf / (tr_xgf + tr_xga), 1) if (tr_xgf + tr_xga) > 0.5 else on_xgf_pct
        oz_pct = round(100.0 * oz_cnt / (oz_cnt + dz_cnt), 1) if (oz_cnt + dz_cnt) > 0 else 50.0

        pbp_on_xgf_60 = round(xgf_sum / toi5_hrs, 2) if toi5_min > 0 else 2.50
        pbp_on_xga_60 = round(xga_sum / toi5_hrs, 2) if toi5_min > 0 else 2.50
        tm_sec, tm_xgf, tm_xga = team_5v5_acc.get(tm_code, [0.0, 0.0, 0.0])
        off_sec = tm_sec - toi5_sec_raw
        if off_sec >= 1800.0 and tm_xgf >= xgf_sum and tm_xga >= xga_sum:
            off_hrs = off_sec / 3600.0
            off_xgf_60 = round((tm_xgf - xgf_sum) / off_hrs, 2)
            off_xga_60 = round((tm_xga - xga_sum) / off_hrs, 2)
            off_xgf_pct = round(100.0 * (tm_xgf - xgf_sum) / max(0.01, (tm_xgf - xgf_sum) + (tm_xga - xga_sum)), 1)
        else:
            off_xgf_60, off_xga_60, off_xgf_pct = 2.50, 2.50, 50.0

        with_vs_without = {
            "on_xgf_60": pbp_on_xgf_60,
            "off_xgf_60": off_xgf_60,
            "on_xga_60": pbp_on_xga_60,
            "off_xga_60": off_xga_60,
            "on_xgf_pct": on_xgf_pct,
            "off_xgf_pct": off_xgf_pct,
            "rel_xgf_60": round(pbp_on_xgf_60 - off_xgf_60, 2),
            "rel_xga_60": round(pbp_on_xga_60 - off_xga_60, 2),
        }

        cf_60 = round(float(nst_sk.get("nst_cf_60") or (cf_sum / toi5_hrs)), 1) if toi5_min > 0 else 55.0
        ca_60 = round(float(nst_sk.get("nst_ca_60") or (ca_sum / toi5_hrs)), 1) if toi5_min > 0 else 55.0
        xgf_60 = round(float(nst_sk.get("nst_xgf_60") or pbp_on_xgf_60), 2) if toi5_min > 0 else 2.50
        xga_60 = round(float(nst_sk.get("nst_xga_60") or pbp_on_xga_60), 2) if toi5_min > 0 else 2.50
        hdca_60 = round(float(nst_sk.get("nst_hdca_60") or (xga_60 * 4.0)), 2)

        hdcf_pct = round(float(nst_sk.get("nst_hdcf_pct") or on_xgf_pct), 1)
        scf_pct = round(float(nst_sk.get("nst_scf_pct") or on_cf_pct), 1)
        pdo_val = round(float(nst_sk.get("nst_pdo") or 1.0), 3)
        nst_irush_60 = round(float(nst_sk.get("nst_irush_60") or 0.0), 2)
        nst_ireb_60 = round(float(nst_sk.get("nst_ireb_60") or 0.0), 2)
        pp_xgf_60 = round(float(nst_sk.get("nst_pp_xgf_60") or 0.0), 2)
        pk_xga_60 = round(float(nst_sk.get("nst_pk_xga_60") or 0.0), 2)

        mp_on = _col_ci(mp_5, "onice_xgoalspercentage", default=0.50)
        mp_off = _col_ci(mp_5, "office_xgoalspercentage", default=0.50)
        rel_xgf_pct = round((mp_on - mp_off) * (100.0 if abs(mp_on) <= 1.05 else 1.0), 1) if mp_5 else round(on_xgf_pct - off_xgf_pct, 1)

        toi5_sec = max(1.0, toi5_sec_raw)
        qoc_raw = float(oi.get("qoc_num", 0.0)) / toi5_sec
        qot_raw = float(oi.get("qot_num", 0.0)) / toi5_sec

        # Matrice WOWY exacte (Top 4 Coéquipiers pour le graphique Dumbbell)
        mates_sorted = sorted(pair_acc.get(pid, {}).items(), key=lambda kv: kv[1][0], reverse=True)[:4]
        top_linemates = []
        wowy_rows = []
        for mid, (sec_m, m_xgf, m_xga) in mates_sorted:
            if sec_m < 600:
                continue
            tog_pct = round(100.0 * m_xgf / (m_xgf + m_xga), 1) if (m_xgf + m_xga) > 0 else 50.0
            full_nm = name_lookup.get(mid, f"#{mid}")
            short_nm = full_nm.split(" ")[-1] if " " in full_nm else full_nm
            top_linemates.append({"name": short_nm, "toi_min": round(sec_m / 60.0, 0), "xgf_pct": tog_pct})

            p_wo_sec = max(0.0, toi5_sec_raw - sec_m)
            p_wo_xgf, p_wo_xga = max(0.0, xgf_sum - m_xgf), max(0.0, xga_sum - m_xga)
            p_wo_pct = round(100.0 * p_wo_xgf / (p_wo_xgf + p_wo_xga), 1) if (p_wo_sec >= 300 and (p_wo_xgf + p_wo_xga) > 0.3) else None

            m_oi = oi_acc.get(mid, {})
            m_wo_sec = max(0.0, float(m_oi.get("toi5_sec", 0.0)) - sec_m)
            m_wo_xgf, m_wo_xga = max(0.0, float(m_oi.get("xgf", 0.0)) - m_xgf), max(0.0, float(m_oi.get("xga", 0.0)) - m_xga)
            m_wo_pct = round(100.0 * m_wo_xgf / (m_wo_xgf + m_wo_xga), 1) if (m_wo_sec >= 300 and (m_wo_xgf + m_wo_xga) > 0.3) else None

            wowy_rows.append(
                {
                    "name": short_nm,
                    "tog_min": int(round(sec_m / 60.0)),
                    "tog_xgf": tog_pct,
                    "p_wo_min": int(round(p_wo_sec / 60.0)),
                    "p_wo_xgf": p_wo_pct,
                    "m_wo_min": int(round(m_wo_sec / 60.0)),
                    "m_wo_xgf": m_wo_pct,
                }
            )

        # Micro-stats & Spatial
        pen_drawn = int(round(_col_ci(mp_a, "penaltiesdrawn", "i_f_penaltiesdrawn")))
        pen_taken = int(round(_col_ci(mp_a, "penalties", "i_f_penalties")))
        a1 = int(round(_col_ci(mp_a, "i_f_primaryassists")))
        a2 = int(round(_col_ci(mp_a, "i_f_secondaryassists")))
        a1_share = int(round(100.0 * a1 / max(1, a1 + a2))) if (a1 + a2) > 0 else 50
        takeaways = int(round(_col_ci(mp_a, "i_f_takeaways")))
        giveaways = int(round(_col_ci(mp_a, "i_f_giveaways")))
        dz_giveaways = int(round(_col_ci(mp_a, "i_f_dzonegiveaways")))
        rebounds_cr = int(round(_col_ci(mp_a, "i_f_rebounds")))
        hits = _col_ci(mp_a, "i_f_hits")
        blocks = _col_ci(mp_a, "i_f_blockedshotattempts", "shotsblockedbyplayer")
        blk_hit_60 = round((hits + blocks) / total_toi_hrs, 1)
        fo_pct = float(m.get("fo_pct") or 0.0)
        if fo_pct <= 0:
            fw, fl = _col_ci(mp_a, "faceoffswon"), _col_ci(mp_a, "faceoffslost")
            if (fw + fl) >= 15:
                fo_pct = round(100.0 * fw / (fw + fl), 1)

        sp = skater_spatial.get(pid, {})
        ixg = float(sp.get("ixg", 0.0))
        fen = float(sp.get("fenwick", 0.0))
        non_en_g = int(sp.get("non_en_g", 0.0))
        en_g = int(sp.get("en_g", 0.0))
        slot_pct = round(100.0 * float(sp.get("slot", 0.0)) / max(1.0, fen), 1)
        avg_dist = round(float(sp.get("dist_sum", 0.0)) / max(1.0, fen), 1)
        hd_shots = int(sp.get("hd", 0.0))
        danger_dna = {
            "royal_road_pct": round(100.0 * float(sp.get("rr_cnt", 0.0)) / max(1.0, fen), 1),
            "rush_pct": round(100.0 * float(sp.get("rush_cnt", 0.0)) / max(1.0, fen), 1),
            "rebound_pct": round(100.0 * float(sp.get("reb_cnt", 0.0)) / max(1.0, fen), 1),
        }

        zf_raw = skater_zone_fin.get(pid, {})
        zone_finishing = {}
        for z_k in ("slot", "flanks", "point"):
            zv = zf_raw.get(z_k, [0.0, 0.0, 0.0])
            zone_finishing[z_k] = {"shots": int(zv[0]), "goals": int(zv[1]), "xg": round(zv[2], 2), "g_minus_xg": round(zv[1] - zv[2], 1)}

        s_glog = skater_game_log.get(pid, {})
        s_gkeys = sorted(s_glog.keys())[-10:]
        rolling_10gp = [[idx_g, round(s_glog[gk][0], 2), int(s_glog[gk][1]), int(s_glog[gk][2])] for idx_g, gk in enumerate(s_gkeys, start=1)]
        l10_ixg_pg = round(sum(x[1] for x in rolling_10gp) / max(1, len(rolling_10gp)), 2) if rolling_10gp else 0.0
        sea_ixg_pg = round(ixg / max(1, gp), 2) if gp > 0 else 0.0

        def _pct_breakdown(d: dict[str, int]) -> dict[str, int]:
            tot = max(1, sum(d.values()))
            w = int(round(100.0 * d["wrist"] / tot))
            sn = int(round(100.0 * d["snap"] / tot))
            sl = int(round(100.0 * d["slap"] / tot))
            return {"wrist": w, "snap": sn, "slap": sl, "other": max(0, 100 - w - sn - sl)}

        shot_types = _pct_breakdown(skater_shot_types.get(pid, {"wrist": 0, "slap": 0, "snap": 0, "other": 0}))

        goals = int(m.get("goals") or (non_en_g + en_g))
        assists = int(m.get("assists") or (a1 + a2))
        points = int(m.get("points") or (goals + assists))
        shots_cnt = int(m.get("shots") or 0)
        xsh_pct = round(100.0 * ixg / max(1, shots_cnt), 1) if shots_cnt > 0 else 10.0
        pace_scale = (GAMES_PER_SEASON / gp) if gp > 0 else 1.0
        p60 = round(points / total_toi_hrs, 2) if not is_g else 0.0
        p1_60 = round((goals + a1) / total_toi_hrs, 2) if not is_g else 0.0
        ixg60 = round(ixg / max(0.25, (toi5_min + pp_min) / 60.0), 2) if not is_g else 0.0
        ihdcf60 = round(float(nst_sk.get("nst_ihdcf_60") or (hd_shots / toi5_hrs)), 2) if not is_g else 0.0
        iscf60 = round(float(nst_sk.get("nst_iscf_60") or (float(sp.get("slot", 0.0)) / toi5_hrs)), 2) if not is_g else 0.0

        # RAPM Décomposé Volume vs Qualité
        rapm_off_v = float(rapm.get("xg_off_60", 0.0))
        rapm_def_v = float(rapm.get("xg_def_60", 0.0))
        rapm_net_v = float(rapm.get("xg_net_60", 0.0))
        cf_net_v = float(rapm.get("cf_net_60", 0.0))
        shrink_5v5 = toi5_hrs / (toi5_hrs + 5.0)
        cf_off_v = float(rapm["cf_off_60"]) if "cf_off_60" in rapm and rapm["cf_off_60"] is not None else round((cf_60 - lg_cf_60) * 0.45 * shrink_5v5, 2)
        cf_def_v = float(rapm["cf_def_60"]) if "cf_def_60" in rapm and rapm["cf_def_60"] is not None else round((lg_ca_60 - ca_60) * 0.45 * shrink_5v5, 2)
        se_cf_off = float(rapm.get("cf_se_off") or 2.8)
        se_cf_def = float(rapm.get("cf_se_def") or 2.8)
        xg_per_cf = round(100.0 * xgf_sum / max(1.0, cf_sum), 2) if cf_sum > 0 else 4.5
        xg_per_ca = round(100.0 * xga_sum / max(1.0, ca_sum), 2) if ca_sum > 0 else 4.5

        # EDGE clampé strictement [1..99]
        e_oz = es.get("edge_oz_pct")
        e_dz = es.get("edge_dz_pct")
        e_nz = round(max(0.0, 100.0 - float(e_oz) - float(e_dz)), 1) if (e_oz is not None and e_dz is not None) else None
        e_dist = es.get("edge_distance_mi")
        e_dist_60 = round(float(e_dist) / total_toi_hrs, 2) if (e_dist is not None and total_toi_hrs > 0.5) else None

        edge_block = {
            "max_speed_mph": es.get("edge_max_speed_mph"),
            "max_speed_pct": _clamp_pct(es.get("edge_max_speed_pct")),
            "bursts_20": es.get("edge_bursts_20"),
            "bursts_20_pct": _clamp_pct(es.get("edge_bursts_20_pct")),
            "bursts_22": es.get("edge_bursts_22"),
            "shot_speed_mph": es.get("edge_shot_speed_mph"),
            "shot_speed_pct": _clamp_pct(es.get("edge_shot_speed_pct")),
            "shots_90": es.get("edge_shots_90"),
            "oz_pct": e_oz,
            "oz_pct_rank": _clamp_pct(es.get("edge_oz_pct_rank")),
            "nz_pct": e_nz,
            "dz_pct": e_dz,
            "distance_mi": e_dist,
            "distance_pct": _clamp_pct(es.get("edge_distance_pct")),
            "dist_per_60": e_dist_60,
            "g_above_900": eg.get("edge_g_above_900"),
        }

        # Scores 3Y & sous-scores V8
        cur_off_rate = rapm_off_v * 1.4 + (ixg60 + 0.55 * p60) * 0.38
        off_3y = _blend_3y(cur_off_rate, cur_rel, h25, h24, "off_rate")
        def_3y = _blend_3y(rapm_def_v, cur_rel, h25, h24, "def_rate")
        fin_3y = _blend_3y(float(row["finishing"]), cur_rel, h25, h24, "fin_war")
        pp_3y = _blend_3y(float(row["pp"]), cur_rel, h25, h24, "pp_war")
        pk_3y = _blend_3y(float(row["pk"]), cur_rel, h25, h24, "pk_war")
        pen_3y = _blend_3y(float(row["penalties"]), cur_rel, h25, h24, "pen_war")

        d_playdrive = rapm_off_v * 50.0 + (on_xgf_pct - 50.0) * 1.15 + rel_xgf_pct * 0.90
        d_creation = ihdcf60 * 1.45 + iscf60 * 0.40 + (a1 / total_toi_hrs) * 3.5 + ixg60 * 2.2
        d_finishing = fin_3y * 12.0 + (float(m.get("sh_pct") or 0.0) - xsh_pct) * 0.35
        d_rapm_def = def_3y * 55.0 + rapm_def_v * 35.0
        d_slot_def = (2.55 - xga_60) * 2.5 + (10.5 - hdca_60) * 0.55 - max(0.0, with_vs_without["rel_xga_60"]) * 1.2
        d_puck = (takeaways - dz_giveaways) / total_toi_hrs

        # Gardien
        g_xga, g_ga, g_hd_sa = goalie_tot.get(pid, [0.0, 0.0, 0.0])
        mp_reb, mp_xreb = _col_ci(mp_g, "rebounds"), _col_ci(mp_g, "xrebounds")
        rebound_ctrl = round((mp_xreb - mp_reb) / max(1.0, mp_xreb), 3) if mp_xreb > 0 else 0.0

        g_games = goalie_game_log.get(pid, {})
        starts_cnt = qs_cnt = 0
        cum_gsax_series: list[list[float]] = []
        game_gsax_deltas: list[float] = []
        run_gsax = 0.0
        for g_idx, gid_k in enumerate(sorted(g_games.keys()), start=1):
            sog_g, ga_g, xga_g = g_games[gid_k]
            dg = xga_g - ga_g
            run_gsax += dg
            game_gsax_deltas.append(dg)
            cum_gsax_series.append([g_idx, round(run_gsax, 2)])
            if sog_g >= 14:
                starts_cnt += 1
                if (1.0 - ga_g / max(1.0, sog_g)) >= 0.915 or (sog_g >= 20 and ga_g <= 2):
                    qs_cnt += 1
        qs_pct = round(100.0 * qs_cnt / max(1, starts_cnt), 1) if starts_cnt > 0 else 50.0
        last5_gsax = round(sum(game_gsax_deltas[-5:]), 2) if game_gsax_deltas else 0.0

        ge_sec, ge_xga = goalie_env_acc.get(pid, [0.0, 0.0])
        ge_hrs = max(0.5, ge_sec / 3600.0)
        env_xga_60 = round(ge_xga / ge_hrs, 2) if ge_sec > 600 else 2.75
        hd_sa_60 = round(g_hd_sa / ge_hrs, 1) if ge_sec > 600 else 8.0
        gsax_60 = round((g_xga - g_ga) / ge_hrs, 2) if (is_g and ge_sec > 600) else 0.0

        gs_sp = goalie_special.get(pid, {"rush": [0.0, 0.0], "reb": [0.0, 0.0], "close": [0.0, 0.0]})
        rush_sv_pct = round(100.0 * (1.0 - (gs_sp["rush"][1] + 2.0 * 0.14) / (gs_sp["rush"][0] + 2.0)), 1) if is_g else 86.0
        reb_sv_pct = round(100.0 * (1.0 - (gs_sp["reb"][1] + 2.0 * 0.22) / (gs_sp["reb"][0] + 2.0)), 1) if is_g else 78.0
        close_sv_pct = round(100.0 * (1.0 - gs_sp["close"][1] / max(1.0, gs_sp["close"][0])), 1) if (is_g and gs_sp["close"][0] > 5) else round(float(m.get("g_sv_pct") or 0.90) * 100.0, 1)

        def _g_sit_stats(row_s: dict[str, Any]) -> tuple[float, float, int]:
            og, gl_s, xg_s = _col_ci(row_s, "ongoal"), _col_ci(row_s, "goals"), _col_ci(row_s, "xgoals")
            sv = round(1.0 - gl_s / max(1.0, og), 3) if og > 0 else 0.0
            return sv, round(xg_s - gl_s, 1), int(og)

        ev_sv, ev_gsax, ev_sa = _g_sit_stats(mp_g5)
        pk_sv, pk_gsax, pk_sa = _g_sit_stats(mp_gpk)
        ga_shot_types = _pct_breakdown(goalie_ga_types.get(pid, {"wrist": 0, "slap": 0, "snap": 0, "other": 0}))

        goalie_zones = {}
        hd_sv_geom, md_sv_geom, perim_sv_geom = lg_hd_sv, lg_md_sv, lg_perim_sv
        slot_ga = outside_ga = 0
        if is_g:
            for z in zone_names:
                zs, zg, lg_sv = g_zone_sog[pid][z], g_zone_g[pid][z], lg_zone_sv[z]
                sv_z = round(100.0 * (1.0 - (zg + 8.0 * (1.0 - lg_sv / 100.0)) / (zs + 8.0)), 1)
                goalie_zones[z] = {"sog": int(zs), "goals": int(zg), "sv_pct": sv_z, "lg_sv_pct": lg_sv, "delta": round(sv_z - lg_sv, 1)}
            hd_s, hd_g = g_zone_sog[pid]["crease"] + g_zone_sog[pid]["inner_slot"], g_zone_g[pid]["crease"] + g_zone_g[pid]["inner_slot"]
            hd_sv_geom = round(100.0 * (1.0 - (hd_g + 12.0 * (1.0 - lg_hd_sv / 100.0)) / (hd_s + 12.0)), 1)
            md_sv_geom = goalie_zones["high_slot"]["sv_pct"]
            pr_s = g_zone_sog[pid]["left_flank"] + g_zone_sog[pid]["right_flank"] + g_zone_sog[pid]["point"]
            pr_g = g_zone_g[pid]["left_flank"] + g_zone_g[pid]["right_flank"] + g_zone_g[pid]["point"]
            perim_sv_geom = round(100.0 * (1.0 - (pr_g + 12.0 * (1.0 - lg_perim_sv / 100.0)) / (pr_s + 12.0)), 1)
            slot_ga = int(hd_g)
            outside_ga = int(g_zone_g[pid]["high_slot"] + pr_g)

        if is_g:
            archetype = (
                "Vezina Franchise Starter" if talent_war >= 2.8 else
                "Quality NHL Starter" if talent_war >= 1.5 else
                "Tandem / 1B Goalie" if talent_war >= 0.5 else
                "Backup / Replacement"
            )
        else:
            archetype = str(row["archetype"])
            if talent_war >= 5.2 and pos in ("C", "LW", "RW"):
                archetype = "Generational Superstar"
            elif talent_war >= 4.4 and pos == "D":
                archetype = "Norris Franchise #1D"
            elif talent_war >= 3.2 and pos in ("C", "LW", "RW") and off_3y > 1.2:
                archetype = "1st-Line Star Forward"

        records.append(
            {
                "_grp": grp,
                "_qual": (g_xga >= 12.0) if is_g else (toi5_min >= 60.0),
                "_qoc_raw": qoc_raw,
                "_qot_raw": qot_raw,
                "_off_3y": off_3y,
                "_def_3y": def_3y,
                "_pp_3y": pp_3y,
                "_pk_3y": pk_3y,
                "_pen_3y": pen_3y,
                "_cons": 0.55 * qs_pct + 0.45 * float(eg.get("edge_g_above_900") or qs_pct),
                "_d_playdrive": d_playdrive,
                "_d_creation": d_creation,
                "_d_finishing": d_finishing,
                "_d_rapm_def": d_rapm_def,
                "_d_slot_def": d_slot_def,
                "_d_puck": d_puck,
                "player_id": pid,
                "name": nm_full,
                "team": tm_code,
                "pos": pos,
                "bio": {
                    "sweater": int(m.get("sweater") or 0),
                    "age": age,
                    "shoots": str(m.get("shoots") or "—"),
                    "height": str(m.get("height_str") or "—"),
                    "weight": int(m.get("weight_lbs") or 0),
                    "country": str(m.get("country") or ""),
                    "headshot": str(m.get("headshot") or ""),
                },
                "war_84": talent_war,
                "talent_war_84": talent_war,
                "season_war_84": season_war,
                "war_pct": int(row["war_pct"]),
                "ovr": 75,
                "ovr_ci": ovr_ci,
                "market_value_m": market_val,
                "cap_hit_m": cap_hit,
                "surplus_m": surplus,
                "contract": {
                    "cap_hit_m": cap_hit,
                    "fair_value_m": market_val,
                    "surplus_m": surplus,
                    "value_3y_m": val_3y,
                    "cap_3y_m": cap_3y,
                    "surplus_3y_m": surplus_3y,
                    "years_left": years_left,
                    "expiry_year": int(cap_rec.get("expiry_year") or 0),
                    "expiry_status": str(cap_rec.get("expiry_status") or ""),
                    "clause": str(cap_rec.get("clause") or ""),
                    "yearly": yearly_contract,
                },
                "archetype": archetype,
                "breakdown": {
                    "evo": float(row["evo"]),
                    "evd": float(row["evd"]),
                    "finishing": float(row["finishing"]),
                    "pp": float(row["pp"]),
                    "pk": float(row["pk"]),
                    "penalties": float(row["penalties"]),
                    "gsax": float(row["gsax"]),
                },
                "rapm": {
                    "off_60": round(rapm_off_v, 3) if not is_g else None,
                    "def_60": round(rapm_def_v, 3) if not is_g else None,
                    "net_60": round(rapm_net_v, 3) if not is_g else None,
                    "se_off": round(float(rapm.get("xg_se_off", 0.0)), 3) if not is_g else None,
                    "se_def": round(float(rapm.get("xg_se_def", 0.0)), 3) if not is_g else None,
                    "se_net": round(float(rapm.get("xg_se_net", 0.0)), 3) if not is_g else None,
                    "cf_net_60": round(cf_net_v, 2) if not is_g else None,
                    "cf_off_60": round(cf_off_v, 2) if not is_g else None,
                    "cf_def_60": round(cf_def_v, 2) if not is_g else None,
                    "se_cf_off": round(se_cf_off, 2) if not is_g else None,
                    "se_cf_def": round(se_cf_def, 2) if not is_g else None,
                    "xg_per_cf": xg_per_cf if not is_g else None,
                    "xg_per_ca": xg_per_ca if not is_g else None,
                },
                "box": {
                    "gp": gp,
                    "goals": goals,
                    "non_en_goals": non_en_g,
                    "en_goals": en_g,
                    "assists": assists,
                    "points": points,
                    "plus_minus": int(m.get("plus_minus") or 0),
                    "shots": shots_cnt,
                    "sh_pct": float(m.get("sh_pct") or 0.0),
                    "xsh_pct": xsh_pct,
                    "pp_goals": int(m.get("pp_goals") or 0),
                    "pim": int(m.get("pim") or 0),
                    "toi_pg": float(m.get("toi_pg_min") or round((toi5_min + pp_min + pk_min) / max(1, gp), 1)),
                    "p60": p60,
                    "p1_60": p1_60,
                    "ixg": round(ixg, 2),
                    "g_minus_xg": round(non_en_g - ixg, 1),
                    "ixg60": ixg60,
                    "ihdcf60": ihdcf60,
                    "iscf60": iscf60,
                    "pace_g": int(round(goals * pace_scale)) if gp > 0 else 0,
                    "pace_pts": int(round(points * pace_scale)) if gp > 0 else 0,
                },
                "micro": {
                    "pen_drawn": pen_drawn,
                    "pen_taken": pen_taken,
                    "pen_net": pen_drawn - pen_taken,
                    "a1": a1,
                    "a2": a2,
                    "a1_share": a1_share,
                    "takeaways": takeaways,
                    "giveaways": giveaways,
                    "dz_giveaways": dz_giveaways,
                    "rebounds_created": rebounds_cr,
                    "fo_pct": fo_pct,
                    "blk_hit_60": blk_hit_60,
                },
                "edge": edge_block,
                "on_ice": {
                    "toi_5v5": round(toi5_min, 1),
                    "toi_pp": round(pp_min, 1),
                    "toi_pk": round(pk_min, 1),
                    "xgf_pct": on_xgf_pct,
                    "rel_xgf_pct": rel_xgf_pct,
                    "close_xgf_pct": close_xgf_pct,
                    "lead_xgf_pct": lead_xgf_pct,
                    "tied_xgf_pct": tied_xgf_pct,
                    "trail_xgf_pct": trail_xgf_pct,
                    "hdcf_pct": hdcf_pct,
                    "scf_pct": scf_pct,
                    "pdo": pdo_val,
                    "has_nst": has_nst,
                    "cf_60": cf_60,
                    "ca_60": ca_60,
                    "xgf_60": xgf_60,
                    "xga_60": xga_60,
                    "hdca_60": hdca_60,
                    "nst_irush_60": nst_irush_60,
                    "nst_ireb_60": nst_ireb_60,
                    "pp_xgf_60": pp_xgf_60,
                    "pk_xga_60": pk_xga_60,
                    "cf_pct": on_cf_pct,
                    "gf_pct": on_gf_pct,
                    "oz_pct": oz_pct,
                    "qoc_pct": 50,
                    "qot_pct": 50,
                    "usage_label": "",
                    "top_linemates": top_linemates,
                    "wowy": wowy_rows,
                    "with_vs_without": with_vs_without,
                },
                "progression": {
                    "y24": float(h24["war"]) if h24 else None,
                    "y25": float(h25["war"]) if h25 else None,
                    "y26": season_war,
                    "p27": proj["p27"],
                    "p27_lo": proj["p27_lo"],
                    "p27_hi": proj["p27_hi"],
                    "p28": proj["p28"],
                    "p28_lo": proj["p28_lo"],
                    "p28_hi": proj["p28_hi"],
                    "trend_delta": trend_delta,
                },
                "rolling_10gp": {
                    "games": rolling_10gp,
                    "l10_ixg_pg": l10_ixg_pg,
                    "sea_ixg_pg": sea_ixg_pg,
                    "delta_pg": round(l10_ixg_pg - sea_ixg_pg, 2),
                },
                "spatial": {
                    "slot_pct": slot_pct,
                    "avg_dist": avg_dist,
                    "hd_shots": hd_shots,
                    "fenwick": int(fen),
                    "shot_types": shot_types,
                    "danger_dna": danger_dna,
                    "zone_finishing": zone_finishing,
                    "shots": [] if is_g else skater_shots.get(pid, []),
                    "goalie_zones": goalie_zones,
                },
                "goalie": {
                    "wins": int(m.get("g_wins") or 0),
                    "losses": int(m.get("g_losses") or 0),
                    "otl": int(m.get("g_otl") or 0),
                    "shutouts": int(m.get("g_shutouts") or 0),
                    "sv_pct": float(m.get("g_sv_pct") or 0.0),
                    "gaa": float(m.get("g_gaa") or 0.0),
                    "gsax_raw": round(g_xga - g_ga, 2),
                    "gsax_60": gsax_60,
                    "xga": round(g_xga, 1),
                    "hd_sv_pct": hd_sv_geom,
                    "hd_lg_sv_pct": lg_hd_sv,
                    "md_sv_pct": md_sv_geom,
                    "md_lg_sv_pct": lg_md_sv,
                    "perim_sv_pct": perim_sv_geom,
                    "perim_lg_sv_pct": lg_perim_sv,
                    "ld_sv_pct": goalie_zones["point"]["sv_pct"] if is_g else 97.0,
                    "rebound_ctrl": rebound_ctrl,
                    "qs_pct": qs_pct,
                    "env_xga_60": env_xga_60,
                    "hd_sa_60": hd_sa_60,
                    "ev_sv_pct": ev_sv,
                    "ev_gsax": ev_gsax,
                    "ev_sa": ev_sa,
                    "pk_sv_pct": pk_sv,
                    "pk_gsax": pk_gsax,
                    "pk_sa": pk_sa,
                    "slot_ga": slot_ga,
                    "outside_ga": outside_ga,
                    "rush_sv_pct": rush_sv_pct,
                    "reb_sv_pct": reb_sv_pct,
                    "close_sv_pct": close_sv_pct,
                    "last5_gsax": last5_gsax,
                    "has_nst_g": bool(nst_g),
                    "nst_gsaa": round(float(nst_g.get("nst_gsaa") or 0.0), 1) if nst_g else None,
                    "nst_rush_against": int(nst_g.get("nst_rush_against") or 0) if nst_g else None,
                    "nst_reb_against": int(nst_g.get("nst_reb_against") or 0) if nst_g else None,
                    "ga_shot_types": ga_shot_types,
                    "cum_gsax": cum_gsax_series,
                },
            }
        )

    # 4. Percentiles positionnels strictement [1..99]
    pct_maps = {
        "war": _compute_positional_percentiles(records, lambda r: r["talent_war_84"]),
        "d_playdrive": _compute_positional_percentiles(records, lambda r: r["_d_playdrive"]),
        "d_creation": _compute_positional_percentiles(records, lambda r: r["_d_creation"]),
        "d_finishing": _compute_positional_percentiles(records, lambda r: r["_d_finishing"]),
        "d_rapm_def": _compute_positional_percentiles(records, lambda r: r["_d_rapm_def"]),
        "d_slot_def": _compute_positional_percentiles(records, lambda r: r["_d_slot_def"]),
        "d_puck": _compute_positional_percentiles(records, lambda r: r["_d_puck"]),
        "p60": _compute_positional_percentiles(records, lambda r: r["box"]["p60"]),
        "d_ixg60": _compute_positional_percentiles(records, lambda r: r["box"]["ixg60"]),
        "d_p1_60": _compute_positional_percentiles(records, lambda r: r["box"]["p1_60"]),
        "pp": _compute_positional_percentiles(records, lambda r: r["_pp_3y"], eligible_fn=lambda r: r["pos"] != "G" and r["on_ice"]["toi_pp"] >= 15.0),
        "pk": _compute_positional_percentiles(records, lambda r: r["_pk_3y"], eligible_fn=lambda r: r["pos"] != "G" and r["on_ice"]["toi_pk"] >= 15.0),
        "pen": _compute_positional_percentiles(records, lambda r: r["_pen_3y"]),
        "qoc": _compute_positional_percentiles(records, lambda r: r["_qoc_raw"]),
        "qot": _compute_positional_percentiles(records, lambda r: r["_qot_raw"]),
        "gsax": _compute_positional_percentiles(records, lambda r: r["goalie"]["gsax_raw"]),
        "hd_sv": _compute_positional_percentiles(records, lambda r: r["goalie"]["hd_sv_pct"]),
        "md_sv": _compute_positional_percentiles(records, lambda r: r["goalie"]["md_sv_pct"]),
        "perim_sv": _compute_positional_percentiles(records, lambda r: r["goalie"]["perim_sv_pct"]),
        "sv_pct": _compute_positional_percentiles(records, lambda r: r["goalie"]["sv_pct"]),
        "rebound": _compute_positional_percentiles(records, lambda r: r["goalie"]["rebound_ctrl"]),
        "g_rush_sv": _compute_positional_percentiles(records, lambda r: r["goalie"]["rush_sv_pct"]),
        "g_close_sv": _compute_positional_percentiles(records, lambda r: r["goalie"]["close_sv_pct"]),
        "g_ev": _compute_positional_percentiles(records, lambda r: r["goalie"]["ev_sv_pct"], eligible_fn=lambda r: r["pos"] == "G" and r["goalie"]["ev_sa"] >= 50),
        "g_pk": _compute_positional_percentiles(records, lambda r: r["goalie"]["pk_sv_pct"], eligible_fn=lambda r: r["pos"] == "G" and r["goalie"]["pk_sa"] >= 15),
        "consistency": _compute_positional_percentiles(records, lambda r: r["_cons"]),
        "workload": _compute_positional_percentiles(records, lambda r: r["goalie"]["xga"]),
    }

    comps_map = _compute_style_comps_v8(records)

    final_players: list[dict[str, Any]] = []
    for r in records:
        pid = int(r["player_id"])
        p_dict: dict[str, int | None] = {k: m[pid] for k, m in pct_maps.items()}
        p_dict["pillar_st"] = _weighted_avg_pct([(p_dict["pp"], 0.60), (p_dict["pk"], 0.40)])

        r["on_ice"]["qoc_pct"] = int(p_dict["qoc"] or 50)
        r["on_ice"]["qot_pct"] = int(p_dict["qot"] or 50)
        r["on_ice"]["usage_label"] = _usage_quadrant_label(r["on_ice"]["qoc_pct"], r["on_ice"]["oz_pct"])
        r["war_pct"] = int(p_dict["war"] or 50)

        if r["pos"] == "G":
            ovr_raw = 0.55 * (70.0 + r["talent_war_84"] * 5.8) + 0.45 * (63.0 + r["war_pct"] * 0.32)
        else:
            ovr_raw = 70.0 + r["talent_war_84"] * 4.6
        r["ovr"] = int(round(max(50.0, min(99.0, ovr_raw))))

        domains = _build_12_domains_v8(r, p_dict)
        pillars = _build_6_pillars_v8(r, domains, p_dict)
        strengths, watchouts, verdict = _build_scouting_dna_v8(r, domains, pillars)

        for k in list(r.keys()):
            if k.startswith("_"):
                r.pop(k)

        r["percentiles"] = p_dict
        r["domains"] = domains
        r["pillars"] = pillars
        r["style_comps"] = comps_map.get(pid, [])
        r["sustainability"] = _compute_sustainability(r)
        r["dna"] = {"strengths": strengths, "watchouts": watchouts, "verdict": verdict}
        final_players.append(r)

    # Benchmark Top-25 % synchronisé avec les 6 axes V8
    for grp in ("F", "D", "G"):
        sub = [p for p in final_players if _pos_group(p["pos"]) == grp]
        top_sub = sorted(sub, key=lambda x: x["talent_war_84"], reverse=True)[: max(6, len(sub) // 4)]
        bench = [
            int(round(float(np.median([x["pillars"][i]["pct"] for x in top_sub if x["pillars"][i]["pct"] is not None] or [70]))))
            for i in range(6)
        ]
        for p in sub:
            p["radar_benchmark"] = bench

    final_players.sort(key=lambda x: x["talent_war_84"], reverse=True)
    skaters = [p for p in final_players if p["pos"] != "G"]
    goalies = [p for p in final_players if p["pos"] == "G"]

    # Nuage NHL Gardiens (Slide 2 Gardien : Faced xGA/60 vs GSAx/60)
    goalie_scatter = [
        {
            "pid": g["player_id"],
            "name": g["name"].split(" ")[-1],
            "team": g["team"],
            "env_xga_60": g["goalie"]["env_xga_60"],
            "gsax_60": g["goalie"]["gsax_60"],
            "xga": g["goalie"]["xga"],
            "ovr": g["ovr"],
        }
        for g in goalies
        if g["goalie"]["xga"] >= 10.0
    ]

    payload = {
        "season": season,
        "summary": {
            "version": "v8",
            "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "total_players": len(final_players),
            "skaters": len(skaters),
            "goalies": len(goalies),
            "salary_cap_m": SALARY_CAP_MILLIONS,
            "has_edge": bool(edge_sk_map),
            "has_history_3y": bool(hist_2024 or hist_2025),
            "has_contracts": bool(cap_by_pid or cap_by_name),
            "has_nst": bool(nst_sk_map),
            "has_nst_goalies": bool(nst_g_map),
            "top_skater": f"{skaters[0]['name']} ({skaters[0]['team']}, +{skaters[0]['talent_war_84']:.2f})" if skaters else None,
            "top_goalie": f"{goalies[0]['name']} ({goalies[0]['team']}, +{goalies[0]['talent_war_84']:.2f})" if goalies else None,
        },
        "goalie_scatter": goalie_scatter,
        "players": final_players,
    }
    (season_dir / "player_cards.json").write_text(json.dumps(payload), encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build V8 Front-Office player_cards.json")
    parser.add_argument("--season", default=SEASON_ID)
    args = parser.parse_args()

    res = build_player_cards_artifact(season=args.season)
    sz_kb = (DATA_LAKE_DIR / args.season / "player_cards.json").stat().st_size / 1024.0
    print(f"\n[Player Cards V8 — {args.season}] {res['summary']['total_players']} profils · {len(res['goalie_scatter'])} gardiens scatter ({sz_kb:.0f} Ko)")

    by_name = {p["name"]: p for p in res["players"]}
    for nm in ["Connor McDavid", "David Pastrnak", "Sebastian Aho", "Connor Hellebuyck"]:
        p = by_name.get(nm)
        if not p:
            continue
        doms = " | ".join(f"{d['key'][:4].upper()} {d['avg_pct']} ({d['vs_avg_label']})" for d in p["domains"])
        comps = ", ".join(f"{c['name']} {c['sim']}%" for c in p["style_comps"])
        print(f"\n  OVR {p['ovr']} | {p['name']} ({p['team']} {p['pos']}) | Cap ${p['contract']['cap_hit_m']:.2f}M")
        print(f"    Domains : {doms}")
        print(f"    Comps   : {comps}")
        if p["pos"] != "G":
            w = p["on_ice"]["with_vs_without"]
            print(f"    On/Off  : WITH {w['on_xgf_60']}/{w['on_xga_60']} ({w['on_xgf_pct']}%) vs OFF {w['off_xgf_60']}/{w['off_xga_60']} ({w['off_xgf_pct']}%)")