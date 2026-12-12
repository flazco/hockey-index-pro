from engine.ingest.pbp_shifts import (
    extract_pbp_events,
    normalize_coords,
    parse_mmss,
    parse_situation_code,
)


def test_parse_mmss():
    assert parse_mmss("00:00") == 0
    assert parse_mmss("12:34") == 754
    assert parse_mmss("20:00") == 1200
    assert parse_mmss(None) == 0


def test_parse_situation_code():
    # 5v5 normal
    assert parse_situation_code("1551", is_home_event=True) == (5, 5, "5v5", False)
    # Home Power Play 5v4
    assert parse_situation_code("1451", is_home_event=True) == (5, 4, "5v4", False)
    assert parse_situation_code("1451", is_home_event=False) == (5, 4, "4v5", False)
    # Away pulled goalie (6v5), home shoots at empty net
    assert parse_situation_code("0651", is_home_event=True) == (5, 6, "5v6", True)


def test_normalize_coords_geometry():
    # Home défend à gauche -> attaque +X (cage à +89, 0). Tir plein axe à 10 pieds
    xn, yn, dist, ang = normalize_coords(79.0, 0.0, is_home_event=True, home_defending_side="left")
    assert (xn, yn, dist, ang) == (79.0, 0.0, 10.0, 0.0)

    # Away attaque -X (cage à -89, 0). Tir à (-79, 0) normalisé en (+79, 0)
    xn2, yn2, dist2, ang2 = normalize_coords(-79.0, 0.0, is_home_event=False, home_defending_side="left")
    assert (xn2, yn2, dist2, ang2) == (79.0, 0.0, 10.0, 0.0)


def test_extract_pbp_detects_rebound_and_score_state():
    sample_pbp = {
        "id": 2026020001,
        "homeTeam": {"id": 6, "abbrev": "BOS"},
        "awayTeam": {"id": 8, "abbrev": "MTL"},
        "plays": [
            {
                "eventId": 10,
                "periodDescriptor": {"number": 1, "periodType": "REG"},
                "timeInPeriod": "05:00",
                "typeDescKey": "shot-on-goal",
                "situationCode": "1551",
                "homeTeamDefendingSide": "left",
                "details": {
                    "eventOwnerTeamId": 6,
                    "shootingPlayerId": 8477956,
                    "goalieInNetId": 8478470,
                    "shotType": "wrist",
                    "zoneCode": "O",
                    "xCoord": 74,
                    "yCoord": 6,
                },
            },
            {
                "eventId": 11,
                "periodDescriptor": {"number": 1, "periodType": "REG"},
                "timeInPeriod": "05:02",
                "typeDescKey": "goal",
                "situationCode": "1551",
                "homeTeamDefendingSide": "left",
                "details": {
                    "eventOwnerTeamId": 6,
                    "scoringPlayerId": 8477956,
                    "goalieInNetId": 8478470,
                    "shotType": "backhand",
                    "zoneCode": "O",
                    "xCoord": 82,
                    "yCoord": -2,
                },
            },
        ],
    }
    events = extract_pbp_events(sample_pbp, "20262027")
    assert len(events) == 2
    assert events[0]["is_rebound"] is False
    assert events[0]["score_diff_for"] == 0
    assert events[1]["is_goal"] is True
    assert events[1]["is_rebound"] is True
    assert events[1]["dt_since_prev"] == 2
    assert events[1]["score_diff_for"] == 0  # Score AVANT le but