from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import numpy as np
import polars as pl

from engine.config import DATA_LAKE_DIR, GAMES_PER_SEASON, SALARY_CAP_MILLIONS, SEASON_ID
from engine.schemas import PlayerValuation, WarBreakdown

# Constantes de conversion NHL (standard recherche : ~6.0 buts au-dessus du remplacement = 1 WAR)
GOALS_PER_WIN = 6.0
MIN_SALARY_M = 0.85
DOLLARS_PER_WAR_M = round(2.55 * (SALARY_CAP_MILLIONS / 104.0), 3)

# Niveau de remplacement 5v5 (en xG/60 par rapport à la moyenne NHL = 0.0)
REPL_5V5_OFF = {"F": -0.18, "D": -0.13}
REPL_5V5_DEF = {"F": -0.08, "D": -0.14}

# Priors Empirical Bayes (lissage des petits échantillons)
FINISHING_PRIOR_XG = 45.0
PP_PRIOR_HRS = 2.0
PK_PRIOR_HRS = 2.0
PP_SKATER_SHARE = 0.30
PK_SKATER_SHARE = 0.35
ST_REPL_CREDIT_60 = 0.15  # Léger crédit de remplacement pour les minutes d'unités spéciales

GOALIE_PRIOR_XG = 95.0
GOALIE_REPL_RATE = 0.025  # Un gardien de remplacement concède ~4.5% de buts en plus que l'attendu

VALID_POS = {"C", "LW", "RW", "D", "G"}


def _percentiles_against_pool(values: np.ndarray, qualified_mask: np.ndarray) -> np.ndarray:
    ref = np.sort(values[qualified_mask]) if np.any(qualified_mask) else np.sort(values)
    if len(ref) == 0:
        return np.full(len(values), 50, dtype=np.int32)
    left = np.searchsorted(ref, values, side="left")
    right = np.searchsorted(ref, values, side="right")
    ranks = left + 0.5 * (right - left)
    pct = np.rint(100.0 * ranks / len(ref)).astype(np.int32)
    return np.clip(pct, 1, 99)


def _skater_archetype(pos: str, evo: float, evd: float, pp: float, pk: float, fin: float, war: float) -> str:
    if pos == "G":
        if war >= 2.5:
            return "Elite Franchise Starter"
        if war >= 1.2:
            return "Quality Starter"
        if war >= 0.3:
            return "Tandem / 1B Goalie"
        return "Replacement / Backup"

    if pos == "D":
        if evo >= 0.8 and evd >= 0.7:
            return "Norris Two-Way #1D"
        if evo >= 0.8 or pp >= 0.4:
            return "Offensive Quarterback D"
        if evd >= 0.7 or pk >= 0.25:
            return "Shutdown Defenseman"
        if war >= 0.8:
            return "Top-4 Two-Way D"
        return "Depth / 3rd-Pair D"

    # Attaquants (C / LW / RW)
    if evo >= 1.0 and evd >= 0.5:
        return "Two-Way Superstar"
    if fin >= 0.6 and evo >= 0.6:
        return "Elite Sniper / Finisher"
    if evo >= 0.9 or pp >= 0.45:
        return "Playdriving Top-6 F"
    if evd >= 0.6 or pk >= 0.25:
        return "Selke / Shutdown Forward"
    if war >= 1.0:
        return "Impact Top-6 Forward"
    if war >= 0.3:
        return "Middle-6 Contributor"
    return "Depth / Replacement F"


