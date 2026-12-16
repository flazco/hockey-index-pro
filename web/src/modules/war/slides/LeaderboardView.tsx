import type { ReactNode } from "react";
import { CardFrame, type CanvasFormat } from "../../../components/CardFrame";
import { getTeamLogoUrl } from "../../../design/teams";
import type { PlayerCardProfile, PlayerCardsArtifact } from "../../../types/artifacts";
import { fmtSignedMoney, ovrColor, pctPillStyle } from "../helpers";

interface LeaderboardViewProps {
  data: PlayerCardsArtifact;
  filtered: PlayerCardProfile[];
  posFilter: string;
  format: CanvasFormat;
  controls: ReactNode;
  onSelectPlayer: (pid: number) => void;
}

export function LeaderboardView({
  data,
  filtered,
  posFilter,
  format,
  controls,
  onSelectPlayer,
}: LeaderboardViewProps) {
  const isCompact = format === "4x5";
  const rows = filtered.slice(0, isCompact ? 12 : 18);

  return (
    <CardFrame
      kicker={`2026–27 NHL HYBRID 3Y LEADERBOARD · ${data.summary.total_players} PLAYERS INDEXED`}
      title={posFilter === "ALL" ? "NHL Value & WAR Leaders" : `NHL ${posFilter} WAR / 84 Leaders`}
      subtitle="3-Season Hybrid True Talent WAR/84, OVR & Contract Surplus ($104M Cap) — click any player to open their V9 Dossier."
      format={format}
      updatedUtc={data.summary.updated_utc}
      accentColor="#059669"
      controls={controls}
      meta={[
        { label: "Top Skater (3Y)", value: data.summary.top_skater ?? "—" },
        { label: "Top Goalie (3Y)", value: data.summary.top_goalie ?? "—" },
        { label: "Salary Cap", value: `$${data.summary.salary_cap_m.toFixed(0)}M` },
        { label: "Indexed", value: `${data.summary.total_players} NHL PLAYERS` },
      ]}
    >
      <table className="bc-table">
        <thead>
          <tr>
            <th className="left">#</th>
            <th className="left">Player</th>
            <th className="left">Pos</th>
            <th>OVR</th>
            {!isCompact && <th>PTS / REC</th>}
            <th>3Y WAR</th>
            {!isCompact && <th>Cap Hit</th>}
            <th>Fair Val</th>
            {!isCompact && <th>Surplus</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((p, idx) => {
            const pc = pctPillStyle(p.percentiles.war ?? p.war_pct);
            const c = p.contract;
            return (
              <tr key={p.player_id} className="clickable-row" onClick={() => onSelectPlayer(p.player_id)}>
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
                          {p.team} · {p.bio.age}y · {p.archetype}
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                <td className="left">
                  <span className="seed-tag out">{p.pos}</span>
                </td>
                <td className="num">
                  <span className="pct-pill" style={{ background: ovrColor(p.ovr), color: "#ffffff", minWidth: 34 }}>
                    {p.ovr}
                  </span>
                </td>
                {!isCompact && (
                  <td className="num" style={{ fontWeight: 600 }}>
                    {p.pos === "G"
                      ? `${p.goalie.wins}-${p.goalie.losses}-${p.goalie.otl}`
                      : `${p.box.goals}G-${p.box.assists}A-${p.box.points}P`}
                  </td>
                )}
                <td className="num">
                  <span className="pct-pill" style={{ background: pc.bg, color: pc.fg }}>
                    {p.talent_war_84 >= 0 ? "+" : ""}
                    {p.talent_war_84.toFixed(2)}
                  </span>
                </td>
                {!isCompact && (
                  <td className="num" style={{ color: "var(--ink-soft)" }}>
                    {c.cap_hit_m > 0 ? `$${c.cap_hit_m.toFixed(2)}M` : "—"}
                  </td>
                )}
                <td className="num" style={{ fontWeight: 700, color: "var(--ink)" }}>
                  ${c.fair_value_m.toFixed(2)}M
                </td>
                {!isCompact && (
                  <td
                    className="num"
                    style={{
                      fontWeight: 700,
                      color: c.cap_hit_m > 0 ? (c.surplus_m >= 0 ? "var(--accent-green)" : "var(--accent-red)") : "var(--ink-faint)",
                    }}
                  >
                    {c.cap_hit_m > 0 ? fmtSignedMoney(c.surplus_m, 2) : "—"}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </CardFrame>
  );
}