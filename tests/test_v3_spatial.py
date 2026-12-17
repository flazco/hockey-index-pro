"""Tests unitaires V3.3a : partition 6 zones et récupération du talent spatial isolé."""

from __future__ import annotations

import polars as pl

from engine.models.spatial_isolated import classify_zone_idx, fit_spatial_isolated_from_stints


def test_spatial_isolated_recovers_crease_defender_and_slot_creator() -> None:
    assert classify_zone_idx(84.0, 4.0) == 0   # crease
    assert classify_zone_idx(74.0, 8.0) == 1   # inner_slot
    assert classify_zone_idx(60.0, 10.0) == 2  # high_slot
    assert classify_zone_idx(65.0, 25.0) == 3  # left_flank
    assert classify_zone_idx(65.0, -25.0) == 4 # right_flank
    assert classify_zone_idx(38.0, 5.0) == 5   # point

    # Jeu synthétique : Joueur 1 crée massivement en inner_slot ; Joueur 2 verrouille le crease en défense
    stints = []
    shots = []
    games = []
    rosters = []
    ev_id = 1
    for g in range(1, 7):
        gid = 2026020000 + g
        games.append({"game_id": gid, "game_date": f"2026-10-{10+g:02d}", "home_team": "BOS", "away_team": "MTL"})
        for pid in range(1, 21):
            rosters.append({
                "game_id": gid, "player_id": pid, "name": f"P{pid}",
                "team": "BOS" if pid <= 10 else "MTL", "pos": "D" if pid in (2, 12) else "C",
            })
        for s_idx in range(20):
            t0 = s_idx * 45
            t1 = t0 + 45
            h_sk = [1, 2, 3, 4, 5] if (s_idx % 2 == 0) else [6, 7, 8, 9, 10]
            a_sk = [11, 12, 13, 14, 15] if ((s_idx + g) % 2 == 0) else [16, 17, 18, 19, 20]
            stints.append({
                "game_id": gid, "season": "20262027", "period": 1, "start_sec": t0, "end_sec": t1,
                "duration_sec": 45, "is_5v5": True, "home_team": "BOS", "away_team": "MTL",
                "home_skaters": h_sk, "away_skaters": a_sk, "score_diff_home": 0, "home_zone_start": "N",
            })
            # P1 en attaque -> tirs dangereux dans l'inner_slot (75, 4)
            if 1 in h_sk:
                shots.append({
                    "game_id": gid, "season": "20262027", "period": 1, "period_sec": t0 + 20, "event_id": ev_id,
                    "is_home_event": True, "is_empty_net": False, "strength_state": "5v5",
                    "x_norm": 75.0, "y_norm": 4.0, "xg_flurry": 0.25, "xg_raw": 0.25, "is_goal": False,
                })
                ev_id += 1
            # Sans P2 en défense -> l'adversaire concède dans le crease (84, 2)
            if 2 not in h_sk:
                shots.append({
                    "game_id": gid, "season": "20262027", "period": 1, "period_sec": t0 + 30, "event_id": ev_id,
                    "is_home_event": False, "is_empty_net": False, "strength_state": "5v5",
                    "x_norm": 84.0, "y_norm": 2.0, "xg_flurry": 0.30, "xg_raw": 0.30, "is_goal": False,
                })
                ev_id += 1

    sp_df, _rep = fit_spatial_isolated_from_stints(
        pl.DataFrame(stints), pl.DataFrame(shots), pl.DataFrame(games), pl.DataFrame(rosters), n_splits=3
    )
    p1 = sp_df.filter(pl.col("player_id") == 1).row(0, named=True)
    p2 = sp_df.filter(pl.col("player_id") == 2).row(0, named=True)
    assert p1["off_inner_slot_xg60"] > 0.2
    assert p2["def_crease_xg60"] > 0.2