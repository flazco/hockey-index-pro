import { getTeamLogoUrl } from "../../design/teams";
import { Rolling10GV2 } from "./charts";
import { proxyNhlAsset } from "./exportClipboard";
import {
  DivergentSplitRow,
  TriptyqueFooter,
  TriptyqueHeader,
  XgOriginBar,
  fmtMoney,
  fmtSignedMoney,
  ordinalV2,
  semanticStyle,
} from "./primitives";
import type { PlayerCardV2, RatioV2, TeamThemeV2 } from "./types";

interface Slide03Props {
  player: PlayerCardV2;
  theme: TeamThemeV2;
  ratio: RatioV2;
}

function asNum(obj: Record<string, unknown>, key: string, fallback = 0): number {
  const v = obj[key];
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

const GOALIE_ZONE_ROWS: [string, string][] = [
  ["crease", "Crease"],
  ["inner_slot", "Inner Slot"],
  ["high_slot", "High Slot"],
  ["left_flank", "Left Flank"],
  ["right_flank", "Right Flank"],
  ["point", "Point / Long"],
];

export function Slide03FullLog({ player, theme, ratio }: Slide03Props) {
  const id = player.identity;
  const isG = id.cohort === "G";
  const ov = player.overview;
  const log = player.full_log;
  const prod = log.production_table;
  const sva = log.onice_sva_table;
  const micro = log.micro_finishing_table;
  const ed = log.edge_full_table;
  const edSum = ov.edge_summary;
  const ct = log.contract_full_table;
  const accent = theme.header_bg === "#111111" ? "#1D4ED8" : theme.header_bg;
  const st = (micro.shot_types ?? { wrist: 0, snap: 0, slap: 0, other: 0 }) as Record<string, number>;
  const xgOrigin = micro.xg_origin as
    | { cycle_pct: number; rush_pct: number; rebound_pct: number; cycle_xg?: number; rush_xg?: number; rebound_xg?: number }
    | undefined;

  const contractTableMod = (
    <div className="tv2-mod">
      <div className="tv2-mod-head">
        <span className="tv2-mod-title">Contract Ledger (PuckPedia)</span>
        <span className="tv2-mod-sub">{ct.is_elc ? "ENTRY-LEVEL CONTRACT (ELC)" : "STANDARD NHL CONTRACT"}</span>
      </div>
      <table className="tv2-table">
        <tbody>
          <tr>
            <td className="left">Cap Hit / Share</td>
            <td>{Number(ct.cap_hit_m ?? 0) > 0 ? `${fmtMoney(Number(ct.cap_hit_m))} (${Number(ct.cap_pct ?? 0).toFixed(1)}%)` : "N/A"}</td>
            <td className="left">Fair Value</td>
            <td style={{ color: "#1D4ED8", fontWeight: 800 }}>{fmtMoney(Number(ct.fair_value_m ?? 0))}</td>
          </tr>
          <tr>
            <td className="left">Annual Surplus</td>
            <td style={{ color: Number(ct.surplus_m ?? 0) >= 0 ? "#0D9488" : "#DC2626", fontWeight: 800 }}>
              {Number(ct.cap_hit_m ?? 0) > 0 ? fmtSignedMoney(Number(ct.surplus_m ?? 0)) : "N/A"}
            </td>
            <td className="left">3-Year Value</td>
            <td>{fmtMoney(Number(ct.value_3y_m ?? 0), 1)}</td>
          </tr>
          <tr>
            <td className="left">Expiry Status</td>
            <td>{ct.expiry_status ? `${String(ct.expiry_status)} ${String(ct.expiry_year || "")}` : "N/A"}</td>
            <td className="left">Clause</td>
            <td>{String(ct.clause || "None")}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );

  const styleCompsMod = (
    <div className="tv2-mod">
      <div className="tv2-mod-head" style={{ marginBottom: 6 }}>
        <span className="tv2-mod-title">Style Comps (Hybrid Match)</span>
        <span className="tv2-mod-sub">60% STYLE · 40% WAR · VERIFIED CAP</span>
      </div>
      <table className="tv2-table">
        <thead>
          <tr>
            <th className="left">Player</th>
            <th>OVR</th>
            <th>3Y WAR</th>
            <th>Cap Hit</th>
            <th>Match</th>
          </tr>
        </thead>
        <tbody>
          {log.style_comps.map((cm) => {
            const stSim = semanticStyle(cm.similarity_pct);
            return (
              <tr key={cm.nhl_id}>
                <td className="left">
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <img src={proxyNhlAsset(getTeamLogoUrl(cm.team_code))} alt={cm.team_code} style={{ width: 17, height: 17 }} />
                    <span>{cm.name}</span>
                    <span style={{ fontSize: 9.5, color: "#64748B" }}>{cm.team_code}</span>
                  </div>
                </td>
                <td>{cm.ovr}</td>
                <td>{cm.true_war_3y >= 0 ? "+" : ""}{cm.true_war_3y.toFixed(1)}</td>
                <td>{fmtMoney(cm.cap_hit_m)}</td>
                <td>
                  <span className="tv2-pill" style={{ color: stSim.fg, background: stSim.bg }}>{cm.similarity_pct}%</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );

  /* ===================== VUE DEDIEE GARDIEN (COHORT G) ===================== */
  if (isG) {
    const kpi = ov.headline_kpis;
    const geo = player.role_dna.shot_geography_or_6zone;
    const env = player.role_dna.usage_quadrant_or_landscape;
    const mod = player.role_dna.position_specific_module;
    const zones = (geo.zones ?? {}) as Record<string, { sog: number; goals: number; sv_pct: number; lg_sv_pct: number; delta: number }>;
    const frz = asNum(mod, "freezes_above_exp", 0);

    return (
      <article id="export-card" className={`tv2-card ${ratio === "4:5" ? "ratio-4x5" : "ratio-4x3"}`}>
        <div className="tv2-inner">
          <TriptyqueHeader player={player} theme={theme} activeSlide="full_log" />

          <div className="tv2-body">
            <div className="tv2-mod">
              <div className="tv2-mod-head">
                <span className="tv2-mod-title">Goaltending Season Ledger</span>
                <span className="tv2-mod-sub">ALL SITUATIONS · BAYESIAN xGA CONTEXT</span>
              </div>
              <table className="tv2-table">
                <thead>
                  <tr>
                    <th className="left">Season</th>
                    <th>GP / GS</th>
                    <th>REC</th>
                    <th>SV%</th>
                    <th>GAA</th>
                    <th>GSAx</th>
                    <th>GSAx/60</th>
                    <th>xGA</th>
                    <th>QS%</th>
                    <th>RBS%</th>
                    <th>EDGE &gt;.900</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="left">20{player.overview.valuation_3y.yearly?.[0]?.season ?? "26-27"}</td>
                    <td>{player.sample_guard.games_played} / {player.sample_guard.goalie_starts}</td>
                    <td>{String(kpi.REC ?? "—")}</td>
                    <td style={{ fontWeight: 800, color: "#1D4ED8" }}>{Number(kpi["SV%"] ?? 0).toFixed(3)}</td>
                    <td>{Number(kpi.GAA ?? 0).toFixed(2)}</td>
                    <td style={{ fontWeight: 800, color: Number(kpi.GSAx ?? 0) >= 0 ? "#0D9488" : "#DC2626" }}>
                      {Number(kpi.GSAx ?? 0) >= 0 ? "+" : ""}{Number(kpi.GSAx ?? 0).toFixed(1)}
                    </td>
                    <td style={{ color: asNum(env, "gsax_60") >= 0 ? "#0D9488" : "#DC2626" }}>
                      {asNum(env, "gsax_60") >= 0 ? "+" : ""}{asNum(env, "gsax_60").toFixed(2)}
                    </td>
                    <td>{player.sample_guard.goalie_xga_faced.toFixed(1)}</td>
                    <td>{asNum(mod, "qs_pct").toFixed(0)}%</td>
                    <td>{asNum(mod, "rbs_pct").toFixed(0)}%</td>
                    <td>{edSum.goalie_above_900_pct !== null ? `${edSum.goalie_above_900_pct.toFixed(0)}%` : "N/A"}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="tv2-grid-2">
              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">6-Zone Save % Breakdown vs NHL Avg</span>
                  <span className="tv2-mod-sub">BAYESIAN SHRUNK</span>
                </div>
                <table className="tv2-table">
                  <thead>
                    <tr>
                      <th className="left">Zone</th>
                      <th>SOG</th>
                      <th>GA</th>
                      <th>SV%</th>
                      <th>NHL Avg</th>
                      <th>Delta</th>
                    </tr>
                  </thead>
                  <tbody>
                    {GOALIE_ZONE_ROWS.map(([zKey, zLbl]) => {
                      const z = zones[zKey] ?? { sog: 0, goals: 0, sv_pct: 90, lg_sv_pct: 90, delta: 0 };
                      return (
                        <tr key={zKey}>
                          <td className="left">{zLbl}</td>
                          <td>{z.sog}</td>
                          <td>{z.goals}</td>
                          <td style={{ fontWeight: 800 }}>{z.sv_pct.toFixed(1)}%</td>
                          <td style={{ color: "#64748B" }}>{z.lg_sv_pct.toFixed(1)}%</td>
                          <td style={{ fontWeight: 800, color: z.delta >= 0 ? "#0D9488" : "#DC2626" }}>
                            {z.delta >= 0 ? "+" : ""}{z.delta.toFixed(1)}%
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="tv2-mod" style={{ justifyContent: "space-between" }}>
                <div>
                  <div className="tv2-mod-head">
                    <span className="tv2-mod-title">Strength-State, Pressure &amp; Freezes</span>
                    <span className="tv2-mod-sub">NON-EN CONCEDED</span>
                  </div>
                  <table className="tv2-table" style={{ marginBottom: 12 }}>
                    <tbody>
                      <tr>
                        <td className="left">5v5 SV%</td>
                        <td>{asNum(mod, "ev_sv_pct").toFixed(3)}</td>
                        <td className="left">PK SV%</td>
                        <td>{asNum(mod, "pk_sv_pct") > 0 ? asNum(mod, "pk_sv_pct").toFixed(3) : "N/A"}</td>
                      </tr>
                      <tr>
                        <td className="left">Rush SV%</td>
                        <td>{asNum(mod, "rush_sv_pct").toFixed(1)}%</td>
                        <td className="left">Rebound SV%</td>
                        <td>{asNum(mod, "reb_sv_pct").toFixed(1)}%</td>
                      </tr>
                      <tr>
                        <td className="left">Rebound Control</td>
                        <td style={{ color: asNum(mod, "rebound_ctrl_pct") >= 0 ? "#0D9488" : "#DC2626", fontWeight: 800 }}>
                          {asNum(mod, "rebound_ctrl_pct") >= 0 ? "+" : ""}{asNum(mod, "rebound_ctrl_pct").toFixed(0)}%
                        </td>
                        <td className="left">Freezes vs Exp</td>
                        <td style={{ color: frz >= 0 ? "#1D4ED8" : "#D97706", fontWeight: 800 }}>
                          {frz >= 0 ? "+" : ""}{frz.toFixed(1)}
                        </td>
                      </tr>
                      <tr>
                        <td className="left">Faced xGA / 60</td>
                        <td>{asNum(env, "env_xga_60").toFixed(2)}</td>
                        <td className="left">Slot SA / 60</td>
                        <td>{asNum(env, "hd_sa_60").toFixed(1)}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <div>
                  <div className="tv2-cell-lbl" style={{ marginBottom: 4 }}>GOALS CONCEDED BY SHOT TYPE (NON-EN)</div>
                  <div style={{ display: "flex", height: 9, borderRadius: 999, overflow: "hidden", background: "#EDF2F7" }}>
                    <div style={{ width: `${st.wrist ?? 0}%`, background: "#1D4ED8" }} />
                    <div style={{ width: `${st.snap ?? 0}%`, background: "#0D9488" }} />
                    <div style={{ width: `${st.slap ?? 0}%`, background: "#D97706" }} />
                    <div style={{ width: `${st.other ?? 0}%`, background: "#94A3B8" }} />
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, fontWeight: 700, color: "#475569", marginTop: 4 }}>
                    <span>WRIST {st.wrist ?? 0}%</span>
                    <span>SNAP {st.snap ?? 0}%</span>
                    <span>SLAP {st.slap ?? 0}%</span>
                    <span>TIP/OTH {st.other ?? 0}%</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="tv2-grid-2" style={{ flex: 1 }}>
              {contractTableMod}
              {styleCompsMod}
            </div>

            <div className="tv2-mod" style={{ padding: "11px 16px" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                <span className="tv2-mod-title">Scouting DNA &amp; 3Y Baseline</span>
                <span className="tv2-mod-sub">
                  IRS {ov.irs_dynamics.status} · ITS {ov.its_dynamics.label} · L5 GSAx {asNum(geo, "last5_gsax") >= 0 ? "+" : ""}{asNum(geo, "last5_gsax").toFixed(1)}
                </span>
              </div>
              <p style={{ fontSize: 11.5, color: "#334155", lineHeight: 1.45, margin: "6px 0 0" }}>
                {log.scouting_dna_text}
              </p>
            </div>
          </div>

          <TriptyqueFooter slideLabel="03 / 03 · FULL LOG (G)" teamCode={id.team_code} snapshotUtc={player.meta.snapshot_utc} />
        </div>
      </article>
    );
  }

  /* ===================== VUE PATINEURS (COHORTS C / W / D) ===================== */
  const productionMod = (
    <div className="tv2-mod">
      <div className="tv2-mod-head">
        <span className="tv2-mod-title">Production &amp; Rate Log</span>
        <span className="tv2-mod-sub">ALL SITUATIONS · EN EXCLUDED FOR RATES</span>
      </div>
      <table className="tv2-table">
        <thead>
          <tr>
            <th className="left">Split</th>
            <th>GP</th>
            <th>G</th>
            <th>A1</th>
            <th>A2</th>
            <th>PTS</th>
            <th>EN G</th>
            <th>P/60</th>
            <th>P1/60</th>
            <th>TOI/GP</th>
            <th>SH% / xSH%</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className="left">20{player.overview.valuation_3y.yearly?.[0]?.season ?? "26-27"} Season</td>
            <td>{prod.GP}</td>
            <td>{prod.G}</td>
            <td>{prod.A1}</td>
            <td>{prod.A2}</td>
            <td style={{ fontWeight: 800, color: "#1D4ED8" }}>{prod.PTS}</td>
            <td>{prod.EN_G}</td>
            <td>{Number(prod["P/60"] ?? 0).toFixed(2)}</td>
            <td>{Number(prod["P1/60"] ?? 0).toFixed(2)}</td>
            <td>{Number(prod["TOI/GP"] ?? 0).toFixed(1)}</td>
            <td>{Number(prod["SH%"] ?? 0).toFixed(1)}% / {Number(prod["xSH%"] ?? 0).toFixed(1)}%</td>
          </tr>
        </tbody>
      </table>
    </div>
  );

  const onIceSvaMod = (
    <div className="tv2-mod">
      <div className="tv2-mod-head">
        <span className="tv2-mod-title">5v5 SVA &amp; Score-State</span>
        <span className="tv2-mod-sub">DIVERGENT AXIS 35% - 65% (CENTER 50%)</span>
      </div>
      <table className="tv2-table" style={{ marginBottom: 10 }}>
        <thead>
          <tr>
            <th className="left">5v5 SVA</th>
            <th>xGF%</th>
            <th>Rel%</th>
            <th>xGF/60</th>
            <th>xGA/60</th>
            <th>CF%</th>
            <th>HDCF%</th>
            <th>PDO</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className="left">On-Ice</td>
            <td style={{ fontWeight: 800 }}>{Number(sva.xgf_pct ?? 50).toFixed(1)}%</td>
            <td style={{ color: Number(sva.rel_xgf_pct ?? 0) >= 0 ? "#0D9488" : "#DC2626" }}>
              {Number(sva.rel_xgf_pct ?? 0) >= 0 ? "+" : ""}{Number(sva.rel_xgf_pct ?? 0).toFixed(1)}%
            </td>
            <td>{Number(sva.xgf_60 ?? 0).toFixed(2)}</td>
            <td>{Number(sva.xga_60 ?? 0).toFixed(2)}</td>
            <td>{Number(sva.cf_pct ?? 50).toFixed(1)}%</td>
            <td>{Number(sva.hdcf_pct ?? 50).toFixed(1)}%</td>
            <td>{Number(sva.pdo ?? 1).toFixed(3)}</td>
          </tr>
        </tbody>
      </table>

      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {log.score_state_splits.map((sp) => (
          <DivergentSplitRow key={sp.label} label={sp.label} pct={sp.xgf_pct} />
        ))}
      </div>
    </div>
  );

  const microDeployMod = (
    <div className="tv2-mod" style={{ justifyContent: "space-between", gap: 9 }}>
      <div>
        <div className="tv2-mod-head" style={{ marginBottom: 8 }}>
          <span className="tv2-mod-title">Deployment, Micro &amp; Creation</span>
          <span className="tv2-mod-sub">SHIFT · OTF% · PLAYMAKING</span>
        </div>
        <table className="tv2-table">
          <thead>
            <tr>
              <th className="left">5v5/PP/PK</th>
              <th>AVG SHIFT</th>
              <th>OTF%</th>
              <th>TM xGF/60</th>
              <th>TKA/GVA</th>
              <th>PEN D/T</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="left">{Number(sva.toi_5v5 ?? 0).toFixed(0)} / {Number(sva.toi_pp ?? 0).toFixed(0)} / {Number(sva.toi_pk ?? 0).toFixed(0)}m</td>
              <td>{Number(sva.avg_shift_sec ?? 0) > 0 ? `${Number(sva.avg_shift_sec).toFixed(1)}s` : "—"}</td>
              <td>{Number(sva.otf_pct ?? 0) > 0 ? `${Number(sva.otf_pct).toFixed(0)}%` : "—"}</td>
              <td style={{ color: "#1D4ED8", fontWeight: 800 }}>{Number(sva.teammate_xgf_60 ?? 0).toFixed(2)}</td>
              <td>{Number(micro.tka ?? 0)}/{Number(micro.gva ?? 0)}</td>
              <td>{Number(micro.pen_drawn ?? 0)}/{Number(micro.pen_taken ?? 0)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      {xgOrigin && <XgOriginBar origin={xgOrigin} />}

      <div>
        <div className="tv2-cell-lbl" style={{ marginBottom: 4 }}>SHOT TYPE DISTRIBUTION (NON-EN)</div>
        <div style={{ display: "flex", height: 9, borderRadius: 999, overflow: "hidden", background: "#EDF2F7" }}>
          <div style={{ width: `${st.wrist ?? 0}%`, background: "#1D4ED8" }} />
          <div style={{ width: `${st.snap ?? 0}%`, background: "#0D9488" }} />
          <div style={{ width: `${st.slap ?? 0}%`, background: "#D97706" }} />
          <div style={{ width: `${st.other ?? 0}%`, background: "#94A3B8" }} />
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9.8, fontWeight: 700, color: "#475569", marginTop: 4 }}>
          <span>WRIST {st.wrist ?? 0}%</span>
          <span>SNAP {st.snap ?? 0}%</span>
          <span>SLAP {st.slap ?? 0}%</span>
          <span>TIP/OTH {st.other ?? 0}%</span>
        </div>
      </div>
    </div>
  );

  /* NHL EDGE moderne facon capture officielle : Zone Time DZ/NZ/OZ + 3 cartes vitesse/tirs (zero N/A inutile) */
  const edgeVisualMod = (
    <div className="tv2-mod" style={{ gap: 9 }}>
      <div className="tv2-mod-head" style={{ marginBottom: 2 }}>
        <span className="tv2-mod-title">NHL EDGE Zone Time</span>
        <span className="tv2-mod-sub">OPTICAL TRACKING · PERCENTILES</span>
      </div>

      <div className="tv2-zone-rink">
        {[
          { lbl: "DEFENSIVE ZONE", val: ed.dz_pct, avg: "40.3%" },
          { lbl: "NEUTRAL ZONE", val: ed.nz_pct, avg: "16.5%" },
          { lbl: "OFFENSIVE ZONE", val: ed.oz_pct, avg: "43.2%", rank: edSum.oz_time_rank_pct },
        ].map((z) => (
          <div className="tv2-zone-card" key={z.lbl}>
            <div style={{ fontSize: 8.2, fontWeight: 700, color: "#64748B", letterSpacing: "0.05em" }}>{z.lbl}</div>
            <div style={{ fontSize: 16.5, fontWeight: 800, color: "#0F172A", marginTop: 2 }}>
              {z.val !== null && z.val !== undefined ? `${z.val.toFixed(1)}%` : "—"}
            </div>
            <div style={{ fontSize: 8.5, fontWeight: 700, color: z.rank ? semanticStyle(z.rank).fg : "#64748B", marginTop: 1 }}>
              {z.rank ? `${ordinalV2(z.rank)} · Avg ${z.avg}` : `NHL Avg ${z.avg}`}
            </div>
          </div>
        ))}
      </div>

      <div className="tv2-grid-3">
        {[
          { lbl: "TOP SPEED", val: ed.top_speed_mph !== null && ed.top_speed_mph !== undefined ? `${ed.top_speed_mph.toFixed(1)} mph` : "—", pct: edSum.top_speed_pct },
          { lbl: "20+ MPH BURSTS", val: ed.bursts_20 !== null && ed.bursts_20 !== undefined ? String(ed.bursts_20) : "—", pct: edSum.bursts_20_pct },
          { lbl: "HARDEST SHOT", val: ed.hardest_shot_mph !== null && ed.hardest_shot_mph !== undefined ? `${ed.hardest_shot_mph.toFixed(1)} mph` : "—", pct: edSum.hardest_shot_pct },
        ].map((m) => (
          <div className="tv2-cell" key={m.lbl} style={{ padding: "6px 9px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="tv2-cell-lbl" style={{ fontSize: 8.5 }}>{m.lbl}</span>
              {m.pct !== null && (
                <span style={{ fontSize: 9.2, fontWeight: 800, color: semanticStyle(m.pct).fg }}>{ordinalV2(m.pct)}</span>
              )}
            </div>
            <span className="tv2-cell-val" style={{ fontSize: 14, marginTop: 2 }}>{m.val}</span>
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <article id="export-card" className={`tv2-card ${ratio === "4:5" ? "ratio-4x5" : "ratio-4x3"}`}>
      <div className="tv2-inner">
        <TriptyqueHeader player={player} theme={theme} activeSlide="full_log" />

        <div className="tv2-body">
          {productionMod}
          <div className="tv2-grid-2">
            {onIceSvaMod}
            {microDeployMod}
          </div>
          <div className="tv2-grid-2">
            {edgeVisualMod}
            {contractTableMod}
          </div>
          <div className="tv2-grid-2" style={{ flex: 1 }}>
            <div className="tv2-mod">
              <div className="tv2-mod-head" style={{ marginBottom: 6 }}>
                <span className="tv2-mod-title">Rolling 10-Game Form &amp; Scouting DNA</span>
                <span className="tv2-mod-sub">L10 {log.rolling_10g.l10_ixg_pg.toFixed(2)} vs {log.rolling_10g.sea_ixg_pg.toFixed(2)} ixG/G</span>
              </div>
              <Rolling10GV2 games={log.rolling_10g.games} seaAvg={log.rolling_10g.sea_ixg_pg} accent={accent} />
              <p style={{ fontSize: 11, color: "#334155", lineHeight: 1.45, margin: "8px 0 0", paddingTop: 7, borderTop: "1px solid #EDF2F7" }}>
                {log.scouting_dna_text}
              </p>
            </div>
            {styleCompsMod}
          </div>
        </div>

        <TriptyqueFooter slideLabel="03 / 03 · FULL LOG" teamCode={id.team_code} snapshotUtc={player.meta.snapshot_utc} />
      </div>
    </article>
  );
}