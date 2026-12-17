"""Harnais de benchmark scientifique V3 — mesure et archive les métriques out-of-sample (xG, RAPM, WAR, Équipe, Contrats)."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from hockey_index.config.constants import DATA_LAKE_DIR, SEASON_ID


def _roc_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """ROC-AUC exact (statistique Mann-Whitney U avec gestion des ex aequo)."""
    y = y_true.astype(np.float64)
    p = y_prob.astype(np.float64)
    n_pos = float(np.sum(y == 1.0))
    n_neg = float(np.sum(y == 0.0))
    if n_pos == 0.0 or n_neg == 0.0:
        return 0.5
    order = np.argsort(p)
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(1, len(p) + 1, dtype=np.float64)
    sp = p[order]
    i, n = 0, len(sp)
    while i < n:
        j = i + 1
        while j < n and sp[j] == sp[i]:
            j += 1
        if j - i > 1:
            ranks[order[i:j]] = 0.5 * (i + 1 + j)
        i = j
    return float((np.sum(ranks[y == 1.0]) - n_pos * (n_pos + 1.0) / 2.0) / (n_pos * n_neg))


def _log_loss(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    eps = 1e-6
    p = np.clip(y_prob.astype(np.float64), eps, 1.0 - eps)
    y = y_true.astype(np.float64)
    return float(-np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))


def _brier(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    return float(np.mean((y_true.astype(np.float64) - y_prob.astype(np.float64)) ** 2))


def _calibration_slope(y_true: np.ndarray, y_prob: np.ndarray) -> tuple[float, float]:
    """Pente et ratio de calibration globale (sum(y) / sum(p)) sur 10 déciles."""
    y = y_true.astype(np.float64)
    p = y_prob.astype(np.float64)
    ratio = float(np.sum(y) / max(1e-6, np.sum(p)))
    qs = np.quantile(p, np.linspace(0.0, 1.0, 11))
    bx, by = [], []
    for k in range(10):
        lo, hi = qs[k], qs[k + 1]
        mask = (p >= lo) & (p <= hi if k == 9 else p < hi)
        if np.sum(mask) >= 20:
            bx.append(float(np.mean(p[mask])))
            by.append(float(np.mean(y[mask])))
    if len(bx) < 3:
        return 1.0, ratio
    slope = float(np.polyfit(np.array(bx), np.array(by), 1)[0])
    return slope, ratio


def _pearson(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 5:
        return 0.0
    a, b = np.array(xs, dtype=np.float64), np.array(ys, dtype=np.float64)
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def _classify_zone_vec(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    ay = np.abs(y)
    out = np.full(len(x), "point", dtype=object)
    out[(x >= 54.0) & (ay > 16.0)] = "flanks"
    out[(x >= 54.0) & (ay <= 16.0)] = "high_slot"
    out[(x >= 69.0) & (ay <= 15.0)] = "inner_slot"
    out[(x >= 80.0) & (ay <= 11.0)] = "crease"
    return out


def audit_xg(season_dir: Path) -> dict[str, Any]:
    path = season_dir / "shots_xg.parquet"
    if not path.exists():
        return {"status": "missing"}
    df = pl.read_parquet(path).filter(pl.col("is_empty_net") == False)
    xg_col = "xg_flurry" if "xg_flurry" in df.columns else "xg_raw"
    y = df["is_goal"].cast(pl.Int8).to_numpy()
    p_raw = df["xg_raw"].fill_null(0.0).to_numpy() if "xg_raw" in df.columns else df[xg_col].fill_null(0.0).to_numpy()
    p_fl = df[xg_col].fill_null(0.0).to_numpy()

    slope_fl, ratio_fl = _calibration_slope(y, p_fl)
    zones = _classify_zone_vec(df["x_norm"].to_numpy(), df["y_norm"].to_numpy())
    zone_cal: dict[str, dict[str, float]] = {}
    for z in ("crease", "inner_slot", "high_slot", "flanks", "point"):
        m = zones == z
        n_z = int(np.sum(m))
        if n_z > 0:
            g_z = float(np.sum(y[m]))
            xg_z = float(np.sum(p_fl[m]))
            zone_cal[z] = {
                "shots": n_z,
                "goals": int(g_z),
                "xg": round(xg_z, 1),
                "g_over_xg": round(g_z / max(1e-6, xg_z), 3),
            }

    rush_share = float(np.mean(df["is_rush"].cast(pl.Float64).to_numpy())) * 100.0 if "is_rush" in df.columns else 0.0
    reb_share = float(np.mean(df["is_rebound"].cast(pl.Float64).to_numpy())) * 100.0 if "is_rebound" in df.columns else 0.0

    return {
        "n_shots": int(len(y)),
        "goals": int(np.sum(y)),
        "xg_raw_sum": round(float(np.sum(p_raw)), 1),
        "xg_flurry_sum": round(float(np.sum(p_fl)), 1),
        "auc_raw": round(_roc_auc(y, p_raw), 4),
        "auc_flurry": round(_roc_auc(y, p_fl), 4),
        "log_loss_raw": round(_log_loss(y, p_raw), 5),
        "log_loss_flurry": round(_log_loss(y, p_fl), 5),
        "brier_flurry": round(_brier(y, p_fl), 5),
        "cal_slope": round(slope_fl, 3),
        "cal_ratio": round(ratio_fl, 3),
        "rush_shot_pct": round(rush_share, 2),
        "rebound_shot_pct": round(reb_share, 2),
        "zones": zone_cal,
    }


def audit_rapm(season_dir: Path) -> dict[str, Any]:
    path = season_dir / "rapm_5v5.parquet"
    if not path.exists():
        return {"status": "missing"}
    df = pl.read_parquet(path)
    out: dict[str, Any] = {"n_players": int(df.height)}
    for val_c, se_c, key in (
        ("xg_off_60", "xg_se_off", "xg_off"),
        ("xg_def_60", "xg_se_def", "xg_def"),
        ("xg_net_60", "xg_se_net", "xg_net"),
        ("cf_off_60", "cf_se_off", "cf_off"),
    ):
        if val_c in df.columns and se_c in df.columns:
            v = df[val_c].drop_nulls().to_numpy()
            se = df[se_c].drop_nulls().to_numpy()
            n_m = min(len(v), len(se))
            if n_m > 0:
                snr = np.abs(v[:n_m]) / np.maximum(1e-6, se[:n_m])
                out[key] = {
                    "median_se": round(float(np.median(se[:n_m])), 4),
                    "p90_se": round(float(np.quantile(se[:n_m], 0.90)), 4),
                    "pct_sig_1se": round(100.0 * float(np.mean(snr >= 1.0)), 1),
                    "mean_snr": round(float(np.mean(snr)), 3),
                }
    return out


def audit_cards_and_teams(season_dir: Path) -> dict[str, Any]:
    cards_p = season_dir / "player_cards_v2.json"
    stints_p = season_dir / "stints_xg.parquet"
    cap_p = season_dir / "cap_hits.parquet"
    if not cards_p.exists():
        return {"status": "missing"}

    data = json.loads(cards_p.read_text(encoding="utf-8"))
    players = data["players"]
    target_year = int(season_dir.name[:4])

    # 1. Stabilité t -> t+1 par cohorte
    stab_by_cohort: dict[str, dict[str, Any]] = {}
    for coh in ("ALL", "C", "W", "D", "G"):
        x24, y25, x25, y26 = [], [], [], []
        for p in players:
            if coh != "ALL" and p["identity"]["cohort"] != coh:
                continue
            tr = {pt["season"]: pt["war"] for pt in p["overview"]["war_trajectory_5y"]}
            w24, w25, w26 = tr.get("24-25"), tr.get("25-26"), p["overview"]["season_war"]
            if w24 is not None and w25 is not None:
                x24.append(float(w24))
                y25.append(float(w25))
            if w25 is not None and w26 is not None:
                x25.append(float(w25))
                y26.append(float(w26))
        stab_by_cohort[coh] = {
            "r_24_25": round(_pearson(x24, y25), 3),
            "n_24_25": len(x24),
            "r_25_26": round(_pearson(x25, y26), 3),
            "n_25_26": len(x25),
        }

    # 2. Validité agrégée Équipe : somme des WAR 3Y / Season WAR vs Différentiel 5v5 réel (GF% & xGF%)
    team_war_3y: dict[str, float] = defaultdict(float)
    team_war_cur: dict[str, float] = defaultdict(float)
    for p in players:
        tm = p["identity"]["team_code"]
        team_war_3y[tm] += float(p["overview"]["true_war_3y"])
        team_war_cur[tm] += float(p["overview"]["season_war"])

    team_r2: dict[str, Any] = {}
    if stints_p.exists():
        st = pl.read_parquet(stints_p).filter((pl.col("is_5v5") == True) & (pl.col("duration_sec") > 0))
        tm_gf: dict[str, float] = defaultdict(float)
        tm_ga: dict[str, float] = defaultdict(float)
        tm_xgf: dict[str, float] = defaultdict(float)
        tm_xga: dict[str, float] = defaultdict(float)
        for ht, at, hgf, agf, hxg, axg in st.select(
            ["home_team", "away_team", "home_gf", "away_gf", "home_xgf", "away_xgf"]
        ).iter_rows():
            tm_gf[str(ht)] += float(hgf)
            tm_ga[str(ht)] += float(agf)
            tm_gf[str(at)] += float(agf)
            tm_ga[str(at)] += float(hgf)
            tm_xgf[str(ht)] += float(hxg)
            tm_xga[str(ht)] += float(axg)
            tm_xgf[str(at)] += float(axg)
            tm_xga[str(at)] += float(hxg)

        teams = sorted(set(tm_gf.keys()) & set(team_war_cur.keys()))
        w_cur = [team_war_cur[t] for t in teams]
        w_3y = [team_war_3y[t] for t in teams]
        g_diff = [tm_gf[t] - tm_ga[t] for t in teams]
        xg_diff = [tm_xgf[t] - tm_xga[t] for t in teams]

        r_cur_g = _pearson(w_cur, g_diff)
        r_3y_g = _pearson(w_3y, g_diff)
        r_cur_xg = _pearson(w_cur, xg_diff)
        r_3y_xg = _pearson(w_3y, xg_diff)
        team_r2 = {
            "n_teams": len(teams),
            "r2_season_war_vs_5v5_gdiff": round(r_cur_g ** 2, 3),
            "r2_3y_war_vs_5v5_gdiff": round(r_3y_g ** 2, 3),
            "r2_season_war_vs_5v5_xgdiff": round(r_cur_xg ** 2, 3),
            "r2_3y_war_vs_5v5_xgdiff": round(r_3y_xg ** 2, 3),
        }

    # 3. Intégrité Contrats
    total_n = len(players)
    signed_n = sum(1 for p in players if p["overview"]["valuation_3y"]["cap_hit_m"] > 0)
    qual_players = [p for p in players if not p["sample_guard"]["low_sample_flag"]]
    qual_signed = sum(1 for p in qual_players if p["overview"]["valuation_3y"]["cap_hit_m"] > 0)

    future_leaks = 0
    if cap_p.exists():
        cdf = pl.read_parquet(cap_p)
        if "start_year" in cdf.columns:
            future_leaks = int(cdf.filter(pl.col("start_year") > target_year).height)

    return {
        "stability_t_to_t1": stab_by_cohort,
        "team_validity": team_r2,
        "contracts": {
            "all_matched": signed_n,
            "all_total": total_n,
            "all_pct": round(100.0 * signed_n / max(1, total_n), 1),
            "qualified_matched": qual_signed,
            "qualified_total": len(qual_players),
            "qualified_pct": round(100.0 * qual_signed / max(1, len(qual_players)), 1),
            "future_start_leaks": future_leaks,
        },
    }


def run_benchmark(season: str = SEASON_ID, label: str = "baseline_v22") -> dict[str, Any]:
    season_dir = DATA_LAKE_DIR / season
    report = {
        "label": label,
        "season": season,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "xg": audit_xg(season_dir),
        "rapm": audit_rapm(season_dir),
        **audit_cards_and_teams(season_dir),
    }

    bench_dir = DATA_LAKE_DIR / "benchmarks"
    bench_dir.mkdir(parents=True, exist_ok=True)
    out_file = bench_dir / f"{label}.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")

    xg = report["xg"]
    rp = report["rapm"]
    st = report.get("stability_t_to_t1", {})
    tm = report.get("team_validity", {})
    ct = report.get("contracts", {})

    print(f"\n================ BENCHMARK SCIENTIFIQUE V3 ({label} · {season}) ================")
    if xg.get("status") != "missing":
        print(
            f"[xG]   n={xg['n_shots']} tirs | AUC={xg['auc_flurry']:.4f} (raw {xg['auc_raw']:.4f}) "
            f"| LogLoss={xg['log_loss_flurry']:.5f} | Brier={xg['brier_flurry']:.5f} "
            f"| CalSlope={xg['cal_slope']:.3f} | Ratio={xg['cal_ratio']:.3f}"
        )
        print(f"       Rush={xg['rush_shot_pct']:.2f}% | Rebound={xg['rebound_shot_pct']:.2f}%")
        z_str = " · ".join(f"{z}:{v['g_over_xg']:.2f}" for z, v in xg["zones"].items())
        print(f"       G/xG par zone -> {z_str}")
    if rp.get("status") != "missing" and "xg_off" in rp:
        print(
            f"[RAPM] n={rp['n_players']} | Med SE xG_Off={rp['xg_off']['median_se']:.4f} "
            f"| xG_Def={rp['xg_def']['median_se']:.4f} | xG_Net={rp['xg_net']['median_se']:.4f} "
            f"| %|b|>1SE(Net)={rp['xg_net']['pct_sig_1se']:.1f}%"
        )
    if st:
        s_str = " · ".join(f"{k}:{v['r_25_26']:.3f}(n={v['n_25_26']})" for k, v in st.items())
        print(f"[STAB] WAR 25->26 -> {s_str}")
    if tm:
        print(
            f"[TEAM] n={tm['n_teams']} clubs | R² SeasonWAR vs 5v5 GDiff={tm['r2_season_war_vs_5v5_gdiff']:.3f} "
            f"| R² 3YWAR vs 5v5 xGDiff={tm['r2_3y_war_vs_5v5_xgdiff']:.3f}"
        )
    if ct:
        print(
            f"[CAP]  Tous={ct['all_matched']}/{ct['all_total']} ({ct['all_pct']:.1f}%) "
            f"| Qualifiés={ct['qualified_matched']}/{ct['qualified_total']} ({ct['qualified_pct']:.1f}%) "
            f"| Fuites futures={ct['future_start_leaks']}"
        )
    print(f"[SAVE] Archive enregistrée -> {out_file}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark scientifique Hockey Index Pro V3")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--label", default="baseline_v22")
    args = parser.parse_args()
    run_benchmark(season=args.season, label=args.label)


if __name__ == "__main__":
    main()