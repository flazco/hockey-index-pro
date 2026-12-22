import { BRAND } from "../../config/brand";
import type { CSSProperties } from "react";
import { getTeamLogoUrl } from "../../design/teams";
import { proxyNhlAsset } from "./exportClipboard";
import type { CohortV2, PlayerCardV2, SlideKeyV2, TeamThemeV2 } from "./types";

export interface SemanticStyle {
  fg: string;
  bg: string;
  grad: string;
}

export function semanticStyle(pct: number | null | undefined): SemanticStyle {
  if (pct === null || pct === undefined) {
    return { fg: "#64748B", bg: "#F1F5F9", grad: "linear-gradient(90deg, #CBD5E1, #94A3B8)" };
  }
  if (pct >= 90) {
    return { fg: "#1D4ED8", bg: "#EFF6FF", grad: "linear-gradient(90deg, #3B82F6, #1D4ED8)" };
  }
  if (pct >= 70) {
    return { fg: "#0D9488", bg: "#F0FDFA", grad: "linear-gradient(90deg, #2DD4BF, #0D9488)" };
  }
  if (pct >= 45) {
    return { fg: "#475569", bg: "#F1F5F9", grad: "linear-gradient(90deg, #94A3B8, #64748B)" };
  }
  if (pct >= 25) {
    return { fg: "#D97706", bg: "#FFFBEB", grad: "linear-gradient(90deg, #FBBF24, #D97706)" };
  }
  return { fg: "#DC2626", bg: "#FEF2F2", grad: "linear-gradient(90deg, #F87171, #DC2626)" };
}

export function fmtMoney(val: number, decimals = 2): string {
  return `$${val.toFixed(decimals)}M`;
}

export function fmtSignedMoney(val: number, decimals = 2): string {
  return `${val >= 0 ? "+" : "-"}$${Math.abs(val).toFixed(decimals)}M`;
}

export function cohortLabel(cohort: CohortV2): string {
  return { C: "NHL CENTERS", W: "NHL WINGERS", D: "NHL DEFENSEMEN", G: "NHL GOALIES" }[cohort];
}

export function ordinalV2(n: number): string {
  const r = Math.max(1, Math.min(99, Math.round(n)));
  const m100 = r % 100;
  if (m100 >= 11 && m100 <= 13) return `${r}th`;
  const m10 = r % 10;
  return m10 === 1 ? `${r}st` : m10 === 2 ? `${r}nd` : m10 === 3 ? `${r}rd` : `${r}th`;
}

function accentInkColor(hex: string): string {
  const c = hex.replace("#", "");
  if (c.length !== 6) return "#FFFFFF";
  const r = parseInt(c.slice(0, 2), 16) / 255;
  const g = parseInt(c.slice(2, 4), 16) / 255;
  const b = parseInt(c.slice(4, 6), 16) / 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 ? "#111111" : "#FFFFFF";
}

