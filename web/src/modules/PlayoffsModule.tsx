import { useState } from "react";
import { CardFrame, type CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl } from "../design/teams";
import type { CalibrationSnapshot, PlayoffArtifact, TeamProjection } from "../types/artifacts";

type ViewMode = "cup" | "east" | "west" | "bracket" | "lottery";

interface PlayoffsModuleProps {
  data: PlayoffArtifact;
  calibration: CalibrationSnapshot;
  format: CanvasFormat;
}

function seedStyle(team: TeamProjection): string {
  if (!team.in_playoffs) return "out";
  if (team.seed.startsWith("WC")) return "wc";
  return "in";
}

function RangeWhisker({
  p10,
  proj,
  p90,
  minScale,
  maxScale,
  color,
  cutoff,
}: {
  p10: number;
  proj: number;
  p90: number;
  minScale: number;
  maxScale: number;
  color: string;
  cutoff?: number;
}) {
  const W = 132;
  const H = 18;
  const span = Math.max(1, maxScale - minScale);
  const toX = (v: number) => Math.max(4, Math.min(W - 4, 4 + ((v - minScale) / span) * (W - 8)));

  const x10 = toX(p10);
  const xm = toX(proj);
  const x90 = toX(p90);
  const xCut = cutoff !== undefined ? toX(cutoff) : null;

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
        <line x1={4} y1={H / 2} x2={W - 4} y2={H / 2} stroke="rgba(15, 23, 42, 0.14)" strokeWidth={1.5} />
        {xCut !== null && (
          <line
            x1={xCut}
            y1={2}
            x2={xCut}
            y2={H - 2}
            stroke="#dc2626"
            strokeDasharray="2 2"
            strokeWidth={1.2}
            opacity={0.75}
          />
        )}
        <rect
          x={x10}
          y={H / 2 - 3.5}
          width={Math.max(4, x90 - x10)}
          height={7}
          rx={3.5}
          fill={color}
          fillOpacity={0.28}
          stroke={color}
          strokeOpacity={0.75}
          strokeWidth={1}
        />
        <circle cx={xm} cy={H / 2} r={4} fill={color} stroke="#ffffff" strokeWidth={1.6} />
      </svg>
      <span className="num" style={{ fontSize: 10.5, color: "var(--ink-faint)", minWidth: 46 }}>
        {p10}–{p90}
      </span>
    </div>
  );
}

