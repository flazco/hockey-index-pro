"""Orchestrateur V3.4 : DAG multi-saisons (xG V3.2, RAPM 5v5/PP/PK, Spatial 6-Zone, WAR, Cards V2, Track Record & QA Gate)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any

import polars as pl

from engine.config import DATA_LAKE_DIR, PUBLIC_DATA_DIR, SEASON_ID, SEASON_LABEL
from engine.game_summary import export_game_summaries
from engine.vault_1924 import export_vault_1924
from hockey_index.config.seasons import season_full_label, season_window
from engine.ingest.contracts import fetch_nhl_contracts
from engine.ingest.pbp_shifts import ingest_season
from engine.ingest.stints import build_season_stints
from engine.models.heatmaps import run_heatmaps_pipeline
from engine.models.player_cards import build_player_cards_artifact
from engine.models.rapm import run_rapm_pipeline
from engine.models.rapm_special_teams import run_special_teams_rapm_pipeline
from engine.models.simulator import run_simulator_pipeline
from engine.models.spatial_isolated import run_spatial_isolated_pipeline
from engine.models.war import run_war_pipeline
from engine.models.xg import run_xg_pipeline
from hockey_index.engine.builder import build_v2_artifact
from hockey_index.qa.backtest_v3 import run_benchmark
from hockey_index.qa.calibrate_v34 import build_track_record

DEFAULT_HISTORY_SEASONS: tuple[str, ...] = tuple(season_window(SEASON_ID, years=3)[:-1])


def resolve_training_seasons(
    target_season: str,
    history_seasons: list[str] | None = None,
    require_multi_season: bool = False,
    data_lake_dir: Path = DATA_LAKE_DIR,
) -> list[str]:
    """Détermine la fenêtre de saisons disponibles et verrouille le mode multi-saisons en CI."""
    hist = list(DEFAULT_HISTORY_SEASONS) if history_seasons is None else list(history_seasons)
    available: list[str] = []
    missing_hist: list[str] = []

    for s in hist:
        if s == target_season:
            continue
        s_dir = data_lake_dir / s
        if (s_dir / "events.parquet").exists() and (s_dir / "stints.parquet").exists():
            available.append(s)
        else:
            missing_hist.append(s)

    if require_multi_season and missing_hist:
        raise FileNotFoundError(
            f"Mode multi-saisons requis mais saisons historiques absentes du Data Lake : {missing_hist}. "
            "Restaurez d'abord l'archive history_2024_2026.tar.gz."
        )

    return sorted(set(available + [target_season]))


def validate_v34_gates(
    benchmark_report: dict[str, Any],
    require_multi_season: bool = True,
) -> list[str]:
    """Garde-fou scientifique bloquant avant publication (détecte régressions ET fuites de données)."""
    errors: list[str] = []

    xg = benchmark_report.get("xg", {})
    if xg.get("status") == "missing":
        errors.append("xG audit manquant")
    else:
        auc = float(xg.get("auc_flurry") or 0.0)
        ll = float(xg.get("log_loss_flurry") or 1.0)
        cal = float(xg.get("cal_ratio") or 0.0)
        if auc < 0.755:
            errors.append(f"xG AUC trop faible ({auc:.4f} < 0.7550)")
        if auc > 0.820:
            errors.append(f"Alerte fuite de données xG : AUC anormalement élevée ({auc:.4f} > 0.8200)")
        if ll > 0.235:
            errors.append(f"xG LogLoss dégradée ({ll:.5f} > 0.23500)")
        if not (0.93 <= cal <= 1.08):
            errors.append(f"xG calibration hors bornes (ratio={cal:.3f}, attendu [0.93, 1.08])")

    rapm = benchmark_report.get("rapm", {})
    net_se = float(rapm.get("xg_net", {}).get("median_se") or 1.0)
    max_se = 0.165 if require_multi_season else 0.220
    if net_se > max_se:
        errors.append(f"RAPM 5v5 Med SE (Net) trop élevée ({net_se:.4f} > {max_se:.3f})")

    ct = benchmark_report.get("contracts", {})
    qual_pct = float(ct.get("qualified_pct") or 0.0)
    leaks = int(ct.get("future_start_leaks") or 0)
    if qual_pct < 95.0:
        errors.append(f"Couverture contrats qualifiés sous le seuil ({qual_pct:.1f}% < 95.0%)")
    if leaks > 0:
        errors.append(f"Fuites de contrats futurs détectées ({leaks} > 0)")

    return errors


def _refresh_external_sources(season: str) -> dict[str, str]:
    """Actualise les 5 sources externes (Contrats, Bio/Meta, MoneyPuck, NHL EDGE, NST) avec repli s?curis? sur cache."""
    status: dict[str, str] = {}

    tasks = []
    try:
        from engine.ingest.player_meta import fetch_season_player_meta
        tasks.append(("player_meta", lambda: f"ok ({fetch_season_player_meta(season=season).height} joueurs)"))
    except Exception as exc:
        status["player_meta"] = f"import_warning ({exc})"

    tasks.append(("contracts", lambda: f"ok ({fetch_nhl_contracts(season=season).height} actifs)"))

    try:
        from engine.ingest.external_sources import fetch_moneypuck_season, fetch_nhl_edge_season
        tasks.append(("moneypuck", lambda: f"ok ({len(fetch_moneypuck_season(season=season))} tables)"))
        tasks.append(("nhl_edge", lambda: "ok (sk={0}, g={1})".format(*[d.height for d in fetch_nhl_edge_season(season=season, max_workers=8)])))
    except Exception as exc:
        status["external_sources"] = f"import_warning ({exc})"

    try:
        from engine.ingest.nst_client import fetch_nst_v6
        tasks.append(("nst_v6", lambda: "ok (sk={0}, g={1})".format(*[d.height for d in fetch_nst_v6(season=season)])))
    except Exception as exc:
        status["nst_v6"] = f"import_warning ({exc})"

    for name, runner in tasks:
        try:
            status[name] = runner()
        except Exception as exc:
            status[name] = f"warning_kept_cache ({exc})"

    return status

def build_recent_games_artifact(season: str, n_games: int = 16) -> dict[str, Any]:
    """Extrait les derniers matchs terminés avec leurs tirs Fenwick (coordonnées + xG) pour le module Post-Game."""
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



def build_team_games_artifact(season: str, team_code: str = "BOS") -> dict[str, Any]:
    """Extrait tous les matchs termines d'une equipe (par defaut BOS) pour une saison avec tirs xG."""
    season_dir = DATA_LAKE_DIR / season
    games_df = pl.read_parquet(season_dir / "games.parquet").filter(
        (pl.col("home_team") == team_code) | (pl.col("away_team") == team_code)
    ).sort(["game_date", "game_id"], descending=True)
    if "away_score" in games_df.columns and "home_score" in games_df.columns:
        games_df = games_df.filter(pl.col("away_score").is_not_null() & pl.col("home_score").is_not_null())
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    rosters_df = pl.read_parquet(season_dir / "rosters.parquet")
    gids = games_df["game_id"].to_list()
    name_map = {
        int(r[0]): str(r[1])
        for r in rosters_df.filter(pl.col("game_id").is_in(gids))
        .select(["player_id", "name"]).unique(subset=["player_id"]).iter_rows()
    }
    sub_shots = shots_df.filter(pl.col("game_id").is_in(gids)).sort(["game_id", "period", "period_sec", "event_id"])
    shots_by_gid: dict[int, list[dict[str, Any]]] = {int(g): [] for g in gids}
    for r in sub_shots.iter_rows(named=True):
        gid = int(r["game_id"])
        sid = r.get("shooter_id")
        shots_by_gid[gid].append({
            "sec": int(r["game_sec"]), "per": int(r["period"]), "team": str(r["event_team"]),
            "is_home": bool(r["is_home_event"]), "is_goal": bool(r["is_goal"]),
            "sog": r["type_key"] in ("goal", "shot-on-goal"), "state": str(r["xg_bucket"]),
            "shot_type": str(r.get("shot_type") or ""), "x": round(float(r["x_norm"]), 1),
            "y": round(float(r["y_norm"]), 1), "xg": round(float(r["xg_flurry"]), 4),
            "shooter": name_map.get(int(sid), "") if sid is not None else "",
        })
    out_games: list[dict[str, Any]] = []
    for g in games_df.iter_rows(named=True):
        gid = int(g["game_id"])
        gs = shots_by_gid.get(gid, [])
        out_games.append({
            "game_id": gid, "game_date": str(g["game_date"]),
            "away_team": str(g["away_team"]), "home_team": str(g["home_team"]),
            "away_score": int(g["away_score"]), "home_score": int(g["home_score"]),
            "period_type": str(g["period_type"]),
            "away_xg": round(sum(s["xg"] for s in gs if not s["is_home"]), 2),
            "home_xg": round(sum(s["xg"] for s in gs if s["is_home"]), 2),
            "away_xg_5v5": round(sum(s["xg"] for s in gs if not s["is_home"] and s["state"] == "5v5"), 2),
            "home_xg_5v5": round(sum(s["xg"] for s in gs if s["is_home"] and s["state"] == "5v5"), 2),
            "away_sog": sum(1 for s in gs if not s["is_home"] and s["sog"]),
            "home_sog": sum(1 for s in gs if s["is_home"] and s["sog"]),
            "shots": gs,
        })
    return {"season": season, "team": team_code, "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "games": out_games}


def publish_public_artifacts(season: str = SEASON_ID, out_dir: Path = PUBLIC_DATA_DIR) -> dict[str, Any]:
    """Publie atomiquement les artefacts validés (V1 + V3.4) vers web/public/data/."""
    season_dir = DATA_LAKE_DIR / season
    out_dir.mkdir(parents=True, exist_ok=True)

    required_files = [
        "playoffs.json",
        "slate.json",
        "calibration.json",
        "spatial_profiles.json",
        "war_board.json",
        "player_cards.json",
        "player_cards_v2.json",
        "track_record_v3.json",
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
    export_game_summaries(season, [int(x["game_id"]) for x in recent_payload["games"]])

    available_seasons: list[dict[str, Any]] = []
    lake_seasons = sorted(
        [d.name for d in DATA_LAKE_DIR.iterdir() if d.is_dir() and len(d.name) == 8 and d.name.isdigit() and (d / "games.parquet").exists() and (d / "shots_xg.parquet").exists()],
        reverse=True,
    )
    for sid in lake_seasons:
        bos_payload = build_team_games_artifact(season=sid, team_code="BOS")
        bos_fname = f"bruins_games_{sid}.json"
        bos_dst = out_dir / bos_fname
        bos_dst.write_text(json.dumps(bos_payload, separators=(",", ":")), encoding="utf-8")
        copied[bos_fname] = bos_dst.stat().st_size
        export_game_summaries(sid, [int(x["game_id"]) for x in bos_payload["games"]])
        available_seasons.append({
            "id": sid,
            "label": season_full_label(sid),
            "is_current": sid == season,
            "bruins_games": len(bos_payload["games"]),
        })

    vault_dst = export_vault_1924(season=season, out_path=out_dir / "vault_1924.json")
    if vault_dst and vault_dst.exists():
        copied["vault_1924.json"] = vault_dst.stat().st_size

    cal = json.loads((out_dir / "calibration.json").read_text(encoding="utf-8"))
    track = json.loads((out_dir / "track_record_v3.json").read_text(encoding="utf-8"))
    manifest = {
        "version": "3.4.0-pro",
        "season": season,
        "season_label": season_full_label(season),
        "available_seasons": available_seasons,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "calibration": cal,
        "v34_summary": {
            "xg_oot_auc": track.get("xg_sequential_v32", {}).get("oot_2627_auc"),
            "rapm_5v5_med_se_net": track.get("rapm_5v5_3y", {}).get("median_se_net"),
            "st_rapm_r2_oos_pct": track.get("rapm_special_teams_3y", {}).get("r2_oos_xg_pct"),
            "contracts_qualified_pct": track.get("contracts_integrity", {}).get("qualified_pct"),
        },
        "artifacts_bytes": copied,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def run_all(
    season: str = SEASON_ID,
    with_ingest: bool = False,
    refresh_schedule: bool = False,
    refresh_external: bool = False,
    retrain_models: bool = True,
    history_seasons: list[str] | None = None,
    require_multi_season: bool = False,
    retrain_all_xg: bool = False,
) -> dict[str, Any]:
    train_seasons = resolve_training_seasons(
        target_season=season,
        history_seasons=history_seasons,
        require_multi_season=require_multi_season,
    )
    print(f"[Pipeline V3.4 · {season}] Fenêtre d'entraînement : {train_seasons}")

    if with_ingest:
        print("1/10 — Ingestion incrémentale NHL (PBP + Shifts + Stints)...")
        ingest_season(season=season)
        build_season_stints(season=season)

    if refresh_external:
        print("2/10 — Actualisation sources externes (Contrats + hooks optionnels)...")
        ext_st = _refresh_external_sources(season=season)
        print("       Statut externe ->", ext_st)

    if retrain_models:
        need_hist_xg = retrain_all_xg or any(
            not (DATA_LAKE_DIR / s / "stints_xg.parquet").exists() for s in train_seasons
        )
        print(f"3/10 — Modèle xG V3.2 séquentiel ({len(train_seasons)} saisons, write_all={need_hist_xg})...")
        run_xg_pipeline(target_season=season, train_seasons=train_seasons, write_all_seasons=need_hist_xg)

        print(f"4/10 — RAPM 5v5 Sparse Ridge ({len(train_seasons)} saisons pondérées)...")
        run_rapm_pipeline(target_season=season, seasons=train_seasons)

        print(f"5/10 — RAPM Unités Spéciales PP/PK ({len(train_seasons)} saisons)...")
        run_special_teams_rapm_pipeline(target_season=season, seasons=train_seasons)

        print(f"6/10 — Isolation Spatiale 6 Zones 5v5 ({len(train_seasons)} saisons)...")
        run_spatial_isolated_pipeline(target_season=season, seasons=train_seasons)

        print("7/10 — Heatmaps KDE & Iso-contours...")
        run_heatmaps_pipeline(season=season)

        print("8/10 — Modèle WAR/84 V3.4 (PP/PK isolé + Shrinkage Gardiens) & Cartes V1/V2...")
        run_war_pipeline(season=season)
        build_player_cards_artifact(season=season)
        build_v2_artifact(season=season, publish_web=False)

        print("9/10 — Simulateur Monte Carlo (10 000 sims) & Ledger...")
        run_simulator_pipeline(season=season, refresh_schedule=refresh_schedule)

        print("10/10 — Audit Scientifique V3.4 (Quality Gate bloquant) & Track Record...")
        bench = run_benchmark(season=season, label="v34_final")
        gate_errors = validate_v34_gates(bench, require_multi_season=len(train_seasons) >= 2)
        if gate_errors:
            raise RuntimeError("Publication bloquée par le Quality Gate V3.4 :\n - " + "\n - ".join(gate_errors))
        build_track_record(season=season, publish_web=False)

    manifest = publish_public_artifacts(season=season)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build, audit & publish Hockey Index Pro V3.4 artifacts")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--history-seasons", nargs="*", default=None, help="Saisons historiques (défaut: 20242025 20252026)")
    parser.add_argument("--ingest", action="store_true", help="Récupérer d'abord les nouveaux matchs NHL")
    parser.add_argument("--refresh-schedule", action="store_true", help="Actualiser le calendrier restant")
    parser.add_argument("--refresh-external", action="store_true", help="Actualiser les contrats & sources externes")
    parser.add_argument("--require-multi-season", action="store_true", help="Échoue si 20242025/20252026 sont absentes")
    parser.add_argument("--retrain-all-xg", action="store_true", help="Force la réécriture shots_xg/stints_xg sur les 3 saisons")
    parser.add_argument("--publish-only", action="store_true", help="Publier directement depuis le Data Lake")
    args = parser.parse_args()

    res = run_all(
        season=args.season,
        with_ingest=args.ingest,
        refresh_schedule=args.refresh_schedule,
        refresh_external=args.refresh_external,
        retrain_models=not args.publish_only,
        history_seasons=args.history_seasons,
        require_multi_season=args.require_multi_season,
        retrain_all_xg=args.retrain_all_xg,
    )
    total_kb = round(sum(res["artifacts_bytes"].values()) / 1024.0, 1)
    print(f"\n[Publication V3.4 OK -> web/public/data/] {len(res['artifacts_bytes'])} artefacts ({total_kb} Ko total)")
    for k, sz in res["artifacts_bytes"].items():
        print(f"  - {k:24s} : {sz / 1024.0:7.1f} Ko")