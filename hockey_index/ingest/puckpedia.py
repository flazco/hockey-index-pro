"""Chargement des contrats PuckPedia et crosswalk robuste (ID -> nom -> nom inversé -> nom+club)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from hockey_index.ingest.nationality import normalize_player_key


@dataclass(frozen=True)
class ContractRecord:
    cap_hit_m: float
    cap_hit_net_m: float
    years_left: int
    expiry_year: int
    expiry_status: str
    clause: str
    is_elc: bool
    matched_by: str


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(round(float(val))) if val is not None else default
    except (TypeError, ValueError):
        return default


def _to_record(row: dict[str, Any], matched_by: str) -> ContractRecord:
    cap_m = round(max(0.0, _safe_float(row.get("cap_hit_m"))), 2)
    cap_net = round(max(0.0, _safe_float(row.get("cap_hit_net_m"), cap_m)), 2)
    return ContractRecord(
        cap_hit_m=cap_m,
        cap_hit_net_m=cap_net if cap_net > 0 else cap_m,
        years_left=max(0, _safe_int(row.get("years_left"))),
        expiry_year=max(0, _safe_int(row.get("expiry_year"))),
        expiry_status=str(row.get("expiry_status") or "").strip().upper(),
        clause=str(row.get("clause") or "").strip().upper(),
        is_elc=bool(row.get("is_elc", False)),
        matched_by=matched_by,
    )


class ContractCrosswalk:
    """Table de correspondance contractuelle sans dépendance au format de nom."""

    def __init__(self, season_dir: Path) -> None:
        self._by_pid: dict[int, dict[str, Any]] = {}
        self._by_norm: dict[str, dict[str, Any]] = {}
        self._by_last_team: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._war_fallback: dict[int, float] = {}
        self._load_parquet(season_dir / "cap_hits.parquet")
        self._load_overrides(season_dir / "contract_overrides.json")
        self._load_war_fallback(season_dir / "war_valuations.parquet")

    def _index_row(self, row: dict[str, Any], name_raw: str, team_raw: str) -> None:
        pid = row.get("player_id") or row.get("nhl_id")
        if pid is not None:
            self._by_pid[int(pid)] = row

        if name_raw:
            self._by_norm[normalize_player_key(name_raw)] = row
            if "," in name_raw:
                parts = [p.strip() for p in name_raw.split(",", 1)]
                self._by_norm[normalize_player_key(f"{parts[1]} {parts[0]}")] = row
            tokens = name_raw.replace(",", " ").split()
            if len(tokens) >= 2:
                self._by_norm[normalize_player_key(f"{tokens[-1]} {tokens[0]}")] = row
                last_k = normalize_player_key(tokens[-1])
                tm = str(team_raw or "").strip().upper()
                if last_k and tm:
                    self._by_last_team.setdefault((last_k, tm), []).append(row)

    def _load_parquet(self, path: Path) -> None:
        if not path.exists():
            return
        df = pl.read_parquet(path)
        cols = set(df.columns)
        nm_col = next((c for c in ("name", "player", "player_name", "full_name") if c in cols), None)
        tm_col = next((c for c in ("team", "team_code", "club") if c in cols), None)
        for r in df.iter_rows(named=True):
            if _safe_float(r.get("cap_hit_m")) <= 0.0:
                continue
            self._index_row(
                r,
                str(r.get(nm_col) or "") if nm_col else "",
                str(r.get(tm_col) or "") if tm_col else "",
            )

    def _load_overrides(self, path: Path) -> None:
        if not path.exists():
            return
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = raw if isinstance(raw, list) else raw.get("contracts", [])
        for r in entries:
            if isinstance(r, dict) and _safe_float(r.get("cap_hit_m")) > 0.0:
                self._index_row(r, str(r.get("name") or ""), str(r.get("team") or ""))

    def _load_war_fallback(self, path: Path) -> None:
        if not path.exists():
            return
        df = pl.read_parquet(path)
        if "player_id" not in df.columns or "cap_hit_m" not in df.columns:
            return
        for r in df.select(["player_id", "cap_hit_m"]).iter_rows():
            val = _safe_float(r[1])
            if r[0] is not None and val > 0.0:
                self._war_fallback[int(r[0])] = round(val, 2)

    def resolve(self, nhl_id: int, full_name: str, team_code: str) -> ContractRecord:
        """Résout un contrat par ordre de fiabilité strict."""
        if nhl_id in self._by_pid:
            return _to_record(self._by_pid[nhl_id], "nhl_id")

        norm = normalize_player_key(full_name)
        if norm in self._by_norm:
            return _to_record(self._by_norm[norm], "norm_name")

        tokens = full_name.strip().split()
        if tokens:
            last_k = normalize_player_key(tokens[-1])
            cands = self._by_last_team.get((last_k, team_code.upper()), [])
            if len(cands) == 1:
                return _to_record(cands[0], "last_team")

        if nhl_id in self._war_fallback:
            cap_v = self._war_fallback[nhl_id]
            return ContractRecord(cap_v, cap_v, 1, 0, "", "", False, "war_fallback")

        return ContractRecord(0.0, 0.0, 0, 0, "", "", False, "missing")