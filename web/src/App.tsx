import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, Archive, ArrowLeftRight, ChevronLeft, ChevronRight,
  Flame, Layers, Radio, Search, Shield, Trophy, Users,
} from "lucide-react";
import type { CanvasFormat } from "./components/CardFrame";
import { ViewErrorBoundary } from "./components/ErrorBoundary";
import { CommandPalette, type NavShortcut, type WorkspaceId } from "./components/CommandPalette";
import { BRAND } from "./config/brand";
import "./design/v4-shell.css";
import { BruinsPulseModule } from "./modules/bruins_war_room/BruinsPulseModule";
import { BruinsWarRoom } from "./modules/bruins_war_room/BruinsWarRoom";
import { Vault1924Module } from "./modules/bruins_war_room/Vault1924Module";
import { GoalieLabModule } from "./modules/bruins_war_room/GoalieLabModule";
import { HeatmapsModule } from "./modules/HeatmapsModule";
import { PlayoffsModule } from "./modules/PlayoffsModule";
import { PostGameModule } from "./modules/PostGameModule";
import { SlateLedgerModule } from "./modules/SlateLedgerModule";
import { WarModule } from "./modules/WarModule";
import type { PlayerCardsV2Artifact } from "./modules/war_v2/types";
import { FLAZCO_EVENTS, openPlayerHub, type StageTradeTargetDetail } from "./navigation/flazcoLink";
import type {
  ManifestArtifact, PlayoffArtifact, RecentGamesArtifact, SlateArtifact, SpatialArtifact,
} from "./types/artifacts";

type BruinsViewId = "pulse" | "roster" | "chemistry" | "trade" | "vault" | "goalies";
type LeagueViewId = "slate" | "postgame" | "playoffs" | "scouting" | "heatmaps";
type AnyViewId = BruinsViewId | LeagueViewId;

