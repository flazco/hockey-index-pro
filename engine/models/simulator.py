from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

import numpy as np
import polars as pl

from engine.config import DATA_LAKE_DIR, MONTE_CARLO_SIMS, NHL_TEAMS, SEASON_ID
from engine.ingest.nhl_client import NHLClient
from engine.schemas import BracketSeries, CalibrationSnapshot, PlayoffArtifact, TeamProjection

# Probabilités officielles NHL de décrocher le choix #1 au total (règle max +10 rangs)
LOTTERY_1_WEIGHTS = np.array([25.5, 13.5, 11.5, 9.5, 8.5, 7.5, 6.5, 6.0, 5.0, 3.5, 3.0], dtype=np.float64)

# Paramètres du modèle logistique pré-match (calibrés sur la NHL)
HOME_ICE_LOGIT = 0.18     # ~54.5% de victoire à domicile à forces égales
B2B_LOGIT = 0.16          # ~4.0% de pénalité sur un 2e match en 2 jours
RATING_LOGIT_SCALE = 0.72
PLAYOFF_PARITY_FACTOR = 0.85

SCHEDULE_SCHEMA = {
    "game_id": pl.Int64,
    "season": pl.Utf8,
    "game_date": pl.Utf8,
    "start_time_utc": pl.Utf8,
    "away_team": pl.Utf8,
    "home_team": pl.Utf8,
    "game_state": pl.Utf8,
}


def _sigmoid(x: float | np.ndarray) -> float | np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def exact_bo7_series(p_at_high: float, p_at_low: float) -> tuple[float, float]:
    """
    Calcul analytique exact (programmation dynamique) d'une série Best-of-7 NHL
    au format domicile 2-2-1-1-1. Retourne (high_win_pct, exp_games).
    """
    home_pattern = (True, True, False, False, True, False, True)
    dp: dict[tuple[int, int], float] = {(0, 0): 1.0}
    win_prob = 0.0
    exp_games = 0.0

    for g_idx in range(7):
        p = p_at_high if home_pattern[g_idx] else p_at_low
        nxt: dict[tuple[int, int], float] = defaultdict(float)
        for (wh, wl), prob in dp.items():
            # Victoire de la tête de série
            if wh + 1 == 4:
                win_prob += prob * p
                exp_games += prob * p * (g_idx + 1)
            else:
                nxt[(wh + 1, wl)] += prob * p
            # Victoire de l'outsider
            if wl + 1 == 4:
                exp_games += prob * (1.0 - p) * (g_idx + 1)
            else:
                nxt[(wh, wl + 1)] += prob * (1.0 - p)
        dp = nxt

    return round(max(1.0, min(99.0, 100.0 * win_prob)), 1), round(max(4.0, min(7.0, exp_games)), 2)


