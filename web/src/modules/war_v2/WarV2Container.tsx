import { BRAND } from "../../config/brand";
import { useEffect, useMemo, useState } from "react";
import type { CanvasFormat } from "../../components/CardFrame";
import "../../design/triptyque-v2.css";
import { getTeamLogoUrl } from "../../design/teams";
import { copyCardToClipboard, downloadCardPng, proxyNhlAsset } from "./exportClipboard";
import { MethodologyView } from "./MethodologyView";
import { fmtMoney, fmtSignedMoney, SemanticPill } from "./primitives";
import { Slide01Overview } from "./Slide01Overview";
import { Slide02RoleDna } from "./Slide02RoleDna";
import { Slide03FullLog } from "./Slide03FullLog";
import type { CohortV2, PlayerCardsV2Artifact, RatioV2, SlideKeyV2, TeamThemeV2 } from "./types";

type ViewMode = SlideKeyV2 | "board" | "methodology";
type CohortFilter = "ALL" | CohortV2;
type ExportState = "idle" | "busy" | "copied" | "saved" | "error";

const FALLBACK_THEME: TeamThemeV2 = {
  team_code: "NHL",
  full_name: "NHL",
  header_bg: "#111111",
  header_accent: "#1D4ED8",
  header_text: "#FFFFFF",
  header_muted: "#CBD5E1",
};

