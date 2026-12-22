"""Construction du Gradeboard 12D, des lignes RAPM à signes unifiés et des modules par poste."""

from __future__ import annotations

from typing import Any

from hockey_index.config.weights import Cohort
from hockey_index.schemas.payload import GradeDomain, GradeItem, RapmRow


def build_gradeboard_12d(
    cohort: Cohort,
    ctx: dict[str, Any],
    scored: dict[str, Any],
) -> list[GradeDomain]:
    """Assemble les 4 domaines x 3 sous-indices strictement alignés sur la cohorte (C/W/D/G)."""
    bl = scored["blocks"]
    mp = scored["metric_pcts"]

    if cohort == "G":
        g = ctx["goalie"]
        g_stop, l_stop = bl["shot_stopping"]["g_vs_avg"]
        g_zone, l_zone = bl["zone_coverage"]["g_vs_avg"]
        g_cons, l_cons = bl["consistency"]["g_vs_avg"]
        g_reb, l_reb = bl["rebounds_volume"]["g_vs_avg"]
        return [
            GradeDomain(
                key="shot_stopping",
                title="SHOT-STOPPING",
                avg_pct=bl["shot_stopping"]["pct"],
                vs_avg_goals=g_stop,
                vs_avg_label=l_stop,
                items=[
                    GradeItem(key="gsax_60", label="GSAx / 60", pct=mp["gsax_60"], detail=f"{g['gsax_60']:+.2f}"),
                    GradeItem(key="dsv_pct", label="dSV% vs Exp", pct=mp["dsv_pct"], detail=f"{g['dsv_pct']:+.2f}%"),
                    GradeItem(key="sv_all", label="All-Sit SV%", pct=mp["sv_pct"], detail=f"{g['sv_pct']:.3f}"),
                ],
            ),
            GradeDomain(
                key="zone_coverage",
                title="ZONE COVERAGE",
                avg_pct=bl["zone_coverage"]["pct"],
                vs_avg_goals=g_zone,
                vs_avg_label=l_zone,
                items=[
                    GradeItem(key="hd_sv", label="High-Danger SV%", pct=mp["hd_sv_pct"], detail=f"{g['hd_sv_pct']:.1f}%"),
                    GradeItem(key="mr_sv", label="Mid-Range SV%", pct=mp["mr_sv_pct"], detail=f"{g['mr_sv_pct']:.1f}%"),
                    GradeItem(key="perim_sv", label="Perimeter SV%", pct=mp["perim_sv_pct"], detail=f"{g['perim_sv_pct']:.1f}%"),
                ],
            ),
            GradeDomain(
                key="consistency",
                title="CONSISTENCY",
                avg_pct=bl["consistency"]["pct"],
                vs_avg_goals=g_cons,
                vs_avg_label=l_cons,
                items=[
                    GradeItem(key="qs_pct", label="Quality Starts", pct=mp["qs_pct"], detail=f"{g['qs_pct']:.0f}%"),
                    GradeItem(key="rbs_inv", label="Low Blowout Rate", pct=mp["rbs_inv"], detail=f"RBS {g['rbs_pct']:.0f}%"),
                    GradeItem(key="close_sv", label="Close ±1 SV%", pct=mp["close_sv_pct"], detail=f"{g['close_sv_pct']:.1f}%"),
                ],
            ),
            GradeDomain(
                key="rebounds_volume",
                title="REBOUNDS & LOAD",
                avg_pct=bl["rebounds_volume"]["pct"],
                vs_avg_goals=g_reb,
                vs_avg_label=l_reb,
                items=[
                    GradeItem(key="reb_ctrl", label="Rebound Control", pct=mp["rebound_ctrl"], detail=f"{g['rebound_ctrl'] * 100:+.0f}%"),
                    GradeItem(key="xga_vol", label="Workload (xGA)", pct=mp["xga_volume"], detail=f"{g['xga']:.1f} xGA"),
                    GradeItem(key="pk_sv", label="PK Goaltending", pct=mp["pk_sv_pct"], detail=f"{g['pk_sv_pct']:.3f}" if g["pk_sv_pct"] > 0 else "N/A"),
                ],
            ),
        ]

    g_off, l_off = bl["off"]["g_vs_avg"]
    g_ctrl, l_ctrl = bl["ctrl"]["g_vs_avg"]
    g_def, l_def = bl["def_"]["g_vs_avg"]
    g_det, l_det = bl["det"]["g_vs_avg"]

    det_third = (
        GradeItem(key="fo_net", label="Faceoff Net/60", pct=mp["fo_net_60"], detail=(f"{ctx['fo_net_60']:+.1f}/60 · {ctx['fo_pct']:.1f}%" if ctx.get("fo_net_60") is not None else f"FO {ctx['fo_pct']:.1f}%"))
        if cohort == "C"
        else (
            GradeItem(key="hardest_shot", label="Hardest Shot", pct=mp["hardest_shot"], detail=f"{ctx['hardest_shot_mph']:.1f} mph" if ctx["hardest_shot_mph"] > 0 else "N/A")
            if cohort == "D"
            else GradeItem(key="top_speed", label="Top Speed", pct=mp["top_speed"], detail=f"{ctx['top_speed_mph']:.1f} mph" if ctx["top_speed_mph"] > 0 else "N/A")
        )
    )

    return [
        GradeDomain(
            key="off",
            title="OFFENSE",
            avg_pct=bl["off"]["pct"],
            vs_avg_goals=g_off,
            vs_avg_label=l_off,
            items=[
                GradeItem(key="p1_60", label="Primary Pts/60", pct=mp["p1_60"], detail=f"{ctx['p1_60']:.2f} P1/60"),
                GradeItem(key="finishing", label="Finishing (G-ixG)", pct=mp["g_minus_ixg_60"], detail=f"{ctx['g_minus_ixg']:+.1f} G"),
                GradeItem(key="pp_eff", label="Power Play", pct=mp["pp_eff"], detail=(f"{ctx['rapm_pp_xg_60']:+.2f}/60" if (mp["pp_eff"] is not None and ctx.get("has_st_rapm_pp")) else (f"{ctx['toi_pp_min']:.0f}m" if mp["pp_eff"] is not None else "<15m"))),
            ],
        ),
        GradeDomain(
            key="ctrl",
            title="CREATION & CTRL",
            avg_pct=bl["ctrl"]["pct"],
            vs_avg_goals=g_ctrl,
            vs_avg_label=l_ctrl,
            items=[
                GradeItem(key="ixg_60", label="Shot Threat (ixG/60)", pct=mp["ixg_60"], detail=f"{ctx['ixg_60']:.2f}"),
                GradeItem(key="xgf_sva", label="5v5 xGF% (SVA)", pct=mp["xgf_pct_sva"], detail=f"{ctx['on_xgf_pct']:.1f}%"),
                GradeItem(key="rapm_xgf", label="RAPM xGF/60", pct=mp["rapm_xgf"], detail=f"{ctx['rapm_xgf_60']:+.2f}"),
            ],
        ),
        GradeDomain(
            key="def_",
            title="DEFENSE",
            avg_pct=bl["def_"]["pct"],
            vs_avg_goals=g_def,
            vs_avg_label=l_def,
            items=[
                GradeItem(key="rapm_def", label="RAPM xGA/60 Saved", pct=mp["rapm_xga_saved"], detail=f"{ctx['rapm_xga_saved_60']:+.2f}"),
                GradeItem(key="xga_60", label="On-Ice xGA/60", pct=mp["xga_60_inv"], detail=f"{ctx['on_xga_60']:.2f}"),
                GradeItem(key="pk_eff", label="Penalty Kill", pct=mp["pk_eff"], detail=(f"{ctx['rapm_pk_xga_saved_60']:+.2f}/60" if (mp["pk_eff"] is not None and ctx.get("has_st_rapm_pk")) else (f"{ctx['toi_pk_min']:.0f}m" if mp["pk_eff"] is not None else "<15m"))),
            ],
        ),
        GradeDomain(
            key="det",
            title="DETAILS & ATHLETIC",
            avg_pct=bl["det"]["pct"],
            vs_avg_goals=g_det,
            vs_avg_label=l_det,
            items=[
                GradeItem(key="pen_net", label="Penalty Diff", pct=mp["pen_net_60"], detail=f"{ctx['pen_drawn']}/{ctx['pen_taken']} ({ctx['pen_net']:+d})"),
                GradeItem(key="bursts_20", label="Bursts 20+/60", pct=mp["bursts_20_60"], detail=f"{ctx['bursts_20_60']:.1f}/60"),
                det_third,
            ],
        ),
    ]


