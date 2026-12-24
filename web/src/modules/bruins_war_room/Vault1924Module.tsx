import { useEffect, useMemo, useState } from "react";
import { FzBadge, FzEmptyState, FzKpiStrip, FzPanel, FzSegmented } from "../../ui/Primitives";
import "./vault-1924.css";

interface TargetInfo {
  name: string;
  rank: number;
  value: number;
  gap: number;
}

interface SkaterRecord {
  player_id: number;
  name: string;
  pos: string;
  active: boolean;
  sweater?: number | null;
  retired_number?: number | null;
  hhof?: boolean;
  headshot?: string | null;
  birth_date?: string | null;
  country?: string | null;
  draft_year?: number | null;
  draft_overall?: number | null;
  gp: number;
  g: number;
  a: number;
  pts: number;
  ppg: number;
  pim: number;
  gwg: number;
  plus_minus: number;
  po_gp: number;
  po_g: number;
  po_a: number;
  po_pts: number;
  rank_pts: number;
  rank_g: number;
  rank_a: number;
  rank_gp: number;
  next_pts_target?: TargetInfo | null;
  next_g_target?: TargetInfo | null;
  next_a_target?: TargetInfo | null;
  next_gp_target?: TargetInfo | null;
}

interface GoalieRecord {
  player_id: number;
  name: string;
  pos: string;
  active: boolean;
  sweater?: number | null;
  hhof?: boolean;
  headshot?: string | null;
  birth_date?: string | null;
  country?: string | null;
  gp: number;
  w: number;
  l: number;
  t: number;
  otl: number;
  so: number;
  gaa: number;
  sv_pct: number;
  po_gp: number;
  po_w: number;
  po_so: number;
  rank_w: number;
  rank_gp: number;
  rank_so: number;
  next_w_target?: TargetInfo | null;
  next_so_target?: TargetInfo | null;
}

interface PlayoffSkater {
  player_id: number;
  name: string;
  pos: string;
  active: boolean;
  retired_number?: number | null;
  gp: number;
  g: number;
  a: number;
  pts: number;
  gwg: number;
  ppg: number;
  rank_po_pts: number;
}

interface ActiveClimbCard {
  player_id: number;
  name: string;
  pos: string;
  sweater?: number | null;
  headshot?: string | null;
  line: string;
  rank_label: string;
  climbs: {
    kind: "legend" | "milestone";
    metric: string;
    current: number;
    target: number;
    gap: number;
    label: string;
    pct: number;
    eta_gp?: number | null;
  }[];
}

interface CupBanner {
  season: string;
  year: number;
  opponent: string;
  series: string;
  captain: string;
  coach: string;
  highlight: string;
}

interface RetiredBanner {
  number: number;
  name: string;
  pos: string;
  years: string;
  retired_date: string;
  hhof: boolean;
  cups: number;
  note: string;
}

interface OtdGame {
  mmdd: string;
  date: string;
  season: string;
  opp: string;
  home: boolean;
  bos_gf: number;
  opp_gf: number;
  res: string;
  ot?: string;
  playoff?: boolean;
  note?: string;
}

interface SingleSeasonEntry {
  rank: number;
  player?: string;
  metric?: string;
  season: string;
  value: string | number;
  note?: string;
  active?: boolean;
}

interface PointShareEntry {
  rank: number;
  player: string;
  value: number;
  era?: string;
  season?: string;
  note?: string;
  active?: boolean;
}

interface SeasonHistoryRow {
  season_id: string;
  season: string;
  gp: number;
  w: number;
  l: number;
  t: number;
  ol: number;
  pts: number;
  pts_pct: number;
  gf: number;
  ga: number;
  diff: number;
  cup: boolean;
  playoff_rounds_won: number;
  srs?: number | null;
  sos?: number | null;
  coach?: string;
  playoffs?: string;
}

interface VaultArtifact {
  season: string;
  updated_utc: string;
  today_mmdd: string;
  today_label: string;
  franchise_totals: {
    founded: number;
    seasons_count: number;
    regular_season: { gp: number; w: number; l: number; t: number; otl: number; pts: number; pts_pct: number; gf: number };
    playoffs: { gp: number; w: number; l: number };
    total_skaters_all_time: number;
    total_goalies_all_time: number;
    cups: number;
    retired_numbers_count: number;
  };
  on_this_day: {
    mmdd: string;
    birthdays: { player_id: number; name: string; pos: string; active: boolean; birth_date: string; mmdd: string; age: number; stat_line: string }[];
    upcoming_birthdays: { player_id: number; name: string; pos: string; active: boolean; birth_date: string; mmdd: string; age: number; stat_line: string }[];
    events: { mmdd: string; year: number; title: string; detail: string }[];
    games?: OtdGame[];
    games_record?: { gp: number; w: number; l: number; t: number; otl: number };
  };
  active_climb: ActiveClimbCard[];
  skater_records: SkaterRecord[];
  goalie_records: GoalieRecord[];
  playoff_skaters: PlayoffSkater[];
  rafters: {
    cups: CupBanner[];
    retired_numbers: RetiredBanner[];
    trophy_room: { trophy: string; category: string; count: number; last_season: string; notables: string }[];
    active_honors: { player: string; pos: string; honors: string[] }[];
  };
  eras: { era: string; title: string; cups: number; pillars: string; summary: string }[];
  captains: { captain: string; span: string; era: string }[];
  hr_sources?: Record<string, string>;
  single_season_records?: Record<string, SingleSeasonEntry[]>;
  point_shares?: Record<string, PointShareEntry[]>;
  season_history?: SeasonHistoryRow[];
}

type VaultTab = "overview" | "records" | "single_season" | "rafters" | "eras";
type RecordSub = "skaters" | "goalies" | "playoffs";
type SingleSub = "skaters" | "goalies" | "team_ps";
type SkaterSort = "pts" | "g" | "a" | "gp" | "ppg" | "po_pts";
type GoalieSort = "w" | "gp" | "so" | "sv_pct" | "gaa";
type SeasonSort = "season_id" | "pts" | "pts_pct" | "w" | "diff";

