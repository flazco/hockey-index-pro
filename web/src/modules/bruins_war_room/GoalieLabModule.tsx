import { useEffect, useMemo, useState } from "react";
import { FzBadge, FzPanel, FzSegmented } from "../../ui/Primitives";
import { openPlayerHub } from "../../navigation/flazcoLink";
import "./goalie-lab.css";

interface DangerSplit {
  shots: number;
  goals: number;
  xga: number;
  sv_pct: number;
  xsv_pct: number;
  gsax: number;
}

interface GoalieSeasonHist {
  season: string;
  team: string;
  gp: number;
  toi_min: number;
  sv_pct: number;
  xsv_pct: number;
  gsax: number;
  gsax_60: number;
  hd_sv_pct: number;
}

interface GoalieRecord {
  player_id: number;
  name: string;
  team: string;
  headshot: string;
  gp: number;
  toi_min: number;
  shots: number;
  saves: number;
  goals: number;
  xga: number;
  sv_pct: number;
  xsv_pct: number;
  gsax: number;
  gsax_60: number;
  flurry_gsax: number;
  gaa: number;
  xgaa: number;
  rebounds_vs_exp: number;
  freeze_vs_exp: number;
  hd: DangerSplit;
  md: DangerSplit;
  ld: DangerSplit;
  s5_sv_pct: number | null;
  s5_gsax: number | null;
  pk_sv_pct: number | null;
  pk_gsax: number | null;
  above_900_pct: number | null;
  gsax_rank: number;
  history: GoalieSeasonHist[];
}

interface EdgeGoalieArtifact {
  season: string;
  updated_utc: string;
  skaters_count: number;
  goalie_lab: {
    goalies: GoalieRecord[];
    bos_goalies: GoalieRecord[];
    league_avg: {
      goalie_count: number;
      sv_pct: number;
      xsv_pct: number;
      hd_sv_pct: number;
    };
  };
}

type FilterMode = "all" | "starters" | "tandem" | "atlantic";
type SortCol = "gsax" | "gsax_60" | "sv_pct" | "hd_sv" | "toi_min" | "reb";

const ATLANTIC = new Set(["BOS", "BUF", "DET", "FLA", "MTL", "OTT", "TBL", "TOR"]);

function fmtSigned(v: number | null | undefined, dec = 2): string {
  if (v == null || Number.isNaN(v)) return "--";
  return `${v > 0 ? "+" : ""}${v.toFixed(dec)}`;
}

function fmtSv(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "--";
  return v.toFixed(3);
}

function gsaxColor(v: number): string {
  if (v >= 3) return "#4ADE80";
  if (v <= -3) return "#F26464";
  return "#FFB81C";
}

