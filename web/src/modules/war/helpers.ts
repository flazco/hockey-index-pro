import { getTeamColor } from "../../design/teams";

/**
 * Palette officielle lumineuse pour garantir un contraste maximal sur fond Carbon Black (#0B0B0D)
 * pour toutes les franchises à couleur primaire sombre (bleu marine, noir, bordeaux foncé).
 */
const DARK_SAFE_TEAM_ACCENTS: Record<string, string> = {
  BOS: "#FFB81C",
  BUF: "#FBBF24",
  CBJ: "#EF4444",
  COL: "#38BDF8",
  DAL: "#10B981",
  EDM: "#FF5A1F",
  FLA: "#EF4444",
  LAK: "#E4E4E7",
  MIN: "#22C55E",
  MTL: "#EF4444",
  NSH: "#FACC15",
  NYI: "#F97316",
  NYR: "#3B82F6",
  PIT: "#FCB514",
  SEA: "#2DD4BF",
  SJS: "#14B8A6",
  STL: "#38BDF8",
  TBL: "#3B82F6",
  TOR: "#3B82F6",
  UTA: "#60A5FA",
  VAN: "#38BDF8",
  VGK: "#EAB308",
  WPG: "#38BDF8",
  WSH: "#EF4444",
};

function relativeLuminance(hex: string): number {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return 0.5;
  const r = parseInt(clean.slice(0, 2), 16) / 255;
  const g = parseInt(clean.slice(2, 4), 16) / 255;
  const b = parseInt(clean.slice(4, 6), 16) / 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function getDarkSafeAccent(team: string, isDark: boolean): string {
  const base = getTeamColor(team);
  if (!isDark) return base;
  if (DARK_SAFE_TEAM_ACCENTS[team]) return DARK_SAFE_TEAM_ACCENTS[team];
  return relativeLuminance(base) < 0.2 ? "#38BDF8" : base;
}

export function ordinal(n: number): string {
  const r = Math.max(1, Math.min(99, Math.round(n)));
  const mod100 = r % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${r}th`;
  const mod10 = r % 10;
  if (mod10 === 1) return `${r}st`;
  if (mod10 === 2) return `${r}nd`;
  if (mod10 === 3) return `${r}rd`;
  return `${r}th`;
}

export function fmtSignedMoney(val: number, decimals = 2): string {
  const sign = val >= 0 ? "+" : "-";
  return `${sign}$${Math.abs(val).toFixed(decimals)}M`;
}

export function tierColor(pct: number): string {
  if (pct >= 90) return "#10b981";
  if (pct >= 75) return "#2563eb";
  if (pct >= 50) return "#3b82f6";
  if (pct >= 25) return "#f59e0b";
  return "#ef4444";
}

export function ovrColor(ovr: number): string {
  if (ovr >= 90) return "#10b981";
  if (ovr >= 82) return "#3b82f6";
  if (ovr >= 74) return "#60a5fa";
  if (ovr >= 68) return "#f59e0b";
  return "#ef4444";
}

export function pctPillStyle(pct: number): { bg: string; fg: string } {
  if (pct >= 90) return { bg: "#dcfce7", fg: "#065f46" };
  if (pct >= 75) return { bg: "#dbeafe", fg: "#1e40af" };
  if (pct >= 50) return { bg: "#eff6ff", fg: "#1d4ed8" };
  if (pct >= 25) return { bg: "#fef3c7", fg: "#92400e" };
  return { bg: "#fee2e2", fg: "#991b1b" };
}

export function zoneFill(delta: number): { fill: string; text: string } {
  if (delta >= 2.0) return { fill: "rgba(5, 150, 105, 0.34)", text: "#065f46" };
  if (delta >= 0.5) return { fill: "rgba(37, 99, 235, 0.22)", text: "#1e3a8a" };
  if (delta <= -2.0) return { fill: "rgba(220, 38, 38, 0.32)", text: "#991b1b" };
  if (delta <= -0.5) return { fill: "rgba(239, 68, 68, 0.19)", text: "#b91c1c" };
  return { fill: "rgba(113, 113, 122, 0.14)", text: "#27272a" };
}