export function WarV2Container({ format, focusPlayerId, onSendToTrade }: { format: CanvasFormat; focusPlayerId?: number | null; onSendToTrade?: (nhlId: number) => void }) {
  const [artifact, setArtifact] = useState<PlayerCardsV2Artifact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ViewMode>("overview");
  const [ratio, setRatio] = useState<RatioV2>(format === "4x3" ? "4:3" : "4:5");
  const [cohortFilter, setCohortFilter] = useState<CohortFilter>("ALL");
  const [teamFilter, setTeamFilter] = useState<string>("ALL");
  const [query, setQuery] = useState<string>("");
  const [selectedId, setSelectedId] = useState<number>(0);
  const [exportState, setExportState] = useState<ExportState>("idle");

  useEffect(() => {
    if (!focusPlayerId || !artifact) return;
    const hit = artifact.players.find((p) => p.identity.nhl_id === focusPlayerId);
    if (hit) {
      setTeamFilter(hit.identity.team_code);
      setCohortFilter("ALL");
      setQuery("");
      setSelectedId(hit.identity.nhl_id);
      setView("overview");
    }
  }, [focusPlayerId, artifact]);

  useEffect(() => {
    if (format === "4x5") setRatio("4:5");
    else if (format === "4x3") setRatio("4:3");
  }, [format]);

  useEffect(() => {
    let active = true;
    const url = `${import.meta.env.BASE_URL}data/player_cards_v2.json`;
    fetch(url)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status} on ${url}`);
        return res.json() as Promise<PlayerCardsV2Artifact>;
      })
      .then((json) => {
        if (!active) return;
        setArtifact(json);

        const params = new URLSearchParams(window.location.search);
        const sParam = params.get("slide");
        if (sParam === "overview" || sParam === "role_dna" || sParam === "full_log") setView(sParam);
        const rParam = params.get("ratio");
        if (rParam === "4:5" || rParam === "4:3") setRatio(rParam);
        const pParam = params.get("player")?.trim().toLowerCase();
        if (pParam) {
          const hit = json.players.find((p) => `${p.identity.first_name} ${p.identity.last_name}`.toLowerCase() === pParam);
          if (hit) {
            setSelectedId(hit.identity.nhl_id);
            return;
          }
        }
        const focusId = Number(sessionStorage.getItem("bn_focus_player_id") || "0");
      if (focusId) {
        sessionStorage.removeItem("bn_focus_player_id");
        const focusHit = json.players.find((p) => p.identity.nhl_id === focusId);
        if (focusHit) {
          setTeamFilter(focusHit.identity.team_code);
          setSelectedId(focusHit.identity.nhl_id);
        } else if (json.players.length) {
          setSelectedId(json.players[0].identity.nhl_id);
        }
      } else if (json.players.length) setSelectedId(json.players[0].identity.nhl_id);
      })
      .catch((err) => {
        if (active) setError(String(err));
      });
    return () => {
      active = false;
    };
  }, []);

  const teams = useMemo(() => (artifact ? Object.keys(artifact.team_themes).sort() : []), [artifact]);

  const filtered = useMemo(() => {
    if (!artifact) return [];
    const q = query.trim().toLowerCase();
    return artifact.players.filter((p) => {
      if (cohortFilter !== "ALL" && p.identity.cohort !== cohortFilter) return false;
      if (teamFilter !== "ALL" && p.identity.team_code !== teamFilter) return false;
      if (q) {
        const full = `${p.identity.first_name} ${p.identity.last_name}`.toLowerCase();
        if (!full.includes(q) && !p.identity.team_code.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [artifact, cohortFilter, teamFilter, query]);

  const isFiltered = teamFilter !== "ALL" || cohortFilter !== "ALL";

  useEffect(() => {
    if (isFiltered && query) setQuery("");
  }, [isFiltered, query]);

  useEffect(() => {
    if (isFiltered && filtered.length > 0 && !filtered.some((p) => p.identity.nhl_id === selectedId)) {
      setSelectedId(filtered[0].identity.nhl_id);
    }
  }, [isFiltered, filtered, selectedId]);

  if (error) {
    return <div style={{ padding: 24, color: "#DC2626", fontWeight: 700 }}>Failed to load player_cards_v2.json: {error}</div>;
  }
  if (!artifact || !artifact.players.length) {
    return <div style={{ padding: 24, color: "#64748B", fontWeight: 600 }}>Loading {BRAND.studioTitle} Triptyque...</div>;
  }

  const player = artifact.players.find((p) => p.identity.nhl_id === selectedId) ?? filtered[0] ?? artifact.players[0];
  const theme = artifact.team_themes[player.identity.team_code] ?? FALLBACK_THEME;
  const isCardView = view === "overview" || view === "role_dna" || view === "full_log";

  const buildFilename = () => {
    const slug = `${player.identity.first_name}_${player.identity.last_name}`
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_");
    const rSlug = ratio.replace(":", "x");
    return `${slug}_${view}_${rSlug}.png`;
  };

  const handleCopy = async () => {
    if (!isCardView || exportState === "busy") return;
    setExportState("busy");
    try {
      await copyCardToClipboard("export-card");
      setExportState("copied");
    } catch {
      setExportState("error");
    } finally {
      window.setTimeout(() => setExportState("idle"), 2000);
    }
  };

  const handleDownload = async () => {
    if (!isCardView || exportState === "busy") return;
    setExportState("busy");
    try {
      await downloadCardPng(buildFilename(), "export-card");
      setExportState("saved");
    } catch {
      setExportState("error");
    } finally {
      window.setTimeout(() => setExportState("idle"), 2000);
    }
  };

  const copyLabel =
    exportState === "busy" ? "Capture..." : exportState === "copied" ? "Copie !" : exportState === "error" ? "Erreur" : "Copier PNG";

  return (
    <div className="tv2-shell">
      <div className="studio-controls-bar" style={{ maxWidth: view === "board" || view === "methodology" ? "none" : ratio === "4:5" ? 1080 : 1440, width: "100%" }}>
        <div className="ctrl-pills">
          <button className={`ctrl-btn ${view === "overview" ? "active" : ""}`} onClick={() => setView("overview")}>
            01 · Overview
          </button>
          <button className={`ctrl-btn ${view === "role_dna" ? "active" : ""}`} onClick={() => setView("role_dna")}>
            02 · Role DNA
          </button>
          <button className={`ctrl-btn ${view === "full_log" ? "active" : ""}`} onClick={() => setView("full_log")}>
            03 · Full Log
          </button>
          <button className={`ctrl-btn ${view === "board" ? "active" : ""}`} onClick={() => setView("board")}>
            Leaderboard ({filtered.length})
          </button>
          <button className={`ctrl-btn ${view === "methodology" ? "active" : ""}`} onClick={() => setView("methodology")}>
            Methodology
          </button>
          <button className={`ctrl-btn ${ratio === "4:5" ? "active" : ""}`} onClick={() => setRatio(ratio === "4:5" ? "4:3" : "4:5")}>
            Ratio {ratio}
          </button>

          {isCardView && (
            <>
              <button
                className={`ctrl-btn ${exportState === "copied" ? "active" : ""}`}
                onClick={handleCopy}
                disabled={exportState === "busy"}
                title="Copier cette carte en PNG @2x dans le presse-papiers"
              >
                {copyLabel}
              </button>
              <button
                className="ctrl-btn"
                onClick={handleDownload}
                disabled={exportState === "busy"}
                title="Telecharger cette carte en PNG @2x"
              >
                {exportState === "saved" ? "OK" : "PNG"}
              </button>
            </>
          )}
        </div>

        <div className="ctrl-pills" style={{ alignItems: "center" }}>
          {(["ALL", "C", "W", "D", "G"] as CohortFilter[]).map((cf) => (
            <button key={cf} className={`team-chip ${cohortFilter === cf ? "active" : ""}`} onClick={() => setCohortFilter(cf)}>
              {cf}
            </button>
          ))}

          <select className="ctrl-select" value={teamFilter} onChange={(e) => setTeamFilter(e.target.value)} aria-label="Filter team">
            <option value="ALL">All 32 Teams</option>
            {teams.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>

          {isFiltered ? (
            <select
              className="ctrl-select ctrl-player-select"
              value={filtered.some((p) => p.identity.nhl_id === selectedId) ? selectedId : (filtered[0]?.identity.nhl_id ?? "")}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              aria-label="Select filtered player"
            >
              {filtered.length === 0 ? (
                <option value="">No players found</option>
              ) : (
                filtered.map((p) => (
                  <option key={p.identity.nhl_id} value={p.identity.nhl_id}>
                    {`${p.identity.first_name} ${p.identity.last_name} (${[p.identity.cohort, ...(teamFilter === "ALL" ? [p.identity.team_code] : [])].join(" · ")}) — OVR ${p.overview.index_ovr}`}
                  </option>
                ))
              )}
            </select>
          ) : (
            <input
            className="ctrl-input"
            type="search"
            placeholder="Search player..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              const q = e.target.value.trim().toLowerCase();
              if (q.length >= 2) {
                const hit = artifact.players.find((p) => `${p.identity.first_name} ${p.identity.last_name}`.toLowerCase().includes(q));
                if (hit) setSelectedId(hit.identity.nhl_id);
              }
            }}
          />
          )}
          {onSendToTrade && selectedId > 0 && (
            <button type="button" className="v4-bridge-trade-btn" onClick={() => onSendToTrade(selectedId)}>
              ⇄ Trade Lab BOS
            </button>
          )}
        </div>
      </div>

      {view === "methodology" ? (
        <MethodologyView totalPlayers={artifact.summary.total_players} salaryCapM={artifact.summary.salary_cap_m} />
      ) : view === "board" ? (
        <div className="tv2-mod" style={{ width: "100%" }}>
          <div className="tv2-mod-head">
            <span className="tv2-mod-title">{BRAND.studioTitle} · Cohort Leaderboard</span>
            <span className="tv2-mod-sub">{artifact.summary.total_players} PLAYERS AUDITED · OVR = 55 + 15*Z</span>
          </div>
          <table className="tv2-dark-board tv2-table">
            <thead>
              <tr>
                <th className="left">#</th>
                <th className="left">Player</th>
                <th className="left">Pos / Cohort</th>
                <th>OVR</th>
                <th>3Y WAR</th>
                <th>Cap Hit</th>
                <th>Fair Value</th>
                <th>Surplus</th>
              </tr>
            </thead>
            <tbody>
              {filtered.slice(0, 25).map((p, idx) => (
                <tr
                  key={p.identity.nhl_id}
                  style={{ cursor: "pointer" }}
                  onClick={() => {
                    setSelectedId(p.identity.nhl_id);
                    setView("overview");
                  }}
                >
                  <td className="left" style={{ color: "#64748B" }}>{idx + 1}</td>
                  <td className="left">
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <img src={proxyNhlAsset(getTeamLogoUrl(p.identity.team_code))} alt={p.identity.team_code} style={{ width: 18, height: 18 }} />
                      <strong>{p.identity.first_name} {p.identity.last_name}</strong>
                      <span style={{ fontSize: 10, color: "#64748B" }}>{p.identity.team_code} · {p.identity.nationality_iso3}</span>
                    </div>
                  </td>
                  <td className="left">{p.identity.effective_pos} ({p.identity.cohort})</td>
                  <td><SemanticPill pct={p.overview.index_ovr} /></td>
                  <td>{p.overview.true_war_3y >= 0 ? "+" : ""}{p.overview.true_war_3y.toFixed(1)}</td>
                  <td>{p.overview.valuation_3y.cap_hit_m > 0 ? fmtMoney(p.overview.valuation_3y.cap_hit_m) : "N/A"}</td>
                  <td>{fmtMoney(p.overview.valuation_3y.fair_value_m)}</td>
                  <td style={{ color: p.overview.valuation_3y.cap_hit_m > 0 ? (p.overview.valuation_3y.surplus_m >= 0 ? "#0D9488" : "#DC2626") : "#64748B" }}>
                    {p.overview.valuation_3y.cap_hit_m > 0 ? fmtSignedMoney(p.overview.valuation_3y.surplus_m) : "N/A"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : view === "overview" ? (
        <Slide01Overview player={player} theme={theme} ratio={ratio} salaryCapM={artifact.summary.salary_cap_m} />
      ) : view === "role_dna" ? (
        <Slide02RoleDna player={player} theme={theme} ratio={ratio} goalieScatter={artifact.goalie_scatter} />
      ) : (
        <Slide03FullLog player={player} theme={theme} ratio={ratio} />
      )}
    </div>
  );
}