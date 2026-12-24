import { useEffect, useMemo, useState } from "react";
import { FzBadge, FzEmptyState, FzKpiStrip, FzPanel, FzSegmented } from "../../ui/Primitives";
import { consumePendingChemTarget, FLAZCO_EVENTS, openPlayerHub, type InjectChemistryDetail } from "../../navigation/flazcoLink";
import { exportLineupBroadcastPng } from "../../export/flazcoBroadcastPng";
import "./chemistry-lab.css";

interface UnitMetrics {
  toi_min: number;
  cf: number;
  ca: number;
  cf_pct: number;
  ff_pct?: number;
  gf: number;
  ga: number;
  xgf: number;
  xga: number;
  xgf_pct: number;
  xgf60: number;
  xga60: number;
  ozs: number;
  dzs: number;
  ozs_pct: number;
  att_grade: string;
  def_grade: string;
}

interface SkaterMeta {
  player_id: number;
  name: string;
  pos: string;
  pos_group: "F" | "D" | "G";
  shoots: string;
  sweater?: number | null;
  headshot?: string | null;
  active: boolean;
  ovr: number;
  archetype: string;
  gp: number;
  g: number;
  a: number;
  pts: number;
  plus_minus: number;
  cap_hit?: number | null;
  s5: UnitMetrics;
  pp_toi_min: number;
  pp_xgf60: number;
  pk_toi_min: number;
  pk_xga60: number;
}

interface LineSlot {
  slot: string;
  players: number[];
  handedness?: string;
  identity: string;
  metrics: UnitMetrics;
  estimated?: boolean;
}

interface SpecialUnit {
  slot: string;
  players: number[];
  exact_unit: boolean;
  metrics: {
    toi_min: number;
    xgf60: number;
    xga60: number;
    cf60?: number;
    ca60?: number;
    gf: number;
    ga: number;
  };
}

interface TrioLedgerRow {
  key: string;
  players: number[];
  names: string[];
  all_active: boolean;
  identity: string;
  metrics: UnitMetrics;
}

interface PairLedgerRow {
  key: string;
  players: number[];
  names: string[];
  handedness: string;
  all_active: boolean;
  identity: string;
  metrics: UnitMetrics;
}

interface WowyPair {
  a: number;
  b: number;
  player_a_name: string;
  player_b_name: string;
  pos_pair: string;
  together: UnitMetrics;
  a_without_b: UnitMetrics;
  b_without_a: UnitMetrics;
  delta_a: number;
  delta_b: number;
  synergy_delta: number;
}

interface TacticalNote {
  tag: string;
  tone: "gold" | "brown" | "pos" | "warn";
  text: string;
}

interface ChemistryArtifact {
  season: string;
  updated_utc: string;
  games_indexed: number;
  team_5v5: UnitMetrics;
  team_pp: UnitMetrics;
  team_pk: UnitMetrics;
  tactical_notes: TacticalNote[];
  default_lineup: {
    forwards: LineSlot[];
    defense: LineSlot[];
    scratches: number[];
    pp: SpecialUnit[];
    pk: SpecialUnit[];
  };
  skaters: SkaterMeta[];
  trios: TrioLedgerRow[];
  pairs: PairLedgerRow[];
  wowy: WowyPair[];
}

type MainTab = "lineup" | "ledger" | "wowy";
type SituationTab = "ev" | "pp" | "pk" | "scratches";
type LedgerSub = "trios" | "pairs";
type LedgerSort = "toi_min" | "xgf_pct" | "cf_pct" | "xgf60" | "xga60" | "ozs_pct";

function gradeClass(g: string): string {
  if (g.startsWith("A")) return "g-a";
  if (g.startsWith("B")) return "g-b";
  if (g.startsWith("C")) return "g-c";
  return "g-d";
}

function attGrade(xgf60: number): string {
  if (xgf60 >= 3.35) return "A+";
  if (xgf60 >= 3.05) return "A";
  if (xgf60 >= 2.8) return "A-";
  if (xgf60 >= 2.6) return "B+";
  if (xgf60 >= 2.4) return "B";
  if (xgf60 >= 2.2) return "B-";
  if (xgf60 >= 1.95) return "C+";
  if (xgf60 >= 1.7) return "C";
  return "D";
}

function defGrade(xga60: number): string {
  if (xga60 <= 1.75) return "A+";
  if (xga60 <= 1.95) return "A";
  if (xga60 <= 2.15) return "A-";
  if (xga60 <= 2.35) return "B+";
  if (xga60 <= 2.55) return "B";
  if (xga60 <= 2.75) return "B-";
  if (xga60 <= 2.95) return "C+";
  if (xga60 <= 3.25) return "C";
  return "D";
}

function comboKey(ids: number[]): string {
  return [...ids].sort((a, b) => a - b).join("-");
}

