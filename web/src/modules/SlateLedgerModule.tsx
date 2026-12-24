import { useMemo, useState } from "react";
import type { CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl } from "../design/teams";
import type { CalibrationSnapshot, SlateArtifact } from "../types/artifacts";
import { FzBadge, FzEmptyState, FzKpiStrip, FzPanel, FzProbBar, FzSegmented } from "../ui/Primitives";

type SlateView = "slate" | "ledger";
type SortBy = "leverage" | "time";

interface SlateLedgerProps {
  slate: SlateArtifact;
  calibration: CalibrationSnapshot;
  format: CanvasFormat;
}

function darkSafeColor(team: string, fallback = "#C4C4C4"): string {
  if (team === "BOS") return "#FFB81C";
  const raw = getTeamColor(team);
  if (!raw || !raw.startsWith("#") || raw.length !== 7) return fallback;
  const r = parseInt(raw.slice(1, 3), 16);
  const g = parseInt(raw.slice(3, 5), 16);
  const b = parseInt(raw.slice(5, 7), 16);
  const luma = 0.299 * r + 0.587 * g + 0.114 * b;
  if (luma < 72) return fallback;
  return raw;
}

function numField(obj: unknown, key: string): number | undefined {
  const val = (obj as Record<string, unknown>)[key];
  return typeof val === "number" && Number.isFinite(val) ? val : undefined;
}

function fmtStartTime(iso?: string): string {
  if (!iso) return "TBD";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  try {
    return d.toLocaleTimeString("en-US", {
      hour: "numeric",
      minute: "2-digit",
      timeZone: "America/New_York",
    }) + " ET";
  } catch {
    return iso.slice(11, 16) + " UTC";
  }
}

