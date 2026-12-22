"""Tests unitaires V3.4 : optimisation de poids sur le simplexe et corrélation pondérée."""

from __future__ import annotations

import numpy as np

from hockey_index.qa.calibrate_v34 import _weighted_pearson, fit_simplex_ridge_weights


def test_simplex_ridge_weights_recovers_dominant_signal_and_sums_to_one() -> None:
    rng = np.random.default_rng(42)
    X = rng.normal(0.0, 1.0, size=(300, 5))
    # Le bloc 0 (OFF) et le bloc 2 (DEF) portent l'essentiel du signal réel
    y = 0.65 * X[:, 0] + 0.35 * X[:, 2] + rng.normal(0.0, 0.25, size=300)
    prior = np.array([0.20, 0.20, 0.20, 0.20, 0.20])

    w = fit_simplex_ridge_weights(X, y, prior_w=prior, reg_strength=0.10, min_w=0.05, max_w=0.45)
    assert abs(float(np.sum(w)) - 1.0) < 1e-6
    assert np.all(w >= 0.0499) and np.all(w <= 0.4501)
    assert w[0] > w[1] and w[0] > w[3]
    assert w[2] > w[3]


def test_weighted_pearson_exact_identity() -> None:
    a = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    w = np.array([10.0, 20.0, 30.0, 20.0, 10.0])
    assert abs(_weighted_pearson(a, 2.0 * a + 1.0, w) - 1.0) < 1e-9

def test_war_uses_target_season_toi_when_rapm_is_multi_season() -> None:
    """Un RAPM 3 saisons (3000 min cumul?es) ne doit jamais gonfler le WAR d'une saison cible."""
    import polars as pl
    from engine.models.war import build_war_valuations

    # 60 patineurs actifs en saison cible (120 min chacun en 20 matchs) + 1 ancien joueur inactif (pid=999)
    stints = []
    rosters = []
    games = [{"game_id": g, "home_team": "BOS", "away_team": "MTL"} for g in range(1, 21)]
    for g in range(1, 21):
        for blk in range(6):
            h_sk = [blk * 5 + j + 1 for j in range(5)]
            a_sk = [30 + blk * 5 + j + 1 for j in range(5)]
            stints.append({
                "game_id": g, "is_5v5": True, "duration_sec": 360,
                "home_goalie": 901, "away_goalie": 902,
                "home_skater_count": 5, "away_skater_count": 5,
                "home_skaters": h_sk, "away_skaters": a_sk,
                "home_xgf": 0.25, "away_xgf": 0.25,
            })
        for pid in range(1, 61):
            rosters.append({"game_id": g, "player_id": pid, "name": f"P{pid}", "team": "BOS" if pid <= 30 else "MTL", "pos": "C", "is_goalie": False})

    rapm_rows = [
        {"player_id": pid, "name": f"P{pid}", "team": "BOS" if pid <= 30 else "MTL", "pos": "C",
         "toi_5v5_min": 3000.0, "xg_off_60": 0.40 if pid == 1 else 0.0, "xg_def_60": 0.15 if pid == 1 else 0.0,
         "xg_net_60": 0.55 if pid == 1 else 0.0, "xg_se_net": 0.11}
        for pid in range(1, 61)
    ]
    rapm_rows.append({
        "player_id": 999, "name": "Retired", "team": "BOS", "pos": "C",
        "toi_5v5_min": 1800.0, "xg_off_60": 0.2, "xg_def_60": 0.1, "xg_net_60": 0.3, "xg_se_net": 0.12,
    })
    shots = pl.DataFrame(schema={"is_empty_net": pl.Boolean, "shooter_id": pl.Int64, "goalie_id": pl.Int64, "is_goal": pl.Boolean, "xg_raw": pl.Float64, "xg_flurry": pl.Float64})

    vals, _ = build_war_valuations(
        rapm_df=pl.DataFrame(rapm_rows),
        shots_xg_df=shots,
        stints_xg_df=pl.DataFrame(stints),
        rosters_df=pl.DataFrame(rosters),
        games_df=pl.DataFrame(games),
    )
    pids = {v.player_id for v in vals}
    assert 999 not in pids
    p1 = next(v for v in vals if v.player_id == 1)
    # Sur ~120 min en 20 MJ -> ~8.4h sur 84 MJ : WAR r?aliste (~1.3), jamais gonfl? ? ~20+
    assert 0.5 < p1.war_84 < 3.5