def _compute_special_teams(stints_xg_df: pl.DataFrame) -> tuple[dict[int, float], dict[int, float], dict[int, float], dict[int, float]]:
    """
    Extrait les minutes et xG en Supériorité (PP) et Infériorité (PK) pour chaque patineur
    à partir de stints_xg.parquet (hors filet désert).
    """
    pp_sec: dict[int, float] = defaultdict(float)
    pp_xg: dict[int, float] = defaultdict(float)
    pk_sec: dict[int, float] = defaultdict(float)
    pk_xga: dict[int, float] = defaultdict(float)

    total_pp_hrs = 0.0
    total_pp_xg = 0.0

    st_df = stints_xg_df.filter(
        (~pl.col("is_5v5"))
        & (pl.col("duration_sec") > 0)
        & pl.col("home_goalie").is_not_null()
        & pl.col("away_goalie").is_not_null()
        & (pl.col("home_skater_count") != pl.col("away_skater_count"))
        & pl.col("home_skater_count").is_between(3, 5)
        & pl.col("away_skater_count").is_between(3, 5)
    )

    for r in st_df.select(
        ["duration_sec", "home_skater_count", "away_skater_count", "home_skaters", "away_skaters", "home_xgf", "away_xgf"]
    ).iter_rows():
        dur = float(r[0])
        h_cnt, a_cnt = int(r[1]), int(r[2])
        h_sk, a_sk = r[3], r[4]
        h_xg, a_xg = float(r[5]), float(r[6])

        if h_cnt > a_cnt:
            pp_skaters, pk_skaters, xgf_pp = h_sk, a_sk, h_xg
        else:
            pp_skaters, pk_skaters, xgf_pp = a_sk, h_sk, a_xg

        total_pp_hrs += dur / 3600.0
        total_pp_xg += xgf_pp
        for pid in pp_skaters:
            p = int(pid)
            pp_sec[p] += dur
            pp_xg[p] += xgf_pp
        for pid in pk_skaters:
            p = int(pid)
            pk_sec[p] += dur
            pk_xga[p] += xgf_pp

    lg_pp_rate = (total_pp_xg / total_pp_hrs) if total_pp_hrs > 0 else 7.8

    pp_gar_std: dict[int, float] = {}
    for pid, sec in pp_sec.items():
        hrs = sec / 3600.0
        if hrs <= 0:
            continue
        raw_diff = (pp_xg[pid] / hrs) - lg_pp_rate
        shrunk_diff = raw_diff * (hrs / (hrs + PP_PRIOR_HRS))
        pp_gar_std[pid] = (shrunk_diff * PP_SKATER_SHARE + ST_REPL_CREDIT_60) * hrs

    pk_gar_std: dict[int, float] = {}
    for pid, sec in pk_sec.items():
        hrs = sec / 3600.0
        if hrs <= 0:
            continue
        # En PK, concéder MOINS que la moyenne PP de la ligue est positif
        raw_diff = lg_pp_rate - (pk_xga[pid] / hrs)
        shrunk_diff = raw_diff * (hrs / (hrs + PK_PRIOR_HRS))
        pk_gar_std[pid] = (shrunk_diff * PK_SKATER_SHARE + ST_REPL_CREDIT_60) * hrs

    return pp_gar_std, pk_gar_std, pp_sec, pk_sec


