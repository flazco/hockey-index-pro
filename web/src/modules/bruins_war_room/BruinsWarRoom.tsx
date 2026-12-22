import { BRAND } from "../../config/brand";
import { useEffect, useMemo, useState } from "react";
import type { PlayerCardV2, PlayerCardsV2Artifact } from "../war_v2/types";
import { TradeScanner } from "./TradeScanner";
import "./bruins-war-room.css";

type SubView = "roster" | "trade" | "chemistry";
type PosGroup = "ALL" | "F" | "D" | "G";
type ContractFilter = "ALL" | "UFA" | "RFA" | "CLAUSE";
type SortKey = "ovr" | "war3y" | "cap" | "fair" | "surplus" | "age" | "expiry";

interface BruinsWarRoomProps {
  onOpenPlayer: (nhlId: number) => void;
  activeView?: SubView;
  externalTrade?: { nhlId: number; seq: number } | null;
  artifactData?: PlayerCardsV2Artifact | null;
}

function hasClause(clause: string | undefined): boolean {
  const c = (clause ?? "").trim().toUpperCase();
  return c !== "" && c !== "NONE" && c !== "-" && c !== "N/A";
}

function fmtMoney(v: number, signed = false): string {
  const n = Number.isFinite(v) ? v : 0;
  const sign = signed ? (n >= 0 ? "+" : "-") : n < 0 ? "-" : "";
  return `${sign}$${Math.abs(n).toFixed(2)}M`;
}

