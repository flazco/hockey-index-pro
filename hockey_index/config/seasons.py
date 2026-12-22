"""Resolution autonome des saisons NHL, plafonds salariaux CBA et fenetres glissantes."""

from __future__ import annotations

import os
from datetime import date

SALARY_CAP_BY_SEASON: dict[str, float] = {
    "20232024": 83.5,
    "20242025": 88.0,
    "20252026": 95.5,
    "20262027": 104.0,
    "20272028": 113.5,
}


def resolve_active_season(today: date | None = None) -> str:
    """Retourne la saison NHL active (YYYYYYYY), avec priorite a l'override d'environnement."""
    env_val = (os.getenv("HOCKEY_SEASON") or os.getenv("TARGET_SEASON") or "").strip()
    if len(env_val) == 8 and env_val.isdigit():
        return env_val
    d = today or date.today()
    start_year = d.year if (d.month >= 9 or (d.month == 8 and d.day >= 15)) else d.year - 1
    return f"{start_year}{start_year + 1}"


def shift_season(season_id: str, offset: int) -> str:
    start_year = int(season_id[:4]) + offset
    return f"{start_year}{start_year + 1}"


def season_short_label(season_id: str | None = None, offset: int = 0, projected: bool = False) -> str:
    sid = shift_season(season_id or resolve_active_season(), offset)
    lbl = f"{sid[2:4]}-{sid[6:8]}"
    return f"{lbl}P" if projected else lbl


def season_full_label(season_id: str | None = None, dash: str = "\u2013") -> str:
    sid = season_id or resolve_active_season()
    return f"{sid[:4]}{dash}{sid[6:8]}"


def season_window(season_id: str | None = None, years: int = 3) -> list[str]:
    sid = season_id or resolve_active_season()
    return [shift_season(sid, -i) for i in range(years - 1, -1, -1)]


def games_per_season_for(season_id: str | None = None) -> int:
    sid = season_id or resolve_active_season()
    return 84 if int(sid[:4]) >= 2026 else 82


def salary_cap_for_season(season_id: str | None = None) -> float:
    sid = season_id or resolve_active_season()
    if sid in SALARY_CAP_BY_SEASON:
        return SALARY_CAP_BY_SEASON[sid]
    year = int(sid[:4])
    if year > 2027:
        return round(113.5 * (1.05 ** (year - 2027)), 1)
    return 83.5