def test_gradeboard_displays_isolated_st_rapm_and_keeps_neutral_guard() -> None:
    """V?rifie que le Gradeboard affiche le RAPM PP/PK isol? si >= 15m et conserve <15m en mode neutre."""
    from hockey_index.engine.gradeboard import build_gradeboard_12d

    ctx = {
        "p1_60": 2.4, "g_minus_ixg": 4.2, "toi_pp_min": 180.0, "toi_pk_min": 8.0,
        "has_st_rapm_pp": True, "has_st_rapm_pk": False,
        "rapm_pp_xg_60": 0.89, "rapm_pk_xga_saved_60": 0.0,
        "ixg_60": 1.1, "on_xgf_pct": 56.2, "rapm_xgf_60": 0.41,
        "rapm_xga_saved_60": 0.05, "on_xga_60": 2.35,
        "pen_drawn": 18, "pen_taken": 6, "pen_net": 12,
        "bursts_20_60": 16.4, "fo_pct": 51.2, "top_speed_mph": 23.8, "hardest_shot_mph": 91.0,
    }
    scored = {
        "blocks": {
            "off": {"pct": 98, "g_vs_avg": (8.5, "+8.5 G")},
            "ctrl": {"pct": 95, "g_vs_avg": (6.0, "+6.0 G")},
            "def_": {"pct": 54, "g_vs_avg": (0.4, "+0.4 G")},
            "det": {"pct": 90, "g_vs_avg": (2.2, "+2.2 G")},
        },
        "metric_pcts": {
            "p1_60": 98, "g_minus_ixg_60": 85, "pp_eff": 97,
            "ixg_60": 92, "xgf_pct_sva": 90, "rapm_xgf": 96,
            "rapm_xga_saved": 56, "xga_60_inv": 52, "pk_eff": None,
            "pen_net_60": 91, "bursts_20_60": 99, "fo_net_60": 55,
            "top_speed": 99, "hardest_shot": 70,
        },
    }
    domains = build_gradeboard_12d("C", ctx, scored)
    pp_item = next(it for d in domains for it in d.items if it.key == "pp_eff")
    pk_item = next(it for d in domains for it in d.items if it.key == "pk_eff")
    assert pp_item.detail == "+0.89/60"
    assert pk_item.pct is None and pk_item.detail == "<15m"


def test_special_teams_rapm_percentiles_not_compressed_by_nst_fallback() -> None:
    """Verifie que les taux NST bruts (<15m) ne compressent pas les percentiles RAPM PP/PK."""
    from hockey_index.engine.scoring import score_skater_cohort

    pp_vals = [0.90, 0.55, 0.30, 0.15, 0.05, -0.05, -0.15, -0.35]
    pk_vals = [0.60, 0.35, 0.20, 0.08, 0.00, -0.10, -0.22, -0.40]
    rows = []
    for i, (pp_v, pk_v) in enumerate(zip(pp_vals, pk_vals), start=1):
        rows.append(
            {
                "nhl_id": i,
                "toi_5v5_min": 500.0,
                "toi_all_min": 650.0,
                "team_gp": 35.0,
                "toi_pp_min": 120.0,
                "toi_pk_min": 60.0,
                "has_st_rapm_pp": True,
                "has_st_rapm_pk": True,
                "rapm_pp_xg_60": pp_v,
                "rapm_pk_xga_saved_60": pk_v,
                "pp_xgf_60": round(7.68 + pp_v, 2),
                "pk_xga_60": round(7.68 - pk_v, 2),
            }
        )
    # 4 joueurs <15m avec valeurs NST brutes aberrantes qui polluaient l'ecart-type
    for j, (raw_pp, raw_pk) in enumerate([(28.0, 0.0), (0.0, 26.0), (22.0, 1.0), (0.5, 24.0)], start=101):
        rows.append(
            {
                "nhl_id": j,
                "toi_5v5_min": 450.0,
                "toi_all_min": 460.0,
                "team_gp": 35.0,
                "toi_pp_min": 3.0,
                "toi_pk_min": 2.0,
                "has_st_rapm_pp": False,
                "has_st_rapm_pk": False,
                "rapm_pp_xg_60": 0.0,
                "rapm_pk_xga_saved_60": 0.0,
                "pp_xgf_60": raw_pp,
                "pk_xga_60": raw_pk,
            }
        )

    scored = score_skater_cohort("C", rows)
    assert scored[1]["metric_pcts"]["pp_eff"] >= 95
    assert scored[8]["metric_pcts"]["pp_eff"] <= 20
    assert scored[1]["metric_pcts"]["pk_eff"] >= 95
    assert scored[8]["metric_pcts"]["pk_eff"] <= 20
    assert scored[101]["metric_pcts"]["pp_eff"] is None
    assert scored[101]["metric_pcts"]["pk_eff"] is None