function fmtWar(v: number): string {
  const n = Number.isFinite(v) ? v : 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(1)}`;
}

function ovrClass(ovr: number): string {
  if (ovr >= 80) return "bwr-ovr-elite";
  if (ovr >= 65) return "bwr-ovr-good";
  if (ovr >= 50) return "bwr-ovr-avg";
  return "bwr-ovr-low";
}

function seasonEndYear(seasonLabel: string): number {
  const m = seasonLabel.match(/(\d{2})-(\d{2})/);
  if (m) return 2000 + Number(m[2]);
  const m4 = seasonLabel.match(/(20\d{2})/);
  return m4 ? Number(m4[1]) : 2027;
}

export function BruinsWarRoom({ onOpenPlayer, activeView, externalTrade, artifactData }: BruinsWarRoomProps) {
  const [artifact, setArtifact] = useState<PlayerCardsV2Artifact | null>(artifactData ?? null);
  const [error, setError] = useState<string | null>(null);
  const [subView, setSubView] = useState<SubView>("roster");

  const [posGroup, setPosGroup] = useState<PosGroup>("ALL");
  const [contractFilter, setContractFilter] = useState<ContractFilter>("ALL");
  const [sortKey, setSortKey] = useState<SortKey>("ovr");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [trajMode, setTrajMode] = useState<"all" | "signed">("all");

  useEffect(() => {
    if (artifactData) { setArtifact(artifactData); return; }
    let alive = true;
    fetch("/data/player_cards_v2.json")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<PlayerCardsV2Artifact>;
      })
      .then((json) => {
        if (alive) setArtifact(json);
      })
      .catch((err: unknown) => {
        if (alive) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      alive = false;
    };
  }, [artifactData]);

  const bruins = useMemo(() => {
    if (!artifact) return [] as PlayerCardV2[];
    return artifact.players
      .filter((p) => p.identity.team_code === "BOS")
      .sort((a, b) => b.overview.index_ovr - a.overview.index_ovr);
  }, [artifact]);

  const metrics = useMemo(() => {
    const capCeiling = artifact?.summary.salary_cap_m ?? 104.0;
    const totalCap = bruins.reduce((s, p) => s + (p.overview.valuation_3y.cap_hit_m || 0), 0);
    const totalFair = bruins.reduce((s, p) => s + (p.overview.valuation_3y.fair_value_m || 0), 0);
    const totalSurplus = bruins.reduce((s, p) => s + (p.overview.valuation_3y.surplus_m || 0), 0);
    const totalWar3y = bruins.reduce((s, p) => s + (p.overview.true_war_3y || 0), 0);
    const totalSeasonWar = bruins.reduce((s, p) => s + (p.overview.season_war || 0), 0);

    const fwds = bruins.filter((p) => p.identity.cohort === "C" || p.identity.cohort === "W");
    const defs = bruins.filter((p) => p.identity.cohort === "D");
    const goalies = bruins.filter((p) => p.identity.cohort === "G");

    const avgOvr = (arr: PlayerCardV2[], topN: number) => {
      const slice = arr.slice(0, topN);
      if (!slice.length) return 0;
      return Math.round(slice.reduce((s, p) => s + p.overview.index_ovr, 0) / slice.length);
    };

    const capF = fwds.reduce((s, p) => s + (p.overview.valuation_3y.cap_hit_m || 0), 0);
    const capD = defs.reduce((s, p) => s + (p.overview.valuation_3y.cap_hit_m || 0), 0);
    const capG = goalies.reduce((s, p) => s + (p.overview.valuation_3y.cap_hit_m || 0), 0);

    const currentEndYear = artifact ? Number(artifact.season.slice(4, 8)) || 2027 : 2027;
    const pendingUfa = bruins.filter(
      (p) => p.overview.valuation_3y.expiry_year <= currentEndYear && p.overview.valuation_3y.expiry_status.toUpperCase().includes("UFA")
    ).length;
    const pendingRfa = bruins.filter(
      (p) => p.overview.valuation_3y.expiry_year <= currentEndYear && p.overview.valuation_3y.expiry_status.toUpperCase().includes("RFA")
    ).length;
    const protectedCount = bruins.filter((p) => hasClause(p.overview.valuation_3y.clause)).length;

    const bySurplusDesc = [...bruins].sort((a, b) => b.overview.valuation_3y.surplus_m - a.overview.valuation_3y.surplus_m);
    const topSteals = bySurplusDesc.slice(0, 3);
    const topDrags = [...bySurplusDesc].reverse().slice(0, 3);

    return {
      capCeiling,
      totalCap,
      capDelta: capCeiling - totalCap,
      capPct: capCeiling > 0 ? (totalCap / capCeiling) * 100 : 0,
      totalFair,
      totalSurplus,
      totalWar3y,
      totalSeasonWar,
      fwdOvr: avgOvr(fwds, 12),
      defOvr: avgOvr(defs, 6),
      gOvr: avgOvr(goalies, 2),
      capF,
      capD,
      capG,
      currentEndYear,
      pendingUfa,
      pendingRfa,
      protectedCount,
      topSteals,
      topDrags,
      counts: { all: bruins.length, f: fwds.length, d: defs.length, g: goalies.length },
    };
  }, [artifact, bruins]);

  const teamTrajectory = useMemo(() => {
    const ref = bruins.find((p) => p.overview.war_trajectory_5y.length > 0);
    if (!ref) return [] as { season: string; war: number; projected: boolean; activeCount: number }[];
    return ref.overview.war_trajectory_5y.map((pt, idx) => {
      const yr = seasonEndYear(pt.season);
      let sum = 0;
      let count = 0;
      for (const p of bruins) {
        const pPt = p.overview.war_trajectory_5y[idx];
        if (!pPt || pPt.war === null) continue;
        if (trajMode === "signed" && pt.projected && p.overview.valuation_3y.expiry_year < yr) {
          continue;
        }
        sum += pPt.war;
        count += 1;
      }
      return { season: pt.season, war: Number(sum.toFixed(1)), projected: pt.projected, activeCount: count };
    });
  }, [bruins, trajMode]);

  const displayedPlayers = useMemo(() => {
    const filtered = bruins.filter((p) => {
      if (posGroup === "F" && p.identity.cohort !== "C" && p.identity.cohort !== "W") return false;
      if (posGroup === "D" && p.identity.cohort !== "D") return false;
      if (posGroup === "G" && p.identity.cohort !== "G") return false;
      if (contractFilter === "UFA" && !p.overview.valuation_3y.expiry_status.toUpperCase().includes("UFA")) return false;
      if (contractFilter === "RFA" && !p.overview.valuation_3y.expiry_status.toUpperCase().includes("RFA")) return false;
      if (contractFilter === "CLAUSE" && !hasClause(p.overview.valuation_3y.clause)) return false;
      return true;
    });

    const getVal = (p: PlayerCardV2, k: SortKey): number => {
      switch (k) {
        case "ovr": return p.overview.index_ovr;
        case "war3y": return p.overview.true_war_3y;
        case "cap": return p.overview.valuation_3y.cap_hit_m;
        case "fair": return p.overview.valuation_3y.fair_value_m;
        case "surplus": return p.overview.valuation_3y.surplus_m;
        case "age": return p.identity.age;
        case "expiry": return p.overview.valuation_3y.expiry_year;
      }
    };

    return [...filtered].sort((a, b) => {
      const diff = getVal(a, sortKey) - getVal(b, sortKey);
      return sortDir === "desc" ? -diff : diff;
    });
  }, [bruins, posGroup, contractFilter, sortKey, sortDir]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir(key === "age" || key === "expiry" ? "asc" : "desc");
    }
  };

  const sortArrow = (key: SortKey) => (sortKey === key ? (sortDir === "desc" ? " ▼" : " ▲") : "");

  if (error) {
    return <div style={{ color: "#f87171", fontFamily: "var(--font-mono)", fontSize: 13 }}>Erreur Bruins War Room : {error}</div>;
  }
  if (!artifact) {
    return <div style={{ color: "#9ca3af", fontFamily: "var(--font-mono)", fontSize: 13 }}>Chargement de la Bruins War Room...</div>;
  }

  const svgW = 560;
  const svgH = 190;
  const padL = 36;
  const padR = 26;
  const padT = 24;
  const padB = 34;
  const wars = teamTrajectory.map((d) => d.war);
  const minW = Math.min(0, ...(wars.length ? wars : [0])) - 3;
  const maxW = Math.max(10, ...(wars.length ? wars : [10])) + 5;
  const xAt = (i: number) =>
    teamTrajectory.length <= 1 ? padL : padL + (i / (teamTrajectory.length - 1)) * (svgW - padL - padR);
  const yAt = (w: number) => padT + ((maxW - w) / Math.max(1, maxW - minW)) * (svgH - padT - padB);

  const histPts = teamTrajectory.filter((d) => !d.projected);
  const lastHistIdx = Math.max(0, histPts.length - 1);
  const solidPath = teamTrajectory
    .slice(0, lastHistIdx + 1)
    .map((d, i) => `${i === 0 ? "M" : "L"} ${xAt(i).toFixed(1)} ${yAt(d.war).toFixed(1)}`)
    .join(" ");
  const dashedPath = teamTrajectory
    .slice(lastHistIdx)
    .map((d, k) => `${k === 0 ? "M" : "L"} ${xAt(lastHistIdx + k).toFixed(1)} ${yAt(d.war).toFixed(1)}`)
    .join(" ");

  const capTotalPos = Math.max(0.01, metrics.capF + metrics.capD + metrics.capG);
  const pctF = (metrics.capF / capTotalPos) * 100;
  const pctD = (metrics.capD / capTotalPos) * 100;
  const pctG = (metrics.capG / capTotalPos) * 100;

  return (
    <section className="bwr-shell">
      {!activeView && (
      <div className="bwr-hero">
        <div className="bwr-hero-left">
          <img src="/brand/Bruins-Numbers-Badge.png" alt={BRAND.author} className="bwr-hero-logo" />
          <div>
            <div className="bwr-kicker">
              BOSTON BRUINS · FRONT-OFFICE COMMAND · SEASON {artifact.season.slice(0, 4)}-{artifact.season.slice(6, 8)}
            </div>
            <h1 className="bwr-title">Bruins War Room</h1>
            <div className="bwr-sub">
              {metrics.counts.all} joueurs BOS évalués sur la base complète LNH ({artifact.summary.total_players} profils) · Cap LNH ${metrics.capCeiling.toFixed(1)}M
            </div>
          </div>
        </div>

        <div className="bwr-subnav">
          <button className={`bwr-subtab ${subView === "roster" ? "active" : ""}`} onClick={() => setSubView("roster")}>
            01 · Roster &amp; Cap
          </button>
          <button className={`bwr-subtab ${subView === "trade" ? "active" : ""}`} onClick={() => setSubView("trade")}>
            02 · Trade Scanner
          </button>
          <button className={`bwr-subtab ${subView === "chemistry" ? "active" : ""}`} onClick={() => setSubView("chemistry")}>
            03 · Chemistry Lab <span className="bwr-soon-tag">LOT 3</span>
          </button>
        </div>
      </div>

      )}

      {(activeView ?? subView) === "roster" ? (
        <>
          <div className="bwr-kpi-grid">
            <div className="bwr-kpi-card">
              <span className="bwr-kpi-lbl">Masse salariale BOS</span>
              <span className="bwr-kpi-val gold">{fmtMoney(metrics.totalCap)}</span>
              <div className="bwr-cap-bar">
                <div
                  className={`bwr-cap-fill ${metrics.capDelta < 0 ? "over" : ""}`}
                  style={{ width: `${Math.min(100, metrics.capPct).toFixed(1)}%` }}
                />
              </div>
              <span className="bwr-kpi-sub">
                {metrics.capDelta >= 0 ? `Marge ${fmtMoney(metrics.capDelta)}` : `Écart ${fmtMoney(metrics.capDelta, true)}`} vs ${metrics.capCeiling.toFixed(1)}M ({metrics.capPct.toFixed(0)}%)
              </span>
            </div>

            <div className="bwr-kpi-card">
              <span className="bwr-kpi-lbl">Surplus Net Effectif</span>
              <span className={`bwr-kpi-val ${metrics.totalSurplus >= 0 ? "pos" : "neg"}`}>
                {fmtMoney(metrics.totalSurplus, true)}
              </span>
              <span className="bwr-kpi-sub">
                Fair Value totale {fmtMoney(metrics.totalFair)} vs Cap {fmtMoney(metrics.totalCap)}
              </span>
            </div>

            <div className="bwr-kpi-card">
              <span className="bwr-kpi-lbl">Noyau WAR (3 ans)</span>
              <span className="bwr-kpi-val pos">{fmtWar(metrics.totalWar3y)}</span>
              <span className="bwr-kpi-sub">
                Saison en cours : {fmtWar(metrics.totalSeasonWar)} WAR cumulé
              </span>
            </div>

            <div className="bwr-kpi-card heritage">
              <span className="bwr-kpi-lbl">OVR Moyen Secteurs</span>
              <span className="bwr-kpi-val">
                {metrics.fwdOvr} <span style={{ color: "#64748b", fontSize: 14 }}>/</span> {metrics.defOvr}{" "}
                <span style={{ color: "#64748b", fontSize: 14 }}>/</span> {metrics.gOvr}
              </span>
              <span className="bwr-kpi-sub">Top-12 ATT · Top-6 DEF · Top-2 G</span>
            </div>

            <div className="bwr-kpi-card heritage">
              <span className="bwr-kpi-lbl">Expirations {metrics.currentEndYear}</span>
              <span className="bwr-kpi-val">
                {metrics.pendingUfa} UFA · {metrics.pendingRfa} RFA
              </span>
              <span className="bwr-kpi-sub">{metrics.protectedCount} contrats avec clause NMC/NTC</span>
            </div>
          </div>

          <div className="bwr-analytics-row">
            <div className="bwr-dark-panel">
              <div className="bwr-panel-head">
                <div>
                  <div className="bwr-panel-title">Fenêtre Compétitive BOS · Trajectoire WAR 5 ans</div>
                  <div className="bwr-panel-sub">
                    {trajMode === "all"
                      ? `Projection agrégée des ${metrics.counts.all} Bruins (courbe d'âge & ITS)`
                      : "Joueurs encore sous contrat uniquement (visualise le vide UFA)"}
                  </div>
                </div>
                <div className="bwr-toggle-group">
                  <button
                    className={`bwr-toggle-btn ${trajMode === "all" ? "active" : ""}`}
                    onClick={() => setTrajMode("all")}
                  >
                    Effectif complet
                  </button>
                  <button
                    className={`bwr-toggle-btn ${trajMode === "signed" ? "active" : ""}`}
                    onClick={() => setTrajMode("signed")}
                  >
                    Sous contrat
                  </button>
                </div>
              </div>

              <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: "100%", height: "auto", overflow: "visible" }}>
                {[0, 0.5, 1].map((t) => {
                  const val = minW + t * (maxW - minW);
                  const y = yAt(val);
                  return (
                    <g key={t}>
                      <line x1={padL} x2={svgW - padR} y1={y} y2={y} stroke="#262932" strokeWidth={1} />
                      <text x={padL - 8} y={y + 4} textAnchor="end" fill="#6b7280" fontSize={10} fontFamily="JetBrains Mono, monospace">
                        {val >= 0 ? `+${Math.round(val)}` : Math.round(val)}
                      </text>
                    </g>
                  );
                })}
                {solidPath && <path d={solidPath} fill="none" stroke="#ffb81c" strokeWidth={3} strokeLinecap="round" />}
                {dashedPath && (
                  <path
                    d={dashedPath}
                    fill="none"
                    stroke="#ffb81c"
                    strokeWidth={2.5}
                    strokeDasharray="6 5"
                    strokeOpacity={0.85}
                  />
                )}
                {teamTrajectory.map((d, i) => {
                  const cx = xAt(i);
                  const cy = yAt(d.war);
                  return (
                    <g key={d.season}>
                      <circle
                        cx={cx}
                        cy={cy}
                        r={d.projected ? 5 : 5.5}
                        fill={d.projected ? "#16181c" : "#ffb81c"}
                        stroke="#ffb81c"
                        strokeWidth={2.5}
                      />
                      <text
                        x={cx}
                        y={cy - 11}
                        textAnchor="middle"
                        fill="#ffffff"
                        fontSize={11}
                        fontWeight={700}
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {fmtWar(d.war)}
                      </text>
                      <text
                        x={cx}
                        y={svgH - 12}
                        textAnchor="middle"
                        fill={d.projected ? "#9ca3af" : "#ffb81c"}
                        fontSize={10.5}
                        fontWeight={d.projected ? 500 : 700}
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {d.season}
                      </text>
                      {trajMode === "signed" && d.projected && (
                        <text
                          x={cx}
                          y={svgH - 1}
                          textAnchor="middle"
                          fill="#6b7280"
                          fontSize={9}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          ({d.activeCount} signés)
                        </text>
                      )}
                    </g>
                  );
                })}
              </svg>
            </div>

            <div className="bwr-dark-panel">
              <div className="bwr-panel-head">
                <div>
                  <div className="bwr-panel-title">Efficacité Contractuelle &amp; Répartition Cap</div>
                  <div className="bwr-panel-sub">Clique sur un joueur pour ouvrir sa carte V3.4</div>
                </div>
              </div>

              <div className="bwr-val-grid">
                <div>
                  <div className="bwr-val-col-title pos">Top Surplus (Aubaines)</div>
                  {metrics.topSteals.map((p) => (
                    <div key={p.identity.nhl_id} className="bwr-val-item" onClick={() => onOpenPlayer(p.identity.nhl_id)}>
                      <div>
                        <div className="bwr-val-name">{p.identity.last_name}</div>
                        <div className="bwr-val-meta">
                          {p.identity.effective_pos} · Cap {fmtMoney(p.overview.valuation_3y.cap_hit_m)}
                        </div>
                      </div>
                      <span className="bwr-val-num pos">{fmtMoney(p.overview.valuation_3y.surplus_m, true)}</span>
                    </div>
                  ))}
                </div>
                <div>
                  <div className="bwr-val-col-title neg">Contrats sous pression</div>
                  {metrics.topDrags.map((p) => (
                    <div key={p.identity.nhl_id} className="bwr-val-item" onClick={() => onOpenPlayer(p.identity.nhl_id)}>
                      <div>
                        <div className="bwr-val-name">{p.identity.last_name}</div>
                        <div className="bwr-val-meta">
                          {p.identity.effective_pos} · Cap {fmtMoney(p.overview.valuation_3y.cap_hit_m)}
                        </div>
                      </div>
                      <span className="bwr-val-num neg">{fmtMoney(p.overview.valuation_3y.surplus_m, true)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div style={{ marginTop: "auto" }}>
                <div className="bwr-alloc-bar">
                  <div style={{ width: `${pctF.toFixed(1)}%`, background: "#ffb81c" }} title={`Attaquants ${pctF.toFixed(0)}%`} />
                  <div style={{ width: `${pctD.toFixed(1)}%`, background: "#8b5a3c" }} title={`Défenseurs ${pctD.toFixed(0)}%`} />
                  <div style={{ width: `${pctG.toFixed(1)}%`, background: "#e5e7eb" }} title={`Gardiens ${pctG.toFixed(0)}%`} />
                </div>
                <div className="bwr-alloc-legend">
                  <span><strong style={{ color: "#ffb81c" }}>■</strong> ATT {fmtMoney(metrics.capF)} ({pctF.toFixed(0)}%)</span>
                  <span><strong style={{ color: "#b67c56" }}>■</strong> DEF {fmtMoney(metrics.capD)} ({pctD.toFixed(0)}%)</span>
                  <span><strong style={{ color: "#e5e7eb" }}>■</strong> G {fmtMoney(metrics.capG)} ({pctG.toFixed(0)}%)</span>
                </div>
              </div>
            </div>
          </div>

          <div className="bwr-roster-card">
            <div className="bwr-roster-toolbar">
              <div className="bwr-roster-heading">
                <h2>Boston Bruins · Roster &amp; Cap Ledger</h2>
                <span>{displayedPlayers.length} / {metrics.counts.all} joueurs</span>
              </div>

              <div className="bwr-filter-row">
                {(
                  [
                    ["ALL", `ALL (${metrics.counts.all})`],
                    ["F", `ATT (${metrics.counts.f})`],
                    ["D", `DEF (${metrics.counts.d})`],
                    ["G", `G (${metrics.counts.g})`],
                  ] as [PosGroup, string][]
                ).map(([k, lbl]) => (
                  <button key={k} className={`bwr-pill ${posGroup === k ? "active" : ""}`} onClick={() => setPosGroup(k)}>
                    {lbl}
                  </button>
                ))}

                <span style={{ width: 1, height: 18, background: "#2e323b", margin: "0 2px" }} />

                {(
                  [
                    ["ALL", "Tous contrats"],
                    ["UFA", "UFA"],
                    ["RFA", "RFA"],
                    ["CLAUSE", "NMC/NTC"],
                  ] as [ContractFilter, string][]
                ).map(([k, lbl]) => (
                  <button
                    key={k}
                    className={`bwr-pill ${contractFilter === k ? "active" : ""}`}
                    onClick={() => setContractFilter(k)}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="bwr-table-wrap">
              <table className="bwr-table">
                <thead>
                  <tr>
                    <th>Joueur &amp; Rôle</th>
                    <th className="sortable num-col" onClick={() => handleSort("age")}>Âge{sortArrow("age")}</th>
                    <th className="sortable num-col" onClick={() => handleSort("ovr")}>OVR{sortArrow("ovr")}</th>
                    <th className="sortable num-col" onClick={() => handleSort("war3y")}>3Y WAR{sortArrow("war3y")}</th>
                    <th className="sortable num-col" onClick={() => handleSort("cap")}>Cap Hit{sortArrow("cap")}</th>
                    <th className="sortable num-col" onClick={() => handleSort("fair")}>Fair Value{sortArrow("fair")}</th>
                    <th className="sortable num-col" onClick={() => handleSort("surplus")}>Surplus / an{sortArrow("surplus")}</th>
                    <th className="sortable" onClick={() => handleSort("expiry")}>Expiration &amp; Clause{sortArrow("expiry")}</th>
                    <th className="num-col">Scouting</th>
                  </tr>
                </thead>
                <tbody>
                  {displayedPlayers.map((p) => {
                    const v = p.overview.valuation_3y;
                    const clauseOk = hasClause(v.clause);
                    const ufaSoon = v.expiry_year <= metrics.currentEndYear && v.expiry_status.toUpperCase().includes("UFA");
                    return (
                      <tr key={p.identity.nhl_id} onClick={() => onOpenPlayer(p.identity.nhl_id)}>
                        <td>
                          <div className="bwr-player-cell">
                            <img src={p.identity.headshot_url} alt={p.identity.last_name} className="bwr-avatar" loading="lazy" />
                            <div>
                              <div className="bwr-pname-line">
                                <span className="bwr-jersey">#{p.identity.jersey_number}</span>
                                <span className="bwr-pname">
                                  {p.identity.first_name} {p.identity.last_name}
                                </span>
                                <span className="bwr-pos-tag">{p.identity.effective_pos}</span>
                                {p.identity.line_tags.slice(0, 2).map((tag) => (
                                  <span key={tag} className="bwr-line-tag">{tag}</span>
                                ))}
                              </div>
                              <div className="bwr-arch">{p.identity.archetype}</div>
                            </div>
                          </div>
                        </td>
                        <td className="num-col">
                          <span className="bwr-cell-main">{p.identity.age}</span>
                        </td>
                        <td className="num-col">
                          <span className={`bwr-ovr-pill ${ovrClass(p.overview.index_ovr)}`}>{p.overview.index_ovr}</span>
                          <div className="bwr-cell-sub">{p.overview.cohort_pct}e {p.identity.cohort}</div>
                        </td>
                        <td className="num-col">
                          <div className="bwr-cell-main">{fmtWar(p.overview.true_war_3y)}</div>
                          <div className="bwr-cell-sub">{artifact.season.slice(2, 4)}-{artifact.season.slice(6, 8)}: {fmtWar(p.overview.season_war)}</div>
                        </td>
                        <td className="num-col">
                          <div className="bwr-cell-main">{fmtMoney(v.cap_hit_m)}</div>
                          <div className="bwr-cell-sub">{v.cap_pct.toFixed(1)}% cap</div>
                        </td>
                        <td className="num-col">
                          <div className="bwr-cell-main">{fmtMoney(v.fair_value_m)}</div>
                        </td>
                        <td className="num-col">
                          <span className={v.surplus_m >= 0 ? "bwr-surplus-pos" : "bwr-surplus-neg"}>
                            {fmtMoney(v.surplus_m, true)}
                          </span>
                        </td>
                        <td>
                          <span className={`bwr-status-badge ${ufaSoon ? "ufa-soon" : ""}`}>
                            {v.expiry_status} {v.expiry_year}
                          </span>
                          {clauseOk && <span className="bwr-clause-badge">{v.clause}</span>}
                        </td>
                        <td className="num-col">
                          <button
                            className="bwr-open-btn"
                            onClick={(e) => {
                              e.stopPropagation();
                              onOpenPlayer(p.identity.nhl_id);
                            }}
                          >
                            Carte →
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (activeView ?? subView) === "trade" ? (
        <TradeScanner
          artifact={artifact}
          bruins={bruins}
          capCeiling={metrics.capCeiling}
          currentBosCap={metrics.totalCap}
          currentEndYear={metrics.currentEndYear}
          onOpenPlayer={onOpenPlayer}
          incomingPlayer={externalTrade}
        />
      ) : (
        <div className="bwr-placeholder">
          <h3>03 · Chemistry &amp; Lineup Lab (Lot 3)</h3>
          <p>
            Matrice WOWY 5v5 complète des duos et trios des Bruins extraite de <code>stints_xg.parquet</code> + constructeur d&apos;alignement
            (L1–L4, D1–D3, PP/PK) et export PNG siglé {BRAND.cardSignature}.
          </p>
        </div>
      )}
    </section>
  );
}
