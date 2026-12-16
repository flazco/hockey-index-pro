import type { CSSProperties } from "react";
import { BrandFooter } from "../../../components/BrandFooter";
import { getTeamHeroColors, getTeamLogoUrl } from "../../../design/teams";
import type { PlayerCardProfile, PlayerCardsArtifact } from "../../../types/artifacts";
import {
  BayesianWhisker,
  CalibratedZoneBar,
  DualLayerRadarSvg,
  GoalieCumGsaxSvg,
  GoalieLandscapeScatterSvg,
  OnIceSplitBar,
  Rolling10GpSvg,
  ShotTypeBar,
  UsageQuadrantSvg,
  WowyDumbbellSvg,
} from "../charts/AnalyticsCharts";
import { ordinal } from "../helpers";

interface Slide2Props {
  player: PlayerCardProfile;
  data: PlayerCardsArtifact;
  playerByName: Map<string, PlayerCardProfile>;
  fmtClass: string;
  isDark: boolean;
  accent: string;
  cardThemeVars: CSSProperties;
  headshotUrl: string;
  headshotFallback: string;
}

export function Slide2Lab({
  player,
  data,
  playerByName,
  fmtClass,
  isDark,
  accent,
  cardThemeVars,
  headshotUrl,
  headshotFallback,
}: Slide2Props) {
  const isGoalie = player.pos === "G";
  const heroColors = getTeamHeroColors(player.team);
  const bx = player.box;
  const oi = player.on_ice;
  const gl = player.goalie;
  const ed = player.edge;
  const mc = player.micro;
  const rp = player.rapm;
  const wowy = oi.wowy ?? [];
  const totToi = Math.max(0.1, oi.toi_5v5 + oi.toi_pp + oi.toi_pk);
  const shortLast = player.name.split(" ").slice(-1)[0];

  return (
    <article id="export-card" className={`v9-card ${isDark ? "v9-dark" : ""} ${fmtClass}`} style={cardThemeVars}>
      <header className={`v4-s2-header ${heroColors.isLight ? "hero-light" : ""}`} style={{ padding: "11px 24px" }}>
        <img className="v5-s2-watermark" src={getTeamLogoUrl(player.team)} alt="" aria-hidden="true" />

        <div className="v4-s2-left" style={{ position: "relative", zIndex: 2 }}>
          <div className="v4-s2-avatar" style={{ width: 50, height: 50 }}>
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
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
              {player.bio.sweater > 0 && <span className="fs-jersey">#{player.bio.sweater}</span>}
              <span className="v4-s2-name" style={{ fontSize: 34 }}>{player.name}</span>
              <span
                className="num"
                style={{ fontSize: 11, fontWeight: 700, padding: "2.5px 8px", borderRadius: 4, background: "rgba(0,0,0,0.55)", color: "#fff" }}
              >
                {player.team} · {player.pos} · {player.bio.age}y
              </span>
            </div>
            <div className="v4-s2-subline">
              {isGoalie
                ? `GOALTENDING ANALYTICS LAB · ${player.archetype.toUpperCase()} · 3Y WAR ${player.talent_war_84 >= 0 ? "+" : ""}${player.talent_war_84.toFixed(1)}`
                : `FULL SCOUT LAB · RAPM, WOWY, FORM & COMPARABLES · ${player.archetype.toUpperCase()}`}
            </div>
          </div>
        </div>

        <div className="v5-s2-ovr-chip" style={{ position: "relative", zIndex: 2 }}>
          <div className="num" style={{ textAlign: "right" }}>
            <div style={{ fontSize: 9, opacity: 0.72, letterSpacing: "0.08em" }}>INDEX OVR</div>
            <div style={{ fontSize: 24, fontWeight: 800, lineHeight: 1 }}>{player.ovr}</div>
          </div>
          <div className="num" style={{ fontSize: 10, opacity: 0.84, borderLeft: "1px solid rgba(255,255,255,0.2)", paddingLeft: 10 }}>
            <div>CI ±{player.ovr_ci.toFixed(1)}</div>
            <div>{ordinal(player.war_pct).toUpperCase()} PCT</div>
          </div>
        </div>
      </header>

      <div className="v9-body-s2">
        {isGoalie ? (
          <>
            {/* GARDIEN COL 1 */}
            <div className="v9-col">
              <div className="v9-panel" style={{ flex: 1 }}>
                <div className="v9-sec-head">
                  <span className="v9-sec-title">NHL Goalie Landscape (Env vs Impact)</span>
                  <span className="v9-sec-sub">{(data.goalie_scatter ?? []).length} QUALIFIED GOALIES</span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center" }}>
                  <GoalieLandscapeScatterSvg points={data.goalie_scatter ?? []} targetPid={player.player_id} accent={accent} isDark={isDark} />
                </div>
              </div>

              <div className="v9-panel tinted">
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Calibrated Zone Splits vs NHL</span>
                  <span className="v9-sec-sub">CENTER = NHL AVG</span>
                </div>
                <CalibratedZoneBar label="SLOT / HD" svPct={gl.hd_sv_pct} lgAvg={gl.hd_lg_sv_pct} />
                <CalibratedZoneBar label="HIGH SLOT" svPct={gl.md_sv_pct} lgAvg={gl.md_lg_sv_pct} />
                <CalibratedZoneBar label="PERIMETER" svPct={gl.perim_sv_pct} lgAvg={gl.perim_lg_sv_pct} />
              </div>
              <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 8 }}>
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
                </div>
            </div>

            {/* GARDIEN COL 2 */}
            <div className="v9-col">
              <div className="v9-panel" style={{ flex: 1 }}>
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Cumulative GSAx Game Log</span>
                  <span className="num" style={{ fontSize: 10.5, fontWeight: 700, color: (gl.last5_gsax ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                    LAST 5: {(gl.last5_gsax ?? 0) >= 0 ? "+" : ""}{(gl.last5_gsax ?? 0).toFixed(1)}
                  </span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center" }}>
                  <GoalieCumGsaxSvg series={gl.cum_gsax} accent={accent} isDark={isDark} />
                </div>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Strength-State &amp; High-Pressure Splits</span>
                  <span className="v9-sec-sub">5v5 · PK · TRANSITION</span>
                </div>
                <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">5v5 SV% ({gl.ev_sa}s)</div>
                    <div className="v9-cell-val">{gl.ev_sv_pct > 0 ? gl.ev_sv_pct.toFixed(3) : "—"}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">PK SV% ({gl.pk_sa}s)</div>
                    <div className="v9-cell-val">{gl.pk_sv_pct > 0 ? gl.pk_sv_pct.toFixed(3) : "—"}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">CLOSE ±1 SV%</div>
                    <div className="v9-cell-val">{(gl.close_sv_pct ?? 90).toFixed(1)}%</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">RUSH SV%</div>
                    <div className="v9-cell-val">{(gl.rush_sv_pct ?? 86).toFixed(1)}%</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">REBOUND SV%</div>
                    <div className="v9-cell-val">{(gl.reb_sv_pct ?? 78).toFixed(1)}%</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">EDGE &gt;.900 GP</div>
                    <div className="v9-cell-val">{ed.g_above_900 !== null ? `${ed.g_above_900.toFixed(0)}%` : "—"}</div>
                  </div>
                </div>
              </div>

              <div className="v9-panel tinted">
                <div className="v9-sec-head" style={{ marginBottom: 5 }}>
                  <span className="v9-sec-title">Rebound Control &amp; Consistency</span>
                  <span className="v9-sec-sub">{bx.gp} GP SAMPLE</span>
                </div>
                <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">REBOUND CTRL</div>
                    <div className="v9-cell-val" style={{ color: gl.rebound_ctrl >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {gl.rebound_ctrl >= 0 ? "+" : ""}{(gl.rebound_ctrl * 100).toFixed(0)}%
                    </div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">QUALITY STARTS</div>
                    <div className="v9-cell-val">{gl.qs_pct.toFixed(0)}%</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">GSAx / 60</div>
                    <div className="v9-cell-val" style={{ color: (gl.gsax_60 ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {(gl.gsax_60 ?? 0) >= 0 ? "+" : ""}{(gl.gsax_60 ?? 0).toFixed(2)}
                    </div>
                  </div>
                </div>
              </div>
              <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 8 }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">SEASON RECORD</div>
                    <div className="v9-cell-val">{gl.wins}-{gl.losses}-{gl.otl}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">TOTAL GSAx</div>
                    <div className="v9-cell-val" style={{ color: gl.gsax_raw >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {gl.gsax_raw >= 0 ? "+" : ""}{gl.gsax_raw.toFixed(1)}
                    </div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">LAST 5 GSAx</div>
                    <div className="v9-cell-val" style={{ color: (gl.last5_gsax ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                      {(gl.last5_gsax ?? 0) >= 0 ? "+" : ""}{(gl.last5_gsax ?? 0).toFixed(1)}
                    </div>
                  </div>
                </div>
            </div>

            {/* GARDIEN COL 3 */}
            <div className="v9-col">
              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 2 }}>
                  <span className="v9-sec-title">6-Axis Footprint vs Starters</span>
                  <span className="v9-sec-sub"><span style={{ color: accent }}>■ PLAYER</span> · ┄ TOP-25%</span>
                </div>
                <div className="v5-radar-box">
                  <DualLayerRadarSvg pillars={player.pillars} benchmark={player.radar_benchmark ?? [72, 68, 72, 70, 72, 65]} accent={accent} isDark={isDark} />
                </div>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 5 }}>
                  <span className="v9-sec-title">Variance &amp; 3Y Baseline</span>
                  <span className="v9-sec-sub">SUSTAINABILITY</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 5 }}>
                  <span className={`v9-luck-badge ${player.sustainability.tone}`}>{player.sustainability.status}</span>
                  <span className="num" style={{ fontSize: 10, color: "var(--c-ink-soft)" }}>
                    SEA {player.season_war_84 >= 0 ? "+" : ""}{player.season_war_84.toFixed(1)} / 3Y {player.talent_war_84 >= 0 ? "+" : ""}{player.talent_war_84.toFixed(1)}
                  </span>
                </div>
                <p style={{ fontSize: 11, color: "var(--c-ink-soft)", margin: 0, lineHeight: 1.4 }}>{player.sustainability.note}</p>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 6 }}>
                  <span className="v9-sec-title">Style Comps (Hybrid Match)</span>
                  <span className="v9-sec-sub">STYLE + LEVEL</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {player.style_comps.slice(0, 3).map((cm) => {
                    const cp = playerByName.get(cm.name);
                    return (
                      <div className="v9-comp-row" key={cm.name}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                          <img src={getTeamLogoUrl(cm.team)} alt={cm.team} style={{ width: 22, height: 22, flexShrink: 0 }} />
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontWeight: 700, fontSize: 12, color: "var(--c-ink)" }}>{cm.name}</div>
                            <div className="num" style={{ fontSize: 9, color: "var(--c-ink-faint)" }}>
                              {cm.team}{cp ? ` · ${cp.ovr} OVR · ${cp.contract.cap_hit_m > 0 ? `$${cp.contract.cap_hit_m.toFixed(1)}M` : "—"}` : ""}
                            </div>
                          </div>
                        </div>
                        <span className="num" style={{ fontWeight: 800, fontSize: 12.5, color: accent }}>{cm.sim}%</span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="v9-panel tinted" style={{ flex: 1 }}>
                <div className="v9-sec-head" style={{ marginBottom: 6 }}>
                  <span className="v9-sec-title">Scouting DNA</span>
                  <span className="v9-sec-sub">DIAGNOSTIC</span>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginBottom: 6 }}>
                  {player.dna.strengths.map((s) => (
                    <span key={s} className="v9-dna-pill pro">▲ {s}</span>
                  ))}
                  {player.dna.watchouts.map((w) => (
                    <span key={w} className="v9-dna-pill con">▼ {w}</span>
                  ))}
                </div>
                <p style={{ fontSize: 11, color: "var(--c-ink-soft)", margin: 0, lineHeight: 1.42 }}>{player.dna.verdict}</p>
              </div>
            </div>
          </>
        ) : (
          <>
            {/* PATINEUR COL 1 : RAPM + QUADRANT + DÉPLOIEMENT & OZ/NZ/DZ */}
            <div className="v9-col">
              <div className="v9-panel">
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Bayesian RAPM · Quality vs Volume</span>
                  <span className="v9-sec-sub">5v5 · ± 1 SE</span>
                </div>
                <BayesianWhisker label="xGF/60" val={rp.off_60 ?? 0} se={rp.se_off ?? 0.14} isDark={isDark} />
                <BayesianWhisker label="xGA/60 (D)" val={rp.def_60 ?? 0} se={rp.se_def ?? 0.14} isDark={isDark} />
                <BayesianWhisker label="NET xG/60" val={rp.net_60 ?? 0} se={rp.se_net ?? 0.18} isDark={isDark} />
                <div style={{ borderTop: "1px dashed var(--c-border)", margin: "5px 0" }} />
                <BayesianWhisker label="CF/60 (VOL)" val={rp.cf_off_60 ?? 0} se={rp.se_cf_off ?? 2.8} isDark={isDark} maxAbs={12} decimals={1} />
                <BayesianWhisker label="CA/60 (SUP)" val={rp.cf_def_60 ?? 0} se={rp.se_cf_def ?? 2.8} isDark={isDark} maxAbs={12} decimals={1} />

                <div className="v9-grid" style={{ gridTemplateColumns: "repeat(2, 1fr)", marginTop: 8 }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">SHOT QUAL FOR</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{(rp.xg_per_cf ?? 4.5).toFixed(2)} xG/100</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">SHOT QUAL AGN</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{(rp.xg_per_ca ?? 4.5).toFixed(2)} xG/100</div>
                  </div>
                </div>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Usage Quadrant &amp; On-Ice Rates</span>
                  <span className="v9-sec-sub">5v5 SVA</span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "152px 1fr", gap: 11, alignItems: "center" }}>
                  <UsageQuadrantSvg qocPct={oi.qoc_pct} ozPct={oi.oz_pct} accent={accent} isDark={isDark} />
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <span className="v9-ctx-chip">{oi.usage_label}</span>
                    <div className="v9-grid" style={{ gridTemplateColumns: "repeat(2, 1fr)" }}>
                      <div className="v9-cell">
                        <div className="v9-cell-lbl">QoC / QoT</div>
                        <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{oi.qoc_pct}/{oi.qot_pct}</div>
                      </div>
                      <div className="v9-cell">
                        <div className="v9-cell-lbl">HDCA / 60</div>
                        <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{(oi.hdca_60 ?? 10).toFixed(1)}</div>
                      </div>
                      <div className="v9-cell">
                        <div className="v9-cell-lbl">CF / CA 60</div>
                        <div className="v9-cell-val" style={{ fontSize: 12 }}>{(oi.cf_60 ?? 55).toFixed(0)}/{(oi.ca_60 ?? 55).toFixed(0)}</div>
                      </div>
                      <div className="v9-cell">
                        <div className="v9-cell-lbl">xGF / xGA</div>
                        <div className="v9-cell-val" style={{ fontSize: 12 }}>{(oi.xgf_60 ?? 2.5).toFixed(2)}/{oi.xga_60.toFixed(2)}</div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="v9-panel tinted" style={{ flex: 1 }}>
                <div className="v9-sec-head">
                  <span className="v9-sec-title">Deployment, Zone Time &amp; Shot DNA</span>
                  <span className="v9-sec-sub">{bx.toi_pg.toFixed(1)} MIN / GP</span>
                </div>
                <div className="deploy-bar" style={{ marginTop: 1, height: 10, background: "var(--c-track)" }}>
                  <div style={{ width: `${(100 * oi.toi_5v5) / totToi}%`, background: isDark ? "#71717a" : "#18181b" }} />
                  <div style={{ width: `${(100 * oi.toi_pp) / totToi}%`, background: "#10b981" }} />
                  <div style={{ width: `${(100 * oi.toi_pk) / totToi}%`, background: "#3b82f6" }} />
                </div>
                <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 8 }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">5v5 TOI</div>
                    <div className="v9-cell-val" style={{ fontSize: 13 }}>{oi.toi_5v5.toFixed(0)}m</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">PP ({oi.toi_pp.toFixed(0)}m)</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5, color: "var(--c-green)" }}>
                      {(oi.pp_xgf_60 ?? 0) > 0 ? `${(oi.pp_xgf_60 ?? 0).toFixed(1)} xGF` : "—"}
                    </div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">PK ({oi.toi_pk.toFixed(0)}m)</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5, color: "var(--c-blue)" }}>
                      {(oi.pk_xga_60 ?? 0) > 0 ? `${(oi.pk_xga_60 ?? 0).toFixed(1)} xGA` : "—"}
                    </div>
                  </div>
                </div>

                {ed.oz_pct !== null && ed.dz_pct !== null && (
                  <>
                    <div className="v9-zone-bar">
                      <div style={{ width: `${ed.oz_pct}%`, background: "#10b981" }} />
                      <div style={{ width: `${ed.nz_pct ?? Math.max(0, 100 - ed.oz_pct - ed.dz_pct)}%`, background: "#52525b" }} />
                      <div style={{ width: `${ed.dz_pct}%`, background: "#ef4444" }} />
                    </div>
                    <div className="v9-zone-legend">
                      <span style={{ color: "var(--c-green)" }}>EDGE OZ {ed.oz_pct.toFixed(1)}%</span>
                      <span style={{ color: "var(--c-ink-faint)" }}>NZ {(ed.nz_pct ?? Math.max(0, 100 - ed.oz_pct - ed.dz_pct)).toFixed(1)}%</span>
                      <span style={{ color: "var(--c-red)" }}>DZ {ed.dz_pct.toFixed(1)}%</span>
                    </div>
                  </>
                )}

                <ShotTypeBar label={`SHOT TYPE DNA · PEN ${mc.pen_drawn}/${mc.pen_taken} (${mc.pen_net >= 0 ? "+" : ""}${mc.pen_net})`} st={player.spatial.shot_types} accent={accent} />
              </div>
            </div>

            {/* PATINEUR COL 2 : WOWY DUMBBELL + SCORE-STATE SPLITS + MICRO & ZONE FINISHING */}
            <div className="v9-col">
              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 4 }}>
                  <span className="v9-sec-title">5v5 WOWY Impact Dumbbell</span>
                  <span className="v9-sec-sub">xGF% · TOGETHER vs APART</span>
                </div>
                <WowyDumbbellSvg rows={wowy.slice(0, 4)} shortLast={shortLast} accent={accent} isDark={isDark} />
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 7 }}>
                  <span className="v9-sec-title">5v5 Score-State &amp; NST SVA Splits</span>
                  <span className="num" style={{ fontSize: 10, fontWeight: 700, color: oi.rel_xgf_pct >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                    REL {oi.rel_xgf_pct >= 0 ? "+" : ""}{oi.rel_xgf_pct.toFixed(1)}%
                  </span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <OnIceSplitBar label="ALL 5v5 xGF%" pct={oi.xgf_pct} />
                  <OnIceSplitBar label="CLOSE ±1 xGF%" pct={oi.close_xgf_pct} />
                  <OnIceSplitBar label="NST HDCF%" pct={oi.hdcf_pct} />
                  <OnIceSplitBar label="NST SCF%" pct={oi.scf_pct} />
                  <OnIceSplitBar label="LEADING xGF%" pct={oi.lead_xgf_pct ?? oi.xgf_pct} />
                  <OnIceSplitBar label="TIED xGF%" pct={oi.tied_xgf_pct ?? oi.xgf_pct} />
                  <OnIceSplitBar label="TRAILING xGF%" pct={oi.trail_xgf_pct ?? oi.xgf_pct} />
                </div>
              </div>

              <div className="v9-panel tinted" style={{ flex: 1 }}>
                <div className="v9-sec-head" style={{ marginBottom: 6 }}>
                  <span className="v9-sec-title">Micro-Creation &amp; Zone Finishing</span>
                  <span className="v9-sec-sub">{bx.en_goals > 0 ? `${bx.en_goals} EN EXCL.` : "NON-EN RATES"}</span>
                </div>
                <div className="v9-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">SH% / xSH%</div>
                    <div className="v9-cell-val" style={{ fontSize: 12 }}>{bx.sh_pct.toFixed(1)}/{bx.xsh_pct.toFixed(1)}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">iHDCF / 60</div>
                    <div className="v9-cell-val" style={{ fontSize: 13, color: accent }}>{bx.ihdcf60.toFixed(1)}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">A1 / A2</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{mc.a1}/{mc.a2}</div>
                  </div>
                  <div className="v9-cell">
                    <div className="v9-cell-lbl">{player.pos === "C" ? "FO%" : "BLK+HIT"}</div>
                    <div className="v9-cell-val" style={{ fontSize: 12.5 }}>
                      {player.pos === "C" ? (mc.fo_pct > 0 ? `${mc.fo_pct.toFixed(1)}%` : "—") : mc.blk_hit_60.toFixed(1)}
                    </div>
                  </div>
                </div>

                {player.spatial.zone_finishing && (
                  <div className="v9-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 8 }}>
                    {(["slot", "flanks", "point"] as const).map((zk) => {
                      const z = player.spatial.zone_finishing![zk];
                      return (
                        <div className="v9-cell" key={zk}>
                          <div className="v9-cell-lbl">{zk.toUpperCase()} FIN</div>
                          <div className="v9-cell-val" style={{ fontSize: 12.5 }}>{z.goals}G / {z.xg.toFixed(1)}</div>
                          <div className="num" style={{ fontSize: 9.2, fontWeight: 700, color: z.g_minus_xg >= 0 ? "var(--c-green)" : "var(--c-red)" }}>
                            {z.g_minus_xg >= 0 ? "+" : ""}{z.g_minus_xg.toFixed(1)} G−xG
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* PATINEUR COL 3 : ROLLING 10-GP FORM + VARIANCE + RADAR COMPACT + COMPS + DNA */}
            <div className="v9-col">
              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 2 }}>
                  <span className="v9-sec-title">Rolling 10-Game Form</span>
                  <span
                    className="num"
                    style={{ fontSize: 9.5, fontWeight: 700, color: (player.rolling_10gp?.delta_pg ?? 0) >= 0 ? "var(--c-green)" : "var(--c-red)" }}
                  >
                    L10 {(player.rolling_10gp?.l10_ixg_pg ?? 0).toFixed(2)}/g vs {(player.rolling_10gp?.sea_ixg_pg ?? 0).toFixed(2)}
                  </span>
                </div>
                {player.rolling_10gp && <Rolling10GpSvg rolling={player.rolling_10gp} accent={accent} isDark={isDark} />}
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 4 }}>
                  <span className="v9-sec-title">Variance &amp; Regression</span>
                  <span className="num" style={{ fontSize: 9.8, fontWeight: 700, color: "var(--c-ink-soft)" }}>PDO {oi.pdo.toFixed(3)}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
                  <span className={`v9-luck-badge ${player.sustainability.tone}`}>{player.sustainability.status}</span>
                  <span className="num" style={{ fontSize: 9.5, color: "var(--c-ink-soft)" }}>
                    GF {oi.gf_pct.toFixed(1)}% vs xGF {oi.xgf_pct.toFixed(1)}%
                  </span>
                </div>
                <p style={{ fontSize: 10.5, color: "var(--c-ink-soft)", margin: 0, lineHeight: 1.38 }}>{player.sustainability.note}</p>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 0 }}>
                  <span className="v9-sec-title">6-Axis Footprint</span>
                  <span className="v9-sec-sub"><span style={{ color: accent }}>■ PLAYER</span> · ┄ TOP-25%</span>
                </div>
                <div className="v5-radar-box">
                  <DualLayerRadarSvg
                    pillars={player.pillars}
                    benchmark={player.radar_benchmark ?? [72, 68, 72, 70, 72, 65]}
                    accent={accent}
                    isDark={isDark}
                    compact
                  />
                </div>
              </div>

              <div className="v9-panel">
                <div className="v9-sec-head" style={{ marginBottom: 5 }}>
                  <span className="v9-sec-title">Style Comps</span>
                  <span className="v9-sec-sub">STYLE + LEVEL</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                  {player.style_comps.slice(0, 3).map((cm) => {
                    const cp = playerByName.get(cm.name);
                    return (
                      <div className="v9-comp-row" key={cm.name}>
                        <div style={{ display: "flex", alignItems: "center", gap: 7, minWidth: 0 }}>
                          <img src={getTeamLogoUrl(cm.team)} alt={cm.team} style={{ width: 20, height: 20, flexShrink: 0 }} />
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontWeight: 700, fontSize: 11.5, color: "var(--c-ink)" }}>{cm.name}</div>
                            <div className="num" style={{ fontSize: 8.8, color: "var(--c-ink-faint)" }}>
                              {cm.team}{cp ? ` · ${cp.ovr} OVR · ${cp.talent_war_84 >= 0 ? "+" : ""}${cp.talent_war_84.toFixed(1)} WAR · ${cp.contract.cap_hit_m > 0 ? `$${cp.contract.cap_hit_m.toFixed(1)}M` : "—"}` : ""}
                            </div>
                          </div>
                        </div>
                        <span className="num" style={{ fontWeight: 800, fontSize: 12, color: accent }}>{cm.sim}%</span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="v9-panel tinted" style={{ flex: 1 }}>
                <div className="v9-sec-head" style={{ marginBottom: 5 }}>
                  <span className="v9-sec-title">Scouting DNA</span>
                  <span className="v9-sec-sub">DIAGNOSTIC</span>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginBottom: 5 }}>
                  {player.dna.strengths.map((s) => (
                    <span key={s} className="v9-dna-pill pro">▲ {s}</span>
                  ))}
                  {player.dna.watchouts.map((w) => (
                    <span key={w} className="v9-dna-pill con">▼ {w}</span>
                  ))}
                </div>
                <p style={{ fontSize: 10.6, color: "var(--c-ink-soft)", margin: 0, lineHeight: 1.38 }}>{player.dna.verdict}</p>
              </div>
            </div>
          </>
        )}
      </div>

      <BrandFooter
        rightLabel={isGoalie ? `02 / 02 · GOALTENDING LAB · ${player.team}` : `02 / 02 · FULL SCOUT LAB · ${player.team}`}
        updatedUtc={data.summary.updated_utc}
      />
    </article>
  );
}