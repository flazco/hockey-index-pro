import type { GoalieZoneStat } from "../../../types/artifacts";
import { zoneFill } from "../helpers";

/**
 * Patinoire Glace Claire Adoucie (teinte givrée #E6EDF3 -> #D6E0EA) :
 * évite l'effet « projecteur blanc pur » sur fond Carbon Black tout en gardant
 * une lisibilité maximale sur les buts, Shots on Goal et zones gardien.
 */
export function SkaterShotMapSvg({
  shots,
  accent,
  clipId,
  isDark,
  maxH = 370,
}: {
  shots: [number, number, number, number, number][];
  accent: string;
  clipId: string;
  isDark: boolean;
  maxH?: number;
}) {
  const SCALE = 4;
  const PAD = 10;
  const sx = (y: number) => PAD + (y + 42.5) * SCALE;
  const sy = (x: number) => PAD + (100 - x) * SCALE;
  const boardsPath = `M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z`;

  const misses = shots.filter((s) => s[3] === 0 && s[4] === 0);
  const sogs = shots.filter((s) => s[3] === 0 && s[4] === 1);
  const goals = shots.filter((s) => s[3] === 1);

  return (
    <svg className="rink-svg" style={{ maxHeight: maxH }} viewBox="0 0 360 320" role="img" aria-label="Skater shot geography">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
        <radialGradient id={`${clipId}-ice`} cx="50%" cy="22%" r="78%">
          <stop offset="0%" stopColor={isDark ? "#e6edf3" : "#f8fafc"} />
          <stop offset="100%" stopColor={isDark ? "#d3dde7" : "#e8eff7"} />
        </radialGradient>
        <filter id={`${clipId}-blur`} x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="8" />
        </filter>
      </defs>

      <path d={boardsPath} fill={`url(#${clipId}-ice)`} />

      <g clipPath={`url(#${clipId})`}>
        <g filter={`url(#${clipId}-blur)`} opacity="0.24">
          {sogs.concat(goals).map(([x, y, xg], i) => (
            <circle key={`h-${i}`} cx={sx(y)} cy={sy(x)} r={10 + Math.sqrt(Math.max(0.01, xg)) * 26} fill={accent} />
          ))}
        </g>

        <line x1="10" y1={sy(89)} x2="350" y2={sy(89)} stroke="#b91c1c" strokeWidth="1.4" opacity="0.45" />
        <line x1={sx(-11)} y1={sy(89)} x2={sx(-14)} y2={sy(100)} stroke="#b91c1c" strokeWidth="1.1" opacity="0.35" />
        <line x1={sx(11)} y1={sy(89)} x2={sx(14)} y2={sy(100)} stroke="#b91c1c" strokeWidth="1.1" opacity="0.35" />

        {[-22, 22].map((cyVal) => (
          <g key={cyVal} opacity="0.34">
            <circle cx={sx(cyVal)} cy={sy(69)} r={60} fill="none" stroke="#b91c1c" strokeWidth="1.2" />
            <circle cx={sx(cyVal)} cy={sy(69)} r={3} fill="#b91c1c" />
          </g>
        ))}

        <rect x={sx(-15)} y={sy(89)} width={30 * SCALE} height={20 * SCALE} fill="none" stroke="#64748b" strokeDasharray="4 4" strokeWidth="1" opacity="0.7" />

        {misses.map(([x, y, xg], i) => (
          <circle
            key={`m-${i}`}
            cx={sx(y)}
            cy={sy(x)}
            r={Math.max(2.4, Math.min(7, 2.0 + Math.sqrt(Math.max(0.01, xg)) * 8.5))}
            fill="#f1f5f9"
            fillOpacity={0.75}
            stroke="#64748b"
            strokeWidth={1}
          />
        ))}
        {sogs.map(([x, y, xg], i) => (
          <circle
            key={`s-${i}`}
            cx={sx(y)}
            cy={sy(x)}
            r={Math.max(2.8, Math.min(9, 2.3 + Math.sqrt(Math.max(0.01, xg)) * 10))}
            fill={accent}
            fillOpacity={0.55}
            stroke="#18181b"
            strokeOpacity={0.45}
            strokeWidth={0.9}
          />
        ))}
        {goals.map(([x, y, xg], i) => {
          const r = Math.max(4.6, Math.min(10.5, 3.9 + Math.sqrt(Math.max(0.02, xg)) * 10));
          return (
            <g key={`g-${i}`}>
              <circle cx={sx(y)} cy={sy(x)} r={r} fill="#059669" stroke="#09090b" strokeWidth={1.6} />
              <circle cx={sx(y)} cy={sy(x)} r={1.8} fill="#ffffff" />
            </g>
          );
        })}

        <path d={`M ${sx(-4)},${sy(89)} A 24,24 0 0 0 ${sx(4)},${sy(89)}`} fill="#60a5fa" fillOpacity="0.52" stroke="#1d4ed8" strokeWidth="1.3" />
        <rect x={sx(-3)} y={sy(92.5)} width={6 * SCALE} height={3.5 * SCALE} rx={2} fill="#cbd5e1" stroke="#09090b" strokeWidth="1.5" />
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#2563eb" strokeWidth="4.8" opacity="0.82" />
      </g>

      <path d={boardsPath} fill="none" stroke={isDark ? "#52525b" : "#18181b"} strokeWidth="2.3" />
    </svg>
  );
}

