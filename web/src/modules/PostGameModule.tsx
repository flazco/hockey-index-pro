import { useEffect, useState, type ReactNode } from "react";
import { CardFrame, type CanvasFormat } from "../components/CardFrame";
import { MatchCenter } from "../components/MatchCenter";
import { getTeamColor, getTeamLogoUrl, NHL_TEAM_META } from "../design/teams";
import type { RecentGame, RecentGamesArtifact, ShotEvent } from "../types/artifacts";

interface PostGameProps {
  data: RecentGamesArtifact;
  format: CanvasFormat;
  initialGameId?: number | null;
  hideSelector?: boolean;
  extraControls?: ReactNode;
  onOpenInBruins?: (gameId: number) => void;
  onOpenPlayer?: (nhlId: number) => void;
}

// Patinoire complète horizontale NHL : X in [-100, +100] -> [12..612], Y in [-42.5, +42.5] -> [12..267]
const RX = (x: number) => 12 + (x + 100) * 3;
const RY = (y: number) => 12 + (42.5 - y) * 3;

function FullRinkShotMap({
  shots,
  awayColor,
  homeColor,
  awayTeam,
  homeTeam,
}: {
  shots: ShotEvent[];
  awayColor: string;
  homeColor: string;
  awayTeam: string;
  homeTeam: string;
}) {
  return (
    <svg className="rink-svg" viewBox="0 0 624 279" role="img" aria-label="Full-ice NHL Shot Map">
      <defs>
        <clipPath id="full-rink-clip">
          <rect x="12" y="12" width="600" height="255" rx="84" ry="84" />
        </clipPath>
      </defs>

      <rect x="12" y="12" width="600" height="255" rx="84" ry="84" fill="#ffffff" />

      <g clipPath="url(#full-rink-clip)">
        {/* Ligne centrale rouge + cercle central */}
        <line x1={RX(0)} y1="12" x2={RX(0)} y2="267" stroke="#dc2626" strokeWidth="3" opacity="0.55" />
        <circle cx={RX(0)} cy={RY(0)} r="45" fill="none" stroke="#1d4ed8" strokeWidth="1.4" opacity="0.4" />
        <circle cx={RX(0)} cy={RY(0)} r="3.5" fill="#1d4ed8" opacity="0.6" />

        {/* Lignes bleues */}
        <line x1={RX(-25)} y1="12" x2={RX(-25)} y2="267" stroke="#1d4ed8" strokeWidth="4" opacity="0.65" />
        <line x1={RX(25)} y1="12" x2={RX(25)} y2="267" stroke="#1d4ed8" strokeWidth="4" opacity="0.65" />

        {/* Lignes de but */}
        <line x1={RX(-89)} y1="12" x2={RX(-89)} y2="267" stroke="#dc2626" strokeWidth="1.5" opacity="0.5" />
        <line x1={RX(89)} y1="12" x2={RX(89)} y2="267" stroke="#dc2626" strokeWidth="1.5" opacity="0.5" />

        {/* Cercles de mise au jeu */}
        {[-69, 69].map((cx) =>
          [-22, 22].map((cy) => (
            <g key={`${cx}-${cy}`} opacity="0.38">
              <circle cx={RX(cx)} cy={RY(cy)} r="45" fill="none" stroke="#dc2626" strokeWidth="1.2" />
              <circle cx={RX(cx)} cy={RY(cy)} r="2.8" fill="#dc2626" />
            </g>
          ))
        )}

        {/* Demi-cercles des gardiens */}
        <path d={`M ${RX(-89)},${RY(4)} A 18,18 0 0 1 ${RX(-89)},${RY(-4)}`} fill="#93c5fd" fillOpacity="0.55" stroke="#1d4ed8" strokeWidth="1.2" />
        <path d={`M ${RX(89)},${RY(4)} A 18,18 0 0 0 ${RX(89)},${RY(-4)}`} fill="#93c5fd" fillOpacity="0.55" stroke="#1d4ed8" strokeWidth="1.2" />

        {/* Etiquettes de sens d'attaque */}
        <text x="148" y="256" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={awayColor} opacity="0.8">
          ← {awayTeam} SHOTS
        </text>
        <text x="476" y="256" textAnchor="end" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={homeColor} opacity="0.8">
          {homeTeam} SHOTS →
        </text>

        {/* Tirs Fenwick : Away attaque -X (gauche), Home attaque +X (droite) */}
        {shots.map((s, idx) => {
          const px = s.is_home ? RX(s.x) : RX(-s.x);
          const py = s.is_home ? RY(s.y) : RY(-s.y);
          const col = s.is_home ? homeColor : awayColor;
          const r = Math.max(3.2, Math.min(13, 2.8 + Math.sqrt(Math.max(0.01, s.xg)) * 14));

          if (s.is_goal) {
            return (
              <g key={idx}>
                <circle cx={px} cy={py} r={r + 2.5} fill={col} stroke="#0f172a" strokeWidth="2" />
                <circle cx={px} cy={py} r={2.3} fill="#ffffff" />
                <title>{`GOAL · ${s.shooter || s.team} (${s.xg.toFixed(2)} xG)`}</title>
              </g>
            );
          }
          return (
            <circle
              key={idx}
              cx={px}
              cy={py}
              r={r}
              fill={s.sog ? col : "#ffffff"}
              fillOpacity={s.sog ? 0.45 : 0.7}
              stroke={col}
              strokeWidth={s.sog ? 1.2 : 1.4}
            >
              <title>{`${s.sog ? "SOG" : "MISS"} · ${s.shooter || s.team} (${s.xg.toFixed(2)} xG)`}</title>
            </circle>
          );
        })}
      </g>

      <rect x="12" y="12" width="600" height="255" rx="84" ry="84" fill="none" stroke="#0f172a" strokeWidth="2.4" />
    </svg>
  );
}

