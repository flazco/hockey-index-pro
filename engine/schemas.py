from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from engine.config import NHL_TEAMS


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )


# --- 1. PLAYOFFS, SEEDING & BO7 BRACKET ---
class TeamProjection(StrictModel):
    team: str = Field(min_length=3, max_length=3)
    name: str
    conf: Literal["E", "W"]
    div: Literal["A", "M", "C", "P"]
    seed: str                          # A1..M3, WC1, WC2, ou code div si hors cut
    in_playoffs: bool
    gp: int = Field(ge=0, le=84)
    rec: str
    pts: int = Field(ge=0)
    proj_pts: float = Field(ge=20.0, le=155.0)
    pts_p10: int = Field(ge=10, le=160)
    pts_p90: int = Field(ge=10, le=168)
    xgf_pct: float = Field(ge=30.0, le=70.0)
    po_pct: float = Field(ge=0.0, le=100.0)
    div_pct: float = Field(ge=0.0, le=100.0)
    cf_pct: float = Field(ge=0.0, le=100.0)
    cup_pct: float = Field(ge=0.0, le=100.0)
    lotto1_pct: float = Field(ge=0.0, le=100.0)
    sos_rank: int = Field(ge=1, le=32)

    @field_validator("team")
    @classmethod
    def valid_team_code(cls, v: str) -> str:
        if v not in NHL_TEAMS:
            raise ValueError(f"Unknown NHL team code: {v}")
        return v


class BracketSeries(StrictModel):
    conf: Literal["E", "W"]
    pod: str
    matchup_tag: str                   # ex: "M1 vs WC2"
    high_team: str
    high_seed: str
    low_team: str
    low_seed: str
    high_win_pct: float = Field(ge=1.0, le=99.0)
    exp_games: float = Field(ge=4.0, le=7.0)


class PlayoffArtifact(StrictModel):
    season: str
    updated_utc: str
    simulations: int = Field(ge=1000)
    east_cutoff_pts: float
    west_cutoff_pts: float
    teams: list[TeamProjection]
    round1_bracket: list[BracketSeries]

    @model_validator(mode="after")
    def verify_league_invariants(self) -> "PlayoffArtifact":
        codes = {t.team for t in self.teams}
        if len(self.teams) != 32 or codes != set(NHL_TEAMS.keys()):
            raise ValueError(f"Expected exact 32 NHL teams, got {len(self.teams)}")
        cup_sum = sum(t.cup_pct for t in self.teams)
        if not (98.5 <= cup_sum <= 101.5):
            raise ValueError(f"cup_pct sum out of bounds: {cup_sum:.2f}%")
        lotto_sum = sum(t.lotto1_pct for t in self.teams)
        if not (98.5 <= lotto_sum <= 101.5):
            raise ValueError(f"lotto1_pct sum out of bounds: {lotto_sum:.2f}%")
        if len(self.round1_bracket) != 8:
            raise ValueError(f"Expected 8 Round 1 series, got {len(self.round1_bracket)}")
        return self


# --- 2. SPATIAL HEATMAPS (KDE) & NHL EDGE ---
class EdgeMetric(StrictModel):
    value: float
    rank: int = Field(ge=1, le=32)
    pct: int = Field(ge=1, le=99)


class TeamSpatialProfile(StrictModel):
    team: str
    gp: int = Field(ge=0, le=84)
    off_index: float
    off_rank: int = Field(ge=1, le=32)
    def_index: float
    def_rank: int = Field(ge=1, le=32)
    net_rank: int = Field(ge=1, le=32)
    archetype: str
    edge_max_mph: EdgeMetric
    edge_bursts_20: EdgeMetric
    edge_shot_mph: EdgeMetric
    edge_oz_pct: EdgeMetric
    off_contours: list[dict]           # Iso-contours KDE pré-calculés en Python
    def_contours: list[dict]


# --- 3. WAR / RAPM & PLAYER VALUATION ---
class WarBreakdown(StrictModel):
    evo: float
    evd: float
    finishing: float
    pp: float
    pk: float
    penalties: float
    gsax: float = 0.0


class PlayerValuation(StrictModel):
    player_id: int
    name: str
    team: str
    pos: Literal["C", "LW", "RW", "D", "G"]
    age: int = Field(ge=17, le=48)
    war_84: float
    war_pct: int = Field(ge=1, le=99)
    ovr: int = Field(ge=50, le=99)
    ovr_ci: float = Field(ge=0.5, le=10.0)
    breakdown: WarBreakdown
    rapm_net_60: float | None = None
    rapm_off_60: float | None = None
    rapm_def_60: float | None = None
    rapm_toi_5v5: float = Field(ge=0.0, default=0.0)
    cap_hit_m: float = Field(ge=0.0)
    market_value_m: float = Field(ge=0.0)
    surplus_m: float
    archetype: str


# --- 4. MODEL CALIBRATION LEDGER ---
class CalibrationSnapshot(StrictModel):
    updated_utc: str
    graded_games: int = Field(ge=0)
    accuracy_pct: float | None = None
    brier_score: float | None = None
    brier_skill_score: float | None = None
    log_loss: float | None = None
    xg_oof_auc: float = Field(ge=0.5, le=1.0)
    xg_oof_brier: float = Field(ge=0.0, le=0.25)