def build_war_valuations(
    rapm_df: pl.DataFrame,
    shots_xg_df: pl.DataFrame,
    stints_xg_df: pl.DataFrame,
    rosters_df: pl.DataFrame,
    games_df: pl.DataFrame,
    bio_df: pl.DataFrame | None = None,
    cap_df: pl.DataFrame | None = None,
    penalties_df: pl.DataFrame | None = None,
) -> tuple[list[PlayerValuation], dict[str, Any]]:
    """
    Calcule le WAR/84 décomposé (EVO, EVD, Finishing, PP, PK, Penalties, GSAx),
    OVR (±CI) et la valeur marchande ($104M cap) pour tous les patineurs et gardiens,
    validés par le contrat Pydantic PlayerValuation.
    """
    # Matchs joués par équipe (pour projeter proprement au rythme de 84 matchs)
    team_gp: dict[str, int] = defaultdict(int)
    for r in games_df.select(["home_team", "away_team"]).iter_rows():
        team_gp[str(r[0])] += 1
        team_gp[str(r[1])] += 1
    avg_team_gp = float(np.mean(list(team_gp.values()))) if team_gp else 1.0

    # Registre maître des joueurs depuis rosters.parquet (dernier match joué)
    meta_df = (
        rosters_df.sort("game_id")
        .group_by("player_id")
        .agg(
            pl.col("name").last().alias("name"),
            pl.col("team").last().alias("team"),
            pl.col("pos").last().alias("pos"),
            pl.col("is_goalie").last().alias("is_goalie"),
            pl.col("game_id").n_unique().alias("gp"),
        )
    )
    meta_map = {int(r["player_id"]): r for r in meta_df.iter_rows(named=True)}

    # Tables optionnelles (Âge, Cap Hit, Pénalités NST)
    age_map: dict[int, int] = {}
    if bio_df is not None and bio_df.height > 0 and "age" in bio_df.columns:
        for r in bio_df.select(["player_id", "age"]).iter_rows():
            if r[1] is not None:
                age_map[int(r[0])] = max(17, min(48, int(r[1])))

    cap_map: dict[int, float] = {}
    if cap_df is not None and cap_df.height > 0 and "cap_hit_m" in cap_df.columns:
        for r in cap_df.select(["player_id", "cap_hit_m"]).iter_rows():
            if r[1] is not None:
                cap_map[int(r[0])] = max(0.0, float(r[1]))

    pen_gar_map: dict[int, float] = {}
    if penalties_df is not None and penalties_df.height > 0 and "pen_gar" in penalties_df.columns:
        for r in penalties_df.select(["player_id", "pen_gar"]).iter_rows():
            if r[1] is not None:
                pen_gar_map[int(r[0])] = float(r[1])

    # 1. Finition individuelle (tirs non bloqués hors filet désert)
    non_en = shots_xg_df.filter(~pl.col("is_empty_net"))
    shooter_agg = (
        non_en.filter(pl.col("shooter_id").is_not_null())
        .group_by("shooter_id")
        .agg(
            pl.col("is_goal").cast(pl.Int32).sum().alias("goals"),
            pl.col("xg_raw").sum().alias("xg"),
        )
    )
    fin_gar_std: dict[int, float] = {}
    for r in shooter_agg.iter_rows(named=True):
        pid = int(r["shooter_id"])
        xg_val = float(r["xg"] or 0.0)
        g_val = float(r["goals"] or 0.0)
        raw_gax = g_val - xg_val
        fin_gar_std[pid] = raw_gax * (xg_val / (xg_val + FINISHING_PRIOR_XG)) if xg_val > 0 else 0.0

    # 2. Gardiens : GSAx (hors filet désert)
    goalie_agg = (
        non_en.filter(pl.col("goalie_id").is_not_null())
        .group_by("goalie_id")
        .agg(
            pl.col("is_goal").cast(pl.Int32).sum().alias("ga"),
            pl.col("xg_raw").sum().alias("xga"),
            pl.len().alias("shots_against"),
        )
    )
    goalie_stats = {int(r["goalie_id"]): r for r in goalie_agg.iter_rows(named=True)}

    # 3. Unités spéciales (PP / PK)
    pp_gar_std, pk_gar_std, _pp_sec, _pk_sec = _compute_special_teams(stints_xg_df)

    # 4. Indexation du RAPM 5v5
    rapm_map = {int(r["player_id"]): r for r in rapm_df.iter_rows(named=True)}

    # Assemblage de tous les joueurs actifs (patineurs RAPM + gardiens ayant affronté au moins 1 tir)
    candidate_ids = sorted(set(rapm_map.keys()) | set(goalie_stats.keys()))
    raw_records: list[dict[str, Any]] = []

    for pid in candidate_ids:
        m = meta_map.get(pid)
        r_row = rapm_map.get(pid)
        g_row = goalie_stats.get(pid)

        is_goalie = bool(m["is_goalie"]) if m else (r_row is None and g_row is not None)
        pos_raw = str((m["pos"] if m else (r_row["pos"] if r_row else "G")) or "C").upper()
        pos = "G" if is_goalie else (pos_raw if pos_raw in (VALID_POS - {"G"}) else "C")
        team = str((m["team"] if m else (r_row["team"] if r_row else "UNK")) or "UNK")
        name = str((m["name"] if m else (r_row["name"] if r_row else f"Player {pid}")) or f"Player {pid}")

        t_gp = max(1.0, float(team_gp.get(team, avg_team_gp)))
        scale_84 = GAMES_PER_SEASON / t_gp

        if is_goalie:
            if not g_row or float(g_row["xga"] or 0.0) <= 0.0:
                continue
            xga = float(g_row["xga"])
            ga = float(g_row["ga"])
            gsax_raw = xga - ga
            gsax_shrunk = gsax_raw * (xga / (xga + GOALIE_PRIOR_XG))
            gar_std = gsax_shrunk + GOALIE_REPL_RATE * xga
            gsax_war = round((gar_std * scale_84) / GOALS_PER_WIN, 2)
            war_84 = gsax_war
            breakdown = WarBreakdown(evo=0.0, evd=0.0, finishing=0.0, pp=0.0, pk=0.0, penalties=0.0, gsax=gsax_war)
            ovr_ci = round(max(0.8, min(10.0, 6.5 / math.sqrt(max(1.0, xga / 10.0)))), 1)
            rapm_net = rapm_off = rapm_def = None
            toi_5v5 = 0.0
            qualified = xga >= 15.0
        else:
            if not r_row:
                continue
            toi_5v5 = float(r_row["toi_5v5_min"])
            toi_hrs_84 = (toi_5v5 / 60.0) * scale_84
            pos_grp = "D" if pos == "D" else "F"

            rapm_off = float(r_row["xg_off_60"])
            rapm_def = float(r_row["xg_def_60"])
            rapm_net = float(r_row["xg_net_60"])
            se_net = float(r_row["xg_se_net"])

            evo_war = round(((rapm_off - REPL_5V5_OFF[pos_grp]) * toi_hrs_84) / GOALS_PER_WIN, 2)
            evd_war = round(((rapm_def - REPL_5V5_DEF[pos_grp]) * toi_hrs_84) / GOALS_PER_WIN, 2)
            fin_war = round((fin_gar_std.get(pid, 0.0) * scale_84) / GOALS_PER_WIN, 2)
            pp_war = round((pp_gar_std.get(pid, 0.0) * scale_84) / GOALS_PER_WIN, 2)
            pk_war = round((pk_gar_std.get(pid, 0.0) * scale_84) / GOALS_PER_WIN, 2)
            pen_war = round((pen_gar_map.get(pid, 0.0) * scale_84) / GOALS_PER_WIN, 2)

            war_84 = round(evo_war + evd_war + fin_war + pp_war + pk_war + pen_war, 2)
            breakdown = WarBreakdown(
                evo=evo_war,
                evd=evd_war,
                finishing=fin_war,
                pp=pp_war,
                pk=pk_war,
                penalties=pen_war,
                gsax=0.0,
            )
            ovr_ci = round(max(0.5, min(10.0, se_net * 14.0)), 1)
            qualified = toi_5v5 >= 60.0

        ovr = round(max(50.0, min(99.0, 73.0 + war_84 * 7.0)))
        d_per_war = DOLLARS_PER_WAR_M * (0.72 if is_goalie else 1.0)
        market_val = round(max(MIN_SALARY_M, MIN_SALARY_M + max(0.0, war_84) * d_per_war), 2)
        cap_hit = round(cap_map.get(pid, 0.0), 2)
        surplus = round(market_val - cap_hit, 2) if cap_hit > 0.0 else 0.0

        archetype = _skater_archetype(
            pos,
            breakdown.evo,
            breakdown.evd,
            breakdown.pp,
            breakdown.pk,
            breakdown.finishing,
            war_84,
        )

        raw_records.append(
            {
                "player_id": pid,
                "name": name,
                "team": team,
                "pos": pos,
                "age": age_map.get(pid, 26),
                "war_84": war_84,
                "ovr": ovr,
                "ovr_ci": ovr_ci,
                "breakdown": breakdown,
                "rapm_net_60": round(rapm_net, 3) if rapm_net is not None else None,
                "rapm_off_60": round(rapm_off, 3) if rapm_off is not None else None,
                "rapm_def_60": round(rapm_def, 3) if rapm_def is not None else None,
                "rapm_toi_5v5": round(toi_5v5, 1),
                "cap_hit_m": cap_hit,
                "market_value_m": market_val,
                "surplus_m": surplus,
                "archetype": archetype,
                "_qualified": qualified,
            }
        )

    # Percentiles WAR/84 calculés sur le pool qualifié
    war_arr = np.array([r["war_84"] for r in raw_records], dtype=np.float64)
    qual_arr = np.array([r["_qualified"] for r in raw_records], dtype=bool)
    war_pcts = _percentiles_against_pool(war_arr, qual_arr)

    valuations: list[PlayerValuation] = []
    for rec, pct in zip(raw_records, war_pcts):
        rec.pop("_qualified")
        rec["war_pct"] = int(pct)
        valuations.append(PlayerValuation(**rec))

    valuations.sort(key=lambda p: p.war_84, reverse=True)

    skaters = [p for p in valuations if p.pos != "G"]
    goalies = [p for p in valuations if p.pos == "G"]
    summary = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_players": len(valuations),
        "skaters": len(skaters),
        "goalies": len(goalies),
        "salary_cap_m": SALARY_CAP_MILLIONS,
        "dollars_per_war_m": DOLLARS_PER_WAR_M,
        "has_cap_data": bool(cap_map),
        "has_bio_data": bool(age_map),
        "top_skater": f"{skaters[0].name} ({skaters[0].team}, +{skaters[0].war_84:.2f})" if skaters else None,
        "top_goalie": f"{goalies[0].name} ({goalies[0].team}, +{goalies[0].war_84:.2f})" if goalies else None,
    }
    return valuations, summary


