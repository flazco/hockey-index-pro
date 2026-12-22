import { useEffect, useMemo, useState } from "react";
import { ArrowRight } from "lucide-react";
import type { CanvasFormat } from "../../components/CardFrame";
import { getTeamLogoUrl } from "../../design/teams";
import { PostGameModule } from "../PostGameModule";
import type { RecentGame, RecentGamesArtifact } from "../../types/artifacts";

interface BruinsPulseProps {
  season: string;
  seasonLabel: string;
  format: CanvasFormat;
  focusGameId?: number | null;
  onSwitchToLeagueGames: () => void;
}

type FilterMode = "ALL" | "HOME" | "AWAY" | "W" | "L" | "OT";

function evalBos(g: RecentGame) {
  const isHome = g.home_team === "BOS";
  const opp = isHome ? g.away_team : g.home_team;
  const bosG = isHome ? g.home_score : g.away_score;
  const oppG = isHome ? g.away_score : g.home_score;
  const bosXg = isHome ? g.home_xg : g.away_xg;
  const oppXg = isHome ? g.away_xg : g.home_xg;
  const bosXg5 = isHome ? g.home_xg_5v5 : g.away_xg_5v5;
  const oppXg5 = isHome ? g.away_xg_5v5 : g.home_xg_5v5;
  const bosSog = isHome ? g.home_sog : g.away_sog;
  const oppSog = isHome ? g.away_sog : g.home_sog;
  const won = bosG > oppG;
  const isOt = g.period_type !== "REG";
  const res: "W" | "OTL" | "L" = won ? "W" : isOt ? "OTL" : "L";
  return { isHome, opp, bosG, oppG, bosXg, oppXg, bosXg5, oppXg5, bosSog, oppSog, res, isOt };
}