export function FlagSvg({ iso3 }: { iso3: string }) {
  const code = iso3.toUpperCase();
  const renderFlag = () => {
    switch (code) {
      case "CAN":
        return (
          <>
            <rect width="18" height="12" fill="#FFFFFF" />
            <rect width="4.5" height="12" fill="#D80621" />
            <rect x="13.5" width="4.5" height="12" fill="#D80621" />
            <polygon points="9,2.6 10.2,5.6 12,5.1 10.6,7.4 11.1,8.6 9.4,8.3 9.4,9.8 8.6,9.8 8.6,8.3 6.9,8.6 7.4,7.4 6,5.1 7.8,5.6" fill="#D80621" />
          </>
        );
      case "USA":
        return (
          <>
            <rect width="18" height="12" fill="#FFFFFF" />
            {[0, 2, 4, 6, 8, 10].map((y) => (
              <rect key={y} y={y} width="18" height="1" fill="#B22234" />
            ))}
            <rect width="8" height="6.5" fill="#3C3B6E" />
          </>
        );
      case "SWE":
        return (
          <>
            <rect width="18" height="12" fill="#006AA7" />
            <rect x="5" width="2.6" height="12" fill="#FECC00" />
            <rect y="4.7" width="18" height="2.6" fill="#FECC00" />
          </>
        );
      case "FIN":
        return (
          <>
            <rect width="18" height="12" fill="#FFFFFF" />
            <rect x="5" width="3" height="12" fill="#003580" />
            <rect y="4.5" width="18" height="3" fill="#003580" />
          </>
        );
      case "CZE":
        return (
          <>
            <rect width="18" height="6" fill="#FFFFFF" />
            <rect y="6" width="18" height="6" fill="#D7141A" />
            <polygon points="0,0 8.5,6 0,12" fill="#11457E" />
          </>
        );
      case "RUS":
        return (
          <>
            <rect width="18" height="4" fill="#FFFFFF" />
            <rect y="4" width="18" height="4" fill="#0039A6" />
            <rect y="8" width="18" height="4" fill="#D52B1E" />
          </>
        );
      case "GER":
        return (
          <>
            <rect width="18" height="4" fill="#111111" />
            <rect y="4" width="18" height="4" fill="#DD0000" />
            <rect y="8" width="18" height="4" fill="#FFCE00" />
          </>
        );
      case "SUI":
        return (
          <>
            <rect width="18" height="12" fill="#D52B1E" />
            <rect x="7.5" y="2.5" width="3" height="7" fill="#FFFFFF" />
            <rect x="5.5" y="4.5" width="7" height="3" fill="#FFFFFF" />
          </>
        );
      case "SVK":
        return (
          <>
            <rect width="18" height="4" fill="#FFFFFF" />
            <rect y="4" width="18" height="4" fill="#0B4EA2" />
            <rect y="8" width="18" height="4" fill="#EE1C25" />
            <rect x="4" y="3.5" width="3.2" height="4.5" rx="1" fill="#EE1C25" stroke="#FFFFFF" strokeWidth="0.6" />
          </>
        );
      case "DEN":
        return (
          <>
            <rect width="18" height="12" fill="#C60C30" />
            <rect x="5.5" width="2.2" height="12" fill="#FFFFFF" />
            <rect y="4.9" width="18" height="2.2" fill="#FFFFFF" />
          </>
        );
      case "NOR":
        return (
          <>
            <rect width="18" height="12" fill="#BA0C2F" />
            <rect x="5" width="3.2" height="12" fill="#FFFFFF" />
            <rect y="4.4" width="18" height="3.2" fill="#FFFFFF" />
            <rect x="5.8" width="1.6" height="12" fill="#00205B" />
            <rect y="5.2" width="18" height="1.6" fill="#00205B" />
          </>
        );
      case "AUT":
        return (
          <>
            <rect width="18" height="4" fill="#ED2939" />
            <rect y="4" width="18" height="4" fill="#FFFFFF" />
            <rect y="8" width="18" height="4" fill="#ED2939" />
          </>
        );
      case "LAT":
        return (
          <>
            <rect width="18" height="12" fill="#9E3039" />
            <rect y="4.8" width="18" height="2.4" fill="#FFFFFF" />
          </>
        );
      case "FRA":
        return (
          <>
            <rect width="6" height="12" fill="#002395" />
            <rect x="6" width="6" height="12" fill="#FFFFFF" />
            <rect x="12" width="6" height="12" fill="#ED2939" />
          </>
        );
      default:
        return (
          <>
            <rect width="18" height="12" fill="#E2E8F0" />
            <text x="9" y="8.5" textAnchor="middle" fontSize="6" fontWeight="800" fill="#0F172A">
              {code.slice(0, 2)}
            </text>
          </>
        );
    }
  };

  return (
    <svg width="18" height="12" viewBox="0 0 18 12" style={{ borderRadius: 2, flexShrink: 0 }} aria-label={code}>
      {renderFlag()}
      <rect x="0.5" y="0.5" width="17" height="11" fill="none" stroke="#CBD5E1" strokeWidth="1" rx="1.5" />
    </svg>
  );
}

export function SemanticPill({ pct, large = false }: { pct: number | null; large?: boolean }) {
  const st = semanticStyle(pct);
  return (
    <span className={`tv2-pill ${large ? "lg" : ""}`} style={{ color: st.fg, background: st.bg }}>
      {pct === null ? "N/A" : pct}
    </span>
  );
}

