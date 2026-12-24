import { useMemo, useState } from "react";
import type { CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl } from "../design/teams";
import type { CalibrationSnapshot, PlayoffArtifact, TeamProjection } from "../types/artifacts";
import { FzBadge, FzKpiStrip, FzPanel, FzProbBar, FzSegmented } from "../ui/Primitives";

type ViewMode = "cup" | "east" | "west" | "bracket" | "lottery";
type DivFilter = "ALL" | "A" | "M" | "C" | "P";
type SortCol =
  | "proj_pts"
  | "pts"
  | "pts_pct"
  | "vs_cut"
  | "ros_pct"
  | "xgf_pct"
  | "po_pct"
  | "div_pct"
  | "cf_pct"
  | "cup_pct"
  | "lotto1_pct";

const SEASON_GP = 84;

interface PlayoffsModuleProps {
  data: PlayoffArtifact;
  calibration: CalibrationSnapshot;
  format: CanvasFormat;
}

interface EnrichedTeam extends TeamProjection {
  gr: number;
  pts_pct: number;
  pace_84: number;
  conf_cutoff: number;
  vs_cut: number;
  ros_pts: number;
  ros_pct: number;
  pts_needed_cut: number;
  req_cut_pct: number;
}

function teamAccentColor(team: string, fallback = "#B87D56"): string {
  if (team === "BOS") return "#FFB81C";
  const raw = getTeamColor(team);
  if (!raw || !raw.startsWith("#") || raw.length !== 7) return fallback;
  let r = parseInt(raw.slice(1, 3), 16);
  let g = parseInt(raw.slice(3, 5), 16);
  let b = parseInt(raw.slice(5, 7), 16);
  const luma = 0.299 * r + 0.587 * g + 0.114 * b;
  if (luma < 95) {
    const boost = (115 - luma) / 115;
    r = Math.min(255, Math.round(r + (255 - r) * boost * 0.55));
    g = Math.min(255, Math.round(g + (255 - g) * boost * 0.55));
    b = Math.min(255, Math.round(b + (255 - b) * boost * 0.55));
  }
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
}

function darkSafeColor(team: string, fallback = "#B87D56"): string {
  return teamAccentColor(team, fallback);
}

function seedClass(team: TeamProjection): "in" | "wc" | "out" {
  if (!team.in_playoffs) return "out";
  if (team.seed.startsWith("WC")) return "wc";
  return "in";
}

function probBarColor(pct: number, isBos: boolean, isLottery = false): string {
  if (isBos) return "#FFB81C";
  if (isLottery) return pct >= 12 ? "#F26464" : "#B87D56";
  if (pct >= 85) return "#4ADE80";
  if (pct >= 35) return "#B87D56";
  return "#6E6E6E";
}

function statusTier(t: EnrichedTeam): { label: string; tone: "pos" | "gold" | "brown" | "neg" | "neutral" } {
  if (t.po_pct >= 92) return { label: "PLAYOFF LOCK", tone: "pos" };
  if (t.po_pct >= 65) return { label: "CONTENDER", tone: "gold" };
  if (t.po_pct >= 20) return { label: "PLAYOFF BUBBLE", tone: "brown" };
  if (t.po_pct >= 5) return { label: "LONGSHOT", tone: "neutral" };
  return { label: "LOTTERY BOUND", tone: "neg" };
}

function fmtPct3(v: number): string {
  if (v >= 1) return "1.000";
  if (v <= 0) return ".000";
  return v.toFixed(3).replace(/^0/, "");
}

