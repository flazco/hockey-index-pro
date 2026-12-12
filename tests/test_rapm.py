import numpy as np
import polars as pl

from engine.models.rapm import compute_b2b_flags, fit_rapm_from_stints


def test_compute_b2b_flags():
    games = pl.DataFrame(
        {
            "game_id": [1, 2, 3],
            "game_date": ["2026-10-10", "2026-10-11", "2026-10-13"],
            "home_team": ["BOS", "MTL", "BOS"],
            "away_team": ["MTL", "BOS", "TOR"],
        }
    )
    flags = compute_b2b_flags(games)
    assert flags[(1, "BOS")] is False
    assert flags[(2, "BOS")] is True   # Jour consécutif
    assert flags[(2, "MTL")] is True
    assert flags[(3, "BOS")] is False  # 2 jours d'écart


def test_fit_rapm_recovers_offensive_and_defensive_talent():
    rng = np.random.default_rng(42)
    # 20 patineurs synthétiques : joueur 1 = élite offensive (+0.9), joueur 2 = élite défensive (-0.9 contre)
    all_pids = list(range(1, 21))
    true_off = {pid: 0.0 for pid in all_pids}
    true_def = {pid: 0.0 for pid in all_pids}  # négatif = concède moins
    true_off[1] = 0.90
    true_def[2] = -0.90

    stints = []
    games = []
    for g in range(1, 31):
        games.append(
            {
                "game_id": 2026020000 + g,
                "game_date": f"2026-10-{min(28, g):02d}",
                "home_team": "BOS",
                "away_team": "MTL",
            }
        )
        for s in range(40):
            perm = rng.permutation(all_pids).tolist()
            h_sk = perm[:5]
            a_sk = perm[5:10]
            dur = 60
            hrs = dur / 3600.0
            hz = "O" if s % 4 == 0 else "F"
            oz_boost_h = 0.6 if hz == "O" else 0.0
            oz_boost_a = -0.3 if hz == "O" else 0.0

            h_rate = max(0.2, 2.4 + oz_boost_h + sum(true_off[p] for p in h_sk) + sum(true_def[p] for p in a_sk) + rng.normal(0, 0.3))
            a_rate = max(0.2, 2.2 + oz_boost_a + sum(true_off[p] for p in a_sk) + sum(true_def[p] for p in h_sk) + rng.normal(0, 0.3))

            stints.append(
                {
                    "game_id": 2026020000 + g,
                    "season": "20262027",
                    "duration_sec": dur,
                    "home_team": "BOS",
                    "away_team": "MTL",
                    "home_skaters": h_sk,
                    "away_skaters": a_sk,
                    "is_5v5": True,
                    "score_diff_home": 0,
                    "home_zone_start": hz,
                    "home_xgf": h_rate * hrs,
                    "away_xgf": a_rate * hrs,
                    "home_cf": int(round(h_rate * 15 * hrs)),
                    "away_cf": int(round(a_rate * 15 * hrs)),
                    "home_gf": 0,
                    "away_gf": 0,
                }
            )

    rosters = pl.DataFrame(
        {
            "game_id": [2026020001] * 20,
            "player_id": all_pids,
            "name": [f"Skater {p}" for p in all_pids],
            "team": ["BOS" if p <= 10 else "MTL" for p in all_pids],
            "pos": ["C"] * 20,
            "headshot": [""] * 20,
        }
    )

    rapm_df, report = fit_rapm_from_stints(
        pl.DataFrame(stints),
        pl.DataFrame(games),
        rosters,
        n_splits=5,
        min_toi_pct_min=1.0,
    )

    assert rapm_df.height == 20
    # Joueur 1 doit être #1 en offense, Joueur 2 doit être #1 en suppression défensive
    top_off_pid = rapm_df.sort("xg_off_60", descending=True)["player_id"][0]
    top_def_pid = rapm_df.sort("xg_def_60", descending=True)["player_id"][0]
    assert top_off_pid == 1
    assert top_def_pid == 2

    # L'effet mise au jeu en zone offensive doit être clairement positif
    assert report["covariates"]["xg"]["zs_O"] > 0.25

    # Invariants mathématiques stricts
    assert np.allclose(rapm_df["xg_net_60"].to_numpy(), rapm_df["xg_off_60"].to_numpy() + rapm_df["xg_def_60"].to_numpy(), atol=1e-3)
    assert (rapm_df["xg_se_net"] > 0).all()
    assert rapm_df["xg_net_pct"].min() >= 1 and rapm_df["xg_net_pct"].max() <= 99