"""Tests unitaires du Sprint 2A : cohortes, scoring (55+15*Z), courbe d'âge vétéran, Comps et WOWY."""

from __future__ import annotations

from hockey_index.engine.archetype import build_scouting_dna_text, classify_archetype, classify_deployment
from hockey_index.engine.cohort import assign_line_tags_by_team, compute_sample_guard, resolve_cohort_and_pos
from hockey_index.engine.dynamics import build_war_trajectory_5y, compute_irs, compute_its
from hockey_index.engine.scoring import ovr_from_z, score_goalie_cohort, score_skater_cohort, special_team_effective_z
from hockey_index.engine.valuation import build_valuation_3y, compute_style_comps_v2, layout_wowy_dumbbells


def test_cohort_detection_center_hybrid_winger() -> None:
    c = resolve_cohort_and_pos("C", "L", fo_5v5_total=120.0, toi_5v5_min=400.0)  # 18.0 FO/60
    assert c.cohort == "C" and c.effective_pos == "C"

    hyb = resolve_cohort_and_pos("LW", "L", fo_5v5_total=60.0, toi_5v5_min=360.0)  # 10.0 FO/60
    assert hyb.cohort == "W" and hyb.effective_pos == "C/LW"

    wing = resolve_cohort_and_pos("RW", "R", fo_5v5_total=10.0, toi_5v5_min=360.0)  # 1.67 FO/60
    assert wing.cohort == "W" and wing.effective_pos == "RW"


def test_line_tags_and_sample_guard() -> None:
    roster = [
        {"nhl_id": 1, "team_code": "EDM", "cohort": "C", "ev_toi_gp": 18.5, "pp_toi_gp": 3.5, "pk_toi_gp": 0.2},
        {"nhl_id": 2, "team_code": "EDM", "cohort": "W", "ev_toi_gp": 17.0, "pp_toi_gp": 3.1, "pk_toi_gp": 1.8},
        {"nhl_id": 3, "team_code": "EDM", "cohort": "D", "ev_toi_gp": 21.0, "pp_toi_gp": 2.9, "pk_toi_gp": 2.4},
    ]
    tags = assign_line_tags_by_team(roster)
    assert "L1" in tags[1] and "PP1" in tags[1] and "PK1" not in tags[1]
    assert "D1" in tags[3] and "PK1" in tags[3]

    sg_low = compute_sample_guard("C", toi_5v5_min=65.0, games_played=5)
    assert sg_low["low_sample_flag"] is True
    sg_ok = compute_sample_guard("G", toi_5v5_min=0.0, games_played=17, goalie_starts=17, goalie_xga_faced=41.0)
    assert sg_ok["low_sample_flag"] is False


def test_ovr_scale_55_plus_15z_and_special_teams_neutral() -> None:
    assert ovr_from_z(0.0) == 55
    assert ovr_from_z(1.0) == 70
    assert ovr_from_z(2.0) == 85
    assert ovr_from_z(3.5) == 99
    assert special_team_effective_z(2.4, toi_st_min=5.0) == 0.0
    assert special_team_effective_z(2.0, toi_st_min=50.0) == 2.0


def test_skater_and_goalie_scoring_cohorts() -> None:
    skaters = []
    for i in range(12):
        lvl = i / 11.0
        skaters.append(
            {
                "nhl_id": 100 + i,
                "toi_5v5_min": 400.0,
                "toi_all_min": 520.0,
                "toi_pp_min": 80.0 if i > 2 else 0.0,
                "toi_pk_min": 45.0 if i % 2 == 0 else 0.0,
                "team_gp": 30.0,
                "p1_60": 1.0 + 2.5 * lvl,
                "p_en_adj_60": 1.2 + 3.0 * lvl,
                "g_minus_ixg_60": -0.2 + 0.6 * lvl,
                "ixg_60": 0.5 + 0.9 * lvl,
                "xgf_pct_sva": 45.0 + 14.0 * lvl,
                "cf_pct_sva": 46.0 + 12.0 * lvl,
                "ihdcf_60": 1.5 + 2.8 * lvl,
                "oz_pct_edge": 38.0 + 12.0 * lvl,
                "oz_minus_dz_edge": -4.0 + 14.0 * lvl,
                "xga_60": 3.0 - 1.0 * lvl,
                "hdca_60": 12.5 - 4.0 * lvl,
                "tka_minus_gva_60": -0.5 + 1.5 * lvl,
                "blk_60": 2.0 + 2.0 * lvl,
                "pen_net_60": -0.4 + 1.2 * lvl,
                "fo_net_60": -1.0 + 3.0 * lvl,
                "bursts_20_60": 6.0 + 14.0 * lvl,
                "top_speed_mph": 20.5 + 3.5 * lvl,
                "hardest_shot_mph": 82.0 + 15.0 * lvl,
                "hits_60": 3.0 + 5.0 * lvl,
                "ev_toi_gp": 12.0 + 7.0 * lvl,
                "st_toi_gp": 1.0 + 4.0 * lvl,
                "dzs_pct": 42.0 + 16.0 * lvl,
                "rapm_xgf_60": -0.2 + 0.5 * lvl,
                "rapm_xga_saved_60": -0.2 + 0.4 * lvl,
                "pp_xgf_60": 6.0 + 5.0 * lvl,
                "pk_xga_60": 8.5 - 3.0 * lvl,
            }
        )
    scored = score_skater_cohort("C", skaters)
    assert scored[111]["index_ovr"] > scored[105]["index_ovr"] > scored[100]["index_ovr"]
    assert scored[100]["metric_pcts"]["pp_eff"] is None

    goalies = [
        {
            "nhl_id": 200 + i,
            "goalie_xga_faced": 35.0 + i * 3.0,
            "gsax_60": -0.4 + 0.12 * i,
            "dsv_pct": -1.5 + 0.4 * i,
            "qs_pct": 42.0 + 4.0 * i,
            "rbs_pct": 28.0 - 2.0 * i,
            "hd_sv_pct": 79.0 + 0.9 * i,
            "mr_sv_pct": 85.0 + 0.6 * i,
            "rebound_ctrl": -0.15 + 0.04 * i,
        }
        for i in range(10)
    ]
    g_scored = score_goalie_cohort(goalies)
    assert g_scored[209]["index_ovr"] > g_scored[200]["index_ovr"]


