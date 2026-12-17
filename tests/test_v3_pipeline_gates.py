"""Tests unitaires V3.4 : verrou multi-saisons et Quality Gate anti-régression / anti-fuite."""

from __future__ import annotations

from pathlib import Path
import pytest

from engine.build_artifacts import resolve_training_seasons, validate_v34_gates


def _healthy_benchmark() -> dict:
    return {
        "xg": {"auc_flurry": 0.7776, "log_loss_flurry": 0.22245, "cal_ratio": 1.028},
        "rapm": {"xg_net": {"median_se": 0.1387}},
        "contracts": {"qualified_pct": 98.5, "future_start_leaks": 0},
    }


def test_v34_gates_pass_on_healthy_benchmark() -> None:
    assert validate_v34_gates(_healthy_benchmark(), require_multi_season=True) == []


def test_v34_gates_block_xg_leakage_mono_rapm_and_contract_leaks() -> None:
    bad = _healthy_benchmark()
    bad["xg"]["auc_flurry"] = 0.9450
    bad["rapm"]["xg_net"]["median_se"] = 0.1850
    bad["contracts"]["future_start_leaks"] = 2

    errs = validate_v34_gates(bad, require_multi_season=True)
    assert len(errs) == 3
    assert any("fuite" in e.lower() for e in errs)
    assert any("rapm" in e.lower() for e in errs)
    assert any("contrats futurs" in e.lower() for e in errs)


def test_resolve_training_seasons_enforces_multi_season_lock(tmp_path: Path) -> None:
    (tmp_path / "20262027").mkdir()
    with pytest.raises(FileNotFoundError):
        resolve_training_seasons(
            target_season="20262027",
            history_seasons=["20242025", "20252026"],
            require_multi_season=True,
            data_lake_dir=tmp_path,
        )