import type { CSSProperties } from "react";
import { BrandFooter } from "../../../components/BrandFooter";
import { getTeamHeroColors, getTeamLogoUrl, NHL_TEAM_META } from "../../../design/teams";
import type { PlayerCardProfile, PlayerCardsArtifact, PlayerDomain } from "../../../types/artifacts";
import { DynamicTrajectoryConeSvg, ShotTypeBar } from "../charts/AnalyticsCharts";
import { GoalieZoneMapSvg, SkaterShotMapSvg } from "../charts/RinkCharts";
import { fmtSignedMoney, ordinal, tierColor } from "../helpers";

interface Slide1Props {
  player: PlayerCardProfile;
  data: PlayerCardsArtifact;
  fmtClass: string;
  isDark: boolean;
  accent: string;
  cardThemeVars: CSSProperties;
  headshotUrl: string;
  headshotFallback: string;
}

function UnifiedGradeQuad({ domain }: { domain: PlayerDomain }) {
  const avgCol = domain.avg_pct !== null ? tierColor(domain.avg_pct) : "#71717a";
  const gVal = domain.vs_avg_goals ?? 0;
  const gColor = gVal > 0 ? "var(--c-green)" : gVal < 0 ? "var(--c-red)" : "var(--c-ink-soft)";

  return (
    <div className="v9-grade-quad" style={{ "--dom-col": avgCol } as CSSProperties}>
      <div className="v9-quad-head">
        <span className="v9-quad-title">{domain.title}</span>
        <div className="v9-quad-right">
          {domain.vs_avg_label && (
            <span className="v9-quad-delta" style={{ color: gColor }}>
              {domain.vs_avg_label}
            </span>
          )}
          <span className="v9-quad-score">{domain.avg_pct !== null ? domain.avg_pct : "N/A"}</span>
        </div>
      </div>

      <div className="v9-sub-list">
        {domain.items.map((it) => {
          const isNa = it.pct === null || it.pct === undefined;
          const col = isNa ? "#71717a" : tierColor(it.pct!);
          return (
            <div className="v9-sub-row" key={it.key}>
              <div>
                <div className="v9-sub-top">
                  <span className="v9-sub-lbl">{it.label}</span>
                  <span className="v9-sub-det">{it.detail}</span>
                </div>
                {isNa ? (
                  <div className="pbar-na" style={{ height: 9, opacity: 0.35 }} />
                ) : (
                  <div className="v9-bar-track">
                    <div className="v9-bar-tick" style={{ left: "25%" }} />
                    <div className="v9-bar-tick" style={{ left: "50%", background: "rgba(161,161,170,0.45)" }} />
                    <div className="v9-bar-tick" style={{ left: "75%" }} />
                    <div className="v9-bar-fill" style={{ width: `${Math.max(4, it.pct!)}%`, background: col }} />
                  </div>
                )}
              </div>
              <span className={`v9-sub-pill ${isNa ? "na" : ""}`} style={!isNa ? { background: col } : undefined}>
                {isNa ? "N/A" : it.pct}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function EdgeTile({ label, value, pct }: { label: string; value: string; pct?: number | null }) {
  const p = pct !== null && pct !== undefined ? Math.min(99, Math.max(1, Math.round(pct))) : null;
  const col = p !== null ? tierColor(p) : "#71717a";
  return (
    <div className="v9-edge-tile">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 4 }}>
        <span className="v9-cell-lbl" style={{ fontSize: 8.2 }}>{label}</span>
        {p !== null && (
          <span className="edge-tile-pct" style={{ background: col }}>
            {ordinal(p)}
          </span>
        )}
      </div>
      <div className="v9-cell-val" style={{ fontSize: 15, marginTop: 1 }}>{value}</div>
    </div>
  );
}

export function Slide1Flagship({
  player,
  data,
  fmtClass,
  isDark,
  accent,
  cardThemeVars,
  headshotUrl,
  headshotFallback,
}: Slide1Props) {
  const isGoalie = player.pos === "G";
  const heroColors = getTeamHeroColors(player.team);
  const fullTeam = NHL_TEAM_META[player.team]?.name ?? player.team;
  const c = player.contract;
  const bx = player.box;
  const gl = player.goalie;
  const oi = player.on_ice;
  const ed = player.edge;
  const pr = player.progression;
  const w = oi.with_vs_without;
  const hasCap = c.cap_hit_m > 0;
  const domains = player.domains ?? [];
  const yearly = c.yearly ?? [];
  const lastName = player.name.split(" ").slice(-1)[0].toUpperCase();

  return (
    <article id="export-card" className={`v9-card ${isDark ? "v9-dark" : ""} ${fmtClass}`} style={cardThemeVars}>
      <header className={`v5-hero ${heroColors.isLight ? "hero-light" : ""}`} style={{ padding: "14px 24px" }}>
        <img className="v5-watermark" src={getTeamLogoUrl(player.team)} alt="" aria-hidden="true" />

        <div className="fs-headshot" style={{ width: 88, height: 88 }}>
          <img
            src={headshotUrl}
            alt={player.name}
            onError={(e) => {
              const img = e.currentTarget;
              if (img.src !== headshotFallback) img.src = headshotFallback;
              else img.src = getTeamLogoUrl(player.team);
            }}
          />
        </div>

        <div className="fs-identity">
          <div className="fs-top-tags">
            {player.bio.sweater > 0 && <span className="fs-jersey">#{player.bio.sweater}</span>}
            <span className="fs-arch-pill">{player.archetype}</span>
            <span className="fs-arch-pill" style={{ background: "rgba(0,0,0,0.72)" }}>
              {ordinal(player.war_pct).toUpperCase()} PCT ({player.pos})
            </span>
          </div>
          <h1 className="fs-name" style={{ fontSize: 48 }}>{player.name}</h1>
          <div className="fs-bio-line" style={{ marginTop: 5 }}>
            <strong>{fullTeam}</strong>
            <span>·</span>
            <span className="num">{player.pos}</span>
            <span>·</span>
            <span className="num">{player.bio.age} YRS</span>
            {player.bio.height !== "—" && (
              <>
                <span>·</span>
                <span className="num">{player.bio.height} / {player.bio.weight} LBS</span>
              </>
            )}
            {player.bio.shoots !== "—" && (
              <>
                <span>·</span>
                <span className="num">{isGoalie ? "CATCHES" : "SHOOTS"} {player.bio.shoots}</span>
              </>
            )}
            {hasCap && (
              <>
                <span>·</span>
                <span className="num">${c.cap_hit_m.toFixed(2)}M ({c.expiry_status} {c.expiry_year})</span>
              </>
            )}
          </div>
        </div>

        <div className="v5-hero-kpis">
          <div className="v5-ovr-block">
            <div className="fs-hkpi-lbl">INDEX OVR</div>
            <div className="v5-ovr-num">{player.ovr}</div>
            <div className="fs-hkpi-sub">CI ±{player.ovr_ci.toFixed(1)}</div>
          </div>

          <div className="fs-hkpi">
            <div className="fs-hkpi-lbl">3Y TRUE WAR</div>
            <div className="fs-hkpi-val">
              {player.talent_war_84 >= 0 ? "+" : ""}{player.talent_war_84.toFixed(1)}
            </div>
            <div className="fs-hkpi-sub">
              26–27: {player.season_war_84 >= 0 ? "+" : ""}{player.season_war_84.toFixed(1)}
            </div>
          </div>

          <div className="fs-hkpi">
            <div className="fs-hkpi-lbl">{hasCap ? "FAIR / SURPLUS" : "FAIR VALUE"}</div>
            <div className="fs-hkpi-val">${c.fair_value_m.toFixed(1)}M</div>
            <div
              className="fs-hkpi-sub"
              style={{ fontWeight: 700, color: hasCap ? (c.surplus_m >= 0 ? "#4ade80" : "#f87171") : "rgba(255,255,255,0.78)" }}
            >
              {hasCap ? `${fmtSignedMoney(c.surplus_m, 1)} / YR` : `@ $${data.summary.salary_cap_m.toFixed(0)}M CAP`}
            </div>
          </div>
        </div>
      </header>

      {/* RUBAN PRODUCTION */}
      <div className="v5-prod-ribbon">
        {isGoalie ? (
          <>
            <div className="v5-prod-items">
              <span className="v5-prod-stat"><span className="v5-prod-lbl">GP</span><span className="v5-prod-val">{bx.gp}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">REC</span><span className="v5-prod-val">{gl.wins}-{gl.losses}-{gl.otl}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">SV%</span><span className="v5-prod-val">{gl.sv_pct.toFixed(3)}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">GAA</span><span className="v5-prod-val">{gl.gaa.toFixed(2)}</span></span>
              <span className="v5-prod-stat">
                <span className="v5-prod-lbl">GSAx</span>
                <span className="v5-prod-val" style={{ color: gl.gsax_raw >= 0 ? "#4ade80" : "#f87171" }}>
                  {gl.gsax_raw >= 0 ? "+" : ""}{gl.gsax_raw.toFixed(1)}
                </span>
              </span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">QS%</span><span className="v5-prod-val">{gl.qs_pct.toFixed(0)}%</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">SO</span><span className="v5-prod-val">{gl.shutouts}</span></span>
            </div>
            <span className="v5-prod-pace">
              {gl.xga.toFixed(1)} xGA · L5 GSAx {(gl.last5_gsax ?? 0) >= 0 ? "+" : ""}{(gl.last5_gsax ?? 0).toFixed(1)}
            </span>
          </>
        ) : (
          <>
            <div className="v5-prod-items">
              <span className="v5-prod-stat"><span className="v5-prod-lbl">GP</span><span className="v5-prod-val">{bx.gp}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">G</span><span className="v5-prod-val">{bx.goals}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">A</span><span className="v5-prod-val">{bx.assists}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">PTS</span><span className="v5-prod-val" style={{ color: accent }}>{bx.points}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">P/60</span><span className="v5-prod-val">{bx.p60.toFixed(2)}</span></span>
              <span className="v5-prod-stat"><span className="v5-prod-lbl">ixG</span><span className="v5-prod-val">{bx.ixg.toFixed(1)}</span></span>
              <span className="v5-prod-stat">
                <span className="v5-prod-lbl">G−xG</span>
                <span className="v5-prod-val" style={{ color: bx.g_minus_xg >= 0 ? "#4ade80" : "#f87171" }}>
                  {bx.g_minus_xg >= 0 ? "+" : ""}{bx.g_minus_xg.toFixed(1)}
                </span>
              </span>
              {oi.has_nst && (
                <>
                  <span className="v5-prod-stat"><span className="v5-prod-lbl">HDCF%</span><span className="v5-prod-val">{oi.hdcf_pct.toFixed(1)}%</span></span>
                  <span className="v5-prod-stat"><span className="v5-prod-lbl">PDO</span><span className="v5-prod-val">{oi.pdo.toFixed(3)}</span></span>
                </>
              )}
              <span className="v5-prod-stat"><span className="v5-prod-lbl">TOI</span><span className="v5-prod-val">{bx.toi_pg.toFixed(1)}</span></span>
            </div>
            <span className="v5-prod-pace">
              84-GP PACE: {bx.pace_g}G · {Math.max(0, bx.pace_pts - bx.pace_g)}A · {bx.pace_pts}P
            </span>
          </>
        )}
      </div>

      {/* CORPS SLIDE 1 V9 — ÉPURÉ & CHIRURGICAL */}
      <div className="v9-body-s1">
        {/* COLONNE GAUCHE : GRADEBOARD UNIFIÉ + IMPACT ON/OFF CHIFFRÉ + CONTRAT COMPACT */}
        <div className="v9-col">
          <div className="v9-panel" style={{ flex: 1 }}>
            <div className="v9-sec-head" style={{ marginBottom: 4 }}>
              <span className="v9-sec-title">12-Dimension Gradeboard · Goals vs NHL Avg</span>
              <span className="v9-sec-sub">
                PERCENTILES 1–99 VS NHL {isGoalie ? "GOALIES" : player.pos === "D" ? "DEFENSEMEN" : "FORWARDS"}
              </span>
            </div>
            <div className="v9-grade-matrix">
              {domains.map((dom) => (
                <UnifiedGradeQuad key={dom.key} domain={dom} />
              ))}
            </div>
          </div>

          {isGoalie ? (
            <div className="v9-panel tinted">
              <div className="v9-sec-head" style={{ marginBottom: 7 }}>
                <span className="v9-sec-title">Defensive Environment &amp; Workload</span>
                <span className="v9-sec-sub">TEAM SHOT CONTEXT · GSAx/60</span>
              </div>
              <div className="v9-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">FACED xGA / 60</div>
                  <div className="v9-cell-val">{gl.env_xga_60.toFixed(2)}</div>
                </div>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">SLOT SA / 60</div>
                  <div className="v9-cell-val">{gl.hd_sa_60.toFixed(1)}</div>
                </div>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">GSAx / 60</div>
                  <div className="v9-cell-val" style={{ color: (gl.gsax_60 ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                    {(gl.gsax_60 ?? 0) >= 0 ? "+" : ""}{(gl.gsax_60 ?? 0).toFixed(2)}
                  </div>
                </div>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">5v5 / PK GSAx</div>
                  <div className="v9-cell-val" style={{ fontSize: 13 }}>
                    <span style={{ color: gl.ev_gsax >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {gl.ev_gsax >= 0 ? "+" : ""}{gl.ev_gsax.toFixed(1)}
                    </span>
                    <span style={{ color: "var(--c-ink-faint)" }}> / </span>
                    <span style={{ color: gl.pk_gsax >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {gl.pk_gsax >= 0 ? "+" : ""}{gl.pk_gsax.toFixed(1)}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          ) : (
            w && (
              <div className="v9-panel tinted">
                <div className="v9-sec-head" style={{ marginBottom: 7 }}>
                  <span className="v9-sec-title">5v5 On-Ice Impact · With vs Bench</span>
                  <span className="v9-sec-sub">TEAM RATES WHEN {lastName} IS ON vs OFF</span>
                </div>
                <div className="v9-impact-strip">
                  <div className="v9-impact-card">
                    <div className="v9-impact-top">
                      <span>TEAM xGF / 60</span>
                      <span style={{ color: w.rel_xgf_60 >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                        {w.rel_xgf_60 >= 0 ? "+" : ""}{w.rel_xgf_60.toFixed(2)}
                      </span>
                    </div>
                    <div className="v9-impact-main">
                      <span className="v9-impact-num">{w.on_xgf_60.toFixed(2)}</span>
                      <span className="v9-impact-off">OFF {w.off_xgf_60.toFixed(2)}</span>
                    </div>
                  </div>

                  <div className="v9-impact-card">
                    <div className="v9-impact-top">
                      <span>TEAM xGA / 60</span>
                      <span style={{ color: w.rel_xga_60 <= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                        {w.rel_xga_60 >= 0 ? "+" : ""}{w.rel_xga_60.toFixed(2)}
                      </span>
                    </div>
                    <div className="v9-impact-main">
                      <span className="v9-impact-num">{w.on_xga_60.toFixed(2)}</span>
                      <span className="v9-impact-off">OFF {w.off_xga_60.toFixed(2)}</span>
                    </div>
                  </div>

                  <div className="v9-impact-card">
                    <div className="v9-impact-top">
                      <span>TEAM 5v5 xGF%</span>
                      <span style={{ color: w.on_xgf_pct - w.off_xgf_pct >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                        {w.on_xgf_pct - w.off_xgf_pct >= 0 ? "+" : ""}{(w.on_xgf_pct - w.off_xgf_pct).toFixed(1)}%
                      </span>
                    </div>
                    <div className="v9-impact-main">
                      <span className="v9-impact-num" style={{ color: accent }}>{w.on_xgf_pct.toFixed(1)}%</span>
                      <span className="v9-impact-off">OFF {w.off_xgf_pct.toFixed(1)}%</span>
                    </div>
                  </div>
                </div>
              </div>
            )
          )}

          {/* BANDEAU CONTRAT 3 ANS COMPACT (ZÉRO MINI-BARRE) */}
          <div className="v9-panel">
            <div className="v9-sec-head" style={{ marginBottom: 7 }}>
              <span className="v9-sec-title">Contract &amp; 3-Year Valuation</span>
              <span className="v9-sec-sub">
                {hasCap
                  ? `${c.years_left}YR LEFT · ${c.expiry_status} ${c.expiry_year} · $${data.summary.salary_cap_m.toFixed(0)}M CAP`
                  : `@ $${data.summary.salary_cap_m.toFixed(0)}M SALARY CAP`}
              </span>
            </div>
            <div className="v9-contract-strip">
              <div className="v9-cell">
                <div className="v9-cell-lbl">CAP HIT</div>
                <div className="v9-cell-val">{hasCap ? `$${c.cap_hit_m.toFixed(2)}M` : "—"}</div>
              </div>
              <div className="v9-cell">
                <div className="v9-cell-lbl">FAIR VALUE</div>
                <div className="v9-cell-val" style={{ color: "var(--c-green)" }}>${c.fair_value_m.toFixed(2)}M</div>
              </div>
              <div className="v9-cell">
                <div className="v9-cell-lbl">ANNUAL SURPLUS</div>
                <div className="v9-cell-val" style={{ color: hasCap ? (c.surplus_m >= 0 ? "var(--c-green)" : "var(--c-red)") : "var(--c-ink-faint)" }}>
                  {hasCap ? fmtSignedMoney(c.surplus_m, 2) : `3Y $${c.value_3y_m.toFixed(1)}M`}
                </div>
              </div>
              <div className="v9-cell">
                <div className="v9-year-pills">
                  {yearly.slice(0, 3).map((yr) => (
                    <div className="v9-year-line" key={yr.season}>
                      <span>{yr.season}</span>
                      <span style={{ color: yr.surplus_m !== null ? (yr.surplus_m >= 0 ? "var(--c-green)" : "var(--c-red)") : "var(--c-ink-faint)" }}>
                        ${yr.fair_m.toFixed(1)}M {yr.surplus_m !== null ? `(${fmtSignedMoney(yr.surplus_m, 1)})` : c.expiry_status || "OPEN"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* COLONNE DROITE : 2 VISUELS SIGNATURE (TRAJECTOIRE + PATINOIRE ADOUCIE) + 1 BANDEAU EDGE */}
        <div className="v9-col">
          <div className="v9-panel">
            <div className="v9-sec-head" style={{ marginBottom: 2 }}>
              <span className="v9-sec-title">5-Year WAR Trajectory (P10–P90)</span>
              <span className="num" style={{ fontSize: 10, fontWeight: 700, color: pr.trend_delta >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                {pr.trend_delta >= 0 ? "▲" : "▼"} {pr.trend_delta >= 0 ? "+" : ""}{pr.trend_delta.toFixed(1)} vs 25–26
              </span>
            </div>
            <DynamicTrajectoryConeSvg prog={pr} accent={accent} gradId={`tg9-${player.player_id}`} isDark={isDark} />
          </div>

          <div className="v9-panel" style={{ flex: 1 }}>
            <div className="v9-sec-head" style={{ marginBottom: 6 }}>
              <span className="v9-sec-title">{isGoalie ? "6-Zone Save % vs NHL Average" : "Season Shot Geography"}</span>
              <span className="v9-sec-sub">
                {isGoalie
                  ? `${gl.xga.toFixed(1)} xGA · BAYESIAN`
                  : `${player.spatial.fenwick} FENWICK · SLOT ${player.spatial.slot_pct.toFixed(0)}%`}
              </span>
            </div>

            {isGoalie ? (
              <>
                <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
                  <GoalieZoneMapSvg zones={player.spatial.goalie_zones} clipId={`gz9-${player.player_id}`} isDark={isDark} />
                </div>
                <div className="num" style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--c-ink-faint)", marginTop: 6 }}>
                  <span style={{ color: "var(--c-green)", fontWeight: 700 }}>■ ABOVE NHL AVG</span>
                  <span>SV% · DELTA vs NHL · SOG</span>
                  <span style={{ color: "var(--c-red)", fontWeight: 700 }}>■ BELOW AVG</span>
                </div>
              </>
            ) : (
              <>
                <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
                  <SkaterShotMapSvg shots={player.spatial.shots} accent={accent} clipId={`ps9-${player.player_id}`} isDark={isDark} />
                </div>
                <div className="shot-legend-strip" style={{ color: "var(--c-ink-faint)", marginTop: 6 }}>
                  <span>
                    <strong style={{ color: "#10b981" }}>●</strong> GOAL &nbsp;
                    <strong style={{ color: accent }}>●</strong> SOG &nbsp;
                    <strong style={{ color: "#a1a1aa" }}>○</strong> MISS
                  </span>
                  <span>AVG DIST {player.spatial.avg_dist.toFixed(0)}ft · HD SHOTS {player.spatial.hd_shots}</span>
                </div>
              </>
            )}
          </div>

          {isGoalie ? (
            <div className="v9-panel tinted">
              <div className="v9-sec-head" style={{ marginBottom: 4 }}>
                <span className="v9-sec-title">Goals Allowed DNA &amp; Recent Form</span>
                <span className="num" style={{ fontSize: 10, fontWeight: 700, color: (gl.last5_gsax ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                  L5 GSAx {(gl.last5_gsax ?? 0) >= 0 ? "+" : ""}{(gl.last5_gsax ?? 0).toFixed(1)}
                </span>
              </div>
              <ShotTypeBar label="GOALS CONCEDED BY SHOT TYPE (NON-EN)" st={gl.ga_shot_types} accent={accent} />
              <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 8 }}>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">SLOT GA</div>
                  <div className="v9-cell-val">{gl.slot_ga}</div>
                </div>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">OUTSIDE GA</div>
                  <div className="v9-cell-val">{gl.outside_ga}</div>
                </div>
                <div className="v9-cell">
                  <div className="v9-cell-lbl">SLOT GA SHARE</div>
                  <div className="v9-cell-val">
                    {gl.slot_ga + gl.outside_ga > 0 ? `${Math.round((100 * gl.slot_ga) / (gl.slot_ga + gl.outside_ga))}%` : "—"}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="v9-panel tinted">
              <div className="v9-sec-head" style={{ marginBottom: 7 }}>
                <span className="v9-sec-title">NHL EDGE Optical Tracking</span>
                <span className="v9-sec-sub">SPEED · BURSTS · ZONE TIME</span>
              </div>
              <div className="v9-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
                <EdgeTile label="TOP SPEED" value={ed.max_speed_mph !== null ? `${ed.max_speed_mph.toFixed(1)} mph` : "—"} pct={ed.max_speed_pct} />
                <EdgeTile label="20+ BURSTS" value={ed.bursts_20 !== null ? `${ed.bursts_20}` : "—"} pct={ed.bursts_20_pct} />
                <EdgeTile label="SHOT SPEED" value={ed.shot_speed_mph !== null ? `${ed.shot_speed_mph.toFixed(1)} mph` : "—"} pct={ed.shot_speed_pct} />
                <EdgeTile label="EDGE OZ%" value={ed.oz_pct !== null ? `${ed.oz_pct.toFixed(1)}%` : "—"} pct={ed.oz_pct_rank} />
              </div>
            </div>
          )}
        </div>
      </div>

      <BrandFooter rightLabel={`01 / 02 · FLAGSHIP DOSSIER · ${player.team}`} updatedUtc={data.summary.updated_utc} />
    </article>
  );
}