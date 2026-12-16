import type {
  GoalieScatterPoint,
  PlayerCardProfile,
  PlayerPillar,
  ShotTypeSplit,
  WowyRow,
} from "../../../types/artifacts";
import { ordinal, tierColor } from "../helpers";

export function DynamicTrajectoryConeSvg({
  prog,
  accent,
  gradId,
  isDark,
}: {
  prog: PlayerCardProfile["progression"];
  accent: string;
  gradId: string;
  isDark: boolean;
}) {
  const W = 460;
  const H = 166;
  const PL = 26;
  const PR = 72;
  const PT = 24;
  const PB = 22;

  const points: { idx: number; label: string; val: number | null; projected: boolean }[] = [
    { idx: 0, label: "24–25", val: prog.y24, projected: false },
    { idx: 1, label: "25–26", val: prog.y25, projected: false },
    { idx: 2, label: "26–27", val: prog.y26, projected: false },
    { idx: 3, label: "27–28P", val: prog.p27, projected: true },
    { idx: 4, label: "28–29P", val: prog.p28, projected: true },
  ];

  const validVals = points.map((p) => p.val).filter((v): v is number => v !== null);
  if (prog.p27_lo !== undefined) validVals.push(prog.p27_lo, prog.p27_hi ?? prog.p27);
  if (prog.p28_lo !== undefined) validVals.push(prog.p28_lo, prog.p28_hi ?? prog.p28);

  const rawMin = Math.min(...validVals);
  const rawMax = Math.max(...validVals);
  const pad = Math.max(0.65, (rawMax - rawMin) * 0.25);
  const minV = rawMin - pad;
  const maxV = rawMax + pad * 0.72;
  const span = Math.max(1.4, maxV - minV);

  const tx = (idx: number) => PL + (idx / 4) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minV) / span);

  const actualPts = points.filter((p) => !p.projected && p.val !== null) as { idx: number; val: number }[];
  const projPts = points.filter((p) => p.idx >= 2 && p.val !== null) as { idx: number; val: number }[];
  const toPath = (arr: { idx: number; val: number }[]) =>
    arr.map((p, i) => `${i === 0 ? "M" : "L"}${tx(p.idx).toFixed(1)},${ty(p.val).toFixed(1)}`).join(" ");

  const areaPath =
    actualPts.length >= 2
      ? `${toPath(actualPts)} L${tx(actualPts[actualPts.length - 1].idx).toFixed(1)},${(H - PB).toFixed(1)} L${tx(actualPts[0].idx).toFixed(1)},${(H - PB).toFixed(1)} Z`
      : "";

  const hasCone = prog.p27_lo !== undefined && prog.p28_lo !== undefined;
  const conePath = hasCone
    ? `M${tx(2).toFixed(1)},${ty(prog.y26).toFixed(1)} L${tx(3).toFixed(1)},${ty(prog.p27_hi!).toFixed(1)} L${tx(4).toFixed(1)},${ty(prog.p28_hi!).toFixed(1)} L${tx(4).toFixed(1)},${ty(prog.p28_lo!).toFixed(1)} L${tx(3).toFixed(1)},${ty(prog.p27_lo!).toFixed(1)} Z`
    : "";

  const tiers = [
    { val: 4.0, label: "ALL-STAR" },
    { val: 2.0, label: "TOP-LINE" },
    { val: 0.0, label: "REPL" },
  ];

  const inkCol = isDark ? "#fafafa" : "#09090b";
  const softCol = isDark ? "#a1a1aa" : "#71717a";
  const projBox = isDark ? "#131317" : "#f4f4f5";
  const gridCol = isDark ? "#242429" : "#d4d4d8";

  return (
    <svg className="traj-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="5-Year WAR Trajectory">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={accent} stopOpacity={isDark ? "0.34" : "0.26"} />
          <stop offset="100%" stopColor={accent} stopOpacity="0.02" />
        </linearGradient>
      </defs>

      <rect x={tx(2)} y={PT - 8} width={tx(4) - tx(2) + 14} height={H - PT - PB + 10} fill={projBox} rx={4} />

      {tiers
        .filter((t) => t.val >= minV + 0.15 && t.val <= maxV - 0.15)
        .map((t) => (
          <g key={t.label}>
            <line x1={PL} y1={ty(t.val)} x2={tx(4) + 16} y2={ty(t.val)} stroke={gridCol} strokeDasharray="3 3" strokeWidth={1.1} />
            <text x={tx(4) + 20} y={ty(t.val) + 3} fontSize="8.5" fontFamily="JetBrains Mono" fontWeight="700" fill={softCol}>
              {t.label}
            </text>
          </g>
        ))}

      {areaPath && <path d={areaPath} fill={`url(#${gradId})`} />}
      {conePath && <path d={conePath} fill="#a1a1aa" fillOpacity={isDark ? 0.15 : 0.16} />}
      {actualPts.length >= 2 && <path d={toPath(actualPts)} fill="none" stroke={accent} strokeWidth={3.1} strokeLinejoin="round" />}
      {projPts.length >= 2 && <path d={toPath(projPts)} fill="none" stroke={softCol} strokeDasharray="4 3" strokeWidth={2.1} strokeLinejoin="round" />}

      {points.map((p) => {
        const x = tx(p.idx);
        const isCur = p.idx === 2;
        return (
          <g key={p.label}>
            {p.val !== null && (
              <>
                <circle
                  cx={x}
                  cy={ty(p.val)}
                  r={isCur ? 5.5 : 4}
                  fill={p.projected ? (isDark ? "#0b0b0d" : "#ffffff") : accent}
                  stroke={p.projected ? softCol : "#ffffff"}
                  strokeWidth={isCur ? 2.1 : 1.5}
                />
                <text
                  x={x}
                  y={ty(p.val) - 10}
                  textAnchor="middle"
                  fontSize="11.5"
                  fontFamily="JetBrains Mono"
                  fontWeight={isCur ? "800" : "700"}
                  fill={p.projected ? softCol : inkCol}
                >
                  {p.val >= 0 ? "+" : ""}
                  {p.val.toFixed(1)}
                </text>
              </>
            )}
            <text
              x={x}
              y={H - 4}
              textAnchor="middle"
              fontSize="9.5"
              fontFamily="JetBrains Mono"
              fontWeight={isCur ? "700" : "600"}
              fill={isCur ? inkCol : softCol}
            >
              {p.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function Rolling10GpSvg({
  rolling,
  accent,
  isDark,
}: {
  rolling: NonNullable<PlayerCardProfile["rolling_10gp"]>;
  accent: string;
  isDark: boolean;
}) {
  const W = 400;
  const H = 96;
  const PL = 26;
  const PR = 10;
  const PT = 14;
  const PB = 17;
  const games = rolling.games.length ? rolling.games : [[1, 0, 0, 0]];
  const maxVal = Math.max(0.8, rolling.sea_ixg_pg * 1.6, ...games.map((g) => g[1]));
  const slotW = (W - PL - PR) / Math.max(1, games.length);
  const barW = Math.min(24, slotW * 0.58);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - Math.min(maxVal, v) / maxVal);
  const ySea = ty(rolling.sea_ixg_pg);
  const axisCol = isDark ? "#27272a" : "#d4d4d8";
  const lblCol = isDark ? "#a1a1aa" : "#71717a";

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Last 10 Games ixG Form">
      <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke={axisCol} strokeWidth={1} />
      <line x1={PL} y1={ySea} x2={W - PR} y2={ySea} stroke="#71717a" strokeDasharray="3 3" strokeWidth={1.1} />
      <text x={PL - 4} y={ySea + 3} textAnchor="end" fontSize="8" fontFamily="JetBrains Mono" fill={lblCol}>
        AVG
      </text>

      {games.map(([idx, ixg, gls], i) => {
        const cx = PL + (i + 0.5) * slotW;
        const yTop = ty(ixg);
        const hBar = Math.max(3, H - PB - yTop);
        return (
          <g key={idx}>
            <rect x={cx - barW / 2} y={yTop} width={barW} height={hBar} rx={2.5} fill={accent} fillOpacity={gls > 0 ? 0.94 : isDark ? 0.42 : 0.34} />
            {gls > 0 && (
              <>
                <circle cx={cx} cy={Math.max(8, yTop - 6)} r={4.6} fill="#10b981" stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={1.2} />
                {gls > 1 && (
                  <text x={cx} y={Math.max(10.5, yTop - 3.5)} textAnchor="middle" fontSize="6.8" fontFamily="JetBrains Mono" fontWeight="800" fill="#ffffff">
                    {gls}
                  </text>
                )}
              </>
            )}
            <text x={cx} y={H - 4} textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fill={lblCol}>
              G{idx}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function DualLayerRadarSvg({
  pillars,
  benchmark,
  accent,
  isDark,
  compact = false,
}: {
  pillars: PlayerPillar[];
  benchmark: number[];
  accent: string;
  isDark: boolean;
  compact?: boolean;
}) {
  const W = 380;
  const H = compact ? 214 : 258;
  const CX = W / 2;
  const CY = H / 2 + 3;
  const R = compact ? 75 : 92;

  const angleOf = (i: number) => -Math.PI / 2 + (i * 2 * Math.PI) / 6;
  const pt = (i: number, frac: number): [number, number] => [
    CX + R * frac * Math.cos(angleOf(i)),
    CY + R * frac * Math.sin(angleOf(i)),
  ];
  const polyPoints = (fracs: number[]) =>
    fracs
      .map((f, i) => {
        const [x, y] = pt(i, f);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  const vals = pillars.slice(0, 6).map((p) => (p.pct !== null && p.pct !== undefined ? Math.max(8, p.pct) / 100 : 0.5));
  const bench = (benchmark.length === 6 ? benchmark : [72, 68, 72, 70, 72, 65]).map((v) => Math.max(10, Math.min(99, v)) / 100);
  const ringBg = isDark ? "#121216" : "#f4f4f5";
  const gridCol = isDark ? "#242429" : "#e4e4e7";
  const midCol = isDark ? "#52525b" : "#a1a1aa";
  const lblCol = isDark ? "#d4d4d8" : "#3f3f46";
  const dotStroke = isDark ? "#0b0b0d" : "#ffffff";

  return (
    <svg width="100%" style={{ maxWidth: 370 }} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Dual-Layer 6-Axis Radar">
      {[1.0, 0.75, 0.5, 0.25].map((lv) => (
        <polygon
          key={lv}
          points={polyPoints([lv, lv, lv, lv, lv, lv])}
          fill={lv === 1.0 ? ringBg : "none"}
          stroke={lv === 0.5 ? midCol : gridCol}
          strokeDasharray={lv === 0.5 ? "3 3" : undefined}
          strokeWidth={1}
        />
      ))}

      <polygon points={polyPoints(bench)} fill="#a1a1aa" fillOpacity={0.14} stroke="#a1a1aa" strokeDasharray="4 3" strokeWidth={1.4} />
      <polygon points={polyPoints(vals)} fill={accent} fillOpacity={isDark ? 0.28 : 0.22} stroke={accent} strokeWidth={2.6} strokeLinejoin="round" />

      {pillars.slice(0, 6).map((p, i) => {
        const [ex, ey] = pt(i, 1.0);
        const [lx, ly] = pt(i, compact ? 1.29 : 1.25);
        const [vx, vy] = pt(i, vals[i]);
        const isNa = p.pct === null || p.pct === undefined;
        const col = isNa ? "#71717a" : tierColor(p.pct!);
        return (
          <g key={p.key}>
            <line x1={CX} y1={CY} x2={ex} y2={ey} stroke={gridCol} strokeWidth={1} />
            <text x={lx} y={ly - 3.5} textAnchor="middle" fontSize="9" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
              {p.short}
            </text>
            <text x={lx} y={ly + 9} textAnchor="middle" fontSize="11.5" fontFamily="JetBrains Mono" fontWeight="800" fill={col}>
              {isNa ? "N/A" : p.pct}
            </text>
            <circle cx={vx} cy={vy} r={4.2} fill={col} stroke={dotStroke} strokeWidth={1.5} />
          </g>
        );
      })}
    </svg>
  );
}

export function WowyDumbbellSvg({
  rows,
  shortLast,
  accent,
  isDark,
}: {
  rows: WowyRow[];
  shortLast: string;
  accent: string;
  isDark: boolean;
}) {
  if (!rows.length) {
    return <div style={{ fontSize: 11, color: "var(--c-ink-faint)", padding: "12px 0" }}>No 5v5 pairing ≥ 10 min</div>;
  }

  const W = 430;
  const rowH = 44;
  const PT = 22;
  const PB = 20;
  const H = PT + rows.length * rowH + PB;
  const PL = 92;
  const PR = 18;

  const allVals: number[] = [42, 58];
  for (const r of rows) {
    allVals.push(r.tog_xgf);
    if (r.p_wo_xgf !== null) allVals.push(r.p_wo_xgf);
    if (r.m_wo_xgf !== null) allVals.push(r.m_wo_xgf);
  }
  const minX = Math.max(25, Math.floor((Math.min(...allVals) - 4) / 5) * 5);
  const maxX = Math.min(75, Math.ceil((Math.max(...allVals) + 4) / 5) * 5);
  const span = Math.max(15, maxX - minX);
  const tx = (v: number) => PL + ((Math.max(minX, Math.min(maxX, v)) - minX) / span) * (W - PL - PR);

  const gridCol = isDark ? "#242429" : "#e4e4e7";
  const midCol = isDark ? "#52525b" : "#a1a1aa";
  const inkCol = isDark ? "#fafafa" : "#09090b";
  const softCol = isDark ? "#a1a1aa" : "#71717a";
  const pCol = isDark ? "#38bdf8" : "#0284c7";
  const mCol = isDark ? "#fbbf24" : "#d97706";
  const ticks = [minX, 50, maxX].filter((v, i, a) => a.indexOf(v) === i);

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="5v5 WOWY Dumbbell Matrix">
      <g fontSize="8.5" fontFamily="JetBrains Mono" fontWeight="700">
        <circle cx={PL + 5} cy={9} r={4.2} fill={accent} />
        <text x={PL + 13} y={12} fill={inkCol}>TOGETHER</text>

        <circle cx={PL + 88} cy={9} r={4} fill={pCol} />
        <text x={PL + 96} y={12} fill={pCol}>{shortLast.toUpperCase()} W/O</text>

        <circle cx={PL + 195} cy={9} r={4} fill={mCol} />
        <text x={PL + 203} y={12} fill={mCol}>MATE W/O</text>
      </g>

      {ticks.map((tk) => (
        <g key={tk}>
          <line x1={tx(tk)} y1={PT} x2={tx(tk)} y2={H - PB} stroke={tk === 50 ? midCol : gridCol} strokeDasharray={tk === 50 ? "3 3" : undefined} strokeWidth={tk === 50 ? 1.3 : 1} />
          <text x={tx(tk)} y={H - 5} textAnchor="middle" fontSize="8.5" fontFamily="JetBrains Mono" fontWeight="700" fill={softCol}>
            {tk}%
          </text>
        </g>
      ))}

      {rows.map((r, i) => {
        const cy = PT + i * rowH + rowH / 2;
        const pts = [r.tog_xgf, r.p_wo_xgf, r.m_wo_xgf].filter((v): v is number => v !== null);
        const xLo = tx(Math.min(...pts));
        const xHi = tx(Math.max(...pts));
        return (
          <g key={r.name}>
            {i > 0 && <line x1={0} y1={PT + i * rowH} x2={W} y2={PT + i * rowH} stroke={gridCol} strokeWidth={0.8} />}
            <text x={2} y={cy - 2} fontSize="11" fontFamily="Inter" fontWeight="700" fill={inkCol}>
              w/ {r.name}
            </text>
            <text x={2} y={cy + 11} fontSize="8.5" fontFamily="JetBrains Mono" fill={softCol}>
              {r.tog_min}m tog · {r.tog_xgf.toFixed(1)}%
            </text>

            <line x1={xLo} y1={cy} x2={xHi} y2={cy} stroke={isDark ? "#3f3f46" : "#d4d4d8"} strokeWidth={3} strokeLinecap="round" />

            {r.m_wo_xgf !== null && (
              <g>
                <circle cx={tx(r.m_wo_xgf)} cy={cy} r={4.8} fill={mCol} stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={1.4} />
                <text x={tx(r.m_wo_xgf)} y={cy + 15} textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fontWeight="700" fill={mCol}>
                  {r.m_wo_xgf.toFixed(0)}%
                </text>
              </g>
            )}

            {r.p_wo_xgf !== null && (
              <g>
                <circle cx={tx(r.p_wo_xgf)} cy={cy} r={4.8} fill={pCol} stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={1.4} />
                <text x={tx(r.p_wo_xgf)} y={cy - 9} textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fontWeight="700" fill={pCol}>
                  {r.p_wo_xgf.toFixed(0)}%
                </text>
              </g>
            )}

            <circle cx={tx(r.tog_xgf)} cy={cy} r={6} fill={accent} stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={1.8} />
          </g>
        );
      })}
    </svg>
  );
}

export function GoalieLandscapeScatterSvg({
  points,
  targetPid,
  accent,
  isDark,
}: {
  points: GoalieScatterPoint[];
  targetPid: number;
  accent: string;
  isDark: boolean;
}) {
  const W = 440;
  const H = 435;
  const PL = 46;
  const PR = 16;
  const PT = 22;
  const PB = 42;

  const xs = points.map((p) => p.env_xga_60);
  const ys = points.map((p) => p.gsax_60);
  const minX = Math.min(2.1, ...(xs.length ? xs : [2.2])) - 0.1;
  const maxX = Math.max(3.4, ...(xs.length ? xs : [3.3])) + 0.1;
  const minY = Math.min(-0.8, ...(ys.length ? ys : [-0.6])) - 0.15;
  const maxY = Math.max(0.9, ...(ys.length ? ys : [0.8])) + 0.15;
  const medX = xs.length ? xs.slice().sort((a, b) => a - b)[Math.floor(xs.length / 2)] : 2.75;

  const tx = (v: number) => PL + ((v - minX) / Math.max(0.5, maxX - minX)) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minY) / Math.max(0.5, maxY - minY));

  const gridCol = isDark ? "#24242b" : "#e4e4e7";
  const midCol = isDark ? "#71717a" : "#a1a1aa";
  const lblCol = isDark ? "#d4d4d8" : "#52525b";
  const target = points.find((p) => p.pid === targetPid);

  const yTicks = [-0.5, 0.0, 0.5].filter((v) => v >= minY + 0.05 && v <= maxY - 0.05);
  const xTicks = [2.2, 2.7, 3.2].filter((v) => v >= minX + 0.05 && v <= maxX - 0.05);

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="NHL Goalie Landscape Scatter">
      <rect x={PL} y={PT} width={W - PL - PR} height={H - PT - PB} fill={isDark ? "#060608" : "#f4f4f5"} stroke={gridCol} rx={5} />

      {yTicks.map((yt) => (
        <g key={`yt-${yt}`}>
          <line
            x1={PL}
            y1={ty(yt)}
            x2={W - PR}
            y2={ty(yt)}
            stroke={yt === 0 ? midCol : gridCol}
            strokeDasharray={yt === 0 ? "4 3" : "2 3"}
            strokeWidth={yt === 0 ? 1.4 : 0.9}
          />
          <text x={PL - 6} y={ty(yt) + 3.5} textAnchor="end" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
            {yt > 0 ? `+${yt.toFixed(1)}` : yt.toFixed(1)}
          </text>
        </g>
      ))}

      <line x1={tx(medX)} y1={PT} x2={tx(medX)} y2={H - PB} stroke={midCol} strokeDasharray="4 3" strokeWidth={1.3} />

      {xTicks.map((xt) => (
        <text key={`xt-${xt}`} x={tx(xt)} y={H - PB + 14} textAnchor="middle" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
          {xt.toFixed(1)}
        </text>
      ))}

      <text x={PL + 8} y={PT + 16} fontSize="9.5" fontFamily="JetBrains Mono" fontWeight="800" fill="#60a5fa">
        SHELTERED &amp; STRONG
      </text>
      <text x={W - PR - 8} y={PT + 16} textAnchor="end" fontSize="9.5" fontFamily="JetBrains Mono" fontWeight="800" fill="#34d399">
        ELITE WALL (HARD ENV)
      </text>
      <text x={PL + 8} y={H - PB - 8} fontSize="9.5" fontFamily="JetBrains Mono" fontWeight="700" fill="#f87171">
        UNDERPERFORMING
      </text>
      <text x={W - PR - 8} y={H - PB - 8} textAnchor="end" fontSize="9.5" fontFamily="JetBrains Mono" fontWeight="700" fill="#fbbf24">
        OVERWORKED
      </text>

      {points
        .filter((p) => p.pid !== targetPid)
        .map((p) => (
          <circle
            key={p.pid}
            cx={tx(p.env_xga_60)}
            cy={ty(p.gsax_60)}
            r={Math.max(3.6, Math.min(7, 2.5 + Math.sqrt(p.xga) * 0.48))}
            fill={isDark ? "#a1a1aa" : "#71717a"}
            fillOpacity={0.55}
            stroke={isDark ? "#0b0b0d" : "#ffffff"}
            strokeWidth={0.9}
          />
        ))}

      {target && (
        <g>
          <circle cx={tx(target.env_xga_60)} cy={ty(target.gsax_60)} r={17} fill={accent} fillOpacity={0.25} />
          <circle cx={tx(target.env_xga_60)} cy={ty(target.gsax_60)} r={7.5} fill={accent} stroke="#ffffff" strokeWidth={2.2} />
          <text
            x={tx(target.env_xga_60)}
            y={Math.max(PT + 30, ty(target.gsax_60) - 14)}
            textAnchor="middle"
            fontSize="11.5"
            fontFamily="JetBrains Mono"
            fontWeight="800"
            fill={isDark ? "#fafafa" : "#09090b"}
          >
            {target.name.toUpperCase()} ({target.gsax_60 >= 0 ? "+" : ""}{target.gsax_60.toFixed(2)})
          </text>
        </g>
      )}

      <text x={PL + (W - PL - PR) / 2} y={H - 8} textAnchor="middle" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
        FACED xGA / 60 (RIGHT = HARDER ENV) →
      </text>
      <text
        x={13}
        y={PT + (H - PT - PB) / 2}
        textAnchor="middle"
        fontSize="10"
        fontFamily="JetBrains Mono"
        fontWeight="700"
        fill={lblCol}
        transform={`rotate(-90, 13, ${PT + (H - PT - PB) / 2})`}
      >
        GSAx / 60 ↑
      </text>
    </svg>
  );
}

export function GoalieCumGsaxSvg({ series, accent, isDark }: { series: [number, number][]; accent: string; isDark: boolean }) {
  const W = 440;
  const H = 310;
  const PL = 38;
  const PR = 18;
  const PT = 24;
  const PB = 28;

  const pts = series.length >= 2 ? series : [[1, 0], [2, 0]];
  const maxG = Math.max(2, pts[pts.length - 1][0]);
  const vals = pts.map((p) => p[1]).concat([0]);
  const minV = Math.min(...vals) - 1.5;
  const maxV = Math.max(...vals) + 1.5;
  const span = Math.max(3.0, maxV - minV);

  const tx = (g: number) => PL + ((g - 1) / Math.max(1, maxG - 1)) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minV) / span);
  const y0 = ty(0);

  const pathD = pts.map(([g, v], i) => `${i === 0 ? "M" : "L"}${tx(g).toFixed(1)},${ty(v).toFixed(1)}`).join(" ");
  const areaD = `${pathD} L${tx(pts[pts.length - 1][0]).toFixed(1)},${y0.toFixed(1)} L${tx(pts[0][0]).toFixed(1)},${y0.toFixed(1)} Z`;
  const last = pts[pts.length - 1];
  const col = last[1] >= 0 ? (isDark ? "#34d399" : "#059669") : isDark ? "#f87171" : "#dc2626";
  const lblCol = isDark ? "#d4d4d8" : "#52525b";
  const gridCol = isDark ? "#24242b" : "#e4e4e7";

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cumulative GSAx game log">
      <rect x={PL} y={PT} width={W - PL - PR} height={H - PT - PB} fill={isDark ? "#060608" : "#f4f4f5"} stroke={gridCol} rx={5} />
      <line x1={PL} y1={y0} x2={W - PR} y2={y0} stroke={isDark ? "#71717a" : "#a1a1aa"} strokeDasharray="4 3" strokeWidth={1.3} />
      <text x={PL - 6} y={y0 + 3.5} textAnchor="end" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
        0.0
      </text>
      <path d={areaD} fill={accent} fillOpacity={isDark ? 0.2 : 0.14} />
      <path d={pathD} fill="none" stroke={accent} strokeWidth={3.2} strokeLinejoin="round" />
      <circle cx={tx(last[0])} cy={ty(last[1])} r={5.8} fill={col} stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={2} />
      <text
        x={Math.min(W - PR - 6, tx(last[0]))}
        y={Math.max(PT + 16, ty(last[1]) - 11)}
        textAnchor="end"
        fontSize="13"
        fontFamily="JetBrains Mono"
        fontWeight="800"
        fill={col}
      >
        {last[1] >= 0 ? "+" : ""}
        {last[1].toFixed(1)} GSAx
      </text>
      <text x={PL} y={H - 8} fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
        G1
      </text>
      <text x={W - PR} y={H - 8} textAnchor="end" fontSize="10" fontFamily="JetBrains Mono" fontWeight="700" fill={lblCol}>
        G{maxG} (CUMULATIVE GSAx)
      </text>
    </svg>
  );
}

export function BayesianWhisker({
  label,
  val,
  se,
  isDark,
  maxAbs = 0.55,
  decimals = 2,
}: {
  label: string;
  val: number;
  se: number;
  isDark: boolean;
  maxAbs?: number;
  decimals?: number;
}) {
  const W = 152;
  const H = 19;
  const toX = (v: number) => Math.max(4, Math.min(W - 4, W / 2 + (v / maxAbs) * (W / 2 - 6)));
  const xLo = toX(val - se);
  const xHi = toX(val + se);
  const xMid = toX(val);
  const col = val >= 0 ? (isDark ? "#34d399" : "#059669") : isDark ? "#f87171" : "#dc2626";

  return (
    <div className="bayes-row" style={{ gridTemplateColumns: "74px 1fr 86px" }}>
      <span className="num" style={{ fontSize: 10, fontWeight: 700, color: "var(--c-ink-soft)" }}>
        {label}
      </span>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
        <line x1={4} y1={H / 2} x2={W - 4} y2={H / 2} stroke={isDark ? "#242429" : "#e4e4e7"} strokeWidth={1.6} />
        <line x1={W / 2} y1={2} x2={W / 2} y2={H - 2} stroke={isDark ? "#52525b" : "#a1a1aa"} strokeDasharray="2 2" strokeWidth={1} />
        <line x1={xLo} y1={H / 2} x2={xHi} y2={H / 2} stroke={col} strokeWidth={3.6} strokeOpacity={0.4} strokeLinecap="round" />
        <circle cx={xMid} cy={H / 2} r={3.9} fill={col} stroke={isDark ? "#0b0b0d" : "#ffffff"} strokeWidth={1.4} />
      </svg>
      <span className="num" style={{ fontSize: 10, fontWeight: 700, textAlign: "right", color: col }}>
        {val >= 0 ? "+" : ""}
        {val.toFixed(decimals)} <span style={{ color: "var(--c-ink-faint)", fontWeight: 500 }}>±{se.toFixed(decimals)}</span>
      </span>
    </div>
  );
}

export function UsageQuadrantSvg({ qocPct, ozPct, accent, isDark }: { qocPct: number; ozPct: number; accent: string; isDark: boolean }) {
  const S = 152;
  const P = 14;
  const inner = S - 2 * P;
  const px = P + 10 + ((Math.max(30, Math.min(75, ozPct)) - 30) / 45) * (inner - 20);
  const py = P + 15 + (1 - Math.max(2, Math.min(98, qocPct)) / 100) * (inner - 30);

  return (
    <svg width={S} height={S} viewBox={`0 0 ${S} ${S}`} role="img" aria-label="Deployment Usage Quadrant">
      <rect x={P} y={P} width={inner} height={inner} rx={5} fill={isDark ? "#060608" : "#f4f4f5"} stroke={isDark ? "#242429" : "#d4d4d8"} strokeWidth={1.2} />
      <line x1={P} y1={S / 2} x2={S - P} y2={S / 2} stroke={isDark ? "#3f3f46" : "#d4d4d8"} strokeDasharray="3 2" strokeWidth={1} />
      <line x1={S / 2} y1={P} x2={S / 2} y2={S - P} stroke={isDark ? "#3f3f46" : "#d4d4d8"} strokeDasharray="3 2" strokeWidth={1} />

      <text x={P + 4} y={P + 9} fontSize="6.8" fontFamily="JetBrains Mono" fontWeight="700" fill="#a1a1aa">SHUTDOWN</text>
      <text x={S - P - 4} y={P + 9} textAnchor="end" fontSize="6.8" fontFamily="JetBrains Mono" fontWeight="700" fill="#34d399">WORKHORSE</text>
      <text x={P + 4} y={S - P - 4} fontSize="6.8" fontFamily="JetBrains Mono" fill="#71717a">DEPTH</text>
      <text x={S - P - 4} y={S - P - 4} textAnchor="end" fontSize="6.8" fontFamily="JetBrains Mono" fill="#71717a">SHELTERED</text>

      <circle cx={px} cy={py} r={10} fill={accent} fillOpacity={0.25} />
      <circle cx={px} cy={py} r={5} fill={accent} stroke="#ffffff" strokeWidth={1.6} />

      <text x={S / 2} y={S - 2} textAnchor="middle" fontSize="7.5" fontFamily="JetBrains Mono" fontWeight="700" fill={isDark ? "#a1a1aa" : "#52525b"}>
        OZ ({ozPct.toFixed(0)}%) →
      </text>
      <text x={S / 2} y={9} textAnchor="middle" fontSize="7.5" fontFamily="JetBrains Mono" fontWeight="700" fill={isDark ? "#a1a1aa" : "#52525b"}>
        ↑ QoC ({ordinal(qocPct)})
      </text>
    </svg>
  );
}

export function ShotTypeBar({ label, st, accent }: { label: string; st: ShotTypeSplit; accent: string }) {
  return (
    <div style={{ marginTop: 6 }}>
      <div className="v9-cell-lbl">{label}</div>
      <div className="shot-dna-bar" style={{ background: "var(--c-track)" }}>
        <div style={{ width: `${st.wrist}%`, background: accent }} />
        <div style={{ width: `${st.snap}%`, background: "#3b82f6" }} />
        <div style={{ width: `${st.slap}%`, background: "#f59e0b" }} />
        <div style={{ width: `${st.other}%`, background: "#71717a" }} />
      </div>
      <div className="shot-dna-legend" style={{ color: "var(--c-ink-soft)" }}>
        <span>WRIST {st.wrist}%</span>
        <span>SNAP {st.snap}%</span>
        <span>SLAP {st.slap}%</span>
        <span>TIP/OTH {st.other}%</span>
      </div>
    </div>
  );
}

export function CalibratedZoneBar({ label, svPct, lgAvg }: { label: string; svPct: number; lgAvg: number }) {
  const delta = svPct - lgAvg;
  const col = delta >= 1.2 ? "#10b981" : delta >= -0.8 ? "#3b82f6" : "#ef4444";
  const posPct = Math.max(8, Math.min(94, 50 + (delta / 8.0) * 45));
  return (
    <div className="v9-split-row" style={{ gridTemplateColumns: "74px 1fr 102px", marginBottom: 6 }}>
      <span className="num" style={{ fontSize: 10, fontWeight: 700, color: "var(--c-ink-soft)" }}>{label}</span>
      <div className="v9-bar-track" style={{ height: 10 }}>
        <div className="v9-bar-tick" style={{ left: "50%", background: "rgba(161,161,170,0.5)" }} />
        <div className="v9-bar-fill" style={{ width: `${posPct}%`, background: col }} />
      </div>
      <span className="num" style={{ textAlign: "right", fontWeight: 700, fontSize: 10.5, color: col }}>
        {svPct.toFixed(1)}%{" "}
        <span style={{ color: "var(--c-ink-faint)", fontWeight: 500 }}>({delta >= 0 ? "+" : ""}{delta.toFixed(1)})</span>
      </span>
    </div>
  );
}

export function OnIceSplitBar({ label, pct }: { label: string; pct: number }) {
  const col = pct >= 53 ? "#10b981" : pct <= 47 ? "#ef4444" : "#3b82f6";
  return (
    <div className="v9-split-row" style={{ gridTemplateColumns: "92px 1fr 48px" }}>
      <span className="num" style={{ fontSize: 9.8, fontWeight: 700, color: "var(--c-ink-soft)" }}>{label}</span>
      <div className="v9-bar-track" style={{ height: 9 }}>
        <div className="v9-bar-tick" style={{ left: "50%", background: "rgba(161,161,170,0.5)" }} />
        <div className="v9-bar-fill" style={{ width: `${Math.max(5, Math.min(98, pct))}%`, background: col }} />
      </div>
      <span className="num" style={{ textAlign: "right", fontWeight: 700, fontSize: 10.5, color: col }}>{pct.toFixed(1)}%</span>
    </div>
  );
}