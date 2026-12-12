import numpy as np
import polars as pl

from engine.config import NHL_TEAMS
from engine.models.heatmaps import (
    build_spatial_profiles,
    compute_kde_surface,
    extract_iso_contours,
)


def test_kde_surface_peaks_in_slot_and_extracts_contours():
    # 50 tirs concentrés dans l'enclave autour de (78, 0)
    rng = np.random.default_rng(12)
    xs_in = rng.normal(78.0, 2.0, size=50)
    ys_in = rng.normal(0.0, 2.0, size=50)
    ws_in = np.full(50, 0.15)

    kde, xs, ys = compute_kde_surface(xs_in, ys_in, ws_in, toi_hours=2.0)
    peak_j, peak_i = np.unravel_index(np.argmax(kde), kde.shape)
    assert 74.0 <= xs[peak_i] <= 82.0
    assert -4.0 <= ys[peak_j] <= 4.0

    # Normalisation factice en pourcentage autour d'une constante -> doit sortir des iso-contours propres
    rel = 100.0 * (kde - np.mean(kde)) / max(1e-6, np.mean(kde))
    contours = extract_iso_contours(rel, xs, ys, levels=(10, 30))
    assert len(contours) == 2
    assert all(len(c["paths"]) >= 1 for c in contours)


def test_build_spatial_profiles_validates_all_32_teams():
    teams = sorted(NHL_TEAMS.keys())
    games = []
    stints = []
    shots = []

    for idx in range(0, 32, 2):
        gid = 2026020001 + idx
        h_tm, a_tm = teams[idx], teams[idx + 1]
        games.append({"game_id": gid, "home_team": h_tm, "away_team": a_tm})
        # Home génère plus d'xG que Away pour créer un contraste net
        stints.append(
            {
                "game_id": gid,
                "home_team": h_tm,
                "away_team": a_tm,
                "duration_sec": 3000,
                "is_5v5": True,
                "home_xgf": 2.8,
                "away_xgf": 1.6,
            }
        )
        for k in range(12):
            shots.append(
                {
                    "game_id": gid,
                    "event_team": h_tm,
                    "is_home_event": True,
                    "xg_bucket": "5v5",
                    "x_norm": 76.0 + (k % 4),
                    "y_norm": float((k % 5) - 2) * 3.0,
                    "xg_flurry": 0.22,
                }
            )
            shots.append(
                {
                    "game_id": gid,
                    "event_team": a_tm,
                    "is_home_event": False,
                    "xg_bucket": "5v5",
                    "x_norm": 48.0 + (k % 5),
                    "y_norm": float((k % 5) - 2) * 6.0,
                    "xg_flurry": 0.08,
                }
            )

    profiles, summary = build_spatial_profiles(
        pl.DataFrame(shots),
        pl.DataFrame(stints),
        pl.DataFrame(games),
    )
    assert len(profiles) == 32
    assert summary["teams"] == 32
    assert {p.off_rank for p in profiles} == set(range(1, 33))
    assert {p.def_rank for p in profiles} == set(range(1, 33))
    assert all(len(p.off_contours) > 0 for p in profiles)