function WideRangeWhisker({
  p10,
  proj,
  p90,
  minScale,
  maxScale,
  color,
  cutoff,
  width = 186,
  showTicks = false,
}: {
  p10: number;
  proj: number;
  p90: number;
  minScale: number;
  maxScale: number;
  color: string;
  cutoff?: number;
  width?: number;
  showTicks?: boolean;
}) {
  const H = showTicks ? 34 : 20;
  const cy = showTicks ? 12 : H / 2;
  const span = Math.max(1, maxScale - minScale);
  const toX = (v: number) => Math.max(5, Math.min(width - 5, 5 + ((v - minScale) / span) * (width - 10)));

  const x10 = toX(p10);
  const xm = toX(proj);
  const x90 = toX(p90);
  const xCut = cutoff !== undefined ? toX(cutoff) : null;
  const ticks = [70, 85, 100, 115, 130].filter((tk) => tk > minScale + 3 && tk < maxScale - 3);

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 10, justifyContent: "flex-end", width: showTicks ? "100%" : undefined }}>
      <svg width={showTicks ? "100%" : width} height={H} viewBox={`0 0 ${width} ${H}`} style={{ display: "block" }}>
        <line x1={5} y1={cy} x2={width - 5} y2={cy} stroke="rgba(255, 255, 255, 0.14)" strokeWidth={1.4} />
        {showTicks &&
          ticks.map((tk) => {
            const xt = toX(tk);
            return (
              <g key={tk}>
                <line x1={xt} y1={cy - 4} x2={xt} y2={cy + 4} stroke="rgba(255, 255, 255, 0.16)" strokeWidth={1} />
                <text x={xt} y={H - 3} textAnchor="middle" fill="#8C8C8C" fontSize={9} fontFamily="var(--font-mono)">
                  {tk}
                </text>
              </g>
            );
          })}
        {xCut !== null && (
          <line
            x1={xCut}
            y1={2}
            x2={xCut}
            y2={cy + 8}
            stroke="#B87D56"
            strokeDasharray="2 2"
            strokeWidth={1.5}
          />
        )}
        <rect
          x={x10}
          y={cy - 4}
          width={Math.max(5, x90 - x10)}
          height={8}
          rx={4}
          fill={color}
          fillOpacity={0.32}
          stroke={color}
          strokeOpacity={0.88}
          strokeWidth={1.1}
        />
        <circle cx={xm} cy={cy} r={4.4} fill={color} stroke="#080808" strokeWidth={1.6} />
      </svg>
      {!showTicks && (
        <span style={{ fontSize: 11.5, color: "#A8A8A8", minWidth: 56, textAlign: "right" }}>
          {p10}{"\u2013"}{p90}
        </span>
      )}
    </div>
  );
}