def build_rapm_rows(cohort: Cohort, ctx: dict[str, Any]) -> list[RapmRow]:
    """Convention de signe unique : positif = bon avec libellés explicites SAVED / SUPPRESSED."""
    if cohort == "G":
        return []
    return [
        RapmRow(key="xgf_60", label="xGF/60 FOR", value=round(ctx["rapm_xgf_60"], 3), se=round(ctx["rapm_se_off"], 3), positive_is_good=True),
        RapmRow(key="xga_saved_60", label="xGA/60 SAVED", value=round(ctx["rapm_xga_saved_60"], 3), se=round(ctx["rapm_se_def"], 3), positive_is_good=True),
        RapmRow(key="xg_net_60", label="NET xG/60", value=round(ctx["rapm_net_60"], 3), se=round(ctx["rapm_se_net"], 3), positive_is_good=True),
        RapmRow(key="cf_60", label="CF/60 VOLUME", value=round(ctx["rapm_cf_off_60"], 2), se=round(ctx["rapm_se_cf_off"], 2), positive_is_good=True),
        RapmRow(key="ca_suppressed_60", label="CA/60 SUPPRESSED", value=round(ctx["rapm_cf_def_60"], 2), se=round(ctx["rapm_se_cf_def"], 2), positive_is_good=True),
    ]


