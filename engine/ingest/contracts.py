"""Ingestion des contrats NHL (ehlersio/nhl-contracts) — V3.1a avec résolution claims & chaînage extensions."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import io
from pathlib import Path
import re
import statistics
from typing import Any
import unicodedata

import httpx
import polars as pl

from hockey_index.config.constants import DATA_LAKE_DIR, SEASON_ID

RELEASE_BASE = "https://github.com/ehlersio/nhl-contracts/releases/download/contracts"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HockeyIndexPRO/3.1",
    "Accept": "*/*",
}

# Plafond salarial NHL officiel par année de début de saison ($M)
NHL_CAP_BY_START_YEAR: dict[int, float] = {
    2013: 64.3, 2014: 69.0, 2015: 71.4, 2016: 73.0, 2017: 75.0,
    2018: 79.5, 2019: 81.5, 2020: 81.5, 2021: 81.5, 2022: 82.5,
    2023: 83.5, 2024: 88.0, 2025: 95.5, 2026: 104.0, 2027: 113.5,
}
TIER_RANK = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}


def _norm_name(name: str) -> str:
    txt = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", txt.lower())


def _season_tokens(season_id: str) -> set[str]:
    y1 = int(season_id[:4])
    y2 = int(season_id[4:])
    return {season_id, f"{y1}-{y2}", f"{y1}-{str(y2)[-2:]}", str(y1)}


def _season_start_year(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"(20\d{2})", str(val))
    return int(m.group(1)) if m else None


def _parse_signed_date(val: Any) -> tuple[int | None, int | None, str]:
    s = str(val or "").strip()
    m = re.search(r"(20\d{2})-(\d{2})(?:-(\d{2}))?", s)
    if m:
        return int(m.group(1)), int(m.group(2)), s[:10]
    m_y = re.search(r"(20\d{2})", s)
    if m_y:
        return int(m_y.group(1)), None, f"{m_y.group(1)}-07-01"
    return None, None, ""


def _parse_evidence_seasons(evidence: str, term: int | None) -> tuple[int | None, int | None]:
    """Extrait start_y / end_y depuis le texte NHL.com lorsque start_season/end_season sont null."""
    if not evidence:
        return None, None
    txt = evidence.lower()
    sy: int | None = None
    ey: int | None = None

    m_start = re.search(r"(?:begin|start)\w*\s+(?:in|with)?\s*(?:the\s+)?(20\d{2})[-–]\d{2}", txt)
    if m_start:
        sy = int(m_start.group(1))

    m_end = re.search(r"(?:through|thru|until|ending\s+in)\s+(?:the\s+)?(20\d{2})[-–]\d{2}", txt)
    if m_end:
        ey = int(m_end.group(1))

    if sy is None and ey is None and term == 1:
        m_one = re.search(r"(?:for\s+the\s+)(20\d{2})[-–]\d{2}", txt)
        if m_one:
            sy = ey = int(m_one.group(1))

    if sy is None and ey is not None and term and term > 0:
        sy = ey - term + 1
    elif ey is None and sy is not None and term and term > 0:
        ey = sy + term - 1
    return sy, ey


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


def _to_int(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _extract_cap_m(
    cap_raw: Any,
    aav_raw: Any,
    total_raw: Any,
    nhl_sal_raw: Any,
    term: int | None,
    is_elc: bool,
) -> float:
    """Hiérarchie stricte : cap_hit_usd > (nhl_salary si ELC) > aav_usd > total_usd / term_years."""
    cap_m = _to_millions(cap_raw)
    if 0.65 <= cap_m <= 22.0:
        return cap_m

    if is_elc:
        sal_m = _to_millions(nhl_sal_raw)
        if 0.65 <= sal_m <= 1.25:
            return sal_m

    aav_m = _to_millions(aav_raw)
    if 0.65 <= aav_m <= 22.0:
        if is_elc and aav_m > 1.25:
            return 0.95
        return aav_m

    if term and 1 <= term <= 15:
        tot_m = _to_millions(total_raw)
        if tot_m > 0.0:
            avg_m = round(tot_m / term, 3)
            if 0.65 <= avg_m <= 22.0:
                if is_elc and avg_m > 1.25:
                    return 0.95
                return avg_m
    if is_elc:
        return 0.95
    return 0.0


def _consensus_float(vals: list[float]) -> float:
    clean = [v for v in vals if 0.65 <= v <= 22.0]
    if not clean:
        return 0.0
    counts = Counter(round(v, 3) for v in clean)
    top_val, top_n = counts.most_common(1)[0]
    return float(top_val) if top_n >= 2 else float(statistics.median(clean))


def _consensus_int(vals: list[int | None]) -> int | None:
    clean = [v for v in vals if v is not None and v > 0]
    if not clean:
        return None
    counts = Counter(clean)
    top_val, top_n = counts.most_common(1)[0]
    return int(top_val) if top_n >= 2 else int(round(statistics.median(clean)))


def _consensus_str(vals: list[str]) -> str:
    clean = [
        str(v).upper().strip()
        for v in vals
        if v is not None and str(v).upper().strip() not in ("", "NONE", "NAN", "NULL")
    ]
    return Counter(clean).most_common(1)[0][0] if clean else ""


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


def _build_player_name_index(season_dir: Path) -> tuple[dict[str, int], dict[int, str]]:
    name_to_pid: dict[str, int] = {}
    pid_to_name: dict[int, str] = {}
    for fname in ("rosters.parquet", "war_valuations.parquet", "player_meta.parquet"):
        p = season_dir / fname
        if not p.exists():
            continue
        df = pl.read_parquet(p)
        pid_c = _pick_col(df.columns, "player_id", "nhl_id")
        nm_c = _pick_col(df.columns, "name", "full_name", "player_name")
        if not pid_c or not nm_c:
            continue
        for pid, nm in df.select([pid_c, nm_c]).unique().iter_rows():
            if pid is None or not nm:
                continue
            ipid = int(pid)
            s_nm = str(nm).strip()
            pid_to_name.setdefault(ipid, s_nm)
            name_to_pid[_norm_name(s_nm)] = ipid
            if "," in s_nm:
                parts = [x.strip() for x in s_nm.split(",", 1)]
                name_to_pid[_norm_name(f"{parts[1]} {parts[0]}")] = ipid
    return name_to_pid, pid_to_name


def _cap_pct_at_signing(cap_hit_m: float, start_y: int | None) -> float:
    if cap_hit_m <= 0.0 or start_y is None:
        return 0.0
    cap_ref = NHL_CAP_BY_START_YEAR.get(start_y)
    if cap_ref is None:
        cap_ref = 104.0 if start_y >= 2026 else 81.5
    return round(100.0 * cap_hit_m / cap_ref, 1)


def _index_claims(claims_df: pl.DataFrame | None, name_to_pid: dict[str, int]) -> dict[str, dict[str, Any]]:
    """Agrège claims.parquet par contract_key (gère aav_usd, total_usd/term_years, signed_at et evidence)."""
    if claims_df is None or claims_df.height == 0:
        return {}

    buckets: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
    for r in claims_df.iter_rows(named=True):
        ckey = str(r.get("contract_key") or "").strip()
        if not ckey:
            continue
        nm_raw = str(r.get("player_name") or "").strip()
        pid_v = _to_int(r.get("player_id"))
        if pid_v is None and nm_raw:
            pid_v = name_to_pid.get(_norm_name(nm_raw))

        ctype = str(r.get("contract_type") or "").upper().strip()
        is_elc = ("ENTRY" in ctype) or ("ELC" in ctype)
        term = _to_int(r.get("term_years"))
        cap_m = _extract_cap_m(
            r.get("cap_hit_usd"),
            r.get("aav_usd"),
            r.get("total_usd"),
            r.get("nhl_salary_usd"),
            term,
            is_elc,
        )
        sy = _season_start_year(r.get("start_season"))
        ey = _season_start_year(r.get("end_season"))
        if sy is None or ey is None:
            ev_sy, ev_ey = _parse_evidence_seasons(str(r.get("evidence") or ""), term)
            sy = sy or ev_sy
            ey = ey or ev_ey

        b = buckets[ckey]
        if pid_v:
            b["pid"].append(pid_v)
        if nm_raw:
            b["name"].append(nm_raw)
        if cap_m > 0.0:
            b["cap"].append(cap_m)
        if term and term > 0:
            b["term"].append(term)
        if sy:
            b["sy"].append(sy)
        if ey:
            b["ey"].append(ey)
        if ctype:
            b["ctype"].append(ctype)
        if r.get("signed_at"):
            b["signed_at"].append(str(r.get("signed_at")))
        if r.get("signing_date_stated") is not None:
            b["stated"].append(bool(r.get("signing_date_stated")))
        tier = str(r.get("confidence_tier") or "E").upper().strip()[:1]
        b["tier"].append(TIER_RANK.get(tier, 1))
        b["n_claims"].append(1)

    resolved: dict[str, dict[str, Any]] = {}
    for ckey, b in buckets.items():
        term = _consensus_int(b["term"])
        sy = _consensus_int(b["sy"])
        ey = _consensus_int(b["ey"])
        if ey is None and sy is not None and term is not None:
            ey = sy + term - 1
        elif sy is None and ey is not None and term is not None:
            sy = ey - term + 1
        ctype = _consensus_str(b["ctype"])
        signed_dates = sorted([s for s in b["signed_at"] if s])
        resolved[ckey] = {
            "contract_key": ckey,
            "pid": _consensus_int(b["pid"]),
            "name": b["name"][0] if b["name"] else "",
            "cap_hit_m": _consensus_float(b["cap"]),
            "term": term,
            "start_y": sy,
            "end_y": ey,
            "signed_at": signed_dates[0] if signed_dates else "",
            "signing_date_stated": any(b["stated"]),
            "ctype": ctype,
            "is_elc": ("ENTRY" in ctype) or ("ELC" in ctype),
            "expiry_status": "",
            "clause": "",
            "tier_rank": max(b["tier"]) if b["tier"] else 1,
            "n_sources": len(b["n_claims"]),
            "from_contracts": False,
        }
    return resolved


def _infer_missing_seasons_for_player(contracts_list: list[dict[str, Any]]) -> None:
    """Infère start_y/end_y pour les extensions/contrats sans start_season en les chaînant chronologiquement."""
    def _sort_key(c: dict[str, Any]) -> tuple[int, str]:
        sig_y, _, sig_iso = _parse_signed_date(c.get("signed_at"))
        y_ord = c["start_y"] if c.get("start_y") is not None else (sig_y or 2099)
        return (y_ord, sig_iso or "9999-99-99")

    contracts_list.sort(key=_sort_key)
    known_end_years: list[int] = []

    for c in contracts_list:
        sy = c.get("start_y")
        ey = c.get("end_y")
        term = c.get("term")

        if sy is None and ey is not None and term:
            sy = ey - term + 1
        elif ey is None and sy is not None and term:
            ey = sy + term - 1

        if sy is None and term and term > 0:
            sig_y, sig_m, _ = _parse_signed_date(c.get("signed_at"))
            if sig_y is not None:
                m = sig_m or 7
                ctype = str(c.get("ctype") or "").upper()
                is_elc = bool(c.get("is_elc", False))
                prev_end = max(known_end_years) if known_end_years else None

                # Chaînage sur contrat actif précédent (ex: Kaprizov signé 2025-09-30 avec fin 2025-26 -> début 2026-27)
                if prev_end is not None and ((m >= 7 and prev_end >= sig_y) or (m <= 6 and prev_end >= sig_y - 1)):
                    sy = prev_end + 1
                elif m >= 7:
                    sy = sig_y
                elif "EXTENSION" in ctype:
                    sy = sig_y
                elif m <= 4 and (is_elc or term == 1):
                    sy = sig_y - 1
                else:
                    sy = sig_y
                ey = sy + term - 1

        c["start_y"] = sy
        c["end_y"] = ey
        if ey is not None:
            known_end_years.append(ey)


def fetch_nhl_contracts(season: str = SEASON_ID) -> pl.DataFrame:
    season_dir = DATA_LAKE_DIR / season
    season_dir.mkdir(parents=True, exist_ok=True)
    target_year = int(season[:4])
    tokens = _season_tokens(season)
    name_to_pid, pid_to_name = _build_player_name_index(season_dir)

    with httpx.Client(timeout=45.0, follow_redirects=True, headers=HEADERS) as client:
        contracts_df = _download_table(client, "contracts")
        seasons_df = _download_table(client, "contract_seasons")
        claims_df = _download_table(client, "claims")

    claims_by_ckey = _index_claims(claims_df, name_to_pid)

    # 1. Indexer contract_seasons par contract_key (cap_hit exact + clause de la saison cible)
    season_row_by_ckey: dict[str, dict[str, Any]] = {}
    rem_years_by_ckey: dict[str, int] = {}
    min_year_by_ckey: dict[str, int] = {}
    max_year_by_ckey: dict[str, int] = {}

    if seasons_df is not None and seasons_df.height > 0:
        for r in seasons_df.iter_rows(named=True):
            ckey = str(r.get("contract_key") or "").strip()
            if not ckey:
                continue
            sv_str = str(r.get("season") or "").strip()
            sy_row = _season_start_year(sv_str)
            if sy_row is not None:
                if ckey not in min_year_by_ckey or sy_row < min_year_by_ckey[ckey]:
                    min_year_by_ckey[ckey] = sy_row
                if sy_row >= target_year:
                    rem_years_by_ckey[ckey] = rem_years_by_ckey.get(ckey, 0) + 1
                    if sy_row > max_year_by_ckey.get(ckey, 0):
                        max_year_by_ckey[ckey] = sy_row

            if sv_str in tokens or sy_row == target_year:
                cap_s = _extract_cap_m(r.get("cap_hit_usd"), r.get("aav_usd"), None, r.get("base_salary_usd"), 1, False)
                clause_s = str(r.get("clause") or "").upper().strip()
                if clause_s in ("NONE", "NAN", "NULL"):
                    clause_s = ""
                season_row_by_ckey[ckey] = {"cap_hit_m": cap_s, "clause": clause_s[:16]}

    # 2. Fusionner contracts.parquet + claims.parquet dans un registre unifié par contract_key
    unified_by_ckey: dict[str, dict[str, Any]] = {}

    if contracts_df is not None and contracts_df.height > 0:
        for r in contracts_df.iter_rows(named=True):
            if bool(r.get("bought_out")):
                continue
            ckey = str(r.get("contract_key") or "").strip()
            cl = claims_by_ckey.get(ckey, {})

            nm_raw = str(r.get("player_name") or cl.get("name") or "").strip()
            pid = _to_int(r.get("player_id")) or cl.get("pid")
            if pid is None and nm_raw:
                pid = name_to_pid.get(_norm_name(nm_raw))
            if not pid:
                continue

            ctype = str(r.get("contract_type") or cl.get("ctype") or "").upper().strip()
            is_elc = ("ENTRY" in ctype) or ("ELC" in ctype)
            term = _to_int(r.get("term_years")) or cl.get("term")

            cap_m = _extract_cap_m(
                r.get("cap_hit_usd"),
                r.get("aav_usd"),
                r.get("total_usd"),
                r.get("nhl_salary_usd"),
                term,
                is_elc,
            )
            if cap_m <= 0.0:
                cap_m = float(cl.get("cap_hit_m") or 0.0)
            if cap_m <= 0.0 and ckey in season_row_by_ckey:
                cap_m = float(season_row_by_ckey[ckey]["cap_hit_m"] or 0.0)

            sy = _season_start_year(r.get("start_season")) or cl.get("start_y") or min_year_by_ckey.get(ckey)
            ey = (
                _season_start_year(r.get("end_season"))
                or _season_start_year(r.get("end_season_signed"))
                or cl.get("end_y")
                or max_year_by_ckey.get(ckey)
            )
            exp_status = str(r.get("expiry_status") or "").upper().strip()
            if exp_status not in ("UFA", "RFA", "ELC"):
                exp_status = "UFA" if "UFA" in exp_status else ("RFA" if "RFA" in exp_status else "")

            tier_ch = str(r.get("best_tier") or "E").upper().strip()[:1]
            s_extra = season_row_by_ckey.get(ckey, {})
            unified_by_ckey[ckey or f"pid_{pid}_{sy}_{cap_m}"] = {
                "contract_key": ckey,
                "pid": int(pid),
                "name": nm_raw or pid_to_name.get(int(pid), ""),
                "cap_hit_m": float(s_extra.get("cap_hit_m") or cap_m),
                "term": term,
                "start_y": sy,
                "end_y": ey,
                "signed_at": str(r.get("signed_at") or cl.get("signed_at") or ""),
                "ctype": ctype,
                "is_elc": is_elc,
                "expiry_status": "ELC" if is_elc else (exp_status or "UFA"),
                "clause": str(s_extra.get("clause") or ""),
                "tier_rank": max(TIER_RANK.get(tier_ch, 1), int(cl.get("tier_rank", 1))),
                "n_sources": max(int(r.get("n_sources") or 1), int(cl.get("n_sources", 1))),
                "from_contracts": True,
                "in_target_season_table": ckey in season_row_by_ckey,
            }

    # Ajouter les contract_key présents uniquement dans claims.parquet
    for ckey, cl in claims_by_ckey.items():
        if ckey in unified_by_ckey or not cl.get("pid") or cl.get("cap_hit_m", 0.0) <= 0.0:
            continue
        s_extra = season_row_by_ckey.get(ckey, {})
        unified_by_ckey[ckey] = {
            **cl,
            "pid": int(cl["pid"]),
            "name": cl["name"] or pid_to_name.get(int(cl["pid"]), ""),
            "cap_hit_m": float(s_extra.get("cap_hit_m") or cl["cap_hit_m"]),
            "expiry_status": "ELC" if cl["is_elc"] else "UFA",
            "clause": str(s_extra.get("clause") or ""),
            "in_target_season_table": ckey in season_row_by_ckey,
        }

    # 3. Chaîner les contrats par joueur pour déduire les saisons manquantes (extensions récentes)
    by_pid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec in unified_by_ckey.values():
        if rec["cap_hit_m"] > 0.0:
            by_pid[rec["pid"]].append(rec)

    records_by_pid: dict[int, dict[str, Any]] = {}
    for pid, clist in by_pid.items():
        _infer_missing_seasons_for_player(clist)
        active = [
            c for c in clist
            if not (c.get("start_y") is not None and c["start_y"] > target_year)
            and not (c.get("end_y") is not None and c["end_y"] < target_year)
            and (
                (c.get("start_y") is not None and c.get("end_y") is not None and c["start_y"] <= target_year <= c["end_y"])
                or c.get("in_target_season_table")
            )
        ]
        if not active:
            continue

        # Choisir le meilleur contrat actif pour target_year (priorité : table saison > contracts > tier > date récente)
        active.sort(
            key=lambda c: (
                int(c.get("in_target_season_table", False)),
                int(c.get("from_contracts", False)),
                int(not c.get("is_elc", False)),
                int(c.get("tier_rank", 1)),
                str(c.get("signed_at") or ""),
                float(c.get("cap_hit_m", 0.0)),
            ),
            reverse=True,
        )
        best = active[0]
        ckey = best["contract_key"]
        sy = int(best["start_y"]) if best.get("start_y") is not None else target_year
        ey = int(best["end_y"]) if best.get("end_y") is not None else target_year
        yl = max(rem_years_by_ckey.get(ckey, 0), max(1, ey - target_year + 1))
        last_sy = max(max_year_by_ckey.get(ckey, 0), ey)
        cap_m = round(float(best["cap_hit_m"]), 2)

        records_by_pid[pid] = {
            "player_id": int(pid),
            "name": best["name"] or pid_to_name.get(int(pid), ""),
            "cap_hit_m": cap_m,
            "years_left": int(max(1, yl)),
            "start_year": sy,
            "cap_pct_at_signing": _cap_pct_at_signing(cap_m, sy),
            "expiry_year": int(last_sy) + 1,
            "expiry_status": "ELC" if best["is_elc"] else (best.get("expiry_status") or "UFA"),
            "is_elc": bool(best["is_elc"]),
            "clause": str(best.get("clause") or "")[:16],
        }

    # 4. Override manuel local éventuel : data_lake/contracts_override.csv
    override_path = DATA_LAKE_DIR / "contracts_override.csv"
    if override_path.exists():
        odf = pl.read_csv(override_path, ignore_errors=True)
        for r in odf.iter_rows(named=True):
            pid = _to_int(r.get("player_id")) or name_to_pid.get(_norm_name(str(r.get("name") or "")))
            if not pid:
                continue
            cap_m = round(_to_millions(r.get("cap_hit_m")), 2)
            sy = _to_int(r.get("start_year")) or target_year
            records_by_pid[pid] = {
                "player_id": int(pid),
                "name": str(r.get("name") or pid_to_name.get(int(pid), "")),
                "cap_hit_m": cap_m,
                "years_left": int(r.get("years_left") or 1),
                "start_year": sy,
                "cap_pct_at_signing": _cap_pct_at_signing(cap_m, sy),
                "expiry_year": int(r.get("expiry_year") or (target_year + 1)),
                "expiry_status": str(r.get("expiry_status") or "UFA").upper(),
                "is_elc": str(r.get("expiry_status") or "").upper() == "ELC",
                "clause": str(r.get("clause") or "").upper()[:16],
            }

    if records_by_pid:
        out_df = pl.DataFrame(list(records_by_pid.values())).sort("cap_hit_m", descending=True)
    else:
        out_df = pl.DataFrame(
            schema={
                "player_id": pl.Int64,
                "name": pl.Utf8,
                "cap_hit_m": pl.Float64,
                "years_left": pl.Int32,
                "start_year": pl.Int32,
                "cap_pct_at_signing": pl.Float64,
                "expiry_year": pl.Int32,
                "expiry_status": pl.Utf8,
                "is_elc": pl.Boolean,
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
    print(f"\n[NHL Contracts · {args.season}] {df.height} contrats actifs indexés -> cap_hits.parquet")
    for r in df.head(12).iter_rows(named=True):
        print(
            f"  {r['name']:22s} | Cap ${r['cap_hit_m']:5.2f}M ({r['cap_pct_at_signing']:4.1f}% @ {r['start_year']}) "
            f"| {r['years_left']} yr(s) -> {r['expiry_status']} {r['expiry_year']} {r['clause']}"
        )