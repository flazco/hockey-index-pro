from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import numpy as np
import polars as pl
from scipy.ndimage import gaussian_filter

from engine.config import DATA_LAKE_DIR, NHL_TEAMS, SEASON_ID
from engine.schemas import EdgeMetric, TeamSpatialProfile

# Grille offensive NHL normalisée : X de la ligne bleue (25) au fond (100), Y de -42.5 à +42.5
X_MIN, X_MAX = 25.0, 100.0
Y_MIN, Y_MAX = -42.5, 42.5
GRID_STEP = 1.0  # Résolution 1 pied x 1 pied
KDE_SIGMA_FT = 4.5
CONTOUR_LEVELS = (-30, -18, -8, 8, 18, 30)  # Écart relatif (%) vs moyenne de la ligue


def _interp_edge(
    edge: int,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    v00: float,
    v10: float,
    v11: float,
    v01: float,
    level: float,
) -> tuple[float, float]:
    def _t(va: float, vb: float) -> float:
        diff = vb - va
        if abs(diff) < 1e-12:
            return 0.5
        return max(0.0, min(1.0, (level - va) / diff))

    if edge == 0:  # bas : BL -> BR
        return (x0 + _t(v00, v10) * (x1 - x0), y0)
    if edge == 1:  # droite : BR -> TR
        return (x1, y0 + _t(v10, v11) * (y1 - y0))
    if edge == 2:  # haut : TL -> TR
        return (x0 + _t(v01, v11) * (x1 - x0), y1)
    # edge == 3 : gauche : BL -> TL
    return (x0, y0 + _t(v00, v01) * (y1 - y0))


def _stitch_segments(segments: list[tuple[tuple[float, float], tuple[float, float]]]) -> list[list[list[float]]]:
    """Assemble des segments Marching Squares en polylignes continues pour un rendu SVG propre."""
    if not segments:
        return []

    def _key(pt: tuple[float, float]) -> tuple[int, int]:
        return (int(round(pt[0] * 100)), int(round(pt[1] * 100)))

    adj: dict[tuple[int, int], list[int]] = defaultdict(list)
    for idx, (p0, p1) in enumerate(segments):
        adj[_key(p0)].append(idx)
        adj[_key(p1)].append(idx)

    used = [False] * len(segments)
    paths: list[list[list[float]]] = []

    for start_idx in range(len(segments)):
        if used[start_idx]:
            continue
        used[start_idx] = True
        p0, p1 = segments[start_idx]
        chain = [p0, p1]

        # Extension vers l'avant
        while True:
            end_k = _key(chain[-1])
            nxt = next((s for s in adj[end_k] if not used[s]), None)
            if nxt is None:
                break
            used[nxt] = True
            a, b = segments[nxt]
            chain.append(b if _key(a) == end_k else a)

        # Extension vers l'arrière
        while True:
            start_k = _key(chain[0])
            nxt = next((s for s in adj[start_k] if not used[s]), None)
            if nxt is None:
                break
            used[nxt] = True
            a, b = segments[nxt]
            chain.insert(0, b if _key(a) == start_k else a)

        if len(chain) >= 3:
            paths.append([[round(pt[0], 1), round(pt[1], 1)] for pt in chain])

    return paths


