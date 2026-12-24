"""Science V4 artifact builder: NHL EDGE Skaters + MoneyPuck/EDGE Goalie Lab."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polars as pl


ROOT = Path(__file__).resolve().parents[1]
LAKE_CUR = ROOT / "data_lake" / "20262027"
LAKE_HIST = ROOT / "data_lake" / "history"
OUT_PATH = ROOT / "web" / "public" / "data" / "edge_goalie_lab.json"


def _f(val: Any, default: float | None = None) -> float | None:
    if val is None:
        return default
    try:
        out = float(val)
        if out != out:  # NaN check
            return default
        return out
    except (TypeError, ValueError):
        return default


def _i(val: Any, default: int | None = None) -> int | None:
    v = _f(val)
    return int(round(v)) if v is not None else default


def _norm_pct(val: Any) -> float | None:
    v = _f(val)
    if v is None:
        return None
    if 0.0 < v <= 1.0:
        return round(v * 100.0, 1)
    return round(v, 1)


def _season_label(code: int) -> str:
    return f"{code}-{str(code + 1)[-2:]}"


def _build_skaters_edge() -> dict[str, dict[str, Any]]:
    p = LAKE_CUR / "edge_skaters.parquet"
    if not p.exists():
        return {}
    df = pl.read_parquet(p)
    out: dict[str, dict[str, Any]] = {}
    for row in df.to_dicts():
        pid = _i(row.get("player_id"))
        if not pid:
            continue
        rec = {
            "player_id": pid,
            "max_speed_mph": round(v, 2) if (v := _f(row.get("edge_max_speed_mph"))) is not None else None,
            "max_speed_pct": round(v, 1) if (v := _f(row.get("edge_max_speed_pct"))) is not None else None,
            "bursts_20": _i(row.get("edge_bursts_20")),
            "bursts_20_pct": round(v, 1) if (v := _f(row.get("edge_bursts_20_pct"))) is not None else None,
            "bursts_22": _i(row.get("edge_bursts_22")),
            "shot_speed_mph": round(v, 1) if (v := _f(row.get("edge_shot_speed_mph"))) is not None else None,
            "shot_speed_pct": round(v, 1) if (v := _f(row.get("edge_shot_speed_pct"))) is not None else None,
            "distance_mi": round(v, 2) if (v := _f(row.get("edge_distance_mi"))) is not None else None,
            "distance_pct": round(v, 1) if (v := _f(row.get("edge_distance_pct"))) is not None else None,
            "oz_pct": _norm_pct(row.get("edge_oz_pct")),
            "oz_pct_rank": round(v, 1) if (v := _f(row.get("edge_oz_pct_rank"))) is not None else None,
            "dz_pct": _norm_pct(row.get("edge_dz_pct")),
            "dz_pct_rank": round(v, 1) if (v := _f(row.get("edge_dz_pct_rank"))) is not None else None,
            "hd_sog": _i(row.get("edge_hd_sog")),
            "hd_goals": _i(row.get("edge_hd_goals")),
        }
        out[str(pid)] = rec
    return out


def _zone_split(row: dict[str, Any], prefix: str) -> dict[str, Any]:
    shots = _f(row.get(f"{prefix}Shots"), 0.0) or 0.0
    goals = _f(row.get(f"{prefix}Goals"), 0.0) or 0.0
    xg = _f(row.get(f"{prefix}xGoals"), 0.0) or 0.0
    saves = max(0.0, shots - goals)
    sv_pct = (saves / shots) if shots > 0 else 0.0
    xsv_pct = ((shots - xg) / shots) if shots > 0 else 0.0
    return {
        "shots": int(round(shots)),
        "goals": int(round(goals)),
        "xga": round(xg, 2),
        "sv_pct": round(sv_pct, 3),
        "xsv_pct": round(xsv_pct, 3),
        "gsax": round(xg - goals, 2),
    }


def _summarize_mp_row(row: dict[str, Any]) -> dict[str, Any]:
    gp = _i(row.get("games_played"), 0) or 0
    toi_sec = _f(row.get("icetime"), 0.0) or 0.0
    toi_min = toi_sec / 60.0
    shots = _f(row.get("ongoal"), 0.0) or 0.0
    goals = _f(row.get("goals"), 0.0) or 0.0
    xga = _f(row.get("xGoals"), 0.0) or 0.0
    flurry_xga = _f(row.get("flurryAdjustedxGoals"), xga)
    if flurry_xga is None:
        flurry_xga = xga
    saves = max(0.0, shots - goals)
    sv_pct = (saves / shots) if shots > 0 else 0.0
    xsv_pct = ((shots - xga) / shots) if shots > 0 else 0.0
    gsax = xga - goals
    gsax_60 = (gsax / (toi_min / 60.0)) if toi_min >= 30.0 else 0.0
    gaa = (goals * 60.0 / toi_min) if toi_min > 0 else 0.0
    xgaa = (xga * 60.0 / toi_min) if toi_min > 0 else 0.0
    reb = _f(row.get("rebounds"), 0.0) or 0.0
    xreb = _f(row.get("xRebounds"), 0.0) or 0.0
    frz = _f(row.get("freeze"), 0.0) or 0.0
    xfrz = _f(row.get("xFreeze"), 0.0) or 0.0

    return {
        "gp": gp,
        "toi_min": round(toi_min, 1),
        "shots": int(round(shots)),
        "saves": int(round(saves)),
        "goals": int(round(goals)),
        "xga": round(xga, 2),
        "sv_pct": round(sv_pct, 3),
        "xsv_pct": round(xsv_pct, 3),
        "gsax": round(gsax, 2),
        "gsax_60": round(gsax_60, 2),
        "flurry_gsax": round(flurry_xga - goals, 2),
        "gaa": round(gaa, 2),
        "xgaa": round(xgaa, 2),
        "rebounds_vs_exp": round(reb - xreb, 2),
        "freeze_vs_exp": round(frz - xfrz, 2),
        "hd": _zone_split(row, "highDanger"),
        "md": _zone_split(row, "mediumDanger"),
        "ld": _zone_split(row, "lowDanger"),
    }


def _build_goalie_lab() -> dict[str, Any]:
    edge_g_map: dict[int, dict[str, Any]] = {}
    p_edge_g = LAKE_CUR / "edge_goalies.parquet"
    if p_edge_g.exists():
        for row in pl.read_parquet(p_edge_g).to_dicts():
            pid = _i(row.get("player_id"))
            if pid:
                edge_g_map[pid] = {
                    "above_900_pct": round(v, 1) if (v := _f(row.get("edge_g_above_900"))) is not None else None,
                    "edge_sv_pct": _f(row.get("edge_g_sv_pct")),
                    "edge_hd_sv_pct": _f(row.get("edge_g_hd_sv_pct")),
                }

    # Historical 3-season trajectories (2024-25, 2025-26, 2026-27)
    history_by_pid: dict[int, list[dict[str, Any]]] = {}
    hist_files = [
        (LAKE_HIST / "moneypuck_goalies_2024.parquet", 2024),
        (LAKE_HIST / "moneypuck_goalies_2025.parquet", 2025),
        (LAKE_CUR / "moneypuck_goalies.parquet", 2026),
    ]
    for path, season_code in hist_files:
        if not path.exists():
            continue
        df_h = pl.read_parquet(path)
        all_rows = df_h.filter(pl.col("situation").cast(pl.Utf8) == "all").to_dicts()
        for r in all_rows:
            pid = _i(r.get("playerId"))
            if not pid:
                continue
            s = _summarize_mp_row(r)
            history_by_pid.setdefault(pid, []).append(
                {
                    "season": _season_label(season_code),
                    "team": str(r.get("team") or "").upper(),
                    "gp": s["gp"],
                    "toi_min": s["toi_min"],
                    "sv_pct": s["sv_pct"],
                    "xsv_pct": s["xsv_pct"],
                    "gsax": s["gsax"],
                    "gsax_60": s["gsax_60"],
                    "hd_sv_pct": s["hd"]["sv_pct"],
                }
            )

    p_cur = LAKE_CUR / "moneypuck_goalies.parquet"
    if not p_cur.exists():
        return {"goalies": [], "bos_goalies": [], "league_avg": {}}

    df_cur = pl.read_parquet(p_cur)
    by_sit: dict[tuple[int, str], dict[str, Any]] = {}
    for row in df_cur.to_dicts():
        pid = _i(row.get("playerId"))
        sit = str(row.get("situation") or "").lower()
        if pid and sit:
            by_sit[(pid, sit)] = row

    goalies: list[dict[str, Any]] = []
    tot_shots = 0
    tot_goals = 0
    tot_xga = 0.0
    tot_hd_shots = 0
    tot_hd_goals = 0

    for (pid, sit), row in by_sit.items():
        if sit != "all":
            continue
        summary = _summarize_mp_row(row)
        if summary["gp"] <= 0:
            continue

        team = str(row.get("team") or "NHL").upper()
        name = str(row.get("name") or f"Goalie #{pid}")
        tot_shots += summary["shots"]
        tot_goals += summary["goals"]
        tot_xga += summary["xga"]
        tot_hd_shots += summary["hd"]["shots"]
        tot_hd_goals += summary["hd"]["goals"]

        s5_row = by_sit.get((pid, "5on5"))
        pk_row = by_sit.get((pid, "4on5"))
        s5_sum = _summarize_mp_row(s5_row) if s5_row else None
        pk_sum = _summarize_mp_row(pk_row) if pk_row else None

        edge_info = edge_g_map.get(pid, {})
        goalies.append(
            {
                "player_id": pid,
                "name": name,
                "team": team,
                "headshot": f"https://assets.nhle.com/mugs/nhl/20262027/{team}/{pid}.png",
                **summary,
                "s5_sv_pct": s5_sum["sv_pct"] if s5_sum else None,
                "s5_gsax": s5_sum["gsax"] if s5_sum else None,
                "pk_sv_pct": pk_sum["sv_pct"] if pk_sum else None,
                "pk_gsax": pk_sum["gsax"] if pk_sum else None,
                "above_900_pct": edge_info.get("above_900_pct"),
                "history": history_by_pid.get(pid, []),
            }
        )

    goalies.sort(key=lambda g: (g["gsax"], g["toi_min"]), reverse=True)
    for rank, g in enumerate(goalies, 1):
        g["gsax_rank"] = rank

    bos_goalies = sorted(
        [g for g in goalies if g["team"] == "BOS"],
        key=lambda g: g["toi_min"],
        reverse=True,
    )

    league_avg = {
        "goalie_count": len(goalies),
        "sv_pct": round((tot_shots - tot_goals) / tot_shots, 3) if tot_shots else 0.900,
        "xsv_pct": round((tot_shots - tot_xga) / tot_shots, 3) if tot_shots else 0.900,
        "hd_sv_pct": round((tot_hd_shots - tot_hd_goals) / tot_hd_shots, 3) if tot_hd_shots else 0.820,
    }
    return {
        "goalies": goalies,
        "bos_goalies": bos_goalies,
        "league_avg": league_avg,
    }


def build_edge_goalie_artifact() -> dict[str, Any]:
    skaters_edge = _build_skaters_edge()
    goalie_lab = _build_goalie_lab()
    payload = {
        "season": "20262027",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skaters_count": len(skaters_edge),
        "skaters_edge": skaters_edge,
        "goalie_lab": goalie_lab,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload


if __name__ == "__main__":
    art = build_edge_goalie_artifact()
    gl = art["goalie_lab"]
    print(f"[OK] {OUT_PATH.as_posix()} genere ({art['skaters_count']} skaters EDGE, {len(gl['goalies'])} goalies NHL)")
    print("\n=== BOS GOALIES (2026-27 + TRAJECTOIRE 3 SAISONS) ===")
    for g in gl["bos_goalies"]:
        hist = " | ".join(f"{h['season']}: {h['gsax']:+.1f} GSAx ({h['sv_pct']:.3f})" for h in g["history"])
        print(
            f"  {g['name']} | {g['gp']} GP ({g['toi_min']}m) | SV% {g['sv_pct']:.3f} (xSV {g['xsv_pct']:.3f}) | "
            f"GSAx {g['gsax']:+.2f} | HD SV% {g['hd']['sv_pct']:.3f} | >900: {g['above_900_pct']}% | {hist}"
        )
    print("\n=== TOP 5 NHL GOALIES (GSAx 2026-27) ===")
    for g in gl["goalies"][:5]:
        print(f"  #{g['gsax_rank']:02d} {g['name']} ({g['team']}) | {g['gp']} GP | GSAx {g['gsax']:+.2f} | SV% {g['sv_pct']:.3f}")
    p_pasta = art["skaters_edge"].get("8477956")
    print("\n=== SAMPLE EDGE SKATER (David Pastrnak #8477956) ===")
    print(" ", p_pasta)
