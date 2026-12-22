import { useEffect, useMemo, useRef, useState } from "react";
import { Search } from "lucide-react";
import type { PlayerCardV2 } from "../modules/war_v2/types";

export type WorkspaceId = "bruins" | "league";

export interface NavShortcut {
  id: string;
  workspace: WorkspaceId;
  viewId: string;
  code: string;
  label: string;
  hint: string;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  players: PlayerCardV2[];
  shortcuts: NavShortcut[];
  onNavigate: (workspace: WorkspaceId, viewId: string) => void;
  onOpenPlayer: (nhlId: number) => void;
  onSendToTrade: (nhlId: number) => void;
}

type PaletteItem = { kind: "nav"; shortcut: NavShortcut } | { kind: "player"; player: PlayerCardV2 };

export function CommandPalette({
  open, onClose, players, shortcuts, onNavigate, onOpenPlayer, onSendToTrade,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIdx(0);
      setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  const items = useMemo<PaletteItem[]>(() => {
    const q = query.trim().toLowerCase();
    const navHits: PaletteItem[] = shortcuts
      .filter((s) => !q || `${s.label} ${s.hint} ${s.workspace}`.toLowerCase().includes(q))
      .map((shortcut) => ({ kind: "nav", shortcut }));

    if (!q) {
      const topBos: PaletteItem[] = players
        .filter((p) => p.identity.team_code === "BOS")
        .sort((a, b) => b.overview.index_ovr - a.overview.index_ovr)
        .slice(0, 5)
        .map((player) => ({ kind: "player", player }));
      return [...navHits, ...topBos];
    }

    const playerHits: PaletteItem[] = players
      .filter((p) =>
        `${p.identity.first_name} ${p.identity.last_name} ${p.identity.team_code} ${p.identity.archetype} ${p.identity.effective_pos}`
          .toLowerCase()
          .includes(q)
      )
      .sort((a, b) => b.overview.index_ovr - a.overview.index_ovr)
      .slice(0, 12)
      .map((player) => ({ kind: "player", player }));

    return [...playerHits, ...navHits];
  }, [query, players, shortcuts]);

  useEffect(() => { setActiveIdx(0); }, [query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); setActiveIdx((i) => (items.length ? (i + 1) % items.length : 0)); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setActiveIdx((i) => (items.length ? (i - 1 + items.length) % items.length : 0)); }
      else if (e.key === "Enter" && items[activeIdx]) {
        e.preventDefault();
        const hit = items[activeIdx];
        if (hit.kind === "nav") onNavigate(hit.shortcut.workspace, hit.shortcut.viewId);
        else onOpenPlayer(hit.player.identity.nhl_id);
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, items, activeIdx, onClose, onNavigate, onOpenPlayer]);

  if (!open) return null;

  return (
    <div className="v4-cmd-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label="Recherche globale">
      <div className="v4-cmd-modal" onClick={(e) => e.stopPropagation()}>
        <div className="v4-cmd-input-row">
          <Search size={16} color="#ffb81c" />
          <input
            ref={inputRef}
            className="v4-cmd-input"
            type="text"
            placeholder="Chercher un joueur (BOS ou LNH), une équipe ou un module..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <kbd className="v4-kbd">ESC</kbd>
        </div>
        <div className="v4-cmd-list">
          {items.length === 0 ? (
            <div className="v4-cmd-empty">Aucun résultat pour &laquo; {query} &raquo;.</div>
          ) : (
            items.map((item, idx) => {
              const active = idx === activeIdx;
              if (item.kind === "nav") {
                const s = item.shortcut;
                return (
                  <div
                    key={`nav-${s.id}`}
                    className={`v4-cmd-row ${active ? "active" : ""}`}
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => { onNavigate(s.workspace, s.viewId); onClose(); }}
                  >
                    <span className={`v4-cmd-ws ${s.workspace}`}>{s.workspace === "bruins" ? "BRUINS HQ" : "NHL LEAGUE"}</span>
                    <div className="v4-cmd-main">
                      <strong>{s.code} · {s.label}</strong>
                      <span>{s.hint}</span>
                    </div>
                  </div>
                );
              }
              const p = item.player;
              const isBos = p.identity.team_code === "BOS";
              return (
                <div
                  key={`pl-${p.identity.nhl_id}`}
                  className={`v4-cmd-row ${active ? "active" : ""}`}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onClick={() => { onOpenPlayer(p.identity.nhl_id); onClose(); }}
                >
                  <img src={p.identity.headshot_url} alt={p.identity.last_name} className="v4-cmd-avatar" />
                  <div className="v4-cmd-main">
                    <strong>
                      {p.identity.first_name} {p.identity.last_name}{" "}
                      <span className={`v4-cmd-team ${isBos ? "bos" : ""}`}>{p.identity.team_code}</span>{" "}
                      <span style={{ fontSize: 10, color: "#94a3b8" }}>{p.identity.effective_pos}</span>
                    </strong>
                    <span>OVR {p.overview.index_ovr} · Cap ${p.overview.valuation_3y.cap_hit_m.toFixed(2)}M · {p.identity.archetype}</span>
                  </div>
                  <button
                    className="v4-cmd-trade-btn"
                    onClick={(e) => { e.stopPropagation(); onSendToTrade(p.identity.nhl_id); onClose(); }}
                  >
                    {isBos ? "Trade OUT" : "+ Trade BOS"}
                  </button>
                </div>
              );
            })
          )}
        </div>
        <div className="v4-cmd-foot">
          <span><kbd className="v4-kbd">↑↓</kbd> Naviguer</span>
          <span><kbd className="v4-kbd">↵</kbd> Ouvrir</span>
          <span><kbd className="v4-kbd">Ctrl+K</kbd> Palette globale</span>
        </div>
      </div>
    </div>
  );
}