export function PlayoffsModule({ data, calibration, format }: PlayoffsModuleProps) {
  const [view, setView] = useState<ViewMode>("cup");

  const cupSorted = [...data.teams].sort((a, b) => b.cup_pct - a.cup_pct || b.proj_pts - a.proj_pts);
  const eastSorted = data.teams
    .filter((t) => t.conf === "E")
    .sort((a, b) => Number(b.in_playoffs) - Number(a.in_playoffs) || b.proj_pts - a.proj_pts);
  const westSorted = data.teams
    .filter((t) => t.conf === "W")
    .sort((a, b) => Number(b.in_playoffs) - Number(a.in_playoffs) || b.proj_pts - a.proj_pts);
  const lottoSorted = [...data.teams]
    .filter((t) => t.lotto1_pct > 0)
    .sort((a, b) => b.lotto1_pct - a.lotto1_pct)
    .slice(0, 12);

  const cupFav = cupSorted[0];
  const isCompact = format === "4x5";
  const tableRows =
    view === "cup"
      ? cupSorted.slice(0, isCompact ? 10 : 14)
      : view === "east"
        ? eastSorted
        : view === "west"
          ? westSorted
          : lottoSorted;

  const minScale = Math.min(55, ...tableRows.map((t) => t.pts_p10)) - 2;
  const maxScale = Math.max(125, ...tableRows.map((t) => t.pts_p90)) + 2;
  const activeCutoff = view === "east" ? data.east_cutoff_pts : view === "west" ? data.west_cutoff_pts : undefined;

  const titleMap: Record<ViewMode, string> = {
    cup: "Stanley Cup Contenders",
    east: "Eastern Conference Race",
    west: "Western Conference Race",
    bracket: "Projected Round 1 Bracket",
    lottery: "NHL Draft Lottery Odds",
  };

  const accentMap: Record<ViewMode, string> = {
    cup: getTeamColor(cupFav.team),
    east: "#1d4ed8",
    west: "#b45309",
    bracket: "#be123c",
    lottery: "#dc2626",
  };

  const controls = (
    <>
      <span className="ctrl-label">Playoffs View</span>
      <div className="ctrl-pills">
        {(
          [
            ["cup", "Cup Odds"],
            ["east", "East Race"],
            ["west", "West Race"],
            ["bracket", "Bo7 Bracket"],
            ["lottery", "Draft Lottery"],
          ] as [ViewMode, string][]
        ).map(([key, label]) => (
          <button key={key} className={`ctrl-btn ${view === key ? "active" : ""}`} onClick={() => setView(key)}>
            {label}
          </button>
        ))}
      </div>
    </>
  );

  return (
    <CardFrame
      kicker={`2026–27 NHL PLAYOFF ENGINE · ${data.simulations.toLocaleString()} MONTE CARLO SIMULATIONS`}
      title={titleMap[view]}
      subtitle="5v5 xG v2 strength ratings, B2B travel fatigue, and exact 2-2-1-1-1 Best-of-7 series dynamic programming."
      format={format}
      updatedUtc={data.updated_utc}
      accentColor={accentMap[view]}
      controls={controls}
      rightSlot={
        view === "cup" ? (
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <img src={getTeamLogoUrl(cupFav.team)} alt={cupFav.team} style={{ width: 46, height: 46 }} />
            <div className="num" style={{ textAlign: "right" }}>
              <div style={{ fontSize: 10, color: "var(--ink-faint)", letterSpacing: "0.08em" }}>CUP FAVORITE</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: getTeamColor(cupFav.team) }}>
                {cupFav.cup_pct.toFixed(1)}%
              </div>
            </div>
          </div>
        ) : undefined
      }
      meta={[
        { label: "Cup Favorite", value: `${cupFav.team} ${cupFav.cup_pct.toFixed(1)}%` },
        { label: "East Cut Line", value: `${data.east_cutoff_pts.toFixed(1)} PTS` },
        { label: "West Cut Line", value: `${data.west_cutoff_pts.toFixed(1)} PTS` },
        {
          label: "Audit Brier · AUC",
          value: `${calibration.brier_score?.toFixed(4) ?? "—"} · ${calibration.xg_oof_auc.toFixed(3)}`,
        },
      ]}
    >
      {view === "bracket" ? (
        <div className="bracket-3col">
          {/* Conférence Est */}
          <div>
            <div className="conf-title-bar">
              <span>Eastern Conference</span>
              <span className="num" style={{ fontSize: 11, color: "var(--accent-blue)" }}>
                CUT {data.east_cutoff_pts.toFixed(1)} PTS
              </span>
            </div>
            {data.round1_bracket
              .filter((s) => s.conf === "E")
              .map((s) => {
                const lowPct = +(100 - s.high_win_pct).toFixed(1);
                return (
                  <div className="series-card" key={`E-${s.matchup_tag}`}>
                    <div className="series-meta">
                      <span>{s.matchup_tag}</span>
                      <span>EXP {s.exp_games.toFixed(2)} GP</span>
                    </div>
                    <div className="series-matchup">
                      <div className="series-side">
                        <img className="team-logo" src={getTeamLogoUrl(s.high_team)} alt={s.high_team} />
                        <div>
                          <div style={{ fontWeight: 700, fontSize: 13 }}>
                            {s.high_team}{" "}
                            <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)" }}>
                              {s.high_seed}
                            </span>
                          </div>
                          <div className="num" style={{ fontSize: 15, fontWeight: 700, color: getTeamColor(s.high_team) }}>
                            {s.high_win_pct.toFixed(1)}%
                          </div>
                        </div>
                      </div>
                      <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)", textAlign: "center" }}>
                        VS
                      </span>
                      <div className="series-side right">
                        <div>
                          <div style={{ fontWeight: 700, fontSize: 13 }}>
                            <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)" }}>
                              {s.low_seed}
                            </span>{" "}
                            {s.low_team}
                          </div>
                          <div className="num" style={{ fontSize: 15, fontWeight: 700, color: getTeamColor(s.low_team) }}>
                            {lowPct.toFixed(1)}%
                          </div>
                        </div>
                        <img className="team-logo" src={getTeamLogoUrl(s.low_team)} alt={s.low_team} />
                      </div>
                    </div>
                    <div className="series-bar">
                      <div style={{ width: `${s.high_win_pct}%`, background: getTeamColor(s.high_team) }} />
                      <div style={{ width: `${lowPct}%`, background: getTeamColor(s.low_team), opacity: 0.62 }} />
                    </div>
                  </div>
                );
              })}
          </div>

          {/* Colonne centrale : Coupe Stanley */}
          <div className="cup-center-panel">
            <div className="num" style={{ fontSize: 10, letterSpacing: "0.12em", color: "var(--accent-amber)", fontWeight: 700 }}>
              STANLEY CUP FINAL
            </div>
            <div style={{ fontFamily: "var(--font-display)", fontSize: 26, fontWeight: 800, marginTop: 2, marginBottom: 10 }}>
              TOP CUP ODDS
            </div>
            {cupSorted.slice(0, 6).map((t) => (
              <div className="cup-fav-row" key={t.team}>
                <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                  <img src={getTeamLogoUrl(t.team)} alt={t.team} style={{ width: 22, height: 22 }} />
                  <span style={{ fontWeight: 700 }}>{t.team}</span>
                </div>
                <div className="num" style={{ textAlign: "right" }}>
                  <span style={{ fontWeight: 700, color: getTeamColor(t.team) }}>{t.cup_pct.toFixed(1)}%</span>
                  <span style={{ fontSize: 10, color: "var(--ink-faint)", marginLeft: 5 }}>CF {t.cf_pct.toFixed(0)}%</span>
                </div>
              </div>
            ))}
          </div>

          {/* Conférence Ouest */}
          <div>
            <div className="conf-title-bar">
              <span>Western Conference</span>
              <span className="num" style={{ fontSize: 11, color: "var(--accent-amber)" }}>
                CUT {data.west_cutoff_pts.toFixed(1)} PTS
              </span>
            </div>
            {data.round1_bracket
              .filter((s) => s.conf === "W")
              .map((s) => {
                const lowPct = +(100 - s.high_win_pct).toFixed(1);
                return (
                  <div className="series-card" key={`W-${s.matchup_tag}`}>
                    <div className="series-meta">
                      <span>{s.matchup_tag}</span>
                      <span>EXP {s.exp_games.toFixed(2)} GP</span>
                    </div>
                    <div className="series-matchup">
                      <div className="series-side">
                        <img className="team-logo" src={getTeamLogoUrl(s.high_team)} alt={s.high_team} />
                        <div>
                          <div style={{ fontWeight: 700, fontSize: 13 }}>
                            {s.high_team}{" "}
                            <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)" }}>
                              {s.high_seed}
                            </span>
                          </div>
                          <div className="num" style={{ fontSize: 15, fontWeight: 700, color: getTeamColor(s.high_team) }}>
                            {s.high_win_pct.toFixed(1)}%
                          </div>
                        </div>
                      </div>
                      <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)", textAlign: "center" }}>
                        VS
                      </span>
                      <div className="series-side right">
                        <div>
                          <div style={{ fontWeight: 700, fontSize: 13 }}>
                            <span className="num" style={{ fontSize: 10, color: "var(--ink-faint)" }}>
                              {s.low_seed}
                            </span>{" "}
                            {s.low_team}
                          </div>
                          <div className="num" style={{ fontSize: 15, fontWeight: 700, color: getTeamColor(s.low_team) }}>
                            {lowPct.toFixed(1)}%
                          </div>
                        </div>
                        <img className="team-logo" src={getTeamLogoUrl(s.low_team)} alt={s.low_team} />
                      </div>
                    </div>
                    <div className="series-bar">
                      <div style={{ width: `${s.high_win_pct}%`, background: getTeamColor(s.high_team) }} />
                      <div style={{ width: `${lowPct}%`, background: getTeamColor(s.low_team), opacity: 0.62 }} />
                    </div>
                  </div>
                );
              })}
          </div>
        </div>
      ) : (
        <table className="bc-table">
          <thead>
            <tr>
              <th className="left">#</th>
              <th className="left">Team</th>
              {!isCompact && <th>Rec</th>}
              <th>Proj Pts</th>
              {!isCompact && <th style={{ textAlign: "center" }}>Points Distribution (P10–P90)</th>}
              {!isCompact && <th>5v5 xGF%</th>}
              {view !== "lottery" && <th>Playoffs</th>}
              {view !== "lottery" && <th>Stanley Cup</th>}
              {view === "lottery" && <th>#1 Pick Odds</th>}
              {!isCompact && <th>SOS</th>}
            </tr>
          </thead>
          <tbody>
            {tableRows.map((t, idx) => {
              const isCut = (view === "east" || view === "west") && idx === 7;
              const tmColor = getTeamColor(t.team);
              const barPct =
                view === "lottery"
                  ? Math.min(100, t.lotto1_pct * 3.8)
                  : Math.min(100, t.cup_pct * 3.9);
              return (
                <tr key={t.team} className={isCut ? "cutline" : ""}>
                  <td className="left num" style={{ color: "var(--ink-faint)", width: 26 }}>
                    {idx + 1}
                  </td>
                  <td className="left">
                    <div className="team-cell">
                      <span className={`seed-tag ${seedStyle(t)}`}>{t.seed}</span>
                      <img className="team-logo" src={getTeamLogoUrl(t.team)} alt={t.team} />
                      <span style={{ fontWeight: 600 }}>{isCompact ? t.team : t.name}</span>
                    </div>
                  </td>
                  {!isCompact && (
                    <td className="num" style={{ color: "var(--ink-soft)" }}>
                      {t.rec}
                    </td>
                  )}
                  <td className="num" style={{ fontWeight: 700, color: "var(--ink)" }}>
                    {t.proj_pts.toFixed(1)}
                  </td>
                  {!isCompact && (
                    <td style={{ textAlign: "center" }}>
                      <RangeWhisker
                        p10={t.pts_p10}
                        proj={t.proj_pts}
                        p90={t.pts_p90}
                        minScale={minScale}
                        maxScale={maxScale}
                        color={tmColor}
                        cutoff={activeCutoff}
                      />
                    </td>
                  )}
                  {!isCompact && (
                    <td
                      className="num"
                      style={{
                        fontWeight: 600,
                        color:
                          t.xgf_pct >= 52 ? "var(--accent-green)" : t.xgf_pct <= 48 ? "var(--accent-red)" : "var(--ink-soft)",
                      }}
                    >
                      {t.xgf_pct.toFixed(1)}%
                    </td>
                  )}
                  {view !== "lottery" && (
                    <td className="num" style={{ fontWeight: 600 }}>
                      {t.po_pct >= 99.9 ? ">99%" : t.po_pct <= 0.1 ? "<0.1%" : `${t.po_pct.toFixed(1)}%`}
                    </td>
                  )}
                  {view !== "lottery" && (
                    <td className="num" style={{ width: 162 }}>
                      <div className="prob-cell">
                        <div className="prob-track">
                          <div className="prob-fill" style={{ width: `${barPct}%`, background: tmColor }} />
                        </div>
                        <span style={{ fontWeight: 700, minWidth: 44 }}>{t.cup_pct.toFixed(1)}%</span>
                      </div>
                    </td>
                  )}
                  {view === "lottery" && (
                    <td className="num" style={{ width: 168 }}>
                      <div className="prob-cell">
                        <div className="prob-track">
                          <div className="prob-fill" style={{ width: `${barPct}%`, background: "var(--accent-red)" }} />
                        </div>
                        <span style={{ fontWeight: 700, minWidth: 44 }}>{t.lotto1_pct.toFixed(1)}%</span>
                      </div>
                    </td>
                  )}
                  {!isCompact && (
                    <td className="num" style={{ color: "var(--ink-faint)", fontSize: 11.5 }}>
                      #{t.sos_rank}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </CardFrame>
  );
}