def build_position_module(cohort: Cohort, ctx: dict[str, Any]) -> dict[str, Any]:
    """Module spécialisé Slide 02 intégrant les boosters V2.1 (Playmaking, Rush/Cycle, Freezes)."""
    if cohort == "C":
        return {
            "module_type": "CENTER_FACEOFFS",
            "title": "CENTER FACEOFF & PLAYMAKING DNA",
            "fo_pct": round(ctx["fo_pct"], 1),
            "fo_wins": int(ctx["fo_wins"]),
            "fo_losses": int(ctx["fo_losses"]),
            "fo_5v5_per_60": round(ctx["fo_5v5_per_60"], 1),
            "fo_net_60": round(ctx["fo_net_60"], 2),
            "teammate_xgf_60": ctx["teammate_xgf_60"],
            "a1_60": ctx["a1_60"],
            "xg_origin": ctx["xg_origin"],
        }
    if cohort == "W":
        return {
            "module_type": "WINGER_FINISHING",
            "title": "WINGER FINISHING & CREATION DNA",
            "zone_finishing": ctx["zone_finishing"],
            "teammate_xgf_60": ctx["teammate_xgf_60"],
            "a1_60": ctx["a1_60"],
            "top_speed_mph": ctx["edge_top_speed"],
            "xg_origin": ctx["xg_origin"],
        }
    if cohort == "D":
        return {
            "module_type": "DEFENSE_SUPPRESSION",
            "title": "DEFENSIVE WORKLOAD & SUPPRESSION",
            "ev_toi_gp": round(ctx["ev_toi_gp"], 1),
            "pk_toi_min": round(ctx["toi_pk_min"], 1),
            "pk_xga_60": round(ctx["pk_xga_60"], 2),
            "hdca_60": round(ctx["hdca_60"], 2),
            "blk_60": round(ctx["blk_60"], 2),
            "hits_60": round(ctx["hits_60"], 2),
            "hardest_shot_mph": ctx["edge_hardest_shot"],
            "teammate_xgf_60": ctx["teammate_xgf_60"],
            "avg_shift_sec": ctx["avg_shift_sec"],
            "otf_pct": ctx["otf_pct"],
        }
    g = ctx["goalie"]
    return {
        "module_type": "GOALIE_PRESSURE",
        "title": "PRESSURE, REBOUND & FREEZES",
        "ev_sv_pct": g["ev_sv_pct"],
        "pk_sv_pct": g["pk_sv_pct"],
        "close_sv_pct": g["close_sv_pct"],
        "rush_sv_pct": g["rush_sv_pct"],
        "reb_sv_pct": g["reb_sv_pct"],
        "rebound_ctrl_pct": round(g["rebound_ctrl"] * 100.0, 1),
        "qs_pct": g["qs_pct"],
        "rbs_pct": g["rbs_pct"],
        "freezes_above_exp": g["freezes_above_exp"],
        "freeze_ctrl_pct": g["freeze_ctrl_pct"],
    }