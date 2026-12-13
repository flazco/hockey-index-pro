import polars as pl

from engine.config import NHL_TEAMS
from engine.models.simulator import (
    SCHEDULE_SCHEMA,
    compute_standings_and_ratings,
    evaluate_walkforward_ledger,
    exact_bo7_series,
    run_monte_carlo_season,
)


def test_exact_bo7_series_symmetry_and_favorites():
    # Équipes parfaitement égales -> 50% de chances et ~5.81 matchs en moyenne
    wp50, eg50 = exact_bo7_series(0.5, 0.5)
    assert wp50 == 50.0
    assert 5.75 <= eg50 <= 5.88

    # Grand favori -> win% élevé et série plus courte
    wp_fav, eg_fav = exact_bo7_series(0.75, 0.65)
    assert wp_fav > 85.0
    assert eg_fav < eg50


def test_monte_carlo_season_validates_pydantic_invariants():
    teams = sorted(NHL_TEAMS.keys())
    games_rows = []
    stint_rows = []
    rem_rows = []
    gid = 2026020001

    # 20 journées déjà jouées : les équipes de début d'alphabet dominent pour créer un fort gradient
    for day in range(1, 21):
        for k in range(0, 32, 2):
            h, a = teams[k], teams[k + 1]
            h_wins = (k < 16) or (day % 3 == 0)
            games_rows.append(
                {
                    "game_id": gid,
                    "season": "20262027",
                    "game_date": f"2026-10-{day:02d}",
                    "away_team": a,
                    "home_team": h,
                    "away_score": 1 if h_wins else 4,
                    "home_score": 4 if h_wins else 1,
                    "period_type": "REG",
                }
            )
            stint_rows.append(
                {
                    "game_id": gid,
                    "home_team": h,
                    "away_team": a,
                    "duration_sec": 3000,
                    "is_5v5": True,
                    "home_xgf": 3.0 if h_wins else 1.7,
                    "away_xgf": 1.6 if h_wins else 2.9,
                }
            )
            gid += 1

    # 10 journées restantes à simuler
    for day in range(1, 11):
        for k in range(0, 32, 2):
            rem_rows.append(
                {
                    "game_id": gid,
                    "season": "20262027",
                    "game_date": f"2026-11-{day:02d}",
                    "start_time_utc": f"2026-11-{day:02d}T00:00:00Z",
                    "away_team": teams[k + 1],
                    "home_team": teams[k],
                    "game_state": "FUT",
                }
            )
            gid += 1

    games_df = pl.DataFrame(games_rows)
    stints_df = pl.DataFrame(stint_rows)
    rem_df = pl.DataFrame(rem_rows, schema=SCHEDULE_SCHEMA)

    standings, ratings = compute_standings_and_ratings(games_df, stints_df)
    art, slate = run_monte_carlo_season("20262027", standings, ratings, games_df, rem_df, n_sims=2000, seed=7)

    assert len(art.teams) == 32
    assert len(art.round1_bracket) == 8
    assert 99.5 <= sum(t.cup_pct for t in art.teams) <= 100.5
    assert 99.5 <= sum(t.lotto1_pct for t in art.teams) <= 100.5
    assert len(slate) == 16  # 16 matchs sur la prochaine date

    cal = evaluate_walkforward_ledger(games_df, stints_df, xg_oof_auc=0.779, xg_oof_brier=0.055)
    assert cal.graded_games > 0
    assert cal.brier_score is not None and cal.brier_score < 0.25