export function GoalieLabModule() {
  const [artifact, setArtifact] = useState<EdgeGoalieArtifact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterMode>("all");
  const [sortBy, setSortBy] = useState<SortCol>("gsax");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/edge_goalie_lab.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: EdgeGoalieArtifact) => {
        setArtifact(d);
        const firstBos = d.goalie_lab.bos_goalies[0];
        if (firstBos) setSelectedId(firstBos.player_id);
      })
      .catch((e) => setError(String(e)));
  }, []);

  const goalies = artifact?.goalie_lab.goalies ?? [];
  const bosGoalies = artifact?.goalie_lab.bos_goalies ?? [];
  const leagueAvg = artifact?.goalie_lab.league_avg;

  const filteredGoalies = useMemo(() => {
    const q = search.trim().toLowerCase();
    return goalies
      .filter((g) => {
        if (filter === "starters" && g.gp < 15) return false;
        if (filter === "tandem" && g.gp >= 15) return false;
        if (filter === "atlantic" && !ATLANTIC.has(g.team)) return false;
        if (q && !g.name.toLowerCase().includes(q) && !g.team.toLowerCase().includes(q)) return false;
        return true;
      })
      .sort((a, b) => {
        if (sortBy === "gsax_60") return b.gsax_60 - a.gsax_60;
        if (sortBy === "sv_pct") return b.sv_pct - a.sv_pct;
        if (sortBy === "hd_sv") return b.hd.sv_pct - a.hd.sv_pct;
        if (sortBy === "toi_min") return b.toi_min - a.toi_min;
        if (sortBy === "reb") return a.rebounds_vs_exp - b.rebounds_vs_exp;
        return b.gsax - a.gsax;
      });
  }, [goalies, filter, sortBy, search]);

  const selectedGoalie = useMemo(() => {
    return (
      goalies.find((g) => g.player_id === selectedId) ??
      bosGoalies[0] ??
      goalies[0] ??
      null
    );
  }, [goalies, bosGoalies, selectedId]);

  if (error) {
    return (
      <FzPanel kicker="SCIENCE V4" title="Goalie Lab" accent="brown">
        <div style={{ color: "#F26464", fontFamily: "var(--font-mono)", fontSize: 12 }}>
          Failed to load edge_goalie_lab.json ({error}). Run python -m engine.edge_goalie_lab.
        </div>
      </FzPanel>
    );
  }

  if (!artifact) {
    return (
      <FzPanel kicker="SCIENCE V4" title="Goalie Lab" accent="gold">
        <div style={{ color: "#9A9A9A", fontFamily: "var(--font-mono)", fontSize: 12 }}>
          Loading NHL EDGE &amp; MoneyPuck Goalie Lab...
        </div>
      </FzPanel>
    );
  }

  const bosTotToi = bosGoalies.reduce((s, g) => s + g.toi_min, 0) || 1;
  const bosTotShots = bosGoalies.reduce((s, g) => s + g.shots, 0) || 1;
  const bosTotGoals = bosGoalies.reduce((s, g) => s + g.goals, 0);
  const bosTotXga = bosGoalies.reduce((s, g) => s + g.xga, 0);
  const bosTotGsax = bosTotXga - bosTotGoals;
  const bosSvPct = (bosTotShots - bosTotGoals) / bosTotShots;
  const bosXsvPct = (bosTotShots - bosTotXga) / bosTotShots;
  const leadGoalie = goalies[0];
  const primaryBos = bosGoalies[0];
  const primaryShare = primaryBos ? Math.round((primaryBos.toi_min / bosTotToi) * 100) : 0;

  return (
    <div className="gl-wrap">
      <div className="gl-kpi-grid">
        <div className="gl-kpi-card gold">
          <div className="gl-kpi-lbl">BOS TANDEM COMBINED GSAx</div>
          <div className="gl-kpi-val" style={{ color: gsaxColor(bosTotGsax) }}>
            {fmtSigned(bosTotGsax, 2)}
          </div>
          <div className="gl-kpi-sub">
            {bosTotXga.toFixed(1)} xGA vs {bosTotGoals} GA ({bosGoalies.length} goalies)
          </div>
        </div>

        <div className="gl-kpi-card">
          <div className="gl-kpi-lbl">BOS TANDEM SV% vs xSV%</div>
          <div className="gl-kpi-val" style={{ color: bosSvPct >= bosXsvPct ? "#4ADE80" : "#FFB81C" }}>
            {fmtSv(bosSvPct)}
          </div>
          <div className="gl-kpi-sub">
            Expected {fmtSv(bosXsvPct)} &middot; NHL Avg {fmtSv(leagueAvg?.sv_pct)}
          </div>
        </div>

        <div className="gl-kpi-card">
          <div className="gl-kpi-lbl">CREASE WORKLOAD SHARE</div>
          <div className="gl-kpi-val" style={{ color: "#E0A97E" }}>
            {primaryShare}% / {100 - primaryShare}%
          </div>
          <div className="gl-kpi-sub">
            {primaryBos ? `${primaryBos.name} (${primaryBos.gp} GP)` : "Boston Tandem"}
          </div>
        </div>

        <div className="gl-kpi-card">
          <div className="gl-kpi-lbl">NHL #1 GSAx LEADER</div>
          <div className="gl-kpi-val" style={{ color: "#4ADE80" }}>
            {leadGoalie ? fmtSigned(leadGoalie.gsax, 2) : "--"}
          </div>
          <div className="gl-kpi-sub">
            {leadGoalie ? `${leadGoalie.name} (${leadGoalie.team}) \u00b7 ${fmtSv(leadGoalie.sv_pct)}` : "--"}
          </div>
        </div>
      </div>

      <FzPanel
        kicker="SCIENCE V4 ? MONEYPUCK xG + NHL EDGE"
        title="Boston Bruins Crease Duel & 3-Season Trajectory"
        subtitle="Expected goals saved above average (GSAx), High/Medium/Low danger splits and multi-year form."
        accent="gold"
      >
        <div className="gl-duel-grid">
          {bosGoalies.map((g) => {
            const share = Math.round((g.toi_min / bosTotToi) * 100);
            const isPos = g.gsax >= 0;
            return (
              <div key={g.player_id} className={`gl-card ${g.gsax >= 3 ? "is-hot" : ""}`}>
                <div className="gl-card-head">
                  <div className="gl-ident">
                    <img src={g.headshot} alt={g.name} className="gl-avatar" />
                    <div style={{ minWidth: 0 }}>
                      <div className="gl-name">{g.name}</div>
                      <div className="gl-meta">
                        {g.gp} GP &middot; {g.toi_min.toFixed(0)} min ({share}% TOI) &middot; NHL #{g.gsax_rank}
                      </div>
                    </div>
                  </div>
                  <div className={`gl-gsax-pill ${isPos ? "pos" : "neg"}`}>
                    <div style={{ fontSize: 9.5, color: "#A0A0A0" }}>GSAx (ALL)</div>
                    <div style={{ fontSize: 22, fontFamily: "var(--font-display)", color: isPos ? "#4ADE80" : "#F26464", lineHeight: 1.05 }}>
                      {fmtSigned(g.gsax, 2)}
                    </div>
                    <div style={{ fontSize: 9.5, color: "#B8B8B8" }}>{fmtSigned(g.gsax_60, 2)} / 60</div>
                  </div>
                </div>

                <div className="gl-stat-strip">
                  <div className="gl-stat-cell">
                    <div className="gl-stat-lbl">SV% / xSV%</div>
                    <div className="gl-stat-val" style={{ color: g.sv_pct >= g.xsv_pct ? "#4ADE80" : "#F26464" }}>
                      {fmtSv(g.sv_pct)}
                    </div>
                    <div className="gl-stat-sub">xSV {fmtSv(g.xsv_pct)}</div>
                  </div>
                  <div className="gl-stat-cell">
                    <div className="gl-stat-lbl">GAA / xGAA</div>
                    <div className="gl-stat-val">{g.gaa.toFixed(2)}</div>
                    <div className="gl-stat-sub">xGAA {g.xgaa.toFixed(2)}</div>
                  </div>
                  <div className="gl-stat-cell">
                    <div className="gl-stat-lbl">EDGE &gt;.900 GP</div>
                    <div className="gl-stat-val" style={{ color: "#FFB81C" }}>
                      {g.above_900_pct != null ? `${g.above_900_pct.toFixed(1)}%` : "--"}
                    </div>
                    <div className="gl-stat-sub">Quality starts</div>
                  </div>
                  <div className="gl-stat-cell">
                    <div className="gl-stat-lbl">REB VS EXP</div>
                    <div className="gl-stat-val" style={{ color: g.rebounds_vs_exp <= 0 ? "#4ADE80" : "#F26464" }}>
                      {fmtSigned(g.rebounds_vs_exp, 1)}
                    </div>
                    <div className="gl-stat-sub">Lower = cleaner</div>
                  </div>
                </div>

                <div className="gl-zone-grid">
                  {[
                    { lbl: "HIGH DANGER", d: g.hd },
                    { lbl: "MED DANGER", d: g.md },
                    { lbl: "LOW DANGER", d: g.ld },
                  ].map(({ lbl, d }) => (
                    <div key={lbl} className="gl-zone-box">
                      <div style={{ fontSize: 9.5, color: "#9A9A9A" }}>{lbl}</div>
                      <div style={{ fontSize: 16, fontWeight: 800, color: d.gsax >= 0 ? "#4ADE80" : "#F26464", marginTop: 2 }}>
                        {fmtSv(d.sv_pct)}
                      </div>
                      <div style={{ fontSize: 10, color: "#A0A0A0", marginTop: 2 }}>
                        xSV {fmtSv(d.xsv_pct)} &middot; {fmtSigned(d.gsax, 1)}
                      </div>
                      <div style={{ fontSize: 9.5, color: "#787878", marginTop: 1 }}>
                        {d.goals} GA / {d.shots} SA
                      </div>
                    </div>
                  ))}
                </div>

                <div>
                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "#B87D56", marginBottom: 6, textTransform: "uppercase" }}>
                    3-Season GSAx Trajectory (2024-25 &rarr; 2026-27)
                  </div>
                  <div className="gl-hist-row">
                    {g.history.map((h) => (
                      <div key={h.season} className="gl-hist-item">
                        <div style={{ display: "flex", justifyContent: "space-between", color: "#9A9A9A", fontSize: 10 }}>
                          <span>{h.season}</span>
                          <span>{h.gp} GP</span>
                        </div>
                        <div style={{ fontSize: 16, fontWeight: 800, color: h.gsax >= 0 ? "#4ADE80" : "#F26464", marginTop: 2 }}>
                          {fmtSigned(h.gsax, 1)} GSAx
                        </div>
                        <div style={{ fontSize: 10, color: "#B8B8B8", marginTop: 1 }}>
                          {fmtSv(h.sv_pct)} &middot; HD {fmtSv(h.hd_sv_pct)}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </FzPanel>

      <FzPanel
        kicker="NHL GOALIE RANKINGS (84 GOALTENDERS)"
        title="League GSAx Leaderboard & Danger Inspector"
        subtitle="Click any column header to sort, or click a goaltender to inspect 5v5 / PK splits and 3-season form."
        accent="brown"
      >
        <div className="gl-toolbar">
          <FzSegmented<FilterMode>
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: "All NHL", count: goalies.length },
              { value: "starters", label: "Starters (15+ GP)" },
              { value: "tandem", label: "Tandem (<15 GP)" },
              { value: "atlantic", label: "Atlantic" },
            ]}
          />
          <input
            type="text"
            className="gl-search"
            placeholder="Filter goalie or team (ex. BOS)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="gl-board-layout">
          <div className="gl-table-wrap">
            <table className="gl-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Goalie</th>
                  <th>Tm</th>
                  <th>GP</th>
                  <th className={sortBy === "toi_min" ? "is-sort" : ""} onClick={() => setSortBy("toi_min")}>TOI</th>
                  <th className={sortBy === "gsax" ? "is-sort" : ""} onClick={() => setSortBy("gsax")}>GSAx</th>
                  <th className={sortBy === "gsax_60" ? "is-sort" : ""} onClick={() => setSortBy("gsax_60")}>/60</th>
                  <th className={sortBy === "sv_pct" ? "is-sort" : ""} onClick={() => setSortBy("sv_pct")}>SV%</th>
                  <th>xSV%</th>
                  <th className={sortBy === "hd_sv" ? "is-sort" : ""} onClick={() => setSortBy("hd_sv")}>HD SV%</th>
                  <th className={sortBy === "reb" ? "is-sort" : ""} onClick={() => setSortBy("reb")}>Reb&Delta;</th>
                </tr>
              </thead>
              <tbody>
                {filteredGoalies.slice(0, 45).map((g, idx) => {
                  const isSel = selectedGoalie?.player_id === g.player_id;
                  const isBos = g.team === "BOS";
                  return (
                    <tr
                      key={g.player_id}
                      className={`${isBos ? "is-bos" : ""} ${isSel ? "is-sel" : ""}`}
                      onClick={() => setSelectedId(g.player_id)}
                    >
                      <td style={{ color: "#888888" }}>{idx + 1}</td>
                      <td>
                        <strong style={{ color: isBos ? "#FFB81C" : "#FFFFFF", fontFamily: "var(--font-sans)", fontSize: 12.5 }}>
                          {g.name}
                        </strong>
                      </td>
                      <td style={{ color: isBos ? "#FFB81C" : "#B0B0B0" }}>{g.team}</td>
                      <td>{g.gp}</td>
                      <td>{g.toi_min.toFixed(0)}m</td>
                      <td style={{ fontWeight: 800, color: gsaxColor(g.gsax) }}>{fmtSigned(g.gsax, 2)}</td>
                      <td style={{ color: gsaxColor(g.gsax_60 * 6) }}>{fmtSigned(g.gsax_60, 2)}</td>
                      <td style={{ color: g.sv_pct >= g.xsv_pct ? "#4ADE80" : "#E0E0E0" }}>{fmtSv(g.sv_pct)}</td>
                      <td style={{ color: "#9A9A9A" }}>{fmtSv(g.xsv_pct)}</td>
                      <td style={{ color: g.hd.sv_pct >= (leagueAvg?.hd_sv_pct ?? 0.8) ? "#4ADE80" : "#F26464" }}>
                        {fmtSv(g.hd.sv_pct)}
                      </td>
                      <td style={{ color: g.rebounds_vs_exp <= 0 ? "#4ADE80" : "#F26464" }}>
                        {fmtSigned(g.rebounds_vs_exp, 1)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {selectedGoalie && (
            <div className="gl-card">
              <div className="gl-card-head">
                <div className="gl-ident">
                  <img src={selectedGoalie.headshot} alt={selectedGoalie.name} className="gl-avatar" />
                  <div style={{ minWidth: 0 }}>
                    <div className="gl-name">{selectedGoalie.name}</div>
                    <div className="gl-meta">
                      {selectedGoalie.team} &middot; NHL #{selectedGoalie.gsax_rank} GSAx &middot; {selectedGoalie.gp} GP
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  className="gl-btn"
                  onClick={() => openPlayerHub({ playerId: selectedGoalie.player_id, name: selectedGoalie.name, team: selectedGoalie.team })}
                >
                  Hub &rarr;
                </button>
              </div>

              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <FzBadge tone="gold">GSAx {fmtSigned(selectedGoalie.gsax, 2)}</FzBadge>
                <FzBadge tone="brown">Flurry {fmtSigned(selectedGoalie.flurry_gsax, 2)}</FzBadge>
                {selectedGoalie.above_900_pct != null && (
                  <FzBadge tone="neutral">&gt;.900: {selectedGoalie.above_900_pct.toFixed(1)}%</FzBadge>
                )}
              </div>

              <div className="gl-stat-strip" style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))" }}>
                <div className="gl-stat-cell">
                  <div className="gl-stat-lbl">5v5 SPLITS</div>
                  <div className="gl-stat-val">{fmtSv(selectedGoalie.s5_sv_pct)}</div>
                  <div className="gl-stat-sub">5v5 GSAx: {fmtSigned(selectedGoalie.s5_gsax, 2)}</div>
                </div>
                <div className="gl-stat-cell">
                  <div className="gl-stat-lbl">PENALTY KILL (4v5)</div>
                  <div className="gl-stat-val">{fmtSv(selectedGoalie.pk_sv_pct)}</div>
                  <div className="gl-stat-sub">PK GSAx: {fmtSigned(selectedGoalie.pk_gsax, 2)}</div>
                </div>
                <div className="gl-stat-cell">
                  <div className="gl-stat-lbl">REBOUND CONTROL</div>
                  <div className="gl-stat-val" style={{ color: selectedGoalie.rebounds_vs_exp <= 0 ? "#4ADE80" : "#F26464" }}>
                    {fmtSigned(selectedGoalie.rebounds_vs_exp, 1)}
                  </div>
                  <div className="gl-stat-sub">Rebounds vs expected</div>
                </div>
                <div className="gl-stat-cell">
                  <div className="gl-stat-lbl">FREEZE CONTROL</div>
                  <div className="gl-stat-val">{fmtSigned(selectedGoalie.freeze_vs_exp, 1)}</div>
                  <div className="gl-stat-sub">Freezes vs expected</div>
                </div>
              </div>

              <div className="gl-zone-grid">
                {[
                  { lbl: "HD", d: selectedGoalie.hd },
                  { lbl: "MD", d: selectedGoalie.md },
                  { lbl: "LD", d: selectedGoalie.ld },
                ].map(({ lbl, d }) => (
                  <div key={lbl} className="gl-zone-box">
                    <div style={{ fontSize: 10, color: "#9A9A9A" }}>{lbl} ZONE</div>
                    <div style={{ fontSize: 15, fontWeight: 800, color: d.gsax >= 0 ? "#4ADE80" : "#F26464", marginTop: 2 }}>
                      {fmtSv(d.sv_pct)}
                    </div>
                    <div style={{ fontSize: 9.5, color: "#9A9A9A" }}>{fmtSigned(d.gsax, 1)} GSAx</div>
                  </div>
                ))}
              </div>

              {selectedGoalie.history.length > 0 && (
                <div className="gl-hist-row">
                  {selectedGoalie.history.map((h) => (
                    <div key={h.season} className="gl-hist-item">
                      <div style={{ fontSize: 9.5, color: "#9A9A9A" }}>{h.season}</div>
                      <div style={{ fontSize: 14, fontWeight: 800, color: h.gsax >= 0 ? "#4ADE80" : "#F26464", marginTop: 2 }}>
                        {fmtSigned(h.gsax, 1)}
                      </div>
                      <div style={{ fontSize: 9.5, color: "#B8B8B8" }}>{fmtSv(h.sv_pct)}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </FzPanel>
    </div>
  );
}
