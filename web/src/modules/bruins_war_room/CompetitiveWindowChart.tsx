import { useEffect, useMemo, useRef, useState } from "react";

export interface TeamTrajectoryPoint {
  season: string;
  war: number;
  projected: boolean;
  activeCount?: number;
}

interface CompetitiveWindowChartProps {
  data: TeamTrajectoryPoint[];
  mode: "all" | "signed";
  onModeChange: (m: "all" | "signed") => void;
  totalCount: number;
}

const fmtWar = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}`;

export function CompetitiveWindowChart({
  data,
  mode,
  onModeChange,
  totalCount,
}: CompetitiveWindowChartProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(640);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => setWidth(Math.max(320, Math.round(el.clientWidth)));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const height = 216;
  const padL = 42;
  const padR = 26;
  const padT = 22;
  const padB = 34;

  const { yMin, yMax, ticks, lastActualIdx } = useMemo(() => {
    const vals = data.map((d) => d.war);
    const rawMin = Math.min(0, ...(vals.length ? vals : [0])) - 4;
    const rawMax = Math.max(34, ...(vals.length ? vals : [34])) + 6;
    const lo = Math.floor(rawMin / 10) * 10;
    const hi = Math.ceil(rawMax / 10) * 10;
    const t: number[] = [];
    for (let v = lo; v <= hi; v += 10) t.push(v);
    let lastAct = 0;
    data.forEach((d, idx) => {
      if (!d.projected) lastAct = idx;
    });
    return { yMin: lo, yMax: hi, ticks: t, lastActualIdx: lastAct };
  }, [data]);

  const innerW = Math.max(120, width - padL - padR);
  const innerH = height - padT - padB;
  const xAt = (i: number) => padL + (data.length > 1 ? (i / (data.length - 1)) * innerW : innerW / 2);
  const yAt = (v: number) => padT + ((yMax - v) / Math.max(1, yMax - yMin)) * innerH;

  const actualPts = data.map((d, i) => ({ ...d, i })).filter((d) => !d.projected);
  const projPts = data.map((d, i) => ({ ...d, i })).filter((d) => d.i >= lastActualIdx);

  const solidPath = actualPts.map((p, k) => `${k === 0 ? "M" : "L"}${xAt(p.i).toFixed(1)},${yAt(p.war).toFixed(1)}`).join(" ");
  const areaPath =
    actualPts.length > 1
      ? `${solidPath} L${xAt(actualPts[actualPts.length - 1].i).toFixed(1)},${yAt(yMin).toFixed(1)} L${xAt(actualPts[0].i).toFixed(1)},${yAt(yMin).toFixed(1)} Z`
      : "";

  const dashedPath =
    projPts.length > 1
      ? projPts.map((p, k) => `${k === 0 ? "M" : "L"}${xAt(p.i).toFixed(1)},${yAt(p.war).toFixed(1)}`).join(" ")
      : "";

  // Cone P10-P90 sur les saisons projetees (ecart croissant par annee de projection)
  const conePath = useMemo(() => {
    if (projPts.length < 2) return "";
    const upper = projPts.map((p, step) => {
      const spread = step === 0 ? 0 : step === 1 ? 3.8 : 5.8;
      return `${step === 0 ? "M" : "L"}${xAt(p.i).toFixed(1)},${yAt(p.war + spread).toFixed(1)}`;
    });
    const lower = [...projPts].reverse().map((p, rIdx) => {
      const step = projPts.length - 1 - rIdx;
      const spread = step === 0 ? 0 : step === 1 ? 3.8 : 5.8;
      return `L${xAt(p.i).toFixed(1)},${yAt(p.war - spread).toFixed(1)}`;
    });
    return `${upper.join(" ")} ${lower.join(" ")} Z`;
  }, [projPts, width, yMin, yMax]);

  const activePoint = hoverIdx != null ? data[hoverIdx] : null;
  const prevPoint = hoverIdx != null && hoverIdx > 0 ? data[hoverIdx - 1] : null;
  const yoyDelta = activePoint && prevPoint ? activePoint.war - prevPoint.war : null;
  const estPts = activePoint ? Math.round(52 + activePoint.war * 1.55) : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="bwr-panel-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="bwr-panel-title" style={{ letterSpacing: "0.06em" }}>
            BOS COMPETITIVE WINDOW {"\u00b7"} 5-YEAR WAR TRAJECTORY
          </div>
          <div className="bwr-panel-sub">
            {mode === "all"
              ? `Aggregated age-curve projection across ${totalCount} Bruins (P10\u2013P90 band)`
              : "Under-contract players only (highlights upcoming UFA departures)"}
          </div>
        </div>
        <div className="bwr-toggle-group">
          <button
            type="button"
            className={`bwr-toggle-btn ${mode === "all" ? "active" : ""}`}
            onClick={() => onModeChange("all")}
          >
            Full Roster
          </button>
          <button
            type="button"
            className={`bwr-toggle-btn ${mode === "signed" ? "active" : ""}`}
            onClick={() => onModeChange("signed")}
          >
            Under Contract
          </button>
        </div>
      </div>

      <div
        ref={wrapRef}
        style={{ position: "relative", width: "100%", height }}
        onMouseLeave={() => setHoverIdx(null)}
      >
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ display: "block", overflow: "visible" }}>
          <defs>
            <linearGradient id="fzGoldArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#FFB81C" stopOpacity="0.20" />
              <stop offset="100%" stopColor="#FFB81C" stopOpacity="0.00" />
            </linearGradient>
            <linearGradient id="fzBrownCone" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#5E341D" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#B87D56" stopOpacity="0.26" />
            </linearGradient>
          </defs>

          {/* Zone projetee legerement teintee */}
          {data.length > 1 && lastActualIdx < data.length - 1 && (
            <rect
              x={xAt(lastActualIdx)}
              y={padT}
              width={xAt(data.length - 1) - xAt(lastActualIdx)}
              height={innerH}
              fill="rgba(94, 52, 29, 0.08)"
            />
          )}

          {/* Grille horizontale propre (paliers de 10) */}
          {ticks.map((val) => {
            const y = yAt(val);
            const isZero = val === 0;
            return (
              <g key={val}>
                <line
                  x1={padL}
                  x2={width - padR}
                  y1={y}
                  y2={y}
                  stroke={isZero ? "rgba(255,255,255,0.14)" : "rgba(255,255,255,0.06)"}
                  strokeWidth={1}
                />
                <text
                  x={padL - 10}
                  y={y + 3.5}
                  textAnchor="end"
                  fill="#6E6E6E"
                  fontSize={10}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {val > 0 ? `+${val}` : val}
                </text>
              </g>
            );
          })}

          {/* Reperes NHL : Contender (+30) & Playoff Cut (+20) */}
          {[
            { val: 30, label: "CONTENDER", col: "rgba(255, 184, 28, 0.42)" },
            { val: 20, label: "PLAYOFF CUT", col: "rgba(184, 125, 86, 0.45)" },
          ].map((ref) =>
            ref.val >= yMin && ref.val <= yMax ? (
              <g key={ref.label}>
                <line
                  x1={padL}
                  x2={width - padR}
                  y1={yAt(ref.val)}
                  y2={yAt(ref.val)}
                  stroke={ref.col}
                  strokeWidth={1}
                  strokeDasharray="3 4"
                />
                <text
                  x={width - padR}
                  y={yAt(ref.val) - 4}
                  textAnchor="end"
                  fill={ref.col}
                  fontSize={8.5}
                  fontWeight={700}
                  fontFamily="JetBrains Mono, monospace"
                  letterSpacing="0.08em"
                >
                  {ref.label}
                </text>
              </g>
            ) : null
          )}

          {/* Separateur vertical Saison en cours */}
          {data[lastActualIdx] && (
            <g>
              <line
                x1={xAt(lastActualIdx)}
                x2={xAt(lastActualIdx)}
                y1={padT}
                y2={padT + innerH}
                stroke="rgba(255, 255, 255, 0.16)"
                strokeWidth={1}
                strokeDasharray="2 3"
              />
              <text
                x={xAt(lastActualIdx)}
                y={padT - 7}
                textAnchor="middle"
                fill="#A6A6A6"
                fontSize={8.5}
                fontWeight={700}
                fontFamily="JetBrains Mono, monospace"
                letterSpacing="0.08em"
              >
                CURRENT
              </text>
            </g>
          )}

          {/* Aire realisee + Cone P10-P90 projete */}
          {areaPath && <path d={areaPath} fill="url(#fzGoldArea)" />}
          {conePath && <path d={conePath} fill="url(#fzBrownCone)" />}

          {/* Courbes fines 2px */}
          {solidPath && (
            <path d={solidPath} fill="none" stroke="#FFB81C" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
          )}
          {dashedPath && (
            <path
              d={dashedPath}
              fill="none"
              stroke="#B87D56"
              strokeWidth={2}
              strokeDasharray="5 4"
              strokeLinecap="round"
            />
          )}

          {/* Crosshair au survol */}
          {hoverIdx != null && data[hoverIdx] && (
            <line
              x1={xAt(hoverIdx)}
              x2={xAt(hoverIdx)}
              y1={padT}
              y2={padT + innerH}
              stroke="rgba(255, 184, 28, 0.45)"
              strokeWidth={1}
            />
          )}

          {/* Points & labels nets */}
          {data.map((d, i) => {
            const cx = xAt(i);
            const cy = yAt(d.war);
            const isHover = hoverIdx === i;
            const strokeCol = d.projected ? "#B87D56" : "#FFB81C";
            return (
              <g
                key={d.season}
                style={{ cursor: "pointer" }}
                onMouseEnter={() => setHoverIdx(i)}
              >
                <rect
                  x={cx - innerW / Math.max(2, data.length * 2)}
                  y={padT}
                  width={innerW / Math.max(1, data.length)}
                  height={innerH + padB}
                  fill="transparent"
                />
                {isHover && (
                  <circle cx={cx} cy={cy} r={10} fill={d.projected ? "rgba(184, 125, 86, 0.22)" : "rgba(255, 184, 28, 0.22)"} />
                )}
                <circle
                  cx={cx}
                  cy={cy}
                  r={isHover ? 5 : 4}
                  fill={d.projected ? "#111111" : "#FFB81C"}
                  stroke={strokeCol}
                  strokeWidth={2}
                />
                <text
                  x={cx}
                  y={cy - 11}
                  textAnchor="middle"
                  fill={isHover ? "#FFFFFF" : d.projected ? "#D4C2B6" : "#F5F5F5"}
                  fontSize={11}
                  fontWeight={700}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {fmtWar(d.war)}
                </text>
                <text
                  x={cx}
                  y={height - 12}
                  textAnchor="middle"
                  fill={d.projected ? "#7A7A7A" : "#FFB81C"}
                  fontSize={10.5}
                  fontWeight={d.projected ? 500 : 700}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {d.season}
                </text>
                {mode === "signed" && d.projected && d.activeCount != null && (
                  <text
                    x={cx}
                    y={height - 1}
                    textAnchor="middle"
                    fill="#6E6E6E"
                    fontSize={9}
                    fontFamily="JetBrains Mono, monospace"
                  >
                    ({d.activeCount} signed)
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {/* Tooltip flottant interactif */}
        {hoverIdx != null && activePoint && (
          <div
            style={{
              position: "absolute",
              top: 6,
              left: Math.min(Math.max(8, xAt(hoverIdx) - 95), width - 208),
              width: 196,
              padding: "8px 10px",
              borderRadius: 8,
              background: "rgba(20, 20, 20, 0.94)",
              backdropFilter: "blur(10px)",
              border: `1px solid ${activePoint.projected ? "rgba(184, 125, 86, 0.45)" : "rgba(255, 184, 28, 0.45)"}`,
              boxShadow: "0 8px 24px rgba(0,0,0,0.55)",
              pointerEvents: "none",
              fontFamily: "JetBrains Mono, monospace",
              fontSize: 10.5,
              color: "#F5F5F5",
              zIndex: 5,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
              <strong style={{ color: activePoint.projected ? "#B87D56" : "#FFB81C" }}>{activePoint.season}</strong>
              <span style={{ color: "#A6A6A6", fontSize: 9.5 }}>{activePoint.projected ? "PROJECTED" : "ACTUAL"}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "#A6A6A6" }}>Team WAR</span>
              <strong>{fmtWar(activePoint.war)}</strong>
            </div>
            {yoyDelta != null && (
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#A6A6A6" }}>YoY Delta</span>
                <strong style={{ color: yoyDelta >= 0 ? "#3FB96B" : "#D94F4F" }}>{fmtWar(yoyDelta)}</strong>
              </div>
            )}
            {estPts != null && (
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#A6A6A6" }}>82-GP Pace</span>
                <strong>~{estPts} pts</strong>
              </div>
            )}
            {mode === "signed" && activePoint.activeCount != null && (
              <div style={{ display: "flex", justifyContent: "space-between", marginTop: 2, paddingTop: 2, borderTop: "1px solid rgba(255,255,255,0.08)" }}>
                <span style={{ color: "#A6A6A6" }}>Signed Core</span>
                <strong>{activePoint.activeCount} players</strong>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Legende discrete */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontFamily: "JetBrains Mono, monospace", fontSize: 10, color: "#6E6E6E", paddingTop: 2 }}>
        <div style={{ display: "flex", gap: 14 }}>
          <span><span style={{ color: "#FFB81C" }}>{"\u25cf"}</span> Realized WAR</span>
          <span><span style={{ color: "#B87D56" }}>{"\u25cb"}</span> Projected + P10{"\u2013"}P90 Band</span>
        </div>
        <span>Hover season for breakdown</span>
      </div>
    </div>
  );
}
