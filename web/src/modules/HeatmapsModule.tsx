import { useState } from "react";
import { CardFrame, type CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl, NHL_TEAM_META } from "../design/teams";
import type { ContourLevel, SpatialArtifact, TeamSpatialProfile } from "../types/artifacts";

interface HeatmapsProps {
  data: SpatialArtifact;
  format: CanvasFormat;
}

const SCALE = 4;
const PAD = 10;
const sx = (y: number) => PAD + (y + 42.5) * SCALE;
const sy = (x: number) => PAD + (100 - x) * SCALE;

function pathToSvgD(pts: [number, number][]): { d: string; closed: boolean } {
  if (pts.length < 2) return { d: "", closed: false };
  const first = pts[0];
  const last = pts[pts.length - 1];
  const closed = Math.hypot(first[0] - last[0], first[1] - last[1]) < 2.2;
  const cmds = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${sx(y).toFixed(1)},${sy(x).toFixed(1)}`);
  if (closed) cmds.push("Z");
  return { d: cmds.join(" "), closed };
}

function contourStyle(level: number) {
  const isHot = level > 0;
  const absL = Math.abs(level);
  const stroke = isHot
    ? absL >= 30
      ? "#991b1b"
      : absL >= 18
        ? "#dc2626"
        : "#ef4444"
    : absL >= 30
      ? "#1e3a8a"
      : absL >= 18
        ? "#2563eb"
        : "#3b82f6";

  const fillOpacity = absL >= 30 ? 0.36 : absL >= 18 ? 0.24 : 0.14;
  return { stroke, fill: stroke, fillOpacity };
}

function HalfRinkLightSvg({ contours, clipId }: { contours: ContourLevel[]; clipId: string }) {
  const sorted = [...contours].sort((a, b) => Math.abs(a.level) - Math.abs(b.level));
  const boardsPath = `M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z`;

  return (
    <svg className="rink-svg" viewBox="0 0 360 322" role="img" aria-label="NHL 5v5 KDE Spatial Heatmap">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
        <radialGradient id={`${clipId}-ice`} cx="50%" cy="22%" r="78%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#f1f5f9" />
        </radialGradient>
      </defs>

      {/* Surface de glace claire */}
      <path d={boardsPath} fill={`url(#${clipId}-ice)`} />

      <g clipPath={`url(#${clipId})`}>
        {/* Ligne de but (X=89) */}
        <line x1="10" y1={sy(89)} x2="350" y2={sy(89)} stroke="#dc2626" strokeWidth="1.6" opacity="0.55" />

        {/* Trapèze du gardien derrière la cage */}
        <line x1={sx(-11)} y1={sy(89)} x2={sx(-14)} y2={sy(100)} stroke="#dc2626" strokeWidth="1.3" opacity="0.45" />
        <line x1={sx(11)} y1={sy(89)} x2={sx(14)} y2={sy(100)} stroke="#dc2626" strokeWidth="1.3" opacity="0.45" />

        {/* Cercles de mise au jeu + encoches (hash marks) */}
        {[-22, 22].map((cyVal) => (
          <g key={cyVal} opacity="0.45">
            <circle cx={sx(cyVal)} cy={sy(69)} r={60} fill="none" stroke="#dc2626" strokeWidth="1.3" />
            <circle cx={sx(cyVal)} cy={sy(69)} r={3.5} fill="#dc2626" />
            <line x1={sx(cyVal) - 66} y1={sy(71)} x2={sx(cyVal) - 60} y2={sy(71)} stroke="#dc2626" strokeWidth="1.3" />
            <line x1={sx(cyVal) - 66} y1={sy(67)} x2={sx(cyVal) - 60} y2={sy(67)} stroke="#dc2626" strokeWidth="1.3" />
            <line x1={sx(cyVal) + 60} y1={sy(71)} x2={sx(cyVal) + 66} y2={sy(71)} stroke="#dc2626" strokeWidth="1.3" />
            <line x1={sx(cyVal) + 60} y1={sy(67)} x2={sx(cyVal) + 66} y2={sy(67)} stroke="#dc2626" strokeWidth="1.3" />
          </g>
        ))}

        {/* Enclave Haute Dangerosité (Slot) */}
        <rect
          x={sx(-15)}
          y={sy(89)}
          width={30 * SCALE}
          height={20 * SCALE}
          fill="none"
          stroke="#64748b"
          strokeDasharray="4 4"
          strokeWidth="1"
          opacity="0.45"
        />

        {/* Iso-contours KDE pré-calculés en Python */}
        {sorted.map((lvl) => {
          const st = contourStyle(lvl.level);
          return (
            <g key={lvl.level}>
              {lvl.paths.map((pts, i) => {
                const { d, closed } = pathToSvgD(pts);
                if (!d) return null;
                return closed ? (
                  <path
                    key={i}
                    d={d}
                    fill={st.fill}
                    fillOpacity={st.fillOpacity}
                    stroke={st.stroke}
                    strokeWidth={Math.abs(lvl.level) >= 30 ? 2.1 : 1.4}
                    strokeLinejoin="round"
                  />
                ) : (
                  <g key={i}>
                    <path
                      d={d}
                      fill="none"
                      stroke={st.stroke}
                      strokeWidth={8}
                      strokeOpacity={0.2}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                    <path
                      d={d}
                      fill="none"
                      stroke={st.stroke}
                      strokeWidth={1.7}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </g>
                );
              })}
            </g>
          );
        })}

        {/* Demi-cercle bleu du gardien + Cage */}
        <path
          d={`M ${sx(-4)},${sy(89)} A 24,24 0 0 0 ${sx(4)},${sy(89)}`}
          fill="#93c5fd"
          fillOpacity="0.6"
          stroke="#1d4ed8"
          strokeWidth="1.5"
        />
        <rect
          x={sx(-3)}
          y={sy(92.5)}
          width={6 * SCALE}
          height={3.5 * SCALE}
          rx={2}
          fill="#e2e8f0"
          stroke="#0f172a"
          strokeWidth="1.7"
        />

        {/* Ligne bleue nette au bas de la zone offensive */}
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#1d4ed8" strokeWidth="5" opacity="0.88" />
      </g>

      {/* Contour de bande net */}
      <path d={boardsPath} fill="none" stroke="#0f172a" strokeWidth="2.4" />
    </svg>
  );
}