def test_veteran_goalie_no_artificial_rebound_and_dynamics() -> None:
    # Cas Hellebuyck (33 ans, saison +1.1 < 3Y +1.9) : interdit de remonter a +1.4 ou +1.8
    traj = build_war_trajectory_5y("G", age=33, y24_war=4.4, y25_war=1.4, season_war=1.1, true_war_3y=1.9, ovr_ci=2.5)
    p27 = next(t.war for t in traj if t.season == "27-28P")
    p28 = next(t.war for t in traj if t.season == "28-29P")
    assert p27 is not None and p28 is not None
    assert p27 < 1.1
    assert p28 < p27

    irs = compute_irs(z_fin=1.8, z_oish=1.5, z_oisv=1.0, z_a2=0.6, pdo=1.057, sh_diff=6.6)
    assert irs.status == "RUNNING HOT"

    its_rookie = compute_its("W", age=20, z_process_delta=0.2, z_edge_delta=0.3, prev_season_toi_min=0.0)
    assert its_rookie.mode == "YEAR 1 (AGE CURVE)"


def test_valuation_elc_comps_and_wowy_anti_overlap() -> None:
    traj = build_war_trajectory_5y("C", age=21, y24_war=None, y25_war=1.8, season_war=3.2, true_war_3y=2.6, ovr_ci=2.0)
    val = build_valuation_3y("C", 21, 2.6, traj, 0.95, 0.95, 2, 2028, "RFA", "", 104.0)
    assert val.is_elc is True
    assert val.surplus_m > 4.0

    # Style Comps exclut les candidats sans cap_hit_m > 0
    pool = [
        {"nhl_id": 1, "name": "Star A", "team_code": "EDM", "index_ovr": 95, "true_war_3y": 5.5, "cap_hit_m": 12.5, "qualified": True, "style_vector": [2.0, 1.0, 2.0]},
        {"nhl_id": 2, "name": "Missing Cap", "team_code": "LAK", "index_ovr": 94, "true_war_3y": 5.4, "cap_hit_m": 0.0, "qualified": True, "style_vector": [2.0, 1.0, 2.0]},
        {"nhl_id": 3, "name": "Star B", "team_code": "NJD", "index_ovr": 90, "true_war_3y": 4.6, "cap_hit_m": 8.0, "qualified": True, "style_vector": [1.8, 0.9, 1.9]},
    ]
    comps = compute_style_comps_v2("C", pool, top_k=3)
    assert [c.name for c in comps[1]] == ["Star B"]
    assert comps[1][0].cap_hit_m == 8.0

    # Anti-chevauchement WOWY : ecart < 28 px -> offsets opposes
    wowy = layout_wowy_dumbbells([{"mate_name": "Draisaitl", "tog_min": 422, "tog_xgf_pct": 59.4, "player_wo_xgf_pct": 55.9, "mate_wo_xgf_pct": 55.1}])
    assert (wowy[0].player_wo_offset_y >= 0) != (wowy[0].mate_wo_offset_y >= 0)

    dep = classify_deployment("C", qoc_pct=89, oz_pct=63.0)
    arch = classify_archetype("C", 96, {"off": {"pct": 98}, "ctrl": {"pct": 95}, "def_": {"pct": 75}}, 6.5)
    dna = build_scouting_dna_text("C", 96, 1.8, 99, dep, xgf_pct=58.7, rel_xgf_pct=16.9)
    assert "Generational" in arch and "96 OVR" in dna