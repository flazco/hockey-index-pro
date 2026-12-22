"""Constantes centrales V4.0 (pilotees dynamiquement par la saison active)."""

from __future__ import annotations

from pathlib import Path

from hockey_index.config.seasons import (
    games_per_season_for,
    resolve_active_season,
    salary_cap_for_season,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_LAKE_DIR = ROOT_DIR / "data_lake"
EXPORTS_DIR = ROOT_DIR / "exports" / "v2.2"
WEB_PUBLIC_DATA_DIR = ROOT_DIR / "web" / "public" / "data"

SEASON_ID = resolve_active_season()
GAMES_PER_SEASON = games_per_season_for(SEASON_ID)
SALARY_CAP_MILLIONS = salary_cap_for_season(SEASON_ID)
