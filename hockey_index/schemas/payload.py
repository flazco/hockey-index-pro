"""Contrat unique immuable PlayerCardPayload consommé par le triptyque (Slides 01-03)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("*", mode="after")
    @classmethod
    def _reject_non_finite_floats(cls, val):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            raise ValueError("Les valeurs NaN et Inf sont interdites dans PlayerCardPayload.")
        return val


class IdentityBlock(StrictModel):
    player_uid: str
    nhl_id: int
    first_name: str
    last_name: str
    jersey_number: int = Field(ge=0, le=99)
    team_code: str = Field(min_length=3, max_length=3)
    prev_team_code: str | None = None
    nationality_iso3: str = Field(pattern=r"^[A-Z]{3}$")
    effective_pos: Literal["C", "LW", "RW", "C/LW", "C/RW", "LD", "RD", "G"]
    cohort: Literal["C", "W", "D", "G"]
    age: int = Field(ge=17, le=50)
    height_weight: str
    shoots_catches: str
    line_tags: list[str] = Field(default_factory=list)
    archetype: str
    deployment_tag: str
    headshot_url: str = ""


class SampleGuardBlock(StrictModel):
    toi_5v5_min: float = Field(ge=0.0)
    games_played: int = Field(ge=0)
    goalie_starts: int = Field(default=0, ge=0)
    goalie_xga_faced: float = Field(default=0.0, ge=0.0)
    confidence_score: float = Field(ge=0.0, le=1.0)
    low_sample_flag: bool


class GradeItem(StrictModel):
    key: str
    label: str
    pct: int | None = Field(default=None, ge=1, le=99)
    detail: str


class GradeDomain(StrictModel):
    key: str
    title: str
    avg_pct: int | None = Field(default=None, ge=1, le=99)
    vs_avg_goals: float | None = None
    vs_avg_label: str | None = None
    items: list[GradeItem]


class TrajectoryPoint(StrictModel):
    season: str
    war: float | None
    p10: float | None = None
    p90: float | None = None
    projected: bool = False


class IrsDynamics(StrictModel):
    z_score: float
    status: Literal["DUE FOR REBOUND", "SUSTAINABLE", "RUNNING HOT"]
    note: str


class ItsDynamics(StrictModel):
    z_score: float
    mode: Literal["STANDARD", "YEAR 1 (AGE CURVE)"]
    label: str


class WithVsBench(StrictModel):
    on_xgf_60: float
    off_xgf_60: float
    on_xga_60: float
    off_xga_60: float
    on_xgf_pct: float
    off_xgf_pct: float
    rel_xgf_60: float
    rel_xga_60: float
    rel_xgf_pct: float


class YearlyValuation(StrictModel):
    season: str
    fair_value_m: float
    cap_hit_m: float
    surplus_m: float | None
    signed: bool


class Valuation3Y(StrictModel):
    cap_hit_m: float = Field(ge=0.0)
    cap_hit_net_m: float = Field(ge=0.0)
    cap_pct: float = Field(ge=0.0)
    fair_value_m: float = Field(ge=0.0)
    surplus_m: float
    value_3y_m: float
    years_left: int = Field(ge=0)
    expiry_year: int = Field(ge=0)
    expiry_status: str
    clause: str = ""
    is_elc: bool = False
    yearly: list[YearlyValuation]


class EdgeSummary(StrictModel):
    top_speed_mph: float | None = None
    top_speed_pct: int | None = Field(default=None, ge=1, le=99)
    bursts_20: int | None = None
    bursts_20_pct: int | None = Field(default=None, ge=1, le=99)
    hardest_shot_mph: float | None = None
    hardest_shot_pct: int | None = Field(default=None, ge=1, le=99)
    oz_time_pct: float | None = None
    oz_time_rank_pct: int | None = Field(default=None, ge=1, le=99)
    goalie_above_900_pct: float | None = None


class OverviewBlock(StrictModel):
    headline_kpis: dict[str, str | int | float]
    pace_84gp: str
    index_ovr: int = Field(ge=10, le=99)
    ovr_ci: float = Field(ge=0.0)
    cohort_pct: int = Field(ge=1, le=99)
    true_war_3y: float
    season_war: float
    gradeboard_12d: list[GradeDomain]
    war_trajectory_5y: list[TrajectoryPoint]
    irs_dynamics: IrsDynamics
    its_dynamics: ItsDynamics
    with_vs_bench: WithVsBench | None = None
    valuation_3y: Valuation3Y
    edge_summary: EdgeSummary


class RapmRow(StrictModel):
    key: str
    label: str
    value: float
    se: float
    positive_is_good: bool = True


class WowyDumbbellItem(StrictModel):
    mate_name: str
    tog_min: int = Field(ge=0)
    tog_xgf_pct: float
    player_wo_xgf_pct: float | None = None
    mate_wo_xgf_pct: float | None = None
    tog_x_px: float = 0.0
    player_wo_x_px: float | None = None
    mate_wo_x_px: float | None = None
    player_wo_offset_y: int = -10
    mate_wo_offset_y: int = 14


class RoleDnaBlock(StrictModel):
    shot_geography_or_6zone: dict[str, object]
    bayesian_rapm: list[RapmRow] = Field(default_factory=list)
    wowy_dumbbells: list[WowyDumbbellItem] = Field(default_factory=list)
    usage_quadrant_or_landscape: dict[str, object]
    position_specific_module: dict[str, object]


class StyleCompItem(StrictModel):
    nhl_id: int
    name: str
    team_code: str
    ovr: int = Field(ge=10, le=99)
    true_war_3y: float
    cap_hit_m: float = Field(gt=0.0)
    similarity_pct: int = Field(ge=1, le=99)


class ScoreStateSplit(StrictModel):
    label: str
    xgf_pct: float


class FullLogBlock(StrictModel):
    production_table: dict[str, float | int | str]
    onice_sva_table: dict[str, float | int | str]
    score_state_splits: list[ScoreStateSplit]
    micro_finishing_table: dict[str, object]
    edge_full_table: dict[str, float | int | None]
    contract_full_table: dict[str, object]
    rolling_10g: dict[str, object]
    style_comps: list[StyleCompItem]
    scouting_dna_text: str


class MetaBlock(StrictModel):
    season_id: str
    snapshot_utc: str
    format_ratio: Literal["4:5", "4:3"] = "4:5"
    version: str = "v2.0"


class PlayerCardPayload(StrictModel):
    identity: IdentityBlock
    sample_guard: SampleGuardBlock
    overview: OverviewBlock
    role_dna: RoleDnaBlock
    full_log: FullLogBlock
    meta: MetaBlock