function XgGameFlowChart({
  game,
  awayColor,
  homeColor,
}: {
  game: RecentGame;
  awayColor: string;
  homeColor: string;
}) {
  const W = 500;
  const H = 225;
  const PL = 38;
  const PR = 18;
  const PT = 14;
  const PB = 28;
  const innerW = W - PL - PR;
  const innerH = H - PT - PB;

  const maxSec = Math.max(3600, ...game.shots.map((s) => s.sec));
  let aCum = 0;
  let hCum = 0;
  const awayPts: { sec: number; val: number; goal: boolean }[] = [{ sec: 0, val: 0, goal: false }];
  const homePts: { sec: number; val: number; goal: boolean }[] = [{ sec: 0, val: 0, goal: false }];

  for (const s of game.shots) {
    if (s.is_home) {
      homePts.push({ sec: s.sec, val: hCum, goal: false });
      hCum += s.xg;
      homePts.push({ sec: s.sec, val: hCum, goal: s.is_goal });
    } else {
      awayPts.push({ sec: s.sec, val: aCum, goal: false });
      aCum += s.xg;
      awayPts.push({ sec: s.sec, val: aCum, goal: s.is_goal });
    }
  }
  awayPts.push({ sec: maxSec, val: aCum, goal: false });
  homePts.push({ sec: maxSec, val: hCum, goal: false });

  const maxY = Math.max(3.0, Math.ceil((Math.max(aCum, hCum) + 0.4) * 2) / 2);
  const tx = (sec: number) => PL + (sec / maxSec) * innerW;
  const ty = (val: number) => PT + innerH - (val / maxY) * innerH;

  const toPath = (pts: { sec: number; val: number }[]) =>
    pts.map((p, i) => `${i === 0 ? "M" : "L"}${tx(p.sec).toFixed(1)},${ty(p.val).toFixed(1)}`).join(" ");

  const yTicks = [0, maxY * 0.25, maxY * 0.5, maxY * 0.75, maxY];

  return (
    <svg className="rink-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cumulative xG Game Flow">
      {/* Grille horizontale */}
      {yTicks.map((v, i) => (
        <g key={i}>
          <line x1={PL} y1={ty(v)} x2={W - PR} y2={ty(v)} stroke="#e2e8f0" strokeWidth="1" />
          <text x={PL - 6} y={ty(v) + 3.5} textAnchor="end" fontSize="9.5" fontFamily="JetBrains Mono" fill="#64748b">
            {v.toFixed(1)}
          </text>
        </g>
      ))}

      {/* Repères de périodes (20', 40', 60') */}
      {[1200, 2400, 3600].map((sec, idx) =>
        sec <= maxSec ? (
          <g key={sec}>
            <line
              x1={tx(sec)}
              y1={PT}
              x2={tx(sec)}
              y2={H - PB}
              stroke="#cbd5e1"
              strokeDasharray="3 3"
              strokeWidth="1.2"
            />
            <text
              x={tx(sec - 600)}
              y={H - 8}
              textAnchor="middle"
              fontSize="10"
              fontFamily="JetBrains Mono"
              fontWeight="700"
              fill="#64748b"
            >
              P{idx + 1}
            </text>
          </g>
        ) : null
      )}
      {maxSec > 3600 && (
        <text x={tx(3600 + (maxSec - 3600) / 2)} y={H - 8} textAnchor="middle" fontSize="9.5" fontFamily="JetBrains Mono" fontWeight="700" fill="#dc2626">
          OT
        </text>
      )}

      {/* Courbes cumulatives */}
      <path d={toPath(awayPts)} fill="none" stroke={awayColor} strokeWidth="2.6" strokeLinejoin="round" />
      <path d={toPath(homePts)} fill="none" stroke={homeColor} strokeWidth="2.6" strokeLinejoin="round" />

      {/* Marqueurs de buts */}
      {awayPts
        .filter((p) => p.goal)
        .map((p, i) => (
          <circle key={`ag-${i}`} cx={tx(p.sec)} cy={ty(p.val)} r="4.5" fill={awayColor} stroke="#ffffff" strokeWidth="1.8" />
        ))}
      {homePts
        .filter((p) => p.goal)
        .map((p, i) => (
          <circle key={`hg-${i}`} cx={tx(p.sec)} cy={ty(p.val)} r="4.5" fill={homeColor} stroke="#ffffff" strokeWidth="1.8" />
        ))}
    </svg>
  );
}