/** Barre empilee Cycle / Rush / Rebound xG (V2.1) */
export function XgOriginBar({
  origin,
}: {
  origin: { cycle_pct: number; rush_pct: number; rebound_pct: number; cycle_xg?: number; rush_xg?: number; rebound_xg?: number };
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <span className="tv2-cell-lbl">ixG ORIGIN · CYCLE / RUSH / REBOUND</span>
        {origin.rush_xg !== undefined && (
          <span style={{ fontSize: 9.5, fontWeight: 600, color: "#64748B" }}>
            {origin.cycle_xg?.toFixed(1)} · {origin.rush_xg?.toFixed(1)} · {origin.rebound_xg?.toFixed(1)} xG
          </span>
        )}
      </div>
      <div style={{ display: "flex", height: 9, borderRadius: 999, overflow: "hidden", background: "#EDF2F7" }}>
        <div style={{ width: `${origin.cycle_pct}%`, background: "#1D4ED8" }} />
        <div style={{ width: `${origin.rush_pct}%`, background: "#0D9488" }} />
        <div style={{ width: `${origin.rebound_pct}%`, background: "#D97706" }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9.8, fontWeight: 700, color: "#475569" }}>
        <span><strong style={{ color: "#1D4ED8" }}>●</strong> CYCLE {origin.cycle_pct}%</span>
        <span><strong style={{ color: "#0D9488" }}>●</strong> RUSH {origin.rush_pct}%</span>
        <span><strong style={{ color: "#D97706" }}>●</strong> REBOUND {origin.rebound_pct}%</span>
      </div>
    </div>
  );
}

export function DivergentSplitRow({ label, pct }: { label: string; pct: number }) {
  const clamped = Math.max(35, Math.min(65, pct));
  const delta = clamped - 50;
  const widthPct = (Math.abs(delta) / 15) * 50;
  const leftPct = delta >= 0 ? 50 : 50 - widthPct;
  const mappedTier = Math.max(5, Math.min(99, Math.round(50 + (pct - 50) * 4.0)));
  const st = semanticStyle(mappedTier);

  return (
    <div style={{ display: "grid", gridTemplateColumns: "92px 1fr 48px", alignItems: "center", gap: 8 }}>
      <span style={{ fontSize: 10.5, fontWeight: 600, color: "#475569" }}>{label}</span>
      <div className="tv2-bar-track" style={{ height: 10 }}>
        <div className="tv2-bar-mid" />
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: `${leftPct}%`,
            width: `${Math.max(2, widthPct)}%`,
            background: st.grad,
            borderRadius: 999,
          }}
        />
      </div>
      <span style={{ textAlign: "right", fontSize: 11, fontWeight: 800, color: st.fg }}>{pct.toFixed(1)}%</span>
    </div>
  );
}

