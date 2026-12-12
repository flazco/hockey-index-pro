from __future__ import annotations

import time
from typing import Any

import httpx

from engine.config import NHL_API_STATS, NHL_API_WEB, NHL_HTML_REPORTS

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class NHLClient:
    """Client HTTP synchrone résilient pour les API NHL (Web, Stats et rapports HTML)."""

    def __init__(self, timeout: float = 20.0, max_retries: int = 4, pause_sec: float = 0.08):
        self.max_retries = max_retries
        self.pause_sec = pause_sec
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "HockeyIndexPro/1.0 (+https://github.com/hockey-index-pro)",
                "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
            },
        )

    def __enter__(self) -> "NHLClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _request(self, url: str) -> httpx.Response:
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = self._client.get(url)
                if resp.status_code == 200:
                    if self.pause_sec > 0:
                        time.sleep(self.pause_sec)
                    return resp
                if resp.status_code in RETRYABLE_STATUS:
                    wait = min(12.0, (2.0**attempt) * 0.75)
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_err = exc
                time.sleep(min(12.0, (2.0**attempt) * 0.75))
        raise RuntimeError(f"NHL HTTP request failed after {self.max_retries} retries: {url}") from last_err

    def get_json(self, url: str) -> dict[str, Any]:
        return self._request(url).json()

    def get_text(self, url: str) -> str:
        return self._request(url).text

    # --- Endpoints officiels NHL ---
    def get_club_schedule(self, team_abbrev: str, season: str) -> list[dict[str, Any]]:
        data = self.get_json(f"{NHL_API_WEB}/club-schedule-season/{team_abbrev}/{season}")
        return data.get("games", [])

    def get_play_by_play(self, game_id: int) -> dict[str, Any]:
        return self.get_json(f"{NHL_API_WEB}/gamecenter/{game_id}/play-by-play")

    def get_shifts_api(self, game_id: int) -> list[dict[str, Any]]:
        url = f"{NHL_API_STATS}/shiftcharts?cayenneExp=gameId={game_id}"
        data = self.get_json(url)
        return data.get("data", [])

    def get_shift_report_html(self, season: str, game_id: int, is_home: bool) -> str | None:
        prefix = "TH" if is_home else "TV"
        short_id = str(game_id)[4:]
        url = f"{NHL_HTML_REPORTS}/{season}/{prefix}{short_id}.HTM"
        try:
            return self.get_text(url)
        except Exception:
            return None