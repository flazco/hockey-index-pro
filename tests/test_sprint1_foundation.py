"""Tests bloquants du Sprint 1 : thèmes WCAG 32 clubs, poids, nationalités, contrat et QA."""

from __future__ import annotations

import pytest

from hockey_index.config.team_themes import TEAM_THEMES, wcag_contrast_ratio
from hockey_index.config.weights import (
    CTRL_WEIGHTS,
    DEF_WEIGHTS,
    DET_WEIGHTS,
    IRS_WEIGHTS,
    ITS_WEIGHTS,
    LOAD_WEIGHTS,
    OFF_WEIGHTS,
    OVR_WEIGHTS,
)
from hockey_index.ingest.nationality import resolve_nationality_iso3
from hockey_index.qa.pre_render_audit import PreRenderAuditError, audit_payload
from hockey_index.schemas.payload import (
    EdgeSummary,
    FullLogBlock,
    GradeDomain,
    GradeItem,
    IdentityBlock,
    IrsDynamics,
    ItsDynamics,
    MetaBlock,
    OverviewBlock,
    PlayerCardPayload,
    RapmRow,
    RoleDnaBlock,
    SampleGuardBlock,
    ScoreStateSplit,
    StyleCompItem,
    TrajectoryPoint,
    Valuation3Y,
    WithVsBench,
    WowyDumbbellItem,
    YearlyValuation,
)


def _sample_payload(**overrides) -> PlayerCardPayload:
    base = dict(
        identity=IdentityBlock(
            player_uid="nhl_8478402",
            nhl_id=8478402,
            first_name="Connor",
            last_name="McDavid",
            jersey_number=97,
            team_code="EDM",
            nationality_iso3="CAN",
            effective_pos="C",
            cohort="C",
            age=29,
            height_weight="6'1\" / 194 lbs",
            shoots_catches="L",
            line_tags=["L1", "PP1"],
            archetype="Generational Playdriving Center",
            deployment_tag="TOP-LINE WORKHORSE",
        ),
        sample_guard=SampleGuardBlock(
            toi_5v5_min=545.0,
            games_played=35,
            confidence_score=0.645,
            low_sample_flag=False,
        ),
        overview=OverviewBlock(
            headline_kpis={"GP": 35, "G": 21, "A": 53, "PTS": 74, "P/60": 5.33, "ixG": 14.7},
            pace_84gp="50G - 128A - 178P",
            index_ovr=99,
            ovr_ci=1.8,
            cohort_pct=99,
            true_war_3y=6.7,
            season_war=7.1,
            gradeboard_12d=[
                GradeDomain(
                    key="off",
                    title="OFFENSIVE ENGINE",
                    avg_pct=98,
                    vs_avg_goals=21.6,
                    vs_avg_label="+21.6 G",
                    items=[GradeItem(key="p1", label="Primary Pts/60", pct=99, detail="4.11 P1/60")],
                )
            ],
            war_trajectory_5y=[
                TrajectoryPoint(season="24-25", war=6.1),
                TrajectoryPoint(season="25-26", war=6.5),
                TrajectoryPoint(season="26-27", war=7.1),
                TrajectoryPoint(season="27-28P", war=6.0, p10=4.9, p90=7.1, projected=True),
                TrajectoryPoint(season="28-29P", war=5.3, p10=4.0, p90=6.6, projected=True),
            ],
            irs_dynamics=IrsDynamics(z_score=-1.42, status="RUNNING HOT", note="PDO 1.057 above baseline"),
            its_dynamics=ItsDynamics(z_score=0.85, mode="STANDARD", label="PRIME SUSTAINED"),
            with_vs_bench=WithVsBench(
                on_xgf_60=2.95,
                off_xgf_60=1.73,
                on_xga_60=2.08,
                off_xga_60=2.41,
                on_xgf_pct=58.7,
                off_xgf_pct=41.8,
                rel_xgf_60=1.22,
                rel_xga_60=-0.33,
                rel_xgf_pct=16.9,
            ),
            valuation_3y=Valuation3Y(
                cap_hit_m=12.50,
                cap_hit_net_m=12.50,
                cap_pct=12.0,
                fair_value_m=18.25,
                surplus_m=5.75,
                value_3y_m=48.2,
                years_left=2,
                expiry_year=2028,
                expiry_status="UFA",
                clause="NMC",
                is_elc=False,
                yearly=[YearlyValuation(season="26-27", fair_value_m=18.25, cap_hit_m=12.50, surplus_m=5.75, signed=True)],
            ),
            edge_summary=EdgeSummary(top_speed_mph=24.0, top_speed_pct=99, bursts_20=309, bursts_20_pct=99),
        ),
        role_dna=RoleDnaBlock(
            shot_geography_or_6zone={"fenwick": 138, "slot_pct": 49.0},
            bayesian_rapm=[RapmRow(key="xga_saved", label="xGA/60 SAVED", value=0.09, se=0.12, positive_is_good=True)],
            wowy_dumbbells=[
                WowyDumbbellItem(
                    mate_name="Draisaitl",
                    tog_min=422,
                    tog_xgf_pct=59.4,
                    player_wo_xgf_pct=55.9,
                    mate_wo_xgf_pct=55.1,
                    tog_x_px=260.0,
                    player_wo_x_px=220.0,
                    mate_wo_x_px=212.0,
                    player_wo_offset_y=-10,
                    mate_wo_offset_y=14,
                )
            ],
            usage_quadrant_or_landscape={"qoc_pct": 89, "oz_pct": 63.0, "xgf_60": 2.95, "xga_60": 2.08},
            position_specific_module={"fo_pct": 48.6, "fo_net_60": -0.4},
        ),
        full_log=FullLogBlock(
            production_table={"GP": 35, "PTS": 74},
            onice_sva_table={"xgf_pct": 58.7, "xgf_60": 2.95, "xga_60": 2.08},
            score_state_splits=[ScoreStateSplit(label="ALL 5v5 xGF%", xgf_pct=58.7)],
            micro_finishing_table={"slot_g": 16},
            edge_full_table={"top_speed_mph": 24.0},
            contract_full_table={"cap_hit_m": 12.50, "fair_value_m": 18.25},
            rolling_10g={"l10_ixg_pg": 0.62, "sea_ixg_pg": 0.42},
            style_comps=[
                StyleCompItem(
                    nhl_id=8477934,
                    name="Leon Draisaitl",
                    team_code="EDM",
                    ovr=96,
                    true_war_3y=5.6,
                    cap_hit_m=14.0,
                    similarity_pct=94,
                )
            ],
            scouting_dna_text="Ranks 99th pct among C in top-line workhorse role.",
        ),
        meta=MetaBlock(season_id="20262027", snapshot_utc="2026-12-15T12:00:00Z", format_ratio="4:5"),
    )
    base.update(overrides)
    return PlayerCardPayload(**base)