export function BruinsPulseModule({
  season, seasonLabel, format, focusGameId, onSwitchToLeagueGames,
}: BruinsPulseProps) {
  const [data, setData] = useState<RecentGamesArtifact | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterMode>("ALL");
  const [oppQuery, setOppQuery] = useState("");
  const [selectedGid, setSelectedGid] = useState<number>(0);

  useEffect(() => {
    let alive = true;
    setErr(null);
    fetch(`/data/bruins_games_${season}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} sur bruins_games_${season}.json`);
        return r.json() as Promise<RecentGamesArtifact>;
      })
      .then((payload) => {
        if (!alive) return;
        setData(payload);
        if (focusGameId && payload.games.some((g) => g.game_id === focusGameId)) {
          setSelectedGid(focusGameId);
        } else {
          setSelectedGid(payload.games[0]?.game_id ?? 0);
        }
      })
      .catch((e) => { if (alive) setErr(String(e)); });
    return () => { alive = false; };
  }, [season, focusGameId]);

  const summary = useMemo(() => {
    const games = data?.games ?? [];
    let w = 0, l = 0, otl = 0, hw = 0, hl = 0, hotl = 0, aw = 0, al = 0, aotl = 0;
    let gf = 0, ga = 0, xgf = 0, xga = 0, xgf5 = 0, xga5 = 0;
    for (const g of games) {
      const m = evalBos(g);
      if (m.res === "W") { w++; if (m.isHome) hw++; else aw++; }
      else if (m.res === "OTL") { otl++; if (m.isHome) hotl++; else aotl++; }
      else { l++; if (m.isHome) hl++; else al++; }
      gf += m.bosG; ga += m.oppG; xgf += m.bosXg; xga += m.oppXg; xgf5 += m.bosXg5; xga5 += m.oppXg5;
    }
    const gp = games.length;
    const pts = w * 2 + otl;
    const ptsPct = gp > 0 ? (pts / (gp * 2)) * 100 : 0;
    const xgfPct = xgf + xga > 0 ? (100 * xgf) / (xgf + xga) : 50;
    const xgf5Pct = xgf5 + xga5 > 0 ? (100 * xgf5) / (xgf5 + xga5) : 50;
    const l10 = games.slice(0, 10).map((g) => evalBos(g).res);
    const l10W = l10.filter((r) => r === "W").length;
    const l10L = l10.filter((r) => r === "L").length;
    const l10O = l10.filter((r) => r === "OTL").length;
    return { gp, w, l, otl, pts, ptsPct, hw, hl, hotl, aw, al, aotl, gf, ga, xgf, xga, xgfPct, xgf5Pct, l10, l10W, l10L, l10O };
  }, [data]);

  const filtered = useMemo(() => {
    const games = data?.games ?? [];
    const q = oppQuery.trim().toUpperCase();
    return games.filter((g) => {
      const m = evalBos(g);
      if (filter === "HOME" && !m.isHome) return false;
      if (filter === "AWAY" && m.isHome) return false;
      if (filter === "W" && m.res !== "W") return false;
      if (filter === "L" && m.res === "W") return false;
      if (filter === "OT" && !m.isOt) return false;
      if (q && !m.opp.includes(q) && !g.game_date.includes(q)) return false;
      return true;
    });
  }, [data, filter, oppQuery]);

  const activeGame = useMemo(() => {
    const games = data?.games ?? [];
    return games.find((g) => g.game_id === selectedGid) ?? filtered[0] ?? games[0] ?? null;
  }, [data, selectedGid, filtered]);

  const singleArtifact = useMemo<RecentGamesArtifact | null>(() => {
    if (!data || !activeGame) return null;
    return { season: data.season, updated_utc: data.updated_utc, games: [activeGame] };
  }, [data, activeGame]);

  if (err) return <div style={{ color: "#f87171", fontFamily: "var(--font-mono)", fontSize: 13 }}>Erreur Pulse BOS : {err}</div>;
  if (!data) return <div style={{ color: "#94a3b8", fontFamily: "var(--font-mono)", fontSize: 13 }}>Chargement des matchs Boston Bruins ({seasonLabel})...</div>;

  return (
    <div className="bp-shell">
      {/* Bandeau KPI Saison BOS */}
      <div className="bp-kpi-grid">
        <div className="bp-kpi">
          <span className="bp-kpi-lbl">FICHE BOS · {seasonLabel}</span>
          <strong className="bp-kpi-val gold">{summary.w}-{summary.l}-{summary.otl}</strong>
          <span className="bp-kpi-sub">{summary.pts} pts ({summary.ptsPct.toFixed(1)}%) · {summary.gp} MJ</span>
        </div>
        <div className="bp-kpi">
          <span className="bp-kpi-lbl">10 DERNIERS MATCHS</span>
          <strong className="bp-kpi-val">{summary.l10W}-{summary.l10L}-{summary.l10O}</strong>
          <div className="bp-dots">
            {summary.l10.map((r, i) => <span key={i} className={`bp-dot ${r.toLowerCase()}`} title={r} />)}
          </div>
        </div>
        <div className="bp-kpi">
          <span className="bp-kpi-lbl">DOMICILE / EXTÉRIEUR</span>
          <strong className="bp-kpi-val">{summary.hw}-{summary.hl}-{summary.hotl} <span style={{ color: "#64748b" }}>/</span> {summary.aw}-{summary.al}-{summary.aotl}</strong>
          <span className="bp-kpi-sub">TD Garden vs Route</span>
        </div>
        <div className="bp-kpi">
          <span className="bp-kpi-lbl">BUTS POUR / CONTRE</span>
          <strong className="bp-kpi-val">{summary.gf} — {summary.ga}</strong>
          <span className="bp-kpi-sub">Différentiel {summary.gf - summary.ga >= 0 ? "+" : ""}{summary.gf - summary.ga}</span>
        </div>
        <div className="bp-kpi">
          <span className="bp-kpi-lbl">PART xG (ALL-SIT / 5v5)</span>
          <strong className="bp-kpi-val" style={{ color: summary.xgfPct >= 50 ? "#34d399" : "#f87171" }}>
            {summary.xgfPct.toFixed(1)}% <span style={{ color: "#94a3b8", fontSize: 16 }}>/ {summary.xgf5Pct.toFixed(1)}%</span>
          </strong>
          <span className="bp-kpi-sub">{summary.xgf.toFixed(1)} xGF vs {summary.xga.toFixed(1)} xGA</span>
        </div>
      </div>

      {/* Barre filtres + bascule NHL League */}
      <div className="bp-toolbar">
        <div className="bp-chips">
          {([
            ["ALL", `Tous (${data.games.length})`],
            ["HOME", "Domicile"],
            ["AWAY", "Extérieur"],
            ["W", "Victoires"],
            ["L", "Défaites"],
            ["OT", "OT / SO"],
          ] as [FilterMode, string][]).map(([k, lbl]) => (
            <button key={k} className={`bp-chip ${filter === k ? "active" : ""}`} onClick={() => setFilter(k)}>{lbl}</button>
          ))}
        </div>
        <div className="bp-toolbar-r">
          <input
            className="bp-search"
            type="text"
            placeholder="Filtrer adversaire (ex: TOR, FLA)..."
            value={oppQuery}
            onChange={(e) => setOppQuery(e.target.value)}
          />
          <button type="button" className="v4-bridge-trade-btn" onClick={onSwitchToLeagueGames} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            Tous les matchs LNH <ArrowRight size={13} />
          </button>
        </div>
      </div>

      {/* Journal complet cliquable des matchs BOS */}
      <div className="bp-log-card">
        <div className="bp-log-head">
          <span>JOURNAL DES MATCHS BOSTON BRUINS · {seasonLabel} ({filtered.length} affichés)</span>
          <span>Clique sur une ligne pour ouvrir sa Shot Map xG &amp; son Game Flow</span>
        </div>
        <div className="bp-log-scroll">
          <table className="bp-table">
            <thead>
              <tr>
                <th>#</th><th>Date</th><th>Match</th><th>Résultat</th><th>xG (BOS — OPP)</th><th>xG%</th><th>5v5 xG</th><th>Tirs (SOG)</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((g) => {
                const m = evalBos(g);
                const gameNum = data.games.length - data.games.indexOf(g);
                const xgp = m.bosXg + m.oppXg > 0 ? (100 * m.bosXg) / (m.bosXg + m.oppXg) : 50;
                const active = activeGame?.game_id === g.game_id;
                return (
                  <tr key={g.game_id} className={active ? "active" : ""} onClick={() => setSelectedGid(g.game_id)}>
                    <td className="mono muted">G{String(gameNum).padStart(2, "0")}</td>
                    <td className="mono">{g.game_date}</td>
                    <td>
                      <span className="bp-matchup">
                        <span className="bp-venue">{m.isHome ? "vs" : "@"}</span>
                        <img src={getTeamLogoUrl(m.opp)} alt={m.opp} className="bp-opp-logo" />
                        <strong>{m.opp}</strong>
                      </span>
                    </td>
                    <td>
                      <span className={`bp-res ${m.res.toLowerCase()}`}>
                        {m.res} {m.bosG}–{m.oppG}{m.isOt ? ` (${g.period_type})` : ""}
                      </span>
                    </td>
                    <td className="mono">{m.bosXg.toFixed(2)} — {m.oppXg.toFixed(2)}</td>
                    <td className="mono" style={{ color: xgp >= 50 ? "#34d399" : "#f87171", fontWeight: 700 }}>{xgp.toFixed(1)}%</td>
                    <td className="mono muted">{m.bosXg5.toFixed(2)} — {m.oppXg5.toFixed(2)}</td>
                    <td className="mono">{m.bosSog} — {m.oppSog}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Rapport detaille Shot Map + Game Flow du match BOS selectionne */}
      {singleArtifact && <PostGameModule data={singleArtifact} format={format} hideSelector />}
    </div>
  );
}