async function loadJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} on ${url}`);
  return res.json();
}

const SHORTCUTS: NavShortcut[] = [
  { id: "b-pulse", workspace: "bruins", viewId: "pulse", code: "01", label: "Pulse & BOS Games", hint: "Every Boston Bruins game by season — Match Center, Boxscore & Shot Map" },
  { id: "b-roster", workspace: "bruins", viewId: "roster", code: "02", label: "Roster & Cap", hint: "BOS roster, contracts, Fair Value & 5-year WAR trajectory" },
  { id: "b-chem", workspace: "bruins", viewId: "chemistry", code: "03", label: "Chemistry Lab", hint: "5v5 WOWY matrix & Bruins line combinations (Milestone 4)" },
  { id: "b-trade", workspace: "bruins", viewId: "trade", code: "04", label: "Trade & Target Lab", hint: "31-team trade scanner & BOS cap simulator" },
  { id: "b-vault", workspace: "bruins", viewId: "vault", code: "05", label: "Vault 1924", hint: "1924-2027 franchise archive, rafters, active climb & On This Day" },
  { id: "b-goalies", workspace: "bruins", viewId: "goalies", code: "06", label: "Goalie Lab", hint: "GSAx, HD/MD/LD & 3-yr crease splits" },
  { id: "l-slate", workspace: "league", viewId: "slate", code: "01", label: "Matchday & Slate", hint: "Daily NHL matchups, win probabilities & leverage" },
  { id: "l-post", workspace: "league", viewId: "postgame", code: "02", label: "Post-Game 32", hint: "All recent NHL games (including BOS) — Match Center & Shot Map" },
  { id: "l-playoffs", workspace: "league", viewId: "playoffs", code: "03", label: "Playoffs & Race", hint: "10K Monte Carlo playoff odds & standings across 32 teams" },
  { id: "l-scout", workspace: "league", viewId: "scouting", code: "04", label: "Scouting 32", hint: "V3.4 WAR & RAPM player cards and cohort leaderboards" },
  { id: "l-heat", workspace: "league", viewId: "heatmaps", code: "05", label: "Heatmaps KDE", hint: "32-team isolated xG spatial profiles" },
];

const EXPORTABLE_VIEWS = new Set<AnyViewId>(["pulse", "slate", "postgame", "playoffs", "scouting", "heatmaps"]);

function navIcon(viewId: AnyViewId) {
  switch (viewId) {
    case "pulse": return <Radio size={15} />;
    case "roster": return <Users size={15} />;
    case "chemistry": return <Flame size={15} />;
    case "trade": return <ArrowLeftRight size={15} />;
    case "vault": return <Archive size={15} />;
    case "goalies": return <Shield size={15} />;
    case "slate": return <Activity size={15} />;
    case "postgame": return <Layers size={15} />;
    case "playoffs": return <Trophy size={15} />;
    case "scouting": return <Shield size={15} />;
    case "heatmaps": return <Flame size={15} />;
  }
}

export function App() {
  const [workspace, setWorkspace] = useState<WorkspaceId>(() => {
    const sp = new URLSearchParams(window.location.search);
    return sp.get("tab") === "war" || sp.has("player") || sp.has("slide") ? "league" : "bruins";
  });
  const [bruinsView, setBruinsView] = useState<BruinsViewId>("roster");
  const [leagueView, setLeagueView] = useState<LeagueViewId>(() => {
    const sp = new URLSearchParams(window.location.search);
    return sp.get("tab") === "war" || sp.has("player") || sp.has("slide") ? "scouting" : "slate";
  });
  const [collapsed, setCollapsed] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [format, setFormat] = useState<CanvasFormat>("full");
  const [selectedSeason, setSelectedSeason] = useState<string>("");
  const [focusPlayerId, setFocusPlayerId] = useState<number | null>(null);
  const [focusBosGameId, setFocusBosGameId] = useState<number | null>(null);
  const [tradeBridge, setTradeBridge] = useState<{ nhlId: number; seq: number } | null>(null);

  const [manifest, setManifest] = useState<ManifestArtifact | null>(null);
  const [playoffs, setPlayoffs] = useState<PlayoffArtifact | null>(null);
  const [slate, setSlate] = useState<SlateArtifact | null>(null);
  const [spatial, setSpatial] = useState<SpatialArtifact | null>(null);
  const [cardsV2, setCardsV2] = useState<PlayerCardsV2Artifact | null>(null);
  const [recentGames, setRecentGames] = useState<RecentGamesArtifact | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      loadJson<ManifestArtifact>("/data/manifest.json"),
      loadJson<PlayoffArtifact>("/data/playoffs.json"),
      loadJson<SlateArtifact>("/data/slate.json"),
      loadJson<SpatialArtifact>("/data/spatial_profiles.json"),
      loadJson<PlayerCardsV2Artifact>("/data/player_cards_v2.json"),
      loadJson<RecentGamesArtifact>("/data/recent_games.json"),
    ])
      .then(([m, p, s, sp, c2, rg]) => {
        setManifest(m); setPlayoffs(p); setSlate(s); setSpatial(sp); setCardsV2(c2); setRecentGames(rg);
        setSelectedSeason(m.season);
      })
      .catch((err) => setError(String(err)));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const activeView: AnyViewId = workspace === "bruins" ? bruinsView : leagueView;
  const sideItems = useMemo(() => SHORTCUTS.filter((s) => s.workspace === workspace), [workspace]);
  const activeMeta = useMemo(() => SHORTCUTS.find((s) => s.workspace === workspace && s.viewId === activeView), [workspace, activeView]);

  useEffect(() => {
    if (activeMeta) document.title = BRAND.viewTitle(activeMeta.label);
  }, [activeMeta]);

  const handleNavigate = useCallback((ws: WorkspaceId, viewId: string) => {
    setWorkspace(ws);
    if (ws === "bruins") setBruinsView(viewId as BruinsViewId);
    else setLeagueView(viewId as LeagueViewId);
  }, []);

  const handleOpenPlayer = useCallback((nhlId: number) => {
    sessionStorage.setItem("bn_focus_player_id", String(nhlId));
    openPlayerHub({ playerId: nhlId });
  }, []);

  const handleSendToTrade = useCallback((nhlId: number) => {
    setTradeBridge((prev) => ({ nhlId, seq: (prev?.seq ?? 0) + 1 }));
    setWorkspace("bruins");
    setBruinsView("trade");
  }, []);

  const handleOpenBosGameFromLeague = useCallback((gameId: number) => {
    if (manifest?.season) setSelectedSeason(manifest.season);
    setFocusBosGameId(gameId);
    setWorkspace("bruins");
    setBruinsView("pulse");

  useEffect(() => {
    const onOpenScouting = (ev: Event) => {
      const detail = (ev as CustomEvent<{ playerId?: number }>).detail;
      if (!detail?.playerId) return;
      setFocusPlayerId(detail.playerId);
      setWorkspace("league");
      setLeagueView("scouting");
    };
    const onStageTrade = (ev: Event) => {
      const detail = (ev as CustomEvent<StageTradeTargetDetail>).detail;
      if (!detail?.playerId) return;
      setTradeBridge((prev) => ({ nhlId: detail.playerId, seq: (prev?.seq ?? 0) + 1 }));
      setWorkspace("bruins");
      setBruinsView("trade");
    };
    const onInjectChem = () => {
      setWorkspace("bruins");
      setBruinsView("chemistry");
    };
    window.addEventListener(FLAZCO_EVENTS.openScouting32, onOpenScouting);
    window.addEventListener(FLAZCO_EVENTS.stageTrade, onStageTrade);
    window.addEventListener(FLAZCO_EVENTS.injectChemistry, onInjectChem);
    return () => {
      window.removeEventListener(FLAZCO_EVENTS.openScouting32, onOpenScouting);
      window.removeEventListener(FLAZCO_EVENTS.stageTrade, onStageTrade);
      window.removeEventListener(FLAZCO_EVENTS.injectChemistry, onInjectChem);
    };
  }, []);
  }, [manifest]);

  const ready = Boolean(manifest && playoffs && slate && spatial && cardsV2 && recentGames);
  const seasonOptions = useMemo(() => {
    if (manifest?.available_seasons?.length) return manifest.available_seasons;
    const id = manifest?.season ?? cardsV2?.season ?? "20262027";
    return [{ id, label: manifest?.season_label ?? `${id.slice(0, 4)}?${id.slice(6, 8)}`, is_current: true }];
  }, [manifest, cardsV2]);

  const currentSeasonId = selectedSeason || seasonOptions[0].id;
  const currentSeasonLabel = seasonOptions.find((s) => s.id === currentSeasonId)?.label ?? manifest?.season_label ?? "2026–27";

  const updatedStr = useMemo(() => {
    const raw = manifest?.updated_utc ?? cardsV2?.summary.updated_utc;
    if (!raw) return "Auto Sync";
    const d = new Date(raw);
    return Number.isNaN(d.getTime())
      ? "Auto Sync"
      : `UPD ${d.toLocaleDateString("en-US", { month: "short", day: "2-digit" })} · ${d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
  }, [manifest, cardsV2]);

  const bosCount = useMemo(() => cardsV2?.players.filter((p) => p.identity.team_code === "BOS").length ?? 0, [cardsV2]);

  return (
    <div className={`v4-layout ws-${workspace}`}>
      <aside className={`v4-sidebar ${collapsed ? "collapsed" : ""}`}>
        <div className="v4-sb-brand">
          <img src={workspace === "bruins" ? BRAND.logoGold : BRAND.logoDark} alt={BRAND.osName} className="v4-sb-logo" onError={(e) => { e.currentTarget.src = "/brand/Bruins-Numbers-Badge.png"; }} />
          {!collapsed && (
            <div className="v4-sb-id">
              <span className="v4-sb-name">{BRAND.studioTitle}</span>
              <span className="v4-sb-sub">{workspace === "bruins" ? "Bruins HQ" : "NHL League"}</span>
            </div>
          )}
        </div>

        <nav className="v4-sb-nav" aria-label="Main navigation">
          {!collapsed && (
            <div className="v4-sb-label">{workspace === "bruins" ? "Boston Bruins OS" : "32-Team League Hub"}</div>
          )}
          {sideItems.map((item) => (
            <button
              key={item.id}
              className={`v4-sb-item ${activeView === item.viewId ? "active" : ""}`}
              onClick={() => handleNavigate(item.workspace, item.viewId)}
              title={item.label}
            >
              <span className="v4-sb-icon">{navIcon(item.viewId as AnyViewId)}</span>
              {!collapsed && <span className="v4-sb-text">{item.code} · {item.label}</span>}
              
            </button>
          ))}
        </nav>

        <div className="v4-sb-bottom">
          {!collapsed && (
            <div className="v4-sb-card">
              <div className="v4-sb-card-k">Active Season · {currentSeasonLabel}</div>
              <div className="v4-sb-card-v">{bosCount} Bruins · {cardsV2?.summary.total_players ?? 0} NHL profiles</div>
            </div>
          )}
          <button className="v4-sb-toggle" onClick={() => setCollapsed((c) => !c)}>
            {collapsed ? <ChevronRight size={15} /> : <><ChevronLeft size={15} /> Collapse</>}
          </button>
        </div>
      </aside>

      <div className="v4-main-col">
        <header className="v4-headbar">
          <div className="v4-ws-switch" role="tablist" aria-label="Workspace">
            <button className={`v4-ws-btn bruins ${workspace === "bruins" ? "active" : ""}`} onClick={() => setWorkspace("bruins")}>Bruins HQ</button>
            <button className={`v4-ws-btn league ${workspace === "league" ? "active" : ""}`} onClick={() => setWorkspace("league")}>NHL League</button>
          </div>

          <button className="v4-cmd-trigger" onClick={() => setCmdOpen(true)}>
            <span className="v4-cmd-trigger-l"><Search size={14} /> Search player, team, or view...</span>
            <kbd className="v4-kbd">Ctrl+K</kbd>
          </button>

          <div className="v4-hb-right">
            <select
              className="v4-season-select"
              value={currentSeasonId}
              onChange={(e) => setSelectedSeason(e.target.value)}
              aria-label="Select season"
            >
              {seasonOptions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}{s.bruins_games ? ` (${s.bruins_games} BOS GP)` : ""}
                </option>
              ))}
            </select>
            <span className="v4-fresh-pill"><span className="v4-fresh-dot" />{updatedStr}</span>
          </div>
        </header>

        <main className="v4-stage">
          {activeMeta && (
            <div className="v4-view-header">
              <div>
                <div className="v4-crumb">{workspace === "bruins" ? "BRUINS HQ" : "NHL LEAGUE"} / {activeMeta.code} · {activeMeta.label}</div>
                <h1 className="v4-view-title">{activeMeta.label}</h1>
              </div>
              {EXPORTABLE_VIEWS.has(activeView) && (
                <div className="v4-fmt-bar">
                  {([["full", "FULL"], ["4x3", "X 4:3"], ["4x5", "MOB 4:5"]] as [CanvasFormat, string][]).map(([f, lbl]) => (
                    <button key={f} className={`v4-fmt-btn ${format === f ? "active" : ""}`} onClick={() => setFormat(f)}>{lbl}</button>
                  ))}
                </div>
              )}
            </div>
          )}

          <ViewErrorBoundary resetKey={`${workspace}-${activeView}-${currentSeasonId}`}>
            {error ? (
              <div style={{ color: "#f87171", fontFamily: "var(--font-mono)", fontSize: 13 }}>Loading error: {error}</div>
            ) : !ready ? (
              <div style={{ color: "#94a3b8", fontFamily: "var(--font-mono)", fontSize: 13 }}>Loading {BRAND.osName} OS...</div>
            ) : workspace === "bruins" ? (
              bruinsView === "pulse" ? (
                <BruinsPulseModule
                  season={currentSeasonId}
                  seasonLabel={currentSeasonLabel}
                  format={format}
                  focusGameId={focusBosGameId}
                  onSwitchToLeagueGames={() => { setWorkspace("league"); setLeagueView("postgame"); }}
                  onOpenPlayer={handleOpenPlayer}
                />
              ) : bruinsView === "goalies" ? (
                <GoalieLabModule />
              ) : bruinsView === "vault" ? (
                <Vault1924Module />
              ) : (
                <BruinsWarRoom activeView={bruinsView} artifactData={cardsV2} externalTrade={tradeBridge} onOpenPlayer={handleOpenPlayer} />
              )
            ) : leagueView === "slate" ? (
              <SlateLedgerModule slate={slate!} calibration={manifest!.calibration} format={format} />
            ) : leagueView === "postgame" ? (
              <PostGameModule data={recentGames!} format={format} onOpenInBruins={handleOpenBosGameFromLeague} onOpenPlayer={handleOpenPlayer} />
            ) : leagueView === "playoffs" ? (
              <PlayoffsModule data={playoffs!} calibration={manifest!.calibration} format={format} />
            ) : leagueView === "scouting" ? (
              <WarModule format={format} focusPlayerId={focusPlayerId} onSendToTrade={handleSendToTrade} />
            ) : (
              <HeatmapsModule data={spatial!} format={format} />
            )}
          </ViewErrorBoundary>
        </main>

        <footer className="v4-footer">
          <span><strong>{BRAND.osName}</strong> · © {new Date().getFullYear()} {BRAND.author} · {BRAND.subtitle} ({BRAND.engineVersion})</span>
          <span>
            xG/RAPM Engine · {manifest?.calibration.graded_games ?? 0} graded games (AUC {(manifest?.calibration.xg_oof_auc ?? 0).toFixed(3)} · Brier {(manifest?.calibration.brier_score ?? 0).toFixed(3)}) · Sources: NHL API &amp; EDGE
          </span>
        </footer>
      </div>

      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        players={cardsV2?.players ?? []}
        shortcuts={SHORTCUTS}
        onNavigate={handleNavigate}
        onOpenPlayer={handleOpenPlayer}
        onSendToTrade={handleSendToTrade}
      />
    </div>
  );
}
