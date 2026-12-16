from __future__ import annotations

import argparse
import io
import re
import unicodedata
from pathlib import Path
from typing import Any

import httpx
import polars as pl

from engine.config import DATA_LAKE_DIR, SEASON_ID

RELEASE_BASE = "https://github.com/ehlersio/nhl-contracts/releases/download/contracts"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HockeyIndexPRO/1.0",
    "Accept": "*/*",
}


def _norm_name(name: str) -> str:
    txt = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", txt.lower())


def _season_tokens(season_id: str) -> set[str]:
    y1 = int(season_id[:4])
    y2 = int(season_id[4:])
    return {
        season_id,
        f"{y1}-{y2}",
        f"{y1}-{str(y2)[-2:]}",
        str(y1),
    }


def _season_start_year(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"(20\d{2})", str(val))
    return int(m.group(1)) if m else None


def _pick_col(cols: list[str], *candidates: str) -> str | None:
    low_map = {c.lower(): c for c in cols}
    for cand in candidates:
        if cand.lower() in low_map:
            return low_map[cand.lower()]
    return None


def _to_millions(val: Any) -> float:
    if val is None:
        return 0.0
    try:
        num = float(str(val).replace("$", "").replace(",", "").strip())
    except ValueError:
        return 0.0
    if num <= 0:
        return 0.0
    return round(num / 1_000_000.0, 3) if num > 1000.0 else round(num, 3)


def _download_table(client: httpx.Client, stem: str) -> pl.DataFrame | None:
    for ext in ("parquet", "csv"):
        url = f"{RELEASE_BASE}/{stem}.{ext}"
        try:
            r = client.get(url)
            if r.status_code == 200 and len(r.content) > 200:
                if ext == "parquet":
                    return pl.read_parquet(io.BytesIO(r.content))
                return pl.read_csv(io.BytesIO(r.content), infer_schema_length=5000, ignore_errors=True)
        except Exception:
            continue
    return None


def _build_player_name_index(season_dir: Path) -> dict[str, int]:
    name_to_pid: dict[str, int] = {}
    rosters_path = season_dir / "rosters.parquet"
    if rosters_path.exists():
        rdf = pl.read_parquet(rosters_path).select(["player_id", "name"]).unique()
        for pid, nm in rdf.iter_rows():
            if pid is not None and nm:
                name_to_pid[_norm_name(str(nm))] = int(pid)
    return name_to_pid


