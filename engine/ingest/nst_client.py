from __future__ import annotations

import argparse
import os
import re
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import httpx
import polars as pl

from engine.config import DATA_LAKE_DIR, SEASON_ID

NST_BASE = "https://data.naturalstattrick.com/playerteams.php"
NST_TEAM_ALIAS = {
    "L.A": "LAK",
    "N.J": "NJD",
    "S.J": "SJS",
    "T.B": "TBL",
    "ARI": "UTA",
}


class _HtmlTableParser(HTMLParser):
    """Extrait les en-têtes et lignes d'une table HTML NST sans dépendance externe."""

    def __init__(self) -> None:
        super().__init__()
        self.headers: list[str] = []
        self.rows: list[list[str]] = []
        self._in_th = False
        self._in_td = False
        self._cur_cell: list[str] = []
        self._cur_row: list[str] = []
        self._captured_header = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._cur_row = []
        elif tag == "th":
            self._in_th = True
            self._cur_cell = []
        elif tag == "td":
            self._in_td = True
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_th or self._in_td:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "th" and self._in_th:
            self._in_th = False
            txt = " ".join("".join(self._cur_cell).split()).strip()
            if not self._captured_header:
                self.headers.append(txt)
        elif tag == "td" and self._in_td:
            self._in_td = False
            txt = " ".join("".join(self._cur_cell).split()).strip()
            self._cur_row.append(txt)
        elif tag == "tr":
            if not self._captured_header and self.headers:
                self._captured_header = True
            elif self._cur_row and len(self._cur_row) >= 3:
                self.rows.append(self._cur_row)


