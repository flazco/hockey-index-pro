"""Tests unitaires V3.3b : récupération du quarterback PP et du spécialiste PK en 5v4/4v5."""

from __future__ import annotations

import polars as pl

from engine.models.rapm_special_teams import fit_special_teams_rapm


def test_special_teams_rapm_recovers_pp_driver_and_pk_stopper() -> None:
    stints = []
    games = []
    rosters = []
    for g in range(1, 7):
        gid = 2026020000 + g
        games.append({"game_id": gid, "game_date": f"2026-10-{10+g:02d}", "home_team": "EDM", "away_team": "BOS"})
        for pid in range(1, 21):
            rosters.append({
                "game_id": gid, "player_id": pid, "name": f"P{pid}",
                "team": "EDM" if pid <= 10 else "BOS", "pos": "D" if pid in (1, 11) else "C",
            })
        for s_idx in range(16):
            # Alterner PP1 (avec P1 élite) / PP2 et PK1 (avec P11 élite) / PK2
            pp_unit = [1, 2, 3, 4, 5] if (s_idx % 2 == 0) else [6, 7, 8, 9, 10]
            pk_unit = [11, 12, 13, 14] if ((s_idx + g) % 2 == 0) else [15, 16, 17, 18]
            dur = 45
            xg_pp = 0.08
            if 1 in pp_unit:
                xg_pp += 0.14
            if 11 in pk_unit:
                xg_pp = max(0.01, xg_pp - 0.06)

            stints.append({
                "game_id": gid, "season": "20262027", "duration_sec": dur,
                "home_team": "EDM", "away_team": "BOS",
                "home_skaters": pp_unit, "away_skaters": pk_unit,
                "score_diff_home": 0, "home_zone_start": "O",
                "home_xgf": xg_pp, "away_xgf": 0.0,
                "home_cf": 2.0 if 1 in pp_unit else 1.0, "away_cf": 0.0,
                "home_gf": 0.0, "away_gf": 0.0,
            })

    st_df, _rep = fit_special_teams_rapm(
        pl.DataFrame(stints), pl.DataFrame(games), pl.DataFrame(rosters), n_splits=3, min_toi_pct_min=1.0
    )
    p1 = st_df.filter(pl.col("player_id") == 1).row(0, named=True)
    p6 = st_df.filter(pl.col("player_id") == 6).row(0, named=True)
    p11 = st_df.filter(pl.col("player_id") == 11).row(0, named=True)
    p15 = st_df.filter(pl.col("player_id") == 15).row(0, named=True)

    assert p1["pp_xg_off_60"] > p6["pp_xg_off_60"] + 0.5
    assert p11["pk_xg_def_60"] > p15["pk_xg_def_60"] + 0.2