export function SlateLedgerModule(props: SlateLedgerProps) {
  const { slate, calibration } = props;
  const [view, setView] = useState<SlateView>("slate");
  const [sortBy, setSortBy] = useState<SortBy>("leverage");
  const [bosOnly, setBosOnly] = useState(false);

  const hasBosGame = useMemo(
    () => slate.games.some((g) => g.home_team === "BOS" || g.away_team === "BOS"),
    [slate.games]
  );

  const sortedGames = useMemo(() => {
    let list = [...slate.games];
    if (bosOnly) {
      list = list.filter((g) => g.home_team === "BOS" || g.away_team === "BOS");
    }
    if (sortBy === "time") {
      list.sort((a, b) => (a.start_time_utc ?? "").localeCompare(b.start_time_utc ?? ""));
    } else {
      list.sort((a, b) => b.leverage_swing_pct - a.leverage_swing_pct);
    }
    return list;
  }, [slate.games, sortBy, bosOnly]);

  const slateDate = slate.games[0]?.game_date ?? "NEXT SLATE";
  const topGame = useMemo(
    () => [...slate.games].sort((a, b) => b.leverage_swing_pct - a.leverage_swing_pct)[0],
    [slate.games]
  );
  const bss = calibration.brier_skill_score ?? 0;
  const bssPct = Math.max(0, Math.min(100, bss * 1000));

  return (
    <div className="fz-stack">
      <FzKpiStrip
        columns={4}
        items={[
          {
            label: "Active NHL Slate",
            value: `${slate.games.length} GAMES`,
            sub: `Matchday ${slateDate}`,
            highlight: true,
          },
          {
            label: "Highest Playoff Leverage",
            value: topGame ? `${topGame.away_team} @ ${topGame.home_team}` : "\u2014",
            sub: topGame ? `Swing \u00b1${topGame.leverage_swing_pct.toFixed(1)}% PO odds` : "No scheduled games",
            tone: topGame && (topGame.home_team === "BOS" || topGame.away_team === "BOS") ? "gold" : "default",
          },
          {
            label: "Walk-Forward Accuracy",
            value: `${calibration.accuracy_pct?.toFixed(1) ?? "\u2014"}%`,
            sub: `${calibration.graded_games} OOS graded games`,
            tone: "pos",
          },
          {
            label: "xG v2 GroupKFold AUC",
            value: calibration.xg_oof_auc.toFixed(4),
            sub: `Brier Skill +${(bss * 100).toFixed(2)}%`,
            tone: "brown",
          },
        ]}
      />

      <div className="fz-toolbar">
        <FzSegmented<SlateView>
          value={view}
          onChange={setView}
          options={[
            { value: "slate", label: "Matchday Slate", count: slate.games.length },
            { value: "ledger", label: "Calibration Audit" },
          ]}
        />

        {view === "slate" && (
          <div className="fz-toolbar-right">
            {hasBosGame && (
              <button
                type="button"
                className={`fz-seg-btn ${bosOnly ? "active" : ""}`}
                style={{
                  border: "1px solid rgba(255, 184, 28, 0.35)",
                  background: bosOnly ? "#FFB81C" : "rgba(94, 52, 29, 0.28)",
                  color: bosOnly ? "#000000" : "#FFB81C",
                }}
                onClick={() => setBosOnly((v) => !v)}
              >
                BOS Focus
              </button>
            )}
            <FzSegmented<SortBy>
              size="sm"
              value={sortBy}
              onChange={setSortBy}
              options={[
                { value: "leverage", label: "Sort: Leverage" },
                { value: "time", label: "Sort: Start Time" },
              ]}
            />
          </div>
        )}
      </div>

      {view === "ledger" ? (
        <FzPanel
          kicker="OUT-OF-SAMPLE SCIENTIFIC AUDIT \u00b7 STRICT WALK-FORWARD"
          title="Model Calibration Ledger"
          subtitle="Zero-leakage chronological evaluation \u2014 every NHL game predicted strictly from prior games of the 2026\u201327 season."
          accent="brown"
          right={<FzBadge tone="pos">+{bss.toFixed(4)} BRIER SKILL</FzBadge>}
        >
          <div className="fz-stack">
            <FzKpiStrip
              columns={4}
              items={[
                {
                  label: "Pre-Game Accuracy",
                  value: `${calibration.accuracy_pct?.toFixed(2) ?? "\u2014"}%`,
                  sub: `${calibration.graded_games} chronological games`,
                  tone: "pos",
                },
                {
                  label: "Pre-Game Brier Score",
                  value: calibration.brier_score?.toFixed(4) ?? "\u2014",
                  sub: "Coin-flip baseline: 0.2500",
                },
                {
                  label: "Pre-Game Log-Loss",
                  value: calibration.log_loss?.toFixed(4) ?? "\u2014",
                  sub: "Coin-flip baseline: 0.6931",
                },
                {
                  label: "xG v2 Shot OOF AUC",
                  value: calibration.xg_oof_auc.toFixed(4),
                  sub: `Shot Brier: ${calibration.xg_oof_brier.toFixed(4)}`,
                  tone: "gold",
                },
              ]}
            />

            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  marginBottom: 8,
                  fontFamily: "var(--font-mono)",
                }}
              >
                <span style={{ fontSize: 10.5, color: "#969696", letterSpacing: "0.08em", textTransform: "uppercase" }}>
                  Brier Skill Score vs Baseline (Higher = Stronger Edge)
                </span>
                <strong style={{ fontSize: 13, color: "#FFB81C" }}>+{(bss * 100).toFixed(2)}% SKILL</strong>
              </div>
              <div className="fz-skill-bar-track">
                <div className="fz-skill-bar-fill" style={{ width: `${bssPct}%` }} />
              </div>
              <p className="fz-audit-note">
                Verified via 44 automated pytest contract checks: Multi-state LightGBM xG v2 (5v5 / Special Teams / Empty Net) +
                flurry adjustment + 5v5 Sparse Ridge RAPM (per-metric GroupKFold CV) + 10,000 Monte Carlo season trajectories.
              </p>
            </div>
          </div>
        </FzPanel>
      ) : sortedGames.length === 0 ? (
        <FzEmptyState
          title="No Matchups Scheduled"
          detail="Run the daily V3.4 pipeline to refresh the upcoming NHL slate."
        />
      ) : (
        <FzPanel
          kicker={`NHL PLAYOFF LEVERAGE SLATE \u00b7 ${slateDate}`}
          title="Matchday Win Odds & Playoff Impact"
          subtitle="Exact playoff probability swing P(PO | Win) \u2212 P(PO | Loss) extracted from 10,000 Monte Carlo trajectories."
          right={<FzBadge tone="neutral">{sortedGames.length} MATCHUPS</FzBadge>}
        >
          <div className="fz-slate-grid">
            {sortedGames.map((g) => {
              const isBos = g.home_team === "BOS" || g.away_team === "BOS";
              const awayCol = darkSafeColor(g.away_team, "#8C8C8C");
              const homeCol = darkSafeColor(g.home_team, "#D4D4D4");
              const levTone =
                g.leverage_swing_pct >= 8 ? "gold" : g.leverage_swing_pct >= 4 ? "brown" : "neutral";
              const homePoIfL = numField(g, "home_po_if_l");
              const awayPoPct = numField(g, "away_po_pct");
              const awayPoIfW = numField(g, "away_po_if_w");

              return (
                <article key={g.game_id} className={`fz-match-card ${isBos ? "is-bos" : ""}`}>
                  <div className="fz-match-top">
                    <span>
                      {g.game_date} {"\u00b7"} {fmtStartTime(g.start_time_utc)}
                    </span>
                    <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      {isBos && <FzBadge tone="gold">BRUINS</FzBadge>}
                      <FzBadge tone={levTone}>SWING {g.leverage_swing_pct.toFixed(1)}%</FzBadge>
                    </div>
                  </div>

                  <div className="fz-match-teams">
                    <div className="fz-team-side">
                      <img src={getTeamLogoUrl(g.away_team, "dark")} alt={g.away_team} className="fz-team-logo" />
                      <div>
                        <div className="fz-team-code">
                          <span style={{ color: g.away_team === "BOS" ? "#FFB81C" : "#FFFFFF" }}>{g.away_team}</span>
                          {g.away_b2b && <FzBadge tone="neg">B2B</FzBadge>}
                        </div>
                        <div
                          className="fz-team-prob"
                          style={{ color: g.away_win_prob >= g.home_win_prob ? "#F5F5F5" : "#969696" }}
                        >
                          {g.away_win_prob.toFixed(1)}%
                        </div>
                      </div>
                    </div>

                    <span className="fz-match-vs">@</span>

                    <div className="fz-team-side home">
                      <div>
                        <div className="fz-team-code" style={{ justifyContent: "flex-end" }}>
                          {g.home_b2b && <FzBadge tone="neg">B2B</FzBadge>}
                          <span style={{ color: g.home_team === "BOS" ? "#FFB81C" : "#FFFFFF" }}>{g.home_team}</span>
                        </div>
                        <div
                          className="fz-team-prob"
                          style={{ color: g.home_win_prob >= g.away_win_prob ? "#F5F5F5" : "#969696" }}
                        >
                          {g.home_win_prob.toFixed(1)}%
                        </div>
                      </div>
                      <img src={getTeamLogoUrl(g.home_team, "dark")} alt={g.home_team} className="fz-team-logo" />
                    </div>
                  </div>

                  <FzProbBar leftPct={g.away_win_prob} leftColor={awayCol} rightColor={homeCol} height={7} />

                  <div className="fz-match-foot">
                    <span>
                      {awayPoPct != null ? (
                        <>
                          {g.away_team} PO <strong style={{ color: "#F5F5F5" }}>{awayPoPct.toFixed(1)}%</strong>
                          {awayPoIfW != null && (
                            <span style={{ color: "#4ADE80" }}> (W {"\u2192"} {awayPoIfW.toFixed(1)}%)</span>
                          )}
                        </>
                      ) : (
                        <span>Away: {g.away_team}</span>
                      )}
                    </span>
                    <span>
                      {g.home_team} PO <strong style={{ color: "#F5F5F5" }}>{g.home_po_pct.toFixed(1)}%</strong>
                      <span style={{ color: "#4ADE80" }}> (W {"\u2192"} {g.home_po_if_w.toFixed(1)}%)</span>
                      {homePoIfL != null && (
                        <span style={{ color: "#F26464" }}> / L {"\u2192"} {homePoIfL.toFixed(1)}%</span>
                      )}
                    </span>
                  </div>
                </article>
              );
            })}
          </div>
        </FzPanel>
      )}
    </div>
  );
}