export function Vault1924Module() {
  const [data, setData] = useState<VaultArtifact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<VaultTab>("overview");
  const [recSub, setRecSub] = useState<RecordSub>("skaters");
  const [singleSub, setSingleSub] = useState<SingleSub>("skaters");
  const [search, setSearch] = useState("");
  const [seasonSearch, setSeasonSearch] = useState("");
  const [cupsOnly, setCupsOnly] = useState(false);
  const [seasonSort, setSeasonSort] = useState<SeasonSort>("season_id");
  const [activeOnly, setActiveOnly] = useState(false);
  const [skSort, setSkSort] = useState<SkaterSort>("pts");
  const [glSort, setGlSort] = useState<GoalieSort>("w");
  const [selectedSkaterId, setSelectedSkaterId] = useState<number | null>(null);
  const [selectedGoalieId, setSelectedGoalieId] = useState<number | null>(null);
  const [selectedCupYear, setSelectedCupYear] = useState<number>(2011);
  const [selectedRetiredNum, setSelectedRetiredNum] = useState<number>(37);

  useEffect(() => {
    let alive = true;
    fetch(`${import.meta.env.BASE_URL}data/vault_1924.json?v=${Date.now()}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((json: VaultArtifact) => {
        if (!alive) return;
        setData(json);
        const pasta = json.skater_records.find((s) => s.active);
        setSelectedSkaterId(pasta?.player_id ?? json.skater_records[0]?.player_id ?? null);
        const sway = json.goalie_records.find((g) => g.active);
        setSelectedGoalieId(sway?.player_id ?? json.goalie_records[0]?.player_id ?? null);
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : "Failed to load vault_1924.json");
      });
    return () => {
      alive = false;
    };
  }, []);

  const filteredSkaters = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    let list = data.skater_records;
    if (activeOnly) list = list.filter((s) => s.active);
    if (q) list = list.filter((s) => s.name.toLowerCase().includes(q) || s.pos.toLowerCase().includes(q));
    return [...list].sort((a, b) => b[skSort] - a[skSort] || b.pts - a.pts);
  }, [data, search, activeOnly, skSort]);

  const filteredGoalies = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    let list = data.goalie_records;
    if (activeOnly) list = list.filter((g) => g.active);
    if (q) list = list.filter((g) => g.name.toLowerCase().includes(q));
    return [...list].sort((a, b) => {
      if (glSort === "gaa") return (a.gaa || 99) - (b.gaa || 99);
      return b[glSort] - a[glSort] || b.w - a.w;
    });
  }, [data, search, activeOnly, glSort]);

  const filteredPlayoffs = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    let list = data.playoff_skaters;
    if (activeOnly) list = list.filter((s) => s.active);
    if (q) list = list.filter((s) => s.name.toLowerCase().includes(q));
    return list;
  }, [data, search, activeOnly]);

  const filteredSeasons = useMemo(() => {
    if (!data?.season_history) return [];
    const q = seasonSearch.trim().toLowerCase();
    let list = data.season_history;
    if (cupsOnly) list = list.filter((s) => s.cup);
    if (q) {
      list = list.filter(
        (s) =>
          s.season.includes(q) ||
          (s.coach || "").toLowerCase().includes(q) ||
          (s.playoffs || "").toLowerCase().includes(q)
      );
    }
    return [...list].sort((a, b) => {
      if (seasonSort === "season_id") return b.season_id.localeCompare(a.season_id);
      return b[seasonSort] - a[seasonSort] || b.pts - a.pts;
    });
  }, [data, seasonSearch, cupsOnly, seasonSort]);

  const inspectedSkater = useMemo(() => {
    if (!data) return null;
    return data.skater_records.find((s) => s.player_id === selectedSkaterId) ?? filteredSkaters[0] ?? data.skater_records[0] ?? null;
  }, [data, selectedSkaterId, filteredSkaters]);

  const inspectedGoalie = useMemo(() => {
    if (!data) return null;
    return data.goalie_records.find((g) => g.player_id === selectedGoalieId) ?? filteredGoalies[0] ?? data.goalie_records[0] ?? null;
  }, [data, selectedGoalieId, filteredGoalies]);

  if (error) {
    return (
      <FzEmptyState
        title="Vault 1924 Data Unavailable"
        detail={`Could not load vault_1924.json (${error}). Run python -m engine.vault_1924 to build the archive.`}
      />
    );
  }
  if (!data) {
    return <FzEmptyState title="Opening Vault 1924..." detail="Loading 103 seasons of Boston Bruins franchise records." />;
  }

  const ft = data.franchise_totals;
  const reg = ft.regular_season;
  const activeCup = data.rafters.cups.find((c) => c.year === selectedCupYear) ?? data.rafters.cups[data.rafters.cups.length - 1];
  const activeRetired = data.rafters.retired_numbers.find((r) => r.number === selectedRetiredNum) ?? data.rafters.retired_numbers[0];
  const activeRetiredStats = data.skater_records.find((s) => s.name.toLowerCase() === activeRetired?.name.toLowerCase());
  const otdGames = data.on_this_day.games ?? [];
  const otdRec = data.on_this_day.games_record;
  const ss = data.single_season_records ?? {};
  const ps = data.point_shares ?? {};

  const renderSingleBox = (title: string, kicker: string, list: SingleSeasonEntry[] = [], gold = false) => (
    <div className={`v24-ss-box ${gold ? "gold" : ""}`}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
        <div>
          <div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "#B87D56", letterSpacing: "0.08em" }}>{kicker}</div>
          <div style={{ fontFamily: "var(--font-display)", fontSize: 22, color: "#FFFFFF", lineHeight: 1.1 }}>{title}</div>
        </div>
        <FzBadge tone={gold ? "gold" : "brown"}>TOP {list.length}</FzBadge>
      </div>
      {list.map((r) => (
        <div key={`${r.rank}-${r.player ?? r.metric}-${r.season}`} className={`v24-ss-row ${r.active ? "is-active" : ""}`}>
          <span style={{ color: r.rank === 1 ? "#FFB81C" : "#969696", fontWeight: 800 }}>#{r.rank}</span>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 12.5, fontWeight: 800, color: r.active ? "#FFB81C" : "#F5F5F5" }}>
              {r.player ?? r.metric}{" "}
              <span style={{ fontSize: 10.5, fontWeight: 600, color: "#B87D56" }}>({r.season})</span>
            </div>
            {r.note && <div style={{ fontSize: 10, color: "#969696", marginTop: 1 }}>{r.note}</div>}
          </div>
          <span className="v24-ss-val">{r.value}</span>
        </div>
      ))}
    </div>
  );

  return (
    <div className="fz-stack">
      <FzKpiStrip
        columns={4}
        items={[
          {
            label: "Boston Bruins Heritage",
            value: `${ft.seasons_count} SEASONS`,
            sub: `Est. Dec 1, 1924 \u00b7 ${ft.total_skaters_all_time + ft.total_goalies_all_time} All-Time Bruins`,
            tone: "gold",
            highlight: true,
          },
          {
            label: "TD Garden Rafters",
            value: `${ft.cups} CUPS \u00b7 ${ft.retired_numbers_count} RETIRED`,
            sub: "Latest: #33 Chara & #37 Bergeron (2026)",
            tone: "brown",
          },
          {
            label: "All-Time Regular Season",
            value: reg.w > 0 ? `${reg.w.toLocaleString("en-US")} WINS` : "ORIGINAL SIX",
            sub:
              reg.gp > 0
                ? `${reg.w}-${reg.l}-${reg.t}-${reg.otl} (${(reg.pts_pct * 100).toFixed(1)}% PTS%)`
                : "1924\u20132027 Franchise Ledger",
          },
          {
            label: "On This Day Archive",
            value: otdRec && otdRec.gp > 0 ? `${otdRec.w}-${otdRec.l}-${otdRec.otl + otdRec.t}` : data.today_mmdd,
            sub: `${data.today_mmdd} \u00b7 ${otdGames.length} logged BOS games \u00b7 ${data.on_this_day.birthdays.length} bday`,
          },
        ]}
      />

      <div className="fz-toolbar">
        <FzSegmented<VaultTab>
          value={tab}
          onChange={setTab}
          options={[
            { value: "overview", label: "Overview & Active Climb", count: data.active_climb.length },
            { value: "records", label: "All-Time Career (1924)", count: data.skater_records.length },
            { value: "single_season", label: "Single-Season & PS" },
            { value: "rafters", label: "Rafters & Trophy Room", count: ft.retired_numbers_count },
            { value: "eras", label: "Eras & 103 Seasons", count: data.season_history?.length || data.eras.length },
          ]}
        />
        <FzBadge tone="brown">NHL + HR BRIDGE {data.updated_utc.slice(0, 10)}</FzBadge>
      </div>

      {/* TAB 1: OVERVIEW & ACTIVE CLIMB + ON THIS DAY */}
      {tab === "overview" && (
        <div className="v24-workspace">
          <FzPanel
            kicker="LIVE FRANCHISE WATCHLIST \u00b7 1924\u20132027"
            title="Active Bruins Climbing the All-Time Ledger"
            subtitle="Live countdowns from the active Boston roster to the next Bruins legend and career round-number milestones."
            accent="gold"
            right={<FzBadge tone="gold">{data.active_climb.length} ACTIVE BRUINS</FzBadge>}
          >
            <div className="v24-climb-grid">
              {data.active_climb.map((c, idx) => (
                <article key={c.player_id} className={`v24-climb-card ${idx < 3 ? "elite" : ""}`}>
                  <div className="v24-climb-head">
                    <div className="v24-climb-id">
                      {c.headshot ? (
                        <img src={c.headshot} alt={c.name} className="v24-avatar" />
                      ) : (
                        <span className="v24-sweater-dot">{c.sweater ?? c.pos}</span>
                      )}
                      <div>
                        <div className="v24-climb-name">
                          {c.name}{" "}
                          {c.sweater != null && <span style={{ color: "#FFB81C", fontSize: 12 }}>#{c.sweater}</span>}
                        </div>
                        <div className="v24-climb-sub">{c.line}</div>
                      </div>
                    </div>
                    <FzBadge tone={idx < 3 ? "gold" : "brown"}>{c.pos}</FzBadge>
                  </div>

                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "#B87D56", letterSpacing: "0.04em" }}>
                    {c.rank_label}
                  </div>

                  {c.climbs.map((cl) => (
                    <div key={cl.label} className="v24-bar-item">
                      <div className="v24-bar-top">
                        <span style={{ color: cl.kind === "legend" ? "#F5F5F5" : "#C4C4C4" }}>{cl.label}</span>
                        <strong style={{ color: "#FFB81C", whiteSpace: "nowrap" }}>
                          {cl.gap} {cl.metric} away
                          {cl.eta_gp != null && cl.eta_gp <= 120 ? ` (~${cl.eta_gp} GP)` : ""}
                        </strong>
                      </div>
                      <div className="v24-bar-track">
                        <div className="v24-bar-fill" style={{ width: `${cl.pct}%` }} />
                      </div>
                    </div>
                  ))}
                </article>
              ))}
            </div>
          </FzPanel>

          <aside className="v24-inspector">
            <FzPanel
              kicker={`ON THIS DAY GAME LOG \u00b7 ${data.today_mmdd}`}
              title="Bruins Results on This Date"
              accent="gold"
              right={
                otdRec && otdRec.gp > 0 ? (
                  <FzBadge tone="gold">{otdRec.w}-{otdRec.l}-{otdRec.otl + otdRec.t}</FzBadge>
                ) : (
                  <FzBadge tone="neutral">{data.today_mmdd}</FzBadge>
                )
              }
            >
              {otdGames.length > 0 ? (
                <div>
                  {otdGames.slice(0, 10).map((g) => (
                    <div key={`${g.date}-${g.opp}`} className="v24-otd-game">
                      <span style={{ color: "#969696" }}>{g.date}</span>
                      <div>
                        <strong style={{ color: "#F5F5F5" }}>
                          BOS {g.bos_gf} {g.home ? "vs" : "@"} {g.opp} {g.opp_gf}
                          {g.ot ? ` (${g.ot})` : ""}
                        </strong>
                        {g.note && <div style={{ fontSize: 9.5, color: "#B87D56", marginTop: 1 }}>{g.note}</div>}
                      </div>
                      <span className={`v24-res-pill ${g.res}`}>{g.res}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#969696" }}>
                  No regular-season BOS games indexed for {data.today_mmdd} in the last 30 seasons.
                </div>
              )}
            </FzPanel>

            <FzPanel
              kicker={`HERITAGE ALMANAC \u00b7 ${data.today_label.toUpperCase()}`}
              title="Iconic Bruins Moments"
              accent="brown"
            >
              <div className="v24-event-list">
                {data.on_this_day.events.slice(0, 4).map((ev) => {
                  const isToday = ev.mmdd === data.today_mmdd;
                  return (
                    <div key={`${ev.mmdd}-${ev.year}-${ev.title}`} className={`v24-event-card ${isToday ? "today" : ""}`}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 4 }}>
                        <strong style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: isToday ? "#FFB81C" : "#F5F5F5" }}>
                          {ev.title}
                        </strong>
                        <FzBadge tone={isToday ? "gold" : "neutral"}>
                          {ev.mmdd}-{ev.year}
                        </FzBadge>
                      </div>
                      <p style={{ margin: 0, fontSize: 11.5, lineHeight: 1.5, color: "#C4C4C4" }}>{ev.detail}</p>
                    </div>
                  );
                })}
              </div>
            </FzPanel>

            <FzPanel
              kicker="ALUMNI & ACTIVE BIRTHDAYS"
              title={data.on_this_day.birthdays.length > 0 ? `Born on ${data.today_mmdd}` : "Upcoming Bruins Birthdays"}
            >
              {(data.on_this_day.birthdays.length > 0 ? data.on_this_day.birthdays : data.on_this_day.upcoming_birthdays).map(
                (b) => (
                  <div key={b.player_id} className="v24-bday-row">
                    <div>
                      <div style={{ color: b.active ? "#FFB81C" : "#F5F5F5", fontWeight: 700 }}>
                        {b.name} <span style={{ color: "#969696", fontWeight: 500 }}>({b.pos})</span>
                      </div>
                      <div style={{ fontSize: 10, color: "#969696", marginTop: 2 }}>{b.stat_line}</div>
                    </div>
                    <FzBadge tone={b.mmdd === data.today_mmdd ? "gold" : "neutral"}>{b.birth_date}</FzBadge>
                  </div>
                )
              )}
            </FzPanel>
          </aside>
        </div>
      )}

      {/* TAB 2: ALL-TIME CAREER RECORDS */}
      {tab === "records" && (
        <div className="fz-stack">
          <div className="fz-toolbar">
            <FzSegmented<RecordSub>
              size="sm"
              value={recSub}
              onChange={setRecSub}
              options={[
                { value: "skaters", label: "All-Time Skaters", count: filteredSkaters.length },
                { value: "goalies", label: "All-Time Goalies", count: filteredGoalies.length },
                { value: "playoffs", label: "Playoff Leaders", count: filteredPlayoffs.length },
              ]}
            />
            <div className="fz-toolbar-right">
              <button
                type="button"
                className={`fz-seg-btn ${activeOnly ? "active" : ""}`}
                style={{
                  border: "1px solid rgba(255, 184, 28, 0.35)",
                  background: activeOnly ? "#FFB81C" : "rgba(94, 52, 29, 0.28)",
                  color: activeOnly ? "#000000" : "#FFB81C",
                }}
                onClick={() => setActiveOnly((v) => !v)}
              >
                Active Roster Only
              </button>
              <input
                type="search"
                className="v24-search"
                placeholder="Search legend or active Bruin..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          <div className="v24-workspace">
            <FzPanel
              kicker="OFFICIAL NHL FRANCHISE ARCHIVE (FRANCHISE ID 6)"
              title={
                recSub === "skaters"
                  ? "Boston Bruins All-Time Skaters (1924\u20132027)"
                  : recSub === "goalies"
                    ? "Boston Bruins All-Time Goalies (1924\u20132027)"
                    : "Boston Bruins All-Time Playoff Scorers"
              }
              subtitle="Gold rows mark active Boston Bruins. Click any player to open their Franchise Legacy Inspector."
              flush
            >
              <div className="fz-table-wrap">
                {recSub === "skaters" && (
                  <table className="fz-table po-wide">
                    <thead>
                      <tr>
                        <th className="center">#</th>
                        <th className="left">Player</th>
                        <th className="center">Pos</th>
                        <th className={`sortable ${skSort === "gp" ? "sorted" : ""}`} onClick={() => setSkSort("gp")}>GP</th>
                        <th className={`sortable ${skSort === "g" ? "sorted" : ""}`} onClick={() => setSkSort("g")}>G</th>
                        <th className={`sortable ${skSort === "a" ? "sorted" : ""}`} onClick={() => setSkSort("a")}>A</th>
                        <th className={`sortable ${skSort === "pts" ? "sorted" : ""}`} onClick={() => setSkSort("pts")}>PTS</th>
                        <th className={`sortable ${skSort === "ppg" ? "sorted" : ""}`} onClick={() => setSkSort("ppg")}>P/GP</th>
                        <th>GWG</th>
                        <th className={`sortable ${skSort === "po_pts" ? "sorted" : ""}`} onClick={() => setSkSort("po_pts")}>PO PTS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredSkaters.map((s, idx) => {
                        const isSel = inspectedSkater?.player_id === s.player_id;
                        return (
                          <tr
                            key={s.player_id}
                            className={[s.active ? "is-bos" : "", isSel ? "is-selected" : ""].filter(Boolean).join(" ")}
                            onClick={() => setSelectedSkaterId(s.player_id)}
                          >
                            <td className="center dim">{idx + 1}</td>
                            <td className="left">
                              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                                <strong style={{ color: s.active ? "#FFB81C" : "#F5F5F5", fontFamily: "var(--font-sans)", fontSize: 13.5 }}>
                                  {s.name}
                                </strong>
                                {s.retired_number != null && <FzBadge tone="brown">#{s.retired_number} RET</FzBadge>}
                                {s.active && <FzBadge tone="gold">ACTIVE</FzBadge>}
                              </div>
                            </td>
                            <td className="center dim">{s.pos}</td>
                            <td className="dim">{s.gp}</td>
                            <td>{s.g}</td>
                            <td className="dim">{s.a}</td>
                            <td><strong style={{ color: s.active ? "#FFB81C" : "#FFFFFF" }}>{s.pts}</strong></td>
                            <td className="dim">{s.ppg.toFixed(2)}</td>
                            <td className="dim">{s.gwg}</td>
                            <td style={{ color: s.po_pts >= 50 ? "#B87D56" : "#969696" }}>{s.po_pts}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}

                {recSub === "goalies" && (
                  <table className="fz-table po-wide">
                    <thead>
                      <tr>
                        <th className="center">#</th>
                        <th className="left">Goaltender</th>
                        <th className={`sortable ${glSort === "gp" ? "sorted" : ""}`} onClick={() => setGlSort("gp")}>GP</th>
                        <th className={`sortable ${glSort === "w" ? "sorted" : ""}`} onClick={() => setGlSort("w")}>W</th>
                        <th>L</th>
                        <th>OTL/T</th>
                        <th className={`sortable ${glSort === "so" ? "sorted" : ""}`} onClick={() => setGlSort("so")}>SO</th>
                        <th className={`sortable ${glSort === "gaa" ? "sorted" : ""}`} onClick={() => setGlSort("gaa")}>GAA</th>
                        <th className={`sortable ${glSort === "sv_pct" ? "sorted" : ""}`} onClick={() => setGlSort("sv_pct")}>SV%</th>
                        <th>PO W</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredGoalies.map((g, idx) => {
                        const isSel = inspectedGoalie?.player_id === g.player_id;
                        return (
                          <tr
                            key={g.player_id}
                            className={[g.active ? "is-bos" : "", isSel ? "is-selected" : ""].filter(Boolean).join(" ")}
                            onClick={() => setSelectedGoalieId(g.player_id)}
                          >
                            <td className="center dim">{idx + 1}</td>
                            <td className="left">
                              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                                <strong style={{ color: g.active ? "#FFB81C" : "#F5F5F5", fontFamily: "var(--font-sans)", fontSize: 13.5 }}>
                                  {g.name}
                                </strong>
                                {g.active && <FzBadge tone="gold">ACTIVE</FzBadge>}
                              </div>
                            </td>
                            <td className="dim">{g.gp}</td>
                            <td><strong style={{ color: g.active ? "#FFB81C" : "#FFFFFF" }}>{g.w}</strong></td>
                            <td className="dim">{g.l}</td>
                            <td className="dim">{g.otl + g.t}</td>
                            <td>{g.so}</td>
                            <td className="dim">{g.gaa.toFixed(2)}</td>
                            <td style={{ color: g.sv_pct >= 0.915 ? "#4ADE80" : "#C4C4C4" }}>
                              {g.sv_pct > 0 ? g.sv_pct.toFixed(3).replace(/^0/, "") : "\u2014"}
                            </td>
                            <td style={{ color: g.po_w >= 20 ? "#B87D56" : "#969696" }}>{g.po_w}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}

                {recSub === "playoffs" && (
                  <table className="fz-table po-wide">
                    <thead>
                      <tr>
                        <th className="center">#</th>
                        <th className="left">Playoff Skater</th>
                        <th className="center">Pos</th>
                        <th>PO GP</th>
                        <th>PO G</th>
                        <th>PO A</th>
                        <th>PO PTS</th>
                        <th>P/GP</th>
                        <th>GWG</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredPlayoffs.map((s) => (
                        <tr
                          key={s.player_id}
                          className={s.active ? "is-bos" : ""}
                          onClick={() => setSelectedSkaterId(s.player_id)}
                        >
                          <td className="center dim">{s.rank_po_pts}</td>
                          <td className="left">
                            <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                              <strong style={{ color: s.active ? "#FFB81C" : "#F5F5F5", fontFamily: "var(--font-sans)", fontSize: 13.5 }}>
                                {s.name}
                              </strong>
                              {s.retired_number != null && <FzBadge tone="brown">#{s.retired_number}</FzBadge>}
                              {s.active && <FzBadge tone="gold">ACTIVE</FzBadge>}
                            </div>
                          </td>
                          <td className="center dim">{s.pos}</td>
                          <td className="dim">{s.gp}</td>
                          <td>{s.g}</td>
                          <td className="dim">{s.a}</td>
                          <td><strong style={{ color: s.active ? "#FFB81C" : "#FFFFFF" }}>{s.pts}</strong></td>
                          <td className="dim">{s.ppg.toFixed(2)}</td>
                          <td className="dim">{s.gwg}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </FzPanel>

            <aside className="v24-inspector">
              {recSub === "goalies" && inspectedGoalie ? (
                <FzPanel
                  kicker="BRUINS GOALTENDER LEGACY"
                  accent={inspectedGoalie.active ? "gold" : "brown"}
                  right={<FzBadge tone={inspectedGoalie.active ? "gold" : "brown"}>#{inspectedGoalie.rank_w} WINS</FzBadge>}
                >
                  <div className="fz-stack">
                    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                      {inspectedGoalie.headshot ? (
                        <img src={inspectedGoalie.headshot} alt={inspectedGoalie.name} className="v24-avatar" style={{ width: 52, height: 52 }} />
                      ) : (
                        <span className="v24-sweater-dot" style={{ width: 48, height: 48, fontSize: 20 }}>G</span>
                      )}
                      <div>
                        <div style={{ fontFamily: "var(--font-display)", fontSize: 24, color: inspectedGoalie.active ? "#FFB81C" : "#FFFFFF", lineHeight: 1.05 }}>
                          {inspectedGoalie.name}
                        </div>
                        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#C4C4C4", marginTop: 3 }}>
                          {inspectedGoalie.w}W-{inspectedGoalie.l}L ({inspectedGoalie.so} SO) in {inspectedGoalie.gp} GP
                        </div>
                      </div>
                    </div>

                    <div className="fz-insp-grid">
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">All-Time Wins</span>
                        <strong className="fz-insp-stat-val">#{inspectedGoalie.rank_w}</strong>
                        <span className="fz-insp-stat-sub">{inspectedGoalie.w} regular season W</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">All-Time Shutouts</span>
                        <strong className="fz-insp-stat-val">#{inspectedGoalie.rank_so}</strong>
                        <span className="fz-insp-stat-sub">{inspectedGoalie.so} shutouts</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">Career SV% / GAA</span>
                        <strong className="fz-insp-stat-val">
                          {inspectedGoalie.sv_pct > 0 ? inspectedGoalie.sv_pct.toFixed(3).replace(/^0/, "") : "\u2014"}
                        </strong>
                        <span className="fz-insp-stat-sub">{inspectedGoalie.gaa.toFixed(2)} GAA</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">Playoffs BOS</span>
                        <strong className="fz-insp-stat-val">{inspectedGoalie.po_w} W</strong>
                        <span className="fz-insp-stat-sub">{inspectedGoalie.po_gp} GP {"\u00b7"} {inspectedGoalie.po_so} SO</span>
                      </div>
                    </div>

                    {inspectedGoalie.next_w_target && (
                      <div className="fz-insp-callout is-bos">
                        <div style={{ color: "#FFB81C", fontWeight: 700, marginBottom: 4 }}>NEXT LEGEND TO PASS</div>
                        <div>
                          Needs <strong style={{ color: "#FFFFFF" }}>{inspectedGoalie.next_w_target.gap} wins</strong> to pass{" "}
                          <strong style={{ color: "#FFFFFF" }}>{inspectedGoalie.next_w_target.name}</strong> (#
                          {inspectedGoalie.next_w_target.rank} All-Time with {inspectedGoalie.next_w_target.value} W).
                        </div>
                      </div>
                    )}
                  </div>
                </FzPanel>
              ) : inspectedSkater ? (
                <FzPanel
                  kicker="BRUINS FRANCHISE LEGACY (1924)"
                  accent={inspectedSkater.active ? "gold" : "brown"}
                  right={
                    <FzBadge tone={inspectedSkater.active ? "gold" : "brown"}>
                      #{inspectedSkater.rank_pts} ALL-TIME PTS
                    </FzBadge>
                  }
                >
                  <div className="fz-stack">
                    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                      {inspectedSkater.headshot ? (
                        <img src={inspectedSkater.headshot} alt={inspectedSkater.name} className="v24-avatar" style={{ width: 52, height: 52 }} />
                      ) : (
                        <span className="v24-sweater-dot" style={{ width: 48, height: 48, fontSize: 20 }}>
                          {inspectedSkater.retired_number ?? inspectedSkater.sweater ?? inspectedSkater.pos}
                        </span>
                      )}
                      <div>
                        <div style={{ fontFamily: "var(--font-display)", fontSize: 24, color: inspectedSkater.active ? "#FFB81C" : "#FFFFFF", lineHeight: 1.05 }}>
                          {inspectedSkater.name}
                        </div>
                        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#C4C4C4", marginTop: 3 }}>
                          {inspectedSkater.g}-{inspectedSkater.a}{"\u2014"}{inspectedSkater.pts} in {inspectedSkater.gp} GP ({inspectedSkater.pos})
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {inspectedSkater.retired_number != null && <FzBadge tone="gold">#{inspectedSkater.retired_number} RETIRED</FzBadge>}
                      {inspectedSkater.hhof && <FzBadge tone="brown">HOCKEY HALL OF FAME</FzBadge>}
                      {inspectedSkater.active && <FzBadge tone="pos">ACTIVE BRUIN</FzBadge>}
                      {inspectedSkater.country && <FzBadge tone="neutral">{inspectedSkater.country}</FzBadge>}
                      {inspectedSkater.draft_year && (
                        <FzBadge tone="neutral">
                          DRAFT {inspectedSkater.draft_year} #{inspectedSkater.draft_overall}
                        </FzBadge>
                      )}
                    </div>

                    <div className="fz-insp-grid">
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">All-Time Points</span>
                        <strong className="fz-insp-stat-val">#{inspectedSkater.rank_pts}</strong>
                        <span className="fz-insp-stat-sub">{inspectedSkater.pts} PTS ({inspectedSkater.ppg.toFixed(2)}/GP)</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">All-Time Goals</span>
                        <strong className="fz-insp-stat-val">#{inspectedSkater.rank_g}</strong>
                        <span className="fz-insp-stat-sub">{inspectedSkater.g} G ({inspectedSkater.gwg} GWG)</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">All-Time Assists</span>
                        <strong className="fz-insp-stat-val">#{inspectedSkater.rank_a}</strong>
                        <span className="fz-insp-stat-sub">{inspectedSkater.a} A {"\u00b7"} #{inspectedSkater.rank_gp} GP</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">Playoffs BOS</span>
                        <strong className="fz-insp-stat-val">{inspectedSkater.po_pts} PTS</strong>
                        <span className="fz-insp-stat-sub">
                          {inspectedSkater.po_g}-{inspectedSkater.po_a} in {inspectedSkater.po_gp} GP
                        </span>
                      </div>
                    </div>

                    {inspectedSkater.active && (inspectedSkater.next_pts_target || inspectedSkater.next_g_target) && (
                      <div className="fz-insp-callout is-bos">
                        <div style={{ color: "#FFB81C", fontWeight: 700, marginBottom: 4 }}>ACTIVE CHASE COUNTDOWN</div>
                        {inspectedSkater.next_pts_target && (
                          <div>
                            {"\u2022"} <strong style={{ color: "#FFFFFF" }}>{inspectedSkater.next_pts_target.gap} PTS</strong> to pass{" "}
                            <strong style={{ color: "#FFFFFF" }}>{inspectedSkater.next_pts_target.name}</strong> (#
                            {inspectedSkater.next_pts_target.rank} All-Time, {inspectedSkater.next_pts_target.value} PTS)
                          </div>
                        )}
                        {inspectedSkater.next_g_target && (
                          <div style={{ marginTop: 4 }}>
                            {"\u2022"} <strong style={{ color: "#FFFFFF" }}>{inspectedSkater.next_g_target.gap} G</strong> to pass{" "}
                            <strong style={{ color: "#FFFFFF" }}>{inspectedSkater.next_g_target.name}</strong> (#
                            {inspectedSkater.next_g_target.rank} All-Time, {inspectedSkater.next_g_target.value} G)
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </FzPanel>
              ) : null}
            </aside>
          </div>
        </div>
      )}

      {/* TAB 3: SINGLE-SEASON RECORDS & POINT SHARES (HOCKEY-REFERENCE BRIDGE) */}
      {tab === "single_season" && (
        <div className="fz-stack">
          <div className="fz-toolbar">
            <FzSegmented<SingleSub>
              size="sm"
              value={singleSub}
              onChange={setSingleSub}
              options={[
                { value: "skaters", label: "Skater Single-Season" },
                { value: "goalies", label: "Goalie Single-Season" },
                { value: "team_ps", label: "Team Records & Point Shares" },
              ]}
            />
            <FzBadge tone="gold">HOCKEY-REFERENCE + NHL BENCHMARK</FzBadge>
          </div>

          {singleSub === "skaters" && (
            <div className="v24-ss-grid">
              {renderSingleBox("Most Goals in a Season", "SINGLE-SEASON SKATERS", ss.skater_goals, true)}
              {renderSingleBox("Most Points in a Season", "SINGLE-SEASON SKATERS", ss.skater_points, true)}
              {renderSingleBox("Most Assists in a Season", "SINGLE-SEASON SKATERS", ss.skater_assists)}
              {renderSingleBox("Best Plus / Minus (+/-)", "SINGLE-SEASON SKATERS", ss.skater_plus_minus)}
            </div>
          )}

          {singleSub === "goalies" && (
            <div className="v24-ss-grid">
              {renderSingleBox("Most Goalie Wins", "SINGLE-SEASON GOALIES", ss.goalie_wins, true)}
              {renderSingleBox("Highest Save Percentage (SV%)", "SINGLE-SEASON GOALIES", ss.goalie_sv_pct, true)}
              {renderSingleBox("Most Shutouts in a Season", "SINGLE-SEASON GOALIES", ss.goalie_shutouts)}
              {renderSingleBox("Lowest Goals Against Avg (GAA)", "SINGLE-SEASON GOALIES", ss.goalie_gaa)}
            </div>
          )}

          {singleSub === "team_ps" && (
            <div className="v24-ss-grid">
              {renderSingleBox("Franchise Team Benchmarks", "1924\u20132027 TEAM RECORDS", ss.team_records, true)}
              <div className="v24-ss-box gold">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
                  <div>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "#B87D56", letterSpacing: "0.08em" }}>
                      HOCKEY-REFERENCE VALUE METRIC
                    </div>
                    <div style={{ fontFamily: "var(--font-display)", fontSize: 22, color: "#FFFFFF", lineHeight: 1.1 }}>
                      All-Time Offensive Point Shares (OPS)
                    </div>
                  </div>
                  <FzBadge tone="gold">HR OPS</FzBadge>
                </div>
                {(ps.career_ops ?? []).map((r) => (
                  <div key={`${r.rank}-${r.player}`} className={`v24-ss-row ${r.active ? "is-active" : ""}`}>
                    <span style={{ color: r.rank === 1 ? "#FFB81C" : "#969696", fontWeight: 800 }}>#{r.rank}</span>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 800, color: r.active ? "#FFB81C" : "#F5F5F5" }}>
                        {r.player} {r.era && <span style={{ fontSize: 10.5, color: "#B87D56" }}>({r.era})</span>}
                      </div>
                      {r.note && <div style={{ fontSize: 10, color: "#969696", marginTop: 1 }}>{r.note}</div>}
                    </div>
                    <span className="v24-ss-val">{r.value.toFixed(1)}</span>
                  </div>
                ))}
              </div>
              <div className="v24-ss-box">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
                  <div>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "#B87D56", letterSpacing: "0.08em" }}>
                      PEAK SINGLE-SEASON DOMINANCE
                    </div>
                    <div style={{ fontFamily: "var(--font-display)", fontSize: 22, color: "#FFFFFF", lineHeight: 1.1 }}>
                      Single-Season Offensive Point Shares
                    </div>
                  </div>
                  <FzBadge tone="brown">PEAK OPS</FzBadge>
                </div>
                {(ps.season_ops ?? []).map((r) => (
                  <div key={`${r.rank}-${r.player}-${r.season}`} className={`v24-ss-row ${r.active ? "is-active" : ""}`}>
                    <span style={{ color: r.rank === 1 ? "#FFB81C" : "#969696", fontWeight: 800 }}>#{r.rank}</span>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 800, color: r.active ? "#FFB81C" : "#F5F5F5" }}>
                        {r.player} {r.season && <span style={{ fontSize: 10.5, color: "#B87D56" }}>({r.season})</span>}
                      </div>
                      {r.note && <div style={{ fontSize: 10, color: "#969696", marginTop: 1 }}>{r.note}</div>}
                    </div>
                    <span className="v24-ss-val">{r.value.toFixed(1)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: TD GARDEN RAFTERS & TROPHY ROOM */}
      {tab === "rafters" && (
        <div className="fz-stack">
          <FzPanel
            kicker="TD GARDEN CHAMPIONSHIP RAFTERS"
            title="Six Stanley Cup Banners"
            subtitle="Select any Stanley Cup banner to inspect the championship run."
            accent="gold"
            right={<FzBadge tone="gold">6 STANLEY CUPS</FzBadge>}
          >
            <div className="fz-stack">
              <div className="v24-cups-grid">
                {data.rafters.cups.map((cup) => (
                  <button
                    key={cup.year}
                    type="button"
                    className={`v24-cup-banner ${activeCup?.year === cup.year ? "active" : ""}`}
                    onClick={() => setSelectedCupYear(cup.year)}
                  >
                    <span className="v24-cup-kicker">STANLEY CUP</span>
                    <span className="v24-cup-yr">{cup.year}</span>
                    <span className="v24-cup-sub">{cup.season}</span>
                    <FzBadge tone="brown">{cup.series}</FzBadge>
                  </button>
                ))}
              </div>
              {activeCup && (
                <div className="fz-insp-callout is-bos">
                  <div style={{ color: "#FFB81C", fontWeight: 800, marginBottom: 4 }}>
                    {activeCup.season} STANLEY CUP CHAMPIONS {"\u00b7"} DEF. {activeCup.opponent.toUpperCase()} ({activeCup.series})
                  </div>
                  <div>
                    Captain: <strong style={{ color: "#FFFFFF" }}>{activeCup.captain}</strong> {"\u00b7"} Coach:{" "}
                    <strong style={{ color: "#FFFFFF" }}>{activeCup.coach}</strong>
                  </div>
                  <div style={{ marginTop: 4, color: "#D4D4D4" }}>{activeCup.highlight}</div>
                </div>
              )}
            </div>
          </FzPanel>

          <div className="v24-workspace">
            <FzPanel
              kicker="IMMORTALIZED IN BLACK & GOLD"
              title="Fourteen Retired Numbers (1934\u20132026)"
              subtitle="Click any banner to inspect career numbers and ceremony history."
              accent="brown"
            >
              <div className="v24-rafters-grid">
                {data.rafters.retired_numbers.map((rn) => (
                  <button
                    key={rn.number}
                    type="button"
                    className={`v24-roundel ${activeRetired?.number === rn.number ? "active" : ""}`}
                    onClick={() => setSelectedRetiredNum(rn.number)}
                  >
                    <span className="v24-roundel-disc">{rn.number}</span>
                    <span className="v24-roundel-name">{rn.name}</span>
                    <span className="v24-roundel-yr">{rn.years}</span>
                  </button>
                ))}
              </div>
            </FzPanel>

            {activeRetired && (
              <aside className="v24-inspector">
                <FzPanel
                  kicker={`RETIRED NUMBER #${activeRetired.number}`}
                  accent="gold"
                  right={<FzBadge tone={activeRetired.hhof ? "gold" : "brown"}>{activeRetired.hhof ? "HHOF" : "LEGEND"}</FzBadge>}
                >
                  <div className="fz-stack">
                    <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                      <span className="v24-roundel-disc" style={{ width: 62, height: 62, fontSize: 28 }}>
                        {activeRetired.number}
                      </span>
                      <div>
                        <div style={{ fontFamily: "var(--font-display)", fontSize: 26, color: "#FFB81C", lineHeight: 1.05 }}>
                          {activeRetired.name}
                        </div>
                        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#C4C4C4", marginTop: 3 }}>
                          {activeRetired.pos} {"\u00b7"} Boston Bruins {activeRetired.years}
                        </div>
                      </div>
                    </div>

                    <div className="fz-insp-grid">
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">Ceremony Date</span>
                        <strong className="fz-insp-stat-val" style={{ fontSize: 14 }}>{activeRetired.retired_date}</strong>
                        <span className="fz-insp-stat-sub">TD Garden Rafters</span>
                      </div>
                      <div className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">Cups with BOS</span>
                        <strong className="fz-insp-stat-val">{activeRetired.cups}</strong>
                        <span className="fz-insp-stat-sub">{activeRetired.hhof ? "Hockey Hall of Fame" : "Bruins Icon"}</span>
                      </div>
                    </div>

                    {activeRetiredStats && (
                      <div className="fz-insp-callout">
                        <div style={{ color: "#B87D56", fontWeight: 700, marginBottom: 4 }}>CAREER BRUINS LEDGER</div>
                        <div>
                          Regular Season:{" "}
                          <strong style={{ color: "#FFFFFF" }}>
                            {activeRetiredStats.g}-{activeRetiredStats.a}{"\u2014"}{activeRetiredStats.pts} in {activeRetiredStats.gp} GP
                          </strong>{" "}
                          (#{activeRetiredStats.rank_pts} All-Time PTS)
                        </div>
                        {activeRetiredStats.po_gp > 0 && (
                          <div style={{ marginTop: 3 }}>
                            Playoffs:{" "}
                            <strong style={{ color: "#FFFFFF" }}>
                              {activeRetiredStats.po_g}-{activeRetiredStats.po_a}{"\u2014"}{activeRetiredStats.po_pts} in{" "}
                              {activeRetiredStats.po_gp} GP
                            </strong>
                          </div>
                        )}
                      </div>
                    )}

                    <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55, color: "#D4D4D4" }}>{activeRetired.note}</p>
                  </div>
                </FzPanel>
              </aside>
            )}
          </div>

          <div className="fz-grid-2">
            <FzPanel kicker="FRANCHISE HARDWARE (1924\u20132027)" title="Trophy Room Showcase" accent="brown">
              <div className="v24-trophy-grid">
                {data.rafters.trophy_room.map((tr) => (
                  <div key={tr.trophy} className="v24-trophy-card">
                    <div>
                      <div style={{ fontWeight: 800, fontSize: 13, color: "#F5F5F5" }}>{tr.trophy}</div>
                      <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "#B87D56", marginTop: 2 }}>
                        {tr.category} {"\u00b7"} Last: {tr.last_season}
                      </div>
                      <div style={{ fontSize: 11, color: "#969696", marginTop: 4, lineHeight: 1.4 }}>{tr.notables}</div>
                    </div>
                    <span className="v24-trophy-cnt">{tr.count}</span>
                  </div>
                ))}
              </div>
            </FzPanel>

            <FzPanel kicker="CURRENT ROSTER PEDIGREE" title="Active Bruins Career Honors" accent="gold">
              <div className="fz-stack">
                {data.rafters.active_honors.map((ah) => (
                  <div key={ah.player} className="v24-event-card">
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                      <strong style={{ fontSize: 14, color: "#FFB81C" }}>{ah.player}</strong>
                      <FzBadge tone="brown">{ah.pos}</FzBadge>
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {ah.honors.map((h) => (
                        <FzBadge key={h} tone="neutral">{h}</FzBadge>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </FzPanel>
          </div>
        </div>
      )}

      {/* TAB 5: FRANCHISE ERAS, CAPTAINS & COMPLETE 103-SEASON LEDGER */}
      {tab === "eras" && (
        <div className="fz-stack">
          <div className="v24-workspace">
            <FzPanel kicker="CENTENNIAL TIMELINE" title="Six Eras of Boston Bruins Hockey (1924\u20132027)" accent="brown">
              <div className="v24-era-grid">
                {data.eras.map((er) => (
                  <article key={er.era} className="v24-era-card">
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <FzBadge tone="gold">{er.era}</FzBadge>
                      {er.cups > 0 && <FzBadge tone="brown">{er.cups} STANLEY CUP{er.cups > 1 ? "S" : ""}</FzBadge>}
                    </div>
                    <h4 style={{ margin: "4px 0 0", fontFamily: "var(--font-display)", fontSize: 22, color: "#FFFFFF", lineHeight: 1.1 }}>
                      {er.title}
                    </h4>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "#B87D56" }}>{er.pillars}</div>
                    <p style={{ margin: "4px 0 0", fontSize: 12, lineHeight: 1.55, color: "#C4C4C4" }}>{er.summary}</p>
                  </article>
                ))}
              </div>
            </FzPanel>

            <aside className="v24-inspector">
              <FzPanel kicker="WEARING THE 'C' IN BOSTON" title="Captains Lineage" accent="gold" flush>
                <table className="fz-table">
                  <thead>
                    <tr>
                      <th className="left">Captain</th>
                      <th className="center">Tenure</th>
                      <th className="left">Era</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.captains.map((cap, idx) => (
                      <tr key={`${cap.captain}-${cap.span}`} className={idx === 0 ? "is-bos" : ""}>
                        <td className="left">
                          <strong style={{ color: idx === 0 ? "#FFB81C" : "#F5F5F5" }}>{cap.captain}</strong>
                        </td>
                        <td className="center dim">{cap.span}</td>
                        <td className="left dim">{cap.era}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </FzPanel>
            </aside>
          </div>

          {filteredSeasons.length > 0 && (
            <FzPanel
              kicker="COMPLETE FRANCHISE LEDGER (1924-25 TO 2026-27)"
              title={`Year-by-Year Boston Bruins History (${filteredSeasons.length} Seasons)`}
              subtitle="NHL Official Franchise Season Results enriched with Hockey-Reference SRS, Playoffs & Coaches."
              flush
              right={
                <div className="fz-toolbar-right">
                  <button
                    type="button"
                    className={`fz-seg-btn ${cupsOnly ? "active" : ""}`}
                    style={{
                      border: "1px solid rgba(255, 184, 28, 0.35)",
                      background: cupsOnly ? "#FFB81C" : "rgba(94, 52, 29, 0.28)",
                      color: cupsOnly ? "#000000" : "#FFB81C",
                    }}
                    onClick={() => setCupsOnly((v) => !v)}
                  >
                    Stanley Cups Only (6)
                  </button>
                  <input
                    type="search"
                    className="v24-search"
                    placeholder="Filter year, coach, playoffs..."
                    value={seasonSearch}
                    onChange={(e) => setSeasonSearch(e.target.value)}
                  />
                </div>
              }
            >
              <div className="fz-table-wrap">
                <table className="fz-table po-wide">
                  <thead>
                    <tr>
                      <th className={`left sortable ${seasonSort === "season_id" ? "sorted" : ""}`} onClick={() => setSeasonSort("season_id")}>Season</th>
                      <th className="center">GP</th>
                      <th className={`sortable ${seasonSort === "w" ? "sorted" : ""}`} onClick={() => setSeasonSort("w")}>W</th>
                      <th>L</th>
                      <th>T/OL</th>
                      <th className={`sortable ${seasonSort === "pts" ? "sorted" : ""}`} onClick={() => setSeasonSort("pts")}>PTS</th>
                      <th className={`sortable ${seasonSort === "pts_pct" ? "sorted" : ""}`} onClick={() => setSeasonSort("pts_pct")}>PTS%</th>
                      <th>GF</th>
                      <th>GA</th>
                      <th className={`sortable ${seasonSort === "diff" ? "sorted" : ""}`} onClick={() => setSeasonSort("diff")}>Diff</th>
                      <th>SRS</th>
                      <th className="left">Playoffs / Result</th>
                      <th className="left">Coach</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredSeasons.map((s) => (
                      <tr key={s.season_id} className={s.cup ? "is-bos" : ""}>
                        <td className="left">
                          <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                            <strong style={{ color: s.cup ? "#FFB81C" : "#F5F5F5" }}>{s.season}</strong>
                            {s.cup && <FzBadge tone="gold">CUP</FzBadge>}
                          </div>
                        </td>
                        <td className="center dim">{s.gp}</td>
                        <td><strong>{s.w}</strong></td>
                        <td className="dim">{s.l}</td>
                        <td className="dim">{s.t + s.ol}</td>
                        <td><strong style={{ color: s.pts >= 100 ? "#FFB81C" : "#FFFFFF" }}>{s.pts}</strong></td>
                        <td className="dim">{s.pts_pct.toFixed(3).replace(/^0/, "")}</td>
                        <td className="dim">{s.gf}</td>
                        <td className="dim">{s.ga}</td>
                        <td style={{ color: s.diff > 0 ? "#4ADE80" : s.diff < 0 ? "#F26464" : "#C4C4C4" }}>
                          {s.diff > 0 ? `+${s.diff}` : s.diff}
                        </td>
                        <td className="dim">{s.srs != null ? (s.srs >= 0 ? `+${s.srs.toFixed(2)}` : s.srs.toFixed(2)) : "\u2014"}</td>
                        <td className="left" style={{ color: s.cup ? "#FFB81C" : "#C4C4C4" }}>
                          {s.playoffs || (s.playoff_rounds_won > 0 ? `Won ${s.playoff_rounds_won} round(s)` : "\u2014")}
                        </td>
                        <td className="left dim">{s.coach || "\u2014"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </FzPanel>
          )}
        </div>
      )}
    </div>
  );
}
