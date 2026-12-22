import { Trajectory5YSvg } from "./charts";
import {
  SemanticPill,
  TriptyqueFooter,
  TriptyqueHeader,
  cohortLabel,
  fmtMoney,
  fmtSignedMoney,
  semanticStyle,
} from "./primitives";
import type { GradeDomainV2, PlayerCardV2, RatioV2, TeamThemeV2 } from "./types";

interface Slide01Props {
  player: PlayerCardV2;
  theme: TeamThemeV2;
  ratio: RatioV2;
  salaryCapM: number;
}

function lightSafeColor(theme: TeamThemeV2): string {
  const c = theme.header_bg.replace("#", "");
  if (c.length === 6) {
    const r = parseInt(c.slice(0, 2), 16) / 255;
    const g = parseInt(c.slice(2, 4), 16) / 255;
    const b = parseInt(c.slice(4, 6), 16) / 255;
    if (0.2126 * r + 0.7152 * g + 0.0722 * b < 0.65 && theme.header_bg !== "#111111") {
      return theme.header_bg;
    }
  }
  return "#1D4ED8";
}

function formatKpiValue(key: string, val: string | number): string {
  if (typeof val !== "number") return String(val);
  if (key === "SV%") return val.toFixed(3);
  if (key === "GAA" || key === "P/60" || key === "ixG") return val.toFixed(2);
  if (key === "GSAx") return `${val >= 0 ? "+" : ""}${val.toFixed(1)}`;
  if (key === "QS%") return `${Math.round(val)}%`;
  return String(val);
}

