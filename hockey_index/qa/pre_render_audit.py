"""Contrôle qualité bloquant exécuté avant toute écriture PNG (6 assertions)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from hockey_index.config.team_themes import get_team_theme, wcag_contrast_ratio
from hockey_index.config.tokens import WOWY_MIN_LABEL_GAP_PX
from hockey_index.config.weights import (
    MIN_GOALIE_STARTS_FLAG,
    MIN_SKATER_TOI_5V5_MIN,
    OVR_MAX,
    OVR_MIN,
    PCT_MAX,
    PCT_MIN,
)
from hockey_index.schemas.payload import PlayerCardPayload

SSOT_TOLERANCE = 0.01
WCAG_MIN_RATIO = 4.5

# Plages Unicode d'emojis et pictogrammes a proscrire totalement
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002700-\U000027BF"
    "\U0000FE0F"
    "]"
)


class PreRenderAuditError(RuntimeError):
    """Levée dès qu'une ou plusieurs assertions bloquantes échouent."""

    def __init__(self, player_label: str, violations: list[str]) -> None:
        self.player_label = player_label
        self.violations = violations
        joined = "\n  - ".join(violations)
        super().__init__(f"Audit QA bloque pour {player_label} ({len(violations)} anomalie(s)) :\n  - {joined}")


@dataclass(frozen=True)
class AuditReport:
    player_uid: str
    passed: bool
    violations: list[str]


def _check_ssot_coherence(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 1 : Cohérence SSOT entre overview, role_dna et full_log (écart <= 0.01)."""
    fv_ov = float(p.overview.valuation_3y.fair_value_m)
    fv_log = p.full_log.contract_full_table.get("fair_value_m")
    if isinstance(fv_log, (int, float)) and abs(fv_ov - float(fv_log)) > SSOT_TOLERANCE:
        errs.append(f"SSOT Fair Value divergent : overview={fv_ov:.2f} vs full_log={float(fv_log):.2f}")

    w = p.overview.with_vs_bench
    sva = p.full_log.onice_sva_table
    if w is not None and p.identity.cohort != "G":
        checks = [
            ("xgf_pct", w.on_xgf_pct, sva.get("xgf_pct")),
            ("xgf_60", w.on_xgf_60, sva.get("xgf_60")),
            ("xga_60", w.on_xga_60, sva.get("xga_60")),
        ]
        for key, v_ov, v_log in checks:
            if isinstance(v_log, (int, float)) and abs(float(v_ov) - float(v_log)) > SSOT_TOLERANCE:
                errs.append(f"SSOT {key} divergent : overview={v_ov:.2f} vs full_log={float(v_log):.2f}")

        quad = p.role_dna.usage_quadrant_or_landscape
        for key, v_ov in (("xgf_60", w.on_xgf_60), ("xga_60", w.on_xga_60)):
            v_dna = quad.get(key)
            if isinstance(v_dna, (int, float)) and abs(float(v_ov) - float(v_dna)) > SSOT_TOLERANCE:
                errs.append(f"SSOT {key} divergent : overview={v_ov:.2f} vs role_dna={float(v_dna):.2f}")


def _check_contract_and_identity(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 2 : Complétude contractuelle dans style_comps et nationalité ISO-3."""
    iso3 = p.identity.nationality_iso3
    if not iso3 or len(iso3) != 3 or not iso3.isalpha() or iso3 != iso3.upper():
        errs.append(f"Identite nationality_iso3 invalide : {iso3!r}")

    for idx, comp in enumerate(p.full_log.style_comps):
        if comp.cap_hit_m is None or comp.cap_hit_m <= 0.0:
            errs.append(f"Salaire manquant dans style_comps[{idx}] ({comp.name})")


def _check_wcag_header(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 3 : Contraste WCAG >= 4.5 entre header_bg et header_text."""
    theme = get_team_theme(p.identity.team_code)
    ratio = wcag_contrast_ratio(theme.header_bg, theme.header_text)
    if ratio < WCAG_MIN_RATIO:
        errs.append(
            f"Contraste WCAG insuffisant pour {theme.team_code} : "
            f"{theme.header_bg} / {theme.header_text} = {ratio:.2f} (< {WCAG_MIN_RATIO})"
        )


def _check_sample_guard(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 4 : Garde-fou échantillon faible obligatoire."""
    sg = p.sample_guard
    if p.identity.cohort == "G":
        needs_flag = sg.goalie_starts < MIN_GOALIE_STARTS_FLAG
    else:
        needs_flag = sg.toi_5v5_min < MIN_SKATER_TOI_5V5_MIN
    if needs_flag and not sg.low_sample_flag:
        errs.append(
            f"Garde-fou low_sample_flag manquant (cohort={p.identity.cohort}, "
            f"toi_5v5={sg.toi_5v5_min}, starts={sg.goalie_starts})"
        )


def _check_graphical_bounds(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 5 : Bornes percentiles [1, 99], OVR [10, 99] et anti-chevauchement WOWY."""
    ovr = p.overview.index_ovr
    if not (OVR_MIN <= ovr <= OVR_MAX):
        errs.append(f"Index OVR hors bornes [{OVR_MIN}, {OVR_MAX}] : {ovr}")

    for dom in p.overview.gradeboard_12d:
        if dom.avg_pct is not None and not (PCT_MIN <= dom.avg_pct <= PCT_MAX):
            errs.append(f"Domaine {dom.key} avg_pct hors bornes : {dom.avg_pct}")
        for it in dom.items:
            if it.pct is not None and not (PCT_MIN <= it.pct <= PCT_MAX):
                errs.append(f"Item {it.key} pct hors bornes : {it.pct}")

    for row in p.role_dna.wowy_dumbbells:
        if row.player_wo_x_px is not None and row.mate_wo_x_px is not None:
            gap = abs(row.player_wo_x_px - row.mate_wo_x_px)
            same_side = (row.player_wo_offset_y >= 0) == (row.mate_wo_offset_y >= 0)
            if gap < WOWY_MIN_LABEL_GAP_PX and same_side:
                errs.append(
                    f"Chevauchement etiquette WOWY sur {row.mate_name} : "
                    f"ecart={gap:.1f}px < {WOWY_MIN_LABEL_GAP_PX}px sans decalage vertical oppose"
                )


def _walk_strings(obj: Any, path: str, errs: list[str]) -> None:
    if isinstance(obj, str):
        if _EMOJI_RE.search(obj):
            errs.append(f"Emoji interdit detecte dans {path} : {obj!r}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _walk_strings(v, f"{path}.{k}", errs)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_strings(v, f"{path}[{i}]", errs)


def _check_editorial_compliance(p: PlayerCardPayload, errs: list[str]) -> None:
    """Assertion 6 : Zéro caractère emoji Unicode dans l'ensemble du payload."""
    _walk_strings(p.model_dump(), "payload", errs)


def audit_payload(payload: PlayerCardPayload, raise_on_error: bool = True) -> AuditReport:
    """Exécute les 6 contrôles bloquants sur un PlayerCardPayload."""
    errs: list[str] = []
    _check_ssot_coherence(payload, errs)
    _check_contract_and_identity(payload, errs)
    _check_wcag_header(payload, errs)
    _check_sample_guard(payload, errs)
    _check_graphical_bounds(payload, errs)
    _check_editorial_compliance(payload, errs)

    report = AuditReport(player_uid=payload.identity.player_uid, passed=len(errs) == 0, violations=errs)
    if errs and raise_on_error:
        label = f"{payload.identity.first_name} {payload.identity.last_name} ({payload.identity.team_code})"
        raise PreRenderAuditError(label, errs)
    return report