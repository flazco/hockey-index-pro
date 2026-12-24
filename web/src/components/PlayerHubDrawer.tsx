import { useEffect, useMemo, useState } from "react";
import { FzBadge, FzPanel, FzSegmented } from "../ui/Primitives";
import {
  FLAZCO_EVENTS,
  injectChemistryTarget,
  openPlayerHub,
  openScouting32,
  stageTradeTarget,
  type OpenPlayerHubDetail,
  type PlayerHubTab,
} from "../navigation/flazcoLink";
import { exportPlayerCardPng } from "../export/flazcoBroadcastPng";
import "./player-hub.css";

interface WarBreakdown {
  evo?: number;
  evd?: number;
  finishing?: number;
  pp?: number;
  pk?: number;
  penalties?: number;
  gsax?: number;
}

interface WarPlayer {
  player_id: number;
  name: string;
  team: string;
  pos: string;
  age?: number;
  war_84?: number;
  war_pct?: number;
  ovr?: number;
  ovr_ci?: number;
  breakdown?: WarBreakdown;
  rapm_net_60?: number;
  rapm_off_60?: number;
  rapm_def_60?: number;
  rapm_toi_5v5?: number;
  cap_hit_m?: number;
  market_value_m?: number;
  surplus_m?: number;
  archetype?: string;
}

interface CardV2Record {
  identity?: {
    nhl_id?: number;
    first_name?: string;
    last_name?: string;
    jersey_number?: number | string;
    team_abbrev?: string;
    team?: string;
    position?: string;
    shoots_catches?: string;
    headshot?: string;
  };
  sample_guard?: {
    toi_5v5_min?: number;
    games_played?: number;
    confidence_score?: number;
  };
  overview?: {
    headline_kpis?: {
      GP?: number;
      G?: number;
      A?: number;
      PTS?: number;
      "P/60"?: number;
      ixG?: number;
    };
    pace_84gp?: string;
  };
  full_log?: {
    production_table?: {
      GP?: number;
      G?: number;
      A1?: number;
      A2?: number;
      PTS?: number;
      EN_G?: number;
      "P/60"?: number;
      "P1/60"?: number;
    };
  };
}

interface ChemSkater {
  player_id: number;
  name: string;
  pos: string;
  pos_group: string;
  shoots?: string;
  sweater?: number | null;
  headshot?: string | null;
  ovr?: number;
  archetype?: string;
  gp?: number;
  g?: number;
  a?: number;
  pts?: number;
  plus_minus?: number;
  s5?: {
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
    ozs_pct: number;
    att_grade: string;
    def_grade: string;
  };
  pp_toi_min?: number;
  pp_xgf60?: number;
  pk_toi_min?: number;
  pk_xga60?: number;
}

interface EdgeSkaterRec {
  player_id: number;
  max_speed_mph?: number | null;
  max_speed_pct?: number | null;
  bursts_20?: number | null;
  bursts_20_pct?: number | null;
  bursts_22?: number | null;
  shot_speed_mph?: number | null;
  shot_speed_pct?: number | null;
  oz_pct?: number | null;
  oz_pct_rank?: number | null;
  dz_pct?: number | null;
  dz_pct_rank?: number | null;
  hd_sog?: number | null;
  hd_goals?: number | null;
}

interface VaultChaseItem {
  name?: string;
  player_name?: string;
  player_id?: number;
  sweater?: number;
  career_line?: string;
  milestones?: Array<{
    label?: string;
    title?: string;
    remaining?: number;
    unit?: string;
    pct?: number;
    eta_gp?: number;
  }>;
}

interface UnifiedPlayer {
  player_id: number;
  name: string;
  team: string;
  pos: string;
  posGroup: "F" | "D" | "G";
  age?: number;
  shoots?: string;
  sweater?: number | string | null;
  headshot: string;
  archetype: string;
  ovr: number;
  ovrCi?: number;
  war84?: number;
  warPct?: number;
  offPct: number;
  defPct: number;
  capHitM?: number;
  marketValueM?: number;
  surplusM?: number;
  breakdown?: WarBreakdown;
  rapmOff60?: number;
  rapmDef60?: number;
  rapmNet60?: number;
  toi5v5?: number;
  gp: number;
  g: number;
  a: number;
  pts: number;
  p60?: number;
  p160?: number;
  ixg?: number;
  a1?: number;
  a2?: number;
  pace84Str?: string;
  plusMinus?: number;
  s5?: ChemSkater["s5"];
  ppToi?: number;
  ppXgf60?: number;
  pkToi?: number;
  pkXga60?: number;
  confidence?: number;
}

function posToGroup(pos: string): "F" | "D" | "G" {
  const p = pos.toUpperCase();
  if (p === "D") return "D";
  if (p === "G") return "G";
  return "F";
}

