"""Orchestrateur métier V2.2 : assemble PlayerCardPayload, audite QA et publie player_cards_v2.json."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from hockey_index.config.constants import DATA_LAKE_DIR, GAMES_PER_SEASON, SALARY_CAP_MILLIONS, SEASON_ID
from hockey_index.config.team_themes import TEAM_THEMES
from hockey_index.config.weights import Cohort
from hockey_index.engine.aggregators import ZONE_NAMES, aggregate_shots, aggregate_stints, pct_breakdown
from hockey_index.engine.archetype import build_scouting_dna_text, classify_archetype, classify_deployment
from hockey_index.engine.cohort import assign_line_tags_by_team, compute_sample_guard, resolve_cohort_and_pos
from hockey_index.engine.dynamics import build_war_trajectory_5y, compute_irs, compute_its
from hockey_index.engine.gradeboard import build_gradeboard_12d, build_position_module, build_rapm_rows
from hockey_index.engine.scoring import score_goalie_cohort, score_skater_cohort
from hockey_index.engine.valuation import build_valuation_3y, compute_style_comps_v2, layout_wowy_dumbbells
from hockey_index.ingest.lake_loaders import (
    blend_3y_war,
    col_ci,
    estimate_history_season,
    load_indexed_parquet,
    load_moneypuck_goalies,
    load_moneypuck_skaters,
)
from hockey_index.ingest.nationality import resolve_nationality_iso3
from hockey_index.ingest.puckpedia import ContractCrosswalk
from hockey_index.qa.pre_render_audit import audit_payload
from hockey_index.schemas.payload import (
    EdgeSummary,
    FullLogBlock,
    IdentityBlock,
    MetaBlock,
    OverviewBlock,
    PlayerCardPayload,
    RoleDnaBlock,
    SampleGuardBlock,
    ScoreStateSplit,
    WithVsBench,
)


def _clamp_pct_opt(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(max(1, min(99, round(float(val)))))
    except (TypeError, ValueError):
        return None


def _split_name(full_name: str) -> tuple[str, str]:
    parts = str(full_name or "Unknown Player").strip().split()
    if len(parts) <= 1:
        return parts[0] if parts else "Unknown", ""
    return parts[0], " ".join(parts[1:])


def _clean_team(code: str) -> str:
    c = str(code or "NHL").strip().upper()[:3]
    return c if len(c) == 3 else "NHL"


def build_v2_artifact(season: str = SEASON_ID, publish_web: bool = False) -> dict[str, Any]:
    season_dir = DATA_LAKE_DIR / season
    hist_dir = DATA_LAKE_DIR / "history"
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    war_df = pl.read_parquet(season_dir / "war_valuations.parquet")
    rapm_map = load_indexed_parquet(season_dir / "rapm_5v5.parquet")
    st_rapm_map = load_indexed_parquet(season_dir / "rapm_special_teams.parquet")
    sp_iso_map = load_indexed_parquet(season_dir / "spatial_isolated_5v5.parquet")
    meta_map = load_indexed_parquet(season_dir / "player_meta.parquet")
    nst_sk = load_indexed_parquet(season_dir / "nst_skaters_5v5.parquet")
    edge_sk = load_indexed_parquet(season_dir / "edge_skaters.parquet")
    edge_g = load_indexed_parquet(season_dir / "edge_goalies.parquet")
    mp_all, mp_5v5, _mp_pp, _mp_pk = load_moneypuck_skaters(season_dir / "moneypuck_skaters.parquet")
    mp_g_all, mp_g_5v5, mp_g_pk = load_moneypuck_goalies(season_dir / "moneypuck_goalies.parquet")
    crosswalk = ContractCrosswalk(season_dir)

    sk_cur_wars = war_df.filter(pl.col("pos") != "G")["war_84"].to_numpy()
    ref_mu = float(np.mean(sk_cur_wars)) if len(sk_cur_wars) else 0.7
    ref_sd = max(0.4, float(np.std(sk_cur_wars))) if len(sk_cur_wars) else 1.2
    hist_24 = estimate_history_season(hist_dir / "moneypuck_skaters_2024.parquet", hist_dir / "moneypuck_goalies_2024.parquet", ref_mu, ref_sd)
    hist_25 = estimate_history_season(hist_dir / "moneypuck_skaters_2025.parquet", hist_dir / "moneypuck_goalies_2025.parquet", ref_mu, ref_sd)

    war_lookup = {int(r["player_id"]): float(r["war_84"]) for r in war_df.iter_rows(named=True)}
    name_lookup = {int(r["player_id"]): str(r["name"]) for r in war_df.iter_rows(named=True)}
    team_lookup = {int(r["player_id"]): _clean_team(str(r["team"])) for r in war_df.iter_rows(named=True)}

    stints_df = pl.read_parquet(season_dir / "stints_xg.parquet")
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    st_agg = aggregate_stints(stints_df, war_lookup, team_lookup)
    sh_agg = aggregate_shots(shots_df, stints_df=stints_df)

    # Passe 1 : extraction des contextes SSOT et attribution des cohortes
    contexts: list[dict[str, Any]] = []
    for row in war_df.iter_rows(named=True):
        pid = int(row["player_id"])
        full_name = str(row["name"])
        tm = _clean_team(str(row["team"]))
        m = meta_map.get(pid, {})
        rp = rapm_map.get(pid, {})
        st_rp = st_rapm_map.get(pid, {})
        sp_iso = sp_iso_map.get(pid, {})
        oi = st_agg["oi"].get(pid, {})
        nst = nst_sk.get(pid, {})
        mpa, mp5 = mp_all.get(pid, {}), mp_5v5.get(pid, {})
        mpg, mpg5, mpgpk = mp_g_all.get(pid, {}), mp_g_5v5.get(pid, {}), mp_g_pk.get(pid, {})
        es, eg = edge_sk.get(pid, {}), edge_g.get(pid, {})

        toi5_sec = float(oi.get("toi5_sec", 0.0))
        toi5_min = toi5_sec / 60.0
        pp_min = float(oi.get("pp_sec", 0.0)) / 60.0
        pk_min = float(oi.get("pk_sec", 0.0)) / 60.0
        toi5_hrs = max(0.25, toi5_min / 60.0)

        fo_w_5 = col_ci(mp5, "faceoffswon")
        fo_l_5 = col_ci(mp5, "faceoffslost")
        fo_w_all = col_ci(mpa, "faceoffswon")
        fo_l_all = col_ci(mpa, "faceoffslost")
        shoots = str(m.get("shoots") or "L").strip().upper() or "L"
        assign = resolve_cohort_and_pos(str(row["pos"]), shoots, fo_w_5 + fo_l_5, toi5_min)
        cohort: Cohort = assign.cohort
        is_g = cohort == "G"

        gp = int(m.get("gp") or col_ci(mpa, "games_played") or col_ci(mpg, "games_played") or 0)
        age = max(17, min(50, int(m.get("age") or row["age"] or 25)))
        toi_pg = float(m.get("toi_pg_min") or round((toi5_min + pp_min + pk_min) / max(1, gp), 1))
        toi_all_min = max(toi5_min + pp_min + pk_min, gp * toi_pg)
        toi_all_hrs = max(0.25, toi_all_min / 60.0)

        # SSOT On-Ice 5v5 unique
        xgf_s, xga_s = float(oi.get("xgf", 0.0)), float(oi.get("xga", 0.0))
        cf_s, ca_s = float(oi.get("cf", 0.0)), float(oi.get("ca", 0.0))
        gf_s, ga_s = float(oi.get("gf", 0.0)), float(oi.get("ga", 0.0))
        pbp_on_xgf60 = (xgf_s / toi5_hrs) if toi5_min > 5 else 2.50
        pbp_on_xga60 = (xga_s / toi5_hrs) if toi5_min > 5 else 2.50

        tm_sec, tm_xgf, tm_xga = st_agg["team_5v5"].get(tm, [0.0, 0.0, 0.0])
        off_sec = tm_sec - toi5_sec
        if off_sec >= 1800.0 and tm_xgf >= xgf_s and tm_xga >= xga_s:
            pbp_off_xgf60 = (tm_xgf - xgf_s) / (off_sec / 3600.0)
            pbp_off_xga60 = (tm_xga - xga_s) / (off_sec / 3600.0)
        else:
            pbp_off_xgf60, pbp_off_xga60 = 2.50, 2.50

        on_xgf_60 = round(float(nst.get("nst_xgf_60") or pbp_on_xgf60), 2) if toi5_min > 5 else 2.50
        on_xga_60 = round(float(nst.get("nst_xga_60") or pbp_on_xga60), 2) if toi5_min > 5 else 2.50
        on_xgf_pct = round(100.0 * on_xgf_60 / max(0.01, on_xgf_60 + on_xga_60), 1)
        rel_xgf_60 = round(pbp_on_xgf60 - pbp_off_xgf60, 2)
        rel_xga_60 = round(pbp_on_xga60 - pbp_off_xga60, 2)
        off_xgf_60 = round(max(0.50, on_xgf_60 - rel_xgf_60), 2)
        off_xga_60 = round(max(0.50, on_xga_60 - rel_xga_60), 2)
        off_xgf_pct = round(100.0 * off_xgf_60 / max(0.01, off_xgf_60 + off_xga_60), 1)
        rel_xgf_pct = round(on_xgf_pct - off_xgf_pct, 1)

        # Boosters V2.1 patineurs : Rush/Rebound/Cycle xG, Playmaking 5v5, Avg Shift & OTF%
        sp = sh_agg["sk_sp"].get(pid, {})
        ixg = float(sp.get("ixg", 0.0))
        rush_xg = float(sp.get("rush_xg", 0.0))
        reb_xg = float(sp.get("reb_xg", 0.0))
        cycle_xg = max(0.0, float(sp.get("cycle_xg", 0.0)))
        tot_orig = max(0.01, rush_xg + reb_xg + cycle_xg)
        rush_pct = int(round(100.0 * rush_xg / tot_orig)) if ixg > 0.05 else 0
        reb_pct = int(round(100.0 * reb_xg / tot_orig)) if ixg > 0.05 else 0
        cycle_pct = max(0, 100 - rush_pct - reb_pct) if ixg > 0.05 else 100
        xg_origin = {
            "cycle_pct": cycle_pct, "rush_pct": rush_pct, "rebound_pct": reb_pct,
            "cycle_xg": round(cycle_xg, 2), "rush_xg": round(rush_xg, 2), "rebound_xg": round(reb_xg, 2),
        }

        mp5_ixg = col_ci(mp5, "i_f_flurryscorevenueadjustedxgoals", "i_f_xgoals")
        mp5_hrs = col_ci(mp5, "icetime") / 3600.0
        ixg_5v5_60 = (mp5_ixg / mp5_hrs) if mp5_hrs >= 0.25 else (ixg / max(0.25, (toi5_min + pp_min) / 60.0)) * 0.75
        teammate_xgf_60 = round(max(0.0, on_xgf_60 - ixg_5v5_60), 2)

        mp_ice_sec = col_ci(mpa, "icetime")
        mp_shifts = col_ci(mpa, "shifts", "i_f_shifts")
        avg_shift_sec = round(mp_ice_sec / mp_shifts, 1) if mp_shifts > 0 else 0.0
        st_oz = col_ci(mpa, "i_f_ozoneshiftstarts")
        st_dz = col_ci(mpa, "i_f_dzoneshiftstarts")
        st_nz = col_ci(mpa, "i_f_neutralzoneshiftstarts")
        st_fly = col_ci(mpa, "i_f_flyshiftstarts")
        st_tot = st_oz + st_dz + st_nz + st_fly
        otf_pct = round(100.0 * st_fly / st_tot, 1) if st_tot > 0 else 0.0

        fen = float(sp.get("fenwick", 0.0))
        non_en_g, en_g = int(sp.get("non_en_g", 0.0)), int(sp.get("en_g", 0.0))
        a1, a2 = int(round(col_ci(mpa, "i_f_primaryassists"))), int(round(col_ci(mpa, "i_f_secondaryassists")))
        a1_60 = round(a1 / toi_all_hrs, 2)
        goals = int(m.get("goals") or (non_en_g + en_g))
        assists = int(m.get("assists") or (a1 + a2))
        points = int(m.get("points") or (goals + assists))
        p_en_adj = max(0, points - en_g)
        tka, gva = int(round(col_ci(mpa, "i_f_takeaways"))), int(round(col_ci(mpa, "i_f_giveaways")))
        dz_gva = int(round(col_ci(mpa, "i_f_dzonegiveaways")))
        pen_d, pen_t = int(round(col_ci(mpa, "penaltiesdrawn", "i_f_penaltiesdrawn"))), int(round(col_ci(mpa, "penalties", "i_f_penalties")))
        hits_tot = col_ci(mpa, "i_f_hits")
        blk_tot = col_ci(mpa, "i_f_blockedshotattempts", "shotsblockedbyplayer")
        oz_cnt, dz_cnt = float(oi.get("oz", 0.0)), float(oi.get("dz", 0.0))
        oz_pct = round(100.0 * oz_cnt / (oz_cnt + dz_cnt), 1) if (oz_cnt + dz_cnt) > 0 else 50.0

        # Gardien + Freezes Above Expected (V2.1)
        g_xga, g_ga, g_hd_sa = sh_agg["g_tot"].get(pid, [0.0, 0.0, 0.0])
        ge_sec, ge_xga = st_agg["goalie_env"].get(pid, [0.0, 0.0])
        ge_hrs = max(0.5, ge_sec / 3600.0)
        g_games = sh_agg["g_glog"].get(pid, {})
        starts = qs_cnt = rbs_cnt = 0
        cum_gsax: list[list[float]] = []
        run_g = 0.0
        deltas_g: list[float] = []
        for idx_g, gk in enumerate(sorted(g_games.keys()), start=1):
            sog_g, ga_g, xga_g = g_games[gk]
            dg = xga_g - ga_g
            run_g += dg
            deltas_g.append(dg)
            cum_gsax.append([idx_g, round(run_g, 2)])
            if sog_g >= 14:
                starts += 1
                sv_g = 1.0 - ga_g / max(1.0, sog_g)
                if sv_g >= 0.915 or (sog_g >= 20 and ga_g <= 2):
                    qs_cnt += 1
                if sv_g < 0.850:
                    rbs_cnt += 1

        g_zones: dict[str, dict[str, Any]] = {}
        lg_zsv = sh_agg["lg_zsv"]
        hd_sv, mr_sv, perim_sv = 83.0, 88.0, 95.0
        if is_g:
            for z in ZONE_NAMES:
                zs, zg, lsv = sh_agg["g_zsog"][pid][z], sh_agg["g_zg"][pid][z], lg_zsv[z]
                sv_z = round(100.0 * (1.0 - (zg + 8.0 * (1.0 - lsv / 100.0)) / (zs + 8.0)), 1)
                g_zones[z] = {"sog": int(zs), "goals": int(zg), "sv_pct": sv_z, "lg_sv_pct": lsv, "delta": round(sv_z - lsv, 1)}
            hd_s = sh_agg["g_zsog"][pid]["crease"] + sh_agg["g_zsog"][pid]["inner_slot"]
            hd_g = sh_agg["g_zg"][pid]["crease"] + sh_agg["g_zg"][pid]["inner_slot"]
            lg_hd = round(100.0 * (1.0 - (sh_agg["lg_zg"]["crease"] + sh_agg["lg_zg"]["inner_slot"]) / max(1.0, sh_agg["lg_zsog"]["crease"] + sh_agg["lg_zsog"]["inner_slot"])), 1)
            hd_sv = round(100.0 * (1.0 - (hd_g + 12.0 * (1.0 - lg_hd / 100.0)) / (hd_s + 12.0)), 1)
            mr_sv = g_zones["high_slot"]["sv_pct"]
            pr_s = sh_agg["g_zsog"][pid]["left_flank"] + sh_agg["g_zsog"][pid]["right_flank"] + sh_agg["g_zsog"][pid]["point"]
            pr_g = sh_agg["g_zg"][pid]["left_flank"] + sh_agg["g_zg"][pid]["right_flank"] + sh_agg["g_zg"][pid]["point"]
            lg_pr = round(100.0 * (1.0 - (sh_agg["lg_zg"]["left_flank"] + sh_agg["lg_zg"]["right_flank"] + sh_agg["lg_zg"]["point"]) / max(1.0, sh_agg["lg_zsog"]["left_flank"] + sh_agg["lg_zsog"]["right_flank"] + sh_agg["lg_zsog"]["point"])), 1)
            perim_sv = round(100.0 * (1.0 - (pr_g + 12.0 * (1.0 - lg_pr / 100.0)) / (pr_s + 12.0)), 1)

        sv_all = float(m.get("g_sv_pct") or 0.900)
        sog_faced = max(1.0, col_ci(mpg, "ongoal", default=g_xga * 10.0))
        dsv_pct = round(100.0 * ((g_xga - g_ga) / sog_faced), 2) if is_g else 0.0
        mp_reb, mp_xreb = col_ci(mpg, "rebounds"), col_ci(mpg, "xrebounds")
        reb_ctrl = round((mp_xreb - mp_reb) / max(1.0, mp_xreb), 3) if mp_xreb > 0 else 0.0
        mp_frz, mp_xfrz = col_ci(mpg, "freeze"), col_ci(mpg, "xfreeze")
        freezes_above_exp = round(mp_frz - mp_xfrz, 1) if mp_xfrz > 0 else 0.0
        freeze_ctrl_pct = round(100.0 * (mp_frz - mp_xfrz) / max(1.0, mp_xfrz), 1) if mp_xfrz > 0 else 0.0
        gs_sp = sh_agg["g_spec"].get(pid, {"rush": [0.0, 0.0], "reb": [0.0, 0.0], "close": [0.0, 0.0]})
        close_sv_g = round(100.0 * (1.0 - gs_sp["close"][1] / max(1.0, gs_sp["close"][0])), 1) if gs_sp["close"][0] > 5 else round(sv_all * 100.0, 1)

        def _gsit(rs: dict[str, Any]) -> tuple[float, float, int]:
            og, gls, xgs = col_ci(rs, "ongoal"), col_ci(rs, "goals"), col_ci(rs, "xgoals")
            return (round(1.0 - gls / max(1.0, og), 3) if og > 0 else 0.0, round(xgs - gls, 1), int(og))

        ev_sv, ev_gsax, ev_sa = _gsit(mpg5)
        pk_sv, pk_gsax, pk_sa = _gsit(mpgpk)
        contract = crosswalk.resolve(pid, full_name, tm)

        h25, h24 = hist_25.get(pid), hist_24.get(pid)
        season_war = round(float(row["war_84"]), 2)
        cur_rel = min(1.0, (gp / 22.0) if is_g else (gp / 30.0))
        true_war_3y = blend_3y_war(season_war, cur_rel, h25, h24)
        hist_cnt = int(h25 is not None) + int(h24 is not None)
        ovr_ci = round(max(0.8, min(9.5, float(row["ovr_ci"]) * (0.78 if hist_cnt == 2 else (0.88 if hist_cnt == 1 else 1.05)))), 1)

        shrink = toi5_hrs / (toi5_hrs + 5.0)
        cf_60 = round(float(nst.get("nst_cf_60") or (cf_s / toi5_hrs)), 1) if toi5_min > 5 else 55.0
        ca_60 = round(float(nst.get("nst_ca_60") or (ca_s / toi5_hrs)), 1) if toi5_min > 5 else 55.0
        e_oz, e_dz = es.get("edge_oz_pct"), es.get("edge_dz_pct")
        e_nz = round(max(0.0, 100.0 - float(e_oz) - float(e_dz)), 1) if (e_oz is not None and e_dz is not None) else None
        e_bursts = es.get("edge_bursts_20")
        bursts_20_60 = round(float(e_bursts) / toi_all_hrs, 2) if e_bursts is not None else 8.0
        fo_pct = float(m.get("fo_pct") or (round(100.0 * fo_w_all / max(1.0, fo_w_all + fo_l_all), 1) if (fo_w_all + fo_l_all) >= 15 else 0.0))

        zfin_raw = sh_agg["sk_zfin"].get(pid, {})
        zfin = {zk: {"shots": int(zfin_raw.get(zk, [0, 0, 0])[0]), "goals": int(zfin_raw.get(zk, [0, 0, 0])[1]), "xg": round(zfin_raw.get(zk, [0, 0, 0])[2], 2), "g_minus_xg": round(zfin_raw.get(zk, [0, 0, 0])[1] - zfin_raw.get(zk, [0, 0, 0])[2], 1)} for zk in ("slot", "flanks", "point")}
        has_st_pp = bool(st_rp) and float(st_rp.get("pp_toi_min") or 0.0) >= 15.0
        has_st_pk = bool(st_rp) and float(st_rp.get("pk_toi_min") or 0.0) >= 15.0
        rapm_pp_xg = round(float(st_rp.get("pp_xg_off_60", 0.0)), 3) if has_st_pp else 0.0
        rapm_pk_xg = round(float(st_rp.get("pk_xg_def_60", 0.0)), 3) if has_st_pk else 0.0
        pp_xgf_60_val = round(7.68 + rapm_pp_xg, 2) if has_st_pp else round(float(nst.get("nst_pp_xgf_60") or 7.68), 2)
        pk_xga_60_val = round(max(1.5, 7.68 - rapm_pk_xg), 2) if has_st_pk else round(float(nst.get("nst_pk_xga_60") or 7.68), 2)

        contexts.append(
            {
                "nhl_id": pid, "full_name": full_name, "team_code": tm, "cohort": cohort, "effective_pos": assign.effective_pos,
                "fo_5v5_per_60": assign.fo_5v5_per_60, "age": age, "shoots": shoots, "meta": m, "contract": contract,
                "gp": gp, "toi_5v5_min": toi5_min, "toi_all_min": toi_all_min, "toi_pp_min": pp_min, "toi_pk_min": pk_min,
                "ev_toi_gp": round(toi5_min / max(1, gp), 2), "pp_toi_gp": round(pp_min / max(1, gp), 2),
                "pk_toi_gp": round(pk_min / max(1, gp), 2), "st_toi_gp": round((pp_min + pk_min) / max(1, gp), 2), "toi_pg": toi_pg,
                "team_gp": max(20.0, float(gp)), "season_war": season_war, "true_war_3y": true_war_3y, "ovr_ci": ovr_ci,
                "h25": h25, "h24": h24,
                "prev_toi_min": float(h25.get("toi_all_min", 0.0)) if h25 else 0.0,
                "prev_2y_toi_min": float(h24.get("toi_all_min", 0.0)) if h24 else 0.0,
                "goals": goals, "non_en_goals": non_en_g, "en_goals": en_g, "assists": assists, "points": points,
                "a1": a1, "a2": a2, "a1_60": a1_60, "teammate_xgf_60": teammate_xgf_60, "xg_origin": xg_origin,
                "avg_shift_sec": avg_shift_sec, "otf_pct": otf_pct,
                "shots": int(m.get("shots") or 0), "sh_pct": float(m.get("sh_pct") or 0.0),
                "xsh_pct": round(100.0 * ixg / max(1, int(m.get("shots") or 1)), 1), "ixg": round(ixg, 2),
                "g_minus_ixg": round(non_en_g - ixg, 1), "p_60": round(points / toi_all_hrs, 2),
                "p1_60": round((non_en_g + a1) / toi_all_hrs, 2), "p_en_adj_60": round(p_en_adj / toi_all_hrs, 2),
                "g_minus_ixg_60": round((non_en_g - ixg) / toi_all_hrs, 2), "ixg_60": round(ixg / max(0.25, (toi5_min + pp_min) / 60.0), 2),
                "ihdcf_60": round(float(nst.get("nst_ihdcf_60") or (float(sp.get("hd", 0.0)) / toi5_hrs)), 2),
                "tka": tka, "gva": gva, "dz_gva": dz_gva, "tka_minus_gva_60": round((tka - gva) / toi5_hrs, 2),
                "blk_60": round(blk_tot / toi5_hrs, 2), "hits_60": round(hits_tot / toi5_hrs, 2),
                "pen_drawn": pen_d, "pen_taken": pen_t, "pen_net": pen_d - pen_t, "pen_net_60": round((pen_d - pen_t) / toi_all_hrs, 2),
                "fo_pct": fo_pct, "fo_wins": fo_w_all, "fo_losses": fo_l_all, "fo_net_60": round((fo_w_5 - fo_l_5) / toi5_hrs, 2),
                "on_xgf_60": on_xgf_60, "on_xga_60": on_xga_60, "on_xgf_pct": on_xgf_pct,
                "off_xgf_60": off_xgf_60, "off_xga_60": off_xga_60, "off_xgf_pct": off_xgf_pct,
                "rel_xgf_60": rel_xgf_60, "rel_xga_60": rel_xga_60, "rel_xgf_pct": rel_xgf_pct,
                "xgf_pct_sva": on_xgf_pct, "xga_60": on_xga_60,
                "cf_pct_sva": round(100.0 * cf_s / max(1.0, cf_s + ca_s), 1), "gf_pct": round(100.0 * gf_s / max(1.0, gf_s + ga_s), 1),
                "cf_60": cf_60, "ca_60": ca_60, "hdca_60": round(float(nst.get("nst_hdca_60") or (on_xga_60 * 4.0)), 2),
                "hdcf_pct": round(float(nst.get("nst_hdcf_pct") or on_xgf_pct), 1), "scf_pct": round(float(nst.get("nst_scf_pct") or on_xgf_pct), 1),
                "pdo": round(float(nst.get("nst_pdo") or 1.0), 3), "pp_xgf_60": pp_xgf_60_val,
                "pk_xga_60": pk_xga_60_val, "has_st_rapm_pp": has_st_pp, "has_st_rapm_pk": has_st_pk,
                "rapm_pp_xg_60": rapm_pp_xg, "rapm_pk_xga_saved_60": rapm_pk_xg, "sp_iso": sp_iso,
                "oz_pct": oz_pct, "dzs_pct": round(100.0 - oz_pct, 1),
                "qoc_raw": float(oi.get("qoc_num", 0.0)) / max(1.0, toi5_sec), "qot_raw": float(oi.get("qot_num", 0.0)) / max(1.0, toi5_sec),
                "oi_raw": oi, "xgf_sum": xgf_s, "xga_sum": xga_s, "toi5_sec": toi5_sec,
                "rapm_xgf_60": float(rp.get("xg_off_60", 0.0)), "rapm_xga_saved_60": float(rp.get("xg_def_60", 0.0)),
                "rapm_net_60": float(rp.get("xg_net_60", 0.0)), "rapm_se_off": float(rp.get("xg_se_off", 0.14)),
                "rapm_se_def": float(rp.get("xg_se_def", 0.14)), "rapm_se_net": float(rp.get("xg_se_net", 0.18)),
                "rapm_cf_off_60": float(rp.get("cf_off_60") if rp.get("cf_off_60") is not None else round((cf_60 - st_agg["lg_cf_60"]) * 0.45 * shrink, 2)),
                "rapm_cf_def_60": float(rp.get("cf_def_60") if rp.get("cf_def_60") is not None else round((st_agg["lg_ca_60"] - ca_60) * 0.45 * shrink, 2)),
                "rapm_se_cf_off": float(rp.get("cf_se_off") or 2.8), "rapm_se_cf_def": float(rp.get("cf_se_def") or 2.8),
                "oz_pct_edge": float(e_oz) if e_oz is not None else 42.0,
                "oz_minus_dz_edge": (float(e_oz) - float(e_dz)) if (e_oz is not None and e_dz is not None) else 0.0,
                "bursts_20_60": bursts_20_60, "top_speed_mph": float(es.get("edge_max_speed_mph") or 21.5),
                "hardest_shot_mph": float(es.get("edge_shot_speed_mph") or 85.0),
                "edge_top_speed": es.get("edge_max_speed_mph"), "edge_top_speed_pct": _clamp_pct_opt(es.get("edge_max_speed_pct")),
                "edge_bursts_20": e_bursts, "edge_bursts_20_pct": _clamp_pct_opt(es.get("edge_bursts_20_pct")),
                "edge_bursts_22": es.get("edge_bursts_22"), "edge_hardest_shot": es.get("edge_shot_speed_mph"),
                "edge_hardest_shot_pct": _clamp_pct_opt(es.get("edge_shot_speed_pct")), "edge_shots_90": es.get("edge_shots_90"),
                "edge_oz_pct": e_oz, "edge_oz_rank": _clamp_pct_opt(es.get("edge_oz_pct_rank")), "edge_dz_pct": e_dz, "edge_nz_pct": e_nz,
                "edge_dist_60": round(float(es["edge_distance_mi"]) / toi_all_hrs, 2) if es.get("edge_distance_mi") else None,
                "edge_g_above_900": eg.get("edge_g_above_900"),
                "slot_pct": round(100.0 * float(sp.get("slot", 0.0)) / max(1.0, fen), 1),
                "avg_dist": round(float(sp.get("dist_sum", 0.0)) / max(1.0, fen), 1),
                "hd_shots": int(sp.get("hd", 0.0)), "fenwick": int(fen), "zone_finishing": zfin,
                "shot_types": pct_breakdown(sh_agg["sk_stypes"].get(pid, {"wrist": 0, "slap": 0, "snap": 0, "other": 0})),
                "goalie_starts": starts, "goalie_xga_faced": round(g_xga, 1),
                "gsax_60": round((g_xga - g_ga) / ge_hrs, 2) if (is_g and ge_sec > 600) else 0.0,
                "dsv_pct": dsv_pct, "sv_pct": sv_all, "qs_pct": round(100.0 * qs_cnt / max(1, starts), 1) if starts > 0 else 50.0,
                "rbs_pct": round(100.0 * rbs_cnt / max(1, starts), 1) if starts > 0 else 15.0,
                "hd_sv_pct": hd_sv, "mr_sv_pct": mr_sv, "perim_sv_pct": perim_sv,
                "close_sv_pct": close_sv_g, "pk_sv_pct": pk_sv, "rebound_ctrl": reb_ctrl,
                "goalie": {
                    "wins": int(m.get("g_wins") or 0), "losses": int(m.get("g_losses") or 0), "otl": int(m.get("g_otl") or 0),
                    "shutouts": int(m.get("g_shutouts") or 0), "sv_pct": sv_all, "gaa": float(m.get("g_gaa") or 0.0),
                    "gsax_raw": round(g_xga - g_ga, 2), "gsax_60": round((g_xga - g_ga) / ge_hrs, 2) if (is_g and ge_sec > 600) else 0.0,
                    "dsv_pct": dsv_pct, "xga": round(g_xga, 1), "hd_sv_pct": hd_sv, "mr_sv_pct": mr_sv, "perim_sv_pct": perim_sv,
                    "rebound_ctrl": reb_ctrl, "freezes_above_exp": freezes_above_exp, "freeze_ctrl_pct": freeze_ctrl_pct,
                    "qs_pct": round(100.0 * qs_cnt / max(1, starts), 1) if starts > 0 else 50.0,
                    "rbs_pct": round(100.0 * rbs_cnt / max(1, starts), 1) if starts > 0 else 15.0,
                    "env_xga_60": round(ge_xga / ge_hrs, 2) if ge_sec > 600 else 2.75, "hd_sa_60": round(g_hd_sa / ge_hrs, 1) if ge_sec > 600 else 8.0,
                    "ev_sv_pct": ev_sv, "ev_gsax": ev_gsax, "ev_sa": ev_sa, "pk_sv_pct": pk_sv, "pk_gsax": pk_gsax, "pk_sa": pk_sa,
                    "rush_sv_pct": round(100.0 * (1.0 - (gs_sp["rush"][1] + 0.28) / (gs_sp["rush"][0] + 2.0)), 1),
                    "reb_sv_pct": round(100.0 * (1.0 - (gs_sp["reb"][1] + 0.44) / (gs_sp["reb"][0] + 2.0)), 1),
                    "close_sv_pct": close_sv_g,
                    "last5_gsax": round(sum(deltas_g[-5:]), 2) if deltas_g else 0.0,
                    "ga_shot_types": pct_breakdown(sh_agg["g_stypes"].get(pid, {"wrist": 0, "slap": 0, "snap": 0, "other": 0})),
                    "cum_gsax": cum_gsax, "zones": g_zones,
                },
            }
        )

    # Moyenne LNH 5v5 On-Ice par zone pour la carte spatiale des defenseurs (D)
    qual_d = [c for c in contexts if c["cohort"] == "D" and c["toi_5v5_min"] >= 60.0]
    tot_d_hrs = max(1.0, sum(c["toi_5v5_min"] / 60.0 for c in qual_d))
    lg_d_zxg60 = {
        z: sum(sh_agg["oi_def_zxg"][c["nhl_id"]][z] for c in qual_d) / tot_d_hrs
        for z in ZONE_NAMES
    }

    # Passe 2 : scoring par cohorte étanche (C, W, D, G), tags de ligne et QoC/QoT
    scored_all: dict[int, dict[str, Any]] = {}
    qoc_pct_map: dict[int, int] = {}
    qot_pct_map: dict[int, int] = {}
    for coh in ("C", "W", "D", "G"):
        sub = [c for c in contexts if c["cohort"] == coh]
        scored_all.update(score_goalie_cohort(sub) if coh == "G" else score_skater_cohort(coh, sub))
        if sub and coh != "G":
            qoc_arr = np.sort([c["qoc_raw"] for c in sub])
            qot_arr = np.sort([c["qot_raw"] for c in sub])
            for c in sub:
                qoc_pct_map[c["nhl_id"]] = int(max(1, min(99, round(100.0 * np.searchsorted(qoc_arr, c["qoc_raw"]) / max(1, len(sub))))))
                qot_pct_map[c["nhl_id"]] = int(max(1, min(99, round(100.0 * np.searchsorted(qot_arr, c["qot_raw"]) / max(1, len(sub))))))

    line_tags_map = assign_line_tags_by_team(contexts)

    # Passe 3 : Style Comps v2 (candidats avec cap_hit_m > 0 garanti)
    comps_all: dict[int, list[Any]] = {}
    for coh in ("C", "W", "D", "G"):
        sub = [c for c in contexts if c["cohort"] == coh]
        pool = []
        for c in sub:
            sc = scored_all[c["nhl_id"]]
            vec = (
                [c["hd_sv_pct"], c["mr_sv_pct"], c["perim_sv_pct"], c["rebound_ctrl"] * 10.0, c["qs_pct"], c["goalie"]["env_xga_60"]]
                if coh == "G"
                else [sc["blocks"]["off"]["z"], sc["blocks"]["ctrl"]["z"], sc["blocks"]["def_"]["z"], c["p_60"], c["slot_pct"], c["top_speed_mph"], c["oz_pct"]]
            )
            pool.append(
                {
                    "nhl_id": c["nhl_id"], "name": c["full_name"], "team_code": c["team_code"],
                    "index_ovr": sc["index_ovr"], "true_war_3y": c["true_war_3y"],
                    "cap_hit_m": c["contract"].cap_hit_m,
                    "qualified": (c["goalie_xga_faced"] >= 12.0) if coh == "G" else (c["toi_5v5_min"] >= 60.0),
                    "style_vector": vec,
                }
            )
        comps_all.update(compute_style_comps_v2(coh, pool, top_k=3))

    # Passe 4 : assemblage PlayerCardPayload + Audit QA bloquant
    payloads: list[PlayerCardPayload] = []
    match_stats: dict[str, int] = {"nhl_id": 0, "norm_name": 0, "last_team": 0, "war_fallback": 0, "missing": 0}
    for c in contexts:
        pid = c["nhl_id"]
        coh: Cohort = c["cohort"]
        is_g = coh == "G"
        sc = scored_all[pid]
        ct = c["contract"]
        match_stats[ct.matched_by] = match_stats.get(ct.matched_by, 0) + 1
        first_n, last_n = _split_name(c["full_name"])
        m = c["meta"]

        sg = SampleGuardBlock(**compute_sample_guard(coh, c["toi_5v5_min"], c["gp"], c["goalie_starts"], c["goalie_xga_faced"]))
        qoc_p, qot_p = qoc_pct_map.get(pid, 50), qot_pct_map.get(pid, 50)
        dep_tag = classify_deployment(coh, qoc_p, c["oz_pct"], c["goalie"]["env_xga_60"], ev_toi_gp=c["ev_toi_gp"])
        arch = classify_archetype(coh, sc["index_ovr"], sc["blocks"], c["true_war_3y"])

        traj = build_war_trajectory_5y(
            coh, c["age"],
            c["h24"]["war"] if c["h24"] else None,
            c["h25"]["war"] if c["h25"] else None,
            c["season_war"], c["true_war_3y"], c["ovr_ci"],
        )
        p28_w = next((pt.war for pt in traj if pt.season == "28-29P" and pt.war is not None), c["season_war"])
        proj_slope = round(p28_w - c["season_war"], 2)

        val_3y = build_valuation_3y(
            coh, c["age"], c["true_war_3y"], traj,
            ct.cap_hit_m, ct.cap_hit_net_m, ct.years_left, ct.expiry_year, ct.expiry_status, ct.clause,
            SALARY_CAP_MILLIONS, explicit_elc=ct.is_elc,
        )

        sh_diff = c["sh_pct"] - c["xsh_pct"]
        z_fin = 0.0 if is_g else (sh_diff / 4.0)
        z_oish = 0.0 if is_g else ((c["gf_pct"] - c["on_xgf_pct"]) / 5.5)
        z_oisv = ((c["season_war"] - c["true_war_3y"]) / 1.1) if is_g else (((c["pdo"] - 1.0) * 100.0) / 2.2)
        a2_share = c["a2"] / max(1, c["a1"] + c["a2"])
        irs = compute_irs(z_fin, z_oish, z_oisv, (a2_share - 0.42) / 0.15 if not is_g else 0.0, pdo=None if is_g else c["pdo"], sh_diff=None if is_g else sh_diff)
        z_proc = ((c["on_xgf_pct"] - c["h25"]["xgf_pct"]) / 4.5) if (not is_g and c["h25"] and "xgf_pct" in c["h25"]) else 0.0
        z_edge_val = 0.0
        if not is_g:
            eb_p, es_p = c.get("edge_bursts_20_pct"), c.get("edge_top_speed_pct")
            if eb_p is not None and es_p is not None:
                z_edge_val = round(((0.6 * float(eb_p) + 0.4 * float(es_p)) - 50.0) / 30.0, 2)
            elif eb_p is not None:
                z_edge_val = round((float(eb_p) - 50.0) / 30.0, 2)
            elif es_p is not None:
                z_edge_val = round((float(es_p) - 50.0) / 30.0, 2)
        its = compute_its(coh, c["age"], z_proc, z_edge_val, c["prev_toi_min"], prev_2y_toi_min=c["prev_2y_toi_min"], proj_slope=proj_slope)

        g_info = c["goalie"]
        if is_g:
            geo_block: dict[str, Any] = {"map_type": "GOALIE_6ZONE", "zones": g_info["zones"], "xga": g_info["xga"], "cum_gsax": g_info["cum_gsax"], "last5_gsax": g_info["last5_gsax"]}
        elif coh == "D":
            d_hrs = max(0.1, c["toi_5v5_min"] / 60.0)
            k_d = 4.0
            d_zones: dict[str, dict[str, Any]] = {}
            tot_sa = 0
            tot_xga_z = 0.0
            sp_i = c.get("sp_iso") or {}
            use_iso = bool(sp_i) and float(sp_i.get("toi_5v5_min") or 0.0) >= 30.0
            for z in ZONE_NAMES:
                z_xg = sh_agg["oi_def_zxg"][pid][z]
                z_cnt = int(sh_agg["oi_def_zcnt"][pid][z])
                lg_r = max(0.02, lg_d_zxg60[z])
                if use_iso and f"def_{z}_xg60" in sp_i and f"def_{z}_pct" in sp_i:
                    # def_{z}_xg60 > 0 = suppression (SAVED); convention DEFENSE_ON_ICE: delta_pct < 0 = suppression
                    rate_60 = max(0.01, lg_r - float(sp_i[f"def_{z}_xg60"]))
                    delta_pct = round(-float(sp_i[f"def_{z}_pct"]), 1)
                else:
                    rate_60 = (z_xg + k_d * lg_r) / (d_hrs + k_d)
                    delta_pct = round(100.0 * (rate_60 - lg_r) / lg_r, 1)
                tot_sa += z_cnt
                tot_xga_z += z_xg
                d_zones[z] = {"sa": z_cnt, "xga_60": round(rate_60, 2), "lg_xga_60": round(lg_r, 2), "delta_pct": delta_pct}
            geo_block = {
                "map_type": "DEFENSE_ON_ICE",
                "isolated": use_iso,
                "zones": d_zones,
                "toi_5v5_min": round(c["toi_5v5_min"], 0),
                "total_sa": tot_sa,
                "total_xga": round(tot_xga_z, 1),
                "slot_def_iso_xg60": round(float(sp_i.get("slot_def_xg60", 0.0)), 3) if use_iso else None,
            }
        else:
            geo_block = {"map_type": "SKATER_SHOTS", "shots": sh_agg["sk_shots"].get(pid, []), "fenwick": c["fenwick"], "slot_pct": c["slot_pct"], "avg_dist": c["avg_dist"], "hd_shots": c["hd_shots"]}

        mates = sorted(st_agg["pairs"].get(pid, {}).items(), key=lambda kv: kv[1][0], reverse=True)[:4]
        raw_wowy = []
        for mid, (sec_m, m_xgf, m_xga) in mates:
            if sec_m < 600:
                continue
            tog_pct = 100.0 * m_xgf / max(0.01, m_xgf + m_xga)
            p_wo_sec = max(0.0, c["toi5_sec"] - sec_m)
            p_wo_xgf, p_wo_xga = max(0.0, c["xgf_sum"] - m_xgf), max(0.0, c["xga_sum"] - m_xga)
            p_wo = (100.0 * p_wo_xgf / (p_wo_xgf + p_wo_xga)) if (p_wo_sec >= 300 and (p_wo_xgf + p_wo_xga) > 0.3) else None
            m_oi = st_agg["oi"].get(mid, {})
            m_wo_sec = max(0.0, float(m_oi.get("toi5_sec", 0.0)) - sec_m)
            m_wo_xgf, m_wo_xga = max(0.0, float(m_oi.get("xgf", 0.0)) - m_xgf), max(0.0, float(m_oi.get("xga", 0.0)) - m_xga)
            m_wo = (100.0 * m_wo_xgf / (m_wo_xgf + m_wo_xga)) if (m_wo_sec >= 300 and (m_wo_xgf + m_wo_xga) > 0.3) else None
            mate_last = name_lookup.get(mid, f"#{mid}").split(" ")[-1]
            raw_wowy.append({"mate_name": mate_last, "tog_min": int(round(sec_m / 60.0)), "tog_xgf_pct": tog_pct, "player_wo_xgf_pct": p_wo, "mate_wo_xgf_pct": m_wo})

        oi_r = c["oi_raw"]
        def _split_pct(kf: str, ka: str) -> float:
            f_v, a_v = float(oi_r.get(kf, 0.0)), float(oi_r.get(ka, 0.0))
            return round(100.0 * f_v / (f_v + a_v), 1) if (f_v + a_v) > 0.5 else c["on_xgf_pct"]

        s_glog = sh_agg["sk_glog"].get(pid, {})
        gkeys = sorted(s_glog.keys())[-10:]
        r10_games = [[i, round(s_glog[gk][0], 2), int(s_glog[gk][1]), int(s_glog[gk][2])] for i, gk in enumerate(gkeys, start=1)]
        l10_pg = round(sum(x[1] for x in r10_games) / max(1, len(r10_games)), 2) if r10_games else 0.0
        sea_pg = round(c["ixg"] / max(1, c["gp"]), 2) if c["gp"] > 0 else 0.0

        pace_sc = GAMES_PER_SEASON / max(1, c["gp"])
        pace_g, pace_p = int(round(c["goals"] * pace_sc)), int(round(c["points"] * pace_sc))

        card = PlayerCardPayload(
            identity=IdentityBlock(
                player_uid=f"nhl_{pid}", nhl_id=pid, first_name=first_n, last_name=last_n,
                jersey_number=max(0, min(99, int(m.get("sweater") or 0))), team_code=c["team_code"],
                nationality_iso3=resolve_nationality_iso3(pid, c["full_name"], m.get("country")),
                effective_pos=c["effective_pos"], cohort=coh, age=c["age"],
                height_weight=f"{m.get('height_str') or '-'} / {int(m.get('weight_lbs') or 0)} lbs",
                shoots_catches=c["shoots"], line_tags=line_tags_map.get(pid, []),
                archetype=arch, deployment_tag=dep_tag, headshot_url=str(m.get("headshot") or ""),
            ),
            sample_guard=sg,
            overview=OverviewBlock(
                headline_kpis=(
                    {"GP": c["gp"], "REC": f"{g_info['wins']}-{g_info['losses']}-{g_info['otl']}", "SV%": round(g_info["sv_pct"], 3), "GAA": round(g_info["gaa"], 2), "GSAx": g_info["gsax_raw"], "QS%": round(g_info["qs_pct"], 0)}
                    if is_g
                    else {"GP": c["gp"], "G": c["goals"], "A": c["assists"], "PTS": c["points"], "P/60": c["p_60"], "ixG": c["ixg"]}
                ),
                pace_84gp=f"{g_info['xga']:.1f} xGA · L5 {g_info['last5_gsax']:+.1f}" if is_g else f"{pace_g}G - {max(0, pace_p - pace_g)}A - {pace_p}P",
                index_ovr=sc["index_ovr"], ovr_ci=c["ovr_ci"], cohort_pct=sc["cohort_pct"],
                true_war_3y=round(c["true_war_3y"], 1), season_war=round(c["season_war"], 1),
                gradeboard_12d=build_gradeboard_12d(coh, c, sc), war_trajectory_5y=traj,
                irs_dynamics=irs, its_dynamics=its,
                with_vs_bench=None if is_g else WithVsBench(
                    on_xgf_60=c["on_xgf_60"], off_xgf_60=c["off_xgf_60"], on_xga_60=c["on_xga_60"], off_xga_60=c["off_xga_60"],
                    on_xgf_pct=c["on_xgf_pct"], off_xgf_pct=c["off_xgf_pct"], rel_xgf_60=c["rel_xgf_60"], rel_xga_60=c["rel_xga_60"], rel_xgf_pct=c["rel_xgf_pct"],
                ),
                valuation_3y=val_3y,
                edge_summary=EdgeSummary(
                    top_speed_mph=c["edge_top_speed"], top_speed_pct=c["edge_top_speed_pct"],
                    bursts_20=c["edge_bursts_20"], bursts_20_pct=c["edge_bursts_20_pct"],
                    hardest_shot_mph=c["edge_hardest_shot"], hardest_shot_pct=c["edge_hardest_shot_pct"],
                    oz_time_pct=c["edge_oz_pct"], oz_time_rank_pct=c["edge_oz_rank"], goalie_above_900_pct=c["edge_g_above_900"],
                ),
            ),
            role_dna=RoleDnaBlock(
                shot_geography_or_6zone=geo_block,
                bayesian_rapm=build_rapm_rows(coh, c),
                wowy_dumbbells=[] if is_g else layout_wowy_dumbbells(raw_wowy),
                usage_quadrant_or_landscape=(
                    {"env_xga_60": g_info["env_xga_60"], "gsax_60": g_info["gsax_60"], "hd_sa_60": g_info["hd_sa_60"]}
                    if is_g
                    else {"qoc_pct": qoc_p, "qot_pct": qot_p, "oz_pct": c["oz_pct"], "usage_label": dep_tag, "xgf_60": c["on_xgf_60"], "xga_60": c["on_xga_60"], "cf_60": c["cf_60"], "ca_60": c["ca_60"], "hdca_60": c["hdca_60"]}
                ),
                position_specific_module=build_position_module(coh, c),
            ),
            full_log=FullLogBlock(
                production_table={"GP": c["gp"], "G": c["goals"], "A1": c["a1"], "A2": c["a2"], "PTS": c["points"], "EN_G": c["en_goals"], "P/60": c["p_60"], "P1/60": c["p1_60"], "A1/60": c["a1_60"], "TOI/GP": c["toi_pg"], "SH%": c["sh_pct"], "xSH%": c["xsh_pct"]},
                onice_sva_table={"xgf_pct": c["on_xgf_pct"], "rel_xgf_pct": c["rel_xgf_pct"], "xgf_60": c["on_xgf_60"], "xga_60": c["on_xga_60"], "cf_pct": c["cf_pct_sva"], "hdcf_pct": c["hdcf_pct"], "scf_pct": c["scf_pct"], "pdo": c["pdo"], "toi_5v5": round(c["toi_5v5_min"], 1), "toi_pp": round(c["toi_pp_min"], 1), "toi_pk": round(c["toi_pk_min"], 1), "avg_shift_sec": c["avg_shift_sec"], "otf_pct": c["otf_pct"], "teammate_xgf_60": c["teammate_xgf_60"], "pp_rapm_xg60": c["rapm_pp_xg_60"], "pk_rapm_xga_saved_60": c["rapm_pk_xga_saved_60"]},
                score_state_splits=[] if is_g else [
                    ScoreStateSplit(label="ALL 5v5 xGF%", xgf_pct=c["on_xgf_pct"]),
                    ScoreStateSplit(label="CLOSE +/-1", xgf_pct=_split_pct("c_xgf", "c_xga")),
                    ScoreStateSplit(label="LEADING", xgf_pct=_split_pct("lead_xgf", "lead_xga")),
                    ScoreStateSplit(label="TIED", xgf_pct=_split_pct("tied_xgf", "tied_xga")),
                    ScoreStateSplit(label="TRAILING", xgf_pct=_split_pct("trail_xgf", "trail_xga")),
                ],
                micro_finishing_table={"shot_types": g_info["ga_shot_types"] if is_g else c["shot_types"], "xg_origin": c["xg_origin"], "zone_finishing": c["zone_finishing"], "tka": c["tka"], "gva": c["gva"], "dz_gva": c["dz_gva"], "pen_drawn": c["pen_drawn"], "pen_taken": c["pen_taken"], "freezes_above_exp": g_info["freezes_above_exp"], "freeze_ctrl_pct": g_info["freeze_ctrl_pct"]},
                edge_full_table={"top_speed_mph": c["edge_top_speed"], "bursts_20": c["edge_bursts_20"], "bursts_22": c["edge_bursts_22"], "hardest_shot_mph": c["edge_hardest_shot"], "shots_90": c["edge_shots_90"], "oz_pct": c["edge_oz_pct"], "nz_pct": c["edge_nz_pct"], "dz_pct": c["edge_dz_pct"], "dist_per_60": c["edge_dist_60"]},
                contract_full_table={"cap_hit_m": val_3y.cap_hit_m, "cap_hit_net_m": val_3y.cap_hit_net_m, "cap_pct": val_3y.cap_pct, "fair_value_m": val_3y.fair_value_m, "surplus_m": val_3y.surplus_m, "value_3y_m": val_3y.value_3y_m, "is_elc": val_3y.is_elc, "expiry_status": val_3y.expiry_status, "expiry_year": val_3y.expiry_year, "clause": val_3y.clause},
                rolling_10g={"games": r10_games, "l10_ixg_pg": l10_pg, "sea_ixg_pg": sea_pg, "delta_pg": round(l10_pg - sea_pg, 2)},
                style_comps=comps_all.get(pid, []),
                scouting_dna_text=build_scouting_dna_text(coh, sc["index_ovr"], c["ovr_ci"], sc["cohort_pct"], dep_tag, xgf_pct=c["on_xgf_pct"], rel_xgf_pct=c["rel_xgf_pct"], hd_sv_pct=g_info["hd_sv_pct"], rebound_ctrl=g_info["rebound_ctrl"], true_war_3y=round(c["true_war_3y"], 1)),
            ),
            meta=MetaBlock(season_id=season, snapshot_utc=now_utc, format_ratio="4:5", version="v2.2"),
        )
        audit_payload(card, raise_on_error=True)
        payloads.append(card)

    payloads.sort(key=lambda x: (x.overview.index_ovr, x.overview.true_war_3y), reverse=True)
    goalie_scatter = [
        {"pid": p.identity.nhl_id, "name": p.identity.last_name, "team": p.identity.team_code, "env_xga_60": p.role_dna.usage_quadrant_or_landscape["env_xga_60"], "gsax_60": p.role_dna.usage_quadrant_or_landscape["gsax_60"], "xga": p.sample_guard.goalie_xga_faced, "ovr": p.overview.index_ovr}
        for p in payloads
        if p.identity.cohort == "G" and p.sample_guard.goalie_xga_faced >= 10.0
    ]

    artifact = {
        "season": season,
        "summary": {
            "version": "v2.2", "updated_utc": now_utc, "total_players": len(payloads),
            "cohorts": {k: sum(1 for p in payloads if p.identity.cohort == k) for k in ("C", "W", "D", "G")},
            "salary_cap_m": SALARY_CAP_MILLIONS, "contract_match_stats": match_stats, "qa_passed": len(payloads),
        },
        "team_themes": {k: asdict(v) for k, v in TEAM_THEMES.items()},
        "goalie_scatter": goalie_scatter,
        "players": [p.model_dump() for p in payloads],
    }

    out_lake = season_dir / "player_cards_v2.json"
    out_lake.write_text(json.dumps(artifact), encoding="utf-8")
    if publish_web:
        web_out = Path("web") / "public" / "data" / "player_cards_v2.json"
        web_out.parent.mkdir(parents=True, exist_ok=True)
        web_out.write_text(json.dumps(artifact), encoding="utf-8")
    return artifact