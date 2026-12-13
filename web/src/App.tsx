import { useEffect, useState } from "react";
import { Activity, Flame, Layers, Shield, Trophy } from "lucide-react";
import type { CanvasFormat } from "./components/CardFrame";
import { HeatmapsModule } from "./modules/HeatmapsModule";
import { PlayoffsModule } from "./modules/PlayoffsModule";
import { PostGameModule } from "./modules/PostGameModule";
import { SlateLedgerModule } from "./modules/SlateLedgerModule";
import { WarModule } from "./modules/WarModule";
import type {
  ManifestArtifact,
  PlayoffArtifact,
  RecentGamesArtifact,
  SlateArtifact,
  SpatialArtifact,
  WarBoardArtifact,
} from "./types/artifacts";

type TabId = "playoffs" | "slate" | "heatmaps" | "war" | "postgame";

async function loadJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} sur ${url}`);
  return res.json();
}

export function App() {
  const [tab, setTab] = useState<TabId>("playoffs");
  const [format, setFormat] = useState<CanvasFormat>("full");
  const [manifest, setManifest] = useState<ManifestArtifact | null>(null);
  const [playoffs, setPlayoffs] = useState<PlayoffArtifact | null>(null);
  const [slate, setSlate] = useState<SlateArtifact | null>(null);
  const [spatial, setSpatial] = useState<SpatialArtifact | null>(null);
  const [warBoard, setWarBoard] = useState<WarBoardArtifact | null>(null);
  const [recentGames, setRecentGames] = useState<RecentGamesArtifact | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      loadJson<ManifestArtifact>("/data/manifest.json"),
      loadJson<PlayoffArtifact>("/data/playoffs.json"),
      loadJson<SlateArtifact>("/data/slate.json"),
      loadJson<SpatialArtifact>("/data/spatial_profiles.json"),
      loadJson<WarBoardArtifact>("/data/war_board.json"),
      loadJson<RecentGamesArtifact>("/data/recent_games.json"),
    ])
      .then(([m, p, s, sp, w, rg]) => {
        setManifest(m);
        setPlayoffs(p);
        setSlate(s);
        setSpatial(sp);
        setWarBoard(w);
        setRecentGames(rg);
      })
      .catch((err) => setError(String(err)));
  }, []);

  const ready = Boolean(manifest && playoffs && slate && spatial && warBoard && recentGames);

  return (
    <div className="studio-shell">
      <header className="studio-topbar">
        <div className="brand-lockup">
          <span className="brand-mark">Hockey Index</span>
          <span className="brand-badge">V1 PRO</span>
        </div>

        <nav className="studio-nav">
          <button className={`nav-btn ${tab === "playoffs" ? "active" : ""}`} onClick={() => setTab("playoffs")}>
            <Trophy size={14} /> Playoffs & Bracket
          </button>
          <button className={`nav-btn ${tab === "slate" ? "active" : ""}`} onClick={() => setTab("slate")}>
            <Activity size={14} /> Slate & Ledger
          </button>
          <button className={`nav-btn ${tab === "heatmaps" ? "active" : ""}`} onClick={() => setTab("heatmaps")}>
            <Flame size={14} /> KDE Heatmaps
          </button>
          <button className={`nav-btn ${tab === "war" ? "active" : ""}`} onClick={() => setTab("war")}>
            <Shield size={14} /> WAR & RAPM
          </button>
          <button className={`nav-btn ${tab === "postgame" ? "active" : ""}`} onClick={() => setTab("postgame")}>
            <Layers size={14} /> Post-Game
          </button>
        </nav>

        <div className="format-switcher">
          {(
            [
              ["full", "FULL"],
              ["4x3", "X 4:3"],
              ["4x5", "MOB 4:5"],
            ] as [CanvasFormat, string][]
          ).map(([f, label]) => (
            <button key={f} className={`fmt-btn ${format === f ? "active" : ""}`} onClick={() => setFormat(f)}>
              {label}
            </button>
          ))}
        </div>
      </header>

      <main className="studio-stage">
        {error ? (
          <div style={{ color: "#dc2626", fontFamily: "var(--font-mono)", fontSize: 13 }}>
            Erreur de chargement : {error}
          </div>
        ) : !ready ? (
          <div style={{ color: "var(--ws-muted)", fontFamily: "var(--font-mono)", fontSize: 13 }}>
            Chargement des artefacts V1 PRO...
          </div>
        ) : tab === "playoffs" ? (
          <PlayoffsModule data={playoffs!} calibration={manifest!.calibration} format={format} />
        ) : tab === "slate" ? (
          <SlateLedgerModule slate={slate!} calibration={manifest!.calibration} format={format} />
        ) : tab === "heatmaps" ? (
          <HeatmapsModule data={spatial!} format={format} />
        ) : tab === "war" ? (
          <WarModule data={warBoard!} format={format} />
        ) : (
          <PostGameModule data={recentGames!} format={format} />
        )}
      </main>
    </div>
  );
}