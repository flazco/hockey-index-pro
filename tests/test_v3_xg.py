"""Tests unitaires V3.2 : verrou anti-fuite post-but, taxonomie Rush/Forecheck et fatigue de présence."""

from __future__ import annotations

import polars as pl

from engine.models.xg import build_shot_features


def test_build_shot_features_blocks_post_goal_faceoff_leakage() -> None:
    """Un faceoff au centre (0,0) au même period_sec avec un event_id inférieur au but ne doit JAMAIS précéder le but."""
    events = pl.DataFrame(
        [
            {
                "game_id": 2024020001, "season": "20242025", "event_id": 100, "period": 1, "period_sec": 300,
                "game_sec": 300, "type_key": "takeaway", "is_shot": False, "is_goal": False, "event_team": "BOS",
                "is_home_event": True, "situation_code": "1551", "strength_state": "5v5", "home_skaters": 5,
                "away_skaters": 5, "is_empty_net": False, "score_diff_for": 0, "shooter_id": None, "goalie_id": None,
                "shot_type": None, "zone_code": "D", "x_raw": -55.0, "y_raw": -20.0, "x_norm": -55.0, "y_norm": -20.0,
                "shot_distance": None, "shot_angle": None, "prev_event_type": None, "prev_same_team": False,
                "dt_since_prev": None, "dist_from_prev": None, "is_rebound": False, "is_rush": False,
            },
            # Mise au jeu post-but au centre (0, 0) à t=305 avec event_id=101 < event_id du but (102)
            {
                "game_id": 2024020001, "season": "20242025", "event_id": 101, "period": 1, "period_sec": 305,
                "game_sec": 305, "type_key": "faceoff", "is_shot": False, "is_goal": False, "event_team": "MTL",
                "is_home_event": False, "situation_code": "1551", "strength_state": "5v5", "home_skaters": 5,
                "away_skaters": 5, "is_empty_net": False, "score_diff_for": 0, "shooter_id": None, "goalie_id": None,
                "shot_type": None, "zone_code": "N", "x_raw": 0.0, "y_raw": 0.0, "x_norm": 0.0, "y_norm": 0.0,
                "shot_distance": None, "shot_angle": None, "prev_event_type": None, "prev_same_team": False,
                "dt_since_prev": None, "dist_from_prev": None, "is_rebound": False, "is_rush": False,
            },
            # Le but marqué à t=305 après la remontée depuis (-55, -20) -> (+76, +12)
            {
                "game_id": 2024020001, "season": "20242025", "event_id": 102, "period": 1, "period_sec": 305,
                "game_sec": 305, "type_key": "goal", "is_shot": True, "is_goal": True, "event_team": "BOS",
                "is_home_event": True, "situation_code": "1551", "strength_state": "5v5", "home_skaters": 5,
                "away_skaters": 5, "is_empty_net": False, "score_diff_for": 0, "shooter_id": 8477956, "goalie_id": 8480000,
                "shot_type": "wrist", "zone_code": "O", "x_raw": 76.0, "y_raw": 12.0, "x_norm": 76.0, "y_norm": 12.0,
                "shot_distance": 17.69, "shot_angle": 42.7, "prev_event_type": "takeaway", "prev_same_team": True,
                "dt_since_prev": 5, "dist_from_prev": 134.85, "is_rebound": False, "is_rush": True,
            },
        ]
    )

    feats = build_shot_features(events)
    assert feats.height == 1
    row = feats.row(0, named=True)
    # L'événement précédent doit être le takeaway (-55, -20), jamais le faceoff (0, 0)
    assert row["prev_event_code"] == 7  # takeaway
    assert abs(row["abs_dy_prev"] - 32.0) < 1e-6  # |12 - (-20)| = 32, et NON 12
    assert row["is_rush_i"] == 1
    assert row["dt_prev_clipped"] == 5.0

def test_shift_fatigue_ignores_post_goal_boundary() -> None:
    """Un but ? t=305 ne doit JAMAIS lire le stint/shift post-but d?marrant ? t=305 (elapsed=0)."""
    events = pl.DataFrame(
        [
            {
                "game_id": 2026020001, "season": "20262027", "event_id": 200, "period": 1, "period_sec": 305,
                "game_sec": 305, "type_key": "goal", "is_shot": True, "is_goal": True, "event_team": "BOS",
                "is_home_event": True, "situation_code": "1551", "strength_state": "5v5", "home_skaters": 5,
                "away_skaters": 5, "is_empty_net": False, "score_diff_for": 0, "shooter_id": 1, "goalie_id": 99,
                "shot_type": "wrist", "zone_code": "O", "x_raw": 75.0, "y_raw": 5.0, "x_norm": 75.0, "y_norm": 5.0,
                "shot_distance": 14.87, "shot_angle": 19.6, "prev_event_type": None, "prev_same_team": False,
                "dt_since_prev": None, "dist_from_prev": None, "is_rebound": False, "is_rush": False,
            }
        ]
    )
    stints = pl.DataFrame(
        [
            {"game_id": 2026020001, "period": 1, "start_sec": 280, "end_sec": 305, "duration_sec": 25, "home_skaters": [1], "away_skaters": [2]},
            {"game_id": 2026020001, "period": 1, "start_sec": 305, "end_sec": 340, "duration_sec": 35, "home_skaters": [3], "away_skaters": [4]},
        ]
    )
    shifts = pl.DataFrame(
        [
            {"game_id": 2026020001, "period": 1, "player_id": 1, "start_sec": 275, "end_sec": 305},
            {"game_id": 2026020001, "period": 1, "player_id": 2, "start_sec": 260, "end_sec": 305},
            {"game_id": 2026020001, "period": 1, "player_id": 3, "start_sec": 305, "end_sec": 340},
            {"game_id": 2026020001, "period": 1, "player_id": 4, "start_sec": 305, "end_sec": 340},
        ]
    )
    feats = build_shot_features(events, shifts_df=shifts, stints_df=stints)
    row = feats.row(0, named=True)
    # Le d?fenseur #2 est sur la glace depuis t=260 -> 45s (et non #4 ? 0s) ; l'attaquant #1 depuis t=275 -> 30s
    assert abs(row["def_shift_mean_sec"] - 45.0) < 1e-4
    assert abs(row["shift_fatigue_diff_sec"] - 15.0) < 1e-4
