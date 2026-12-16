import {
  DefenseOnIceMapV2,
  GoalieCumGsaxV2,
  GoalieLandscapeV2,
  GoalieZoneMapV2,
  RapmWhiskersV2,
  RinkShotMapV2,
  UsageQuadrantV2,
  WowyDumbbellV2,
} from "./charts";
import { TriptyqueFooter, TriptyqueHeader, XgOriginBar } from "./primitives";
import type { GoalieScatterV2, PlayerCardV2, RatioV2, TeamThemeV2 } from "./types";

interface Slide02Props {
  player: PlayerCardV2;
  theme: TeamThemeV2;
  ratio: RatioV2;
  goalieScatter: GoalieScatterV2[];
}

function asNum(obj: Record<string, unknown>, key: string, fallback = 0): number {
  const v = obj[key];
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

function asStr(obj: Record<string, unknown>, key: string, fallback = "—"): string {
  const v = obj[key];
  return typeof v === "string" && v.length > 0 ? v : fallback;
}

function PositionModuleBox({ mod }: { mod: Record<string, unknown> }) {
  const mType = asStr(mod, "module_type", "");
  const title = asStr(mod, "title", "POSITION DNA");
  const origin = mod.xg_origin as
    | { cycle_pct: number; rush_pct: number; rebound_pct: number; cycle_xg?: number; rush_xg?: number; rebound_xg?: number }
    | undefined;

  if (mType === "CENTER_FACEOFFS") {
    return (
      <div className="tv2-mod" style={{ gap: 10 }}>
        <div className="tv2-mod-head" style={{ marginBottom: 2 }}>
          <span className="tv2-mod-title">{title}</span>
          <span className="tv2-mod-sub">CENTER SPECIFIC</span>
        </div>
        <div className="tv2-grid-3">
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">FACEOFF %</span>
            <span className="tv2-cell-val">{asNum(mod, "fo_pct").toFixed(1)}%</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">5v5 FO / 60</span>
            <span className="tv2-cell-val">{asNum(mod, "fo_5v5_per_60").toFixed(1)}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">FO NET / 60</span>
            <span className="tv2-cell-val" style={{ color: asNum(mod, "fo_net_60") >= 0 ? "#0D9488" : "#DC2626" }}>
              {asNum(mod, "fo_net_60") >= 0 ? "+" : ""}{asNum(mod, "fo_net_60").toFixed(2)}
            </span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">FOW / FOL</span>
            <span className="tv2-cell-val" style={{ fontSize: 14 }}>{asNum(mod, "fo_wins")}/{asNum(mod, "fo_losses")}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">TM xGF / 60</span>
            <span className="tv2-cell-val" style={{ color: "#1D4ED8" }}>{asNum(mod, "teammate_xgf_60").toFixed(2)}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">PRIMARY A1 / 60</span>
            <span className="tv2-cell-val">{asNum(mod, "a1_60").toFixed(2)}</span>
          </div>
        </div>
        {origin && <XgOriginBar origin={origin} />}
      </div>
    );
  }

  if (mType === "WINGER_FINISHING") {
    const zf = (mod.zone_finishing ?? {}) as Record<string, { goals: number; xg: number; g_minus_xg: number }>;
    return (
      <div className="tv2-mod" style={{ gap: 10 }}>
        <div className="tv2-mod-head" style={{ marginBottom: 2 }}>
          <span className="tv2-mod-title">{title}</span>
          <span className="tv2-mod-sub">WINGER SPECIFIC</span>
        </div>
        <div className="tv2-grid-3">
          {(["slot", "flanks", "point"] as const).map((zk) => {
            const z = zf[zk] ?? { goals: 0, xg: 0, g_minus_xg: 0 };
            return (
              <div className="tv2-cell" key={zk}>
                <span className="tv2-cell-lbl">{zk.toUpperCase()} FIN</span>
                <span className="tv2-cell-val" style={{ fontSize: 14 }}>{z.goals}G / {z.xg.toFixed(1)}</span>
                <span style={{ fontSize: 9.8, fontWeight: 700, color: z.g_minus_xg >= 0 ? "#0D9488" : "#DC2626" }}>
                  {z.g_minus_xg >= 0 ? "+" : ""}{z.g_minus_xg.toFixed(1)} G-xG
                </span>
              </div>
            );
          })}
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">TM xGF / 60</span>
            <span className="tv2-cell-val" style={{ color: "#1D4ED8" }}>{asNum(mod, "teammate_xgf_60").toFixed(2)}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">PRIMARY A1 / 60</span>
            <span className="tv2-cell-val">{asNum(mod, "a1_60").toFixed(2)}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">TOP SPEED</span>
            <span className="tv2-cell-val" style={{ fontSize: 14 }}>
              {typeof mod.top_speed_mph === "number" ? `${mod.top_speed_mph.toFixed(1)} mph` : "—"}
            </span>
          </div>
        </div>
        {origin && <XgOriginBar origin={origin} />}
      </div>
    );
  }

  if (mType === "DEFENSE_SUPPRESSION") {
    const pkMin = asNum(mod, "pk_toi_min", 0);
    return (
      <div className="tv2-mod">
        <div className="tv2-mod-head">
          <span className="tv2-mod-title">{title}</span>
          <span className="tv2-mod-sub">DEFENSEMAN SPECIFIC</span>
        </div>
        <div className="tv2-grid-3">
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">EV TOI / GP</span>
            <span className="tv2-cell-val">{asNum(mod, "ev_toi_gp").toFixed(1)}m</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">PK xGA / 60</span>
            <span className="tv2-cell-val" style={{ fontSize: pkMin >= 15 ? 16 : 13, color: pkMin >= 15 ? "#0F172A" : "#94A3B8" }}>
              {pkMin >= 15 ? asNum(mod, "pk_xga_60").toFixed(2) : "N/A (<15m)"}
            </span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">HDCA / 60</span>
            <span className="tv2-cell-val">{asNum(mod, "hdca_60").toFixed(1)}</span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">BLK / HITS 60</span>
            <span className="tv2-cell-val" style={{ fontSize: 14.5 }}>
              {asNum(mod, "blk_60").toFixed(1)} / {asNum(mod, "hits_60").toFixed(1)}
            </span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">AVG SHIFT · OTF</span>
            <span className="tv2-cell-val" style={{ fontSize: 14 }}>
              {asNum(mod, "avg_shift_sec") > 0 ? `${asNum(mod, "avg_shift_sec").toFixed(0)}s` : "—"} · {asNum(mod, "otf_pct").toFixed(0)}%
            </span>
          </div>
          <div className="tv2-cell">
            <span className="tv2-cell-lbl">HARDEST SHOT</span>
            <span className="tv2-cell-val" style={{ fontSize: 14 }}>
              {typeof mod.hardest_shot_mph === "number" ? `${mod.hardest_shot_mph.toFixed(1)} mph` : "—"}
            </span>
          </div>
        </div>
      </div>
    );
  }

  /* GOALIE_PRESSURE : 3x3 complet avec Puck Freezes Above Expected */
  const frz = asNum(mod, "freezes_above_exp", 0);
  return (
    <div className="tv2-mod" style={{ flex: 1 }}>
      <div className="tv2-mod-head">
        <span className="tv2-mod-title">{title}</span>
        <span className="tv2-mod-sub">5v5 · PK · REBOUNDS · FREEZES</span>
      </div>
      <div className="tv2-grid-3" style={{ flex: 1, alignContent: "center" }}>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">5v5 SV%</span>
          <span className="tv2-cell-val">{asNum(mod, "ev_sv_pct").toFixed(3)}</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">PK SV%</span>
          <span className="tv2-cell-val">{asNum(mod, "pk_sv_pct") > 0 ? asNum(mod, "pk_sv_pct").toFixed(3) : "N/A"}</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">CLOSE +/-1 SV%</span>
          <span className="tv2-cell-val">{asNum(mod, "close_sv_pct").toFixed(1)}%</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">RUSH SV%</span>
          <span className="tv2-cell-val">{asNum(mod, "rush_sv_pct").toFixed(1)}%</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">REBOUND SV%</span>
          <span className="tv2-cell-val">{asNum(mod, "reb_sv_pct").toFixed(1)}%</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">REBOUND CTRL</span>
          <span className="tv2-cell-val" style={{ color: asNum(mod, "rebound_ctrl_pct") >= 0 ? "#0D9488" : "#DC2626" }}>
            {asNum(mod, "rebound_ctrl_pct") >= 0 ? "+" : ""}{asNum(mod, "rebound_ctrl_pct").toFixed(0)}%
          </span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">QUALITY STARTS</span>
          <span className="tv2-cell-val">{asNum(mod, "qs_pct").toFixed(0)}%</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">BLOWOUT RATE</span>
          <span className="tv2-cell-val">{asNum(mod, "rbs_pct").toFixed(0)}%</span>
        </div>
        <div className="tv2-cell">
          <span className="tv2-cell-lbl">FREEZES vs EXP</span>
          <span className="tv2-cell-val" style={{ color: frz >= 0 ? "#1D4ED8" : "#D97706" }}>
            {frz >= 0 ? "+" : ""}{frz.toFixed(1)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function Slide02RoleDna({ player, theme, ratio, goalieScatter }: Slide02Props) {
  const id = player.identity;
  const dna = player.role_dna;
  const isG = id.cohort === "G";
  const isD = id.cohort === "D";
  const accent = theme.header_bg === "#111111" ? "#1D4ED8" : theme.header_bg;
  const geo = dna.shot_geography_or_6zone;
  const quad = dna.usage_quadrant_or_landscape;

  return (
    <article id="export-card" className={`tv2-card ${ratio === "4:5" ? "ratio-4x5" : "ratio-4x3"}`}>
      <div className="tv2-inner">
        <TriptyqueHeader player={player} theme={theme} activeSlide="role_dna" />

        {isG ? (
          <div className="tv2-body">
            <div className="tv2-grid-2" style={{ flex: 1.15 }}>
              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">6-Zone Save % vs NHL Average</span>
                  <span className="tv2-mod-sub">{asNum(geo, "xga").toFixed(1)} xGA · BAYESIAN</span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
                  <GoalieZoneMapV2
                    zones={(geo.zones ?? {}) as Record<string, { sog: number; goals: number; sv_pct: number; lg_sv_pct: number; delta: number }>}
                    clipId={`gzv2-${id.nhl_id}`}
                  />
                </div>
              </div>

              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">NHL Goalie Landscape (Env vs Impact)</span>
                  <span className="tv2-mod-sub">{goalieScatter.length} QUALIFIED GOALIES</span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center" }}>
                  <GoalieLandscapeV2 points={goalieScatter} targetPid={id.nhl_id} accent={accent} />
                </div>
              </div>
            </div>

            <div className="tv2-grid-2" style={{ flex: 0.95 }}>
              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">Cumulative GSAx Game Log</span>
                  <span className="tv2-mod-sub">
                    L5 GSAx {asNum(geo, "last5_gsax") >= 0 ? "+" : ""}{asNum(geo, "last5_gsax").toFixed(1)}
                  </span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center" }}>
                  <GoalieCumGsaxV2 series={(geo.cum_gsax ?? []) as [number, number][]} accent={accent} />
                </div>
              </div>

              <PositionModuleBox mod={dna.position_specific_module} />
            </div>
          </div>
        ) : (
          <div className="tv2-body">
            <div style={{ flex: 1.14, display: "grid", gridTemplateColumns: "1.02fr 0.98fr", gap: 14, minHeight: 0 }}>
              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">
                    {isD ? "5v5 On-Ice Defensive Map (xGA/60)" : "Season Shot Geography"}
                  </span>
                  <span className="tv2-mod-sub">
                    {isD
                      ? `${asNum(geo, "total_sa")} SHOTS AGAINST · ${asNum(geo, "toi_5v5_min").toFixed(0)}m 5v5`
                      : `${asNum(geo, "fenwick")} FENWICK · SLOT ${asNum(geo, "slot_pct").toFixed(0)}%`}
                  </span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
                  {isD ? (
                    <DefenseOnIceMapV2
                      zones={(geo.zones ?? {}) as Record<string, { sa: number; xga_60: number; lg_xga_60: number; delta_pct: number }>}
                      clipId={`donice-${id.nhl_id}`}
                    />
                  ) : (
                    <RinkShotMapV2
                      shots={(geo.shots ?? []) as [number, number, number, number, number][]}
                      accent={accent}
                      clipId={`skv2-${id.nhl_id}`}
                    />
                  )}
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, fontWeight: 700, color: "#64748B", marginTop: 4 }}>
                  {isD ? (
                    <>
                      <span>
                        <strong style={{ color: "#1D4ED8" }}>■</strong> ELITE LOCKDOWN &nbsp;
                        <strong style={{ color: "#DC2626" }}>■</strong> EXPOSED vs NHL AVG
                      </span>
                      <span>TOTAL {asNum(geo, "total_xga").toFixed(1)} xGA CONCEDED</span>
                    </>
                  ) : (
                    <>
                      <span>
                        <strong style={{ color: "#1D4ED8" }}>●</strong> GOAL &nbsp;
                        <strong style={{ color: accent }}>●</strong> SOG &nbsp;
                        <strong>○</strong> MISS
                      </span>
                      <span>AVG DIST {asNum(geo, "avg_dist").toFixed(0)}ft · HD SHOTS {asNum(geo, "hd_shots")}</span>
                    </>
                  )}
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 12, minHeight: 0 }}>
                <div className="tv2-mod">
                  <div className="tv2-mod-head">
                    <span className="tv2-mod-title">Bayesian RAPM · Isolated 5v5</span>
                    <span className="tv2-mod-sub">POSITIVE = BETTER · +/-1 SE</span>
                  </div>
                  <RapmWhiskersV2 rows={dna.bayesian_rapm} />
                </div>
                <PositionModuleBox mod={dna.position_specific_module} />
              </div>
            </div>

            <div style={{ flex: 0.9, display: "grid", gridTemplateColumns: "1.06fr 0.94fr", gap: 14, minHeight: 0 }}>
              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">5v5 WOWY Impact Dumbbell</span>
                  <span className="tv2-mod-sub">xGF% · TOGETHER vs APART</span>
                </div>
                <div style={{ flex: 1, minHeight: 0, overflow: "hidden", display: "flex", alignItems: "center" }}>
                  <WowyDumbbellV2 rows={dna.wowy_dumbbells.slice(0, 4)} shortLast={id.last_name} />
                </div>
              </div>

              <div className="tv2-mod">
                <div className="tv2-mod-head">
                  <span className="tv2-mod-title">Usage Quadrant &amp; On-Ice Rates</span>
                  <span className="tv2-mod-sub">{asStr(quad, "usage_label", id.deployment_tag)}</span>
                </div>
                <div style={{ flex: 1, display: "grid", gridTemplateColumns: "212px 1fr", gap: 12, alignItems: "center" }}>
                  <UsageQuadrantV2 qocPct={asNum(quad, "qoc_pct", 50)} ozPct={asNum(quad, "oz_pct", 50)} accent={accent} />
                  <div className="tv2-grid-2">
                    <div className="tv2-cell">
                      <span className="tv2-cell-lbl">QoC / QoT</span>
                      <span className="tv2-cell-val" style={{ fontSize: 14 }}>{asNum(quad, "qoc_pct")}/{asNum(quad, "qot_pct")}</span>
                    </div>
                    <div className="tv2-cell">
                      <span className="tv2-cell-lbl">HDCA / 60</span>
                      <span className="tv2-cell-val" style={{ fontSize: 14 }}>{asNum(quad, "hdca_60").toFixed(1)}</span>
                    </div>
                    <div className="tv2-cell">
                      <span className="tv2-cell-lbl">xGF / xGA</span>
                      <span className="tv2-cell-val" style={{ fontSize: 13.5 }}>{asNum(quad, "xgf_60").toFixed(2)}/{asNum(quad, "xga_60").toFixed(2)}</span>
                    </div>
                    <div className="tv2-cell">
                      <span className="tv2-cell-lbl">CF / CA 60</span>
                      <span className="tv2-cell-val" style={{ fontSize: 13.5 }}>{asNum(quad, "cf_60").toFixed(0)}/{asNum(quad, "ca_60").toFixed(0)}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        <TriptyqueFooter slideLabel={`02 / 03 · ROLE DNA (${id.cohort})`} teamCode={id.team_code} snapshotUtc={player.meta.snapshot_utc} />
      </div>
    </article>
  );
}