export function HeatmapsModule({ data, format }: HeatmapsProps) {
  const [selectedCode, setSelectedCode] = useState<string>(data.teams[0]?.team ?? "CAR");
  const sortedByAlpha = [...data.teams].sort((a, b) => a.team.localeCompare(b.team));
  const profile: TeamSpatialProfile = data.teams.find((t) => t.team === selectedCode) ?? data.teams[0];

  const fullName = NHL_TEAM_META[profile.team]?.name ?? profile.team;
  const accent = getTeamColor(profile.team);

  const lgBase = data.summary.league_5v5_xgf_60;
  const xgf60 = (profile.off_index / 100) * lgBase;
  const xga60 = lgBase / Math.max(0.1, profile.def_index / 100);
  const net60 = xgf60 - xga60;

  const controls = (
    <>
      <span className="ctrl-label">Franchise (32)</span>
      <div className="ctrl-pills">
        {sortedByAlpha.map((t) => (
          <button
            key={t.team}
            className={`team-chip ${t.team === profile.team ? "active" : ""}`}
            onClick={() => setSelectedCode(t.team)}
          >
            {t.team}
          </button>
        ))}
      </div>
    </>
  );

  return (
    <CardFrame
      kicker={`5v5 SPATIAL KDE ISO-CONTOURS · NHL BASE ${lgBase.toFixed(2)} xG/60`}
      title={fullName}
      subtitle={`Gaussian KDE (σ = ${data.summary.kde_sigma_ft} ft) vs NHL average across ${profile.gp} games — Red = elevated danger, Blue = suppression.`}
      format={format}
      updatedUtc={data.summary.updated_utc}
      accentColor={accent}
      controls={controls}
      rightSlot={
        <img
          src={getTeamLogoUrl(profile.team, "dark")}
          alt={profile.team}
          style={{ width: 60, height: 60, objectFit: "contain" }}
        />
      }
      meta={[
        { label: "Spatial Net Rank", value: `#${profile.net_rank} / 32` },
        { label: "Offense Index", value: `${profile.off_index.toFixed(1)} (#${profile.off_rank})` },
        { label: "Defense Index", value: `${profile.def_index.toFixed(1)} (#${profile.def_rank})` },
        { label: "Team Archetype", value: profile.archetype },
      ]}
    >
      <div className="rink-pair">
        <div className="rink-panel">
          <div className="rink-head">
            <div>
              <div style={{ fontWeight: 700, fontSize: 14, letterSpacing: "0.02em" }}>5v5 OFFENSIVE THREAT</div>
              <div style={{ fontSize: 11, color: "var(--ink-soft)" }}>Red = above-average xG generation</div>
            </div>
            <div className="num" style={{ textAlign: "right" }}>
              <div
                style={{
                  fontSize: 20,
                  fontWeight: 700,
                  color: profile.off_rank <= 10 ? "var(--accent-green)" : "var(--ink)",
                }}
              >
                {profile.off_index.toFixed(1)}
              </div>
              <div style={{ fontSize: 10, color: "var(--ink-faint)" }}>NHL RANK #{profile.off_rank}</div>
            </div>
          </div>
          <HalfRinkLightSvg contours={profile.off_contours} clipId={`lt-off-${profile.team}`} />
          <div className="cbar-wrap">
            <div className="cbar-grad" />
            <div className="cbar-labels">
              <span style={{ color: "#1d4ed8", fontWeight: 700 }}>−30% COLD</span>
              <span>−18%</span>
              <span>NHL AVG</span>
              <span>+18%</span>
              <span style={{ color: "#b91c1c", fontWeight: 700 }}>+30% HOT</span>
            </div>
          </div>
        </div>

        <div className="rink-panel">
          <div className="rink-head">
            <div>
              <div style={{ fontWeight: 700, fontSize: 14, letterSpacing: "0.02em" }}>5v5 DEFENSIVE THREAT</div>
              <div style={{ fontSize: 11, color: "var(--ink-soft)" }}>Blue = shot suppression (good defense)</div>
            </div>
            <div className="num" style={{ textAlign: "right" }}>
              <div
                style={{
                  fontSize: 20,
                  fontWeight: 700,
                  color: profile.def_rank <= 10 ? "var(--accent-blue)" : "var(--ink)",
                }}
              >
                {profile.def_index.toFixed(1)}
              </div>
              <div style={{ fontSize: 10, color: "var(--ink-faint)" }}>NHL RANK #{profile.def_rank}</div>
            </div>
          </div>
          <HalfRinkLightSvg contours={profile.def_contours} clipId={`lt-def-${profile.team}`} />
          <div className="cbar-wrap">
            <div className="cbar-grad" />
            <div className="cbar-labels">
              <span style={{ color: "#1d4ed8", fontWeight: 700 }}>−30% LOCKDOWN</span>
              <span>−18%</span>
              <span>NHL AVG</span>
              <span>+18%</span>
              <span style={{ color: "#b91c1c", fontWeight: 700 }}>+30% EXPOSED</span>
            </div>
          </div>
        </div>
      </div>

      {/* 4 vraies métriques spatiales 5v5 issues du Data Lake */}
      <div className="kpi-grid-4" style={{ marginTop: 14 }}>
        <div className="kpi-box">
          <div className="kpi-box-label">5v5 xGF / 60</div>
          <div className="kpi-box-val">{xgf60.toFixed(2)}</div>
          <div className="kpi-box-sub">Rank #{profile.off_rank} · Flurry-adjusted</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-box-label">5v5 xGA / 60</div>
          <div className="kpi-box-val">{xga60.toFixed(2)}</div>
          <div className="kpi-box-sub">Rank #{profile.def_rank} · Lower is better</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-box-label">5v5 Net xG / 60</div>
          <div
            className="kpi-box-val"
            style={{ color: net60 >= 0.15 ? "var(--accent-green)" : net60 <= -0.15 ? "var(--accent-red)" : "var(--ink)" }}
          >
            {net60 >= 0 ? "+" : ""}
            {net60.toFixed(2)}
          </div>
          <div className="kpi-box-sub">Overall Spatial Rank #{profile.net_rank}</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-box-label">5v5 OZ Shot Share</div>
          <div className="kpi-box-val">{profile.edge_oz_pct.value.toFixed(1)}%</div>
          <div className="kpi-box-sub">
            Rank #{profile.edge_oz_pct.rank} · {profile.edge_oz_pct.pct}th pct ({profile.gp} GP)
          </div>
        </div>
      </div>
    </CardFrame>
  );
}