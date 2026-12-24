import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Award, BarChart3, ExternalLink, Flame, Shield, Star, Target, Users } from "lucide-react";
import { getTeamColor, getTeamLogoUrl, NHL_TEAM_META } from "../design/teams";
import "../design/match-center.css";
import type { RecentGame } from "../types/artifacts";
import { exportPostgameBroadcastPng } from "../export/flazcoBroadcastPng";


function cleanLocName(val: unknown): string {
  if (val && typeof val === "object" && "default" in (val as Record<string, unknown>)) {
    return String((val as Record<string, unknown>).default ?? "").trim();
  }
  const s = String(val ?? "").trim();
  const m = s.match(/['"]default['"]\s*:\s*['"]([^'"]+)['"]/);
  return m ? m[1] : s;
}

interface LinescorePeriod {
  period: number; label: string;
  away_goals: number; home_goals: number;
  away_sog: number; home_sog: number;
  away_xg: number; home_xg: number;
  away_hdc: number; home_hdc: number;
}

interface GoalEvent {
  period: number; label: string; clock: string; team: string; strength: string;
  scorer_id?: number | null; scorer: string; headshot?: string; goals_to_date?: number | null;
  assists: { player_id?: number | null; name: string; to_date?: number | null }[];
  shot_type: string; distance?: number | null; xg: number; tags: string[];
  away_score: number; home_score: number; is_gwg: boolean;
}

interface ShootoutAttempt {
  sequence: number; team: string; player: string; headshot?: string;
  result: string; shot_type: string; game_winner: boolean;
}

interface PenaltyEvent {
  period: number; label: string; clock: string; team: string;
  player: string; drawn_by?: string; infraction: string; minutes: number;
}

interface StarItem {
  star: number; player_id?: number | null; name: string; team: string;
  pos: string; sweater: string; headshot?: string; stat_line: string;
}

interface TeamStatLine {
  sog: number; fo_pct: number; pp_str: string; pp_pct: number;
  pim: number; hits: number; blocks: number; takeaways: number; giveaways: number;
}

interface TacticalXg {
  xg: number; xg_5v5: number; hd: number; md: number; ld: number;
  slot: number; rush: number; rebound: number; royal_road: number; fenwick: number; avg_dist: number;
}

interface SkaterRow {
  player_id: number; team: string; group: string; name: string; pos: string; sweater: string; headshot?: string;
  toi: string; toi_sec: number; shifts: number;
  g: number; a: number; pts: number; plus_minus: number; pim: number;
  sog: number; ixg: number; hdc: number;
  oi_xgf: number; oi_xga: number; oi_xgf_pct: number | null;
  hits: number; blocks: number; takeaways: number; giveaways: number;
  fo_pct: number | null; ppg: number; game_score: number;
}

interface GoalieRow {
  player_id: number; team: string; name: string; sweater: string; headshot?: string;
  starter: boolean; decision: string; toi: string; toi_sec: number;
  sa: number; sv: number; ga: number; sv_pct: number; xsv_pct: number; xga: number; gsax: number;
  ev_sa: string; pp_sa: string; sh_sa: string; hd_sa: number; hd_ga: number;
}

interface MatchSummaryPayload {
  game_id: number; season: string; game_date: string; period_type: string;
  away_team: string; home_team: string; away_score: number; home_score: number;
  meta: {
    venue: string; venue_city: string; away_record: string; home_record: string;
    referees: string[]; linesmen: string[]; away_coach: string; home_coach: string;
    away_scratches: string[]; home_scratches: string[]; enriched_nhl_api: boolean;
  };
  deserve_to_win: {
    away_win_pct: number; home_win_pct: number;
    expected_away_goals: number; expected_home_goals: number;
    verdict: string; tone: "dominant" | "balanced" | "steal"; sims: number;
  };
  three_stars: StarItem[];
  linescore: LinescorePeriod[];
  scoring_summary: GoalEvent[];
  shootout: ShootoutAttempt[];
  penalties: PenaltyEvent[];
  team_stats: Record<string, TeamStatLine>;
  tactical_xg: Record<string, TacticalXg>;
  skaters: SkaterRow[];
  goalies: GoalieRow[];
  official_reports?: { game_summary_url: string; event_summary_url: string };
}

type MainTab = "center" | "boxscore" | "export";
type LsMetric = "goals" | "sog" | "xg" | "hdc";
type SortKey = "game_score" | "pts" | "g" | "a" | "plus_minus" | "sog" | "ixg" | "hdc" | "oi_xgf_pct" | "hits" | "blocks" | "toi_sec";

interface MatchCenterProps {
  season: string;
  game: RecentGame;
  exportCard: ReactNode;
  onOpenPlayer?: (nhlId: number) => void;
}


function triggerPostgameExport(summary: MatchSummaryPayload): void {
  const away = summary.away_team.toUpperCase();
  const home = summary.home_team.toUpperCase();
  const teamMeta = NHL_TEAM_META as unknown as Record<string, { name?: string; fullName?: string }>;
  const teamLabel = (abbr: string) => teamMeta?.[abbr]?.fullName ?? teamMeta?.[abbr]?.name ?? abbr;

  const stA = summary.team_stats?.[away] ?? summary.team_stats?.away;
  const stH = summary.team_stats?.[home] ?? summary.team_stats?.home;
  const xgA = summary.tactical_xg?.[away] ?? summary.tactical_xg?.away;
  const xgH = summary.tactical_xg?.[home] ?? summary.tactical_xg?.home;

  const toPct = (v: number | undefined, fb = 50) => {
    if (v == null || Number.isNaN(v)) return fb;
    return v <= 1.01 ? v * 100 : v;
  };
  const toDec = (v: number | undefined, fb = 0) => {
    if (v == null || Number.isNaN(v)) return fb;
    return v > 1.5 ? v / 100 : v;
  };

  const awayXg = xgA?.xg ?? summary.deserve_to_win?.expected_away_goals ?? 0;
  const homeXg = xgH?.xg ?? summary.deserve_to_win?.expected_home_goals ?? 0;

  const periods = (summary.linescore ?? []).map((per) => ({
    label: per.label,
    leftVal: per.away_goals,
    rightVal: per.home_goals,
  }));
  if (!periods.some((per) => per.label.toUpperCase() === "TOT")) {
    periods.push({ label: "TOT", leftVal: summary.away_score, rightVal: summary.home_score });
  }

  const slotSumA = (xgA?.slot ?? 0) + (xgA?.rush ?? 0) + (xgA?.rebound ?? 0);
  const slotSumH = (xgH?.slot ?? 0) + (xgH?.rush ?? 0) + (xgH?.rebound ?? 0);
  const ppNumA = stA?.pp_pct ? stA.pp_pct : 1;
  const ppNumH = stH?.pp_pct ? stH.pp_pct : 1;
  const foA = toPct(stA?.fo_pct, 50);
  const foH = toPct(stH?.fo_pct, 50);

  const metrics = [
    {
      label: "Expected Goals (xG)",
      leftDisplay: awayXg.toFixed(2),
      rightDisplay: homeXg.toFixed(2),
      leftNum: awayXg,
      rightNum: homeXg,
    },
    {
      label: "5v5 Expected Goals",
      leftDisplay: (xgA?.xg_5v5 ?? 0).toFixed(2),
      rightDisplay: (xgH?.xg_5v5 ?? 0).toFixed(2),
      leftNum: xgA?.xg_5v5 ?? 0,
      rightNum: xgH?.xg_5v5 ?? 0,
    },
    {
      label: "High-Danger Chances (HDC)",
      leftDisplay: String(xgA?.hd ?? 0),
      rightDisplay: String(xgH?.hd ?? 0),
      leftNum: xgA?.hd ?? 0,
      rightNum: xgH?.hd ?? 0,
    },
    {
      label: "Shots on Goal (SOG)",
      leftDisplay: String(stA?.sog ?? 0),
      rightDisplay: String(stH?.sog ?? 0),
      leftNum: stA?.sog ?? 0,
      rightNum: stH?.sog ?? 0,
    },
    {
      label: "Slot / Rush / Rebound",
      leftDisplay: `${xgA?.slot ?? 0}/${xgA?.rush ?? 0}/${xgA?.rebound ?? 0}`,
      rightDisplay: `${xgH?.slot ?? 0}/${xgH?.rush ?? 0}/${xgH?.rebound ?? 0}`,
      leftNum: slotSumA,
      rightNum: slotSumH,
    },
    {
      label: "Faceoff % (FO%)",
      leftDisplay: `${foA.toFixed(1)}%`,
      rightDisplay: `${foH.toFixed(1)}%`,
      leftNum: foA,
      rightNum: foH,
    },
    {
      label: "Power Play (PP)",
      leftDisplay: stA?.pp_str ?? "0/0",
      rightDisplay: stH?.pp_str ?? "0/0",
      leftNum: ppNumA,
      rightNum: ppNumH,
    },
    {
      label: "Hits",
      leftDisplay: String(stA?.hits ?? 0),
      rightDisplay: String(stH?.hits ?? 0),
      leftNum: stA?.hits ?? 0,
      rightNum: stH?.hits ?? 0,
    },
    {
      label: "Blocked Shots (BLK)",
      leftDisplay: String(stA?.blocks ?? 0),
      rightDisplay: String(stH?.blocks ?? 0),
      leftNum: stA?.blocks ?? 0,
      rightNum: stH?.blocks ?? 0,
    },
  ];

  // Un gardien principal par equipe (away en haut, home en bas)
  const pickGoalie = (teamCode: string) =>
    [...(summary.goalies ?? [])]
      .filter((g) => g.team.toUpperCase() === teamCode)
      .sort((a, b) => Number(b.starter) - Number(a.starter) || (b.toi_sec ?? 0) - (a.toi_sec ?? 0))[0];

  const pickedGoalies = [pickGoalie(away), pickGoalie(home)].filter((g): g is GoalieRow => Boolean(g));
  const goalies = (pickedGoalies.length ? pickedGoalies : (summary.goalies ?? []).slice(0, 2)).map((g) => ({
    name: cleanLocName(g.name),
    team: g.team.toUpperCase(),
    saves: g.sv,
    shots: g.sa,
    svPct: toDec(g.sv_pct, 0),
    xSvPct: g.xsv_pct != null ? toDec(g.xsv_pct, 0) : undefined,
    gsax: g.gsax ?? 0,
    toi: g.toi,
  }));

  const stars = (summary.three_stars ?? []).slice(0, 3).map((s, idx) => ({
    rank: s.star ?? idx + 1,
    name: cleanLocName(s.name),
    team: s.team.toUpperCase(),
    sweater: s.sweater,
    line: s.stat_line ?? "",
  }));

  const pType = (summary.period_type ?? "REG").toUpperCase();
  const statusLabel = pType === "REG" || !pType ? "FINAL" : `FINAL (${pType})`;
  const venue = [summary.meta?.venue, summary.meta?.venue_city].filter(Boolean).join(" \u00b7 ");
  const hasBos = away === "BOS" || home === "BOS";

  void exportPostgameBroadcastPng({
    gameDate: summary.game_date,
    statusLabel,
    venue: venue || undefined,
    leftTeam: {
      abbrev: away,
      name: teamLabel(away),
      score: summary.away_score,
      xg: awayXg,
      sog: stA?.sog ?? 0,
      isBos: away === "BOS" || !hasBos,
    },
    rightTeam: {
      abbrev: home,
      name: teamLabel(home),
      score: summary.home_score,
      xg: homeXg,
      sog: stH?.sog ?? 0,
      isBos: home === "BOS",
    },
    periods,
    dtwLeftPct: toPct(summary.deserve_to_win?.away_win_pct, 50),
    dtwRightPct: toPct(summary.deserve_to_win?.home_win_pct, 50),
    dtwTag: summary.deserve_to_win?.verdict,
    xg5v5Left: xgA?.xg_5v5,
    xg5v5Right: xgH?.xg_5v5,
    metrics,
    goalies,
    stars,
  });
}

const fmtShotType = (raw: string) =>
  raw ? raw.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join("-") : "";

const DARK_UI_TEAM_COLOR: Record<string, string> = {
  BOS: "#FFB81C",
  PIT: "#FCB514",
  LAK: "#A2AAAD",
  CBJ: "#38BDF8",
  TOR: "#3B82F6",
  TBL: "#3B82F6",
  BUF: "#FFB81C",
  NYR: "#3B82F6",
  VAN: "#38BDF8",
  WPG: "#60A5FA",
  STL: "#3B82F6",
  UTA: "#69B3E7",
};
function darkAccent(team: string, raw: string): string {
  if (DARK_UI_TEAM_COLOR[team]) return DARK_UI_TEAM_COLOR[team];
  const m = raw.match(/^#([0-9a-f]{6})$/i);
  if (m) {
    const n = parseInt(m[1], 16);
    const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    if (0.299 * r + 0.587 * g + 0.114 * b < 72) return "#60A5FA";
  }
  return raw;
}

function MirrorBar({
  label, awayVal, homeVal, awayDisp, homeDisp, awayCol, homeCol,
}: {
  label: string; awayVal: number; homeVal: number;
  awayDisp: string; homeDisp: string; awayCol: string; homeCol: string;
}) {
  const tot = Math.max(0.001, awayVal + homeVal);
  const aPct = Math.round((100 * awayVal) / tot);
  const hPct = 100 - aPct;
  return (
    <div className="mc-mirror-row">
      <div className="mc-mirror-vals">
        <strong style={{ color: awayVal >= homeVal ? "#fff" : "#C4C4C4" }}>{awayDisp}</strong>
        <span className="lbl">{label}</span>
        <strong className="r" style={{ color: homeVal >= awayVal ? "#fff" : "#C4C4C4" }}>{homeDisp}</strong>
      </div>
      <div className="mc-mirror-track">
        <div style={{ width: `${aPct}%`, background: awayCol, borderRadius: "99px 0 0 99px" }} />
        <div style={{ width: `${hPct}%`, background: homeCol, borderRadius: "0 99px 99px 0" }} />
      </div>
    </div>
  );
}

export function MatchCenter({ season, game, exportCard, onOpenPlayer }: MatchCenterProps) {
  const [tab, setTab] = useState<MainTab>("center");
  const [lsMetric, setLsMetric] = useState<LsMetric>("goals");
  const [summary, setSummary] = useState<MatchSummaryPayload | null>(null);
  const [loading, setLoading] = useState(false);

  const [teamFilter, setTeamFilter] = useState<string>("ALL");
  const [posFilter, setPosFilter] = useState<"ALL" | "F" | "D">("ALL");
  const [playerQuery, setPlayerQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("game_score");
  const [sortDesc, setSortDesc] = useState(true);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setSummary(null);
    setTeamFilter(game.away_team === "BOS" || game.home_team === "BOS" ? "BOS" : "ALL");
    fetch(`/data/game_summaries/${season}/${game.game_id}.json?v=5`, { cache: "no-store" })
      .then((r) => (r.ok ? (r.json() as Promise<MatchSummaryPayload>) : null))
      .then((payload) => { if (alive) { setSummary(payload); setLoading(false); } })
      .catch(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [season, game.game_id, game.away_team, game.home_team]);

  const awayColRaw = darkAccent(game.away_team, getTeamColor(game.away_team));
  const homeColRaw = darkAccent(game.home_team, getTeamColor(game.home_team));
  const awayCol = awayColRaw === homeColRaw ? "#D4D4D4" : awayColRaw;
  const homeCol = homeColRaw;
  const awayName = NHL_TEAM_META[game.away_team]?.name ?? game.away_team;
  const homeName = NHL_TEAM_META[game.home_team]?.name ?? game.home_team;

  const goalsByPeriod = useMemo(() => {
    const map = new Map<string, GoalEvent[]>();
    for (const sc of summary?.scoring_summary ?? []) {
      const k = sc.label === "P1" ? "1st Period" : sc.label === "P2" ? "2nd Period" : sc.label === "P3" ? "3rd Period" : sc.label === "OT" ? "Overtime" : sc.label;
      const list = map.get(k) ?? [];
      list.push(sc);
      map.set(k, list);
    }
    return Array.from(map.entries());
  }, [summary]);

  const sortedSkaters = useMemo(() => {
    const q = playerQuery.trim().toLowerCase();
    const list = (summary?.skaters ?? []).filter((s) => {
      if (teamFilter !== "ALL" && s.team !== teamFilter) return false;
      if (posFilter !== "ALL" && s.group !== posFilter) return false;
      if (q && !s.name.toLowerCase().includes(q) && !s.sweater.includes(q)) return false;
      return true;
    });
    return [...list].sort((a, b) => {
      const va = a[sortKey] ?? -999;
      const vb = b[sortKey] ?? -999;
      return sortDesc ? Number(vb) - Number(va) : Number(va) - Number(vb);
    });
  }, [summary, teamFilter, posFilter, playerQuery, sortKey, sortDesc]);

  const filteredGoalies = useMemo(
    () => (summary?.goalies ?? []).filter((g) => teamFilter === "ALL" || g.team === teamFilter),
    [summary, teamFilter]
  );

  const toggleSort = (k: SortKey) => {
    if (sortKey === k) setSortDesc((d) => !d);
    else { setSortKey(k); setSortDesc(true); }
  };

  const meta = summary?.meta ?? {
    venue: "", venue_city: "", away_record: "", home_record: "",
    referees: [] as string[], linesmen: [] as string[], away_coach: "", home_coach: "",
    away_scratches: [] as string[], home_scratches: [] as string[], enriched_nhl_api: false,
  };
  const dtw = summary?.deserve_to_win ?? {
    away_win_pct: 50, home_win_pct: 50, expected_away_goals: game.away_xg, expected_home_goals: game.home_xg,
    verdict: "Coin Flip", tone: "balanced" as const, sims: 4000,
  };
  const stars = summary?.three_stars ?? [];
  const shootout = summary?.shootout ?? [];
  const awayTs = summary?.team_stats?.[game.away_team];
  const homeTs = summary?.team_stats?.[game.home_team];
  const awayTac = summary?.tactical_xg?.[game.away_team];
  const homeTac = summary?.tactical_xg?.[game.home_team];

  const lsVal = (ls: LinescorePeriod, side: "away" | "home") => {
    if (lsMetric === "goals") return side === "away" ? ls.away_goals : ls.home_goals;
    if (lsMetric === "sog") return side === "away" ? ls.away_sog : ls.home_sog;
    if (lsMetric === "xg") return Number((side === "away" ? ls.away_xg : ls.home_xg) ?? 0).toFixed(2);
    return Number((side === "away" ? ls.away_hdc : ls.home_hdc) ?? 0);
  };
  const lsTot = (side: "away" | "home") => {
    const arr = summary?.linescore ?? [];
    if (lsMetric === "goals") return side === "away" ? game.away_score : game.home_score;
    if (lsMetric === "sog") return arr.reduce((a, b) => a + (side === "away" ? b.away_sog : b.home_sog), 0);
    if (lsMetric === "xg") return arr.reduce((a, b) => a + Number((side === "away" ? b.away_xg : b.home_xg) ?? 0), 0).toFixed(2);
    return arr.reduce((a, b) => a + Number((side === "away" ? b.away_hdc : b.home_hdc) ?? 0), 0);
  };

  return (
    <div className="mc-shell">
      <div className="mc-tabs-bar">
        <div className="mc-tabs">
          <button type="button" className={`mc-tab ${tab === "center" ? "active" : ""}`} onClick={() => setTab("center")}>
            <Flame size={14} /> 01 · Match Center &amp; Scoring
          </button>
          <button type="button" className={`mc-tab ${tab === "boxscore" ? "active" : ""}`} onClick={() => setTab("boxscore")}>
            <Users size={14} /> 02 · Event Summary (Boxscore)
          </button>
          <button type="button" className={`mc-tab ${tab === "export" ? "active" : ""}`} onClick={() => setTab("export")}>
            <BarChart3 size={14} /> 03 · Shot Map &amp; xG Flow (Export)
          </button>
          {summary && (
            <button
              type="button"
              className="mc-tab"
              style={{
                background: "rgba(255, 184, 28, 0.14)",
                borderColor: "#FFB81C",
                color: "#FFB81C",
                fontWeight: 700,
              }}
              onClick={() => triggerPostgameExport(summary)}
              title="Download 1920x1080 Postgame Broadcast PNG for X (@florianazcon)"
            >
              Export PNG (X)
            </button>
          )}
        </div>

        <div className="mc-ext-links">
          {meta.enriched_nhl_api && <span className="mc-api-badge">● NHL API + xG V3.2</span>}
          {summary?.official_reports && (
            <>
              <a href={summary.official_reports.game_summary_url} target="_blank" rel="noreferrer">
                NHL Game Summary <ExternalLink size={12} />
              </a>
              <a href={summary.official_reports.event_summary_url} target="_blank" rel="noreferrer">
                NHL Event Summary <ExternalLink size={12} />
              </a>
            </>
          )}
        </div>
      </div>

      {tab === "export" ? (
        exportCard
      ) : loading ? (
        <div className="mc-subpanel" style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "#C4C4C4" }}>
          Loading Match Center ({game.away_team} @ {game.home_team})...
        </div>
      ) : !summary ? (
        <div className="mc-subpanel" style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "#F26464" }}>
          Boxscore unavailable for game #{game.game_id}. Switch to 03 · Shot Map &amp; xG Flow to inspect shot data.
        </div>
      ) : (
        <>
          <section className="mc-hero">
            <div className="mc-hero-top">
              <div className="mc-team-side">
                <img src={getTeamLogoUrl(game.away_team, "dark")} alt={game.away_team} className="mc-team-logo" />
                <div>
                  <div className="mc-team-name">{awayName}</div>
                  <div className="mc-team-sub">
                    {meta.away_record ? `${meta.away_record} · ` : ""}
                    {game.away_xg.toFixed(2)} xG · {awayTs?.sog ?? game.away_sog} SOG
                  </div>
                </div>
              </div>

              <div className="mc-score-center">
                <div className="mc-score-nums">
                  <span className={game.away_score < game.home_score ? "dim" : ""}>{game.away_score}</span>
                  <span className="mc-score-dash">–</span>
                  <span className={game.home_score < game.away_score ? "dim" : ""}>{game.home_score}</span>
                </div>
                <span className="mc-final-pill">FINAL{game.period_type !== "REG" ? ` / ${game.period_type}` : ""} · {game.game_date}</span>
                {meta.venue && (
                  <span className="mc-venue">{meta.venue}{meta.venue_city ? ` · ${meta.venue_city}` : ""}</span>
                )}
              </div>

              <div className="mc-team-side home">
                <div>
                  <div className="mc-team-name">{homeName}</div>
                  <div className="mc-team-sub">
                    {meta.home_record ? `${meta.home_record} · ` : ""}
                    {game.home_xg.toFixed(2)} xG · {homeTs?.sog ?? game.home_sog} SOG
                  </div>
                </div>
                <img src={getTeamLogoUrl(game.home_team, "dark")} alt={game.home_team} className="mc-team-logo" />
              </div>
            </div>

            <div className="mc-hero-bottom">
              <div className="mc-subpanel">
                <div className="mc-subhead">
                  <span className="mc-subhead-lbl">Linescore by Period</span>
                  <div className="mc-mini-pills">
                    {([["goals", "Goals"], ["sog", "SOG"], ["xg", "xG"], ["hdc", "HDC"]] as [LsMetric, string][]).map(([k, lbl]) => (
                      <button key={k} type="button" className={`mc-mini-pill ${lsMetric === k ? "active" : ""}`} onClick={() => setLsMetric(k)}>{lbl}</button>
                    ))}
                  </div>
                </div>
                <table className="mc-ls-table">
                  <thead>
                    <tr>
                      <th>Team</th>
                      {summary.linescore.map((ls) => <th key={ls.period}>{ls.label}</th>)}
                      <th>TOT</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td><img src={getTeamLogoUrl(game.away_team, "dark")} alt="" className="mc-ls-logo" /> {game.away_team}</td>
                      {summary.linescore.map((ls) => <td key={ls.period}>{lsVal(ls, "away")}</td>)}
                      <td className="tot">{lsTot("away")}</td>
                    </tr>
                    <tr>
                      <td><img src={getTeamLogoUrl(game.home_team, "dark")} alt="" className="mc-ls-logo" /> {game.home_team}</td>
                      {summary.linescore.map((ls) => <td key={ls.period}>{lsVal(ls, "home")}</td>)}
                      <td className="tot">{lsTot("home")}</td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="mc-subpanel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
                <div className="mc-subhead">
                  <span className="mc-subhead-lbl">Deserve-to-Win O'Meter ({dtw.sims.toLocaleString("en-US")} xG sims)</span>
                  <span className={`mc-verdict ${dtw.tone}`}>{dtw.verdict}</span>
                </div>
                <div>
                  <div className="mc-dtw-top">
                    <span className="mc-dtw-pct" style={{ color: awayCol }}>{game.away_team} {dtw.away_win_pct.toFixed(1)}%</span>
                    <span className="mc-dtw-pct" style={{ color: homeCol }}>{dtw.home_win_pct.toFixed(1)}% {game.home_team}</span>
                  </div>
                  <div className="mc-dtw-bar">
                    <div style={{ width: `${dtw.away_win_pct}%`, background: awayCol }} />
                    <div style={{ width: `${dtw.home_win_pct}%`, background: homeCol }} />
                  </div>
                </div>
                <div className="mc-dtw-meta">
                  <span>Expected Score: <strong>{dtw.expected_away_goals.toFixed(2)} – {dtw.expected_home_goals.toFixed(2)}</strong></span>
                  <span>5v5 xG: <strong>{game.away_xg_5v5.toFixed(2)} – {game.home_xg_5v5.toFixed(2)}</strong></span>
                </div>
              </div>
            </div>
          </section>

          {tab === "center" && stars.length > 0 && (
            <section className="mc-stars-grid">
              {stars.map((st) => (
                <div
                  key={st.star}
                  className="mc-star-card"
                  onClick={() => st.player_id && onOpenPlayer?.(st.player_id)}
                  title={st.player_id ? "Open Scouting 32 profile" : undefined}
                >
                  <div className="mc-star-rank">
                    <Star size={14} fill="#ffb81c" color="#ffb81c" style={{ display: "block", margin: "0 auto 2px" }} />
                    {st.star}
                  </div>
                  {st.headshot && <img src={st.headshot} alt={st.name} className="mc-avatar" />}
                  <div style={{ minWidth: 0 }}>
                    <div className="mc-star-name">{st.name} <span style={{ color: "#C4C4C4", fontWeight: 500, fontSize: 11 }}>#{st.sweater} · {st.team}</span></div>
                    <div className="mc-star-meta">{st.pos} · {st.stat_line || "Three Stars"}</div>
                  </div>
                </div>
              ))}
            </section>
          )}

          {tab === "center" && (
            <div className="mc-grid-2">
              <div className="mc-card">
                <div className="mc-card-head">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}><Target size={14} color="#ffb81c" /> SCORING SUMMARY ({summary.scoring_summary.length} goals)</span>
                  <span style={{ color: "#A8A8A8", fontWeight: 500 }}>Click scorer &rarr; Player Hub</span>
                </div>
                <div className="mc-card-body">
                  {goalsByPeriod.length === 0 ? (
                    <div style={{ color: "#A8A8A8", fontSize: 12 }}>No goals scored in regulation or overtime.</div>
                  ) : goalsByPeriod.map(([pTitle, goals]) => (
                    <div key={pTitle} style={{ display: "flex", flexDirection: "column", gap: 7 }}>
                      <div className="mc-per-hdr">{pTitle}</div>
                      {goals.map((sc, idx) => {
                        const col = sc.team === game.home_team ? homeCol : awayCol;
                        const isPp = sc.strength.startsWith("PP");
                        const isSh = sc.strength.startsWith("SH");
                        return (
                          <div key={idx} className="mc-goal-row" style={{ borderLeftColor: col }}>
                            <div className="mc-goal-time">
                              <div>{sc.clock}</div>
                              <div style={{ fontSize: 10, color: "#A8A8A8", display: "flex", alignItems: "center", gap: 4, marginTop: 2 }}>
                                <img src={getTeamLogoUrl(sc.team, "dark")} alt="" style={{ width: 14, height: 14 }} /> {sc.team}
                              </div>
                            </div>

                            {sc.headshot ? (
                              <img src={sc.headshot} alt={sc.scorer} className="mc-avatar" />
                            ) : (
                              <img src={getTeamLogoUrl(sc.team, "dark")} alt={sc.team} className="mc-avatar" style={{ padding: 5 }} />
                            )}

                            <div className="mc-goal-main">
                              <div className="mc-goal-top">
                                <span
                                  className="mc-goal-scorer"
                                  onClick={() => sc.scorer_id && onOpenPlayer?.(sc.scorer_id)}
                                >
                                  {sc.scorer}
                                </span>
                                {sc.goals_to_date != null && <span className="mc-goal-cnt">({sc.goals_to_date})</span>}
                                <span className={`mc-tag ${isPp ? "pp" : isSh ? "sh" : ""}`}>{sc.strength}</span>
                                {sc.is_gwg && <span className="mc-tag gwg">GWG</span>}
                              </div>
                              <div className="mc-goal-assists">
                                {(sc.assists ?? []).length > 0
                                  ? `Assists: ${(sc.assists ?? []).map((a) => `${a.name}${a.to_date != null ? ` (${a.to_date})` : ""}`).join(", ")}`
                                  : "Unassisted"}
                              </div>
                              <div className="mc-goal-tags">
                                {sc.shot_type && <span className="mc-tag">{fmtShotType(sc.shot_type)}{sc.distance ? ` · ${sc.distance} ft` : ""}</span>}
                                {(sc.tags ?? []).map((tg) => <span key={tg} className="mc-tag tac">{tg}</span>)}
                              </div>
                            </div>

                            <div className="mc-goal-right">
                              <span className="mc-goal-score">{game.away_team} {sc.away_score} – {sc.home_score} {game.home_team}</span>
                              <span className="mc-goal-xg">{sc.xg.toFixed(2)} xG</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ))}

                  {shootout.length > 0 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 4 }}>
                      <div className="mc-per-hdr">Shootout</div>
                      {shootout.map((so) => (
                        <div key={so.sequence} className="mc-pen-row">
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                            <strong style={{ fontFamily: "var(--font-mono)", color: "#A8A8A8" }}>#{so.sequence}</strong>
                            <img src={getTeamLogoUrl(so.team, "dark")} alt="" style={{ width: 16, height: 16 }} />
                            <strong>{cleanLocName(so.player)}</strong>
                            <span style={{ color: "#A8A8A8", fontSize: 11 }}>{fmtShotType(so.shot_type)}</span>
                          </span>
                          <span className={`mc-tag ${so.result === "goal" ? "gwg" : ""}`}>
                            {so.result === "goal" ? (so.game_winner ? "DECIDING GOAL" : "GOAL") : "SAVE / MISS"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <div className="mc-card">
                  <div className="mc-card-head">
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}><Award size={14} color="#ffb81c" /> GAME SUMMARY &amp; xG TACTICAL PROFILE</span>
                    <span style={{ fontFamily: "var(--font-mono)", fontSize: 10.5 }}>
                      <span style={{ color: awayCol }}>{game.away_team}</span> vs <span style={{ color: homeCol }}>{game.home_team}</span>
                    </span>
                  </div>
                  <div className="mc-card-body">
                    <MirrorBar label="Expected Goals (xG)" awayVal={game.away_xg} homeVal={game.home_xg} awayDisp={game.away_xg.toFixed(2)} homeDisp={game.home_xg.toFixed(2)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="5v5 Expected Goals" awayVal={game.away_xg_5v5} homeVal={game.home_xg_5v5} awayDisp={game.away_xg_5v5.toFixed(2)} homeDisp={game.home_xg_5v5.toFixed(2)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="High-Danger Chances (HDC)" awayVal={awayTac?.hd ?? 0} homeVal={homeTac?.hd ?? 0} awayDisp={String(awayTac?.hd ?? 0)} homeDisp={String(homeTac?.hd ?? 0)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Shots on Goal (SOG)" awayVal={awayTs?.sog ?? game.away_sog} homeVal={homeTs?.sog ?? game.home_sog} awayDisp={String(awayTs?.sog ?? game.away_sog)} homeDisp={String(homeTs?.sog ?? game.home_sog)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Slot / Rush / Rebounds" awayVal={(awayTac?.slot ?? 0) + (awayTac?.rush ?? 0)} homeVal={(homeTac?.slot ?? 0) + (homeTac?.rush ?? 0)} awayDisp={`${awayTac?.slot ?? 0}/${awayTac?.rush ?? 0}/${awayTac?.rebound ?? 0}`} homeDisp={`${homeTac?.slot ?? 0}/${homeTac?.rush ?? 0}/${homeTac?.rebound ?? 0}`} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Royal Road Passes" awayVal={awayTac?.royal_road ?? 0} homeVal={homeTac?.royal_road ?? 0} awayDisp={String(awayTac?.royal_road ?? 0)} homeDisp={String(homeTac?.royal_road ?? 0)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Faceoff % (FO%)" awayVal={awayTs?.fo_pct ?? 50} homeVal={homeTs?.fo_pct ?? 50} awayDisp={`${(awayTs?.fo_pct ?? 50).toFixed(1)}%`} homeDisp={`${(homeTs?.fo_pct ?? 50).toFixed(1)}%`} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Power Play (PP)" awayVal={awayTs?.pp_pct ?? 0} homeVal={homeTs?.pp_pct ?? 0} awayDisp={awayTs?.pp_str ?? "0/0"} homeDisp={homeTs?.pp_str ?? "0/0"} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Hits" awayVal={awayTs?.hits ?? 0} homeVal={homeTs?.hits ?? 0} awayDisp={String(awayTs?.hits ?? 0)} homeDisp={String(homeTs?.hits ?? 0)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Blocked Shots (BLK)" awayVal={awayTs?.blocks ?? 0} homeVal={homeTs?.blocks ?? 0} awayDisp={String(awayTs?.blocks ?? 0)} homeDisp={String(homeTs?.blocks ?? 0)} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Takeaways / Giveaways" awayVal={awayTs?.takeaways ?? 0} homeVal={homeTs?.takeaways ?? 0} awayDisp={`${awayTs?.takeaways ?? 0}/${awayTs?.giveaways ?? 0}`} homeDisp={`${homeTs?.takeaways ?? 0}/${homeTs?.giveaways ?? 0}`} awayCol={awayCol} homeCol={homeCol} />
                    <MirrorBar label="Penalty Minutes (PIM)" awayVal={awayTs?.pim ?? 0} homeVal={homeTs?.pim ?? 0} awayDisp={`${awayTs?.pim ?? 0}m`} homeDisp={`${homeTs?.pim ?? 0}m`} awayCol={awayCol} homeCol={homeCol} />
                  </div>
                </div>

                {summary.goalies.length > 0 && (
                  <div className="mc-card">
                    <div className="mc-card-head">
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}><Shield size={14} color="#B87D56" /> GOALIE DUEL (GSAx &amp; SPLITS)</span>
                    </div>
                    <div className="mc-card-body">
                      {summary.goalies.map((g) => (
                        <div key={g.player_id} className="mc-goalie-card">
                          <div className="mc-goalie-id">
                            {g.headshot && <img src={g.headshot} alt={g.name} className="mc-avatar-sm" />}
                            <div>
                              <button type="button" className="mc-player-btn" onClick={() => onOpenPlayer?.(g.player_id)}>
                                {g.name}
                              </button>
                              <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "#A8A8A8" }}>
                                {g.team} · {g.toi}{g.decision ? ` · ${g.decision}` : ""} · EV {g.ev_sa} · PP {g.pp_sa}
                              </div>
                            </div>
                          </div>
                          <div className="mc-goalie-metrics">
                            <div><span className="k">SAVES</span><span className="v">{g.sv}/{g.sa}</span></div>
                            <div><span className="k">SV% (xSV%)</span><span className="v">{g.sv_pct.toFixed(3)} <span style={{ color: "#A8A8A8", fontWeight: 400 }}>({g.xsv_pct.toFixed(3)})</span></span></div>
                            <div><span className="k">GSAx</span><span className="v" style={{ color: g.gsax >= 0 ? "#4ADE80" : "#F26464" }}>{g.gsax >= 0 ? "+" : ""}{g.gsax.toFixed(2)}</span></div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="mc-card">
                  <div className="mc-card-head">
                    <span>PENALTY LOG ({summary.penalties.length})</span>
                  </div>
                  <div className="mc-card-body" style={{ maxHeight: 240, overflowY: "auto" }}>
                    {summary.penalties.length === 0 ? (
                      <div style={{ color: "#A8A8A8", fontSize: 12 }}>No penalties recorded.</div>
                    ) : summary.penalties.map((p, i) => (
                      <div key={i} className="mc-pen-row">
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 7, minWidth: 0 }}>
                          <span style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "#ffb81c", fontWeight: 700 }}>{p.label} {p.clock}</span>
                          <img src={getTeamLogoUrl(p.team, "dark")} alt="" style={{ width: 15, height: 15 }} />
                          <strong>{cleanLocName(p.player)}</strong>
                          <span style={{ color: "#C4C4C4" }}>{p.infraction}</span>
                          {p.drawn_by && <span style={{ color: "#A4A4A4", fontSize: 10.5 }}>(drawn by {cleanLocName(p.drawn_by)})</span>}
                        </span>
                        <span className="mc-tag">{p.minutes}m</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {tab === "boxscore" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div className="mc-card">
                <div className="mc-card-head">
                  <span>EVENT SUMMARY ? SKATERS ({sortedSkaters.length})</span>
                  <span style={{ color: "#A8A8A8", fontWeight: 500 }}>Click column to sort · Click player → Scouting 32</span>
                </div>
                <div className="mc-card-body">
                  <div className="mc-box-controls">
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {["ALL", game.away_team, game.home_team].map((t) => (
                        <button key={t} type="button" className={`mc-mini-pill ${teamFilter === t ? "active" : ""}`} onClick={() => setTeamFilter(t)}>
                          {t === "ALL" ? "Both Teams" : t}
                        </button>
                      ))}
                      <span style={{ width: 8 }} />
                      {([["ALL", "All"], ["F", "Forwards"], ["D", "Defensemen"]] as ["ALL" | "F" | "D", string][]).map(([p, lbl]) => (
                        <button key={p} type="button" className={`mc-mini-pill ${posFilter === p ? "active" : ""}`} onClick={() => setPosFilter(p)}>{lbl}</button>
                      ))}
                    </div>
                    <input
                      className="bp-search"
                      type="text"
                      placeholder="Search player or #..."
                      value={playerQuery}
                      onChange={(e) => setPlayerQuery(e.target.value)}
                    />
                  </div>

                  <div style={{ overflowX: "auto", maxHeight: 460, overflowY: "auto" }}>
                    <table className="mc-box-table">
                      <thead>
                        <tr>
                          <th style={{ textAlign: "left" }}>Player</th>
                          <th>Tm</th><th>Pos</th>
                          {([
                            ["game_score", "GSc"], ["g", "G"], ["a", "A"], ["pts", "PTS"], ["plus_minus", "+/-"],
                            ["sog", "SOG"], ["ixg", "ixG"], ["hdc", "HDC"], ["oi_xgf_pct", "5v5 xGF%"],
                            ["hits", "HIT"], ["blocks", "BLK"], ["toi_sec", "TOI"],
                          ] as [SortKey, string][]).map(([k, lbl]) => (
                            <th key={k} className={sortKey === k ? "sorted" : ""} onClick={() => toggleSort(k)}>
                              {lbl}{sortKey === k ? (sortDesc ? " ▼" : " ▲") : ""}
                            </th>
                          ))}
                          <th>FO%</th><th>TK/GV</th><th>PIM</th>
                        </tr>
                      </thead>
                      <tbody>
                        {sortedSkaters.map((s) => {
                          const gscVal = Number(s.game_score ?? 0);
                          const gscCls = gscVal >= 1.5 ? "hi" : gscVal < 0 ? "lo" : "mid";
                          return (
                            <tr key={s.player_id}>
                              <td className="left">
                                <button type="button" className="mc-player-btn" onClick={() => onOpenPlayer?.(s.player_id)}>
                                  {s.headshot && <img src={s.headshot} alt="" className="mc-avatar-sm" />}
                                  <span><span style={{ color: "#A8A8A8", fontFamily: "var(--font-mono)", fontSize: 10.5 }}>#{s.sweater}</span> {s.name}</span>
                                </button>
                              </td>
                              <td><img src={getTeamLogoUrl(s.team, "dark")} alt={s.team} style={{ width: 16, height: 16, verticalAlign: "middle" }} /></td>
                              <td style={{ color: "#A8A8A8" }}>{s.pos}</td>
                              <td><span className={`mc-gsc ${gscCls}`}>{gscVal >= 0 ? "+" : ""}{gscVal.toFixed(2)}</span></td>
                              <td style={{ fontWeight: s.g > 0 ? 800 : 400, color: s.g > 0 ? "#ffb81c" : undefined }}>{s.g}</td>
                              <td>{s.a}</td>
                              <td style={{ fontWeight: 800, color: s.pts > 0 ? "#fff" : "#A4A4A4" }}>{s.pts}</td>
                              <td style={{ color: s.plus_minus > 0 ? "#4ADE80" : s.plus_minus < 0 ? "#F26464" : "#C4C4C4" }}>
                                {s.plus_minus > 0 ? `+${s.plus_minus}` : s.plus_minus}
                              </td>
                              <td>{s.sog}</td>
                              <td style={{ color: "#4ADE80" }}>{s.ixg.toFixed(2)}</td>
                              <td>{s.hdc}</td>
                              <td style={{ color: s.oi_xgf_pct == null ? "#A4A4A4" : s.oi_xgf_pct >= 50 ? "#4ADE80" : "#F26464", fontWeight: 700 }}>
                                {s.oi_xgf_pct != null ? `${s.oi_xgf_pct.toFixed(0)}%` : "—"}
                              </td>
                              <td>{s.hits}</td>
                              <td>{s.blocks}</td>
                              <td>{s.toi}</td>
                              <td style={{ color: "#C4C4C4" }}>{s.fo_pct != null ? `${s.fo_pct.toFixed(0)}%` : "—"}</td>
                              <td style={{ color: "#C4C4C4" }}>{s.takeaways}/{s.giveaways}</td>
                              <td style={{ color: s.pim > 0 ? "#F26464" : "#A4A4A4" }}>{s.pim}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {filteredGoalies.length > 0 && (
                <div className="mc-card">
                  <div className="mc-card-head"><span>EVENT SUMMARY ? GOALIES</span></div>
                  <div className="mc-card-body" style={{ overflowX: "auto" }}>
                    <table className="mc-box-table">
                      <thead>
                        <tr>
                          <th style={{ textAlign: "left" }}>Goalie</th>
                          <th>Tm</th><th>Dec</th><th>TOI</th><th>SA</th><th>SV</th><th>GA</th>
                          <th>SV%</th><th>xSV%</th><th>xGA</th><th>GSAx</th><th>HD (GA/SA)</th><th>EV</th><th>PP</th><th>SH</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredGoalies.map((g) => (
                          <tr key={g.player_id}>
                            <td className="left">
                              <button type="button" className="mc-player-btn" onClick={() => onOpenPlayer?.(g.player_id)}>
                                {g.headshot && <img src={g.headshot} alt="" className="mc-avatar-sm" />}
                                <span>#{g.sweater} {g.name}</span>
                              </button>
                            </td>
                            <td>{g.team}</td>
                            <td style={{ color: "#ffb81c", fontWeight: 700 }}>{g.decision || "—"}</td>
                            <td>{g.toi}</td>
                            <td>{g.sa}</td>
                            <td>{g.sv}</td>
                            <td>{g.ga}</td>
                            <td style={{ fontWeight: 800 }}>{g.sv_pct.toFixed(3)}</td>
                            <td style={{ color: "#C4C4C4" }}>{g.xsv_pct.toFixed(3)}</td>
                            <td>{g.xga.toFixed(2)}</td>
                            <td style={{ fontWeight: 800, color: g.gsax >= 0 ? "#4ADE80" : "#F26464" }}>
                              {g.gsax >= 0 ? "+" : ""}{g.gsax.toFixed(2)}
                            </td>
                            <td>{g.hd_ga}/{g.hd_sa}</td>
                            <td style={{ color: "#C4C4C4" }}>{g.ev_sa}</td>
                            <td style={{ color: "#C4C4C4" }}>{g.pp_sa}</td>
                            <td style={{ color: "#C4C4C4" }}>{g.sh_sa}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {(meta.referees.length > 0 || meta.away_coach || meta.away_scratches.length > 0) && (
                <div className="mc-meta-strip">
                  {meta.referees.length > 0 && (
                    <div><strong>REFEREES &amp; LINESMEN</strong>{meta.referees.join(", ")}{meta.linesmen.length ? ` · ${meta.linesmen.join(", ")}` : ""}</div>
                  )}
                  {(meta.away_coach || meta.home_coach) && (
                    <div><strong>HEAD COACHES</strong>{game.away_team}: {meta.away_coach || "—"} · {game.home_team}: {meta.home_coach || "—"}</div>
                  )}
                  {(meta.away_scratches.length > 0 || meta.home_scratches.length > 0) && (
                    <div><strong>SCRATCHES</strong>{game.away_team}: {meta.away_scratches.join(", ") || "—"} | {game.home_team}: {meta.home_scratches.join(", ") || "—"}</div>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
