import polars as pl

from engine.models.war import build_war_valuations


def test_build_war_valuations_ranks_star_and_goalie_with_surplus():
    games = pl.DataFrame(
        {
            "game_id": [1, 2, 3, 4],
            "home_team": ["BOS", "MTL", "BOS", "MTL"],
            "away_team": ["MTL", "BOS", "MTL", "BOS"],
        }
    )
    rosters = pl.DataFrame(
        {
            "game_id": [1, 1, 1, 1],
            "player_id": [10, 20, 100, 200],
            "name": ["Star Center", "Depth Wing", "Elite Goalie", "Struggling Goalie"],
            "team": ["BOS", "MTL", "BOS", "MTL"],
            "pos": ["C", "LW", "G", "G"],
            "is_goalie": [False, False, True, True],
        }
    )
    rapm = pl.DataFrame(
        {
            "player_id": [10, 20],
            "name": ["Star Center", "Depth Wing"],
            "team": ["BOS", "MTL"],
            "pos": ["C", "LW"],
            "toi_5v5_min": [72.0, 48.0],
            "xg_off_60": [0.32, -0.20],
            "xg_def_60": [0.14, -0.10],
            "xg_net_60": [0.46, -0.30],
            "xg_se_net": [0.16, 0.22],
        }
    )
    # 10 tirs dangereux : Star Center marque 3 buts sur 1.2 xG ; Elite Goalie bloque tout ; Struggling Goalie encaisse 3
    shots = pl.DataFrame(
        {
            "is_empty_net": [False] * 10,
            "shooter_id": [10] * 5 + [20] * 5,
            "goalie_id": [200] * 5 + [100] * 5,
            "is_goal": [True, True, True, False, False, False, False, False, False, False],
            "xg_raw": [0.24, 0.24, 0.24, 0.24, 0.24, 0.25, 0.25, 0.25, 0.25, 0.25],
        }
    )
    # Stint PP où BOS (joueur 10) génère beaucoup d'xG contre MTL (joueur 20)
    stints = pl.DataFrame(
        {
            "is_5v5": [False],
            "duration_sec": [600],
            "home_goalie": [100],
            "away_goalie": [200],
            "home_skater_count": [5],
            "away_skater_count": [4],
            "home_skaters": [[10, 11, 12, 13, 14]],
            "away_skaters": [[20, 21, 22, 23]],
            "home_xgf": [2.2],
            "away_xgf": [0.0],
        }
    )
    cap_df = pl.DataFrame({"player_id": [10, 20], "cap_hit_m": [6.0, 4.0]})

    vals, summary = build_war_valuations(rapm, shots, stints, rosters, games, cap_df=cap_df)
    by_id = {p.player_id: p for p in vals}

    assert summary["skaters"] == 2
    assert summary["goalies"] == 2

    star, depth = by_id[10], by_id[20]
    assert star.war_84 > depth.war_84
    assert star.ovr > depth.ovr
    assert star.breakdown.evo > 0 and star.breakdown.finishing > 0
    assert star.surplus_m == round(star.market_value_m - 6.0, 2)

    elite_g, poor_g = by_id[100], by_id[200]
    assert elite_g.breakdown.gsax > 0
    assert elite_g.war_84 > poor_g.war_84