export function PostGameModule({ data, format, initialGameId, hideSelector, extraControls, onOpenInBruins, onOpenPlayer }: PostGameProps) {
  const [selectedGid, setSelectedGid] = useState<number>(initialGameId ?? data.games[0]?.game_id ?? 0);
  useEffect(() => {
    if (initialGameId && data.games.some((g) => g.game_id === initialGameId)) setSelectedGid(initialGameId);
    else if (!data.games.some((g) => g.game_id === selectedGid)) setSelectedGid(data.games[0]?.game_id ?? 0);
  }, [data, initialGameId]);
  const game: RecentGame | undefined = data.games.find((g) => g.game_id === selectedGid) ?? data.games[0];
  if (!game) return <div style={{ color: "#94a3b8", fontFamily: "var(--font-mono)", fontSize: 13 }}>No games available.</div>;

  const awayCol = getTeamColor(game.away_team);
  const homeCol = getTeamColor(game.home_team);
  // Si les deux équipes partagent une teinte très proche, contraste automatique
  const resolvedAwayCol = awayCol === homeCol ? "#1d4ed8" : awayCol;

  const awayFull = NHL_TEAM_META[game.away_team]?.name ?? game.away_team;
  const homeFull = NHL_TEAM_META[game.home_team]?.name ?? game.home_team;
  const totXg = Math.max(0.01, game.away_xg + game.home_xg);
  const homeXgShare = (100 * game.home_xg) / totXg;
  const winnerColor = game.home_score >= game.away_score ? homeCol : resolvedAwayCol;

  const controls = hideSelector && !extraControls ? undefined : (
    <>
      <span className="ctrl-label">Recent Final Games ({data.games.length})</span>
      <select
        className="ctrl-select"
        value={game.game_id}
        onChange={(e) => setSelectedGid(Number(e.target.value))}
        aria-label="Select completed game"
      >
        {data.games.map((g) => (
          <option key={g.game_id} value={g.game_id}>
            {g.game_date} — {g.away_team} {g.away_score} @ {g.home_team} {g.home_score} ({g.period_type})
          </option>
        ))}
      </select>
    </>
  );

  const exportCard = (
    <CardFrame
      kicker={`POST-GAME ANALYTICS REPORT · ${game.game_date} · ${game.period_type}`}
      title={`${game.away_team} ${game.away_score} — ${game.home_score} ${game.home_team}`}
      subtitle={`Flurry-adjusted xG v2 Shot Map & minute-by-minute Game Flow (${game.shots.length} unblocked Fenwick attempts).`}
      format={format}
      updatedUtc={data.updated_utc}
      accentColor={winnerColor}
      controls={undefined}
      meta={[
        { label: "All-Sit xG", value: `${game.away_xg.toFixed(2)} — ${game.home_xg.toFixed(2)}` },
        { label: "5v5 xG", value: `${game.away_xg_5v5.toFixed(2)} — ${game.home_xg_5v5.toFixed(2)}` },
        { label: "Shots on Goal", value: `${game.away_sog} — ${game.home_sog}` },
        { label: `${game.home_team} xG Share`, value: `${homeXgShare.toFixed(1)}%` },
      ]}
    >
      {/* Scoreboard Broadcast */}
      <div className="scoreboard-strip">
        <div className="sb-side">
          <img src={getTeamLogoUrl(game.away_team)} alt={game.away_team} style={{ width: 48, height: 48 }} />
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>{awayFull}</div>
            <div className="num" style={{ fontSize: 12, color: resolvedAwayCol, fontWeight: 700 }}>
              {game.away_xg.toFixed(2)} xG · {game.away_sog} SOG
            </div>
          </div>
        </div>

        <div style={{ textAlign: "center" }}>
          <div className="sb-score">
            <span style={{ color: game.away_score > game.home_score ? resolvedAwayCol : "var(--ink-soft)" }}>
              {game.away_score}
            </span>
            <span style={{ margin: "0 10px", color: "var(--bc-border-strong)" }}>–</span>
            <span style={{ color: game.home_score > game.away_score ? homeCol : "var(--ink-soft)" }}>
              {game.home_score}
            </span>
          </div>
          <div className="num" style={{ fontSize: 10, color: "var(--ink-faint)", letterSpacing: "0.1em", marginTop: 2 }}>
            FINAL / {game.period_type}
          </div>
        </div>

        <div className="sb-side right">
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>{homeFull}</div>
            <div className="num" style={{ fontSize: 12, color: homeCol, fontWeight: 700 }}>
              {game.home_xg.toFixed(2)} xG · {game.home_sog} SOG
            </div>
          </div>
          <img src={getTeamLogoUrl(game.home_team)} alt={game.home_team} style={{ width: 48, height: 48 }} />
        </div>
      </div>

      {/* Shot Map Plein-Glace + Courbe xG Game Flow */}
      <div className="postgame-grid">
        <div className="chart-panel">
          <div className="chart-head">
            <span style={{ fontWeight: 700, fontSize: 13.5 }}>FULL-ICE xG SHOT MAP</span>
            <span className="num" style={{ fontSize: 10.5, color: "var(--ink-faint)" }}>
              SIZE = SHOT xG
            </span>
          </div>
          <FullRinkShotMap
            shots={game.shots}
            awayColor={resolvedAwayCol}
            homeColor={homeCol}
            awayTeam={game.away_team}
            homeTeam={game.home_team}
          />
          <div className="shot-legend">
            <span>● SOLID + RING = GOAL</span>
            <span>● TINTED = SHOT ON GOAL</span>
            <span>○ HOLLOW = MISSED SHOT</span>
          </div>
        </div>

        <div className="chart-panel">
          <div className="chart-head">
            <span style={{ fontWeight: 700, fontSize: 13.5 }}>CUMULATIVE xG GAME FLOW</span>
            <span className="num" style={{ fontSize: 10.5, color: "var(--ink-faint)" }}>
              DOTS = GOALS
            </span>
          </div>
          <XgGameFlowChart game={game} awayColor={resolvedAwayCol} homeColor={homeCol} />
          <div className="shot-legend" style={{ justifyContent: "space-between" }}>
            <span style={{ color: resolvedAwayCol, fontWeight: 700 }}>
              ━ {game.away_team} ({game.away_xg.toFixed(2)} xG)
            </span>
            <span style={{ color: homeCol, fontWeight: 700 }}>
              ━ {game.home_team} ({game.home_xg.toFixed(2)} xG)
            </span>
          </div>
        </div>
      </div>
    </CardFrame>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {controls && <div className="studio-controls-bar">{controls}</div>}
      <MatchCenter season={data.season} game={game} exportCard={exportCard} onOpenPlayer={onOpenPlayer} />
    </div>
  );
}