def _load_nst_key() -> str:
    key = os.getenv("NST_API_KEY", "").strip()
    if key:
        return key
    for env_name in (".env", ".env.txt"):
        env_file = Path(env_name)
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("NST_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _norm_name(name: str) -> str:
    txt = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", txt.lower())


def _norm_team(tm: str) -> str:
    raw = str(tm or "").upper().split(",")[0].strip()
    return NST_TEAM_ALIAS.get(raw, raw)


def _pos_grp(pos: str) -> str:
    p = str(pos or "").upper().strip()
    if p == "G":
        return "G"
    return "D" if p == "D" else "F"


def _to_f(val: str | None, default: float = 0.0) -> float:
    if not val or val.strip() in ("", "-", "N/A"):
        return default
    try:
        return float(val.replace("%", "").replace("+", "").replace(",", "").strip())
    except ValueError:
        return default


def _pick_val(row: dict[str, str], *keys: str, default: float = 0.0) -> float:
    for k in keys:
        if k in row and row[k] not in ("", "-", "N/A"):
            return _to_f(row[k], default)
    return default


def _build_player_lookups(
    season_dir: Path,
) -> tuple[dict[tuple[str, str], int], dict[tuple[str, str], int], dict[str, int]]:
    by_name_team: dict[tuple[str, str], int] = {}
    by_name_pos: dict[tuple[str, str], int] = {}
    by_name: dict[str, int] = {}

    war_p = season_dir / "war_valuations.parquet"
    if war_p.exists():
        for pid, nm, tm, pos in pl.read_parquet(war_p).select(["player_id", "name", "team", "pos"]).iter_rows():
            if pid is None or not nm:
                continue
            n = _norm_name(str(nm))
            by_name_team[(n, str(tm).upper())] = int(pid)
            by_name_pos[(n, _pos_grp(str(pos)))] = int(pid)
            by_name[n] = int(pid)
        return by_name_team, by_name_pos, by_name

    rp = season_dir / "rosters.parquet"
    if rp.exists():
        for pid, nm in pl.read_parquet(rp).select(["player_id", "name"]).unique().iter_rows():
            if pid is not None and nm:
                by_name[_norm_name(str(nm))] = int(pid)
    return by_name_team, by_name_pos, by_name


def _fetch_nst_table(
    client: httpx.Client,
    api_key: str,
    season: str,
    sit: str,
    stdoi: str,
    rate: str,
    pos: str = "S",
) -> list[dict[str, str]]:
    params = {
        "fromseason": season,
        "thruseason": season,
        "stype": "2",
        "sit": sit,
        "score": "all",
        "stdoi": stdoi,
        "rate": rate,
        "team": "ALL",
        "pos": pos,
        "loc": "B",
        "toi": "0",
        "gpfilt": "none",
        "tgp": "410",
        "lines": "single",
        "draftteam": "ALL",
        "key": api_key,
    }
    r = client.get(NST_BASE, params=params)
    r.raise_for_status()
    parser = _HtmlTableParser()
    parser.feed(r.text)
    if not parser.headers:
        return []
    out_rows: list[dict[str, str]] = []
    for raw_r in parser.rows:
        offset = max(0, len(raw_r) - len(parser.headers))
        aligned = raw_r[offset : offset + len(parser.headers)]
        if len(aligned) == len(parser.headers):
            out_rows.append({parser.headers[i].strip().lower(): aligned[i] for i in range(len(parser.headers))})
    return out_rows


def fetch_nst_v6(season: str = SEASON_ID) -> tuple[pl.DataFrame, pl.DataFrame]:
    """
    Ingestion V6 Natural Stat Trick (5 requêtes = 50 tokens) :
      1. Patineurs 5v5 SVA On-Ice (SCF%, HDCF%, PDO, CF/60, CA/60, xGF/60, xGA/60, HDCA/60)
      2. Patineurs 5v5 SVA Individuel /60 (iSCF/60, iHDCF/60, iRush/60, iReb/60)
      3. Patineurs PP 5v4 On-Ice /60 (pp_xgf_60, pp_hdcf_60)
      4. Patineurs PK 4v5 On-Ice /60 (pk_xga_60, pk_hdca_60)
      5. Gardiens All-Situations (GSAA, HDSV%, Rush/Rebound Against, Avg Shot Dist)
    """
    api_key = _load_nst_key()
    if not api_key:
        raise RuntimeError("Clé NST introuvable dans .env (NST_API_KEY=...)")

    season_dir = DATA_LAKE_DIR / season
    season_dir.mkdir(parents=True, exist_ok=True)
    by_name_team, by_name_pos, by_name = _build_player_lookups(season_dir)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HockeyIndexPRO/2.0",
        "nst-key": api_key,
    }

    def _resolve_pid(r: dict[str, str], force_pos: str | None = None) -> int | None:
        nm = _norm_name(r.get("player", ""))
        if not nm:
            return None
        tm = _norm_team(r.get("team", ""))
        pg = force_pos or _pos_grp(r.get("position", ""))
        return by_name_team.get((nm, tm)) or by_name_pos.get((nm, pg)) or by_name.get(nm)

    with httpx.Client(timeout=40.0, follow_redirects=True, headers=headers) as client:
        # 1. 5v5 Score & Venue Adjusted On-Ice (fallback 5v5 brut si SVA vide)
        oi_rows = _fetch_nst_table(client, api_key, season, sit="sva", stdoi="oi", rate="y", pos="S")
        if not oi_rows:
            oi_rows = _fetch_nst_table(client, api_key, season, sit="5v5", stdoi="oi", rate="y", pos="S")
        time.sleep(0.35)

        # 2. 5v5 SVA Individuel /60 (iSCF, iHDCF, Rush Attempts, Rebounds Created)
        ind_rows = _fetch_nst_table(client, api_key, season, sit="sva", stdoi="std", rate="y", pos="S")
        if not ind_rows:
            ind_rows = _fetch_nst_table(client, api_key, season, sit="5v5", stdoi="std", rate="y", pos="S")
        time.sleep(0.35)

        # 3. Power Play 5v4 On-Ice /60
        try:
            pp_rows = _fetch_nst_table(client, api_key, season, sit="5v4", stdoi="oi", rate="y", pos="S")
        except Exception:
            pp_rows = []
        time.sleep(0.35)

        # 4. Penalty Kill 4v5 On-Ice /60
        try:
            pk_rows = _fetch_nst_table(client, api_key, season, sit="4v5", stdoi="oi", rate="y", pos="S")
        except Exception:
            pk_rows = []
        time.sleep(0.35)

        # 5. Goalies All-Situations
        try:
            g_rows = _fetch_nst_table(client, api_key, season, sit="all", stdoi="std", rate="n", pos="G")
        except Exception:
            g_rows = []

    def _index_best_by_toi(rows: list[dict[str, str]], force_pos: str | None = None) -> dict[int, dict[str, str]]:
        idx: dict[int, tuple[float, dict[str, str]]] = {}
        for r in rows:
            pid = _resolve_pid(r, force_pos=force_pos)
            if not pid:
                continue
            toi_v = _to_f(r.get("toi"), 0.0)
            if pid not in idx or toi_v > idx[pid][0]:
                idx[pid] = (toi_v, r)
        return {pid: pair[1] for pid, pair in idx.items()}

    oi_map = _index_best_by_toi(oi_rows)
    ind_map = _index_best_by_toi(ind_rows)
    pp_map = _index_best_by_toi(pp_rows)
    pk_map = _index_best_by_toi(pk_rows)
    g_map = _index_best_by_toi(g_rows, force_pos="G")

    sk_records: list[dict[str, Any]] = []
    for pid, r in oi_map.items():
        ir = ind_map.get(pid, {})
        pr = pp_map.get(pid, {})
        kr = pk_map.get(pid, {})

        pdo_raw = _pick_val(r, "pdo", default=1.0)
        if pdo_raw > 10.0:
            pdo_raw /= 100.0

        sk_records.append(
            {
                "player_id": int(pid),
                "nst_scf_pct": round(_pick_val(r, "scf%", default=50.0), 1),
                "nst_hdcf_pct": round(_pick_val(r, "hdcf%", default=50.0), 1),
                "nst_pdo": round(pdo_raw, 3),
                "nst_cf_60": round(_pick_val(r, "cf/60", default=55.0), 1),
                "nst_ca_60": round(_pick_val(r, "ca/60", default=55.0), 1),
                "nst_xgf_60": round(_pick_val(r, "xgf/60", default=2.5), 2),
                "nst_xga_60": round(_pick_val(r, "xga/60", default=2.5), 2),
                "nst_hdca_60": round(_pick_val(r, "hdca/60", default=10.0), 2),
                "nst_iscf_60": round(_pick_val(ir, "iscf/60", "iscf", default=0.0), 2),
                "nst_ihdcf_60": round(_pick_val(ir, "ihdcf/60", "ihdcf", default=0.0), 2),
                "nst_irush_60": round(_pick_val(ir, "rush attempts/60", "rush attempts", default=0.0), 2),
                "nst_ireb_60": round(_pick_val(ir, "rebounds created/60", "rebounds created", default=0.0), 2),
                "nst_pp_xgf_60": round(_pick_val(pr, "xgf/60", default=0.0), 2),
                "nst_pp_hdcf_60": round(_pick_val(pr, "hdcf/60", default=0.0), 2),
                "nst_pk_xga_60": round(_pick_val(kr, "xga/60", default=0.0), 2),
                "nst_pk_hdca_60": round(_pick_val(kr, "hdca/60", default=0.0), 2),
            }
        )

    sk_df = pl.DataFrame(sk_records) if sk_records else pl.DataFrame({"player_id": pl.Series([], dtype=pl.Int64)})
    sk_df.write_parquet(season_dir / "nst_skaters_5v5.parquet", compression="zstd")

    g_records: list[dict[str, Any]] = []
    for pid, gr in g_map.items():
        hd_sv = _pick_val(gr, "hdsv%", default=0.0)
        if 0.0 < hd_sv <= 1.0:
            hd_sv *= 100.0
        g_records.append(
            {
                "player_id": int(pid),
                "nst_gsaa": round(_pick_val(gr, "gsaa", default=0.0), 2),
                "nst_hdsv_pct": round(hd_sv, 1),
                "nst_rush_against": int(round(_pick_val(gr, "rush attempts against", default=0.0))),
                "nst_reb_against": int(round(_pick_val(gr, "rebound attempts against", default=0.0))),
                "nst_avg_shot_dist": round(_pick_val(gr, "avg. shot distance", default=0.0), 1),
                "nst_avg_goal_dist": round(_pick_val(gr, "avg. goal distance", default=0.0), 1),
            }
        )

    g_df = pl.DataFrame(g_records) if g_records else pl.DataFrame({"player_id": pl.Series([], dtype=pl.Int64)})
    g_df.write_parquet(season_dir / "nst_goalies.parquet", compression="zstd")
    return sk_df, g_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest NST V6 (SVA 5v5 + Rush/Reb + PP/PK + Goalies)")
    parser.add_argument("--season", default=SEASON_ID)
    args = parser.parse_args()

    sk_df, g_df = fetch_nst_v6(season=args.season)
    print(f"\n[NST V6 — {args.season}] {sk_df.height} patineurs (SVA/PP/PK) + {g_df.height} gardiens indexés")
    if sk_df.height > 0:
        for r in sk_df.filter(pl.col("player_id").is_in([8478402, 8478427, 8477956])).iter_rows(named=True):
            print(
                f"  SK pid={r['player_id']} | HDCF% {r['nst_hdcf_pct']} · PDO {r['nst_pdo']:.3f} · "
                f"iRush/60 {r['nst_irush_60']} · iReb/60 {r['nst_ireb_60']} · "
                f"PP xGF/60 {r['nst_pp_xgf_60']} · PK xGA/60 {r['nst_pk_xga_60']}"
            )
    if g_df.height > 0:
        for r in g_df.head(5).iter_rows(named=True):
            print(
                f"  G  pid={r['player_id']} | GSAA {r['nst_gsaa']:+.1f} · HDSV% {r['nst_hdsv_pct']} · "
                f"RushA {r['nst_rush_against']} · RebA {r['nst_reb_against']}"
            )