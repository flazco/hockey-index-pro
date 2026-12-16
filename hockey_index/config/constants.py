"""Constantes centrales V2.2 (source unique pour le moteur et l'export)."""

from __future__ import annotations

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_LAKE_DIR = ROOT_DIR / "data_lake"
EXPORTS_DIR = ROOT_DIR / "exports" / "v2.2"
WEB_PUBLIC_DATA_DIR = ROOT_DIR / "web" / "public" / "data"

SEASON_ID = "20262027"
GAMES_PER_SEASON = 84
SALARY_CAP_MILLIONS = 104.0