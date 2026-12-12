import numpy as np
import polars as pl

from engine.ingest.pbp_shifts import EVENT_SCHEMA
from engine.models.xg import (
    apply_flurry_adjustment,
    attach_xg_to_stints,
    build_shot_features,
    score_shots_oof,
)


def _make_event(**overrides):
    base = {
        "game_id": 2026020001,
        "season": "20262027",
        "event_id": 1,
        "period": 1,
        "period_sec": 100,
        "game_sec": 100,
        "type_key": "shot-on-goal",
        "is_shot": True,
        "is_goal": False,
        "event_team": "BOS",
        "is_home_event": True,
        "situation_code": "1551",
        "strength_state": "5v5",
        "home_skaters": 5,
        "away_skaters": 5,
        "is_empty_net": False,
        "score_diff_for": 0,
        "shooter_id": 8477956,
        "goalie_id": 8478470,
        "shot_type": "wrist",
        "zone_code": "O",
        "x_raw": 75.0,
        "y_raw": 8.0,
        "x_norm": 75.0,
        "y_norm": 8.0,
        "shot_distance": 16.12,
        "shot_angle": 29.74,
        "prev_event_type": "faceoff",
        "prev_same_team": True,
        "dt_since_prev": 3,
        "dist_from_prev": 20.0,
        "is_rebound": False,
        "is_rush": False,
    }
    base.update(overrides)
    return base


def test_build_shot_features_detects_royal_road_and_filters_blocks():
    rows = [
        _make_event(event_id=1, period_sec=100, type_key="takeaway", is_shot=False, x_raw=70.0, y_raw=-12.0),
        _make_event(
            event_id=2,
            period_sec=102,
            type_key="shot-on-goal",
            x_raw=76.0,
            y_raw=10.0,
            x_norm=76.0,
            y_norm=10.0,
            dt_since_prev=2,
            prev_event_type="takeaway",
        ),
        _make_event(event_id=3, period_sec=105, type_key="blocked-shot", x_raw=60.0, y_raw=5.0),
    ]
    df = pl.DataFrame(rows, schema=EVENT_SCHEMA)
    feat = build_shot_features(df)

    # Blocked shot et takeaway doivent être filtrés -> 1 seul tir Fenwick
    assert feat.height == 1
    assert feat["abs_dy_prev"][0] == 22.0
    assert feat["crossed_royal_road_i"][0] == 1
    assert feat["xg_bucket"][0] == "5v5"


def test_flurry_adjustment_caps_joint_probability_and_resets_after_goal():
    gids = np.array([1, 1, 1, 1, 1])
    pers = np.array([1, 1, 1, 1, 1])
    secs = np.array([100, 101, 103, 105, 120])
    tms = np.array(["BOS", "BOS", "BOS", "BOS", "BOS"])
    goals = np.array([0, 0, 1, 0, 0])
    raw = np.array([0.5, 0.5, 0.5, 0.5, 0.5])

    adj = apply_flurry_adjustment(gids, pers, secs, tms, goals, raw, max_gap_sec=3)
    # Tirs 0,1,2 forment une rafale -> 0.5, 0.25, 0.125 (somme 0.875)
    assert np.allclose(adj[:3], [0.5, 0.25, 0.125])
    # Tir 2 était un but -> tir 3 repart à 0.5 même si dt=2s
    assert np.isclose(adj[3], 0.5)
    # Tir 4 a un écart de 15s -> repart à 0.5
    assert np.isclose(adj[4], 0.5)


def test_score_shots_oof_learns_distance_signal():
    rng = np.random.default_rng(7)
    rows = []
    for g in range(12):
        for s in range(30):
            dist = float(rng.uniform(5.0, 65.0))
            prob = 1.0 / (1.0 + np.exp((dist - 16.0) / 8.0))
            is_g = bool(rng.random() < prob)
            rows.append(
                _make_event(
                    game_id=2026020000 + g,
                    event_id=s + 1,
                    period_sec=10 + s * 20,
                    type_key="goal" if is_g else "shot-on-goal",
                    is_goal=is_g,
                    x_norm=89.0 - dist,
                    y_norm=0.0,
                    shot_distance=dist,
                    shot_angle=0.0,
                )
            )
    feat = build_shot_features(pl.DataFrame(rows, schema=EVENT_SCHEMA))
    scored, metrics = score_shots_oof(feat, n_splits=4)

    assert scored.height == len(rows)
    assert metrics["overall"]["oof_auc"] > 0.65
    assert (scored["xg_raw"] > 0).all() and (scored["xg_raw"] < 1).all()


def test_attach_xg_to_stints_preserves_total_xg():
    stints = pl.DataFrame(
        {
            "game_id": [1, 1],
            "period": [1, 1],
            "start_sec": [0, 45],
            "end_sec": [45, 90],
        }
    )
    shots = pl.DataFrame(
        {
            "game_id": [1, 1],
            "period": [1, 1],
            "period_sec": [45, 70],
            "event_id": [10, 20],
            "is_home_event": [True, False],
            "xg_raw": [0.22, 0.14],
            "xg_flurry": [0.20, 0.14],
        }
    )
    out = attach_xg_to_stints(stints, shots)
    assert np.isclose(out["home_xgf"][0], 0.20)
    assert np.isclose(out["away_xgf"][1], 0.14)
    assert out["home_ff"].sum() == 1 and out["away_ff"].sum() == 1