def test_all_32_teams_pass_wcag_aa() -> None:
    assert len(TEAM_THEMES) == 32
    for code, theme in TEAM_THEMES.items():
        ratio_text = wcag_contrast_ratio(theme.header_bg, theme.header_text)
        ratio_muted = wcag_contrast_ratio(theme.header_bg, theme.header_muted)
        assert ratio_text >= 4.5, f"{code} header_text contrast={ratio_text:.2f}"
        assert ratio_muted >= 4.5, f"{code} header_muted contrast={ratio_muted:.2f}"


def test_all_weight_tables_sum_to_one() -> None:
    for table in (OFF_WEIGHTS, CTRL_WEIGHTS, DEF_WEIGHTS, DET_WEIGHTS, OVR_WEIGHTS):
        for cohort, weights in table.items():
            assert sum(weights.values()) == pytest.approx(1.0, abs=1e-9), f"{cohort} != 1.0"
    assert sum(LOAD_WEIGHTS.values()) == pytest.approx(1.0, abs=1e-9)
    assert sum(IRS_WEIGHTS.values()) == pytest.approx(1.0, abs=1e-9)
    assert sum(ITS_WEIGHTS.values()) == pytest.approx(1.0, abs=1e-9)


def test_iihf_nationality_overrides() -> None:
    assert resolve_nationality_iso3(8477939, "William Nylander", "CAN") == "SWE"
    assert resolve_nationality_iso3(8478402, "Connor McDavid", "CAN") == "CAN"
    assert resolve_nationality_iso3(None, "Unknown Player", "FI") == "FIN"


def test_pre_render_audit_passes_valid_payload() -> None:
    report = audit_payload(_sample_payload(), raise_on_error=True)
    assert report.passed is True


def test_pre_render_audit_blocks_ssot_mismatch() -> None:
    bad = _sample_payload()
    bad_log = bad.full_log.model_copy(update={"onice_sva_table": {"xgf_pct": 58.7, "xgf_60": 2.95, "xga_60": 2.28}})
    with pytest.raises(PreRenderAuditError, match="SSOT xga_60 divergent"):
        audit_payload(bad.model_copy(update={"full_log": bad_log}))


def test_pre_render_audit_blocks_emoji_and_low_sample() -> None:
    bad = _sample_payload(
        sample_guard=SampleGuardBlock(toi_5v5_min=45.0, games_played=4, confidence_score=0.13, low_sample_flag=False),
    )
    bad_log = bad.full_log.model_copy(update={"scouting_dna_text": "Elite center \U0001F525"})
    with pytest.raises(PreRenderAuditError) as exc_info:
        audit_payload(bad.model_copy(update={"full_log": bad_log}))
    joined = " | ".join(exc_info.value.violations)
    assert "low_sample_flag" in joined
    assert "Emoji interdit" in joined