/** En-tete WCAG moderne (pilule de navigation retiree pour un rendu 100% editorial) */
export function TriptyqueHeader({
  player,
  theme,
}: {
  player: PlayerCardV2;
  theme: TeamThemeV2;
  activeSlide?: SlideKeyV2;
}) {
  const id = player.identity;
  const ov = player.overview;
  const sg = player.sample_guard;
  const capHit = ov.valuation_3y.cap_hit_m;
  const logoUrl = proxyNhlAsset(getTeamLogoUrl(id.team_code));
  const headshotUrl = proxyNhlAsset(
    id.headshot_url || `https://assets.nhle.com/mugs/nhl/${player.meta.season_id}/${id.team_code}/${id.nhl_id}.png`
  );
  const fallbackUrl = proxyNhlAsset(`https://assets.nhle.com/mugs/nhl/latest/${id.nhl_id}.png`);
  const sId = player.meta.season_id;
  const seasonPretty = sId.length === 8 ? `${sId.slice(0, 4)}–${sId.slice(6, 8)}` : sId;

  const headerVars = {
    "--h-bg": theme.header_bg,
    "--h-accent": theme.header_accent,
    "--h-text": theme.header_text,
    "--h-muted": theme.header_muted,
    "--h-accent-ink": accentInkColor(theme.header_accent),
  } as CSSProperties;

  return (
    <header className="tv2-header" style={headerVars}>
      <img className="tv2-watermark" src={logoUrl} alt="" aria-hidden="true" />

      <div className="tv2-header-left">
        <div className="tv2-avatar">
          <img
            src={headshotUrl}
            alt={`${id.first_name} ${id.last_name}`}
            onError={(e) => {
              const img = e.currentTarget;
              if (img.src !== fallbackUrl) img.src = fallbackUrl;
              else img.src = logoUrl;
            }}
          />
        </div>

        <div className="tv2-ident">
          <div className="tv2-name-row">
            {id.jersey_number > 0 && <span className="tv2-jersey">#{id.jersey_number}</span>}
            <h1 className="tv2-name">
              {id.first_name} {id.last_name}
            </h1>
          </div>

          <div className="tv2-bio-line">
            <FlagSvg iso3={id.nationality_iso3} />
            <strong>{id.nationality_iso3}</strong>
            <span className="tv2-bio-sep">·</span>
            <strong>{id.team_code}</strong>
            {id.prev_team_code && <span>(ex-{id.prev_team_code})</span>}
            <span className="tv2-bio-sep">·</span>
            <span>{id.effective_pos}</span>
            <span className="tv2-bio-sep">·</span>
            <span>{id.age} YRS</span>
            <span className="tv2-bio-sep">·</span>
            <span>{id.height_weight}</span>
            <span className="tv2-bio-sep">·</span>
            <span>
              {id.cohort === "G" ? "CATCHES" : "SHOOTS"} {id.shoots_catches}
            </span>
            {capHit > 0 && (
              <>
                <span className="tv2-bio-sep">·</span>
                <span>
                  {fmtMoney(capHit)}
                  {ov.valuation_3y.expiry_year > 0 ? ` (${ov.valuation_3y.expiry_status} ${ov.valuation_3y.expiry_year})` : ""}
                </span>
              </>
            )}
          </div>

          <div className="tv2-tag-row">
            <span className="tv2-chip accent">{id.archetype}</span>
            {id.line_tags.map((tag) => (
              <span key={tag} className="tv2-chip">
                {tag}
              </span>
            ))}
            {ov.valuation_3y.is_elc && <span className="tv2-chip">ELC</span>}
            {sg.low_sample_flag && <span className="tv2-chip warn">LOW SAMPLE</span>}
          </div>
        </div>
      </div>

      <div className="tv2-header-right">
        <span className="tv2-season-kicker">{seasonPretty} NHL SCOUTING REPORT</span>
        <div className="tv2-header-ovr">
          <div className="tv2-header-ovr-meta">
            <span>INDEX OVR</span>
            <span>
              {ordinalV2(ov.cohort_pct).toUpperCase()} {id.cohort} · CI ±{ov.ovr_ci.toFixed(1)}
            </span>
          </div>
          <span className="tv2-header-ovr-num">{ov.index_ovr}</span>
        </div>
      </div>
    </header>
  );
}

export function TriptyqueFooter({
  slideLabel,
}: {
  slideLabel?: string;
  teamCode?: string;
  snapshotUtc?: string;
}) {
  const now = new Date();
  const exportDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  return (
    <footer
      className="tv2-footer"
      data-slide-label={slideLabel ?? ""}
      style={{ alignItems: "center" }}
    >
      <div
        className="tv2-footer-brand"
        style={{ display: "flex", alignItems: "center", gap: "10px" }}
      >
        <img
          src="/brand/Bruins-Numbers-Badge.png"
          alt={BRAND.author}
          style={{
            width: "34px",
            height: "34px",
            borderRadius: "9999px",
            objectFit: "cover",
            backgroundColor: "#0A0A0C", border: "1.5px solid #FFB81C",
            display: "block",
            flexShrink: 0,
          }}
        />
        <span
          style={{
            color: "#0F172A",
            fontSize: "15px",
            fontWeight: 700,
            lineHeight: 1,
            textTransform: "none",
            letterSpacing: "0.01em",
          }}
        >
          {BRAND.cardSignature}
        </span>
      </div>
      <div
        style={{
          color: "#64748B",
          fontSize: "13px",
          fontWeight: 600,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        {exportDate}
      </div>
    </footer>
  );
}