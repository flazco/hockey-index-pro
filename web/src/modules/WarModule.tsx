import { useMemo, useState } from "react";
import { CardFrame, type CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl, NHL_TEAM_META } from "../design/teams";
import type { PlayerValuation, WarBoardArtifact } from "../types/artifacts";

type WarView = "card" | "board";
type PosFilter = "ALL" | "F" | "D" | "G";

interface WarModuleProps {
  data: WarBoardArtifact;
  format: CanvasFormat;
}

function ordinal(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  const mod10 = n % 10;
  if (mod10 === 1) return `${n}st`;
  if (mod10 === 2) return `${n}nd`;
  if (mod10 === 3) return `${n}rd`;
  return `${n}th`;
}

function pctColor(pct: number): { bg: string; fg: string } {
  if (pct >= 85) return { bg: "#dcfce7", fg: "#166534" };
  if (pct >= 65) return { bg: "#dbeafe", fg: "#1e40af" };
  if (pct >= 40) return { bg: "#f1f5f9", fg: "#334155" };
  if (pct >= 20) return { bg: "#fef3c7", fg: "#92400e" };
  return { bg: "#fee2e2", fg: "#991b1b" };
}

function DivergingBar({ label, value, maxAbs }: { label: string; value: number; maxAbs: number }) {
  const clamped = Math.max(-maxAbs, Math.min(maxAbs, value));
  const widthPct = (Math.abs(clamped) / maxAbs) * 50;
  const isPos = value >= 0;
  const color = isPos ? "#059669" : "#dc2626";

  return (
    <div className="div-row">
      <span style={{ fontWeight: 600, color: "var(--ink)" }}>{label}</span>
      <div className="div-track">
        <div className="div-center" />
        <div
          className="div-bar"
          style={{
            left: isPos ? "50%" : `${50 - widthPct}%`,
            width: `${Math.max(1.5, widthPct)}%`,
            background: color,
          }}
        />
      </div>
      <span className="num" style={{ textAlign: "right", fontWeight: 700, color }}>
        {value >= 0 ? "+" : ""}
        {value.toFixed(2)}
      </span>
    </div>
  );
}

