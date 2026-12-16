from __future__ import annotations

import argparse
import io
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import httpx
import polars as pl

from engine.config import DATA_LAKE_DIR, SEASON_ID

NHL_EDGE_BASE = "https://api-web.nhle.com/v1/edge"
MONEYPUCK_BASE = "https://moneypuck.com/moneypuck/playerData/seasonSummary"
HISTORY_YEARS = ["2024", "2025"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HockeyIndexPRO/1.0",
    "Accept": "application/json,text/csv,*/*",
}


def _mp_season_year(season_id: str) -> str:
    return season_id[:4]


def fetch_moneypuck_season(season: str = SEASON_ID) -> dict[str, pl.DataFrame]:
    year = _mp_season_year(season)
    out_dir = DATA_LAKE_DIR / season
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, pl.DataFrame] = {}

    with httpx.Client(timeout=30.0, follow_redirects=True, headers=HEADERS) as client:
        for kind in ("skaters", "goalies", "lines"):
            url = f"{MONEYPUCK_BASE}/{year}/regular/{kind}.csv"
            resp = client.get(url)
            resp.raise_for_status()
            df = pl.read_csv(io.BytesIO(resp.content), infer_schema_length=5000, ignore_errors=True)
            out_path = out_dir / f"moneypuck_{kind}.parquet"
            df.write_parquet(out_path, compression="zstd")
            saved[kind] = df
            print(f"  [MoneyPuck {year}] {kind:8s} -> {df.height:6d} lignes × {df.width:3d} cols ({out_path.name})")

    return saved


def fetch_moneypuck_history(years: list[str] | None = None) -> dict[str, pl.DataFrame]:
    """Télécharge les saisons MoneyPuck précédentes (2024–25, 2025–26) pour le True Talent 3 ans."""
    hist_dir = DATA_LAKE_DIR / "history"
    hist_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, pl.DataFrame] = {}

    with httpx.Client(timeout=30.0, follow_redirects=True, headers=HEADERS) as client:
        for yr in years or HISTORY_YEARS:
            for kind in ("skaters", "goalies"):
                out_path = hist_dir / f"moneypuck_{kind}_{yr}.parquet"
                url = f"{MONEYPUCK_BASE}/{yr}/regular/{kind}.csv"
                resp = client.get(url)
                resp.raise_for_status()
                df = pl.read_csv(io.BytesIO(resp.content), infer_schema_length=5000, ignore_errors=True)
                df.write_parquet(out_path, compression="zstd")
                saved[f"{kind}_{yr}"] = df
                print(f"  [MoneyPuck Hist {yr}] {kind:8s} -> {df.height:6d} lignes ({out_path.name})")
    return saved


def _dig(obj: Any, *keys: str, default: Any = None) -> Any:
    cur = obj
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur


def _fetch_one_skater_edge(client: httpx.Client, pid: int, season: str) -> dict[str, Any] | None:
    url = f"{NHL_EDGE_BASE}/skater-detail/{pid}/{season}/2"
    for attempt in range(2):
        try:
            r = client.get(url)
            if r.status_code == 200:
                d = r.json()
                top_shot = d.get("topShotSpeed") or {}
                sk_speed = d.get("skatingSpeed") or {}
                zone_time = d.get("zoneTimeDetails") or {}
                sog_sum = d.get("sogSummary") or []

                oz_pct = _dig(zone_time, "offensiveZonePctg")
                oz_pctl = _dig(zone_time, "offensiveZonePercentile")
                dz_pct = _dig(zone_time, "defensiveZonePctg")
                dz_pctl = _dig(zone_time, "defensiveZonePercentile")

                if oz_pct is None and isinstance(zone_time, list):
                    pick = next((z for z in zone_time if z.get("strengthCode") in ("all", "es")), zone_time[0] if zone_time else {})
                    oz_pct = pick.get("offensiveZonePctg")
                    oz_pctl = pick.get("offensiveZonePercentile")
                    dz_pct = pick.get("defensiveZonePctg")
                    dz_pctl = pick.get("defensiveZonePercentile")

                def _pct100(v: Any) -> float | None:
                    if v is None:
                        return None
                    fv = float(v)
                    return round(fv * 100.0, 1) if fv <= 1.0 else round(fv, 1)

                max_mph = _dig(sk_speed, "speedMax", "imperial") or _dig(sk_speed, "maxSkatingSpeed", "imperial")
                max_mph_pct = _dig(sk_speed, "speedMax", "percentile") or _dig(sk_speed, "maxSkatingSpeed", "percentile")
                bursts_20 = _dig(sk_speed, "burstsOver20", "value")
                bursts_20_pct = _dig(sk_speed, "burstsOver20", "percentile")
                bursts_22 = _dig(sk_speed, "burstsOver22", "value")

                shot_mph = _dig(top_shot, "imperial") or _dig(top_shot, "value", "imperial")
                shot_mph_pct = _dig(top_shot, "percentile")

                dist_obj = d.get("skatingDistance") or {}
                dist_mi = _dig(dist_obj, "distanceTotal", "imperial") or _dig(dist_obj, "imperial")
                dist_pct = _dig(dist_obj, "distanceTotal", "percentile") or _dig(dist_obj, "percentile")

                hd_sog = hd_goals = 0
                if isinstance(sog_sum, list):
                    for item in sog_sum:
                        code = str(item.get("locationCode") or "").lower()
                        if "high" in code:
                            hd_sog = int(item.get("shots") or 0)
                            hd_goals = int(item.get("goals") or 0)

                return {
                    "player_id": pid,
                    "is_goalie_edge": False,
                    "edge_max_speed_mph": round(float(max_mph), 2) if max_mph is not None else None,
                    "edge_max_speed_pct": _pct100(max_mph_pct),
                    "edge_bursts_20": int(bursts_20) if bursts_20 is not None else None,
                    "edge_bursts_20_pct": _pct100(bursts_20_pct),
                    "edge_bursts_22": int(bursts_22) if bursts_22 is not None else None,
                    "edge_shot_speed_mph": round(float(shot_mph), 1) if shot_mph is not None else None,
                    "edge_shot_speed_pct": _pct100(shot_mph_pct),
                    "edge_distance_mi": round(float(dist_mi), 2) if dist_mi is not None else None,
                    "edge_distance_pct": _pct100(dist_pct),
                    "edge_oz_pct": _pct100(oz_pct),
                    "edge_oz_pct_rank": _pct100(oz_pctl),
                    "edge_dz_pct": _pct100(dz_pct),
                    "edge_dz_pct_rank": _pct100(dz_pctl),
                    "edge_hd_sog": hd_sog,
                    "edge_hd_goals": hd_goals,
                }
            if r.status_code == 429:
                time.sleep(0.7 * (attempt + 1))
                continue
            return None
        except httpx.HTTPError:
            time.sleep(0.3)
    return None