function fmtSigned(v: number | undefined, dec = 2, suffix = ""): string {
  if (v == null || Number.isNaN(v)) return "--";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(dec)}${suffix}`;
}

function fmtMoney(v: number | undefined, signed = false): string {
  if (v == null || Number.isNaN(v)) return "--";
  const abs = Math.abs(v).toFixed(2);
  if (signed) return `${v >= 0 ? "+" : "-"}$${abs}M`;
  return `$${abs}M`;
}

function pctRank(val: number, sortedVals: number[]): number {
  if (!sortedVals.length) return 50;
  let below = 0;
  for (let i = 0; i < sortedVals.length; i++) {
    if (sortedVals[i] <= val) below++;
    else break;
  }
  return Math.max(1, Math.min(99, Math.round((100 * below) / sortedVals.length)));
}

export function PlayerHubDrawer() {
  const [target, setTarget] = useState<OpenPlayerHubDetail | null>(null);
  const [tab, setTab] = useState<PlayerHubTab>("profile");
  const [imgBroken, setImgBroken] = useState(false);

  const [warPlayers, setWarPlayers] = useState<WarPlayer[]>([]);
  const [cardsById, setCardsById] = useState<Record<number, CardV2Record>>({});
  const [chemById, setChemById] = useState<Record<number, ChemSkater>>({});
  const [vaultChase, setVaultChase] = useState<VaultChaseItem[]>([]);
  const [edgeById, setEdgeById] = useState<Record<number, EdgeSkaterRec>>({});

  useEffect(() => {
    Promise.all([
      fetch(`${import.meta.env.BASE_URL}data/war_board.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${import.meta.env.BASE_URL}data/player_cards_v2.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${import.meta.env.BASE_URL}data/chemistry_lab.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${import.meta.env.BASE_URL}data/vault_1924.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${import.meta.env.BASE_URL}data/edge_goalie_lab.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]).then(([warJson, cardsJson, chemJson, vaultJson, edgeJson]) => {
      const wList: WarPlayer[] = Array.isArray(warJson?.players)
        ? warJson.players
        : Array.isArray(warJson)
          ? warJson
          : [];
      setWarPlayers(wList);

      const cMap: Record<number, CardV2Record> = {};
      const rawCards = cardsJson?.players ?? cardsJson?.cards ?? cardsJson;
      const cardArr: CardV2Record[] = Array.isArray(rawCards)
        ? rawCards
        : rawCards && typeof rawCards === "object"
          ? (Object.values(rawCards) as CardV2Record[])
          : [];
      for (const c of cardArr) {
        const nid = Number(c?.identity?.nhl_id ?? 0);
        if (nid > 0) cMap[nid] = c;
      }
      setCardsById(cMap);

      const chMap: Record<number, ChemSkater> = {};
      const skArr: ChemSkater[] = Array.isArray(chemJson?.skaters) ? chemJson.skaters : [];
      for (const s of skArr) {
        if (s?.player_id) chMap[Number(s.player_id)] = s;
      }
      setChemById(chMap);

      const chaseRaw =
        vaultJson?.active_chase ??
        vaultJson?.active_bruins_chase ??
        vaultJson?.chase ??
        [];
      if (Array.isArray(chaseRaw)) {
        setVaultChase(chaseRaw as VaultChaseItem[]);
      }
      const rawEdge = edgeJson?.skaters_edge;
      if (rawEdge && typeof rawEdge === "object") {
        const eMap: Record<number, EdgeSkaterRec> = {};
        Object.values(rawEdge as Record<string, EdgeSkaterRec>).forEach((e) => {
          if (e?.player_id) eMap[Number(e.player_id)] = e;
        });
        setEdgeById(eMap);
      }
    });
  }, []);

  useEffect(() => {
    const onOpen = (ev: Event) => {
      const detail = (ev as CustomEvent<OpenPlayerHubDetail>).detail;
      if (!detail?.playerId) return;
      setImgBroken(false);
      setTarget(detail);
      setTab(detail.tab ?? "profile");
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setTarget(null);
    };
    window.addEventListener(FLAZCO_EVENTS.openPlayer, onOpen);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener(FLAZCO_EVENTS.openPlayer, onOpen);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  // Precompute league-wide percentile distributions by position group
  const distByGroup = useMemo(() => {
    const offMap: Record<"F" | "D" | "G", number[]> = { F: [], D: [], G: [] };
    const defMap: Record<"F" | "D" | "G", number[]> = { F: [], D: [], G: [] };
    for (const w of warPlayers) {
      const grp = posToGroup(w.pos ?? "F");
      const b = w.breakdown;
      const offScore = (b?.evo ?? 0) + (b?.finishing ?? 0) + (b?.pp ?? 0);
      const defScore = grp === "G" ? (b?.gsax ?? 0) : (b?.evd ?? 0) + (b?.pk ?? 0);
      offMap[grp].push(offScore);
      defMap[grp].push(defScore);
    }
    (["F", "D", "G"] as const).forEach((g) => {
      offMap[g].sort((a, b) => a - b);
      defMap[g].sort((a, b) => a - b);
    });
    return { offMap, defMap };
  }, [warPlayers]);

  const unifiedMap = useMemo(() => {
    const map: Record<number, UnifiedPlayer> = {};
    const allIds = new Set<number>();
    warPlayers.forEach((w) => allIds.add(Number(w.player_id)));
    Object.keys(cardsById).forEach((k) => allIds.add(Number(k)));
    Object.keys(chemById).forEach((k) => allIds.add(Number(k)));

    const warById: Record<number, WarPlayer> = {};
    warPlayers.forEach((w) => {
      warById[Number(w.player_id)] = w;
    });

    allIds.forEach((pid) => {
      const w = warById[pid];
      const c = cardsById[pid];
      const ch = chemById[pid];

      const cardName = [c?.identity?.first_name, c?.identity?.last_name].filter(Boolean).join(" ").trim();
      const name = w?.name || ch?.name || cardName || `Player #${pid}`;
      const team = (w?.team || c?.identity?.team_abbrev || c?.identity?.team || (ch ? "BOS" : "NHL")).toUpperCase();
      const pos = (w?.pos || c?.identity?.position || ch?.pos || "F").toUpperCase();
      const posGroup = posToGroup(pos);
      const b = w?.breakdown;
      const offScore = (b?.evo ?? 0) + (b?.finishing ?? 0) + (b?.pp ?? 0);
      const defScore = posGroup === "G" ? (b?.gsax ?? 0) : (b?.evd ?? 0) + (b?.pk ?? 0);

      const kpis = c?.overview?.headline_kpis;
      const prod = c?.full_log?.production_table;
      const gp = Number(ch?.gp ?? kpis?.GP ?? prod?.GP ?? c?.sample_guard?.games_played ?? 0);
      const g = Number(ch?.g ?? kpis?.G ?? prod?.G ?? 0);
      const a = Number(ch?.a ?? kpis?.A ?? ((prod?.A1 ?? 0) + (prod?.A2 ?? 0)));
      const pts = Number(ch?.pts ?? kpis?.PTS ?? prod?.PTS ?? g + a);

      const headshot =
        ch?.headshot ||
        c?.identity?.headshot ||
        `https://assets.nhle.com/mugs/nhl/20262027/${team}/${pid}.png`;

      map[pid] = {
        player_id: pid,
        name,
        team,
        pos,
        posGroup,
        age: w?.age,
        shoots: ch?.shoots || c?.identity?.shoots_catches,
        sweater: ch?.sweater ?? c?.identity?.jersey_number ?? null,
        headshot,
        archetype: w?.archetype || ch?.archetype || "NHL Skater",
        ovr: Math.round(Number(w?.ovr ?? ch?.ovr ?? 60)),
        ovrCi: w?.ovr_ci,
        war84: w?.war_84,
        warPct: w?.war_pct,
        offPct: w ? pctRank(offScore, distByGroup.offMap[posGroup]) : 50,
        defPct: w ? pctRank(defScore, distByGroup.defMap[posGroup]) : 50,
        capHitM: w?.cap_hit_m,
        marketValueM: w?.market_value_m,
        surplusM: w?.surplus_m,
        breakdown: b,
        rapmOff60: w?.rapm_off_60,
        rapmDef60: w?.rapm_def_60,
        rapmNet60: w?.rapm_net_60,
        toi5v5: ch?.s5?.toi_min ?? w?.rapm_toi_5v5 ?? c?.sample_guard?.toi_5v5_min,
        gp,
        g,
        a,
        pts,
        p60: kpis?.["P/60"] ?? prod?.["P/60"],
        p160: prod?.["P1/60"],
        ixg: kpis?.ixG,
        a1: prod?.A1,
        a2: prod?.A2,
        pace84Str: c?.overview?.pace_84gp,
        plusMinus: ch?.plus_minus,
        s5: ch?.s5,
        ppToi: ch?.pp_toi_min,
        ppXgf60: ch?.pp_xgf60,
        pkToi: ch?.pk_toi_min,
        pkXga60: ch?.pk_xga60,
        confidence: c?.sample_guard?.confidence_score,
      };
    });
    return map;
  }, [warPlayers, cardsById, chemById, distByGroup]);

  const player = useMemo<UnifiedPlayer | null>(() => {
    if (!target) return null;
    const found = unifiedMap[target.playerId];
    if (found) return found;
    const team = (target.team ?? "NHL").toUpperCase();
    return {
      player_id: target.playerId,
      name: target.name ?? `Player #${target.playerId}`,
      team,
      pos: "F",
      posGroup: "F",
      headshot: `https://assets.nhle.com/mugs/nhl/20262027/${team}/${target.playerId}.png`,
      archetype: "NHL Skater",
      ovr: 60,
      offPct: 50,
      defPct: 50,
      gp: 0,
      g: 0,
      a: 0,
      pts: 0,
    };
  }, [target, unifiedMap]);

  // True Z-score Euclidean NHL Comps across war_board.json
  const nhlComps = useMemo(() => {
    if (!player) return [];
    const pool = warPlayers.filter((w) => posToGroup(w.pos ?? "F") === player.posGroup);
    if (pool.length < 5) return [];

    const feats = (w: WarPlayer): number[] => [
      w.rapm_off_60 ?? 0,
      w.rapm_def_60 ?? 0,
      w.breakdown?.evo ?? 0,
      w.breakdown?.evd ?? 0,
      w.breakdown?.finishing ?? 0,
      w.breakdown?.pp ?? 0,
    ];

    const me = pool.find((w) => Number(w.player_id) === player.player_id);
    if (!me) return [];

    const mat = pool.map(feats);
    const dims = 6;
    const means = Array.from({ length: dims }, (_, d) => mat.reduce((s, r) => s + r[d], 0) / mat.length);
    const stds = Array.from({ length: dims }, (_, d) => {
      const v = mat.reduce((s, r) => s + (r[d] - means[d]) ** 2, 0) / mat.length;
      return Math.sqrt(v) || 1;
    });
    const zMe = feats(me).map((x, d) => (x - means[d]) / stds[d]);

    return pool
      .filter((w) => Number(w.player_id) !== player.player_id)
      .map((w) => {
        const zW = feats(w).map((x, d) => (x - means[d]) / stds[d]);
        const dist = Math.sqrt(zW.reduce((s, v, d) => s + (v - zMe[d]) ** 2, 0) / dims);
        const fit = Math.max(52, Math.min(99, Math.round(100 * Math.exp(-dist * 0.42))));
        const sameArch = Boolean(player.archetype && w.archetype === player.archetype);
        return { rec: w, fit, sameArch };
      })
      .sort((a, b) => b.fit - a.fit)
      .slice(0, 8);
  }, [player, warPlayers]);

  const playerVault = useMemo(() => {
    if (!player) return null;
    const low = player.name.toLowerCase();
    return (
      vaultChase.find(
        (v) =>
          Number(v.player_id ?? 0) === player.player_id ||
          String(v.name ?? v.player_name ?? "").toLowerCase() === low
      ) ?? null
    );
  }, [player, vaultChase]);

  const playerEdge = player ? edgeById[player.player_id] ?? null : null;

  if (!target || !player) return null;

  const pace84Pts = player.gp > 0 ? ((player.pts / player.gp) * 84).toFixed(1) : "--";
  const pace84Goals = player.gp > 0 ? Math.round((player.g / player.gp) * 84) : 0;
  const pace84Assists = player.gp > 0 ? Math.round((player.a / player.gp) * 84) : 0;
  const tierIdx = player.ovr >= 82 ? 4 : player.ovr >= 74 ? 3 : player.ovr >= 66 ? 2 : player.ovr >= 56 ? 1 : 0;
  const tierLabels = ["DEPTH", "MIDDLE", "TOP-6 / 4", "FIRST LINE", "ELITE"];

  const breakdownRows = [
    { lbl: "EV Offense", val: player.breakdown?.evo ?? 0, max: 3.5 },
    { lbl: "EV Defense", val: player.breakdown?.evd ?? 0, max: 2.5 },
    { lbl: "Finishing", val: player.breakdown?.finishing ?? 0, max: 2.0 },
    { lbl: "Power Play", val: player.breakdown?.pp ?? 0, max: 1.5 },
    { lbl: "Penalty Kill", val: player.breakdown?.pk ?? 0, max: 1.2 },
    { lbl: "Penalties", val: player.breakdown?.penalties ?? 0, max: 1.0 },
  ];

  return (
    <div className="fz-hub-backdrop" onClick={() => setTarget(null)}>
      <aside className="fz-hub-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="fz-hub-header">
          <div className="fz-hub-identity">
            {!imgBroken ? (
              <img
                src={player.headshot}
                alt={player.name}
                className="fz-hub-avatar"
                onError={() => setImgBroken(true)}
              />
            ) : (
              <div
                className="fz-hub-avatar"
                style={{
                  display: "grid",
                  placeItems: "center",
                  fontFamily: "var(--font-display)",
                  fontSize: 22,
                  color: "#FFB81C",
                }}
              >
                {player.sweater != null ? `#${player.sweater}` : player.pos}
              </div>
            )}
            <div style={{ minWidth: 0 }}>
              <div className="fz-hub-title">
                {player.name}
                {player.sweater != null && (
                  <span style={{ color: "#FFB81C", marginLeft: 8, fontSize: 21 }}>#{player.sweater}</span>
                )}
              </div>
              <div className="fz-hub-sub">
                {player.team} &middot; {player.pos}
                {player.shoots ? ` (${player.shoots}H)` : ""}
                {player.age ? ` \u00b7 Age ${player.age}` : ""} &middot; {player.archetype}
                {player.capHitM != null ? ` \u00b7 ${fmtMoney(player.capHitM)} AAV` : ""}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap", justifyContent: "flex-end" }}>
            {player.team !== "BOS" && (
              <>
                <button
                  type="button"
                  className="fz-hub-close"
                  style={{ borderColor: "#FFB81C", color: "#FFB81C" }}
                  onClick={() => {
                    stageTradeTarget({ playerId: player.player_id, name: player.name, team: player.team });
                    setTarget(null);
                  }}
                >
                  + Trade Lab
                </button>
                <button
                  type="button"
                  className="fz-hub-close"
                  style={{ borderColor: "#B87D56", color: "#E0A97E" }}
                  onClick={() => {
                    const estXgf60 = Math.max(1.6, Math.min(3.6, Number((2.55 + (player.rapmOff60 ?? 0) * 1.15).toFixed(2))));
                    const estXga60 = Math.max(1.6, Math.min(3.5, Number((2.45 - (player.rapmDef60 ?? 0) * 1.15).toFixed(2))));
                    injectChemistryTarget({
                      playerId: player.player_id,
                      name: player.name,
                      team: player.team,
                      pos: player.pos,
                      shoots: player.shoots,
                      ovr: player.ovr,
                      archetype: player.archetype,
                      gp: player.gp,
                      g: player.g,
                      a: player.a,
                      pts: player.pts,
                      headshot: player.headshot,
                      xgf60: estXgf60,
                      xga60: estXga60,
                    });
                    setTarget(null);
                  }}
                >
                  + Chemistry Lab
                </button>
              </>
            )}
            <button
              type="button"
              className="fz-hub-close"
              style={{ background: "rgba(255, 184, 28, 0.14)", borderColor: "#FFB81C", color: "#FFB81C" }}
              title="Download 4:5 Broadcast PNG Card for X (@florianazcon)"
              onClick={() => {
                void exportPlayerCardPng({
                  playerId: player.player_id,
                  name: player.name,
                  team: player.team,
                  pos: player.pos,
                  shoots: player.shoots,
                  age: player.age,
                  sweater: player.sweater,
                  headshot: player.headshot,
                  archetype: player.archetype,
                  ovr: player.ovr,
                  warPct: player.warPct,
                  offPct: player.offPct,
                  defPct: player.defPct,
                  war84: player.war84,
                  rapmOff60: player.rapmOff60,
                  rapmDef60: player.rapmDef60,
                  rapmNet60: player.rapmNet60,
                  toi5v5: player.toi5v5,
                  gp: player.gp,
                  g: player.g,
                  a: player.a,
                  pts: player.pts,
                  p60: player.p60,
                  ixg: player.ixg,
                  pace84Label: player.pace84Str ? player.pace84Str : `${pace84Goals}G - ${pace84Assists}A (${pace84Pts} PTS)`,
                  capHitM: player.capHitM,
                  marketValueM: player.marketValueM,
                  surplusM: player.surplusM,
                  s5: player.s5,
                  breakdown: breakdownRows.map((r) => ({ label: r.lbl, val: r.val, max: r.max })),
                  comps: nhlComps.slice(0, 4).map((c) => ({
                    name: c.rec.name,
                    team: c.rec.team,
                    fit: c.fit,
                    pure: c.sameArch && c.fit >= 82,
                  })),
                });
              }}
            >
              Export PNG
            </button>
            <button
              type="button"
              className="fz-hub-close"
              title="Open full NHL Scouting 32 page"
              onClick={() => {
                openScouting32(player.player_id);
                setTarget(null);
              }}
            >
              Scouting 32 &rarr;
            </button>
            <button type="button" className="fz-hub-close" onClick={() => setTarget(null)}>
              ESC
            </button>
          </div>
        </div>

        <div className="fz-hub-body">
          <FzSegmented<PlayerHubTab>
            value={tab}
            onChange={setTab}
            options={[
              { value: "profile", label: "Profile" },
              { value: "scouting", label: "Scouting & Tiers" },
              { value: "career", label: "Career & Contract" },
              { value: "comps", label: "NHL Comps", count: nhlComps.length },
            ]}
          />

          <div className="fz-hub-pillars">
            <div className="fz-hub-pillar">
              <div className="fz-hub-pillar-lbl">FLAZCO OVR</div>
              <div className="fz-hub-pillar-val">{player.ovr}</div>
              <div className="fz-hub-pillar-sub">
                {player.warPct != null ? `${player.warPct}th pct NHL` : "League index"}
              </div>
            </div>
            <div className="fz-hub-pillar">
              <div className="fz-hub-pillar-lbl">OFFENSE PCT</div>
              <div className="fz-hub-pillar-val" style={{ color: player.offPct >= 75 ? "#4ADE80" : "#FFB81C" }}>
                {player.offPct}
              </div>
              <div className="fz-hub-pillar-sub">
                RAPM {fmtSigned(player.rapmOff60, 2)}/60
              </div>
            </div>
            <div className="fz-hub-pillar">
              <div className="fz-hub-pillar-lbl">DEFENSE PCT</div>
              <div className="fz-hub-pillar-val" style={{ color: player.defPct >= 75 ? "#4ADE80" : player.defPct <= 35 ? "#F26464" : "#E0A97E" }}>
                {player.defPct}
              </div>
              <div className="fz-hub-pillar-sub">
                RAPM {fmtSigned(player.rapmDef60, 2)}/60
              </div>
            </div>
            <div className="fz-hub-pillar">
              <div className="fz-hub-pillar-lbl">84-GP WAR</div>
              <div className="fz-hub-pillar-val" style={{ color: (player.war84 ?? 0) >= 2 ? "#4ADE80" : (player.war84 ?? 0) < 0 ? "#F26464" : "#FFB81C" }}>
                {fmtSigned(player.war84, 2)}
              </div>
              <div className="fz-hub-pillar-sub">
                {player.toi5v5 != null ? `${player.toi5v5.toFixed(0)}m 5v5` : "2026-27"}
              </div>
            </div>
          </div>

          {tab === "profile" && (
            <div className="fz-stack">
              <FzPanel kicker="2026-27 PRODUCTION & 84-GP PACE" title="Scoring & Rate Profile" accent="gold">
                <div className="fz-hub-grid2">
                  <div className="fz-insp-stat">
                    <span className="fz-insp-stat-lbl">Season Line (GP &middot; G-A&mdash;PTS)</span>
                    <strong className="fz-insp-stat-val">
                      {player.gp} GP &middot; {player.g}-{player.a}&mdash;{player.pts}
                    </strong>
                    <span className="fz-insp-stat-sub">
                      84-GP pace: {player.pace84Str ? player.pace84Str : `${pace84Goals}G - ${pace84Assists}A (${pace84Pts} PTS)`}
                    </span>
                  </div>
                  <div className="fz-insp-stat">
                    <span className="fz-insp-stat-lbl">Efficiency Rates</span>
                    <strong className="fz-insp-stat-val">
                      {player.p60 != null ? `${player.p60.toFixed(2)} P/60` : `${fmtSigned(player.rapmNet60, 3)} RAPM`}
                    </strong>
                    <span className="fz-insp-stat-sub">
                      {player.ixg != null ? `ixG: ${player.ixg.toFixed(2)}` : ""}
                      {player.p160 != null ? ` \u00b7 P1/60: ${player.p160.toFixed(2)}` : ""}
                      {player.a1 != null ? ` \u00b7 A1/A2: ${player.a1}/${player.a2 ?? 0}` : ""}
                      {player.ixg == null && player.p160 == null ? "Net 5v5 RAPM per 60" : ""}
                    </span>
                  </div>
                </div>
              </FzPanel>

              <FzPanel kicker="5v5 & SPECIAL TEAMS IMPACT" title="On-Ice Territorial Control" accent="brown">
                {player.s5 ? (
                  <div className="fz-hub-grid3">
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">5v5 xGF%</span>
                      <strong className="fz-insp-stat-val" style={{ color: player.s5.xgf_pct >= 52 ? "#4ADE80" : player.s5.xgf_pct <= 47 ? "#F26464" : "#FFB81C" }}>
                        {player.s5.xgf_pct.toFixed(1)}%
                      </strong>
                      <span className="fz-insp-stat-sub">
                        {player.s5.xgf60.toFixed(2)} / {player.s5.xga60.toFixed(2)} xG/60
                      </span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">5v5 CF% &amp; Goals</span>
                      <strong className="fz-insp-stat-val">{player.s5.cf_pct.toFixed(1)}%</strong>
                      <span className="fz-insp-stat-sub">
                        {player.s5.gf}-{player.s5.ga} GF-GA &middot; {player.s5.ozs_pct.toFixed(0)}% OZS
                      </span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">Special Teams &amp; Grades</span>
                      <strong className="fz-insp-stat-val">
                        {player.s5.att_grade} / {player.s5.def_grade}
                      </strong>
                      <span className="fz-insp-stat-sub">
                        PP {player.ppToi?.toFixed(0) ?? 0}m &middot; PK {player.pkToi?.toFixed(0) ?? 0}m
                      </span>
                    </div>
                  </div>
                ) : (
                  <div className="fz-hub-grid3">
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">RAPM Off / 60</span>
                      <strong className="fz-insp-stat-val">{fmtSigned(player.rapmOff60, 3)}</strong>
                      <span className="fz-insp-stat-sub">5v5 offensive xG lift</span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">RAPM Def / 60</span>
                      <strong className="fz-insp-stat-val">{fmtSigned(player.rapmDef60, 3)}</strong>
                      <span className="fz-insp-stat-sub">5v5 defensive suppression</span>
                    </div>
                    <div className="fz-insp-stat">
                      <span className="fz-insp-stat-lbl">RAPM Net / 60</span>
                      <strong className="fz-insp-stat-val">{fmtSigned(player.rapmNet60, 3)}</strong>
                      <span className="fz-insp-stat-sub">{player.toi5v5?.toFixed(0) ?? "--"} min 5v5</span>
                    </div>
                  </div>
                )}
              </FzPanel>
            </div>
          )}

          {tab === "scouting" && (
            <div className="fz-stack">
              <FzPanel kicker="ROLE & LEAGUE TIER" title={player.archetype} accent="gold">
                <div className="fz-stack">
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <FzBadge tone="gold">{player.archetype}</FzBadge>
                    <FzBadge tone="brown">Tier: {tierLabels[tierIdx]}</FzBadge>
                    {player.ovrCi != null && <FzBadge tone="neutral">CI +/- {player.ovrCi.toFixed(1)}</FzBadge>}
                  </div>
                  <div className="fz-hub-tier-dots">
                    {tierLabels.map((lbl, idx) => (
                      <div key={lbl} className={`fz-hub-tier-step ${idx === tierIdx ? "is-active" : ""}`}>
                        {lbl}
                      </div>
                    ))}
                  </div>
                </div>
              </FzPanel>

              
              {playerEdge && (
                <FzPanel kicker="SCIENCE V4 ? NHL EDGE PUCK & PLAYER TRACKING" title="Athletic Speed, Shot Power & Zone Time" accent="gold">
                  <div className="fz-edge-grid">
                    {[
                      {
                        lbl: "TOP SKATING SPEED",
                        val: playerEdge.max_speed_mph != null ? `${playerEdge.max_speed_mph.toFixed(2)} mph` : "--",
                        pct: playerEdge.max_speed_pct ?? null,
                        sub: playerEdge.max_speed_pct != null ? `${playerEdge.max_speed_pct.toFixed(1)}th pct NHL` : "Tracked peak",
                      },
                      {
                        lbl: "HARDEST SHOT",
                        val: playerEdge.shot_speed_mph != null ? `${playerEdge.shot_speed_mph.toFixed(1)} mph` : "--",
                        pct: playerEdge.shot_speed_pct ?? null,
                        sub: playerEdge.shot_speed_pct != null ? `${playerEdge.shot_speed_pct.toFixed(1)}th pct NHL` : "Radar max",
                      },
                      {
                        lbl: "20+ MPH SPEED BURSTS",
                        val: playerEdge.bursts_20 != null ? `${playerEdge.bursts_20} bursts` : "--",
                        pct: playerEdge.bursts_20_pct ?? null,
                        sub: playerEdge.bursts_20_pct != null ? `${playerEdge.bursts_20_pct.toFixed(1)}th pct NHL` : "Explosive rushes",
                      },
                      {
                        lbl: "ZONE TIME & HIGH-DANGER",
                        val: playerEdge.oz_pct != null ? `${playerEdge.oz_pct.toFixed(1)}% OZ` : "--",
                        pct: playerEdge.oz_pct_rank ?? null,
                        sub: `DZ ${playerEdge.dz_pct != null ? `${playerEdge.dz_pct.toFixed(1)}%` : "--"} \u00b7 HD ${playerEdge.hd_goals ?? 0}G / ${playerEdge.hd_sog ?? 0} SOG`,
                      },
                    ].map((m) => {
                      const pctVal = m.pct != null ? Math.max(4, Math.min(100, m.pct)) : 0;
                      const barCol = pctVal >= 85 ? "#4ADE80" : pctVal >= 55 ? "#FFB81C" : "#B87D56";
                      return (
                        <div key={m.lbl} className="fz-edge-card">
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 6 }}>
                            <span style={{ fontSize: 9.5, color: "#9A9A9A" }}>{m.lbl}</span>
                            {m.pct != null && (
                              <span style={{ fontSize: 10.5, fontWeight: 800, color: barCol }}>
                                {Math.round(m.pct)}th
                              </span>
                            )}
                          </div>
                          <div style={{ fontFamily: "var(--font-display)", fontSize: 24, color: "#FFFFFF", marginTop: 2, lineHeight: 1.1 }}>
                            {m.val}
                          </div>
                          <div style={{ fontSize: 10, color: "#9A9A9A", marginTop: 2 }}>{m.sub}</div>
                          {m.pct != null && (
                            <div className="fz-edge-bar-bg">
                              <div className="fz-edge-bar-fill" style={{ width: `${pctVal}%`, background: barCol }} />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </FzPanel>
              )}

              <FzPanel kicker="WAR COMPONENT DECOMPOSITION (84-GP BASIS)" title="6-Pillar Value Breakdown" accent="brown">
                <div className="fz-hub-bar-list">
                  {breakdownRows.map((row) => {
                    const pct = Math.min(50, (Math.abs(row.val) / row.max) * 50);
                    const isPos = row.val >= 0;
                    return (
                      <div key={row.lbl} className="fz-hub-bar-row">
                        <span style={{ color: "#C4C4C4" }}>{row.lbl}</span>
                        <div className="fz-hub-bar-track">
                          <div className="fz-hub-bar-mid" />
                          <div
                            className="fz-hub-bar-fill"
                            style={{
                              left: isPos ? "50%" : `${50 - pct}%`,
                              width: `${pct}%`,
                              background: isPos ? "#FFB81C" : "#F26464",
                            }}
                          />
                        </div>
                        <strong style={{ textAlign: "right", color: isPos ? "#4ADE80" : "#F26464" }}>
                          {fmtSigned(row.val, 2)}
                        </strong>
                      </div>
                    );
                  })}
                </div>
              </FzPanel>
            </div>
          )}

          {tab === "career" && (
            <div className="fz-stack">
              <FzPanel kicker="SALARY CAP & SURPLUS ENGINE" title="Contract Valuation ($104M Cap)" accent="gold">
                <div className="fz-hub-grid3">
                  <div className="fz-insp-stat">
                    <span className="fz-insp-stat-lbl">Cap Hit (AAV)</span>
                    <strong className="fz-insp-stat-val">{fmtMoney(player.capHitM)}</strong>
                    <span className="fz-insp-stat-sub">
                      {player.capHitM != null ? `${((player.capHitM / 104) * 100).toFixed(1)}% of $104M cap` : "No cap data"}
                    </span>
                  </div>
                  <div className="fz-insp-stat">
                    <span className="fz-insp-stat-lbl">Fair Market Value</span>
                    <strong className="fz-insp-stat-val">{fmtMoney(player.marketValueM)}</strong>
                    <span className="fz-insp-stat-sub">84-GP WAR valuation</span>
                  </div>
                  <div className="fz-insp-stat">
                    <span className="fz-insp-stat-lbl">Surplus / Year</span>
                    <strong
                      className="fz-insp-stat-val"
                      style={{ color: (player.surplusM ?? 0) >= 0 ? "#4ADE80" : "#F26464" }}
                    >
                      {fmtMoney(player.surplusM, true)}
                    </strong>
                    <span className="fz-insp-stat-sub">Fair value minus cap hit</span>
                  </div>
                </div>
              </FzPanel>

              {playerVault && playerVault.milestones && playerVault.milestones.length > 0 && (
                <FzPanel kicker="VAULT 1924 FRANCHISE BRIDGE" title="Active Bruins All-Time Milestones" accent="brown">
                  <div className="fz-stack">
                    {playerVault.milestones.slice(0, 4).map((m, i) => (
                      <div key={i} className="fz-insp-stat">
                        <span className="fz-insp-stat-lbl">{m.label ?? m.title ?? "Franchise Milestone"}</span>
                        <strong className="fz-insp-stat-val" style={{ fontSize: 16 }}>
                          {m.remaining != null ? `${m.remaining} ${m.unit ?? ""} away` : "Active chase"}
                        </strong>
                        {m.eta_gp != null && <span className="fz-insp-stat-sub">Projected ETA: ~{m.eta_gp} GP</span>}
                      </div>
                    ))}
                  </div>
                </FzPanel>
              )}
            </div>
          )}

          {tab === "comps" && (
            <FzPanel
              kicker="Z-SCORE ARCHETYPE EXPLORER (6 METRICS)"
              title="Closest NHL Comparables"
              subtitle="Click any comparable skater to jump straight into their Player Hub."
              accent="gold"
            >
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {nhlComps.map(({ rec, fit, sameArch }) => (
                  <button
                    key={rec.player_id}
                    type="button"
                    className="fz-hub-comp-row"
                    onClick={() => openPlayerHub({ playerId: Number(rec.player_id), name: rec.name, team: rec.team, tab: "profile" })}
                  >
                    <div>
                      <strong style={{ color: "#FFFFFF" }}>{rec.name}</strong>{" "}
                      <span style={{ color: "#9A9A9A" }}>
                        ({rec.team} &middot; {rec.pos} &middot; OVR {Math.round(rec.ovr ?? 60)}
                        {rec.cap_hit_m != null ? ` \u00b7 ${fmtMoney(rec.cap_hit_m)}` : ""})
                      </span>
                      <div style={{ fontSize: 10, color: "#B87D56", marginTop: 2 }}>{rec.archetype ?? rec.pos}</div>
                    </div>
                    <FzBadge tone={sameArch && fit >= 82 ? "gold" : "brown"}>
                      {sameArch && fit >= 82 ? `PURE ${fit}%` : `BLEND ${fit}%`}
                    </FzBadge>
                  </button>
                ))}
              </div>
            </FzPanel>
          )}
        </div>
      </aside>
    </div>
  );
}