function GradeQuadrant({ domain, idx }: { domain: GradeDomainV2; idx: number }) {
  const gVal = domain.vs_avg_goals ?? 0;
  const gCol = gVal > 0 ? "#0D9488" : gVal < 0 ? "#DC2626" : "#64748B";
  const isLeft = idx % 2 === 0;
  const isTop = idx < 2;

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 12,
        padding: `${isTop ? 6 : 18}px ${isLeft ? 22 : 4}px ${isTop ? 18 : 6}px ${isLeft ? 4 : 22}px`,
        borderRight: isLeft ? "1px solid #EDF2F7" : undefined,
        borderBottom: isTop ? "1px solid #EDF2F7" : undefined,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <span style={{ fontSize: 13, fontWeight: 800, letterSpacing: "0.05em", color: "#0F172A" }}>{domain.title}</span>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {domain.vs_avg_label && (
            <span style={{ fontSize: 11, fontWeight: 700, color: gCol }}>{domain.vs_avg_label}</span>
          )}
          <SemanticPill pct={domain.avg_pct} large />
        </div>
      </div>

      <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "space-evenly", gap: 12 }}>
        {domain.items.map((it) => {
          const st = semanticStyle(it.pct);
          return (
            <div key={it.key} style={{ display: "grid", gridTemplateColumns: "1fr 42px", alignItems: "center", gap: 10 }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 5 }}>
                  <span style={{ fontSize: 12.2, fontWeight: 600, color: it.pct === null ? "#94A3B8" : "#0F172A" }}>
                    {it.label}
                  </span>
                  <span style={{ fontSize: 10.8, fontWeight: 600, color: "#64748B" }}>{it.detail}</span>
                </div>
                <div className="tv2-bar-track">
                  <div className="tv2-bar-mid" />
                  {it.pct !== null && (
                    <div className="tv2-bar-fill" style={{ width: `${Math.max(4, it.pct)}%`, background: st.grad }} />
                  )}
                </div>
              </div>
              <SemanticPill pct={it.pct} />
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function Slide01Overview({ player, theme, ratio, salaryCapM }: Slide01Props) {
  const id = player.identity;
  const ov = player.overview;
  const isG = id.cohort === "G";
  const val = ov.valuation_3y;
  const hasCap = val.cap_hit_m > 0;
  const lineAccent = lightSafeColor(theme);
  const kpiEntries = Object.entries(ov.headline_kpis).slice(0, 6);

  const irsStyle =
    ov.irs_dynamics.status === "DUE FOR REBOUND"
      ? { fg: "#1D4ED8", bg: "#EFF6FF", brd: "#BFDBFE" }
      : ov.irs_dynamics.status === "RUNNING HOT"
        ? { fg: "#B45309", bg: "#FFFBEB", brd: "#FDE68A" }
        : { fg: "#0F766E", bg: "#F0FDFA", brd: "#99F6E4" };

  /* ZONE 1 : Bandeau executif moderne */
  const executiveStrip = (
    <div className="tv2-mod" style={{ padding: "12px 18px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
        <div style={{ flex: 1.5, display: "grid", gridTemplateColumns: `repeat(${kpiEntries.length}, minmax(0, 1fr))`, gap: 8 }}>
          {kpiEntries.map(([k, v]) => (
            <div key={k} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="tv2-cell-lbl" style={k === "ixG" ? { textTransform: "none" } : undefined}>{k}</span>
              <span style={{ fontSize: 20, fontWeight: 800, letterSpacing: "-0.025em", color: "#0F172A", lineHeight: 1.1 }}>
                {formatKpiValue(k, v)}
              </span>
            </div>
          ))}
        </div>

        <div style={{ width: 1, height: 38, background: "#E2E8F0", flexShrink: 0 }} />

        <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 136 }}>
          <span className="tv2-cell-lbl">3Y TRUE WAR</span>
          <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
            <span style={{ fontSize: 22, fontWeight: 800, letterSpacing: "-0.025em", lineHeight: 1.1, color: ov.true_war_3y >= 0 ? "#0D9488" : "#DC2626" }}>
              {ov.true_war_3y >= 0 ? "+" : ""}{ov.true_war_3y.toFixed(1)}
            </span>
            <span style={{ fontSize: 10.5, fontWeight: 600, color: "#64748B", whiteSpace: "nowrap" }}>
              {ov.valuation_3y.yearly?.[0]?.season ?? "Saison"}: {ov.season_war >= 0 ? "+" : ""}{ov.season_war.toFixed(1)}
            </span>
          </div>
        </div>

        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 2,
            minWidth: 205,
            textAlign: "right",
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
            borderRadius: 10,
            padding: "7px 12px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 6 }}>
            {val.is_elc && (
              <span className="tv2-pill" style={{ color: "#1D4ED8", background: "#EFF6FF", minWidth: 28, height: 16, fontSize: 9 }}>
                ELC
              </span>
            )}
            <span className="tv2-cell-lbl">FAIR VALUE · SURPLUS</span>
          </div>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "flex-end", gap: 8 }}>
            <span style={{ fontSize: 21, fontWeight: 800, letterSpacing: "-0.025em", lineHeight: 1.1, color: "#0F172A" }}>
              {fmtMoney(val.fair_value_m)}
            </span>
            <span
              style={{
                fontSize: 11.8,
                fontWeight: 800,
                whiteSpace: "nowrap",
                color: hasCap ? (val.surplus_m >= 0 ? "#0D9488" : "#DC2626") : "#64748B",
              }}
            >
              {hasCap ? `${fmtSignedMoney(val.surplus_m)}/yr` : `@ $${salaryCapM.toFixed(0)}M`}
            </span>
          </div>
        </div>
      </div>
    </div>
  );

  /* ZONE 2 : Gradeboard 12D */
  const gradeboardMod = (
    <div className="tv2-mod" style={{ flex: 1, padding: "15px 20px" }}>
      <div className="tv2-mod-head" style={{ marginBottom: 8 }}>
        <span className="tv2-mod-title">12-Dimension Gradeboard · Goals vs NHL Avg</span>
        <span className="tv2-mod-sub">PERCENTILES 1-99 VS {cohortLabel(id.cohort)} · OVR 55 = AVG</span>
      </div>
      <div style={{ flex: 1, display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gridTemplateRows: "repeat(2, minmax(0, 1fr))" }}>
        {ov.gradeboard_12d.map((dom, idx) => (
          <GradeQuadrant key={dom.key} domain={dom} idx={idx} />
        ))}
      </div>
    </div>
  );

  /* ZONE 3A : Trajectoire 5 ans */
  const trajectoryMod = (
    <div className="tv2-mod" style={{ flex: 1.15, padding: "14px 18px" }}>
      <div className="tv2-mod-head" style={{ marginBottom: 4 }}>
        <span className="tv2-mod-title">5-Year WAR Trajectory (P10-P90)</span>
        <span className="tv2-mod-sub">TREND {ov.its_dynamics.z_score >= 0 ? "+" : ""}{ov.its_dynamics.z_score.toFixed(2)} SD</span>
      </div>
      <div style={{ flex: 1, display: "flex", alignItems: "center" }}>
        <Trajectory5YSvg points={ov.war_trajectory_5y} accent={lineAccent} />
      </div>
    </div>
  );

  /* ZONE 3B : Verdict & Dynamiques */
  const verdictMod = (
    <div className="tv2-mod" style={{ flex: 0.85, padding: "14px 18px", justifyContent: "space-between", gap: 12 }}>
      <div className="tv2-mod-head" style={{ marginBottom: 0 }}>
        <span className="tv2-mod-title">Verdict &amp; Dynamics</span>
        <span className="tv2-mod-sub">{id.deployment_tag}</span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 14 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <span className="tv2-cell-lbl">SHORT-TERM VARIANCE</span>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span
              style={{
                fontSize: 10.2,
                fontWeight: 800,
                padding: "3px 9px",
                borderRadius: 999,
                color: irsStyle.fg,
                background: irsStyle.bg,
                border: `1px solid ${irsStyle.brd}`,
                whiteSpace: "nowrap",
              }}
            >
              {ov.irs_dynamics.status}
            </span>
          </div>
          <span style={{ fontSize: 10.5, color: "#64748B" }}>{ov.irs_dynamics.note}</span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 5, borderLeft: "1px solid #EDF2F7", paddingLeft: 14 }}>
          <span className="tv2-cell-lbl">{isG ? "WORKLOAD & L5 FORM" : "84-GAME PACE"}</span>
          <span style={{ fontSize: 15, fontWeight: 800, color: "#0F172A", letterSpacing: "-0.015em" }}>{String(ov.pace_84gp).replace(/ - /g, " · ")}</span>
          <span style={{ fontSize: 10.5, color: "#64748B" }}>
            {ov.its_dynamics.label} · {hasCap ? `Cap ${val.cap_pct.toFixed(1)}%` : "Unsigned"}
          </span>
        </div>
      </div>

      <p
        style={{
          margin: 0,
          padding: "10px 12px",
          borderRadius: 10,
          background: "#F8FAFC",
          border: "1px solid #EDF2F7",
          fontSize: 11.8,
          lineHeight: 1.5,
          color: "#334155",
          fontWeight: 500,
        }}
      >
        {player.full_log.scouting_dna_text}
      </p>
    </div>
  );

  return (
    <article id="export-card" className={`tv2-card ${ratio === "4:5" ? "ratio-4x5" : "ratio-4x3"}`}>
      <div className="tv2-inner">
        <TriptyqueHeader player={player} theme={theme} activeSlide="overview" />

        {ratio === "4:5" ? (
          <div className="tv2-body">
            {executiveStrip}
            {gradeboardMod}
            <div style={{ display: "grid", gridTemplateColumns: "1.18fr 0.82fr", gap: 14, minHeight: 270 }}>
              {trajectoryMod}
              {verdictMod}
            </div>
          </div>
        ) : (
          <div className="tv2-body">
            {executiveStrip}
            <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1.32fr 0.88fr", gap: 14, minHeight: 0 }}>
              {gradeboardMod}
              <div style={{ display: "flex", flexDirection: "column", gap: 14, minHeight: 0 }}>
                {trajectoryMod}
                {verdictMod}
              </div>
            </div>
          </div>
        )}

        <TriptyqueFooter slideLabel="01 / 03 · OVERVIEW" teamCode={id.team_code} snapshotUtc={player.meta.snapshot_utc} />
      </div>
    </article>
  );
}