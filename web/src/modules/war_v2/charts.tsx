import { ordinalV2, semanticStyle } from "./primitives";
import type { GoalieScatterV2, RapmRowV2, TrajectoryPointV2, WowyDumbbellV2 } from "./types";

/** 1. Trajectoire WAR 5 Ans avec anti-collision sur les creux locaux */
export function Trajectory5YSvg({ points, accent }: { points: TrajectoryPointV2[]; accent: string }) {
  const W = 460;
  const H = 166;
  const PL = 28;
  const PR = 68;
  const PT = 22;
  const PB = 24;

  const vals: number[] = [];
  for (const p of points) {
    if (p.war !== null) vals.push(p.war);
    if (p.p10 !== null && p.p10 !== undefined) vals.push(p.p10);
    if (p.p90 !== null && p.p90 !== undefined) vals.push(p.p90);
  }
  const rawMin = vals.length ? Math.min(...vals) : -1;
  const rawMax = vals.length ? Math.max(...vals) : 3;
  const pad = Math.max(0.65, (rawMax - rawMin) * 0.25);
  const minV = rawMin - pad;
  const maxV = rawMax + pad * 0.65;
  const span = Math.max(1.4, maxV - minV);

  const tx = (i: number) => PL + (i / Math.max(1, points.length - 1)) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minV) / span);

  const actual = points.map((p, i) => ({ i, war: p.war, proj: p.projected })).filter((x) => !x.proj && x.war !== null) as {
    i: number;
    war: number;
  }[];
  const proj = points.map((p, i) => ({ i, war: p.war })).filter((x) => x.i >= 2 && x.war !== null) as { i: number; war: number }[];

  const toPath = (arr: { i: number; war: number }[]) =>
    arr.map((p, idx) => `${idx === 0 ? "M" : "L"}${tx(p.i).toFixed(1)},${ty(p.war).toFixed(1)}`).join(" ");

  const curPt = points[2];
  const p27 = points[3];
  const p28 = points[4];
  const hasCone = curPt?.war !== null && p27?.p10 != null && p27?.p90 != null && p28?.p10 != null && p28?.p90 != null;
  const conePath = hasCone
    ? `M${tx(2).toFixed(1)},${ty(curPt.war!).toFixed(1)} L${tx(3).toFixed(1)},${ty(p27.p90!).toFixed(1)} L${tx(4).toFixed(1)},${ty(p28.p90!).toFixed(1)} L${tx(4).toFixed(1)},${ty(p28.p10!).toFixed(1)} L${tx(3).toFixed(1)},${ty(p27.p10!).toFixed(1)} Z`
    : "";

  const tiers = [
    { val: 6.0, label: "MVP" },
    { val: 4.0, label: "ALL-STAR" },
    { val: 2.0, label: "TOP-LINE" },
    { val: 0.0, label: "REPL" },
  ];

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="5-Year WAR Trajectory">
      <rect x={tx(2)} y={PT - 6} width={tx(4) - tx(2) + 12} height={H - PT - PB + 8} fill="#F8FAFC" rx="5" />
      {tiers
        .filter((t) => t.val >= minV + 0.15 && t.val <= maxV - 0.15)
        .map((t) => (
          <g key={t.label}>
            <line x1={PL} y1={ty(t.val)} x2={tx(4) + 14} y2={ty(t.val)} stroke="#CBD5E1" strokeDasharray="3 3" strokeWidth="1" />
            <text x={tx(4) + 18} y={ty(t.val) + 3} fontSize="8.5" fontWeight="700" fill="#64748B">
              {t.label}
            </text>
          </g>
        ))}

      {conePath && <path d={conePath} fill="#94A3B8" fillOpacity="0.2" />}
      {actual.length >= 2 && <path d={toPath(actual)} fill="none" stroke={accent} strokeWidth="2.8" strokeLinejoin="round" />}
      {proj.length >= 2 && <path d={toPath(proj)} fill="none" stroke="#64748B" strokeDasharray="4 3" strokeWidth="2" />}

      {points.map((p, i) => {
        const x = tx(i);
        const isCur = i === 2;
        const prevW = i > 0 ? points[i - 1].war : null;
        const nextW = i < points.length - 1 ? points[i + 1].war : null;
        const isValley = p.war !== null && prevW !== null && nextW !== null && p.war < prevW - 0.25 && p.war < nextW - 0.25;
        const lblOffsetY = isValley ? 16 : -10;

        return (
          <g key={p.season}>
            {p.war !== null && (
              <>
                <circle
                  cx={x}
                  cy={ty(p.war)}
                  r={isCur ? 5.2 : 3.8}
                  fill={p.projected ? "#FFFFFF" : accent}
                  stroke={p.projected ? "#64748B" : "#FFFFFF"}
                  strokeWidth={isCur ? 2 : 1.5}
                />
                <text x={x} y={ty(p.war) + lblOffsetY} textAnchor="middle" fontSize="10.5" fontWeight={isCur ? "800" : "700"} fill={p.projected ? "#475569" : "#0F172A"}>
                  {p.war >= 0 ? "+" : ""}
                  {p.war.toFixed(1)}
                </text>
              </>
            )}
            <text x={x} y={H - 5} textAnchor="middle" fontSize="9.5" fontWeight={isCur ? "800" : "600"} fill={isCur ? "#0F172A" : "#64748B"}>
              {p.season}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** 2. Season Shot Geography (C / W) */
export function RinkShotMapV2({
  shots,
  accent,
  clipId,
}: {
  shots: [number, number, number, number, number][];
  accent: string;
  clipId: string;
}) {
  const SCALE = 4;
  const PAD = 10;
  const sx = (y: number) => PAD + (y + 42.5) * SCALE;
  const sy = (x: number) => PAD + (100 - x) * SCALE;
  const boardsPath = "M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z";
  const misses = shots.filter((s) => s[3] === 0 && s[4] === 0);
  const sogs = shots.filter((s) => s[3] === 0 && s[4] === 1);
  const goals = shots.filter((s) => s[3] === 1);

  return (
    <svg width="100%" style={{ maxHeight: 330 }} viewBox="0 0 360 320" role="img" aria-label="Season Shot Geography">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
      </defs>
      <path d={boardsPath} fill="#F8FAFC" />
      <g clipPath={`url(#${clipId})`}>
        <line x1="10" y1={sy(89)} x2="350" y2={sy(89)} stroke="#DC2626" strokeWidth="1.2" opacity="0.35" />
        {[-22, 22].map((cyVal) => (
          <g key={cyVal} opacity="0.28">
            <circle cx={sx(cyVal)} cy={sy(69)} r={60} fill="none" stroke="#DC2626" strokeWidth="1.1" />
            <circle cx={sx(cyVal)} cy={sy(69)} r={2.8} fill="#DC2626" />
          </g>
        ))}
        <rect x={sx(-15)} y={sy(89)} width={30 * SCALE} height={20 * SCALE} fill="#EFF6FF" fillOpacity="0.45" stroke="#94A3B8" strokeDasharray="4 4" strokeWidth="1" />

        {misses.map(([x, y, xg], i) => (
          <circle key={`m-${i}`} cx={sx(y)} cy={sy(x)} r={Math.max(2.3, Math.min(6.5, 2 + Math.sqrt(Math.max(0.01, xg)) * 8))} fill="#FFFFFF" stroke="#94A3B8" strokeWidth="1" />
        ))}
        {sogs.map(([x, y, xg], i) => (
          <circle key={`s-${i}`} cx={sx(y)} cy={sy(x)} r={Math.max(2.8, Math.min(8.5, 2.3 + Math.sqrt(Math.max(0.01, xg)) * 9.5))} fill={accent} fillOpacity="0.48" stroke="#0F172A" strokeOpacity="0.35" strokeWidth="0.9" />
        ))}
        {goals.map(([x, y, xg], i) => (
          <g key={`g-${i}`}>
            <circle cx={sx(y)} cy={sy(x)} r={Math.max(4.6, Math.min(10, 4 + Math.sqrt(Math.max(0.02, xg)) * 9.5))} fill="#1D4ED8" stroke="#FFFFFF" strokeWidth="1.6" />
            <circle cx={sx(y)} cy={sy(x)} r={1.6} fill="#FFFFFF" />
          </g>
        ))}

        <path d={`M ${sx(-4)},${sy(89)} A 24,24 0 0 0 ${sx(4)},${sy(89)}`} fill="#BFDBFE" fillOpacity="0.65" stroke="#2563EB" strokeWidth="1.2" />
        <rect x={sx(-3)} y={sy(92.5)} width={6 * SCALE} height={3.5 * SCALE} rx={2} fill="#CBD5E1" stroke="#334155" strokeWidth="1.4" />
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#2563EB" strokeWidth="4.2" opacity="0.7" />
      </g>
      <path d={boardsPath} fill="none" stroke="#CBD5E1" strokeWidth="2.2" />
    </svg>
  );
}

/** 2B. Carte spatiale On-Ice 6 Zones pour Defenseurs (D) — facon HockeyViz / EDGE */
export function DefenseOnIceMapV2({
  zones,
  clipId,
}: {
  zones: Record<string, { sa: number; xga_60: number; lg_xga_60: number; delta_pct: number }>;
  clipId: string;
}) {
  const boardsPath = "M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z";
  const dFill = (deltaPct: number) => {
    if (deltaPct <= -12) return { bg: "#DBEAFE", fg: "#1D4ED8" };
    if (deltaPct <= -3) return { bg: "#CCFBF1", fg: "#0F766E" };
    if (deltaPct >= 12) return { bg: "#FEE2E2", fg: "#DC2626" };
    if (deltaPct >= 3) return { bg: "#FEF3C7", fg: "#B45309" };
    return { bg: "#F1F5F9", fg: "#475569" };
  };
  const sectors = [
    { key: "point", label: "POINT / LONG", x: 10, y: 204, w: 340, h: 104, cx: 180, cy: 256 },
    { key: "left_flank", label: "L-FLANK", x: 10, y: 46, w: 102, h: 158, cx: 61, cy: 132 },
    { key: "right_flank", label: "R-FLANK", x: 248, y: 46, w: 102, h: 158, cx: 299, cy: 132 },
    { key: "high_slot", label: "HIGH SLOT", x: 112, y: 146, w: 136, h: 58, cx: 180, cy: 175 },
    { key: "inner_slot", label: "INNER SLOT", x: 112, y: 95, w: 136, h: 51, cx: 180, cy: 120 },
    { key: "crease", label: "CREASE", x: 112, y: 46, w: 136, h: 49, cx: 180, cy: 70 },
  ];

  return (
    <svg width="100%" style={{ maxHeight: 330 }} viewBox="0 0 360 320" role="img" aria-label="On-Ice Defensive Zone Suppression">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
      </defs>
      <path d={boardsPath} fill="#F8FAFC" />
      <g clipPath={`url(#${clipId})`}>
        {sectors.map((s) => {
          const st = zones[s.key] ?? { sa: 0, xga_60: 0, lg_xga_60: 0, delta_pct: 0 };
          const c = dFill(st.delta_pct);
          return <rect key={s.key} x={s.x} y={s.y} width={s.w} height={s.h} fill={c.bg} stroke="#CBD5E1" strokeWidth="1.5" />;
        })}
        <rect x={168} y={32} width={24} height={14} rx={2} fill="#CBD5E1" stroke="#334155" strokeWidth="1.4" />
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#2563EB" strokeWidth="4.2" opacity="0.7" />
        {sectors.map((s) => {
          const st = zones[s.key] ?? { sa: 0, xga_60: 0, lg_xga_60: 0, delta_pct: 0 };
          const c = dFill(st.delta_pct);
          return (
            <g key={`${s.key}-t`}>
              <text x={s.cx} y={s.cy - 11} textAnchor="middle" fontSize="8" fontWeight="700" fill="#475569">
                {s.label}
              </text>
              <text x={s.cx} y={s.cy + 4} textAnchor="middle" fontSize="13.5" fontWeight="800" fill={c.fg}>
                {st.delta_pct >= 0 ? "+" : ""}{st.delta_pct.toFixed(0)}%
              </text>
              <text x={s.cx} y={s.cy + 16} textAnchor="middle" fontSize="8.2" fontWeight="700" fill="#475569">
                {st.xga_60.toFixed(2)}/60 · {st.sa}s
              </text>
            </g>
          );
        })}
      </g>
      <path d={boardsPath} fill="none" stroke="#94A3B8" strokeWidth="2.2" />
    </svg>
  );
}

/** 3. Goalie 6-Zone Save % sur glace claire */
export function GoalieZoneMapV2({
  zones,
  clipId,
}: {
  zones: Record<string, { sog: number; goals: number; sv_pct: number; lg_sv_pct: number; delta: number }>;
  clipId: string;
}) {
  const boardsPath = "M 10,310 L 10,122 A 112,112 0 0 1 122,10 L 238,10 A 112,112 0 0 1 350,122 L 350,310 Z";
  const zFill = (delta: number) => {
    if (delta >= 2.0) return { bg: "#DBEAFE", fg: "#1D4ED8" };
    if (delta >= 0.4) return { bg: "#CCFBF1", fg: "#0F766E" };
    if (delta <= -2.0) return { bg: "#FEE2E2", fg: "#DC2626" };
    if (delta <= -0.4) return { bg: "#FEF3C7", fg: "#B45309" };
    return { bg: "#F1F5F9", fg: "#475569" };
  };
  const sectors = [
    { key: "point", label: "POINT / LONG", x: 10, y: 204, w: 340, h: 104, cx: 180, cy: 256 },
    { key: "left_flank", label: "L-FLANK", x: 10, y: 46, w: 102, h: 158, cx: 61, cy: 132 },
    { key: "right_flank", label: "R-FLANK", x: 248, y: 46, w: 102, h: 158, cx: 299, cy: 132 },
    { key: "high_slot", label: "HIGH SLOT", x: 112, y: 146, w: 136, h: 58, cx: 180, cy: 175 },
    { key: "inner_slot", label: "INNER SLOT", x: 112, y: 95, w: 136, h: 51, cx: 180, cy: 120 },
    { key: "crease", label: "CREASE", x: 112, y: 46, w: 136, h: 49, cx: 180, cy: 70 },
  ];

  return (
    <svg width="100%" style={{ maxHeight: 330 }} viewBox="0 0 360 320" role="img" aria-label="6-Zone Save %">
      <defs>
        <clipPath id={clipId}>
          <path d={boardsPath} />
        </clipPath>
      </defs>
      <path d={boardsPath} fill="#F8FAFC" />
      <g clipPath={`url(#${clipId})`}>
        {sectors.map((s) => {
          const st = zones[s.key] ?? { sog: 0, goals: 0, sv_pct: 90, lg_sv_pct: 90, delta: 0 };
          const c = zFill(st.delta);
          return <rect key={s.key} x={s.x} y={s.y} width={s.w} height={s.h} fill={c.bg} stroke="#CBD5E1" strokeWidth="1.5" />;
        })}
        <rect x={168} y={32} width={24} height={14} rx={2} fill="#CBD5E1" stroke="#334155" strokeWidth="1.4" />
        <line x1="10" y1="307.5" x2="350" y2="307.5" stroke="#2563EB" strokeWidth="4.2" opacity="0.7" />
        {sectors.map((s) => {
          const st = zones[s.key] ?? { sog: 0, goals: 0, sv_pct: 90, lg_sv_pct: 90, delta: 0 };
          const c = zFill(st.delta);
          return (
            <g key={`${s.key}-t`}>
              <text x={s.cx} y={s.cy - 11} textAnchor="middle" fontSize="8" fontWeight="700" fill="#475569">
                {s.label}
              </text>
              <text x={s.cx} y={s.cy + 4} textAnchor="middle" fontSize="13.5" fontWeight="800" fill="#0F172A">
                {st.sv_pct.toFixed(1)}%
              </text>
              <text x={s.cx} y={s.cy + 16} textAnchor="middle" fontSize="8.5" fontWeight="700" fill={c.fg}>
                {st.delta >= 0 ? "+" : ""}
                {st.delta.toFixed(1)}% · {st.sog}s
              </text>
            </g>
          );
        })}
      </g>
      <path d={boardsPath} fill="none" stroke="#94A3B8" strokeWidth="2.2" />
    </svg>
  );
}

/** 4. Bayesian RAPM (±1 SE) */
export function RapmWhiskersV2({ rows }: { rows: RapmRowV2[] }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {rows.map((r) => {
        const isVol = r.key.startsWith("cf_") || r.key.startsWith("ca_");
        const maxAbs = isVol ? 12.0 : 0.55;
        const dec = isVol ? 1 : 2;
        const W = 180;
        const H = 20;
        const toX = (v: number) => Math.max(6, Math.min(W - 6, W / 2 + (v / maxAbs) * (W / 2 - 8)));
        const col = r.value >= 0 ? "#0D9488" : "#DC2626";
        return (
          <div key={r.key} style={{ display: "grid", gridTemplateColumns: "118px 1fr 94px", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 10.5, fontWeight: 700, color: "#334155" }}>{r.label}</span>
            <svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`}>
              <line x1={6} y1={H / 2} x2={W - 6} y2={H / 2} stroke="#E2E8F0" strokeWidth="2" />
              <line x1={W / 2} y1={2} x2={W / 2} y2={H - 2} stroke="#94A3B8" strokeDasharray="2 2" strokeWidth="1.2" />
              <line x1={toX(r.value - r.se)} y1={H / 2} x2={toX(r.value + r.se)} y2={H / 2} stroke={col} strokeWidth="4" strokeOpacity="0.35" strokeLinecap="round" />
              <circle cx={toX(r.value)} cy={H / 2} r={4.2} fill={col} stroke="#FFFFFF" strokeWidth="1.5" />
            </svg>
            <span style={{ textAlign: "right", fontSize: 10.5, fontWeight: 700, color: col }}>
              {r.value >= 0 ? "+" : ""}
              {r.value.toFixed(dec)}{" "}
              <span style={{ color: "#64748B", fontWeight: 500 }}>+/-{r.se.toFixed(dec)}</span>
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** 5. 5v5 WOWY Impact Dumbbell optimise 4:5 & 4:3 */
export function WowyDumbbellV2({ rows, shortLast }: { rows: WowyDumbbellV2[]; shortLast: string }) {
  if (!rows.length) {
    return <div style={{ fontSize: 11, color: "#64748B", padding: "10px 0" }}>No 5v5 pairing above 10 min</div>;
  }
  const W = 472;
  const rowH = 44;
  const PT = 22;
  const PB = 18;
  const H = PT + rows.length * rowH + PB;
  const PL = 112;
  const PR = 18;

  const vals: number[] = [42, 58];
  for (const r of rows) {
    vals.push(r.tog_xgf_pct);
    if (r.player_wo_xgf_pct !== null) vals.push(r.player_wo_xgf_pct);
    if (r.mate_wo_xgf_pct !== null) vals.push(r.mate_wo_xgf_pct);
  }
  const minX = Math.max(25, Math.floor((Math.min(...vals) - 4) / 5) * 5);
  const maxX = Math.min(75, Math.ceil((Math.max(...vals) + 4) / 5) * 5);
  const span = Math.max(15, maxX - minX);
  const tx = (v: number) => PL + ((Math.max(minX, Math.min(maxX, v)) - minX) / span) * (W - PL - PR);
  const ticks = [minX, 50, maxX].filter((v, i, a) => a.indexOf(v) === i);

  return (
    <svg width="100%" style={{ maxHeight: "100%", display: "block" }} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="5v5 WOWY Dumbbell">
      <g fontSize="9.5" fontWeight="700">
        <circle cx={PL + 5} cy={9} r={4.2} fill="#1D4ED8" />
        <text x={PL + 14} y={12} fill="#0F172A">TOGETHER</text>
        <circle cx={PL + 96} cy={9} r={4} fill="#0D9488" />
        <text x={PL + 105} y={12} fill="#0D9488">{shortLast.toUpperCase()} W/O</text>
        <circle cx={PL + 216} cy={9} r={4} fill="#D97706" />
        <text x={PL + 225} y={12} fill="#D97706">MATE W/O</text>
      </g>

      {ticks.map((tk) => (
        <g key={tk}>
          <line x1={tx(tk)} y1={PT} x2={tx(tk)} y2={H - PB} stroke={tk === 50 ? "#94A3B8" : "#E2E8F0"} strokeDasharray={tk === 50 ? "3 3" : undefined} strokeWidth={tk === 50 ? 1.3 : 1} />
          <text x={tx(tk)} y={H - 4} textAnchor="middle" fontSize="9.2" fontWeight="700" fill="#64748B">
            {tk}%
          </text>
        </g>
      ))}

      {rows.map((r, i) => {
        const cy = PT + i * rowH + rowH / 2;
        const xs = [r.tog_xgf_pct, r.player_wo_xgf_pct, r.mate_wo_xgf_pct].filter((v): v is number => v !== null).map(tx);
        return (
          <g key={r.mate_name}>
            {i > 0 && <line x1={0} y1={PT + i * rowH} x2={W} y2={PT + i * rowH} stroke="#F1F5F9" strokeWidth="1" />}
            <text x={2} y={cy - 2} fontSize="11.8" fontWeight="700" fill="#0F172A">w/ {r.mate_name}</text>
            <text x={2} y={cy + 11.5} fontSize="9.2" fontWeight="600" fill="#64748B">{r.tog_min}m · {r.tog_xgf_pct.toFixed(1)}%</text>
            <line x1={Math.min(...xs)} y1={cy} x2={Math.max(...xs)} y2={cy} stroke="#CBD5E1" strokeWidth="3.2" strokeLinecap="round" />

            {r.mate_wo_xgf_pct !== null && (
              <g>
                <circle cx={tx(r.mate_wo_xgf_pct)} cy={cy} r={4.6} fill="#D97706" stroke="#FFFFFF" strokeWidth="1.5" />
                <text x={tx(r.mate_wo_xgf_pct)} y={cy + r.mate_wo_offset_y} textAnchor="middle" fontSize="9.2" fontWeight="700" fill="#D97706">
                  {r.mate_wo_xgf_pct.toFixed(0)}%
                </text>
              </g>
            )}
            {r.player_wo_xgf_pct !== null && (
              <g>
                <circle cx={tx(r.player_wo_xgf_pct)} cy={cy} r={4.6} fill="#0D9488" stroke="#FFFFFF" strokeWidth="1.5" />
                <text x={tx(r.player_wo_xgf_pct)} y={cy + r.player_wo_offset_y} textAnchor="middle" fontSize="9.2" fontWeight="700" fill="#0D9488">
                  {r.player_wo_xgf_pct.toFixed(0)}%
                </text>
              </g>
            )}
            <circle cx={tx(r.tog_xgf_pct)} cy={cy} r={5.8} fill="#1D4ED8" stroke="#FFFFFF" strokeWidth="1.8" />
          </g>
        );
      })}
    </svg>
  );
}

/** 6. Usage Quadrant */
export function UsageQuadrantV2({ qocPct, ozPct, accent }: { qocPct: number; ozPct: number; accent: string }) {
  const S = 212;
  const P = 22;
  const inner = S - 2 * P;
  const px = P + 10 + ((Math.max(30, Math.min(75, ozPct)) - 30) / 45) * (inner - 20);
  const py = P + 16 + (1 - Math.max(2, Math.min(98, qocPct)) / 100) * (inner - 32);

  return (
    <svg width={S} height={S} style={{ maxHeight: "100%", maxWidth: "100%", display: "block" }} viewBox={`0 0 ${S} ${S}`} role="img" aria-label="Usage Quadrant">
      <rect x={P} y={P} width={inner} height={inner} rx="6" fill="#F8FAFC" stroke="#CBD5E1" strokeWidth="1.2" />
      <line x1={P} y1={S / 2} x2={S - P} y2={S / 2} stroke="#CBD5E1" strokeDasharray="3 3" />
      <line x1={S / 2} y1={P} x2={S / 2} y2={S - P} stroke="#CBD5E1" strokeDasharray="3 3" />
      <text x={P + 6} y={P + 13} fontSize="8.8" fontWeight="700" fill="#475569">SHUTDOWN</text>
      <text x={S - P - 6} y={P + 13} textAnchor="end" fontSize="8.8" fontWeight="800" fill="#1D4ED8">WORKHORSE</text>
      <text x={P + 6} y={S - P - 6} fontSize="8.8" fontWeight="600" fill="#64748B">DEPTH</text>
      <text x={S - P - 6} y={S - P - 6} textAnchor="end" fontSize="8.8" fontWeight="600" fill="#64748B">SHELTERED</text>
      <circle cx={px} cy={py} r={12} fill={accent} fillOpacity="0.2" />
      <circle cx={px} cy={py} r={5.8} fill={accent} stroke="#FFFFFF" strokeWidth="1.8" />
      <text x={S / 2} y={13} textAnchor="middle" fontSize="9.8" fontWeight="700" fill="#475569">QoC ({ordinalV2(qocPct)})</text>
      <text x={S / 2} y={S - 4} textAnchor="middle" fontSize="9.8" fontWeight="700" fill="#475569">OZ Start ({ozPct.toFixed(0)}%)</text>
    </svg>
  );
}

/** 7. Paysage Gardiens */
export function GoalieLandscapeV2({ points, targetPid, accent }: { points: GoalieScatterV2[]; targetPid: number; accent: string }) {
  const W = 440;
  const H = 300;
  const PL = 44;
  const PR = 16;
  const PT = 16;
  const PB = 34;

  const xs = points.map((p) => p.env_xga_60);
  const ys = points.map((p) => p.gsax_60);
  const minX = Math.min(2.1, ...(xs.length ? xs : [2.2])) - 0.1;
  const maxX = Math.max(3.4, ...(xs.length ? xs : [3.3])) + 0.1;
  const minY = Math.min(-0.8, ...(ys.length ? ys : [-0.6])) - 0.15;
  const maxY = Math.max(0.9, ...(ys.length ? ys : [0.8])) + 0.15;
  const medX = xs.length ? xs.slice().sort((a, b) => a - b)[Math.floor(xs.length / 2)] : 2.75;

  const tx = (v: number) => PL + ((v - minX) / Math.max(0.5, maxX - minX)) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minY) / Math.max(0.5, maxY - minY));
  const target = points.find((p) => p.pid === targetPid);

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="NHL Goalie Landscape">
      <rect x={PL} y={PT} width={W - PL - PR} height={H - PT - PB} fill="#F8FAFC" stroke="#E2E8F0" rx="5" />
      <line x1={PL} y1={ty(0)} x2={W - PR} y2={ty(0)} stroke="#94A3B8" strokeDasharray="3 3" />
      <line x1={tx(medX)} y1={PT} x2={tx(medX)} y2={H - PB} stroke="#94A3B8" strokeDasharray="3 3" />
      <text x={PL + 7} y={PT + 14} fontSize="8.5" fontWeight="700" fill="#64748B">SHELTERED &amp; STRONG</text>
      <text x={W - PR - 7} y={PT + 14} textAnchor="end" fontSize="8.5" fontWeight="800" fill="#1D4ED8">ELITE WALL (HARD ENV)</text>
      <text x={PL + 7} y={H - PB - 7} fontSize="8.5" fontWeight="700" fill="#DC2626">UNDERPERFORMING</text>
      <text x={W - PR - 7} y={H - PB - 7} textAnchor="end" fontSize="8.5" fontWeight="700" fill="#D97706">OVERWORKED</text>

      {points.filter((p) => p.pid !== targetPid).map((p) => (
        <circle key={p.pid} cx={tx(p.env_xga_60)} cy={ty(p.gsax_60)} r={Math.max(3, Math.min(6, 2.2 + Math.sqrt(p.xga) * 0.42))} fill="#94A3B8" fillOpacity="0.55" stroke="#FFFFFF" strokeWidth="0.8" />
      ))}

      {target && (
        <g>
          <circle cx={tx(target.env_xga_60)} cy={ty(target.gsax_60)} r={14} fill={accent} fillOpacity="0.2" />
          <circle cx={tx(target.env_xga_60)} cy={ty(target.gsax_60)} r={6.5} fill={accent} stroke="#FFFFFF" strokeWidth="2" />
          <text x={tx(target.env_xga_60)} y={Math.max(PT + 26, ty(target.gsax_60) - 12)} textAnchor="middle" fontSize="10.5" fontWeight="800" fill="#0F172A">
            {target.name.toUpperCase()} ({target.gsax_60 >= 0 ? "+" : ""}{target.gsax_60.toFixed(2)})
          </text>
        </g>
      )}
      <text x={PL - 5} y={ty(0) + 3} textAnchor="end" fontSize="9" fontWeight="700" fill="#64748B">0.0</text>
      <text x={PL + (W - PL - PR) / 2} y={H - 8} textAnchor="middle" fontSize="9.5" fontWeight="700" fill="#475569">FACED xGA / 60 (RIGHT = HARDER)</text>
    </svg>
  );
}

/** 8. Cumulative GSAx Game Log avec pastille finale anti-collision */
export function GoalieCumGsaxV2({ series, accent }: { series: [number, number][]; accent: string }) {
  const W = 440;
  const H = 200;
  const PL = 34;
  const PR = 14;
  const PT = 22;
  const PB = 22;
  const pts = series.length >= 2 ? series : [[1, 0], [2, 0]];
  const maxG = Math.max(2, pts[pts.length - 1][0]);
  const vals = pts.map((p) => p[1]).concat([0]);
  const minV = Math.min(...vals) - 1.5;
  const maxV = Math.max(...vals) + 1.5;
  const span = Math.max(2.6, maxV - minV);
  const tx = (g: number) => PL + ((g - 1) / Math.max(1, maxG - 1)) * (W - PL - PR);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - (v - minV) / span);
  const y0 = ty(0);
  const pathD = pts.map(([g, v], i) => `${i === 0 ? "M" : "L"}${tx(g).toFixed(1)},${ty(v).toFixed(1)}`).join(" ");
  const last = pts[pts.length - 1];
  const col = last[1] >= 0 ? "#0D9488" : "#DC2626";
  const bgCol = last[1] >= 0 ? "#F0FDFA" : "#FEF2F2";

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cumulative GSAx">
      <rect x={PL} y={PT} width={W - PL - PR} height={H - PT - PB} fill="#F8FAFC" stroke="#E2E8F0" rx="6" />
      <line x1={PL} y1={y0} x2={W - PR} y2={y0} stroke="#94A3B8" strokeDasharray="3 3" />
      <path d={pathD} fill="none" stroke={accent} strokeWidth="2.8" strokeLinejoin="round" />
      <circle cx={tx(last[0])} cy={ty(last[1])} r={5.2} fill={col} stroke="#FFFFFF" strokeWidth="1.8" />
      <rect x={W - PR - 84} y={PT + 6} width={78} height={20} rx={5} fill={bgCol} stroke={col} strokeOpacity="0.25" />
      <text x={W - PR - 45} y={PT + 19.5} textAnchor="middle" fontSize="10.5" fontWeight="800" fill={col}>
        {last[1] >= 0 ? "+" : ""}{last[1].toFixed(1)} GSAx
      </text>
      <text x={PL - 5} y={y0 + 3} textAnchor="end" fontSize="9" fontWeight="700" fill="#64748B">0.0</text>
      <text x={PL} y={H - 5} fontSize="9" fontWeight="700" fill="#64748B">G1</text>
      <text x={W - PR} y={H - 5} textAnchor="end" fontSize="9" fontWeight="700" fill="#64748B">G{maxG}</text>
    </svg>
  );
}

/** 9. Rolling 10-Game Form (axe dynamique adapte aux attaquants et defenseurs) */
export function Rolling10GV2({
  games,
  seaAvg,
  accent,
}: {
  games: [number, number, number, number][];
  seaAvg: number;
  accent: string;
}) {
  const W = 400;
  const H = 92;
  const PL = 28;
  const PR = 10;
  const PT = 14;
  const PB = 17;
  const list = games.length ? games : [[1, 0, 0, 0]];
  const maxVal = Math.max(0.32, seaAvg * 1.75, ...list.map((g) => g[1]));
  const slotW = (W - PL - PR) / Math.max(1, list.length);
  const barW = Math.min(24, slotW * 0.56);
  const ty = (v: number) => PT + (H - PT - PB) * (1 - Math.min(maxVal, v) / maxVal);
  const ySea = ty(seaAvg);
  const stGoal = semanticStyle(95);

  return (
    <svg width="100%" style={{ maxHeight: 122, display: "block" }} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Rolling 10-Game Form">
      <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke="#CBD5E1" />
      <line x1={PL} y1={ySea} x2={W - PR} y2={ySea} stroke="#64748B" strokeDasharray="3 3" />
      <text x={PL - 4} y={ySea + 3} textAnchor="end" fontSize="8.5" fontWeight="700" fill="#64748B">AVG</text>
      {list.map(([idx, ixg, gls], i) => {
        const cx = PL + (i + 0.5) * slotW;
        const yTop = ty(ixg);
        return (
          <g key={idx}>
            <rect x={cx - barW / 2} y={yTop} width={barW} height={Math.max(3, H - PB - yTop)} rx={3} fill={accent} fillOpacity={gls > 0 ? 0.9 : 0.35} />
            {gls > 0 && <circle cx={cx} cy={Math.max(7, yTop - 6)} r={4.2} fill={stGoal.fg} stroke="#FFFFFF" strokeWidth="1.2" />}
            <text x={cx} y={H - 4} textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#64748B">G{idx}</text>
          </g>
        );
      })}
    </svg>
  );
}