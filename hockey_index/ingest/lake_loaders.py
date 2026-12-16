"""Chargeurs SSOT depuis data_lake/ : NHL API, NST, MoneyPuck (3 saisons), EDGE et RAPM."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from engine.config import GAMES_PER_SEASON
from engine.models.war import GOALS_PER_WIN


def col_ci(row: dict[str, Any], *names: str, default: float = 0.0) -> float:
    for n in names:
        if n in row and row[n] is not None:
            try:
                return float(row[n])
            except (TypeError, ValueError):
                pass
    return default


def load_indexed_parquet(path: Path, id_col: str = "player_id") -> dict[int, dict[str, Any]]:
    if not path.exists():
        return {}
    df = pl.read_parquet(path)
    if id_col not in df.columns:
        return {}
    return {int(r[id_col]): r for r in df.iter_rows(named=True) if r.get(id_col) is not None}


def load_moneypuck_skaters(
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
    pid_c, sit_c = cols_low.get("playerid"), cols_low.get("situation")
    if not pid_c or not sit_c:
        return by_all, by_5v5, by_pp, by_pk

    for row in df.iter_rows(named=True):
        pid = row.get(pid_c)
        if pid is None:
            continue
        pid_i = int(pid)
        low = {k.lower(): v for k, v in row.items()}
        sit = str(row.get(sit_c) or "").lower()
        if sit == "all":
            by_all[pid_i] = low
        elif sit == "5on5":
            by_5v5[pid_i] = low
        elif sit == "5on4":
            by_pp[pid_i] = low
        elif sit == "4on5":
            by_pk[pid_i] = low
    return by_all, by_5v5, by_pp, by_pk


def load_moneypuck_goalies(
    path: Path,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    g_all: dict[int, dict[str, Any]] = {}
    g_5v5: dict[int, dict[str, Any]] = {}
    g_pk: dict[int, dict[str, Any]] = {}
    if not path.exists():
        return g_all, g_5v5, g_pk

    df = pl.read_parquet(path)
    cols_low = {c.lower(): c for c in df.columns}
    pid_c, sit_c = cols_low.get("playerid"), cols_low.get("situation")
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


def estimate_history_season(
    sk_path: Path,
    g_path: Path,
    ref_sk_mean: float,
    ref_sk_std: float,
) -> dict[int, dict[str, float]]:
    """Estime le WAR 84 MJ et le TOI historique d'une saison MoneyPuck (2024 ou 2025)."""
    out: dict[int, dict[str, float]] = {}
    by_all, by_5v5, by_pp, by_pk = load_moneypuck_skaters(sk_path)

    raw_sk: list[tuple[int, float, dict[str, float]]] = []
    for pid, r_all in by_all.items():
        gp = col_ci(r_all, "games_played")
        if gp < 5:
            continue
        pos = str(r_all.get("position") or "C").upper()
        is_d = pos == "D"
        scale_84 = GAMES_PER_SEASON / max(20.0, gp)

        r5 = by_5v5.get(pid, {})
        toi5_min = col_ci(r5, "icetime") / 60.0
        toi5_hrs = max(0.05, toi5_min / 60.0)
        on_xgf, on_xga = col_ci(r5, "onice_f_xgoals"), col_ci(r5, "onice_a_xgoals")
        on_pct = col_ci(r5, "onice_xgoalspercentage", default=0.50)
        off_pct = col_ci(r5, "office_xgoalspercentage", default=0.50)
        rel_xg_pct = (on_pct - off_pct) * (100.0 if abs(on_pct) <= 1.05 else 1.0)

        goals = col_ci(r_all, "i_f_goals")
        ixg = col_ci(r_all, "i_f_flurryscorevenueadjustedxgoals", "i_f_xgoals")
        a1, a2 = col_ci(r_all, "i_f_primaryassists"), col_ci(r_all, "i_f_secondaryassists")
        fin_gar = (goals - ixg) * (ixg / (ixg + 35.0)) if ixg > 0 else 0.0
        play_gar = ((a1 + 0.5 * a2) - gp * (0.14 if is_d else 0.19)) * 0.38
        net_xg_gar = (on_xgf - on_xga) * 0.35 + (rel_xg_pct / 100.0) * max(1.0, toi5_hrs) * 0.90

        pp_row = by_pp.get(pid, {})
        pp_hrs = col_ci(pp_row, "icetime") / 3600.0
        pp_gar = ((col_ci(pp_row, "onice_f_xgoals") - 7.5 * pp_hrs) * 0.35 + 0.16 * pp_hrs) if pp_hrs > 0.2 else 0.0

        pk_row = by_pk.get(pid, {})
        pk_hrs = col_ci(pk_row, "icetime") / 3600.0
        pk_gar = ((7.5 * pk_hrs - col_ci(pk_row, "onice_a_xgoals")) * 0.35 + 0.16 * pk_hrs) if pk_hrs > 0.2 else 0.0

        drawn = col_ci(r_all, "penaltiesdrawn", "i_f_penaltiesdrawn")
        taken = col_ci(r_all, "penalties", "i_f_penalties")
        pen_gar = 0.16 * (drawn - taken) * ((drawn + taken) / (drawn + taken + 14.0)) if (drawn + taken) > 0 else 0.0
        repl_gar = (0.34 if is_d else 0.38) * toi5_hrs
        raw_war = ((net_xg_gar + fin_gar + play_gar + pp_gar + pk_gar + pen_gar + repl_gar) * scale_84) / GOALS_PER_WIN

        raw_sk.append(
            (
                pid,
                raw_war,
                {
                    "rel": round(min(1.0, gp / 60.0), 3),
                    "toi_all_min": round(col_ci(r_all, "icetime") / 60.0, 1),
                    "xgf_pct": round(on_pct * (100.0 if on_pct <= 1.05 else 1.0), 1),
                },
            )
        )

    if raw_sk:
        arr = np.array([x[1] for x in raw_sk], dtype=np.float64)
        mu, sd = float(np.mean(arr)), max(0.25, float(np.std(arr)))
        for pid, rw, info in raw_sk:
            info["war"] = round(float(np.clip(ref_sk_mean + ((rw - mu) / sd) * ref_sk_std, -2.5, 7.5)), 2)
            out[pid] = info

    g_all, _, _ = load_moneypuck_goalies(g_path)
    for pid, rg in g_all.items():
        gp = col_ci(rg, "games_played")
        xga, ga = col_ci(rg, "xgoals"), col_ci(rg, "goals")
        if gp < 5 or xga <= 5.0:
            continue
        gsax_shrunk = (xga - ga) * (xga / (xga + 95.0))
        scale_84 = min(2.2, 55.0 / max(22.0, gp))
        gar_84 = (gsax_shrunk + 0.032 * xga) * scale_84
        out[pid] = {
            "war": round(float(np.clip(gar_84 / GOALS_PER_WIN, -2.5, 5.5)), 2),
            "rel": round(min(1.0, gp / 40.0), 3),
            "toi_all_min": round(col_ci(rg, "icetime") / 60.0, 1),
        }
    return out


def blend_3y_war(cur_war: float, cur_rel: float, h25: dict[str, float] | None, h24: dict[str, float] | None) -> float:
    w_c = 0.50 * max(0.35, cur_rel)
    num, den = w_c * cur_war, w_c
    if h25 is not None and "war" in h25:
        w1 = 0.33 * float(h25.get("rel", 0.7))
        num += w1 * float(h25["war"])
        den += w1
    if h24 is not None and "war" in h24:
        w2 = 0.17 * float(h24.get("rel", 0.7))
        num += w2 * float(h24["war"])
        den += w2
    return round(num / max(0.01, den), 2)