def extract_iso_contours(
    grid: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    levels: tuple[int, ...] = CONTOUR_LEVELS,
) -> list[dict[str, Any]]:
    """Extrait les iso-contours vectoriels (Marching Squares) d'une surface KDE 2D."""
    ny, nx = grid.shape
    out: list[dict[str, Any]] = []

    for level in levels:
        lvl = float(level)
        segments: list[tuple[tuple[float, float], tuple[float, float]]] = []

        for j in range(ny - 1):
            y0, y1 = float(ys[j]), float(ys[j + 1])
            for i in range(nx - 1):
                v00 = float(grid[j, i])
                v10 = float(grid[j, i + 1])
                v11 = float(grid[j + 1, i + 1])
                v01 = float(grid[j + 1, i])

                code = (
                    (1 if v00 >= lvl else 0)
                    | (2 if v10 >= lvl else 0)
                    | (4 if v11 >= lvl else 0)
                    | (8 if v01 >= lvl else 0)
                )
                if code == 0 or code == 15:
                    continue

                x0, x1 = float(xs[i]), float(xs[i + 1])
                if code in (1, 14):
                    pairs = ((3, 0),)
                elif code in (2, 13):
                    pairs = ((0, 1),)
                elif code in (3, 12):
                    pairs = ((3, 1),)
                elif code in (4, 11):
                    pairs = ((1, 2),)
                elif code == 5:
                    center = 0.25 * (v00 + v10 + v11 + v01)
                    pairs = ((3, 2), (0, 1)) if center >= lvl else ((3, 0), (1, 2))
                elif code in (6, 9):
                    pairs = ((0, 2),)
                elif code in (7, 8):
                    pairs = ((3, 2),)
                else:  # code == 10
                    center = 0.25 * (v00 + v10 + v11 + v01)
                    pairs = ((0, 3), (2, 1)) if center >= lvl else ((0, 1), (2, 3))

                for e_a, e_b in pairs:
                    pa = _interp_edge(e_a, x0, x1, y0, y1, v00, v10, v11, v01, lvl)
                    pb = _interp_edge(e_b, x0, x1, y0, y1, v00, v10, v11, v01, lvl)
                    segments.append((pa, pb))

        paths = _stitch_segments(segments)
        if paths:
            out.append({"level": int(level), "paths": paths})

    return out


