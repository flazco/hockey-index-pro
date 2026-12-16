from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polars as pl

from engine.config import DATA_LAKE_DIR, PUBLIC_DATA_DIR, SEASON_ID, SEASON_LABEL
from engine.ingest.pbp_shifts import ingest_season
from engine.ingest.stints import build_season_stints
from engine.models.heatmaps import run_heatmaps_pipeline
from engine.models.rapm import run_rapm_pipeline
from engine.models.simulator import run_simulator_pipeline
from engine.models.war import run_war_pipeline
from engine.models.xg import run_xg_pipeline
from engine.models.player_cards import build_player_cards_artifact


def build_recent_games_artifact(season: str, n_games: int = 16) -> dict[str, Any]:
    """
    Extrait les derniers matchs terminés avec leurs tirs Fenwick (coordonnées normalisées + xG)
    pour alimenter directement le module Post-Game (Shot Map & Game Flow).
    """
    season_dir = DATA_LAKE_DIR / season
    games_df = pl.read_parquet(season_dir / "games.parquet").sort(["game_date", "game_id"], descending=True)
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    rosters_df = pl.read_parquet(season_dir / "rosters.parquet")

    recent = games_df.head(n_games)
    gids = recent["game_id"].to_list()

    name_map = {
        int(r[0]): str(r[1])
        for r in rosters_df.filter(pl.col("game_id").is_in(gids))
        .select(["player_id", "name"])
        .unique(subset=["player_id"])
        .iter_rows()
    }

    sub_shots = shots_df.filter(pl.col("game_id").is_in(gids)).sort(["game_id", "period", "period_sec", "event_id"])
    shots_by_gid: dict[int, list[dict[str, Any]]] = {int(g): [] for g in gids}

    for r in sub_shots.iter_rows(named=True):
        gid = int(r["game_id"])
        sid = r.get("shooter_id")
        shots_by_gid[gid].append(
            {
                "sec": int(r["game_sec"]),
                "per": int(r["period"]),
                "team": str(r["event_team"]),
                "is_home": bool(r["is_home_event"]),
                "is_goal": bool(r["is_goal"]),
                "sog": r["type_key"] in ("goal", "shot-on-goal"),
                "state": str(r["xg_bucket"]),
                "shot_type": str(r.get("shot_type") or ""),
                "x": round(float(r["x_norm"]), 1),
                "y": round(float(r["y_norm"]), 1),
                "xg": round(float(r["xg_flurry"]), 4),
                "shooter": name_map.get(int(sid), "") if sid is not None else "",
            }
        )

    out_games: list[dict[str, Any]] = []
    for g in recent.iter_rows(named=True):
        gid = int(g["game_id"])
        g_shots = shots_by_gid.get(gid, [])
        h_xg = round(sum(s["xg"] for s in g_shots if s["is_home"]), 2)
        a_xg = round(sum(s["xg"] for s in g_shots if not s["is_home"]), 2)
        h_xg5 = round(sum(s["xg"] for s in g_shots if s["is_home"] and s["state"] == "5v5"), 2)
        a_xg5 = round(sum(s["xg"] for s in g_shots if not s["is_home"] and s["state"] == "5v5"), 2)
        h_sog = sum(1 for s in g_shots if s["is_home"] and s["sog"])
        a_sog = sum(1 for s in g_shots if not s["is_home"] and s["sog"])

        out_games.append(
            {
                "game_id": gid,
                "game_date": str(g["game_date"]),
                "away_team": str(g["away_team"]),
                "home_team": str(g["home_team"]),
                "away_score": int(g["away_score"]),
                "home_score": int(g["home_score"]),
                "period_type": str(g["period_type"]),
                "away_xg": a_xg,
                "home_xg": h_xg,
                "away_xg_5v5": a_xg5,
                "home_xg_5v5": h_xg5,
                "away_sog": a_sog,
                "home_sog": h_sog,
                "shots": g_shots,
            }
        )

    return {
        "season": season,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "games": out_games,
    }


def publish_public_artifacts(season: str = SEASON_ID, out_dir: Path = PUBLIC_DATA_DIR) -> dict[str, Any]:
    """Copie et consolide les artefacts validés vers web/public/data/ pour le front React/TS."""
    season_dir = DATA_LAKE_DIR / season
    out_dir.mkdir(parents=True, exist_ok=True)

    required_files = [
        "playoffs.json",
        "slate.json",
        "calibration.json",
        "spatial_profiles.json",
        "war_board.json",
        "player_cards.json",
    ]
    copied: dict[str, int] = {}
    for fname in required_files:
        src = season_dir / fname
        if not src.exists():
            raise FileNotFoundError(f"Artefact manquant dans le Data Lake : {src}")
        dst = out_dir / fname
        shutil.copy2(src, dst)
        copied[fname] = dst.stat().st_size

    recent_payload = build_recent_games_artifact(season=season, n_games=16)
    recent_dst = out_dir / "recent_games.json"
    recent_dst.write_text(json.dumps(recent_payload), encoding="utf-8")
    copied["recent_games.json"] = recent_dst.stat().st_size

    cal = json.loads((out_dir / "calibration.json").read_text(encoding="utf-8"))
    manifest = {
        "version": "1.0.0-pro",
        "season": season,
        "season_label": SEASON_LABEL,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "calibration": cal,
        "artifacts_bytes": copied,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def run_all(
    season: str = SEASON_ID,
    with_ingest: bool = False,
    refresh_schedule: bool = False,
    retrain_models: bool = True,
) -> dict[str, Any]:
    if with_ingest:
        print("1/6 — Ingestion incrémentale NHL...")
        ingest_season(season=season)
        build_season_stints(season=season)

    if retrain_models:
        print("2/6 — Modèle xG v2 (LightGBM multi-états + flurry)...")
        run_xg_pipeline(target_season=season)
        print("3/6 — Modèle 5v5 Sparse Ridge RAPM (GroupKFold CV)...")
        run_rapm_pipeline(target_season=season)
        print("4/6 — Heatmaps KDE & Iso-contours...")
        run_heatmaps_pipeline(season=season)
        print("5/6 — Modèle WAR/84 & Valorisation Marchande...")
        run_war_pipeline(season=season)
        build_player_cards_artifact(season=season)
        print("6/6 — Simulateur Monte Carlo (10 000 sims) & Ledger...")
        run_simulator_pipeline(season=season, refresh_schedule=refresh_schedule)

    manifest = publish_public_artifacts(season=season)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build & publish all V1 PRO artifacts to web/public/data/")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--ingest", action="store_true", help="Récupérer d'abord les nouveaux matchs NHL")
    parser.add_argument("--refresh-schedule", action="store_true", help="Actualiser le calendrier restant")
    parser.add_argument("--publish-only", action="store_true", help="Publier directement depuis le Data Lake")
    args = parser.parse_args()

    res = run_all(
        season=args.season,
        with_ingest=args.ingest,
        refresh_schedule=args.refresh_schedule,
        retrain_models=not args.publish_only,
    )
    total_kb = round(sum(res["artifacts_bytes"].values()) / 1024.0, 1)
    print(f"\n[Publication OK -> web/public/data/] {len(res['artifacts_bytes'])} artefacts ({total_kb} Ko total)")
    for k, sz in res["artifacts_bytes"].items():
        print(f"  - {k:22s} : {sz / 1024.0:6.1f} Ko")