export function ChemistryLabModule() {
  const [data, setData] = useState<ChemistryArtifact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mainTab, setMainTab] = useState<MainTab>("lineup");
  const [sitTab, setSitTab] = useState<SituationTab>("ev");
  const [ledgerSub, setLedgerSub] = useState<LedgerSub>("trios");
  const [ledgerSort, setLedgerSort] = useState<LedgerSort>("toi_min");
  const [minToi, setMinToi] = useState<string>("15");
  const [search, setSearch] = useState("");
  const [noteIdx, setNoteIdx] = useState(0);

  // Interactive Lineup Lab state (swappable F1-F4, D1-D3, scratches)
  const [fGrid, setFGrid] = useState<number[][]>([]);
  const [dGrid, setDGrid] = useState<number[][]>([]);
  const [scratchIds, setScratchIds] = useState<number[]>([]);
  const [picked, setPicked] = useState<{ kind: "F" | "D" | "S"; row: number; col: number; pid: number } | null>(null);
  const [isCustomLab, setIsCustomLab] = useState(false);
  const [injectedTargets, setInjectedTargets] = useState<SkaterMeta[]>([]);
  const [stagedPid, setStagedPid] = useState<number | null>(null);

  // Ledger & WOWY inspectors
  const [selectedTrioKey, setSelectedTrioKey] = useState<string | null>(null);
  const [selectedPairKey, setSelectedPairKey] = useState<string | null>(null);
  const [focusPid, setFocusPid] = useState<number | null>(null);
  const [selectedWowyKey, setSelectedWowyKey] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    fetch(`${import.meta.env.BASE_URL}data/chemistry_lab.json?v=${Date.now()}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((json: ChemistryArtifact) => {
        if (!alive) return;
        setData(json);
        setFGrid(json.default_lineup.forwards.map((l) => [...l.players]));
        setDGrid(json.default_lineup.defense.map((l) => [...l.players]));
        setScratchIds([...json.default_lineup.scratches]);
        setSelectedTrioKey(json.trios[0]?.key ?? null);
        setSelectedPairKey(json.pairs[0]?.key ?? null);
        const topSkater = json.skaters.find((s) => s.active) ?? json.skaters[0];
        setFocusPid(topSkater?.player_id ?? null);
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : "Failed to load chemistry_lab.json");
      });
    return () => {
      alive = false;
    };
  }, []);


  useEffect(() => {
    if (!data) return;
    const applyTarget = (det: InjectChemistryDetail) => {
      const xgf60 = det.xgf60 ?? 2.65;
      const xga60 = det.xga60 ?? 2.35;
      const xgf_pct = det.xgf_pct ?? Number(((100 * xgf60) / (xgf60 + xga60)).toFixed(1));
      const posRaw = (det.pos ?? "F").toUpperCase();
      const newSkater: SkaterMeta = {
        player_id: det.playerId,
        name: det.name ?? `Target #${det.playerId}`,
        pos: posRaw,
        pos_group: posRaw === "D" ? "D" : "F",
        shoots: (det.shoots ?? "L").toUpperCase() === "R" ? "R" : "L",
        sweater: null,
        headshot: det.headshot ?? null,
        active: true,
        ovr: det.ovr ?? 75,
        archetype: `[${det.team ?? "NHL"} TARGET] ${det.archetype ?? "Trade Target"}`,
        gp: det.gp ?? 0,
        g: det.g ?? 0,
        a: det.a ?? 0,
        pts: det.pts ?? 0,
        plus_minus: 0,
        cap_hit: null,
        s5: {
          toi_min: 180,
          cf: 0,
          ca: 0,
          cf_pct: det.cf_pct ?? xgf_pct,
          gf: 0,
          ga: 0,
          xgf: 0,
          xga: 0,
          xgf_pct,
          xgf60,
          xga60,
          ozs: 0,
          dzs: 0,
          ozs_pct: det.ozs_pct ?? 52,
          att_grade: attGrade(xgf60),
          def_grade: defGrade(xga60),
        },
        pp_toi_min: 0,
        pp_xgf60: 0,
        pk_toi_min: 0,
        pk_xga60: 0,
      };
      setInjectedTargets((prev) => [...prev.filter((x) => x.player_id !== newSkater.player_id), newSkater]);
      setScratchIds((prev) => (prev.includes(newSkater.player_id) ? prev : [...prev, newSkater.player_id]));
      setMainTab("lineup");
      setSitTab("ev");
      setStagedPid(newSkater.player_id);
    };

    const pending = consumePendingChemTarget();
    if (pending) applyTarget(pending);

    const onInject = (ev: Event) => {
      const detail = (ev as CustomEvent<InjectChemistryDetail>).detail;
      if (detail?.playerId) applyTarget(detail);
    };
    window.addEventListener(FLAZCO_EVENTS.injectChemistry, onInject);
    return () => window.removeEventListener(FLAZCO_EVENTS.injectChemistry, onInject);
  }, [data]);

  useEffect(() => {
    if (stagedPid == null) return;
    const idx = scratchIds.indexOf(stagedPid);
    if (idx !== -1) {
      setPicked({ kind: "S", row: idx, col: 0, pid: stagedPid });
      setStagedPid(null);
    }
  }, [stagedPid, scratchIds]);

  const skaterMap = useMemo(() => {
    const m = new Map<number, SkaterMeta>();
    data?.skaters.forEach((s) => m.set(s.player_id, s));
    injectedTargets.forEach((s) => m.set(s.player_id, s));
    return m;
  }, [data, injectedTargets]);


  const lastNameCounts = useMemo(() => {
    const counts = new Map<string, number>();
    data?.skaters.forEach((s) => {
      const last = s.name.trim().split(/\s+/).pop() ?? s.name;
      counts.set(last, (counts.get(last) ?? 0) + 1);
    });
    return counts;
  }, [data]);

  const shortLabel = (full: string): string => {
    const parts = full.trim().split(/\s+/);
    if (parts.length < 2) return full;
    const last = parts[parts.length - 1];
    return (lastNameCounts.get(last) ?? 0) > 1 ? `${parts[0][0]}. ${last}` : last;
  };

  const trioMap = useMemo(() => {
    const m = new Map<string, TrioLedgerRow>();
    data?.trios.forEach((t) => m.set(t.key, t));
    return m;
  }, [data]);

  const pairMap = useMemo(() => {
    const m = new Map<string, PairLedgerRow>();
    data?.pairs.forEach((p) => m.set(p.key, p));
    return m;
  }, [data]);

  const evaluateUnit = (ids: number[], kind: "F" | "D"): { metrics: UnitMetrics; identity: string; estimated: boolean } => {
    const key = comboKey(ids);
    const exact = kind === "F" ? trioMap.get(key) : pairMap.get(key);
    if (exact) {
      return { metrics: exact.metrics, identity: exact.identity, estimated: false };
    }
    const members = ids.map((id) => skaterMap.get(id)).filter(Boolean) as SkaterMeta[];
    const n = Math.max(1, members.length);
    const xgf60 = Number((members.reduce((s, p) => s + p.s5.xgf60, 0) / n).toFixed(2));
    const xga60 = Number((members.reduce((s, p) => s + p.s5.xga60, 0) / n).toFixed(2));
    const cf_pct = Number((members.reduce((s, p) => s + p.s5.cf_pct, 0) / n).toFixed(1));
    const ozs_pct = Number((members.reduce((s, p) => s + p.s5.ozs_pct, 0) / n).toFixed(1));
    const xgf_pct = xgf60 + xga60 > 0 ? Number(((100 * xgf60) / (xgf60 + xga60)).toFixed(1)) : 50.0;
    const identity =
      kind === "F"
        ? xgf60 >= 2.75
          ? "SCORING LINE"
          : xga60 <= 2.2
            ? "SHUTDOWN LINE"
            : xgf_pct >= 52
              ? "TWO-WAY DRIVERS"
              : "CHECKING / DEPTH"
        : xgf_pct >= 54 && xga60 <= 2.3
          ? "TOP-PAIR DRIVERS"
          : xga60 <= 2.15
            ? "SHUTDOWN PAIR"
            : xgf60 >= 2.6
              ? "PUCK-MOVING PAIR"
              : "TWO-WAY PAIR";
    return {
      estimated: true,
      identity,
      metrics: {
        toi_min: 0,
        cf: 0,
        ca: 0,
        cf_pct,
        gf: 0,
        ga: 0,
        xgf: 0,
        xga: 0,
        xgf_pct,
        xgf60,
        xga60,
        ozs: 0,
        dzs: 0,
        ozs_pct,
        att_grade: attGrade(xgf60),
        def_grade: defGrade(xga60),
      },
    };
  };

  // Live Assistant GM notes (recalculated when Lab lineup is modified)
  const liveNotes = useMemo<TacticalNote[]>(() => {
    if (!data) return [];
    if (!isCustomLab) return data.tactical_notes;
    const out: TacticalNote[] = [];
    dGrid.forEach((pair, idx) => {
      const s0 = skaterMap.get(pair[0]);
      const s1 = skaterMap.get(pair[1]);
      if (s0 && s1 && s0.shoots === s1.shoots) {
        out.push({
          tag: "LAB HANDEDNESS",
          tone: "warn",
          text: `Custom D${idx + 1} (${shortLabel(s0.name)} - ${shortLabel(s1.name)}) is a same-hand ${s0.shoots}/${s1.shoots} pairing.`,
        });
      }
    });
    const evF = fGrid.map((line, i) => ({ slot: `F${i + 1}`, ids: line, ...evaluateUnit(line, "F") }));
    const bestF = [...evF].sort((a, b) => b.metrics.xgf_pct - a.metrics.xgf_pct)[0];
    if (bestF) {
      const names = bestF.ids.map((id) => shortLabel(skaterMap.get(id)?.name ?? "")).join(" - ");
      out.push({
        tag: "LAB ENGINE LINE",
        tone: "gold",
        text: `Custom ${bestF.slot} (${names}) projects at ${bestF.metrics.xgf_pct.toFixed(1)}% xGF% (${bestF.metrics.att_grade} ATT / ${bestF.metrics.def_grade} DEF).`,
      });
    }
    return out.length > 0 ? out : data.tactical_notes;
  }, [data, isCustomLab, fGrid, dGrid, skaterMap, trioMap, pairMap]);

  const handleTileClick = (kind: "F" | "D" | "S", row: number, col: number, pid: number) => {
    if (!picked) {
      setPicked({ kind, row, col, pid });
      return;
    }
    if (picked.kind === kind && picked.row === row && picked.col === col) {
      setPicked(null);
      return;
    }
    // Swap the two slots
    const nextF = fGrid.map((r) => [...r]);
    const nextD = dGrid.map((r) => [...r]);
    const nextS = [...scratchIds];

    const setSlot = (t: { kind: "F" | "D" | "S"; row: number; col: number }, val: number) => {
      if (t.kind === "F") nextF[t.row][t.col] = val;
      else if (t.kind === "D") nextD[t.row][t.col] = val;
      else nextS[t.row] = val;
    };

    setSlot(picked, pid);
    setSlot({ kind, row, col }, picked.pid);
    setFGrid(nextF);
    setDGrid(nextD);
    setScratchIds(nextS);
    setIsCustomLab(true);
    setPicked(null);
    setNoteIdx(0);
  };

  const resetLineup = () => {
    if (!data) return;
    setFGrid(data.default_lineup.forwards.map((l) => [...l.players]));
    setDGrid(data.default_lineup.defense.map((l) => [...l.players]));
    setScratchIds([...data.default_lineup.scratches]);
    setIsCustomLab(false);
    setInjectedTargets([]);
    setStagedPid(null);
    setPicked(null);
    setNoteIdx(0);
  };

  const filteredTrios = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return [...data.trios]
      .filter((t) => t.metrics.toi_min >= Number(minToi))
      .filter((t) => !q || t.names.some((n) => n.toLowerCase().includes(q)) || t.identity.toLowerCase().includes(q))
      .sort((a, b) =>
        ledgerSort === "xga60"
          ? a.metrics.xga60 - b.metrics.xga60
          : b.metrics[ledgerSort] - a.metrics[ledgerSort]
      );
  }, [data, minToi, search, ledgerSort]);

  const filteredPairs = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return [...data.pairs]
      .filter((p) => p.metrics.toi_min >= Number(minToi))
      .filter((p) => !q || p.names.some((n) => n.toLowerCase().includes(q)) || p.identity.toLowerCase().includes(q))
      .sort((a, b) =>
        ledgerSort === "xga60"
          ? a.metrics.xga60 - b.metrics.xga60
          : b.metrics[ledgerSort] - a.metrics[ledgerSort]
      );
  }, [data, minToi, search, ledgerSort]);

  const focusWowyRows = useMemo(() => {
    if (!data || focusPid == null) return [];
    return data.wowy
      .filter((w) => w.a === focusPid || w.b === focusPid)
      .map((w) => {
        const isA = w.a === focusPid;
        const mateId = isA ? w.b : w.a;
        const mateName = isA ? w.player_b_name : w.player_a_name;
        const focusWo = isA ? w.a_without_b : w.b_without_a;
        const mateWo = isA ? w.b_without_a : w.a_without_b;
        const focusDelta = isA ? w.delta_a : w.delta_b;
        const mateDelta = isA ? w.delta_b : w.delta_a;
        return {
          key: `${w.a}-${w.b}`,
          mateId,
          mateName,
          matePos: skaterMap.get(mateId)?.pos ?? "",
          together: w.together,
          focusWo,
          mateWo,
          focusDelta,
          mateDelta,
          synergy: w.synergy_delta,
        };
      })
      .sort((a, b) => b.together.toi_min - a.together.toi_min);
  }, [data, focusPid, skaterMap]);

  const activeWowy = useMemo(() => {
    return focusWowyRows.find((r) => r.key === selectedWowyKey) ?? focusWowyRows[0] ?? null;
  }, [focusWowyRows, selectedWowyKey]);

  if (error) {
    return (
      <FzEmptyState
        title="Chemistry Lab Data Unavailable"
        detail={`Could not load chemistry_lab.json (${error}). Run python -m engine.chemistry_lab --season 20262027.`}
      />
    );
  }
  if (!data) {
    return <FzEmptyState title="Opening Chemistry Lab..." detail="Computing 5v5 trios, defense pairs and WOWY matrices." />;
  }

  const topTrio = data.trios.find((t) => t.metrics.toi_min >= 25) ?? data.trios[0];
  const topPair = data.pairs.find((p) => p.metrics.toi_min >= 40) ?? data.pairs[0];
  const topSyn = [...data.wowy]
    .filter((w) => w.together.toi_min >= 35 && w.a_without_b.toi_min >= 15 && w.b_without_a.toi_min >= 15)
    .sort((a, b) => b.synergy_delta - a.synergy_delta)[0];
  const currentNote = liveNotes[noteIdx % Math.max(1, liveNotes.length)];
  const focusPlayer = focusPid != null ? skaterMap.get(focusPid) ?? null : null;

  const inspectedTrio = filteredTrios.find((t) => t.key === selectedTrioKey) ?? filteredTrios[0] ?? null;
  const inspectedPair = filteredPairs.find((p) => p.key === selectedPairKey) ?? filteredPairs[0] ?? null;


  const handleExportLineupPng = () => {
    if (!data) return;
    const toUnit = (ids: number[], slot: string, kind: "F" | "D") => {
      const ev = evaluateUnit(ids, kind);
      const skaters = ids
        .map((id) => skaterMap.get(id))
        .filter((s): s is SkaterMeta => Boolean(s))
        .map((s) => ({
          name: s.name,
          shortName: shortLabel(s.name),
          sweater: s.sweater,
          pos: s.pos,
          shoots: s.shoots,
          ovr: s.ovr,
          gp: s.gp,
          g: s.g,
          a: s.a,
          pts: s.pts,
          xgfPct: s.s5.xgf_pct,
        }));
      const h0 = skaterMap.get(ids[0])?.shoots ?? "L";
      const h1 = skaterMap.get(ids[1])?.shoots ?? "R";
      return {
        slot,
        identity: ev.identity,
        handedness: kind === "D" ? `${h0}-${h1}` : undefined,
        estimated: ev.estimated,
        toiMin: ev.metrics.toi_min,
        xgfPct: ev.metrics.xgf_pct,
        xgf60: ev.metrics.xgf60,
        xga60: ev.metrics.xga60,
        ozsPct: ev.metrics.ozs_pct,
        attGrade: ev.metrics.att_grade,
        defGrade: ev.metrics.def_grade,
        skaters,
      };
    };

    void exportLineupBroadcastPng({
      season: data.season,
      gamesIndexed: data.games_indexed,
      isCustomLab,
      teamXgfPct: data.team_5v5.xgf_pct,
      teamCfPct: data.team_5v5.cf_pct,
      teamGf: data.team_5v5.gf,
      teamGa: data.team_5v5.ga,
      noteTag: currentNote?.tag,
      noteText: currentNote?.text,
      forwards: fGrid.map((ids, i) => toUnit(ids, `F${i + 1}`, "F")),
      defense: dGrid.map((ids, i) => toUnit(ids, `D${i + 1}`, "D")),
    });
  };

  const renderPlayerTile = (pid: number, kind: "F" | "D" | "S", row: number, col: number, swappable = true) => {
    const p = skaterMap.get(pid);
    if (!p) return null;
    const isPicked = swappable && picked?.kind === kind && picked?.row === row && picked?.col === col;
    const ovrCls = p.ovr >= 68 ? "" : p.ovr >= 52 ? "mid" : "low";
    return (
      <button
        key={`${kind}-${row}-${col}-${pid}`}
        type="button"
        className={`chem-player-tile ${isPicked ? "is-picked" : ""}`}
        onClick={() => (swappable ? handleTileClick(kind, row, col, pid) : setFocusPid(pid))}
        title={swappable ? "Click to pick & swap with another skater in Lab Mode" : p.name}
      >
        <div className="chem-tile-head">
          <div className="chem-tile-id">
            {p.headshot ? (
              <img src={p.headshot} alt={p.name} className="chem-avatar" />
            ) : (
              <span className="chem-avatar-fallback">{p.sweater ?? p.pos}</span>
            )}
            <div style={{ minWidth: 0 }}>
              <div className="chem-pname">{p.name}</div>
              <div className="chem-pmeta">
                {p.sweater != null ? `#${p.sweater} · ` : ""}
                {p.pos} · {p.shoots}H
              </div>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 5, flexShrink: 0 }}>
            <span
              role="button"
              tabIndex={0}
              className="chem-hub-chip"
              title="Open Player Hub"
              onClick={(e) => {
                e.stopPropagation();
                openPlayerHub({ playerId: p.player_id, name: p.name, team: "BOS" });
              }}
            >
              Hub
            </span>
            <span className={`chem-ovr-pill ${ovrCls}`}>{p.ovr}</span>
          </div>
        </div>
        <div className="chem-tile-arch">{p.archetype}</div>
        <div className="chem-tile-stats">
          <span>
            {p.gp} GP · {p.g}-{p.a}—{p.pts}
          </span>
          <strong style={{ color: p.s5.xgf_pct >= 52 ? "#4ADE80" : p.s5.xgf_pct <= 47 ? "#F26464" : "#FFB81C" }}>
            {p.s5.xgf_pct.toFixed(1)}% xGF
          </strong>
        </div>
      </button>
    );
  };

  return (
    <div className="fz-stack">
      <FzKpiStrip
        columns={4}
        items={[
          {
            label: "BOS 5v5 Team Control",
            value: `${data.team_5v5.xgf_pct.toFixed(1)}% xGF%`,
            sub: `${data.games_indexed} GP · ${data.team_5v5.gf}-${data.team_5v5.ga} GF-GA · ${data.team_5v5.cf_pct.toFixed(1)}% CF%`,
            tone: "gold",
            highlight: true,
          },
          {
            label: "Top 5v5 Forward Trio",
            value: topTrio ? `${topTrio.metrics.xgf_pct.toFixed(1)}% xGF%` : "—",
            sub: topTrio
              ? `${topTrio.names.map((n) => shortLabel(n)).join(" - ")} (${topTrio.metrics.toi_min.toFixed(0)}m)`
              : "No trio sample",
            tone: "brown",
          },
          {
            label: "Top 5v5 Defense Pair",
            value: topPair ? `${topPair.metrics.xgf_pct.toFixed(1)}% xGF%` : "—",
            sub: topPair
              ? `${topPair.names.map((n) => shortLabel(n)).join(" - ")} (${topPair.handedness} · ${topPair.metrics.toi_min.toFixed(0)}m)`
              : "No pair sample",
          },
          {
            label: "Top 5v5 WOWY Synergy",
            value: topSyn ? `+${topSyn.synergy_delta.toFixed(1)}% xGF` : "—",
            sub: topSyn
              ? `${shortLabel(topSyn.player_a_name)} + ${shortLabel(topSyn.player_b_name)} (${topSyn.together.toi_min.toFixed(0)}m)`
              : "Minimum 35m together",
          },
        ]}
      />

      {currentNote && (
        <div className="chem-gm-banner">
          <div className="chem-gm-left">
            <FzBadge tone={currentNote.tone === "warn" ? "neg" : currentNote.tone}>
              ASSISTANT GM · {currentNote.tag}
            </FzBadge>
            <div className="chem-gm-text">{currentNote.text}</div>
          </div>
          <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
            {isCustomLab && (
              <button type="button" className="chem-gm-btn" onClick={resetLineup} style={{ borderColor: "#FFB81C", color: "#FFB81C" }}>
                Reset Actual Lines
              </button>
            )}
            {liveNotes.length > 1 && (
              <button type="button" className="chem-gm-btn" onClick={() => setNoteIdx((i) => i + 1)}>
                Next Note ({(noteIdx % liveNotes.length) + 1}/{liveNotes.length})
              </button>
            )}
          </div>
        </div>
      )}

      <div className="fz-toolbar">
        <FzSegmented<MainTab>
          value={mainTab}
          onChange={setMainTab}
          options={[
            { value: "lineup", label: "Lineup & Tactics Lab" },
            { value: "ledger", label: "5v5 Trios & Pairs", count: data.trios.length + data.pairs.length },
            { value: "wowy", label: "5v5 WOWY Matrix", count: data.wowy.length },
          ]}
        />
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="chem-gm-btn"
            style={{ background: "rgba(255, 184, 28, 0.14)", borderColor: "#FFB81C", color: "#FFB81C" }}
            onClick={handleExportLineupPng}
            title="Download 1920x1080 Broadcast PNG for X (@florianazcon)"
          >
            Export PNG (X)
          </button>
          <FzBadge tone={isCustomLab ? "gold" : "brown"}>
          {isCustomLab ? "LAB MODE ACTIVE (CUSTOM)" : `STINTS_XG ENGINE · ${data.season.slice(0, 4)}-${data.season.slice(6)}`}
        </FzBadge>
        </div>
      </div>

      {/* TAB 1: INTERACTIVE LINEUP & TACTICS LAB */}
      {mainTab === "lineup" && (
        <div className="fz-stack">
          <div className="fz-toolbar">
            <FzSegmented<SituationTab>
              size="sm"
              value={sitTab}
              onChange={setSitTab}
              options={[
                { value: "ev", label: "Even Strength (F1–F4 / D1–D3)" },
                { value: "pp", label: "Power Play (PP1–PP2)" },
                { value: "pk", label: "Penalty Kill (PK1–PK2)" },
                { value: "scratches", label: "Scratches & Depth", count: scratchIds.length },
              ]}
            />
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: picked ? "#FFB81C" : "#969696" }}>
              {picked
                ? `Selected: ${skaterMap.get(picked.pid)?.name} — click any other slot to swap`
                : "Lab Mode: click any two skater tiles to swap & recalculate ATT/DEF grades"}
            </span>
          </div>

          {sitTab === "ev" && (
            <div className="fz-stack">
              <FzPanel
                kicker="5v5 FORWARD COMBINATIONS (LW · C · RW)"
                title="Forward Lines (F1–F4)"
                subtitle="Right column displays THE LINE tactical identity, real 5v5 TOI, OZS% deployment and objective ATT / DEF grades."
                accent="gold"
              >
                <div className="chem-lineup-stack">
                  {fGrid.map((line, rIdx) => {
                    const ev = evaluateUnit(line, "F");
                    return (
                      <div key={`f-row-${rIdx}`} className={`chem-unit-row ${rIdx === 0 ? "is-top" : ""}`}>
                        <div className="chem-unit-slot">F{rIdx + 1}</div>
                        <div className="chem-tiles-3">
                          {line.map((pid, cIdx) => renderPlayerTile(pid, "F", rIdx, cIdx, true))}
                        </div>
                        <div className="chem-unit-summary">
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                            <span className="chem-unit-title">{ev.identity}</span>
                            <FzBadge tone={ev.estimated ? "brown" : "gold"}>
                              {ev.estimated ? "EST. LAB" : `${ev.metrics.toi_min.toFixed(0)} MIN`}
                            </FzBadge>
                          </div>
                          <div className="chem-grades-row">
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">ATT</span>
                              <span className={`chem-grade-val ${gradeClass(ev.metrics.att_grade)}`}>{ev.metrics.att_grade}</span>
                            </div>
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">DEF</span>
                              <span className={`chem-grade-val ${gradeClass(ev.metrics.def_grade)}`}>{ev.metrics.def_grade}</span>
                            </div>
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">xGF%</span>
                              <span className="chem-grade-val" style={{ color: ev.metrics.xgf_pct >= 52 ? "#4ADE80" : ev.metrics.xgf_pct <= 47 ? "#F26464" : "#FFFFFF", fontSize: 16 }}>
                                {ev.metrics.xgf_pct.toFixed(1)}%
                              </span>
                            </div>
                          </div>
                          <div>
                            <div style={{ display: "flex", justifyContent: "space-between", fontFamily: "var(--font-mono)", fontSize: 9.5, color: "#A0A0A0", marginBottom: 3 }}>
                              <span>OZS {ev.metrics.ozs_pct.toFixed(0)}%</span>
                              <span>
                                {ev.metrics.xgf60.toFixed(2)} / {ev.metrics.xga60.toFixed(2)} xG/60
                              </span>
                            </div>
                            <div className="chem-oz-bar">
                              <div className="chem-oz-fill" style={{ width: `${Math.min(100, Math.max(0, ev.metrics.ozs_pct))}%` }} />
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </FzPanel>

              <FzPanel
                kicker="5v5 DEFENSE PAIRINGS (LD · RD)"
                title="Defense Pairs (D1–D3)"
                subtitle="Includes handedness balance (L-R vs same-hand), defensive zone workload and xGA/60 suppression grade."
                accent="brown"
              >
                <div className="chem-lineup-stack">
                  {dGrid.map((pair, rIdx) => {
                    const ev = evaluateUnit(pair, "D");
                    const h0 = skaterMap.get(pair[0])?.shoots ?? "L";
                    const h1 = skaterMap.get(pair[1])?.shoots ?? "R";
                    const sameHand = h0 === h1;
                    return (
                      <div key={`d-row-${rIdx}`} className={`chem-unit-row ${rIdx === 0 ? "is-top" : ""}`}>
                        <div className="chem-unit-slot is-def">D{rIdx + 1}</div>
                        <div className="chem-tiles-2">
                          {pair.map((pid, cIdx) => renderPlayerTile(pid, "D", rIdx, cIdx, true))}
                        </div>
                        <div className="chem-unit-summary">
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                            <span className="chem-unit-title">{ev.identity}</span>
                            <div style={{ display: "flex", gap: 4 }}>
                              <FzBadge tone={sameHand ? "neg" : "neutral"}>{h0}-{h1}</FzBadge>
                              <FzBadge tone={ev.estimated ? "brown" : "gold"}>
                                {ev.estimated ? "EST." : `${ev.metrics.toi_min.toFixed(0)}m`}
                              </FzBadge>
                            </div>
                          </div>
                          <div className="chem-grades-row">
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">ATT</span>
                              <span className={`chem-grade-val ${gradeClass(ev.metrics.att_grade)}`}>{ev.metrics.att_grade}</span>
                            </div>
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">DEF</span>
                              <span className={`chem-grade-val ${gradeClass(ev.metrics.def_grade)}`}>{ev.metrics.def_grade}</span>
                            </div>
                            <div className="chem-grade-box">
                              <span className="chem-grade-lbl">xGF%</span>
                              <span className="chem-grade-val" style={{ color: ev.metrics.xgf_pct >= 52 ? "#4ADE80" : ev.metrics.xgf_pct <= 47 ? "#F26464" : "#FFFFFF", fontSize: 16 }}>
                                {ev.metrics.xgf_pct.toFixed(1)}%
                              </span>
                            </div>
                          </div>
                          <div>
                            <div style={{ display: "flex", justifyContent: "space-between", fontFamily: "var(--font-mono)", fontSize: 9.5, color: "#A0A0A0", marginBottom: 3 }}>
                              <span>OZS {ev.metrics.ozs_pct.toFixed(0)}%</span>
                              <span>
                                {ev.metrics.xgf60.toFixed(2)} / {ev.metrics.xga60.toFixed(2)} xG/60
                              </span>
                            </div>
                            <div className="chem-oz-bar">
                              <div className="chem-oz-fill" style={{ width: `${Math.min(100, Math.max(0, ev.metrics.ozs_pct))}%` }} />
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </FzPanel>
            </div>
          )}

          {sitTab === "pp" && (
            <FzPanel
              kicker={`BOSTON POWER PLAY · ${data.team_pp.xgf60.toFixed(2)} xGF/60 · ${data.team_pp.gf} GF`}
              title="Power Play Units (PP1 & PP2)"
              subtitle="Built from actual man-advantage TOI in stints_xg.parquet."
              accent="gold"
            >
              <div className="chem-lineup-stack">
                {data.default_lineup.pp.map((u, idx) => (
                  <div key={u.slot} className={`chem-unit-row ${idx === 0 ? "is-top" : ""}`}>
                    <div className="chem-unit-slot">{u.slot}</div>
                    <div className="chem-tiles-5">
                      {u.players.map((pid, cIdx) => renderPlayerTile(pid, "F", idx, cIdx, false))}
                    </div>
                    <div className="chem-unit-summary">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span className="chem-unit-title">THE UNIT ({u.slot})</span>
                        <FzBadge tone="gold">{u.metrics.toi_min.toFixed(1)} MIN</FzBadge>
                      </div>
                      <div className="chem-grades-row">
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">xGF/60</span>
                          <span className="chem-grade-val g-a" style={{ fontSize: 16 }}>{u.metrics.xgf60.toFixed(2)}</span>
                        </div>
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">PP GF</span>
                          <span className="chem-grade-val g-b" style={{ fontSize: 16 }}>{u.metrics.gf}</span>
                        </div>
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">UNIT</span>
                          <span className="chem-grade-val" style={{ fontSize: 13, color: "#D4D4D4" }}>
                            {u.exact_unit ? "EXACT" : "CORE"}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </FzPanel>
          )}

          {sitTab === "pk" && (
            <FzPanel
              kicker={`BOSTON PENALTY KILL · ${data.team_pk.xga60.toFixed(2)} xGA/60 · ${data.team_pk.ga} GA`}
              title="Penalty Kill Units (PK1 & PK2)"
              subtitle="Shorthanded 2F + 2D pairings ranked by PK deployment and shot suppression."
              accent="brown"
            >
              <div className="chem-lineup-stack">
                {data.default_lineup.pk.map((u, idx) => (
                  <div key={u.slot} className="chem-unit-row">
                    <div className="chem-unit-slot is-def">{u.slot}</div>
                    <div className="chem-tiles-4">
                      {u.players.map((pid, cIdx) => renderPlayerTile(pid, "D", idx, cIdx, false))}
                    </div>
                    <div className="chem-unit-summary">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span className="chem-unit-title">THE UNIT ({u.slot})</span>
                        <FzBadge tone="brown">{u.metrics.toi_min.toFixed(1)} MIN</FzBadge>
                      </div>
                      <div className="chem-grades-row">
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">xGA/60</span>
                          <span className="chem-grade-val g-b" style={{ fontSize: 16 }}>{u.metrics.xga60.toFixed(2)}</span>
                        </div>
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">PK GA</span>
                          <span className="chem-grade-val" style={{ fontSize: 16, color: "#FFFFFF" }}>{u.metrics.ga}</span>
                        </div>
                        <div className="chem-grade-box">
                          <span className="chem-grade-lbl">UNIT</span>
                          <span className="chem-grade-val" style={{ fontSize: 13, color: "#D4D4D4" }}>
                            {u.exact_unit ? "EXACT" : "CORE"}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </FzPanel>
          )}

          {sitTab === "scratches" && (
            <FzPanel
              kicker="EXTRA SKATERS & INJURY / CALL-UP DEPTH"
              title={`Active Roster Extras (${scratchIds.length})`}
              subtitle="Click any extra skater, then switch back to Even Strength and click a line slot to swap them into the lineup."
              accent="brown"
            >
              {scratchIds.length > 0 ? (
                <div className="chem-tiles-4">
                  {scratchIds.map((pid, idx) => renderPlayerTile(pid, "S", idx, 0, true))}
                </div>
              ) : (
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "#969696" }}>
                  All active roster skaters are currently dressed in F1–F4 and D1–D3.
                </div>
              )}
            </FzPanel>
          )}
        </div>
      )}

      {/* TAB 2: 5v5 TRIOS & PAIRS LEDGER */}
      {mainTab === "ledger" && (
        <div className="fz-stack">
          <div className="fz-toolbar">
            <FzSegmented<LedgerSub>
              size="sm"
              value={ledgerSub}
              onChange={setLedgerSub}
              options={[
                { value: "trios", label: "Forward Trios (3F)", count: filteredTrios.length },
                { value: "pairs", label: "Defense Pairs (2D)", count: filteredPairs.length },
              ]}
            />
            <div className="fz-toolbar-right">
              <FzSegmented<string>
                size="sm"
                value={minToi}
                onChange={setMinToi}
                options={[
                  { value: "5", label: "5+ min" },
                  { value: "15", label: "15+ min" },
                  { value: "35", label: "35+ min" },
                ]}
              />
              <input
                type="search"
                className="v24-search"
                placeholder="Filter player or identity..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          <div className="chem-workspace">
            <FzPanel
              kicker="5v5 COMBINATIONS FROM STINTS_XG.PARQUET"
              title={ledgerSub === "trios" ? "Boston Bruins 5v5 Forward Trios" : "Boston Bruins 5v5 Defense Pairs"}
              subtitle="Click any column header to sort, or click a row to inspect full shot & zone deployment."
              flush
            >
              <div className="fz-table-wrap">
                <table className="fz-table po-wide">
                  <thead>
                    <tr>
                      <th className="left">Combination</th>
                      <th className="left">Identity</th>
                      <th className={`sortable ${ledgerSort === "toi_min" ? "sorted" : ""}`} onClick={() => setLedgerSort("toi_min")}>TOI</th>
                      <th className={`sortable ${ledgerSort === "xgf_pct" ? "sorted" : ""}`} onClick={() => setLedgerSort("xgf_pct")}>xGF%</th>
                      <th className={`sortable ${ledgerSort === "cf_pct" ? "sorted" : ""}`} onClick={() => setLedgerSort("cf_pct")}>CF%</th>
                      <th className={`sortable ${ledgerSort === "xgf60" ? "sorted" : ""}`} onClick={() => setLedgerSort("xgf60")}>xGF/60</th>
                      <th className={`sortable ${ledgerSort === "xga60" ? "sorted" : ""}`} onClick={() => setLedgerSort("xga60")}>xGA/60</th>
                      <th>GF-GA</th>
                      <th className={`sortable ${ledgerSort === "ozs_pct" ? "sorted" : ""}`} onClick={() => setLedgerSort("ozs_pct")}>OZS%</th>
                      <th className="center">ATT/DEF</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(ledgerSub === "trios" ? filteredTrios : filteredPairs).map((row) => {
                      const isSel = ledgerSub === "trios" ? inspectedTrio?.key === row.key : inspectedPair?.key === row.key;
                      return (
                        <tr
                          key={row.key}
                          className={isSel ? "is-selected" : ""}
                          onClick={() => (ledgerSub === "trios" ? setSelectedTrioKey(row.key) : setSelectedPairKey(row.key))}
                        >
                          <td className="left">
                            <strong style={{ color: row.all_active ? "#FFFFFF" : "#A0A0A0", fontFamily: "var(--font-sans)", fontSize: 13 }}>
                              {row.names.map((n) => shortLabel(n)).join(" — ")}
                            </strong>
                            {"handedness" in row && typeof row.handedness === "string" && (
                              <span style={{ marginLeft: 6, fontSize: 10, color: "#B87D56" }}>({row.handedness})</span>
                            )}
                          </td>
                          <td className="left dim">{row.identity}</td>
                          <td><strong>{row.metrics.toi_min.toFixed(1)}</strong></td>
                          <td style={{ color: row.metrics.xgf_pct >= 53 ? "#4ADE80" : row.metrics.xgf_pct <= 47 ? "#F26464" : "#FFB81C", fontWeight: 800 }}>
                            {row.metrics.xgf_pct.toFixed(1)}%
                          </td>
                          <td className="dim">{row.metrics.cf_pct.toFixed(1)}%</td>
                          <td>{row.metrics.xgf60.toFixed(2)}</td>
                          <td className="dim">{row.metrics.xga60.toFixed(2)}</td>
                          <td style={{ color: row.metrics.gf > row.metrics.ga ? "#4ADE80" : row.metrics.gf < row.metrics.ga ? "#F26464" : "#C4C4C4" }}>
                            {row.metrics.gf}-{row.metrics.ga}
                          </td>
                          <td className="dim">{row.metrics.ozs_pct.toFixed(0)}%</td>
                          <td className="center">
                            <strong className={gradeClass(row.metrics.att_grade)}>{row.metrics.att_grade}</strong>
                            <span style={{ color: "#666" }}> / </span>
                            <strong className={gradeClass(row.metrics.def_grade)}>{row.metrics.def_grade}</strong>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </FzPanel>

            <aside className="chem-inspector">
              {(ledgerSub === "trios" ? inspectedTrio : inspectedPair) && (() => {
                const u = (ledgerSub === "trios" ? inspectedTrio : inspectedPair)!;
                return (
                  <FzPanel
                    kicker="5v5 UNIT INSPECTOR"
                    title={u.names.map((n) => shortLabel(n)).join(" - ")}
                    accent="gold"
                    right={<FzBadge tone="gold">{u.metrics.toi_min.toFixed(1)} MIN</FzBadge>}
                  >
                    <div className="fz-stack">
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                        <FzBadge tone="brown">{u.identity}</FzBadge>
                        {"handedness" in u && typeof u.handedness === "string" && <FzBadge tone="neutral">{u.handedness}</FzBadge>}
                        <FzBadge tone="pos">ATT {u.metrics.att_grade}</FzBadge>
                        <FzBadge tone="gold">DEF {u.metrics.def_grade}</FzBadge>
                      </div>
                      <div className="fz-insp-grid">
                        <div className="fz-insp-stat">
                          <span className="fz-insp-stat-lbl">Expected Goals %</span>
                          <strong className="fz-insp-stat-val">{u.metrics.xgf_pct.toFixed(1)}%</strong>
                          <span className="fz-insp-stat-sub">{u.metrics.xgf.toFixed(2)} xGF vs {u.metrics.xga.toFixed(2)} xGA</span>
                        </div>
                        <div className="fz-insp-stat">
                          <span className="fz-insp-stat-lbl">Shot Attempts (CF%)</span>
                          <strong className="fz-insp-stat-val">{u.metrics.cf_pct.toFixed(1)}%</strong>
                          <span className="fz-insp-stat-sub">{u.metrics.cf} CF · {u.metrics.ca} CA</span>
                        </div>
                        <div className="fz-insp-stat">
                          <span className="fz-insp-stat-lbl">Goals For / Against</span>
                          <strong className="fz-insp-stat-val">{u.metrics.gf} - {u.metrics.ga}</strong>
                          <span className="fz-insp-stat-sub">Actual 5v5 goal diff</span>
                        </div>
                        <div className="fz-insp-stat">
                          <span className="fz-insp-stat-lbl">Zone Deployment</span>
                          <strong className="fz-insp-stat-val">{u.metrics.ozs_pct.toFixed(0)}% OZ</strong>
                          <span className="fz-insp-stat-sub">{u.metrics.ozs} OZ · {u.metrics.dzs} DZ starts</span>
                        </div>
                      </div>
                    </div>
                  </FzPanel>
                );
              })()}
            </aside>
          </div>
        </div>
      )}

      {/* TAB 3: 5v5 WOWY MATRIX (WITH OR WITHOUT YOU) */}
      {mainTab === "wowy" && (
        <div className="fz-stack">
          <div className="fz-toolbar">
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#B87D56", fontWeight: 700 }}>
                FOCUS PLAYER:
              </span>
              <select
                className="chem-select"
                value={focusPid ?? ""}
                onChange={(e) => {
                  setFocusPid(Number(e.target.value));
                  setSelectedWowyKey(null);
                }}
              >
                {data.skaters
                  .filter((s) => s.s5.toi_min >= 30)
                  .map((s) => (
                    <option key={s.player_id} value={s.player_id}>
                      {s.name} ({s.pos}) — {s.s5.xgf_pct.toFixed(1)}% xGF% ({s.s5.toi_min.toFixed(0)}m)
                    </option>
                  ))}
              </select>
            </div>
            {focusPlayer && (
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <button type="button" className="chem-gm-btn" style={{ borderColor: "#FFB81C", color: "#FFB81C" }} onClick={() => openPlayerHub({ playerId: focusPlayer.player_id, name: focusPlayer.name, team: "BOS" })}>Open Player Hub →</button>
                <FzBadge tone="gold">
                BASELINE 5v5: {focusPlayer.s5.xgf_pct.toFixed(1)}% xGF% · {focusPlayer.s5.cf_pct.toFixed(1)}% CF% · {focusPlayer.s5.toi_min.toFixed(0)} MIN
              </FzBadge>
              </div>
            )}
          </div>

          <div className="chem-workspace">
            <FzPanel
              kicker="WITH OR WITHOUT YOU (EXACT 5v5 STINT SPLITS)"
              title={focusPlayer ? `${focusPlayer.name} — Teammate Chemistry Matrix` : "5v5 WOWY Matrix"}
              subtitle="Compares 5v5 xGF% when both skaters share the ice vs each skater playing apart."
              flush
            >
              <div className="fz-table-wrap">
                <table className="fz-table po-wide">
                  <thead>
                    <tr>
                      <th className="left">Teammate</th>
                      <th className="center">Pos</th>
                      <th>TOI Tog</th>
                      <th>Together xGF%</th>
                      <th>Focus w/o Mate</th>
                      <th>Mate w/o Focus</th>
                      <th>CF% Tog</th>
                      <th>GF-GA</th>
                      <th>Synergy Δ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {focusWowyRows.map((r) => {
                      const isSel = activeWowy?.key === r.key;
                      return (
                        <tr
                          key={r.key}
                          className={isSel ? "is-selected" : ""}
                          onClick={() => setSelectedWowyKey(r.key)}
                        >
                          <td className="left">
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <strong style={{ color: "#FFFFFF", fontFamily: "var(--font-sans)", fontSize: 13 }}>{r.mateName}</strong>
                              <button
                                type="button"
                                className="chem-hub-chip"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  openPlayerHub({ playerId: r.mateId, name: r.mateName, team: "BOS" });
                                }}
                              >
                                Hub
                              </button>
                            </div>
                          </td>
                          <td className="center dim">{r.matePos}</td>
                          <td><strong>{r.together.toi_min.toFixed(1)}</strong></td>
                          <td style={{ color: r.together.xgf_pct >= 53 ? "#4ADE80" : r.together.xgf_pct <= 47 ? "#F26464" : "#FFB81C", fontWeight: 800 }}>
                            {r.together.xgf_pct.toFixed(1)}%
                          </td>
                          <td className="dim">{r.focusWo.toi_min >= 5 ? `${r.focusWo.xgf_pct.toFixed(1)}%` : "—"}</td>
                          <td className="dim">{r.mateWo.toi_min >= 5 ? `${r.mateWo.xgf_pct.toFixed(1)}%` : "—"}</td>
                          <td className="dim">{r.together.cf_pct.toFixed(1)}%</td>
                          <td style={{ color: r.together.gf > r.together.ga ? "#4ADE80" : r.together.gf < r.together.ga ? "#F26464" : "#C4C4C4" }}>
                            {r.together.gf}-{r.together.ga}
                          </td>
                          <td>
                            <FzBadge tone={r.synergy >= 2.0 ? "pos" : r.synergy <= -2.0 ? "neg" : "neutral"}>
                              {r.synergy >= 0 ? `+${r.synergy.toFixed(1)}%` : `${r.synergy.toFixed(1)}%`}
                            </FzBadge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </FzPanel>

            <aside className="chem-inspector">
              {activeWowy && focusPlayer && (
                <FzPanel
                  kicker="5v5 WOWY SPLIT INSPECTOR"
                  title={`${shortLabel(focusPlayer.name)} + ${shortLabel(activeWowy.mateName)}`}
                  accent="gold"
                  right={<FzBadge tone="gold">{activeWowy.together.toi_min.toFixed(0)}m TOG</FzBadge>}
                >
                  <div className="fz-stack">
                    <div className="chem-wowy-bars">
                      {[
                        {
                          lbl: "TOGETHER ON ICE",
                          val: activeWowy.together.xgf_pct,
                          toi: activeWowy.together.toi_min,
                          color: "#FFB81C",
                        },
                        {
                          lbl: `${shortLabel(focusPlayer.name)?.toUpperCase()} WITHOUT ${shortLabel(activeWowy.mateName)?.toUpperCase()}`,
                          val: activeWowy.focusWo.xgf_pct,
                          toi: activeWowy.focusWo.toi_min,
                          color: "#B87D56",
                        },
                        {
                          lbl: `${shortLabel(activeWowy.mateName)?.toUpperCase()} WITHOUT ${shortLabel(focusPlayer.name)?.toUpperCase()}`,
                          val: activeWowy.mateWo.xgf_pct,
                          toi: activeWowy.mateWo.toi_min,
                          color: "#737373",
                        },
                      ].map((bar) => (
                        <div key={bar.lbl} className="chem-wowy-bar-row">
                          <div style={{ display: "flex", justifyContent: "space-between" }}>
                            <span style={{ color: "#C4C4C4" }}>{bar.lbl}</span>
                            <strong style={{ color: bar.color }}>
                              {bar.val.toFixed(1)}% ({bar.toi.toFixed(0)}m)
                            </strong>
                          </div>
                          <div className="chem-wowy-track">
                            <div className="chem-wowy-mid" />
                            <div className="chem-wowy-fill" style={{ width: `${Math.min(100, Math.max(0, bar.val))}%`, background: bar.color }} />
                          </div>
                        </div>
                      ))}
                    </div>

                    <div className="fz-insp-callout is-bos">
                      <div style={{ color: "#FFB81C", fontWeight: 800, marginBottom: 4 }}>CHEMISTRY VERDICT</div>
                      <div>
                        {activeWowy.focusDelta >= 1.5 && activeWowy.mateDelta >= 1.5
                          ? `Mutual Lift: both skaters gain +${activeWowy.focusDelta.toFixed(1)}% / +${activeWowy.mateDelta.toFixed(1)}% xGF% when paired together.`
                          : activeWowy.focusDelta <= -1.5 && activeWowy.mateDelta >= 1.5
                            ? `${shortLabel(focusPlayer.name)} carries the duo (${shortLabel(activeWowy.mateName)} jumps +${activeWowy.mateDelta.toFixed(1)}% alongside him).`
                            : activeWowy.mateDelta <= -1.5 && activeWowy.focusDelta >= 1.5
                              ? `${shortLabel(activeWowy.mateName)} elevates ${shortLabel(focusPlayer.name)} (+${activeWowy.focusDelta.toFixed(1)}% xGF% together).`
                              : activeWowy.synergy <= -2.0
                                ? `Negative Drag (${activeWowy.synergy.toFixed(1)}% synergy): both skaters post stronger 5v5 shares apart.`
                                : `Stable Neutral Fit: 5v5 territorial share stays consistent together (${activeWowy.together.xgf_pct.toFixed(1)}% xGF%).`}
                      </div>
                    </div>
                  </div>
                </FzPanel>
              )}
            </aside>
          </div>
        </div>
      )}
    </div>
  );
}
