import { useEffect, useMemo, useState } from "react";
import type { CohortV2, PlayerCardV2, PlayerCardsV2Artifact } from "../war_v2/types";

interface TradeScannerProps {
  artifact: PlayerCardsV2Artifact;
  bruins: PlayerCardV2[];
  capCeiling: number;
  currentBosCap: number;
  currentEndYear: number;
  onOpenPlayer: (nhlId: number) => void;
  incomingPlayer?: { nhlId: number; seq: number } | null;
}

type PosFilter = "ALL" | CohortV2;
type StatusFilter = "ALL" | "UFA" | "RFA" | "RENTAL" | "NO_CLAUSE";
type TargetSort = "ovr" | "war3y" | "cap" | "surplus" | "age" | "expiry";
type PresetId = "NONE" | "TOP6_C" | "TOP6_W" | "TOP4_D" | "RENTAL" | "BARGAIN" | "U25";

interface TradePiece {
  player: PlayerCardV2;
  retentionPct: 0 | 25 | 50;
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

function fmtSigned(v: number, digits = 1): string {
  const n = Number.isFinite(v) ? v : 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}`;
}

function ovrClass(ovr: number): string {
  if (ovr >= 80) return "bwr-ovr-elite";
  if (ovr >= 65) return "bwr-ovr-good";
  if (ovr >= 50) return "bwr-ovr-avg";
  return "bwr-ovr-low";
}

function pctTone(pct: number | null): string {
  if (pct === null) return "muted";
  if (pct >= 80) return "elite";
  if (pct >= 60) return "good";
  if (pct >= 40) return "avg";
  return "low";
}

function getSkaterDomainVal(p: PlayerCardV2, idx: number): { pct: number | null; goals: number } {
  if (p.identity.cohort === "G") return { pct: null, goals: 0 };
  const dom = p.overview.gradeboard_12d[idx];
  if (!dom) return { pct: null, goals: 0 };
  return {
    pct: dom.avg_pct ?? null,
    goals: dom.vs_avg_goals ?? 0,
  };
}

export function TradeScanner({
  artifact,
  bruins,
  capCeiling,
  currentBosCap,
  currentEndYear,
  onOpenPlayer,
  incomingPlayer,
}: TradeScannerProps) {
  // Simulateur d'echange
  const [outPieces, setOutPieces] = useState<TradePiece[]>([]);
  const [inPieces, setInPieces] = useState<TradePiece[]>([]);
  const [bosPickId, setBosPickId] = useState<string>("");

  useEffect(() => {
    if (!incomingPlayer) return;
    const hit = artifact.players.find((p) => p.identity.nhl_id === incomingPlayer.nhlId);
    if (!hit) return;
    if (hit.identity.team_code === "BOS") {
      setOutPieces((prev) => (prev.some((x) => x.player.identity.nhl_id === hit.identity.nhl_id) ? prev : [...prev, { player: hit, retentionPct: 0 }]));
    } else {
      setInPieces((prev) => (prev.some((x) => x.player.identity.nhl_id === hit.identity.nhl_id) ? prev : [...prev, { player: hit, retentionPct: 0 }]));
    }
  }, [incomingPlayer, artifact]);

  // Filtres Target Scanner (31 autres equipes)
  const [preset, setPreset] = useState<PresetId>("NONE");
  const [search, setSearch] = useState<string>("");
  const [posFilter, setPosFilter] = useState<PosFilter>("ALL");
  const [teamFilter, setTeamFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [minOvr, setMinOvr] = useState<number>(60);
  const [maxCap, setMaxCap] = useState<string>("ALL");
  const [maxAge, setMaxAge] = useState<number>(40);
  const [onlyPositiveSurplus, setOnlyPositiveSurplus] = useState<boolean>(false);
  const [sortKey, setSortKey] = useState<TargetSort>("ovr");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [limit, setLimit] = useState<number>(50);

  const leagueTargets = useMemo(
    () =>
      artifact.players
        .filter((p) => p.identity.team_code !== "BOS")
        .sort((a, b) => b.overview.index_ovr - a.overview.index_ovr),
    [artifact]
  );

  const otherTeams = useMemo(() => {
    const set = new Set<string>();
    for (const p of leagueTargets) set.add(p.identity.team_code);
    return Array.from(set).sort();
  }, [leagueTargets]);

  const outIds = useMemo(() => new Set(outPieces.map((x) => x.player.identity.nhl_id)), [outPieces]);
  const inIds = useMemo(() => new Set(inPieces.map((x) => x.player.identity.nhl_id)), [inPieces]);

  // Calcul live de l'impact du trade
  const impact = useMemo(() => {
    // Cap libere par BOS = Cap Hit * (1 - retention BOS)
    const capCleared = outPieces.reduce(
      (s, x) => s + x.player.overview.valuation_3y.cap_hit_m * (1 - x.retentionPct / 100),
      0
    );
    // Cap ajoute a BOS = Cap Hit * (1 - retention vendeur)
    const capAdded = inPieces.reduce(
      (s, x) => s + x.player.overview.valuation_3y.cap_hit_m * (1 - x.retentionPct / 100),
      0
    );
    const deltaCap = capAdded - capCleared;
    const newBosCap = currentBosCap + deltaCap;
    const newCapSpace = capCeiling - newBosCap;

    const outWar3y = outPieces.reduce((s, x) => s + x.player.overview.true_war_3y, 0);
    const inWar3y = inPieces.reduce((s, x) => s + x.player.overview.true_war_3y, 0);
    const deltaWar3y = inWar3y - outWar3y;

    const outSeasonWar = outPieces.reduce((s, x) => s + x.player.overview.season_war, 0);
    const inSeasonWar = inPieces.reduce((s, x) => s + x.player.overview.season_war, 0);
    const deltaSeasonWar = inSeasonWar - outSeasonWar;

    const outSurplus = outPieces.reduce((s, x) => s + x.player.overview.valuation_3y.surplus_m, 0);
    const inSurplus = inPieces.reduce((s, x) => {
      const capNet = x.player.overview.valuation_3y.cap_hit_m * (1 - x.retentionPct / 100);
      return s + (x.player.overview.valuation_3y.fair_value_m - capNet);
    }, 0);
    const deltaSurplus = inSurplus - outSurplus;

    const domainLabels = ["OFF", "CTRL", "DEF", "DET"];
    const domainDeltas = domainLabels.map((lbl, idx) => {
      const outG = outPieces.reduce((s, x) => s + getSkaterDomainVal(x.player, idx).goals, 0);
      const inG = inPieces.reduce((s, x) => s + getSkaterDomainVal(x.player, idx).goals, 0);
      return { label: lbl, delta: inG - outG };
    });

    const clauseWarnings: string[] = [];
    for (const x of outPieces) {
      if (hasClause(x.player.overview.valuation_3y.clause)) {
        clauseWarnings.push(`${x.player.identity.last_name} (${x.player.overview.valuation_3y.clause})`);
      }
    }
    for (const x of inPieces) {
      if (hasClause(x.player.overview.valuation_3y.clause)) {
        clauseWarnings.push(`${x.player.identity.last_name} (${x.player.overview.valuation_3y.clause})`);
      }
    }

    return {
      capCleared,
      capAdded,
      deltaCap,
      newBosCap,
      newCapSpace,
      deltaWar3y,
      deltaSeasonWar,
      deltaSurplus,
      domainDeltas,
      clauseWarnings,
      hasActiveTrade: outPieces.length > 0 || inPieces.length > 0,
    };
  }, [outPieces, inPieces, currentBosCap, capCeiling]);

  const availableCapForScanner = Math.max(0, impact.newCapSpace);

  const applyPreset = (id: PresetId) => {
    setPreset(id);
    setLimit(50);
    setSearch("");
    setTeamFilter("ALL");
    if (id === "NONE") {
      setPosFilter("ALL");
      setStatusFilter("ALL");
      setMinOvr(60);
      setMaxCap("ALL");
      setMaxAge(40);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    } else if (id === "TOP6_C") {
      setPosFilter("C");
      setStatusFilter("ALL");
      setMinOvr(68);
      setMaxCap("ALL");
      setMaxAge(33);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    } else if (id === "TOP6_W") {
      setPosFilter("W");
      setStatusFilter("ALL");
      setMinOvr(68);
      setMaxCap("ALL");
      setMaxAge(33);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    } else if (id === "TOP4_D") {
      setPosFilter("D");
      setStatusFilter("ALL");
      setMinOvr(66);
      setMaxCap("ALL");
      setMaxAge(33);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    } else if (id === "RENTAL") {
      setPosFilter("ALL");
      setStatusFilter("RENTAL");
      setMinOvr(58);
      setMaxCap("ALL");
      setMaxAge(40);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    } else if (id === "BARGAIN") {
      setPosFilter("ALL");
      setStatusFilter("ALL");
      setMinOvr(60);
      setMaxCap("ALL");
      setMaxAge(34);
      setOnlyPositiveSurplus(true);
      setSortKey("surplus");
      setSortDir("desc");
    } else if (id === "U25") {
      setPosFilter("ALL");
      setStatusFilter("ALL");
      setMinOvr(56);
      setMaxCap("ALL");
      setMaxAge(25);
      setOnlyPositiveSurplus(false);
      setSortKey("ovr");
      setSortDir("desc");
    }
  };

  const addBosOut = (nhlIdStr: string) => {
    const id = Number(nhlIdStr);
    if (!id || outIds.has(id)) return;
    const hit = bruins.find((p) => p.identity.nhl_id === id);
    if (hit) {
      setOutPieces((prev) => [...prev, { player: hit, retentionPct: 0 }]);
      setBosPickId("");
    }
  };

  const toggleTargetIn = (p: PlayerCardV2) => {
    if (inIds.has(p.identity.nhl_id)) {
      setInPieces((prev) => prev.filter((x) => x.player.identity.nhl_id !== p.identity.nhl_id));
    } else {
      setInPieces((prev) => [...prev, { player: p, retentionPct: 0 }]);
    }
  };

  const cycleRetention = (side: "out" | "in", nhlId: number) => {
    const nextPct = (cur: 0 | 25 | 50): 0 | 25 | 50 => (cur === 0 ? 25 : cur === 25 ? 50 : 0);
    const updater = (prev: TradePiece[]) =>
      prev.map((x) => (x.player.identity.nhl_id === nhlId ? { ...x, retentionPct: nextPct(x.retentionPct) } : x));
    if (side === "out") setOutPieces(updater);
    else setInPieces(updater);
  };

  const filteredTargets = useMemo(() => {
    const q = search.trim().toLowerCase();
    const capLim =
      maxCap === "ALL" ? Infinity : maxCap === "SPACE" ? availableCapForScanner : Number(maxCap) || Infinity;

    const list = leagueTargets.filter((p) => {
      if (posFilter !== "ALL" && p.identity.cohort !== posFilter) return false;
      if (teamFilter !== "ALL" && p.identity.team_code !== teamFilter) return false;
      if (p.overview.index_ovr < minOvr) return false;
      if (p.identity.age > maxAge) return false;
      const v = p.overview.valuation_3y;
      if (v.cap_hit_m > capLim) return false;
      if (onlyPositiveSurplus && v.surplus_m <= 0) return false;

      const st = v.expiry_status.toUpperCase();
      if (statusFilter === "UFA" && !st.includes("UFA")) return false;
      if (statusFilter === "RFA" && !st.includes("RFA")) return false;
      if (statusFilter === "RENTAL" && !(st.includes("UFA") && v.expiry_year <= currentEndYear)) return false;
      if (statusFilter === "NO_CLAUSE" && hasClause(v.clause)) return false;

      if (q) {
        const hay = `${p.identity.first_name} ${p.identity.last_name} ${p.identity.team_code} ${p.identity.archetype}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const getVal = (p: PlayerCardV2, k: TargetSort): number => {
      switch (k) {
        case "ovr": return p.overview.index_ovr;
        case "war3y": return p.overview.true_war_3y;
        case "cap": return p.overview.valuation_3y.cap_hit_m;
        case "surplus": return p.overview.valuation_3y.surplus_m;
        case "age": return p.identity.age;
        case "expiry": return p.overview.valuation_3y.expiry_year;
      }
    };