export function GoalieZoneMapSvg({
  zones,
  clipId,
  isDark,
  maxH = 365,
}: {
  zones: Record<string, GoalieZoneStat>;
  clipId: string;
  isDark: boolean;
  maxH?: number;
}) {
  const boardsPath = `M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z`;
  const zDef = (k: string): GoalieZoneStat =>
    zones[k] ?? { sog: 0, goals: 0, sv_pct: 90.0, lg_sv_pct: 90.0, delta: 0.0 };

  const sectors = [
    { key: "point", label: "POINT / LONG", x: 10, y: 204, w: 340, h: 104, cx: 180, cy: 256 },
    { key: "left_flank", label: "L-FLANK", x: 10, y: 46, w: 102, h: 158, cx: 61, cy: 132 },
    { key: "right_flank", label: "R-FLANK", x: 248, y: 46, w: 102, h: 158, cx: 299, cy: 132 },
    { key: "high_slot", label: "HIGH SLOT", x: 112, y: 146, w: 136, h: 58, cx: 180, cy: 175 },
    { key: "inner_slot", label: "INNER SLOT", x: 112, y: 95, w: 136, h: 51, cx: 180, cy: 120 },
    { key: "crease", label: "CREASE", x: 112, y: 46, w: 136, h: 49, cx: 180, cy: 70 },
  ];

  return (
    <svg className="rink-svg" style={{ maxHeight: maxH }} viewBox="0 0 360 320" role="img" aria-label="Goalie 6-zone save %">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
      </defs>

      <path d={boardsPath} fill={isDark ? "#e2e9f0" : "#f8fafc"} />

      <g clipPath={`url(#${clipId})`}>
        {sectors.map((s) => {
          const st = zDef(s.key);
          const col = zoneFill(st.delta);
          return <rect key={s.key} x={s.x} y={s.y} width={s.w} height={s.h} fill={col.fill} stroke={isDark ? "#e2e9f0" : "#ffffff"} strokeWidth={2.2} />;
        })}

        <line x1="10" y1={46} x2="350" y2={46} stroke="#b91c1c" strokeWidth="1.4" opacity="0.45" />
        <rect x={168} y={32} width={24} height={14} rx={2} fill="#cbd5e1" stroke="#09090b" strokeWidth="1.5" />
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#2563eb" strokeWidth="4.8" opacity="0.82" />

        {sectors.map((s) => {
          const st = zDef(s.key);
          const col = zoneFill(st.delta);
          return (
            <g key={`${s.key}-txt`}>
              <text x={s.cx} y={s.cy - 11} textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fontWeight="700" fill="#27272a">
                {s.label}
              </text>
              <text x={s.cx} y={s.cy + 4} textAnchor="middle" fontSize="13.5" fontFamily="JetBrains Mono" fontWeight="800" fill="#09090b">
                {st.sv_pct.toFixed(1)}%
              </text>
              <text x={s.cx} y={s.cy + 16} textAnchor="middle" fontSize="8.5" fontFamily="JetBrains Mono" fontWeight="700" fill={col.text}>
                {st.delta >= 0 ? "+" : ""}
                {st.delta.toFixed(1)}% · {st.sog}s
              </text>
            </g>
          );
        })}
      </g>

      <path d={boardsPath} fill="none" stroke={isDark ? "#52525b" : "#18181b"} strokeWidth="2.3" />
    </svg>
  );
}