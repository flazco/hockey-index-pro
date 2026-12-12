from engine.ingest.stints import build_game_stints


def test_build_game_stints_5v5_goal_boundary_and_zone_start():
    # 5 patineurs + 1 gardien par équipe ; changement de trio exact au moment d'un but à t=45s
    goalie_ids = {100, 200}
    shifts = [
        # Gardiens toute la séquence (0 -> 90s)
        {"team": "BOS", "player_id": 100, "period": 1, "start_sec": 0, "end_sec": 90},
        {"team": "MTL", "player_id": 200, "period": 1, "start_sec": 0, "end_sec": 90},
        # Ligne 1 BOS (0 -> 45s) puis Ligne 2 BOS (45 -> 90s)
        *[
            {"team": "BOS", "player_id": 10 + i, "period": 1, "start_sec": 0, "end_sec": 45}
            for i in range(5)
        ],
        *[
            {"team": "BOS", "player_id": 20 + i, "period": 1, "start_sec": 45, "end_sec": 90}
            for i in range(5)
        ],
        # Ligne MTL (0 -> 90s)
        *[
            {"team": "MTL", "player_id": 30 + i, "period": 1, "start_sec": 0, "end_sec": 90}
            for i in range(5)
        ],
    ]
    events = [
        # Mise au jeu gagnée par MTL dans SA zone offensive (= zone défensive pour BOS)
        {
            "event_id": 1,
            "period": 1,
            "period_sec": 0,
            "type_key": "faceoff",
            "is_shot": False,
            "is_goal": False,
            "is_home_event": False,
            "zone_code": "O",
        },
        # But BOS à t=45s (doit être attribué au 1er stint [0, 45), pas au 2e)
        {
            "event_id": 2,
            "period": 1,
            "period_sec": 45,
            "type_key": "goal",
            "is_shot": True,
            "is_goal": True,
            "is_home_event": True,
            "zone_code": "O",
        },
        # Mise au jeu au centre à t=45s
        {
            "event_id": 3,
            "period": 1,
            "period_sec": 45,
            "type_key": "faceoff",
            "is_shot": False,
            "is_goal": False,
            "is_home_event": True,
            "zone_code": "N",
        },
    ]

    stints = build_game_stints(2026020001, "20262027", "BOS", "MTL", events, shifts, goalie_ids)
    assert len(stints) == 2

    s1, s2 = stints
    assert s1["is_5v5"] is True
    assert s1["home_skaters"] == [10, 11, 12, 13, 14]
    assert s1["home_zone_start"] == "D"  # Inversé depuis la zone O de MTL
    assert s1["score_diff_home"] == 0
    assert s1["home_gf"] == 1

    assert s2["home_skaters"] == [20, 21, 22, 23, 24]
    assert s2["home_zone_start"] == "N"
    assert s2["score_diff_home"] == 1  # Score mis à jour après le but
    assert s2["home_gf"] == 0