    return [...list].sort((a, b) => {
      const diff = getVal(a, sortKey) - getVal(b, sortKey);
      return sortDir === "desc" ? -diff : diff;
    });
  }, [
    leagueTargets,
    search,
    posFilter,
    teamFilter,
    statusFilter,
    minOvr,
    maxCap,
    maxAge,
    onlyPositiveSurplus,
    availableCapForScanner,
    currentEndYear,
    sortKey,
    sortDir,
  ]);

  const handleSort = (key: TargetSort) => {
    if (sortKey === key) setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    else {
      setSortKey(key);
      setSortDir(key === "age" || key === "cap" || key === "expiry" ? "asc" : "desc");
    }
  };

  const arrow = (key: TargetSort) => (sortKey === key ? (sortDir === "desc" ? " ▼" : " ▲") : "");

  return (
    <div className="bwr-trade-wrap">
      {/* === 1. SIMULATEUR DE TRADE BOS === */}
      <div className="bwr-dark-panel bwr-sim-box">
        <div className="bwr-panel-head">
          <div>
            <div className="bwr-panel-title">Simulateur d&apos;échange BOS · Impact Cap, WAR &amp; 4 Blocs</div>
            <div className="bwr-panel-sub">
              Sélectionne les Bruins sortants à gauche et clique sur &laquo; + Trade &raquo; dans le scanner LNH ci-dessous. Clique sur % Rétention pour simuler 0% / 25% / 50%.
            </div>
          </div>
          {impact.hasActiveTrade && (
            <button
              className="bwr-pill"
              onClick={() => {
                setOutPieces([]);
                setInPieces([]);
              }}
            >
              Réinitialiser l&apos;échange
            </button>
          )}
        </div>

        <div className="bwr-sim-cols">
          {/* Colonne BOS OUT */}
          <div className="bwr-sim-side">
            <div className="bwr-sim-side-head">
              <span className="bwr-sim-tag out">BOS ENVOIE (OUT)</span>
              <span className="bwr-sim-cap-sum">Libère {fmtMoney(impact.capCleared)}</span>
            </div>

            <select
              className="bwr-select-dark"
              value={bosPickId}
              onChange={(e) => addBosOut(e.target.value)}
              aria-label="Ajouter un Bruin sortant"
            >
              <option value="">+ Ajouter un joueur des Bruins à envoyer...</option>
              {bruins
                .filter((p) => !outIds.has(p.identity.nhl_id))
                .map((p) => (
                  <option key={p.identity.nhl_id} value={p.identity.nhl_id}>
                    {p.identity.first_name} {p.identity.last_name} ({p.identity.effective_pos} · OVR {p.overview.index_ovr} · {fmtMoney(p.overview.valuation_3y.cap_hit_m)})
                  </option>
                ))}
            </select>

            <div className="bwr-piece-list">
              {outPieces.length === 0 ? (
                <div className="bwr-piece-empty">Aucun Bruin sélectionné (simulation d&apos;acquisition contre choix/prospects).</div>
              ) : (
                outPieces.map(({ player: p, retentionPct }) => {
                  const netCap = p.overview.valuation_3y.cap_hit_m * (1 - retentionPct / 100);
                  return (
                    <div key={p.identity.nhl_id} className="bwr-piece-row">
                      <img src={p.identity.headshot_url} alt={p.identity.last_name} className="bwr-piece-avatar" />
                      <div className="bwr-piece-info">
                        <div className="bwr-piece-name">
                          {p.identity.first_name} {p.identity.last_name}{" "}
                          <span className="bwr-piece-ovr">OVR {p.overview.index_ovr}</span>
                        </div>
                        <div className="bwr-piece-meta">
                          {p.identity.effective_pos} · 3Y WAR {fmtSigned(p.overview.true_war_3y)} · Net libéré {fmtMoney(netCap)}
                          {hasClause(p.overview.valuation_3y.clause) ? ` · ${p.overview.valuation_3y.clause}` : ""}
                        </div>
                      </div>
                      <button
                        className={`bwr-ret-btn ${retentionPct > 0 ? "active" : ""}`}
                        onClick={() => cycleRetention("out", p.identity.nhl_id)}
                        title="Cliquer pour changer la rétention salariale BOS (0 / 25 / 50%)"
                      >
                        Rét. {retentionPct}%
                      </button>
                      <button
                        className="bwr-rm-btn"
                        onClick={() => setOutPieces((prev) => prev.filter((x) => x.player.identity.nhl_id !== p.identity.nhl_id))}
                        aria-label="Retirer"
                      >
                        ×
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Colonne BOS IN */}
          <div className="bwr-sim-side">
            <div className="bwr-sim-side-head">
              <span className="bwr-sim-tag in">BOS REÇOIT (IN)</span>
              <span className="bwr-sim-cap-sum">Ajoute {fmtMoney(impact.capAdded)}</span>
            </div>

            <div className="bwr-piece-list" style={{ marginTop: 4 }}>
              {inPieces.length === 0 ? (
                <div className="bwr-piece-empty">
                  Clique sur <strong>+ Trade</strong> sur une cible du scanner LNH ci-dessous pour l&apos;intégrer à la simulation.
                </div>
              ) : (
                inPieces.map(({ player: p, retentionPct }) => {
                  const netCap = p.overview.valuation_3y.cap_hit_m * (1 - retentionPct / 100);
                  return (
                    <div key={p.identity.nhl_id} className="bwr-piece-row in">
                      <img src={p.identity.headshot_url} alt={p.identity.last_name} className="bwr-piece-avatar" />
                      <div className="bwr-piece-info">
                        <div className="bwr-piece-name">
                          {p.identity.first_name} {p.identity.last_name}{" "}
                          <span className="bwr-piece-team">{p.identity.team_code}</span>{" "}
                          <span className="bwr-piece-ovr">OVR {p.overview.index_ovr}</span>
                        </div>
                        <div className="bwr-piece-meta">
                          {p.identity.effective_pos} · 3Y WAR {fmtSigned(p.overview.true_war_3y)} · Coût BOS {fmtMoney(netCap)}
                          {hasClause(p.overview.valuation_3y.clause) ? ` · ${p.overview.valuation_3y.clause}` : ""}
                        </div>
                      </div>
                      <button
                        className={`bwr-ret-btn ${retentionPct > 0 ? "active" : ""}`}
                        onClick={() => cycleRetention("in", p.identity.nhl_id)}
                        title="Cliquer pour simuler une rétention du club vendeur (0 / 25 / 50%)"
                      >
                        Rét. {retentionPct}%
                      </button>
                      <button
                        className="bwr-rm-btn"
                        onClick={() => setInPieces((prev) => prev.filter((x) => x.player.identity.nhl_id !== p.identity.nhl_id))}
                        aria-label="Retirer"
                      >
                        ×
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Bandeau Impact Live */}
        <div className="bwr-impact-strip">
          <div className="bwr-imp-cell">
            <span className="bwr-kpi-lbl">Delta Cap BOS</span>
            <span className={`bwr-imp-val ${impact.deltaCap <= 0 ? "pos" : "gold"}`}>
              {fmtMoney(impact.deltaCap, true)}
            </span>
            <span className="bwr-kpi-sub">
              Masse projetée : {fmtMoney(impact.newBosCap)}
            </span>
          </div>

          <div className="bwr-imp-cell">
            <span className="bwr-kpi-lbl">Marge Cap post-trade</span>
            <span className={`bwr-imp-val ${impact.newCapSpace >= 0 ? "pos" : "neg"}`}>
              {fmtMoney(impact.newCapSpace, impact.newCapSpace < 0)}
            </span>
            <span className="bwr-kpi-sub">
              {impact.newCapSpace >= 0 ? `Conforme au plafond $${capCeiling.toFixed(1)}M` : "Dépassement du plafond LNH"}
            </span>
          </div>

          <div className="bwr-imp-cell">
            <span className="bwr-kpi-lbl">Delta 3Y True WAR</span>
            <span className={`bwr-imp-val ${impact.deltaWar3y >= 0 ? "pos" : "neg"}`}>
              {fmtSigned(impact.deltaWar3y)} WAR
            </span>
            <span className="bwr-kpi-sub">
              Saison {artifact.season.slice(2, 4)}-{artifact.season.slice(6, 8)} : {fmtSigned(impact.deltaSeasonWar)} WAR
            </span>
          </div>

          <div className="bwr-imp-cell">
            <span className="bwr-kpi-lbl">Delta Surplus / an</span>
            <span className={`bwr-imp-val ${impact.deltaSurplus >= 0 ? "pos" : "neg"}`}>
              {fmtMoney(impact.deltaSurplus, true)}
            </span>
            <span className="bwr-kpi-sub">Fair Value vs Cap net</span>
          </div>

          <div className="bwr-imp-cell">
            <span className="bwr-kpi-lbl">Bilan 4 Blocs (Patineurs)</span>
            <div className="bwr-dom-deltas">
              {impact.domainDeltas.map((d) => (
                <span key={d.label} className={`bwr-dom-chip ${d.delta > 0.05 ? "pos" : d.delta < -0.05 ? "neg" : ""}`}>
                  {d.label} {fmtSigned(d.delta)}G
                </span>
              ))}
            </div>
          </div>
        </div>

        {impact.clauseWarnings.length > 0 && (
          <div className="bwr-clause-alert">
            ⚠ Clauses de mouvement à lever dans ce scénario : <strong>{impact.clauseWarnings.join(" · ")}</strong>
          </div>
        )}
      </div>

      {/* === 2. NHL TARGET SCANNER (31 AUTRES EQUIPES) === */}
      <div className="bwr-roster-card">
        <div className="bwr-roster-toolbar">
          <div className="bwr-roster-heading">
            <h2>NHL Target Scanner · 31 autres équipes</h2>
            <span>{filteredTargets.length} cibles trouvées / {leagueTargets.length} joueurs</span>
          </div>

          {/* Presets Front-Office BOS */}
          <div className="bwr-filter-row">
            {(
              [
                ["TOP6_C", "Top-6 C"],
                ["TOP6_W", "Top-6 W"],
                ["TOP4_D", "Top-4 D"],
                ["RENTAL", `Rental UFA ${currentEndYear}`],
                ["BARGAIN", "Aubaines +$"],
                ["U25", "Jeunes U25"],
                ["NONE", "Reset"],
              ] as [PresetId, string][]
            ).map(([id, lbl]) => (
              <button
                key={id}
                className={`bwr-pill ${preset === id && id !== "NONE" ? "active" : ""}`}
                onClick={() => applyPreset(id)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {/* Barre de filtres detailles */}
        <div className="bwr-scanner-filters">
          <input
            type="search"
            className="bwr-input-dark"
            placeholder="Chercher un joueur, équipe ou archétype..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPreset("NONE");
            }}
          />

          <div className="bwr-filter-row">
            {(["ALL", "C", "W", "D", "G"] as PosFilter[]).map((pos) => (
              <button
                key={pos}
                className={`bwr-pill ${posFilter === pos ? "active" : ""}`}
                onClick={() => {
                  setPosFilter(pos);
                  setPreset("NONE");
                }}
              >
                {pos}
              </button>
            ))}
          </div>

          <select
            className="bwr-select-dark compact"
            value={teamFilter}
            onChange={(e) => setTeamFilter(e.target.value)}
            aria-label="Filtrer par équipe"
          >
            <option value="ALL">31 équipes</option>
            {otherTeams.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>

          <select
            className="bwr-select-dark compact"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as StatusFilter);
              setPreset("NONE");
            }}
            aria-label="Statut contractuel"
          >
            <option value="ALL">Tous statuts</option>
            <option value="RENTAL">Rental UFA {currentEndYear}</option>
            <option value="UFA">Tous UFA</option>
            <option value="RFA">Tous RFA</option>
            <option value="NO_CLAUSE">Sans clause NMC/NTC</option>
          </select>

          <select
            className="bwr-select-dark compact"
            value={maxCap}
            onChange={(e) => setMaxCap(e.target.value)}
            aria-label="Plafond Cap Hit"
          >
            <option value="ALL">Cap: Tous</option>
            <option value="SPACE">Dans marge BOS (≤{fmtMoney(availableCapForScanner)})</option>
            <option value="10">Cap ≤ $10M</option>
            <option value="7">Cap ≤ $7M</option>
            <option value="5">Cap ≤ $5M</option>
            <option value="3">Cap ≤ $3M</option>
          </select>

          <label className="bwr-inline-ctrl">
            OVR ≥ <strong>{minOvr}</strong>
            <input
              type="range"
              min={30}
              max={90}
              step={2}
              value={minOvr}
              onChange={(e) => {
                setMinOvr(Number(e.target.value));
                setPreset("NONE");
              }}
            />
          </label>

          <label className="bwr-inline-ctrl">
            Âge ≤ <strong>{maxAge}</strong>
            <input
              type="range"
              min={20}
              max={40}
              step={1}
              value={maxAge}
              onChange={(e) => {
                setMaxAge(Number(e.target.value));
                setPreset("NONE");
              }}
            />
          </label>

          <label className="bwr-check-ctrl">
            <input
              type="checkbox"
              checked={onlyPositiveSurplus}
              onChange={(e) => {
                setOnlyPositiveSurplus(e.target.checked);
                setPreset("NONE");
              }}
            />
            Surplus + uniquement
          </label>
        </div>

        {/* Tableau Blanc Pur des Cibles */}
        <div className="bwr-table-wrap">
          <table className="bwr-table">
            <thead>
              <tr>
                <th>Cible &amp; Équipe</th>
                <th className="sortable num-col" onClick={() => handleSort("age")}>Âge{arrow("age")}</th>
                <th className="sortable num-col" onClick={() => handleSort("ovr")}>OVR{arrow("ovr")}</th>
                <th className="sortable num-col" onClick={() => handleSort("war3y")}>3Y WAR{arrow("war3y")}</th>
                <th>Profil 4 Blocs (Pct)</th>
                <th className="sortable num-col" onClick={() => handleSort("cap")}>Cap Hit{arrow("cap")}</th>
                <th className="sortable num-col" onClick={() => handleSort("surplus")}>Surplus / an{arrow("surplus")}</th>
                <th className="sortable" onClick={() => handleSort("expiry")}>Statut &amp; Clause{arrow("expiry")}</th>
                <th className="num-col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredTargets.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: "center", padding: "28px 14px", color: "#64748b" }}>
                    Aucune cible ne correspond à ces critères. Relâche un filtre (OVR, Cap ou Âge) pour élargir la chasse.
                  </td>
                </tr>
              ) : (
                filteredTargets.slice(0, limit).map((p) => {
                  const v = p.overview.valuation_3y;
                  const selected = inIds.has(p.identity.nhl_id);
                  const clauseOk = hasClause(v.clause);
                  const isRental = v.expiry_year <= currentEndYear && v.expiry_status.toUpperCase().includes("UFA");
                  const b0 = getSkaterDomainVal(p, 0).pct;
                  const b1 = getSkaterDomainVal(p, 1).pct;
                  const b2 = getSkaterDomainVal(p, 2).pct;
                  const b3 = getSkaterDomainVal(p, 3).pct;

                  return (
                    <tr
                      key={p.identity.nhl_id}
                      className={selected ? "bwr-row-selected" : ""}
                      onClick={() => onOpenPlayer(p.identity.nhl_id)}
                    >
                      <td>
                        <div className="bwr-player-cell">
                          <img src={p.identity.headshot_url} alt={p.identity.last_name} className="bwr-avatar" loading="lazy" />
                          <div>
                            <div className="bwr-pname-line">
                              <span className="bwr-team-badge">{p.identity.team_code}</span>
                              <span className="bwr-pname">
                                {p.identity.first_name} {p.identity.last_name}
                              </span>
                              <span className="bwr-pos-tag">{p.identity.effective_pos}</span>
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
                        <div className="bwr-cell-main">{fmtSigned(p.overview.true_war_3y)}</div>
                        <div className="bwr-cell-sub">{artifact.season.slice(2, 4)}-{artifact.season.slice(6, 8)}: {fmtSigned(p.overview.season_war)}</div>
                      </td>
                      <td>
                        {p.identity.cohort === "G" ? (
                          <span className="bwr-cell-sub">Gardien · {p.overview.cohort_pct}e pct G</span>
                        ) : (
                          <div className="bwr-mini-blocks">
                            {(
                              [
                                ["OFF", b0],
                                ["CTR", b1],
                                ["DEF", b2],
                                ["DET", b3],
                              ] as [string, number | null][]
                            ).map(([lbl, pct]) => (
                              <span key={lbl} className={`bwr-mb ${pctTone(pct)}`}>
                                {lbl} {pct !== null ? Math.round(pct) : "-"}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="num-col">
                        <div className="bwr-cell-main">{fmtMoney(v.cap_hit_m)}</div>
                        <div className="bwr-cell-sub">FV {fmtMoney(v.fair_value_m)}</div>
                      </td>
                      <td className="num-col">
                        <span className={v.surplus_m >= 0 ? "bwr-surplus-pos" : "bwr-surplus-neg"}>
                          {fmtMoney(v.surplus_m, true)}
                        </span>
                      </td>
                      <td>
                        <span className={`bwr-status-badge ${isRental ? "ufa-soon" : ""}`}>
                          {v.expiry_status} {v.expiry_year}
                        </span>
                        {clauseOk && <span className="bwr-clause-badge">{v.clause}</span>}
                      </td>
                      <td className="num-col">
                        <div className="bwr-action-btns">
                          <button
                            className={`bwr-trade-add-btn ${selected ? "added" : ""}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleTargetIn(p);
                            }}
                          >
                            {selected ? "✓ Dans trade" : "+ Trade"}
                          </button>
                          <button
                            className="bwr-open-btn"
                            onClick={(e) => {
                              e.stopPropagation();
                              onOpenPlayer(p.identity.nhl_id);
                            }}
                          >
                            Carte →
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {filteredTargets.length > limit && (
          <div className="bwr-load-more">
            <button className="bwr-open-btn" onClick={() => setLimit((n) => n + 50)}>
              Afficher 50 cibles de plus ({filteredTargets.length - limit} restantes)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