export function PlayoffsModule(props: PlayoffsModuleProps) {
  const { data, calibration } = props;
  const [view, setView] = useState<ViewMode>("cup");
  const [divFilter, setDivFilter] = useState<DivFilter>("ALL");
  const [sortCol, setSortCol] = useState<SortCol | null>(null);
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [selectedTeamCode, setSelectedTeamCode] = useState<string>("BOS");

  const activeTeams: EnrichedTeam[] = useMemo(() => {
    const raw = data.teams.filter((t) => t.gp > 0 || t.pts > 0);
    const list = raw.length > 0 ? raw : data.teams;
    return list.map((t) => {
      const gr = Math.max(0, SEASON_GP - t.gp);
      const pts_pct = t.gp > 0 ? t.pts / (t.gp * 2) : 0;
      const pace_84 = t.gp > 0 ? (t.pts / t.gp) * SEASON_GP : 0;
      const conf_cutoff = t.conf === "E" ? data.east_cutoff_pts : data.west_cutoff_pts;
      const vs_cut = t.proj_pts - conf_cutoff;
      const ros_pts = Math.max(0, t.proj_pts - t.pts);
      const ros_pct = gr > 0 ? ros_pts / (gr * 2) : 0;
      const pts_needed_cut = Math.max(0, Math.ceil(conf_cutoff) - t.pts);
      const req_cut_pct = gr > 0 ? pts_needed_cut / (gr * 2) : 0;
      return {
        ...t,
        gr,
        pts_pct,
        pace_84,
        conf_cutoff,
        vs_cut,
        ros_pts,
        ros_pct,
        pts_needed_cut,
        req_cut_pct,
      };
    });
  }, [data.teams, data.east_cutoff_pts, data.west_cutoff_pts]);

  const cupFav = useMemo(
    () => [...activeTeams].sort((a, b) => b.cup_pct - a.cup_pct || b.proj_pts - a.proj_pts)[0],
    [activeTeams]
  );
  const bosTeam = useMemo(() => activeTeams.find((t) => t.team === "BOS"), [activeTeams]);

  const inspected: EnrichedTeam = useMemo(() => {
    return (
      activeTeams.find((t) => t.team === selectedTeamCode) ??
      bosTeam ??
      cupFav ??
      activeTeams[0]
    );
  }, [activeTeams, selectedTeamCode, bosTeam, cupFav]);

  const handleViewChange = (next: ViewMode) => {
    setView(next);
    setDivFilter("ALL");
    setSortCol(null);
    setSortDir("desc");
  };

  const toggleSort = (col: SortCol) => {
    if (sortCol === col) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortCol(col);
      setSortDir("desc");
    }
  };

  const rows = useMemo(() => {
    let base: EnrichedTeam[];
    if (view === "east") {
      base = activeTeams
        .filter((t) => t.conf === "E")
        .sort((a, b) => Number(b.in_playoffs) - Number(a.in_playoffs) || b.proj_pts - a.proj_pts);
    } else if (view === "west") {
      base = activeTeams
        .filter((t) => t.conf === "W")
        .sort((a, b) => Number(b.in_playoffs) - Number(a.in_playoffs) || b.proj_pts - a.proj_pts);
    } else if (view === "lottery") {
      base = activeTeams
        .filter((t) => t.lotto1_pct > 0)
        .sort((a, b) => b.lotto1_pct - a.lotto1_pct || a.proj_pts - b.proj_pts);
    } else {
      base = [...activeTeams].sort((a, b) => b.cup_pct - a.cup_pct || b.proj_pts - a.proj_pts);
    }

    if (divFilter !== "ALL") {
      base = base.filter((t) => t.div === divFilter);
    }

    if (sortCol) {
      const mul = sortDir === "desc" ? -1 : 1;
      base = [...base].sort((a, b) => (a[sortCol] - b[sortCol]) * mul || b.proj_pts - a.proj_pts);
    }
    return base;
  }, [activeTeams, view, divFilter, sortCol, sortDir]);

  const minScale = Math.min(60, ...(activeTeams.length ? activeTeams.map((t) => t.pts_p10) : [60])) - 2;
  const maxScale = Math.max(125, ...(activeTeams.length ? activeTeams.map((t) => t.pts_p90) : [125])) + 2;

  const eastBracket = useMemo(() => data.round1_bracket.filter((m) => m.conf === "E"), [data.round1_bracket]);
  const westBracket = useMemo(() => data.round1_bracket.filter((m) => m.conf === "W"), [data.round1_bracket]);

  const inspectedSeries = useMemo(() => {
    if (!inspected) return null;
    return data.round1_bracket.find(
      (m) => m.high_team === inspected.team || m.low_team === inspected.team
    ) ?? null;
  }, [data.round1_bracket, inspected]);

  const inspectedWc2 = useMemo(() => {
    if (!inspected) return null;
    return activeTeams.find((t) => t.conf === inspected.conf && t.seed === "WC2") ?? null;
  }, [activeTeams, inspected]);

  const divOptions: { value: DivFilter; label: string }[] = useMemo(() => {
    if (view === "east") {
      return [
        { value: "ALL", label: "All East" },
        { value: "A", label: "Atlantic" },
        { value: "M", label: "Metro" },
      ];
    }
    if (view === "west") {
      return [
        { value: "ALL", label: "All West" },
        { value: "C", label: "Central" },
        { value: "P", label: "Pacific" },
      ];
    }
    return [
      { value: "ALL", label: "All Div" },
      { value: "A", label: "Atlantic" },
      { value: "M", label: "Metro" },
      { value: "C", label: "Central" },
      { value: "P", label: "Pacific" },
    ];
  }, [view]);

  const panelMeta: Record<ViewMode, { kicker: string; title: string; sub: string }> = {
    cup: {
      kicker: `${data.simulations.toLocaleString("en-US")} MONTE CARLO SIMULATIONS \u00b7 FULL 32-TEAM FIELD`,
      title: "Stanley Cup Contenders & Playoff Race",
      sub: "Click any franchise to inspect its 84-game cutline math, ROS pace, and playoff funnel on the right.",
    },
    east: {
      kicker: `EASTERN CONFERENCE \u00b7 PROJECTED CUTLINE ${data.east_cutoff_pts.toFixed(1)} PTS`,
      title: "Eastern Conference Race",
      sub: "Dashed Heritage Brown cutline marks the 8th Eastern playoff spot. Click any team for cutline math.",
    },
    west: {
      kicker: `WESTERN CONFERENCE \u00b7 PROJECTED CUTLINE ${data.west_cutoff_pts.toFixed(1)} PTS`,
      title: "Western Conference Race",
      sub: "Dashed Heritage Brown cutline marks the 8th Western playoff spot. Click any team for cutline math.",
    },
    bracket: {
      kicker: "PROJECTED ROUND 1 MATCHUPS \u00b7 BEST-OF-SEVEN SERIES MODEL",
      title: "Projected Stanley Cup Bracket",
      sub: "Series win probabilities and expected games length from current Monte Carlo seedings.",
    },
    lottery: {
      kicker: "NHL DRAFT LOTTERY \u00b7 #1 OVERALL PICK ODDS",
      title: "Draft Lottery Race",
      sub: "Non-playoff trajectory probabilities weighted by official NHL lottery draw rules.",
    },
  };

  const renderSortTh = (col: SortCol, label: string, tip?: string) => {
    const active = sortCol === col;
    return (
      <th
        className={`sortable ${active ? "sorted" : ""}`}
        onClick={() => toggleSort(col)}
        title={tip ?? `Sort by ${label}`}
      >
        {label} {active ? (sortDir === "desc" ? "\u25bc" : "\u25b2") : ""}
      </th>
    );
  };

  const tier = inspected ? statusTier(inspected) : null;
  const inspIsBos = inspected?.team === "BOS";

  return (
    <div className="fz-stack">
      <FzKpiStrip
        columns={4}
        items={[
          {
            label: "Stanley Cup Favorite",
            value: cupFav ? `${cupFav.team} ${cupFav.cup_pct.toFixed(1)}%` : "\u2014",
            sub: cupFav ? `${cupFav.rec} \u00b7 Proj ${cupFav.proj_pts.toFixed(1)} pts` : undefined,
            highlight: true,
          },
          {
            label: "Boston Bruins PO Odds",
            value: bosTeam ? `${bosTeam.po_pct.toFixed(1)}%` : "\u2014",
            sub: bosTeam
              ? `${bosTeam.rec} (${bosTeam.pts} pts) \u00b7 ${bosTeam.vs_cut >= 0 ? "+" : ""}${bosTeam.vs_cut.toFixed(1)} vs Cut`
              : "BOS not found",
            tone: "gold",
          },
          {
            label: "East Playoff Cutline",
            value: `${data.east_cutoff_pts.toFixed(1)} pts`,
            sub: bosTeam ? `BOS needs ${bosTeam.pts_needed_cut} pts in ${bosTeam.gr} GR (${fmtPct3(bosTeam.req_cut_pct)})` : "10,000 runs",
            tone: "brown",
          },
          {
            label: "West Playoff Cutline",
            value: `${data.west_cutoff_pts.toFixed(1)} pts`,
            sub: `OOS Model Acc ${calibration.accuracy_pct?.toFixed(1) ?? "\u2014"}% \u00b7 84-GP Season`,
          },
        ]}
      />

      <div className="fz-toolbar">
        <FzSegmented<ViewMode>
          value={view}
          onChange={handleViewChange}
          options={[
            { value: "cup", label: "Cup Race", count: activeTeams.length },
            { value: "east", label: "Eastern Conf", count: activeTeams.filter((t) => t.conf === "E").length },
            { value: "west", label: "Western Conf", count: activeTeams.filter((t) => t.conf === "W").length },
            { value: "bracket", label: "Round 1 Bracket", count: data.round1_bracket.length },
            { value: "lottery", label: "Draft Lottery" },
          ]}
        />

        <div className="fz-toolbar-right">
          {view !== "bracket" && (
            <FzSegmented<DivFilter>
              size="sm"
              value={divFilter}
              onChange={setDivFilter}
              options={divOptions}
            />
          )}
          <FzBadge tone="neutral">UPDATED {data.updated_utc.slice(0, 10)}</FzBadge>
        </div>
      </div>

      {view === "bracket" ? (
        <div className="fz-grid-2">
          {[
            { title: "Eastern Conference", kicker: "ROUND 1 \u00b7 EAST", list: eastBracket },
            { title: "Western Conference", kicker: "ROUND 1 \u00b7 WEST", list: westBracket },
          ].map((conf) => (
            <FzPanel key={conf.title} kicker={conf.kicker} title={conf.title}>
              <div className="fz-series-list">
                {conf.list.map((m) => {
                  const isBos = m.high_team === "BOS" || m.low_team === "BOS";
                  const lowWin = Math.max(0, 100 - m.high_win_pct);
                  return (
                    <div key={`${m.conf}-${m.matchup_tag}`} className={`fz-series-card ${isBos ? "is-bos" : ""}`}>
                      <div className="fz-series-top">
                        <span>{m.matchup_tag}</span>
                        <span>Exp. {m.exp_games.toFixed(2)} games</span>
                      </div>

                      <div className="fz-series-row">
                        <span className="fz-series-team">
                          <FzBadge tone={m.high_team === "BOS" ? "gold" : "neutral"}>{m.high_seed}</FzBadge>
                          <img src={getTeamLogoUrl(m.high_team, "dark")} alt={m.high_team} className="fz-team-logo-md" />
                          <span style={{ color: m.high_team === "BOS" ? "#FFB81C" : "#F5F5F5", fontSize: 14 }}>{m.high_team}</span>
                          <span style={{ color: "#C4C4C4", fontWeight: 800, fontSize: 14 }}>{m.high_win_pct.toFixed(1)}%</span>
                        </span>

                        <span style={{ fontSize: 10.5, color: "#6E6E6E", fontFamily: "var(--font-mono)" }}>VS</span>

                        <span className="fz-series-team">
                          <span style={{ color: "#C4C4C4", fontWeight: 800, fontSize: 14 }}>{lowWin.toFixed(1)}%</span>
                          <span style={{ color: m.low_team === "BOS" ? "#FFB81C" : "#F5F5F5", fontSize: 14 }}>{m.low_team}</span>
                          <img src={getTeamLogoUrl(m.low_team, "dark")} alt={m.low_team} className="fz-team-logo-md" />
                          <FzBadge tone={m.low_team === "BOS" ? "gold" : "neutral"}>{m.low_seed}</FzBadge>
                        </span>
                      </div>

                      <FzProbBar
                        leftPct={m.high_win_pct}
                        leftColor={darkSafeColor(m.high_team, "#D4D4D4")}
                        rightColor={darkSafeColor(m.low_team, "#7A7A7A")}
                        height={7}
                      />
                    </div>
                  );
                })}
              </div>
            </FzPanel>
          ))}
        </div>
      ) : (
        <div className="fz-po-workspace">
          {/* LEFT: Main High-Density Standings & Monte Carlo Table */}
          <FzPanel
            kicker={panelMeta[view].kicker}
            title={panelMeta[view].title}
            subtitle={panelMeta[view].sub}
            flush
            right={
              <FzBadge tone="brown">
                {view === "east"
                  ? `EAST CUT ${data.east_cutoff_pts.toFixed(1)}`
                  : view === "west"
                    ? `WEST CUT ${data.west_cutoff_pts.toFixed(1)}`
                    : `EAST ${data.east_cutoff_pts.toFixed(1)} \u00b7 WEST ${data.west_cutoff_pts.toFixed(1)}`}
              </FzBadge>
            }
          >
            <div className="fz-table-wrap">
              <table className="fz-table po-wide">
                <thead>
                  <tr>
                    <th className="center">#</th>
                    <th className="left">Franchise</th>
                    <th className="center">Seed</th>
                    <th className="center">Record</th>
                    {renderSortTh("pts", "Pts")}
                    {renderSortTh("pts_pct", "PTS%", "Current Points Percentage")}
                    {renderSortTh("proj_pts", "Proj")}
                    {renderSortTh("vs_cut", "vs Cut", "Projected points above/below conference playoff cutline")}
                    <th>P10{"\u2013"}P90 Projection Band</th>
                    {renderSortTh("xgf_pct", "5v5 xGF%")}
                    {view === "lottery" ? (
                      <>
                        {renderSortTh("po_pct", "PO%")}
                        {renderSortTh("lotto1_pct", "#1 Pick%")}
                      </>
                    ) : (
                      <>
                        {renderSortTh("po_pct", "Playoffs%")}
                        {renderSortTh("cup_pct", "Cup%")}
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((t, idx) => {
                    const isBos = t.team === "BOS";
                    const isSel = inspected?.team === t.team;
                    const showCutline = (view === "east" || view === "west") && divFilter === "ALL" && !sortCol && idx === 7;
                    const rowCls = [
                      isBos ? "is-bos" : "",
                      isSel ? "is-selected" : "",
                      showCutline ? "cutline" : "",
                    ]
                      .filter(Boolean)
                      .join(" ");
                    const sc = seedClass(t);
                    const whiskerCol = darkSafeColor(t.team, "#B87D56");

                    return (
                      <tr key={t.team} className={rowCls} onClick={() => setSelectedTeamCode(t.team)}>
                        <td className="center dim">{idx + 1}</td>
                        <td className="left">
                          <div className="fz-po-team-cell">
                            <img src={getTeamLogoUrl(t.team, "dark")} alt={t.team} className="fz-team-logo-md" />
                            <div>
                              <div className="fz-po-team-name lg" style={{ color: isBos ? "#FFB81C" : "#F5F5F5" }}>
                                {t.name}
                              </div>
                              <div className="fz-po-team-sub lg">
                                {t.team} {"\u00b7"} {t.conf === "E" ? "East" : "West"} ({t.div}) {"\u00b7"} {t.gr} GR
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="center">
                          <span className={`fz-seed-pill ${sc}`}>{t.seed}</span>
                        </td>
                        <td className="center dim">{t.rec}</td>
                        <td><strong>{t.pts}</strong></td>
                        <td className="dim">{fmtPct3(t.pts_pct)}</td>
                        <td>
                          <strong style={{ color: isBos ? "#FFB81C" : "#FFFFFF", fontSize: 13.5 }}>
                            {t.proj_pts.toFixed(1)}
                          </strong>
                        </td>
                        <td
                          style={{
                            color: t.vs_cut >= 3 ? "#4ADE80" : t.vs_cut <= -3 ? "#F26464" : "#FFB81C",
                            fontWeight: 700,
                          }}
                        >
                          {t.vs_cut >= 0 ? "+" : ""}
                          {t.vs_cut.toFixed(1)}
                        </td>
                        <td>
                          <WideRangeWhisker
                            p10={t.pts_p10}
                            proj={t.proj_pts}
                            p90={t.pts_p90}
                            minScale={minScale}
                            maxScale={maxScale}
                            color={whiskerCol}
                            cutoff={t.conf_cutoff}
                            width={186}
                          />
                        </td>
                        <td style={{ color: t.xgf_pct >= 52 ? "#4ADE80" : t.xgf_pct <= 47.5 ? "#F26464" : "#C4C4C4", fontWeight: 700 }}>
                          {t.xgf_pct.toFixed(1)}%
                        </td>

                        {view === "lottery" ? (
                          <>
                            <td className="dim">{t.po_pct.toFixed(1)}%</td>
                            <td>
                              <div className="fz-inline-bar wide">
                                <div className="fz-inline-bar-track">
                                  <div
                                    className="fz-inline-bar-fill"
                                    style={{
                                      width: `${Math.min(100, t.lotto1_pct * 3.8)}%`,
                                      background: probBarColor(t.lotto1_pct, isBos, true),
                                    }}
                                  />
                                </div>
                                <strong style={{ minWidth: 46, color: t.lotto1_pct >= 10 ? "#F26464" : "#F5F5F5" }}>
                                  {t.lotto1_pct.toFixed(1)}%
                                </strong>
                              </div>
                            </td>
                          </>
                        ) : (
                          <>
                            <td>
                              <div className="fz-inline-bar wide">
                                <div className="fz-inline-bar-track">
                                  <div
                                    className="fz-inline-bar-fill"
                                    style={{
                                      width: `${Math.min(100, t.po_pct)}%`,
                                      background: probBarColor(t.po_pct, isBos),
                                    }}
                                  />
                                </div>
                                <strong style={{ minWidth: 48 }}>{t.po_pct.toFixed(1)}%</strong>
                              </div>
                            </td>
                            <td>
                              <div className="fz-inline-bar cup">
                                <div className="fz-inline-bar-track">
                                  <div
                                    className="fz-inline-bar-fill"
                                    style={{
                                      width: `${Math.min(100, t.cup_pct * 4)}%`,
                                      background: t.cup_pct >= 8 ? "#FFB81C" : "#B87D56",
                                    }}
                                  />
                                </div>
                                <strong
                                  style={{
                                    minWidth: 42,
                                    color: t.cup_pct >= 8 ? "#FFB81C" : t.cup_pct >= 3 ? "#F5F5F5" : "#969696",
                                  }}
                                >
                                  {t.cup_pct.toFixed(1)}%
                                </strong>
                              </div>
                            </td>
                          </>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </FzPanel>

          {/* RIGHT: Sticky Franchise Race Inspector */}
          {inspected && tier && (
            <aside
              className="fz-po-inspector"
              style={{ "--fz-team-accent": teamAccentColor(inspected.team) } as React.CSSProperties}
            >
              <FzPanel
                kicker={`FRANCHISE RACE INSPECTOR \u00b7 ${inspected.conf === "E" ? "EASTERN" : "WESTERN"} CONF`}
                accent={inspIsBos ? "gold" : "default"}
                right={<FzBadge tone={tier.tone}>{tier.label}</FzBadge>}
              >
                <div className="fz-stack">
                  <div className="fz-insp-hero">
                    <div className="fz-insp-id">
                      <img src={getTeamLogoUrl(inspected.team, "dark")} alt={inspected.team} className="fz-insp-logo" />
                      <div>
                        <div className="fz-insp-name" style={{ color: inspIsBos ? "#FFB81C" : "#FFFFFF" }}>
                          {inspected.name}
                        </div>
                        <div className="fz-insp-sub">
                          {inspected.rec} ({inspected.pts} pts in {inspected.gp} GP) {"\u00b7"} Seed {inspected.seed}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Large P10-P90 Distribution Bar with Cutline */}
                  <div>
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        fontFamily: "var(--font-mono)",
                        fontSize: 10,
                        color: "#969696",
                        marginBottom: 4,
                      }}
                    >
                      <span>P10: {inspected.pts_p10} PTS</span>
                      <span style={{ color: "#F5F5F5", fontWeight: 700 }}>PROJ: {inspected.proj_pts.toFixed(1)}</span>
                      <span>P90: {inspected.pts_p90} PTS</span>
                    </div>
                    <WideRangeWhisker
                      p10={inspected.pts_p10}
                      proj={inspected.proj_pts}
                      p90={inspected.pts_p90}
                      minScale={minScale}
                      maxScale={maxScale}
                      color={darkSafeColor(inspected.team, "#B87D56")}
                      cutoff={inspected.conf_cutoff}
                      width={340}
                      showTicks
                    />
                  </div>

                  {/* 84-Game Bubble Math */}
                  <div className="fz-insp-grid">
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">Current 84-GP Pace</span>
                      <strong className="fz-insp-stat-val">{inspected.pace_84.toFixed(1)} pts</strong>
                      <span className="fz-insp-stat-sub">PTS% {fmtPct3(inspected.pts_pct)}</span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">Model ROS Pace</span>
                      <strong
                        className="fz-insp-stat-val"
                        style={{
                          color:
                            inspected.ros_pct - inspected.pts_pct >= 0.025
                              ? "#4ADE80"
                              : inspected.ros_pct - inspected.pts_pct <= -0.025
                                ? "#F26464"
                                : "#F5F5F5",
                        }}
                      >
                        {fmtPct3(inspected.ros_pct)}
                      </strong>
                      <span className="fz-insp-stat-sub">
                        +{inspected.ros_pts.toFixed(1)} pts in {inspected.gr} GR
                      </span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">Cutline Target</span>
                      <strong className="fz-insp-stat-val">{Math.ceil(inspected.conf_cutoff)} pts</strong>
                      <span className="fz-insp-stat-sub">
                        Needs {inspected.pts_needed_cut} pts ({fmtPct3(inspected.req_cut_pct)})
                      </span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">5v5 Play Driving</span>
                      <strong
                        className="fz-insp-stat-val"
                        style={{
                          color: inspected.xgf_pct >= 52 ? "#4ADE80" : inspected.xgf_pct <= 47.5 ? "#F26464" : "#F5F5F5",
                        }}
                      >
                        {inspected.xgf_pct.toFixed(1)}%
                      </strong>
                      <span className="fz-insp-stat-sub">Expected Goals Share</span>
                    </div>
                  </div>

                  {/* Playoff Funnel */}
                  <div className="fz-funnel">
                    {[
                      { label: "Make Playoffs", val: inspected.po_pct, col: probBarColor(inspected.po_pct, inspIsBos) },
                      { label: "Win Division", val: inspected.div_pct, col: teamAccentColor(inspected.team) },
                      { label: "Conference Final", val: inspected.cf_pct, col: teamAccentColor(inspected.team) },
                      { label: "Win Stanley Cup", val: inspected.cup_pct, col: inspIsBos ? "#FFB81C" : teamAccentColor(inspected.team) },
                      ...(inspected.lotto1_pct > 0
                        ? [{ label: "#1 Draft Lottery Pick", val: inspected.lotto1_pct, col: "#F26464" }]
                        : []),
                    ].map((row) => (
                      <div key={row.label} className="fz-funnel-row">
                        <div className="fz-funnel-top">
                          <span style={{ color: "#C4C4C4" }}>{row.label}</span>
                          <strong style={{ color: "#FFFFFF" }}>{row.val.toFixed(1)}%</strong>
                        </div>
                        <div className="fz-funnel-track">
                          <div
                            className="fz-funnel-fill"
                            style={{ width: `${Math.min(100, row.val)}%`, background: row.col }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Matchup / Bubble Context Callout */}
                  <div className={`fz-insp-callout ${inspIsBos ? "is-bos" : ""}`}>
                    {inspectedSeries ? (
                      <>
                        <div style={{ color: "#FFB81C", fontWeight: 700, marginBottom: 4 }}>
                          PROJECTED ROUND 1 ({inspectedSeries.matchup_tag})
                        </div>
                        <div>
                          {inspectedSeries.high_team} ({inspectedSeries.high_seed}) vs{" "}
                          {inspectedSeries.low_team} ({inspectedSeries.low_seed}) {"\u00b7"}{" "}
                          <strong style={{ color: "#FFFFFF" }}>
                            {inspectedSeries.high_team === inspected.team
                              ? inspectedSeries.high_win_pct.toFixed(1)
                              : (100 - inspectedSeries.high_win_pct).toFixed(1)}
                            %
                          </strong>{" "}
                          series win odds (exp. {inspectedSeries.exp_games.toFixed(1)} GP).
                        </div>
                      </>
                    ) : (
                      <>
                        <div style={{ color: "#B87D56", fontWeight: 700, marginBottom: 4 }}>
                          WILD CARD CHASE CONTEXT
                        </div>
                        <div>
                          Currently projecting{" "}
                          <strong style={{ color: "#F26464" }}>{inspected.vs_cut.toFixed(1)} pts</strong> below the{" "}
                          {inspected.conf_cutoff.toFixed(1)}-pt cutline
                          {inspectedWc2
                            ? ` (WC2: ${inspectedWc2.team} at ${inspectedWc2.proj_pts.toFixed(1)} proj pts)`
                            : ""}
                          . Needs a{" "}
                          <strong style={{ color: "#FFFFFF" }}>{fmtPct3(inspected.req_cut_pct)}</strong> points pace over
                          the final {inspected.gr} games.
                        </div>
                      </>
                    )}
                  </div>
                </div>
              </FzPanel>
            </aside>
          )}
        </div>
      )}
    </div>
  );
}
