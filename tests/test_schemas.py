import math
import pytest
from pydantic import ValidationError

from engine.config import NHL_TEAMS
from engine.schemas import BracketSeries, EdgeMetric, PlayoffArtifact, TeamProjection


def _dummy_team(code: str, cup_pct: float, lotto_pct: float, idx: int) -> TeamProjection:
    meta = NHL_TEAMS[code]
    return TeamProjection(
        team=code,
        name=meta["name"],
        conf=meta["conf"],
        div=meta["div"],
        seed=f"{meta['div']}1",
        in_playoffs=idx < 16,
        gp=30,
        rec="15-12-3",
        pts=33,
        proj_pts=92.4,
        pts_p10=83,
        pts_p90=102,
        xgf_pct=50.5,
        po_pct=55.0,
        div_pct=12.5,
        cf_pct=10.0,
        cup_pct=cup_pct,
        lotto1_pct=lotto_pct,
        sos_rank=idx + 1,
    )


def _dummy_series() -> list[BracketSeries]:
    codes = list(NHL_TEAMS.keys())
    return [
        BracketSeries(
            conf="E" if i < 4 else "W",
            pod="POD",
            matchup_tag="A1 vs WC2",
            high_team=codes[i * 2],
            high_seed="A1",
            low_team=codes[i * 2 + 1],
            low_seed="WC2",
            high_win_pct=60.0,
            exp_games=5.8,
        )
        for i in range(8)
    ]


def test_config_has_exact_32_teams():
    assert len(NHL_TEAMS) == 32
    assert sum(1 for v in NHL_TEAMS.values() if v["conf"] == "E") == 16
    assert sum(1 for v in NHL_TEAMS.values() if v["conf"] == "W") == 16


def test_playoff_artifact_valid():
    teams = [_dummy_team(c, 100.0 / 32, 100.0 / 32, i) for i, c in enumerate(NHL_TEAMS)]
    art = PlayoffArtifact(
        season="20262027",
        updated_utc="2026-12-12T18:00:00Z",
        simulations=10_000,
        east_cutoff_pts=95.0,
        west_cutoff_pts=94.5,
        teams=teams,
        round1_bracket=_dummy_series(),
    )
    assert len(art.teams) == 32


def test_playoff_artifact_rejects_bad_cup_sum():
    teams = [_dummy_team(c, 5.0, 100.0 / 32, i) for i, c in enumerate(NHL_TEAMS)]
    with pytest.raises(ValidationError, match="cup_pct sum"):
        PlayoffArtifact(
            season="20262027",
            updated_utc="2026-12-12T18:00:00Z",
            simulations=10_000,
            east_cutoff_pts=95.0,
            west_cutoff_pts=94.5,
            teams=teams,
            round1_bracket=_dummy_series(),
        )


def test_strict_model_rejects_nan():
    with pytest.raises(ValidationError):
        _dummy_team("BOS", math.nan, 0.0, 0)
    with pytest.raises(ValidationError, match="finite"):
        EdgeMetric(value=math.nan, rank=1, pct=50)