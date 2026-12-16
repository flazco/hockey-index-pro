"""Palettes WCAG 2.1 des 32 franchises LNH (4 tokens verrouillés par club, contraste >= 4.5:1)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TeamTheme:
    team_code: str
    full_name: str
    header_bg: str
    header_accent: str
    header_text: str
    header_muted: str


def _channel_linear(channel_8bit: int) -> float:
    c = channel_8bit / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    """Calcule la luminance relative WCAG 2.1 d'une couleur hexadécimale #RRGGBB."""
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        raise ValueError(f"Couleur hexadécimale invalide : {hex_color}")
    r = _channel_linear(int(clean[0:2], 16))
    g = _channel_linear(int(clean[2:4], 16))
    b = _channel_linear(int(clean[4:6], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Retourne le ratio de contraste WCAG 2.1 entre deux couleurs (1.0 à 21.0)."""
    la = relative_luminance(hex_a)
    lb = relative_luminance(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


TEAM_THEMES: dict[str, TeamTheme] = {
    "ANA": TeamTheme("ANA", "Anaheim Ducks", "#111111", "#F47A38", "#FFFFFF", "#D4D4D8"),
    "BOS": TeamTheme("BOS", "Boston Bruins", "#111111", "#FFB81C", "#FFFFFF", "#D4D4D8"),
    "BUF": TeamTheme("BUF", "Buffalo Sabres", "#002654", "#FCB514", "#FFFFFF", "#CBD5E1"),
    "CAR": TeamTheme("CAR", "Carolina Hurricanes", "#B81024", "#FFFFFF", "#FFFFFF", "#F8FAFC"),
    "CBJ": TeamTheme("CBJ", "Columbus Blue Jackets", "#002654", "#F87171", "#FFFFFF", "#CBD5E1"),
    "CGY": TeamTheme("CGY", "Calgary Flames", "#B81024", "#FDE047", "#FFFFFF", "#F8FAFC"),
    "CHI": TeamTheme("CHI", "Chicago Blackhawks", "#BA0C2F", "#FFFFFF", "#FFFFFF", "#F8FAFC"),
    "COL": TeamTheme("COL", "Colorado Avalanche", "#6F263D", "#93C5FD", "#FFFFFF", "#E2E8F0"),
    "DAL": TeamTheme("DAL", "Dallas Stars", "#006847", "#E2E8F0", "#FFFFFF", "#F1F5F9"),
    "DET": TeamTheme("DET", "Detroit Red Wings", "#B81024", "#FFFFFF", "#FFFFFF", "#F8FAFC"),
    "EDM": TeamTheme("EDM", "Edmonton Oilers", "#041E42", "#FF6B2B", "#FFFFFF", "#CBD5E1"),
    "FLA": TeamTheme("FLA", "Florida Panthers", "#041E42", "#F5C451", "#FFFFFF", "#CBD5E1"),
    "LAK": TeamTheme("LAK", "Los Angeles Kings", "#111111", "#CBD5E1", "#FFFFFF", "#D4D4D8"),
    "MIN": TeamTheme("MIN", "Minnesota Wild", "#154734", "#E6D3A7", "#FFFFFF", "#E2E8F0"),
    "MTL": TeamTheme("MTL", "Montreal Canadiens", "#AF1E2D", "#FFFFFF", "#FFFFFF", "#F8FAFC"),
    "NJD": TeamTheme("NJD", "New Jersey Devils", "#B81024", "#FFFFFF", "#FFFFFF", "#F8FAFC"),
    "NSH": TeamTheme("NSH", "Nashville Predators", "#FFB81C", "#041E42", "#111111", "#262626"),
    "NYI": TeamTheme("NYI", "New York Islanders", "#003063", "#FB923C", "#FFFFFF", "#E2E8F0"),
    "NYR": TeamTheme("NYR", "New York Rangers", "#0038A8", "#FFFFFF", "#FFFFFF", "#E2E8F0"),
    "OTT": TeamTheme("OTT", "Ottawa Senators", "#111111", "#EF4444", "#FFFFFF", "#D4D4D8"),
    "PHI": TeamTheme("PHI", "Philadelphia Flyers", "#111111", "#FF6B2B", "#FFFFFF", "#D4D4D8"),
    "PIT": TeamTheme("PIT", "Pittsburgh Penguins", "#111111", "#FCB514", "#FFFFFF", "#D4D4D8"),
    "SEA": TeamTheme("SEA", "Seattle Kraken", "#001628", "#99D9D9", "#FFFFFF", "#CBD5E1"),
    "SJS": TeamTheme("SJS", "San Jose Sharks", "#004F56", "#FDBA74", "#FFFFFF", "#F1F5F9"),
    "STL": TeamTheme("STL", "St. Louis Blues", "#002F87", "#FCB514", "#FFFFFF", "#CBD5E1"),
    "TBL": TeamTheme("TBL", "Tampa Bay Lightning", "#002868", "#FFFFFF", "#FFFFFF", "#CBD5E1"),
    "TOR": TeamTheme("TOR", "Toronto Maple Leafs", "#00205B", "#FFFFFF", "#FFFFFF", "#CBD5E1"),
    "UTA": TeamTheme("UTA", "Utah Mammoth", "#111111", "#69B3E7", "#FFFFFF", "#D4D4D8"),
    "VAN": TeamTheme("VAN", "Vancouver Canucks", "#00205B", "#34D399", "#FFFFFF", "#CBD5E1"),
    "VGK": TeamTheme("VGK", "Vegas Golden Knights", "#24292E", "#D4AF37", "#FFFFFF", "#D4D4D8"),
    "WPG": TeamTheme("WPG", "Winnipeg Jets", "#041E42", "#93C5FD", "#FFFFFF", "#CBD5E1"),
    "WSH": TeamTheme("WSH", "Washington Capitals", "#041E42", "#F87171", "#FFFFFF", "#CBD5E1"),
}


def get_team_theme(team_code: str) -> TeamTheme:
    """Retourne le thème WCAG vérifié d'une franchise (repli neutre si inconnu)."""
    code = str(team_code or "").strip().upper()
    if code in TEAM_THEMES:
        return TEAM_THEMES[code]
    return TeamTheme(code or "NHL", code or "NHL", "#111111", "#1D4ED8", "#FFFFFF", "#D4D4D8")