def compute_kde_surface(
    x_coords: np.ndarray,
    y_coords: np.ndarray,
    weights: np.ndarray,
    toi_hours: float,
    sigma_ft: float = KDE_SIGMA_FT,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Estime une densité spatiale continue (xG/60 par cellule) via lissage gaussien 2D."""
    x_edges = np.arange(X_MIN, X_MAX + GRID_STEP, GRID_STEP, dtype=np.float64)
    y_edges = np.arange(Y_MIN, Y_MAX + GRID_STEP, GRID_STEP, dtype=np.float64)
    xs = 0.5 * (x_edges[:-1] + x_edges[1:])
    ys = 0.5 * (y_edges[:-1] + y_edges[1:])

    if len(x_coords) == 0 or toi_hours <= 0:
        return np.zeros((len(ys), len(xs)), dtype=np.float64), xs, ys

    mask = (x_coords >= X_MIN) & (x_coords <= X_MAX) & (y_coords >= Y_MIN) & (y_coords <= Y_MAX)
    hist, _, _ = np.histogram2d(
        y_coords[mask],
        x_coords[mask],
        bins=[y_edges, x_edges],
        weights=weights[mask],
    )
    rate_grid = hist / toi_hours
    kde = gaussian_filter(rate_grid, sigma=sigma_ft / GRID_STEP, mode="constant", cval=0.0)
    return kde, xs, ys


def _rank_and_pct(values: dict[str, float], higher_is_better: bool = True) -> dict[str, tuple[int, int]]:
    """Calcule les rangs [1..N] et percentiles [1..99] sans égalité ambiguë."""
    ordered = sorted(values.items(), key=lambda kv: kv[1], reverse=higher_is_better)
    n = len(ordered)
    res: dict[str, tuple[int, int]] = {}
    for idx, (tm, _val) in enumerate(ordered):
        rank = idx + 1
        pct = int(round(99 - (idx / max(1, n - 1)) * 98)) if n > 1 else 50
        res[tm] = (rank, max(1, min(99, pct)))
    return res


def _classify_archetype(off_rank: int, def_rank: int) -> str:
    if off_rank <= 10 and def_rank <= 10:
        return "Two-Way Juggernaut"
    if off_rank <= 10 and def_rank >= 22:
        return "Run & Gun Offense"
    if off_rank <= 12:
        return "Offensive Driver"
    if def_rank <= 10 and off_rank >= 22:
        return "Lockdown Fortress"
    if def_rank <= 12:
        return "Defensive Structure"
    if off_rank >= 23 and def_rank >= 23:
        return "Rebuilding / Bottom"
    return "Balanced Mid-Pack"


def build_spatial_profiles(
    shots_xg_df: pl.DataFrame,
    stints_xg_df: pl.DataFrame,
    games_df: pl.DataFrame,
    edge_df: pl.DataFrame | None = None,
) -> tuple[list[TeamSpatialProfile], dict[str, Any]]:
    """Construit les profils KDE + iso-contours + indices spatiaux validés par Pydantic."""
    teams = sorted(NHL_TEAMS.keys())

    # Matchs joués et temps de jeu 5v5 exact par équipe
    gp_map: dict[str, int] = {t: 0 for t in teams}
    game_teams: dict[int, tuple[str, str]] = {}
    for g in games_df.select(["game_id", "home_team", "away_team"]).iter_rows():
        gid, h_tm, a_tm = int(g[0]), str(g[1]), str(g[2])
        game_teams[gid] = (h_tm, a_tm)
        if h_tm in gp_map:
            gp_map[h_tm] += 1
        if a_tm in gp_map:
            gp_map[a_tm] += 1

    toi_sec: dict[str, float] = {t: 0.0 for t in teams}
    xgf_tot: dict[str, float] = {t: 0.0 for t in teams}
    xga_tot: dict[str, float] = {t: 0.0 for t in teams}

    for r in (
        stints_xg_df.filter(pl.col("is_5v5") & (pl.col("duration_sec") > 0))
        .select(["home_team", "away_team", "duration_sec", "home_xgf", "away_xgf"])
        .iter_rows()
    ):
        h_tm, a_tm, dur, hxg, axg = str(r[0]), str(r[1]), float(r[2]), float(r[3]), float(r[4])
        if h_tm in toi_sec:
            toi_sec[h_tm] += dur
            xgf_tot[h_tm] += hxg
            xga_tot[h_tm] += axg
        if a_tm in toi_sec:
            toi_sec[a_tm] += dur
            xgf_tot[a_tm] += axg
            xga_tot[a_tm] += hxg

    # Tirs 5v5 séparés par équipe attaquante et équipe défendante
    shots_5v5 = shots_xg_df.filter(pl.col("xg_bucket") == "5v5")
    off_x: dict[str, list[float]] = {t: [] for t in teams}
    off_y: dict[str, list[float]] = {t: [] for t in teams}
    off_w: dict[str, list[float]] = {t: [] for t in teams}
    def_x: dict[str, list[float]] = {t: [] for t in teams}
    def_y: dict[str, list[float]] = {t: [] for t in teams}
    def_w: dict[str, list[float]] = {t: [] for t in teams}
    oz_for: dict[str, int] = {t: 0 for t in teams}
    oz_against: dict[str, int] = {t: 0 for t in teams}

    for r in shots_5v5.select(["game_id", "event_team", "is_home_event", "x_norm", "y_norm", "xg_flurry"]).iter_rows():
        gid, att, is_home, xn, yn, xgf = int(r[0]), str(r[1]), bool(r[2]), float(r[3]), float(r[4]), float(r[5])
        pair = game_teams.get(gid)
        if not pair:
            continue
        def_tm = pair[1] if is_home else pair[0]
        if att in off_x:
            off_x[att].append(xn)
            off_y[att].append(yn)
            off_w[att].append(xgf)
            if xn >= 25.0:
                oz_for[att] += 1
        if def_tm in def_x:
            def_x[def_tm].append(xn)
            def_y[def_tm].append(yn)
            def_w[def_tm].append(xgf)
            if xn >= 25.0:
                oz_against[def_tm] += 1

    # Surfaces KDE brutes + moyenne de la ligue
    off_grids: dict[str, np.ndarray] = {}
    def_grids: dict[str, np.ndarray] = {}
    xs = ys = np.array([])
    active_teams = [t for t in teams if toi_sec[t] > 0]

    for t in teams:
        hrs = toi_sec[t] / 3600.0
        g_off, xs, ys = compute_kde_surface(
            np.asarray(off_x[t], dtype=np.float64),
            np.asarray(off_y[t], dtype=np.float64),
            np.asarray(off_w[t], dtype=np.float64),
            hrs,
        )
        g_def, _, _ = compute_kde_surface(
            np.asarray(def_x[t], dtype=np.float64),
            np.asarray(def_y[t], dtype=np.float64),
            np.asarray(def_w[t], dtype=np.float64),
            hrs,
        )
        off_grids[t] = g_off
        def_grids[t] = g_def

    if active_teams:
        league_off = np.mean([off_grids[t] for t in active_teams], axis=0)
        league_def = np.mean([def_grids[t] for t in active_teams], axis=0)
    else:
        league_off = np.zeros_like(off_grids[teams[0]])
        league_def = np.zeros_like(def_grids[teams[0]])

    # Plancher anti-bruit pour les coins de patinoire (25 % du pic de l'enclave)
    off_floor = max(1e-6, 0.25 * float(np.max(league_off)))
    def_floor = max(1e-6, 0.25 * float(np.max(league_def)))

    # Indices 5v5 (100 = moyenne de la ligue ; >100 = meilleur en attaque ET meilleur en défense)
    xgf_60 = {t: (xgf_tot[t] / (toi_sec[t] / 3600.0)) if toi_sec[t] > 0 else 2.5 for t in teams}
    xga_60 = {t: (xga_tot[t] / (toi_sec[t] / 3600.0)) if toi_sec[t] > 0 else 2.5 for t in teams}
    lg_xgf = float(np.mean([xgf_60[t] for t in active_teams])) if active_teams else 2.5
    lg_xga = float(np.mean([xga_60[t] for t in active_teams])) if active_teams else 2.5

    off_idx_map = {t: round(100.0 * xgf_60[t] / max(1e-6, lg_xgf), 1) for t in teams}
    def_idx_map = {t: round(100.0 * lg_xga / max(1e-6, xga_60[t]), 1) for t in teams}
    net_diff_map = {t: xgf_60[t] - xga_60[t] for t in teams}

    off_ranks = _rank_and_pct(off_idx_map, higher_is_better=True)
    def_ranks = _rank_and_pct(def_idx_map, higher_is_better=True)
    net_ranks = _rank_and_pct(net_diff_map, higher_is_better=True)

    # Profils NHL EDGE (fichier edge_teams.parquet si présent, sinon proxy OZ% réel depuis PBP + neutre)
    edge_lookup: dict[str, dict[str, float]] = {}
    if edge_df is not None and edge_df.height > 0:
        for row in edge_df.iter_rows(named=True):
            edge_lookup[str(row["team"])] = row

    oz_share_map = {
        t: round(
            float(edge_lookup[t]["oz_pct"])
            if t in edge_lookup and edge_lookup[t].get("oz_pct") is not None
            else (100.0 * oz_for[t] / max(1, oz_for[t] + oz_against[t])),
            1,
        )
        for t in teams
    }
    max_mph_map = {t: round(float(edge_lookup.get(t, {}).get("max_mph", 23.0)), 2) for t in teams}
    bursts_map = {t: round(float(edge_lookup.get(t, {}).get("bursts_20", 150.0)), 1) for t in teams}
    shot_mph_map = {t: round(float(edge_lookup.get(t, {}).get("shot_mph", 95.0)), 2) for t in teams}

    oz_rp = _rank_and_pct(oz_share_map, higher_is_better=True)
    mph_rp = _rank_and_pct(max_mph_map, higher_is_better=True)
    burst_rp = _rank_and_pct(bursts_map, higher_is_better=True)
    shot_rp = _rank_and_pct(shot_mph_map, higher_is_better=True)

    profiles: list[TeamSpatialProfile] = []
    for t in teams:
        off_rel = 100.0 * (off_grids[t] - league_off) / np.maximum(league_off, off_floor)
        def_rel = 100.0 * (def_grids[t] - league_def) / np.maximum(league_def, def_floor)

        o_rk = off_ranks[t][0]
        d_rk = def_ranks[t][0]
        n_rk = net_ranks[t][0]

        prof = TeamSpatialProfile(
            team=t,
            gp=gp_map[t],
            off_index=off_idx_map[t],
            off_rank=o_rk,
            def_index=def_idx_map[t],
            def_rank=d_rk,
            net_rank=n_rk,
            archetype=_classify_archetype(o_rk, d_rk),
            edge_max_mph=EdgeMetric(value=max_mph_map[t], rank=mph_rp[t][0], pct=mph_rp[t][1]),
            edge_bursts_20=EdgeMetric(value=bursts_map[t], rank=burst_rp[t][0], pct=burst_rp[t][1]),
            edge_shot_mph=EdgeMetric(value=shot_mph_map[t], rank=shot_rp[t][0], pct=shot_rp[t][1]),
            edge_oz_pct=EdgeMetric(
                value=max(20.0, min(70.0, oz_share_map[t])),
                rank=oz_rp[t][0],
                pct=oz_rp[t][1],
            ),
            off_contours=extract_iso_contours(off_rel, xs, ys),
            def_contours=extract_iso_contours(def_rel, xs, ys),
        )
        profiles.append(prof)

    profiles.sort(key=lambda p: p.net_rank)
    summary = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "teams": len(profiles),
        "league_5v5_xgf_60": round(lg_xgf, 3),
        "grid_shape": [int(len(ys)), int(len(xs))],
        "kde_sigma_ft": KDE_SIGMA_FT,
        "avg_off_contour_levels": round(float(np.mean([len(p.off_contours) for p in profiles])), 2),
        "avg_def_contour_levels": round(float(np.mean([len(p.def_contours) for p in profiles])), 2),
    }
    return profiles, summary


def run_heatmaps_pipeline(season: str = SEASON_ID) -> tuple[list[TeamSpatialProfile], dict[str, Any]]:
    """Exécute la génération KDE + iso-contours pour les 32 équipes et valide via Pydantic."""
    season_dir = DATA_LAKE_DIR / season
    shots_df = pl.read_parquet(season_dir / "shots_xg.parquet")
    stints_df = pl.read_parquet(season_dir / "stints_xg.parquet")
    games_df = pl.read_parquet(season_dir / "games.parquet")

    edge_path = season_dir / "edge_teams.parquet"
    edge_df = pl.read_parquet(edge_path) if edge_path.exists() else None

    profiles, summary = build_spatial_profiles(shots_df, stints_df, games_df, edge_df=edge_df)

    payload = {
        "season": season,
        "summary": summary,
        "teams": [p.model_dump() for p in profiles],
    }
    (season_dir / "spatial_profiles.json").write_text(json.dumps(payload), encoding="utf-8")
    return profiles, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build 5v5 KDE Heatmaps & Iso-Contours for all 32 NHL teams")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    args = parser.parse_args()

    profiles, info = run_heatmaps_pipeline(season=args.season)
    print(
        f"\n[KDE Heatmaps — {args.season}] {info['teams']} équipes validées Pydantic | "
        f"Base 5v5={info['league_5v5_xgf_60']} xG/60 | Grille={info['grid_shape'][0]}x{info['grid_shape'][1]} "
        f"(sigma={info['kde_sigma_ft']}ft)"
    )
    print("\n  Top 8 Spatial Net Rank (5v5 KDE + xG/60) :")
    for p in profiles[:8]:
        n_paths = sum(len(c["paths"]) for c in p.off_contours)
        print(
            f"   #{p.net_rank:2d} {p.team} ({p.gp:2d} GP) | Off {p.off_index:5.1f} (#{p.off_rank:2d}) | "
            f"Def {p.def_index:5.1f} (#{p.def_rank:2d}) | {p.archetype:20s} | {n_paths} chemins SVG Off"
        )