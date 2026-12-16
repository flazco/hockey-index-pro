"""Tokens visuels uniques partagés entre l'audit QA Python et le moteur React."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SemanticTier:
    label: str
    min_pct: int
    max_pct: int
    fg_hex: str
    bg_hex: str


# Surfaces et typographie du theme clair editorial (Document 3)
FONT_FAMILY = "Lexend"
SURFACES: dict[str, str] = {
    "canvas": "#F4F6F8",
    "module": "#FFFFFF",
    "rail": "#F8FAFC",
    "border": "#E2E8F0",
    "axis": "#CBD5E1",
    "ink_primary": "#0F172A",
    "ink_secondary": "#475569",
    "ink_muted": "#64748B",
}

# Geometrie verrouillee 4:5 (Social prioritaire X) et 4:3 (App / Desktop)
CANVAS_4X5: dict[str, int] = {
    "width": 1080,
    "height": 1350,
    "export_scale": 2,  # 2160 x 2700 px
    "margin_x": 48,
    "margin_y": 45,
    "header_height": 148,
    "body_height": 1032,
    "footer_height": 40,
    "columns": 12,
    "col_width": 60,
    "gutter": 24,
}

CANVAS_4X3: dict[str, int] = {
    "width": 1440,
    "height": 1080,
    "export_scale": 2,  # 2880 x 2160 px
    "header_height": 136,
    "footer_height": 40,
}

# Echelle semantique fixe (independante du club)
SEMANTIC_SCALE: tuple[SemanticTier, ...] = (
    SemanticTier("ELITE", 90, 99, "#1D4ED8", "#EFF6FF"),
    SemanticTier("ABOVE_AVG", 70, 89, "#0D9488", "#F0FDFA"),
    SemanticTier("NHL_AVG", 45, 69, "#64748B", "#F1F5F9"),
    SemanticTier("BELOW_AVG", 25, 44, "#D97706", "#FFFBEB"),
    SemanticTier("POOR", 0, 24, "#DC2626", "#FEF2F2"),
)

NA_TIER = SemanticTier("N/A", -1, -1, "#64748B", "#F1F5F9")

# Contraintes graphiques verifiees par qa/pre_render_audit.py
WOWY_MIN_LABEL_GAP_PX = 28.0
SCORE_STATE_MIN_PCT = 35.0
SCORE_STATE_MAX_PCT = 65.0
SCORE_STATE_CENTER_PCT = 50.0


def semantic_tier_for_pct(pct: int | None) -> SemanticTier:
    """Retourne le palier semantique fixe associe a un percentile 1..99 (ou N/A)."""
    if pct is None:
        return NA_TIER
    for tier in SEMANTIC_SCALE:
        if tier.min_pct <= pct <= tier.max_pct:
            return tier
    return SEMANTIC_SCALE[-1]