def run_war_pipeline(season: str = SEASON_ID) -> tuple[list[PlayerValuation], dict[str, Any]]:
    """Exécute le modèle WAR/84 complet et sauvegarde war_valuations.parquet + war_board.json."""
    season_dir = DATA_LAKE_DIR / season
    rapm_df = pl.read_parquet(season_dir / "rapm_5v5.parquet")
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    stints_df = pl.read_parquet(season_dir / "stints_xg.parquet")
    rosters_df = pl.read_parquet(season_dir / "rosters.parquet")
    games_df = pl.read_parquet(season_dir / "games.parquet")

    bio_path = season_dir / "player_bio.parquet"
    cap_path = season_dir / "cap_hits.parquet"
    pen_path = season_dir / "penalties_nst.parquet"

    valuations, summary = build_war_valuations(
        rapm_df=rapm_df,
        shots_xg_df=shots_df,
        stints_xg_df=stints_df,
        rosters_df=rosters_df,
        games_df=games_df,
        bio_df=pl.read_parquet(bio_path) if bio_path.exists() else None,
        cap_df=pl.read_parquet(cap_path) if cap_path.exists() else None,
        penalties_df=pl.read_parquet(pen_path) if pen_path.exists() else None,
    )

    flat_rows = []
    for p in valuations:
        d = p.model_dump()
        bd = d.pop("breakdown")
        flat_rows.append({**d, **bd})
    pl.DataFrame(flat_rows).write_parquet(season_dir / "war_valuations.parquet", compression="zstd")

    payload = {
        "season": season,
        "summary": summary,
        "players": [p.model_dump() for p in valuations],
    }
    (season_dir / "war_board.json").write_text(json.dumps(payload), encoding="utf-8")
    return valuations, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute decomposed WAR/84, OVR & Market Values")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    args = parser.parse_args()

    vals, info = run_war_pipeline(season=args.season)
    print(
        f"\n[WAR/84 V1 PRO — {args.season}] {info['total_players']} joueurs validés Pydantic "
        f"({info['skaters']} patineurs, {info['goalies']} gardiens) | Cap=${info['salary_cap_m']}M"
    )
    print("\n  Top 12 NHL WAR/84 (Patineurs) :")
    skaters = [p for p in vals if p.pos != "G"][:12]
    for rk, p in enumerate(skaters, start=1):
        b = p.breakdown
        print(
            f"   {rk:2d}. {p.name:21s} ({p.team} {p.pos:2s}) | WAR {p.war_84:+5.2f} | "
            f"EVO {b.evo:+4.2f} EVD {b.evd:+4.2f} FIN {b.finishing:+4.2f} PP {b.pp:+4.2f} PK {b.pk:+4.2f} | "
            f"OVR {p.ovr} (±{p.ovr_ci}) | Mkt ${p.market_value_m:5.2f}M"
        )
    print("\n  Top 5 Gardiens (GSAx WAR/84) :")
    for rk, g in enumerate([p for p in vals if p.pos == "G"][:5], start=1):
        print(
            f"   {rk:2d}. {g.name:21s} ({g.team} G ) | WAR {g.war_84:+5.2f} | "
            f"OVR {g.ovr} (±{g.ovr_ci}) | Mkt ${g.market_value_m:5.2f}M | {g.archetype}"
        )