def _fetch_one_goalie_edge(client: httpx.Client, pid: int, season: str) -> dict[str, Any] | None:
    url = f"{NHL_EDGE_BASE}/goalie-detail/{pid}/{season}/2"
    try:
        r = client.get(url)
        if r.status_code != 200:
            return None
        d = r.json()
        stats = d.get("stats") or {}
        sv_pct = _dig(stats, "savePctg", "value")
        sv_pctl = _dig(stats, "savePctg", "percentile")
        hd_sv = _dig(stats, "highDangerSavePctg", "value") or _dig(d, "shotLocationSummary", "highDangerSavePctg")
        hd_pctl = _dig(stats, "highDangerSavePctg", "percentile")
        g_900 = _dig(stats, "gamesAbove900", "value")

        def _pct100(v: Any) -> float | None:
            if v is None:
                return None
            fv = float(v)
            return round(fv * 100.0, 1) if fv <= 1.0 else round(fv, 1)

        return {
            "player_id": pid,
            "is_goalie_edge": True,
            "edge_g_sv_pct": round(float(sv_pct), 4) if sv_pct is not None else None,
            "edge_g_sv_pct_rank": _pct100(sv_pctl),
            "edge_g_hd_sv_pct": _pct100(hd_sv),
            "edge_g_hd_sv_rank": _pct100(hd_pctl),
            "edge_g_above_900": _pct100(g_900),
        }
    except httpx.HTTPError:
        return None


def fetch_nhl_edge_season(season: str = SEASON_ID, max_workers: int = 8) -> tuple[pl.DataFrame, pl.DataFrame]:
    season_dir = DATA_LAKE_DIR / season
    war_df = pl.read_parquet(season_dir / "war_valuations.parquet")

    skater_ids = war_df.filter(pl.col("pos") != "G")["player_id"].cast(pl.Int64).to_list()
    goalie_ids = war_df.filter(pl.col("pos") == "G")["player_id"].cast(pl.Int64).to_list()

    skater_rows: list[dict[str, Any]] = []
    goalie_rows: list[dict[str, Any]] = []

    with httpx.Client(timeout=15.0, follow_redirects=True, headers=HEADERS) as client:
        print(f"  [NHL EDGE] Interrogation de {len(skater_ids)} patineurs & {len(goalie_ids)} gardiens...")
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [pool.submit(_fetch_one_skater_edge, client, pid, season) for pid in skater_ids]
            for f in as_completed(futs):
                res = f.result()
                if res:
                    skater_rows.append(res)

            g_futs = [pool.submit(_fetch_one_goalie_edge, client, pid, season) for pid in goalie_ids]
            for f in as_completed(g_futs):
                res = f.result()
                if res:
                    goalie_rows.append(res)

    sk_df = pl.DataFrame(skater_rows) if skater_rows else pl.DataFrame({"player_id": pl.Series([], dtype=pl.Int64)})
    g_df = pl.DataFrame(goalie_rows) if goalie_rows else pl.DataFrame({"player_id": pl.Series([], dtype=pl.Int64)})

    sk_df.write_parquet(season_dir / "edge_skaters.parquet", compression="zstd")
    g_df.write_parquet(season_dir / "edge_goalies.parquet", compression="zstd")
    print(f"  [NHL EDGE] Sauvegardé : {sk_df.height} patineurs | {g_df.height} gardiens")
    return sk_df, g_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest MoneyPuck (3Y) & NHL EDGE optical tracking")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--history-only", action="store_true", help="Télécharger uniquement 2024–25 & 2025–26")
    parser.add_argument("--skip-edge", action="store_true", help="Ne pas ré-interroger l'API NHL EDGE")
    args = parser.parse_args()

    print(f"\n[External Sources Fusion — {args.season}]")
    if args.history_only:
        fetch_moneypuck_history()
    else:
        mp = fetch_moneypuck_season(season=args.season)
        fetch_moneypuck_history()
        if not args.skip_edge:
            fetch_nhl_edge_season(season=args.season)

        sk_mp = mp["skaters"]
        pen_cols = [c for c in sk_mp.columns if "penalt" in c.lower()]
        print(f"  [MoneyPuck] Colonnes pénalités détectées : {pen_cols}")