def _sim_bo7_vec(p_at_high: np.ndarray, p_at_low: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Simule vectoriellement une série Best-of-7 (2-2-1-1-1) sur N essais."""
    n = len(p_at_high)
    w_h = np.zeros(n, dtype=np.int8)
    w_l = np.zeros(n, dtype=np.int8)
    home_pattern = (True, True, False, False, True, False, True)

    for is_high_home in home_pattern:
        active = (w_h < 4) & (w_l < 4)
        if not np.any(active):
            break
        p = p_at_high if is_high_home else p_at_low
        h_wins = rng.random(n) < p
        w_h += active & h_wins
        w_l += active & (~h_wins)

    return w_h == 4


def fetch_remaining_schedule(season: str, completed_ids: set[int]) -> pl.DataFrame:
    """Récupère les matchs de saison régulière non terminés via l'API NHL."""
    seen: dict[int, dict[str, Any]] = {}
    with NHLClient(pause_sec=0.04) as client:
        for team in sorted(NHL_TEAMS.keys()):
            for g in client.get_club_schedule(team, season):
                gid = int(g.get("id", 0))
                state = str(g.get("gameState") or "")
                if g.get("gameType") != 2 or gid in completed_ids or state in {"OFF", "FINAL"}:
                    continue
                if gid not in seen:
                    seen[gid] = {
                        "game_id": gid,
                        "season": season,
                        "game_date": str(g.get("gameDate") or ""),
                        "start_time_utc": str(g.get("startTimeUTC") or ""),
                        "away_team": str(g["awayTeam"]["abbrev"]),
                        "home_team": str(g["homeTeam"]["abbrev"]),
                        "game_state": state,
                    }
    rows = sorted(seen.values(), key=lambda x: (x["game_date"], x["start_time_utc"], x["game_id"]))
    return pl.DataFrame(rows, schema=SCHEDULE_SCHEMA) if rows else pl.DataFrame(schema=SCHEDULE_SCHEMA)


def compute_standings_and_ratings(
    games_df: pl.DataFrame,
    stints_xg_df: pl.DataFrame,
) -> tuple[dict[str, dict[str, Any]], dict[str, float]]:
    """
    Calcule le classement officiel actuel (PTS, RW, ROW, W, L, OTL) et l'indice de force
    d'équipe 100 % côté Python à partir des stints 5v5 xG et du différentiel de buts régressé.
    """
    teams = sorted(NHL_TEAMS.keys())
    st: dict[str, dict[str, Any]] = {
        t: {"gp": 0, "w": 0, "l": 0, "otl": 0, "pts": 0, "rw": 0, "row": 0, "gf": 0, "ga": 0, "l10": []}
        for t in teams
    }

    for g in games_df.sort(["game_date", "game_id"]).iter_rows(named=True):
        h, a = str(g["home_team"]), str(g["away_team"])
        hs, as_ = int(g["home_score"]), int(g["away_score"])
        pt = str(g.get("period_type") or "REG").upper()
        if h not in st or a not in st:
            continue

        st[h]["gp"] += 1
        st[a]["gp"] += 1
        st[h]["gf"] += hs
        st[h]["ga"] += as_
        st[a]["gf"] += as_
        st[a]["ga"] += hs

        if hs > as_:
            st[h]["w"] += 1
            st[h]["pts"] += 2
            st[h]["l10"].append("W")
            if pt == "REG":
                st[h]["rw"] += 1
                st[h]["row"] += 1
                st[a]["l"] += 1
                st[a]["l10"].append("L")
            else:
                if pt == "OT":
                    st[h]["row"] += 1
                st[a]["otl"] += 1
                st[a]["pts"] += 1
                st[a]["l10"].append("O")
        else:
            st[a]["w"] += 1
            st[a]["pts"] += 2
            st[a]["l10"].append("W")
            if pt == "REG":
                st[a]["rw"] += 1
                st[a]["row"] += 1
                st[h]["l"] += 1
                st[h]["l10"].append("L")
            else:
                if pt == "OT":
                    st[a]["row"] += 1
                st[h]["otl"] += 1
                st[h]["pts"] += 1
                st[h]["l10"].append("O")

    # 5v5 xGF & xGA par équipe depuis stints_xg.parquet
    xgf = {t: 0.0 for t in teams}
    xga = {t: 0.0 for t in teams}
    toi_hrs = {t: 0.0 for t in teams}
    for r in (
        stints_xg_df.filter(pl.col("is_5v5") & (pl.col("duration_sec") > 0))
        .select(["home_team", "away_team", "duration_sec", "home_xgf", "away_xgf"])
        .iter_rows()
    ):
        h, a, dur, hxg, axg = str(r[0]), str(r[1]), float(r[2]), float(r[3]), float(r[4])
        hrs = dur / 3600.0
        if h in xgf:
            xgf[h] += hxg
            xga[h] += axg
            toi_hrs[h] += hrs
        if a in xgf:
            xgf[a] += axg
            xga[a] += hxg
            toi_hrs[a] += hrs

    raw_ratings: dict[str, float] = {}
    for t in teams:
        gp = st[t]["gp"]
        tot_xg = xgf[t] + xga[t]
        xgf_pct = (100.0 * xgf[t] / tot_xg) if tot_xg > 0 else 50.0
        st[t]["xgf_pct"] = round(max(30.0, min(70.0, xgf_pct)), 1)

        l10_list = st[t]["l10"][-10:]
        st[t]["l10_str"] = f"{l10_list.count('W')}-{l10_list.count('L')}-{l10_list.count('O')}"
        st[t]["rec"] = f"{st[t]['w']}-{st[t]['l']}-{st[t]['otl']}"

        # Force composite régressée vers 0 (70 % signal 5v5 xG/60 + 30 % différentiel de buts réel)
        xg_diff_60 = ((xgf[t] - xga[t]) / toi_hrs[t]) if toi_hrs[t] > 0 else 0.0
        gd_pg = ((st[t]["gf"] - st[t]["ga"]) / gp) if gp > 0 else 0.0
        shrink_xg = gp / (gp + 16.0)
        shrink_gd = gp / (gp + 28.0)
        raw_ratings[t] = 0.70 * (xg_diff_60 * shrink_xg) + 0.30 * (gd_pg * shrink_gd)

    # Centrage strict sur 0.0 (moyenne de la ligue)
    mean_r = float(np.mean(list(raw_ratings.values())))
    ratings = {t: round(raw_ratings[t] - mean_r, 4) for t in teams}
    return st, ratings


def evaluate_walkforward_ledger(
    games_df: pl.DataFrame,
    stints_xg_df: pl.DataFrame,
    xg_oof_auc: float = 0.75,
    xg_oof_brier: float = 0.065,
    min_team_gp: int = 8,
) -> CalibrationSnapshot:
    """
    Audit chronologique sans fuite temporelle (walk-forward) : chaque match est prédit
    uniquement avec les matchs antérieurs de la saison.
    """
    ordered = games_df.sort(["game_date", "game_id"])
    # xG 5v5 par match pour mise à jour incrémentale
    game_xg: dict[int, tuple[float, float, float]] = {}
    if stints_xg_df.height > 0:
        agg = (
            stints_xg_df.filter(pl.col("is_5v5") & (pl.col("duration_sec") > 0))
            .group_by("game_id")
            .agg(
                pl.col("home_xgf").sum().alias("hxg"),
                pl.col("away_xgf").sum().alias("axg"),
                (pl.col("duration_sec").sum() / 3600.0).alias("hrs"),
            )
        )
        for r in agg.iter_rows(named=True):
            game_xg[int(r["game_id"])] = (float(r["hxg"]), float(r["axg"]), float(r["hrs"]))

    gp_c: dict[str, int] = defaultdict(int)
    gd_c: dict[str, int] = defaultdict(int)
    xgd_c: dict[str, float] = defaultdict(float)
    hrs_c: dict[str, float] = defaultdict(float)
    last_date: dict[str, date] = {}

    probs: list[float] = []
    outcomes: list[int] = []

    for g in ordered.iter_rows(named=True):
        gid = int(g["game_id"])
        h, a = str(g["home_team"]), str(g["away_team"])
        hs, as_ = int(g["home_score"]), int(g["away_score"])
        try:
            gd = date.fromisoformat(str(g["game_date"])[:10])
        except ValueError:
            gd = None

        h_b2b = bool(gd and h in last_date and (gd - last_date[h]).days == 1)
        a_b2b = bool(gd and a in last_date and (gd - last_date[a]).days == 1)

        if gp_c[h] >= min_team_gp and gp_c[a] >= min_team_gp:
            r_h = 0.70 * ((xgd_c[h] / max(0.5, hrs_c[h])) * (gp_c[h] / (gp_c[h] + 16.0))) + 0.30 * (
                (gd_c[h] / gp_c[h]) * (gp_c[h] / (gp_c[h] + 28.0))
            )
            r_a = 0.70 * ((xgd_c[a] / max(0.5, hrs_c[a])) * (gp_c[a] / (gp_c[a] + 16.0))) + 0.30 * (
                (gd_c[a] / gp_c[a]) * (gp_c[a] / (gp_c[a] + 28.0))
            )
            logit = HOME_ICE_LOGIT + RATING_LOGIT_SCALE * (r_h - r_a) + B2B_LOGIT * (int(a_b2b) - int(h_b2b))
            p_h = float(np.clip(_sigmoid(logit), 0.05, 0.95))
            probs.append(p_h)
            outcomes.append(1 if hs > as_ else 0)

        # Mise à jour après le match
        gp_c[h] += 1
        gp_c[a] += 1
        gd_c[h] += hs - as_
        gd_c[a] += as_ - hs
        if gid in game_xg:
            hxg, axg, hrs = game_xg[gid]
            xgd_c[h] += hxg - axg
            xgd_c[a] += axg - hxg
            hrs_c[h] += hrs
            hrs_c[a] += hrs
        if gd:
            last_date[h] = gd
            last_date[a] = gd

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not probs:
        return CalibrationSnapshot(
            updated_utc=now_utc,
            graded_games=0,
            xg_oof_auc=xg_oof_auc,
            xg_oof_brier=xg_oof_brier,
        )

    p_arr = np.asarray(probs, dtype=np.float64)
    y_arr = np.asarray(outcomes, dtype=np.float64)
    acc = float(np.mean((p_arr >= 0.5) == (y_arr == 1.0)) * 100.0)
    brier = float(np.mean((p_arr - y_arr) ** 2))
    base_rate = float(np.mean(y_arr))
    brier_ref = base_rate * (1.0 - base_rate)
    bss = (1.0 - brier / brier_ref) if brier_ref > 0 else 0.0
    ll = float(-np.mean(y_arr * np.log(p_arr) + (1.0 - y_arr) * np.log(1.0 - p_arr)))

    return CalibrationSnapshot(
        updated_utc=now_utc,
        graded_games=len(probs),
        accuracy_pct=round(acc, 2),
        brier_score=round(brier, 5),
        brier_skill_score=round(bss, 4),
        log_loss=round(ll, 5),
        xg_oof_auc=xg_oof_auc,
        xg_oof_brier=xg_oof_brier,
    )


def _compute_b2b_schedule(completed_df: pl.DataFrame, remaining_df: pl.DataFrame) -> dict[tuple[int, str], bool]:
    """Détecte les matchs en Back-to-Back sur l'ensemble du calendrier restant."""
    last_played: dict[str, date] = {}
    for g in completed_df.select(["game_date", "home_team", "away_team"]).iter_rows():
        try:
            gd = date.fromisoformat(str(g[0])[:10])
        except ValueError:
            continue
        for tm in (str(g[1]), str(g[2])):
            if tm not in last_played or gd > last_played[tm]:
                last_played[tm] = gd

    flags: dict[tuple[int, str], bool] = {}
    for g in remaining_df.sort(["game_date", "game_id"]).select(["game_id", "game_date", "home_team", "away_team"]).iter_rows():
        gid = int(g[0])
        try:
            gd = date.fromisoformat(str(g[1])[:10])
        except ValueError:
            continue
        for tm in (str(g[2]), str(g[3])):
            flags[(gid, tm)] = tm in last_played and (gd - last_played[tm]).days == 1
            last_played[tm] = gd
    return flags


def run_monte_carlo_season(
    season: str,
    standings: dict[str, dict[str, Any]],
    ratings: dict[str, float],
    completed_df: pl.DataFrame,
    remaining_df: pl.DataFrame,
    n_sims: int = MONTE_CARLO_SIMS,
    seed: int = 42,
) -> tuple[PlayoffArtifact, list[dict[str, Any]]]:
    """
    Simule vectoriellement la fin de saison régulière, les 4 rondes de séries (Bo7),
    la Draft Lottery et le Playoff Leverage exact du prochain Slate.
    """
    rng = np.random.default_rng(seed)
    teams = sorted(NHL_TEAMS.keys())
    t_to_i = {t: i for i, t in enumerate(teams)}
    r_vec = np.array([ratings[t] for t in teams], dtype=np.float64)

    # Indices par division
    div_idx = {
        d: np.array([t_to_i[t] for t in teams if NHL_TEAMS[t]["div"] == d], dtype=np.int32)
        for d in ("A", "M", "C", "P")
    }

    # Points et bris d'égalité initiaux (shape N x 32)
    pts = np.tile(np.array([standings[t]["pts"] for t in teams], dtype=np.int32), (n_sims, 1))
    rw = np.tile(np.array([standings[t]["rw"] for t in teams], dtype=np.int32), (n_sims, 1))
    row = np.tile(np.array([standings[t]["row"] for t in teams], dtype=np.int32), (n_sims, 1))
    wins = np.tile(np.array([standings[t]["w"] for t in teams], dtype=np.int32), (n_sims, 1))

    b2b_rem = _compute_b2b_schedule(completed_df, remaining_df)
    rem_rows = remaining_df.sort(["game_date", "start_time_utc", "game_id"]).to_dicts()

    # Force du calendrier restant (SOS) et stockage des résultats du prochain Slate pour le Leverage
    opp_strengths: dict[str, list[float]] = {t: [] for t in teams}
    next_date = rem_rows[0]["game_date"] if rem_rows else None
    slate_tracking: list[dict[str, Any]] = []

    if rem_rows:
        n_rem = len(rem_rows)
        h_idx = np.array([t_to_i[g["home_team"]] for g in rem_rows], dtype=np.int32)
        a_idx = np.array([t_to_i[g["away_team"]] for g in rem_rows], dtype=np.int32)

        p_home = np.empty(n_rem, dtype=np.float64)
        p_ot = np.empty(n_rem, dtype=np.float64)

        for k, g in enumerate(rem_rows):
            gid = int(g["game_id"])
            h_tm, a_tm = g["home_team"], g["away_team"]
            h_b2b = b2b_rem.get((gid, h_tm), False)
            a_b2b = b2b_rem.get((gid, a_tm), False)
            opp_strengths[h_tm].append(ratings[a_tm])
            opp_strengths[a_tm].append(ratings[h_tm])

            logit = HOME_ICE_LOGIT + RATING_LOGIT_SCALE * (ratings[h_tm] - ratings[a_tm]) + B2B_LOGIT * (
                int(a_b2b) - int(h_b2b)
            )
            ph = float(np.clip(_sigmoid(logit), 0.12, 0.88))
            p_home[k] = ph
            p_ot[k] = max(0.16, min(0.28, 0.255 - 0.12 * abs(ph - 0.5)))

        # Tirages vectorisés (n_rem x n_sims)
        u_win = rng.random((n_rem, n_sims))
        u_ot = rng.random((n_rem, n_sims))
        u_so = rng.random((n_rem, n_sims))

        h_win = u_win < p_home[:, None]
        is_ot = u_ot < p_ot[:, None]
        is_reg = ~is_ot
        is_so = is_ot & (u_so < 0.32)
        is_row = ~is_so

        for k in range(n_rem):
            hi, ai = h_idx[k], a_idx[k]
            hw = h_win[k]
            aw = ~hw
            ot_k = is_ot[k]
            reg_k = is_reg[k]
            row_k = is_row[k]

            pts[:, hi] += np.where(hw, 2, np.where(ot_k, 1, 0))
            pts[:, ai] += np.where(aw, 2, np.where(ot_k, 1, 0))
            wins[:, hi] += hw
            wins[:, ai] += aw
            rw[:, hi] += hw & reg_k
            rw[:, ai] += aw & reg_k
            row[:, hi] += hw & row_k
            row[:, ai] += aw & row_k

            if next_date and rem_rows[k]["game_date"] == next_date:
                g = rem_rows[k]
                gid = int(g["game_id"])
                slate_tracking.append(
                    {
                        "game_id": gid,
                        "game_date": g["game_date"],
                        "start_time_utc": g["start_time_utc"],
                        "away_team": g["away_team"],
                        "home_team": g["home_team"],
                        "away_b2b": b2b_rem.get((gid, g["away_team"]), False),
                        "home_b2b": b2b_rem.get((gid, g["home_team"]), False),
                        "home_win_prob": round(float(p_home[k] * 100.0), 1),
                        "away_win_prob": round(float((1.0 - p_home[k]) * 100.0), 1),
                        "_hw_mask": hw,
                    }
                )

    # Classement par conférence + seeding exact NHL sur les N simulations
    jitter = rng.random((n_sims, 32)) * 0.5
    tie_score = pts * 1e6 + rw * 1e4 + row * 1e2 + wins + jitter
    sim_arange = np.arange(n_sims)

    in_po = np.zeros((n_sims, 32), dtype=bool)
    div_win_cnt = np.zeros(32, dtype=np.int32)
    cf_cnt = np.zeros(32, dtype=np.int32)
    cup_cnt = np.zeros(32, dtype=np.int32)

    def _pair_probs(high_t: np.ndarray, low_t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        diff = r_vec[high_t] - r_vec[low_t]
        scale = RATING_LOGIT_SCALE * PLAYOFF_PARITY_FACTOR
        p_h = np.clip(_sigmoid(HOME_ICE_LOGIT + scale * diff), 0.20, 0.80)
        p_l = np.clip(_sigmoid(-HOME_ICE_LOGIT + scale * diff), 0.20, 0.80)
        return p_h, p_l
    
    def _sim_conf_bracket(d1_code: str, d2_code: str) -> tuple[np.ndarray, float]:
        d1 = div_idx[d1_code]
        d2 = div_idx[d2_code]

        o1 = np.argsort(-tie_score[:, d1], axis=1)
        o2 = np.argsort(-tie_score[:, d2], axis=1)
        d1_top3 = d1[o1[:, :3]]
        d2_top3 = d2[o2[:, :3]]
        wc_pool = np.concatenate([d1[o1[:, 3:]], d2[o2[:, 3:]]], axis=1)
        wc_scores = np.take_along_axis(tie_score, wc_pool, axis=1)
        wc_o = np.argsort(-wc_scores, axis=1)
        wc1 = np.take_along_axis(wc_pool, wc_o[:, 0:1], axis=1)[:, 0]
        wc2 = np.take_along_axis(wc_pool, wc_o[:, 1:2], axis=1)[:, 0]

        # Marquer les 8 qualifiés et les 2 vainqueurs de division
        for col in range(3):
            in_po[sim_arange, d1_top3[:, col]] = True
            in_po[sim_arange, d2_top3[:, col]] = True
        in_po[sim_arange, wc1] = True
        in_po[sim_arange, wc2] = True
        np.add.at(div_win_cnt, d1_top3[:, 0], 1)
        np.add.at(div_win_cnt, d2_top3[:, 0], 1)

        cutoff = float(np.mean(pts[sim_arange, wc2]))

        # Appariements Round 1 : #1 conf affronte WC2, #2 vainqueur de div affronte WC1
        d1_is_top = tie_score[sim_arange, d1_top3[:, 0]] >= tie_score[sim_arange, d2_top3[:, 0]]
        opp_d1 = np.where(d1_is_top, wc2, wc1)
        opp_d2 = np.where(d1_is_top, wc1, wc2)

        def _play_series(t_a: np.ndarray, t_b: np.ndarray, check_home: bool = False) -> np.ndarray:
            if check_home:
                a_home = tie_score[sim_arange, t_a] >= tie_score[sim_arange, t_b]
                hi_t = np.where(a_home, t_a, t_b)
                lo_t = np.where(a_home, t_b, t_a)
            else:
                hi_t, lo_t = t_a, t_b
            ph, pl_ = _pair_probs(hi_t, lo_t)
            return np.where(_sim_bo7_vec(ph, pl_, rng), hi_t, lo_t)

        r1_a = _play_series(d1_top3[:, 0], opp_d1)
        r1_b = _play_series(d1_top3[:, 1], d1_top3[:, 2])
        r1_c = _play_series(d2_top3[:, 0], opp_d2)
        r1_d = _play_series(d2_top3[:, 1], d2_top3[:, 2])

        r2_a = _play_series(r1_a, r1_b, check_home=True)
        r2_b = _play_series(r1_c, r1_d, check_home=True)

        np.add.at(cf_cnt, r2_a, 1)
        np.add.at(cf_cnt, r2_b, 1)

        conf_champ = _play_series(r2_a, r2_b, check_home=True)
        return conf_champ, cutoff

    east_champ, east_cut = _sim_conf_bracket("A", "M")
    west_champ, west_cut = _sim_conf_bracket("C", "P")

    # Finale de la Coupe Stanley
    e_home = tie_score[sim_arange, east_champ] >= tie_score[sim_arange, west_champ]
    scf_hi = np.where(e_home, east_champ, west_champ)
    scf_lo = np.where(e_home, west_champ, east_champ)
    scf_ph, scf_pl = _pair_probs(scf_hi, scf_lo)
    cup_winner = np.where(_sim_bo7_vec(scf_ph, scf_pl, rng), scf_hi, scf_lo)
    np.add.at(cup_cnt, cup_winner, 1)

    # Draft Lottery exacte sur les 16 équipes hors séries de chaque simulation
    lotto_score = np.where(in_po, 1e15, tie_score)
    bottom11 = np.argsort(lotto_score, axis=1)[:, :11]
    lotto1_acc = np.zeros(32, dtype=np.float64)
    for slot in range(11):
        np.add.at(lotto1_acc, bottom11[:, slot], LOTTERY_1_WEIGHTS[slot])
    lotto1_pct = lotto1_acc / n_sims

    po_pct = 100.0 * np.mean(in_po, axis=0)
    div_pct = 100.0 * div_win_cnt / n_sims
    cf_pct = 100.0 * cf_cnt / n_sims
    cup_pct = 100.0 * cup_cnt / n_sims

    proj_pts = np.mean(pts, axis=0)
    pts_p10 = np.rint(np.percentile(pts, 10, axis=0)).astype(int)
    pts_p90 = np.rint(np.percentile(pts, 90, axis=0)).astype(int)

    # Classement SOS (1 = calendrier restant le plus difficile)
    sos_vals = {t: float(np.mean(opp_strengths[t])) if opp_strengths[t] else 0.0 for t in teams}
    sos_rank = {t: rk for rk, (t, _) in enumerate(sorted(sos_vals.items(), key=lambda kv: kv[1], reverse=True), start=1)}

    # Seeding projeté + 8 séries exactes du Round 1 (programmation dynamique)
    proj_seed: dict[str, str] = {}
    proj_in_po: dict[str, bool] = {t: False for t in teams}
    round1_bracket: list[BracketSeries] = []

    def _build_conf_projection(conf: str, d1: str, d2: str) -> None:
        d1_t = sorted([t for t in teams if NHL_TEAMS[t]["div"] == d1], key=lambda x: proj_pts[t_to_i[x]], reverse=True)
        d2_t = sorted([t for t in teams if NHL_TEAMS[t]["div"] == d2], key=lambda x: proj_pts[t_to_i[x]], reverse=True)

        for rk, t in enumerate(d1_t[:3], start=1):
            proj_seed[t] = f"{d1}{rk}"
            proj_in_po[t] = True
        for rk, t in enumerate(d2_t[:3], start=1):
            proj_seed[t] = f"{d2}{rk}"
            proj_in_po[t] = True

        wc_rem = sorted(d1_t[3:] + d2_t[3:], key=lambda x: proj_pts[t_to_i[x]], reverse=True)
        proj_seed[wc_rem[0]] = "WC1"
        proj_in_po[wc_rem[0]] = True
        proj_seed[wc_rem[1]] = "WC2"
        proj_in_po[wc_rem[1]] = True
        for t in wc_rem[2:]:
            proj_seed[t] = NHL_TEAMS[t]["div"]

        d1_first = proj_pts[t_to_i[d1_t[0]]] >= proj_pts[t_to_i[d2_t[0]]]
        pods = [
            (f"{d1}1", d1_t[0], "WC2" if d1_first else "WC1", wc_rem[1] if d1_first else wc_rem[0], d1),
            (f"{d1}2", d1_t[1], f"{d1}3", d1_t[2], d1),
            (f"{d2}1", d2_t[0], "WC1" if d1_first else "WC2", wc_rem[0] if d1_first else wc_rem[1], d2),
            (f"{d2}2", d2_t[1], f"{d2}3", d2_t[2], d2),
        ]
        for hs, ht, ls, lt, pod in pods:
            diff = ratings[ht] - ratings[lt]
            scale = RATING_LOGIT_SCALE * PLAYOFF_PARITY_FACTOR
            ph = float(np.clip(_sigmoid(HOME_ICE_LOGIT + scale * diff), 0.20, 0.80))
            pl_ = float(np.clip(_sigmoid(-HOME_ICE_LOGIT + scale * diff), 0.20, 0.80))
            wp, eg = exact_bo7_series(ph, pl_)
            round1_bracket.append(
                BracketSeries(
                    conf=conf,
                    pod=pod,
                    matchup_tag=f"{hs} vs {ls}",
                    high_team=ht,
                    high_seed=hs,
                    low_team=lt,
                    low_seed=ls,
                    high_win_pct=wp,
                    exp_games=eg,
                )
            )

    _build_conf_projection("E", "A", "M")
    _build_conf_projection("W", "C", "P")

    # Playoff Leverage exact pour chaque match du prochain Slate
    slate_out: list[dict[str, Any]] = []
    for item in slate_tracking:
        hw_mask = item.pop("_hw_mask")
        hi, ai = t_to_i[item["home_team"]], t_to_i[item["away_team"]]
        aw_mask = ~hw_mask

        h_po_if_w = float(100.0 * np.mean(in_po[hw_mask, hi])) if np.any(hw_mask) else float(po_pct[hi])
        h_po_if_l = float(100.0 * np.mean(in_po[aw_mask, hi])) if np.any(aw_mask) else float(po_pct[hi])
        a_po_if_w = float(100.0 * np.mean(in_po[aw_mask, ai])) if np.any(aw_mask) else float(po_pct[ai])
        a_po_if_l = float(100.0 * np.mean(in_po[hw_mask, ai])) if np.any(hw_mask) else float(po_pct[ai])

        h_swing = max(0.0, h_po_if_w - h_po_if_l)
        a_swing = max(0.0, a_po_if_w - a_po_if_l)
        slate_out.append(
            {
                **item,
                "home_po_pct": round(float(po_pct[hi]), 1),
                "home_po_if_w": round(h_po_if_w, 1),
                "away_po_pct": round(float(po_pct[ai]), 1),
                "away_po_if_w": round(a_po_if_w, 1),
                "leverage_swing_pct": round(h_swing + a_swing, 1),
            }
        )
    slate_out.sort(key=lambda x: x["leverage_swing_pct"], reverse=True)

    team_models: list[TeamProjection] = []
    for i, t in enumerate(teams):
        meta = NHL_TEAMS[t]
        s = standings[t]
        team_models.append(
            TeamProjection(
                team=t,
                name=meta["name"],
                conf=meta["conf"],
                div=meta["div"],
                seed=proj_seed[t],
                in_playoffs=proj_in_po[t],
                gp=int(s["gp"]),
                rec=s["rec"],
                pts=int(s["pts"]),
                proj_pts=round(max(20.0, min(155.0, float(proj_pts[i]))), 1),
                pts_p10=max(10, min(160, int(pts_p10[i]))),
                pts_p90=max(10, min(168, int(pts_p90[i]))),
                xgf_pct=float(s["xgf_pct"]),
                po_pct=round(float(po_pct[i]), 1),
                div_pct=round(float(div_pct[i]), 1),
                cf_pct=round(float(cf_pct[i]), 1),
                cup_pct=round(float(cup_pct[i]), 2),
                lotto1_pct=round(float(lotto1_pct[i]), 2),
                sos_rank=sos_rank[t],
            )
        )

    team_models.sort(key=lambda x: (x.proj_pts, x.cup_pct), reverse=True)

    artifact = PlayoffArtifact(
        season=season,
        updated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        simulations=n_sims,
        east_cutoff_pts=round(east_cut, 1),
        west_cutoff_pts=round(west_cut, 1),
        teams=team_models,
        round1_bracket=round1_bracket,
    )
    return artifact, slate_out


def run_simulator_pipeline(
    season: str = SEASON_ID,
    n_sims: int = MONTE_CARLO_SIMS,
    refresh_schedule: bool = False,
) -> tuple[PlayoffArtifact, CalibrationSnapshot, list[dict[str, Any]]]:
    """Orchestre le simulateur Monte Carlo, le Slate Leverage et le Calibration Ledger."""
    season_dir = DATA_LAKE_DIR / season
    games_df = pl.read_parquet(season_dir / "games.parquet")
    stints_df = pl.read_parquet(season_dir / "stints_xg.parquet")

    completed_ids = set(games_df["game_id"].to_list())
    sched_path = season_dir / "remaining_schedule.parquet"
    if refresh_schedule or not sched_path.exists():
        remaining_df = fetch_remaining_schedule(season, completed_ids)
        remaining_df.write_parquet(sched_path, compression="zstd")
    else:
        remaining_df = pl.read_parquet(sched_path).filter(~pl.col("game_id").is_in(list(completed_ids)))

    standings, ratings = compute_standings_and_ratings(games_df, stints_df)

    xg_metrics_path = season_dir / "xg_metrics.json"
    xg_auc, xg_brier = 0.75, 0.065
    if xg_metrics_path.exists():
        xm = json.loads(xg_metrics_path.read_text(encoding="utf-8")).get("overall", {})
        xg_auc = float(xm.get("oof_auc") or xg_auc)
        xg_brier = float(xm.get("oof_brier") or xg_brier)

    ledger = evaluate_walkforward_ledger(games_df, stints_df, xg_oof_auc=xg_auc, xg_oof_brier=xg_brier)
    artifact, slate = run_monte_carlo_season(season, standings, ratings, games_df, remaining_df, n_sims=n_sims)

    (season_dir / "playoffs.json").write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    (season_dir / "calibration.json").write_text(ledger.model_dump_json(indent=2), encoding="utf-8")
    (season_dir / "slate.json").write_text(
        json.dumps({"season": season, "updated_utc": artifact.updated_utc, "games": slate}, indent=2),
        encoding="utf-8",
    )
    return artifact, ledger, slate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Unified Monte Carlo Season, Bo7 Bracket & Calibration Ledger")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    parser.add_argument("--sims", type=int, default=MONTE_CARLO_SIMS, help="Nombre de simulations Monte Carlo")
    parser.add_argument("--refresh-schedule", action="store_true", help="Re-télécharger le calendrier restant NHL")
    args = parser.parse_args()

    art, cal, slate = run_simulator_pipeline(
        season=args.season,
        n_sims=args.sims,
        refresh_schedule=args.refresh_schedule,
    )
    print(
        f"\n[Monte Carlo V1 PRO — {args.season}] {art.simulations:,} sims | Validé Pydantic | "
        f"Cutoffs : East {art.east_cutoff_pts} pts · West {art.west_cutoff_pts} pts"
    )
    print(
        f"[Model Ledger] {cal.graded_games} matchs audités (walk-forward) | Acc={cal.accuracy_pct}% | "
        f"Brier={cal.brier_score} (BSS={cal.brier_skill_score}) | LogLoss={cal.log_loss} | xG AUC={cal.xg_oof_auc}"
    )

    print("\n  Top 8 Stanley Cup Odds :")
    for t in sorted(art.teams, key=lambda x: x.cup_pct, reverse=True)[:8]:
        print(
            f"   {t.team} ({t.seed:3s}, {t.rec:8s}) | Proj {t.proj_pts:5.1f} pts ({t.pts_p10}-{t.pts_p90}) | "
            f"PO {t.po_pct:5.1f}% | CF {t.cf_pct:5.1f}% | Cup {t.cup_pct:5.2f}% | SOS #{t.sos_rank:2d}"
        )

    print("\n  Top 5 Draft Lottery (#1 Overall) :")
    for t in sorted(art.teams, key=lambda x: x.lotto1_pct, reverse=True)[:5]:
        print(f"   {t.team} ({t.rec:8s}) | Proj {t.proj_pts:5.1f} pts | #1 Pick {t.lotto1_pct:5.2f}%")

    if slate:
        print(f"\n  Prochain Slate ({slate[0]['game_date']}, {len(slate)} matchs triés par Playoff Leverage) :")
        for g in slate[:5]:
            print(
                f"   {g['away_team']} @ {g['home_team']} | {g['away_win_prob']:4.1f}% vs {g['home_win_prob']:4.1f}% | "
                f"Swing {g['leverage_swing_pct']:4.1f}% (PO: {g['away_team']} {g['away_po_pct']}% / {g['home_team']} {g['home_po_pct']}%)"
            )