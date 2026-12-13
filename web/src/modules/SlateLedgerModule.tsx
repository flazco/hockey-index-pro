import { useState } from "react";
import { CardFrame, type CanvasFormat } from "../components/CardFrame";
import { getTeamColor, getTeamLogoUrl } from "../design/teams";
import type { CalibrationSnapshot, SlateArtifact } from "../types/artifacts";

type SlateView = "slate" | "ledger";

interface SlateLedgerProps {
  slate: SlateArtifact;
  calibration: CalibrationSnapshot;
  format: CanvasFormat;
}

export function SlateLedgerModule({ slate, calibration, format }: SlateLedgerProps) {
  const [view, setView] = useState<SlateView>("slate");
  const isCompact = format === "4x5";
  const games = isCompact ? slate.games.slice(0, 6) : slate.games;
  const slateDate = slate.games[0]?.game_date ?? "NEXT SLATE";
  const topGame = slate.games[0];

  const controls = (
    <>
      <span className="ctrl-label">Broadcast Card</span>
      <div className="ctrl-pills">
        <button className={`ctrl-btn ${view === "slate" ? "active" : ""}`} onClick={() => setView("slate")}>
          Tonight&apos;s Slate ({slate.games.length})
        </button>
        <button className={`ctrl-btn ${view === "ledger" ? "active" : ""}`} onClick={() => setView("ledger")}>
          Model Calibration Ledger
        </button>
      </div>
    </>
  );

  if (view === "ledger") {
    const bss = calibration.brier_skill_score ?? 0;
    const bssPct = Math.max(0, Math.min(100, bss * 1000));
    return (
      <CardFrame
        kicker="OUT-OF-SAMPLE SCIENTIFIC AUDIT · STRICT WALK-FORWARD"
        title="Model Calibration Ledger"
        subtitle="Zero-leakage chronological evaluation — every NHL game predicted strictly from prior games of the 2026–27 season."
        format={format}
        updatedUtc={calibration.updated_utc}
        accentColor="#1d4ed8"
        controls={controls}
        meta={[
          { label: "Graded Games", value: `${calibration.graded_games} OOS` },
          { label: "Pre-Game Acc", value: `${calibration.accuracy_pct?.toFixed(1) ?? "—"}%` },
          { label: "Brier Skill", value: `+${bss.toFixed(4)}` },
          { label: "xG v2 OOF AUC", value: calibration.xg_oof_auc.toFixed(4) },
        ]}
      >
        <div className="kpi-grid-4">
          <div className="kpi-box">
            <div className="kpi-box-label">Walk-Forward Accuracy</div>
            <div className="kpi-box-val" style={{ color: "var(--accent-green)" }}>
              {calibration.accuracy_pct?.toFixed(2) ?? "—"}%
            </div>
            <div className="kpi-box-sub">{calibration.graded_games} chronological NHL games</div>
          </div>
          <div className="kpi-box">
            <div className="kpi-box-label">Brier Score</div>
            <div className="kpi-box-val">{calibration.brier_score?.toFixed(4) ?? "—"}</div>
            <div className="kpi-box-sub">Reference coin flip: 0.2500</div>
          </div>
          <div className="kpi-box">
            <div className="kpi-box-label">Pre-Game Log-Loss</div>
            <div className="kpi-box-val">{calibration.log_loss?.toFixed(4) ?? "—"}</div>
            <div className="kpi-box-sub">Reference coin flip: 0.6931</div>
          </div>
          <div className="kpi-box">
            <div className="kpi-box-label">xG v2 GroupKFold AUC</div>
            <div className="kpi-box-val" style={{ color: "var(--accent-blue)" }}>
              {calibration.xg_oof_auc.toFixed(4)}
            </div>
            <div className="kpi-box-sub">Shot Brier: {calibration.xg_oof_brier.toFixed(4)}</div>
          </div>
        </div>

        <div className="kpi-box" style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <span className="kpi-box-label">Brier Skill Score vs Baseline (Higher = Stronger Edge)</span>
            <span className="num" style={{ fontSize: 15, fontWeight: 700, color: "var(--accent-green)" }}>
              +{(bss * 100).toFixed(2)}% SKILL
            </span>
          </div>
          <div style={{ height: 10, borderRadius: 5, background: "#e2e8f0", overflow: "hidden" }}>
            <div
              style={{
                width: `${bssPct}%`,
                height: "100%",
                background: "linear-gradient(90deg, #1d4ed8, #059669)",
                borderRadius: 5,
              }}
            />
          </div>
          <div style={{ fontSize: 11.5, color: "var(--ink-soft)", lineHeight: 1.5 }}>
            Pipeline verified via 20 automated pytest contract checks: Multi-state LightGBM xG v2 (5v5 / Special Teams / Empty Net) +
            Flurry adjustment + 5v5 Sparse Ridge RAPM (per-metric GroupKFold CV) + 10,000 Monte Carlo trajectories.
          </div>
        </div>
      </CardFrame>
    );
  }

  return (
    <CardFrame
      kicker={`NHL PLAYOFF LEVERAGE SLATE · ${slateDate} · SORTED BY IMPACT`}
      title="Tonight's Win Odds & Leverage"
      subtitle="Exact playoff probability swing P(PO | Win) − P(PO | Loss) extracted directly from 10,000 Monte Carlo trajectories."
      format={format}
      updatedUtc={slate.updated_utc}
      accentColor="#dc2626"
      controls={controls}
      meta={[
        { label: "Slate Size", value: `${slate.games.length} GAMES` },
        {
          label: "Top Leverage",
          value: topGame ? `${topGame.away_team}@${topGame.home_team} (${topGame.leverage_swing_pct.toFixed(1)}%)` : "—",
        },
        { label: "Audit Accuracy", value: `${calibration.accuracy_pct?.toFixed(1) ?? "—"}%` },
        { label: "Model Brier", value: calibration.brier_score?.toFixed(4) ?? "—" },
      ]}
    >
      <div className="slate-grid">
        {games.map((g) => {
          const isHigh = g.leverage_swing_pct >= 12.0;
          const aCol = getTeamColor(g.away_team);
          const hCol = getTeamColor(g.home_team);
          return (
            <div className={`slate-card ${isHigh ? "high" : ""}`} key={g.game_id}>
              <div className="slate-top">
                <span style={{ color: "var(--ink-faint)" }}>
                  {g.away_b2b ? `${g.away_team} B2B` : g.home_b2b ? `${g.home_team} B2B` : "RESTED MATCHUP"}
                </span>
                <span className={`swing-pill ${isHigh ? "high" : ""}`}>
                  PO SWING {g.leverage_swing_pct.toFixed(1)}%
                </span>
              </div>

              <div className="slate-teams">
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <img className="team-logo" src={getTeamLogoUrl(g.away_team)} alt={g.away_team} />
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                      <span style={{ fontWeight: 700, fontSize: 14 }}>{g.away_team}</span>
                      {g.away_b2b && <span className="b2b-pill">B2B</span>}
                    </div>
                    <div className="num" style={{ fontSize: 16, fontWeight: 700, color: aCol }}>
                      {g.away_win_prob.toFixed(1)}%
                    </div>
                  </div>
                </div>

                <span className="num" style={{ fontSize: 11, color: "var(--ink-faint)", textAlign: "center" }}>
                  @
                </span>

                <div style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 8, textAlign: "right" }}>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 5 }}>
                      {g.home_b2b && <span className="b2b-pill">B2B</span>}
                      <span style={{ fontWeight: 700, fontSize: 14 }}>{g.home_team}</span>
                    </div>
                    <div className="num" style={{ fontSize: 16, fontWeight: 700, color: hCol }}>
                      {g.home_win_prob.toFixed(1)}%
                    </div>
                  </div>
                  <img className="team-logo" src={getTeamLogoUrl(g.home_team)} alt={g.home_team} />
                </div>
              </div>

              <div className="series-bar" style={{ marginTop: 0 }}>
                <div style={{ width: `${g.away_win_prob}%`, background: aCol }} />
                <div style={{ width: `${g.home_win_prob}%`, background: hCol, opacity: 0.72 }} />
              </div>

              <div
                className="num"
                style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--ink-soft)" }}
              >
                <span>
                  {g.away_team} PO: {g.away_po_pct.toFixed(0)}% → {g.away_po_if_w.toFixed(0)}%
                </span>
                <span>
                  {g.home_team} PO: {g.home_po_pct.toFixed(0)}% → {g.home_po_if_w.toFixed(0)}%
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </CardFrame>
  );
}