def fetch_nhl_contracts(season: str = SEASON_ID) -> pl.DataFrame:
    season_dir = DATA_LAKE_DIR / season
    season_dir.mkdir(parents=True, exist_ok=True)
    target_year = int(season[:4])
    tokens = _season_tokens(season)
    name_to_pid = _build_player_name_index(season_dir)

    with httpx.Client(timeout=35.0, follow_redirects=True, headers=HEADERS) as client:
        contracts_df = _download_table(client, "contracts")
        seasons_df = _download_table(client, "contract_seasons")

    records_by_pid: dict[int, dict[str, Any]] = {}

    if contracts_df is not None and contracts_df.height > 0:
        c_cols = contracts_df.columns
        c_id = _pick_col(c_cols, "contract_id", "id")
        c_pid = _pick_col(c_cols, "player_id", "nhl_player_id", "nhl_id")
        c_name = _pick_col(c_cols, "player_name", "player", "name", "full_name")
        c_cap = _pick_col(c_cols, "cap_hit", "aav", "cap_hit_usd")
        c_exp = _pick_col(c_cols, "expiry_status", "expiry", "end_status")
        c_type = _pick_col(c_cols, "contract_type", "type")
        c_start = _pick_col(c_cols, "start_season", "first_season")
        c_end = _pick_col(c_cols, "end_season", "last_season", "expiry_year")
        c_term = _pick_col(c_cols, "term", "years", "length")
        c_clause = _pick_col(c_cols, "clause", "clauses", "trade_clause")

        meta_by_cid: dict[str, dict[str, Any]] = {}
        for r in contracts_df.iter_rows(named=True):
            pid_val = r.get(c_pid) if c_pid else None
            pid: int | None = None
            if pid_val is not None:
                try:
                    pid = int(float(pid_val))
                except (TypeError, ValueError):
                    pid = None
            if pid is None and c_name and r.get(c_name):
                pid = name_to_pid.get(_norm_name(str(r[c_name])))

            sy = _season_start_year(r.get(c_start)) if c_start else None
            ey = _season_start_year(r.get(c_end)) if c_end else None
            term = int(float(r[c_term])) if (c_term and r.get(c_term) is not None) else None
            if ey is None and sy is not None and term is not None:
                ey = sy + term - 1

            exp_status = str(r.get(c_exp) or "").upper().strip()
            ctype = str(r.get(c_type) or "").upper().strip()
            if "ENTRY" in ctype or "ELC" in ctype:
                exp_status = exp_status or "RFA"
            if exp_status not in ("UFA", "RFA", "ELC"):
                exp_status = "UFA" if "UFA" in exp_status else ("RFA" if "RFA" in exp_status else "")

            info = {
                "pid": pid,
                "cap_hit_m": _to_millions(r.get(c_cap)) if c_cap else 0.0,
                "start_y": sy,
                "end_y": ey,
                "expiry_status": exp_status,
                "is_elc": ("ENTRY" in ctype or "ELC" in ctype),
                "clause": str(r.get(c_clause) or "").upper().strip()[:16],
            }
            if c_id and r.get(c_id) is not None:
                meta_by_cid[str(r[c_id])] = info

            # Fallback direct depuis contracts si la saison courante tombe dans [start_y, end_y]
            if pid and info["cap_hit_m"] > 0 and sy is not None and ey is not None and sy <= target_year <= ey:
                years_left = max(1, ey - target_year + 1)
                records_by_pid[pid] = {
                    "player_id": pid,
                    "cap_hit_m": round(info["cap_hit_m"], 2),
                    "years_left": years_left,
                    "expiry_year": ey + 1,
                    "expiry_status": "ELC" if info["is_elc"] else (info["expiry_status"] or "UFA"),
                    "clause": info["clause"],
                }

        # Priorité aux lignes exactes par saison dans contract_seasons (cap_hit + clauses de la saison 2026-27)
        if seasons_df is not None and seasons_df.height > 0:
            s_cols = seasons_df.columns
            s_cid = _pick_col(s_cols, "contract_id", "id")
            s_pid = _pick_col(s_cols, "player_id", "nhl_player_id")
            s_name = _pick_col(s_cols, "player_name", "player", "name")
            s_season = _pick_col(s_cols, "season", "season_id", "year")
            s_cap = _pick_col(s_cols, "cap_hit", "aav", "cap_hit_usd")
            s_clause = _pick_col(s_cols, "clause", "clause_label", "trade_clause")

            # Compter le nombre de saisons restantes par contract_id (>= target_year)
            rem_years_by_cid: dict[str, int] = {}
            max_year_by_cid: dict[str, int] = {}
            if s_cid and s_season:
                for cid_v, sv in seasons_df.select([s_cid, s_season]).iter_rows():
                    if cid_v is None:
                        continue
                    sy = _season_start_year(sv)
                    if sy is not None and sy >= target_year:
                        k = str(cid_v)
                        rem_years_by_cid[k] = rem_years_by_cid.get(k, 0) + 1
                        if sy > max_year_by_cid.get(k, 0):
                            max_year_by_cid[k] = sy

            if s_season:
                for r in seasons_df.iter_rows(named=True):
                    sv_str = str(r.get(s_season) or "").strip()
                    if sv_str not in tokens and _season_start_year(sv_str) != target_year:
                        continue
                    cid_key = str(r.get(s_cid)) if (s_cid and r.get(s_cid) is not None) else ""
                    cm = meta_by_cid.get(cid_key, {})

                    pid = cm.get("pid")
                    if pid is None and s_pid and r.get(s_pid) is not None:
                        try:
                            pid = int(float(r[s_pid]))
                        except (TypeError, ValueError):
                            pid = None
                    if pid is None and s_name and r.get(s_name):
                        pid = name_to_pid.get(_norm_name(str(r[s_name])))
                    if not pid:
                        continue

                    cap_m = _to_millions(r.get(s_cap)) if s_cap else 0.0
                    if cap_m <= 0:
                        cap_m = float(cm.get("cap_hit_m") or 0.0)
                    if cap_m <= 0:
                        continue

                    yl = rem_years_by_cid.get(cid_key) or (
                        max(1, int(cm["end_y"]) - target_year + 1) if cm.get("end_y") else 1
                    )
                    last_sy = max_year_by_cid.get(cid_key) or cm.get("end_y") or target_year
                    clause_v = str((r.get(s_clause) if s_clause else None) or cm.get("clause") or "").upper().strip()
                    if clause_v in ("NONE", "NAN", "NULL"):
                        clause_v = ""
                    exp_s = "ELC" if cm.get("is_elc") else (str(cm.get("expiry_status") or "") or "UFA")

                    records_by_pid[pid] = {
                        "player_id": int(pid),
                        "cap_hit_m": round(cap_m, 2),
                        "years_left": int(max(1, yl)),
                        "expiry_year": int(last_sy) + 1,
                        "expiry_status": exp_s,
                        "clause": clause_v[:16],
                    }

    # Fusion d'un éventuel override manuel local : data_lake/contracts_override.csv
    # Colonnes : player_id (ou name), cap_hit_m, years_left, expiry_year, expiry_status, clause
    override_path = DATA_LAKE_DIR / "contracts_override.csv"
    if override_path.exists():
        odf = pl.read_csv(override_path, ignore_errors=True)
        for r in odf.iter_rows(named=True):
            pid = int(r["player_id"]) if r.get("player_id") else name_to_pid.get(_norm_name(str(r.get("name") or "")))
            if not pid:
                continue
            records_by_pid[pid] = {
                "player_id": int(pid),
                "cap_hit_m": round(_to_millions(r.get("cap_hit_m")), 2),
                "years_left": int(r.get("years_left") or 1),
                "expiry_year": int(r.get("expiry_year") or (target_year + 1)),
                "expiry_status": str(r.get("expiry_status") or "UFA").upper(),
                "clause": str(r.get("clause") or "").upper()[:16],
            }

    if records_by_pid:
        out_df = pl.DataFrame(list(records_by_pid.values())).sort("cap_hit_m", descending=True)
    else:
        out_df = pl.DataFrame(
            schema={
                "player_id": pl.Int64,
                "cap_hit_m": pl.Float64,
                "years_left": pl.Int32,
                "expiry_year": pl.Int32,
                "expiry_status": pl.Utf8,
                "clause": pl.Utf8,
            }
        )

    out_path = season_dir / "cap_hits.parquet"
    out_df.write_parquet(out_path, compression="zstd")
    return out_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch NHL player contracts & cap hits into cap_hits.parquet")
    parser.add_argument("--season", default=SEASON_ID, help="Saison cible (ex: 20262027)")
    args = parser.parse_args()

    df = fetch_nhl_contracts(season=args.season)
    print(f"\n[NHL Contracts — {args.season}] {df.height} contrats actifs indexés -> cap_hits.parquet")
    if df.height > 0:
        rosters_p = DATA_LAKE_DIR / args.season / "rosters.parquet"
        nm_map = {}
        if rosters_p.exists():
            for pid, nm in pl.read_parquet(rosters_p).select(["player_id", "name"]).unique().iter_rows():
                nm_map[int(pid)] = str(nm)
        for r in df.head(10).iter_rows(named=True):
            nm = nm_map.get(int(r["player_id"]), f"pid={r['player_id']}")
            print(
                f"  {nm:22s} | Cap ${r['cap_hit_m']:5.2f}M | {r['years_left']} yr(s) left -> "
                f"{r['expiry_status']} {r['expiry_year']} {r['clause']}"
            )