export function WarModule({ data, format }: WarModuleProps) {
  const [view, setView] = useState<WarView>("card");
  const [posFilter, setPosFilter] = useState<PosFilter>("ALL");
  const [teamFilter, setTeamFilter] = useState<string>("ALL");
  const [query, setQuery] = useState<string>("");
  const [selectedId, setSelectedId] = useState<number>(data.players[0]?.player_id ?? 0);

  const teamsList = useMemo(() => Object.keys(NHL_TEAM_META).sort(), []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return data.players.filter((p) => {
      if (posFilter === "F" && !["C", "LW", "RW"].includes(p.pos)) return false;
      if (posFilter === "D" && p.pos !== "D") return false;
      if (posFilter === "G" && p.pos !== "G") return false;
      if (teamFilter !== "ALL" && p.team !== teamFilter) return false;
      if (q && !p.name.toLowerCase().includes(q) && !p.team.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data.players, posFilter, teamFilter, query]);

  const player: PlayerValuation =
    data.players.find((p) => p.player_id === selectedId) ?? filtered[0] ?? data.players[0];

  const isCompact = format === "4x5";
  const accent = getTeamColor(player.team);
  const fullTeam = NHL_TEAM_META[player.team]?.name ?? player.team;
  const headshotPrimary = `https://assets.nhle.com/mugs/nhl/${data.season}/${player.team}/${player.player_id}.png`;
  const headshotFallback = `https://assets.nhle.com/mugs/nhl/latest/${player.player_id}.png`;

  const controls = (
    <>
      <div className="ctrl-pills">
        <button className={`ctrl-btn ${view === "card" ? "active" : ""}`} onClick={() => setView("card")}>
          Player Scout Card
        </button>
        <button className={`ctrl-btn ${view === "board" ? "active" : ""}`} onClick={() => setView("board")}>
          NHL Leaderboard ({filtered.length})
        </button>
      </div>

      <div className="ctrl-pills" style={{ alignItems: "center" }}>
        {(["ALL", "F", "D", "G"] as PosFilter[]).map((pf) => (
          <button
            key={pf}
            className={`team-chip ${posFilter === pf ? "active" : ""}`}
            onClick={() => setPosFilter(pf)}
          >
            {pf}
          </button>
        ))}

        <select
          className="ctrl-select"
          value={teamFilter}
          onChange={(e) => setTeamFilter(e.target.value)}
          aria-label="Filter by team"
        >
          <option value="ALL">All 32 Teams</option>
          {teamsList.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>

        <input
          className="ctrl-input"
          type="search"
          placeholder="Search player..."
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            if (e.target.value.trim().length >= 2) {
              const hit = data.players.find((p) => p.name.toLowerCase().includes(e.target.value.trim().toLowerCase()));
              if (hit) setSelectedId(hit.player_id);
            }
          }}
        />
      </div>
    </>
  );

  if (view === "card") {
    const b = player.breakdown;
    const isGoalie = player.pos === "G";
    const pctCol = pctColor(player.war_pct);

    return (
      <CardFrame
        kicker={`2026–27 PLAYER VALUATION CARD · 5v5 RIDGE RAPM + DECOMPOSED WAR/84`}
        title={player.name}
        subtitle={`${fullTeam} · ${player.pos} · ${player.archetype} — Projected on an 84-game pace ($${data.summary.salary_cap_m.toFixed(0)}M Cap).`}
        format={format}
        updatedUtc={data.summary.updated_utc}
        accentColor={accent}
        controls={controls}
        rightSlot={
          <img
            src={getTeamLogoUrl(player.team)}
            alt={player.team}
            style={{ width: 56, height: 56, objectFit: "contain" }}
          />
        }
        meta={[
          { label: "Projected WAR/84", value: `${player.war_84 >= 0 ? "+" : ""}${player.war_84.toFixed(2)} WAR` },
          { label: "NHL Percentile", value: `${ordinal(player.war_pct)} PCT` },
          { label: "Model OVR (±CI)", value: `${player.ovr} (±${player.ovr_ci.toFixed(1)})` },
          { label: "Est. Market Value", value: `$${player.market_value_m.toFixed(2)}M` },
        ]}
      >
        {/* Bandeau Identité Joueur + Note OVR */}
        <div className="scout-hero">
          <div className="headshot-ring">
            <img
              src={headshotPrimary}
              alt={player.name}
              onError={(e) => {
                const img = e.currentTarget;
                if (img.src !== headshotFallback) {
                  img.src = headshotFallback;
                } else {
                  img.src = getTeamLogoUrl(player.team);
                }
              }}
            />
          </div>

          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span className="seed-tag in">{player.pos}</span>
              <span className="pct-pill" style={{ background: pctCol.bg, color: pctCol.fg }}>
                {ordinal(player.war_pct).toUpperCase()} PERCENTILE
              </span>
              <span className="num" style={{ fontSize: 11, color: "var(--ink-faint)" }}>
                {isGoalie ? "GSAx EMPIRICAL BAYES" : `5v5 TOI: ${player.rapm_toi_5v5.toFixed(0)} MIN`}
              </span>
            </div>
            <div style={{ fontFamily: "var(--font-display)", fontSize: 30, fontWeight: 800, marginTop: 4, lineHeight: 1 }}>
              {player.archetype.toUpperCase()}
            </div>
            <div style={{ fontSize: 12, color: "var(--ink-soft)", marginTop: 4 }}>
              Fair market valuation at ${data.summary.salary_cap_m.toFixed(0)}M salary cap:{" "}
              <strong className="num" style={{ color: "var(--ink)" }}>
                ${player.market_value_m.toFixed(2)}M / yr
              </strong>
              {player.cap_hit_m > 0 && (
                <span>
                  {" "}
                  · Cap Hit ${player.cap_hit_m.toFixed(2)}M (Surplus{" "}
                  <strong style={{ color: player.surplus_m >= 0 ? "var(--accent-green)" : "var(--accent-red)" }}>
                    {player.surplus_m >= 0 ? "+" : ""}${player.surplus_m.toFixed(2)}M
                  </strong>
                  )
                </span>
              )}
            </div>
          </div>

          <div className="ovr-badge">
            <div className="num" style={{ fontSize: 9.5, letterSpacing: "0.1em", opacity: 0.7 }}>
              INDEX OVR
            </div>
            <div className="num" style={{ fontSize: 34, fontWeight: 700, lineHeight: 1.05 }}>
              {player.ovr}
            </div>
            <div className="num" style={{ fontSize: 10.5, opacity: 0.78 }}>
              CI ±{player.ovr_ci.toFixed(1)}
            </div>
          </div>
        </div>

        {/* Décomposition WAR/84 + Bloc RAPM */}
        <div className="scout-grid">
          <div className="scout-panel">
            <div className="chart-head">
              <span style={{ fontWeight: 700, fontSize: 13.5 }}>WAR / 84 COMPONENT BREAKDOWN</span>
              <span className="num" style={{ fontSize: 11, color: "var(--ink-faint)" }}>
                TOTAL {player.war_84 >= 0 ? "+" : ""}
                {player.war_84.toFixed(2)}
              </span>
            </div>

            {isGoalie ? (
              <>
                <DivergingBar label="GSAx Impact" value={b.gsax} maxAbs={4.0} />
                <div style={{ fontSize: 11.5, color: "var(--ink-soft)", marginTop: 12, lineHeight: 1.5 }}>
                  Goals Saved Above Expected (non-empty-net Fenwick shots) shrunk via Empirical Bayes prior (95 xGA) and scaled
                  above positional replacement level.
                </div>
              </>
            ) : (
              <>
                <DivergingBar label="5v5 Offense (EVO)" value={b.evo} maxAbs={2.2} />
                <DivergingBar label="5v5 Defense (EVD)" value={b.evd} maxAbs={2.2} />
                <DivergingBar label="Finishing (G−xG)" value={b.finishing} maxAbs={1.6} />
                <DivergingBar label="Power Play (PP)" value={b.pp} maxAbs={1.2} />
                <DivergingBar label="Penalty Kill (PK)" value={b.pk} maxAbs={1.0} />
              </>
            )}
          </div>

          <div className="scout-panel">
            <div className="chart-head">
              <span style={{ fontWeight: 700, fontSize: 13.5 }}>
                {isGoalie ? "GOALTENDER PROFILE" : "5v5 SPARSE RIDGE RAPM"}
              </span>
              <span className="num" style={{ fontSize: 10.5, color: "var(--ink-faint)" }}>
                {isGoalie ? "EMPIRICAL BAYES" : "PER 60 MIN"}
              </span>
            </div>

            {isGoalie ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div className="kpi-box" style={{ background: "#ffffff" }}>
                  <div className="kpi-box-label">Projected GSAx WAR/84</div>
                  <div className="kpi-box-val" style={{ color: b.gsax >= 0 ? "var(--accent-green)" : "var(--accent-red)" }}>
                    {b.gsax >= 0 ? "+" : ""}
                    {b.gsax.toFixed(2)}
                  </div>
                  <div className="kpi-box-sub">Above NHL replacement goaltender</div>
                </div>
                <div className="kpi-box" style={{ background: "#ffffff" }}>
                  <div className="kpi-box-label">Market Value (Goalie Curve)</div>
                  <div className="kpi-box-val">${player.market_value_m.toFixed(2)}M</div>
                  <div className="kpi-box-sub">Calibrated to 0.72x skater $/WAR curve</div>
                </div>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
                  <div className="kpi-box" style={{ background: "#ffffff", padding: "10px 10px", textAlign: "center" }}>
                    <div className="kpi-box-label">RAPM OFF</div>
                    <div
                      className="num"
                      style={{
                        fontSize: 18,
                        fontWeight: 700,
                        marginTop: 4,
                        color: (player.rapm_off_60 ?? 0) >= 0 ? "var(--accent-green)" : "var(--accent-red)",
                      }}
                    >
                      {(player.rapm_off_60 ?? 0) >= 0 ? "+" : ""}
                      {(player.rapm_off_60 ?? 0).toFixed(2)}
                    </div>
                  </div>
                  <div className="kpi-box" style={{ background: "#ffffff", padding: "10px 10px", textAlign: "center" }}>
                    <div className="kpi-box-label">RAPM DEF</div>
                    <div
                      className="num"
                      style={{
                        fontSize: 18,
                        fontWeight: 700,
                        marginTop: 4,
                        color: (player.rapm_def_60 ?? 0) >= 0 ? "var(--accent-blue)" : "var(--accent-red)",
                      }}
                    >
                      {(player.rapm_def_60 ?? 0) >= 0 ? "+" : ""}
                      {(player.rapm_def_60 ?? 0).toFixed(2)}
                    </div>
                  </div>
                  <div className="kpi-box" style={{ background: "#ffffff", padding: "10px 10px", textAlign: "center" }}>
                    <div className="kpi-box-label">RAPM NET</div>
                    <div
                      className="num"
                      style={{
                        fontSize: 18,
                        fontWeight: 700,
                        marginTop: 4,
                        color: (player.rapm_net_60 ?? 0) >= 0 ? "var(--ink)" : "var(--accent-red)",
                      }}
                    >
                      {(player.rapm_net_60 ?? 0) >= 0 ? "+" : ""}
                      {(player.rapm_net_60 ?? 0).toFixed(2)}
                    </div>
                  </div>
                </div>
                <div style={{ fontSize: 11.5, color: "var(--ink-soft)", lineHeight: 1.5 }}>
                  Isolated 5v5 xG/60 impact adjusted for teammates, opponents, home ice, score state (−3 to +3), zone starts, and
                  back-to-back fatigue via GroupKFold CV.
                </div>
              </div>
            )}
          </div>
        </div>
      </CardFrame>
    );
  }

  // Vue Leaderboard NHL (cliquable vers la Player Scout Card)
  const rows = filtered.slice(0, isCompact ? 12 : 18);
  return (
    <CardFrame
      kicker={`2026–27 NHL WAR / 84 LEADERBOARD · ${data.summary.total_players} PLAYERS INDEXED`}
      title={posFilter === "ALL" ? "NHL Value & WAR Leaders" : `NHL ${posFilter} WAR / 84 Leaders`}
      subtitle="Decomposed Wins Above Replacement (84-game pace) — click any player row to open their full Broadcast Scout Card."
      format={format}
      updatedUtc={data.summary.updated_utc}
      accentColor="#047857"
      controls={controls}
      meta={[
        { label: "Top Skater", value: data.summary.top_skater ?? "—" },
        { label: "Top Goalie", value: data.summary.top_goalie ?? "—" },
        { label: "Salary Cap", value: `$${data.summary.salary_cap_m.toFixed(0)}M` },
        { label: "Market Curve", value: `$${data.summary.dollars_per_war_m.toFixed(2)}M / WAR` },
      ]}
    >
      <table className="bc-table">
        <thead>
          <tr>
            <th className="left">#</th>
            <th className="left">Player</th>
            <th className="left">Pos</th>
            <th>WAR/84</th>
            {!isCompact && <th>EVO</th>}
            {!isCompact && <th>EVD</th>}
            {!isCompact && <th>FIN</th>}
            {!isCompact && <th>PP/PK</th>}
            <th>OVR</th>
            <th>Mkt Val</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p, idx) => {
            const pc = pctColor(p.war_pct);
            return (
              <tr
                key={p.player_id}
                className="clickable-row"
                onClick={() => {
                  setSelectedId(p.player_id);
                  setView("card");
                }}
              >
                <td className="left num" style={{ color: "var(--ink-faint)", width: 26 }}>
                  {idx + 1}
                </td>
                <td className="left">
                  <div className="team-cell">
                    <img className="team-logo" src={getTeamLogoUrl(p.team)} alt={p.team} />
                    <div>
                      <div style={{ fontWeight: 700 }}>{p.name}</div>
                      {!isCompact && (
                        <div style={{ fontSize: 10.5, color: "var(--ink-faint)" }}>
                          {p.team} · {p.archetype}
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                <td className="left">
                  <span className="seed-tag out">{p.pos}</span>
                </td>
                <td className="num">
                  <span className="pct-pill" style={{ background: pc.bg, color: pc.fg }}>
                    {p.war_84 >= 0 ? "+" : ""}
                    {p.war_84.toFixed(2)}
                  </span>
                </td>
                {!isCompact && (
                  <td className="num" style={{ color: "var(--ink-soft)" }}>
                    {p.pos === "G" ? "—" : `${p.breakdown.evo >= 0 ? "+" : ""}${p.breakdown.evo.toFixed(2)}`}
                  </td>
                )}
                {!isCompact && (
                  <td className="num" style={{ color: "var(--ink-soft)" }}>
                    {p.pos === "G" ? "—" : `${p.breakdown.evd >= 0 ? "+" : ""}${p.breakdown.evd.toFixed(2)}`}
                  </td>
                )}
                {!isCompact && (
                  <td className="num" style={{ color: "var(--ink-soft)" }}>
                    {p.pos === "G" ? "—" : `${p.breakdown.finishing >= 0 ? "+" : ""}${p.breakdown.finishing.toFixed(2)}`}
                  </td>
                )}
                {!isCompact && (
                  <td className="num" style={{ color: "var(--ink-soft)" }}>
                    {p.pos === "G"
                      ? `GSAx ${p.breakdown.gsax >= 0 ? "+" : ""}${p.breakdown.gsax.toFixed(2)}`
                      : `${p.breakdown.pp + p.breakdown.pk >= 0 ? "+" : ""}${(p.breakdown.pp + p.breakdown.pk).toFixed(2)}`}
                  </td>
                )}
                <td className="num" style={{ fontWeight: 700 }}>
                  {p.ovr}
                </td>
                <td className="num" style={{ fontWeight: 700, color: "var(--accent-green)" }}>
                  ${p.market_value_m.toFixed(2)}M
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </CardFrame>
  );
}