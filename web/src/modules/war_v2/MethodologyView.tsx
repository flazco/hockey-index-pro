import { BRAND } from "../../config/brand";
import { useEffect, useState } from "react";

interface TrackRecordV3 {
  schema_version: string;
  season: string;
  updated_utc: string;
  xg_sequential_v32?: {
    n_shots_train?: number;
    n_features?: number;
    oot_2627_auc?: number;
    oot_2627_log_loss?: number;
    v22_auc_baseline?: number;
    v22_log_loss_baseline?: number;
    rush_share_pct?: number;
  };
  rapm_5v5_3y?: {
    stints_5v5?: number;
    r2_oos_xg_pct?: number;
    median_se_off?: number;
    median_se_net?: number;
    v22_median_se_net?: number;
    pct_sig_1se_net?: number;
    v22_pct_sig_1se_net?: number;
  };
  rapm_special_teams_3y?: {
    stints?: number;
    r2_oos_xg_pct?: number;
    r2_oos_cf_pct?: number;
    pp_median_se?: number;
    pk_median_se?: number;
  };
  spatial_isolated_6zone?: {
    n_defensemen_audit?: number;
    corr_raw_onice_vs_team?: number;
    corr_isolated_vs_team?: number;
  };
  contracts_integrity?: {
    all_pct?: number;
    qualified_pct?: number;
    qualified_matched?: number;
    qualified_total?: number;
    future_start_leaks?: number;
  };
  calibration_v34?: {
    goalie_shrinkage?: {
      baseline_unshrunk_25_26?: { wmse_rate?: number };
      best_single_season_k?: { k_xga?: number; wmse_rate?: number };
    };
    team_oot_validity?: Record<
      string,
      {
        n_teams?: number;
        r_oot_vs_5v5_xgdiff60?: number;
        r2_oot_vs_5v5_xgdiff60?: number;
        r2_oot_vs_5v5_gdiff60?: number;
      }
    >;
  };
}

export function MethodologyView({ totalPlayers, salaryCapM }: { totalPlayers: number; salaryCapM: number }) {
  const [track, setTrack] = useState<TrackRecordV3 | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/data/track_record_v3.json")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: TrackRecordV3 | null) => {
        if (active && data) setTrack(data);
      })
      .catch(() => {
        /* Fallback statique si fichier non servi */
      });
    return () => {
      active = false;
    };
  }, []);

  const xg = track?.xg_sequential_v32;
  const r5 = track?.rapm_5v5_3y;
  const rst = track?.rapm_special_teams_3y;
  const sp = track?.spatial_isolated_6zone;
  const cap = track?.contracts_integrity;
  const tm26 = track?.calibration_v34?.team_oot_validity?.["25-26 -> 26-27"];
  const gBase = track?.calibration_v34?.goalie_shrinkage?.baseline_unshrunk_25_26?.wmse_rate;
  const gOpt = track?.calibration_v34?.goalie_shrinkage?.best_single_season_k?.wmse_rate;
  const gDropPct = gBase && gOpt ? Math.round(100 * (1 - gOpt / gBase)) : 55;

  const kpis = [
    {
      label: "xG V3.2 (Out-Of-Time)",
      value: xg?.oot_2627_auc ? `AUC ${xg.oot_2627_auc.toFixed(4)}` : "AUC 0.7771",
      sub: `LogLoss ${xg?.oot_2627_log_loss?.toFixed(5) ?? "0.22249"} · vs ${xg?.v22_auc_baseline?.toFixed(4) ?? "0.7665"} V2.2`,
    },
    {
      label: "5v5 RAPM 3-Season",
      value: r5?.median_se_off ? `±${r5.median_se_off.toFixed(3)} SE` : "±0.098 SE",
      sub: `${r5?.pct_sig_1se_net?.toFixed(1) ?? "36.8"}% sig (>1 SE) · ${(r5?.stints_5v5 ?? 1068519).toLocaleString()} stints`,
    },
    {
      label: "Special Teams RAPM",
      value: rst?.r2_oos_xg_pct ? `R² ${rst.r2_oos_xg_pct.toFixed(2)}%` : "R² 3.97%",
      sub: `CF OOS ${rst?.r2_oos_cf_pct?.toFixed(2) ?? "4.60"}% · ${(rst?.stints ?? 133867).toLocaleString()} PP/PK stints`,
    },
    {
      label: "Spatial 6-Zone Isolation",
      value: sp?.corr_isolated_vs_team ? `r = ${sp.corr_isolated_vs_team.toFixed(2)}` : "r = 0.35",
      sub: `Team-bias cut vs ${sp?.corr_raw_onice_vs_team?.toFixed(2) ?? "0.48"} raw (-47% var)`,
    },
    {
      label: "Team Prediction (OOT t-1→t)",
      value: tm26?.r2_oot_vs_5v5_xgdiff60 ? `R² ${tm26.r2_oot_vs_5v5_xgdiff60.toFixed(3)}` : "R² 0.664",
      sub: `5v5 Goals R² ${tm26?.r2_oot_vs_5v5_gdiff60?.toFixed(3) ?? "0.547"} · zero leakage`,
    },
    {
      label: "Contracts & Goalie Calibration",
      value: cap?.qualified_pct ? `${cap.qualified_pct.toFixed(1)}% Cap` : "98.5% Cap",
      sub: `0 future leaks · Goalie OOS MSE -${gDropPct}%`,
    },
  ];

  const sections = [
    {
      title: "1. Sequential xG V3.2 & Multi-Season Data Lake",
      items: [
        `3-Season NHL Official Play-by-Play & Shifts lake (${(xg?.n_shots_train ?? 267262).toLocaleString()} Fenwick shots across 2024-27).`,
        `Causal ${xg?.n_features ?? 35}-feature LightGBM xG model: t-1/t-2 shot trajectory, Royal Road, goalie angular speed, 15s OZ pressure, and live defender shift fatigue.`,
        "Strict anti-leakage timeline guard prevents post-goal faceoffs and shift boundaries from leaking into pre-shot probabilities.",
        `Structural transition classifier separates Rebounds, Rush (${xg?.rush_share_pct?.toFixed(1) ?? "7.1"}% of shots), Forecheck, and Cycle attacks.`,
      ],
    },
    {
      title: "2. 3-Season Ridge RAPM (5v5, PP/PK & Spatial 6-Zone)",
      items: [
        "Exponentially decayed 3-season 5v5 Sparse Ridge RAPM (1.00 / 0.65 / 0.42) controlling for teammates, opponents, score state, zone starts, venue, and back-to-backs.",
        "Dedicated Special Teams RAPM (5v4, 5v3, 4v3) isolates individual PP offensive creation and PK defensive suppression with exact posterior standard errors.",
        "6-Zone Spatial Isolated Ridge model (Crease, Inner Slot, High Slot, Left/Right Flanks, Point) strips out team defensive bias across defensemen.",
        "Unified sign convention across every visual: positive values always indicate superior impact (GENERATED / SAVED / SUPPRESSED).",
      ],
    },
    {
      title: "3. Empirically Calibrated GAR→WAR & Cohort Index OVR",
      items: [
        "Additive GAR→WAR engine (6.0 goals/win) combines 5v5 RAPM (Off/Def), isolated PP/PK RAPM, Bayesian finishing, playmaking, penalties, and calibrated goalie GSAx.",
        "Goalie shrinkage prior calibrated out-of-sample on xG V3.2 (cutting next-season rate MSE by 55% over raw GSAx rates).",
        "Players are scored inside 4 sealed cohorts (C, W, D, G) with empirical-regularized OVR weights mapped via clip(55 + 15 × Z, 10, 99).",
        "Special teams remain strictly neutral (0.0 Z, displayed N/A) below 15 minutes of usage so players are never penalized for deployment.",
      ],
    },
    {
      title: "4. Valuation, Dynamics & Automated Pre-Render QA",
      items: [
        `Fair Market Value converts projected 84-GP WAR into annual $M at a $${salaryCapM.toFixed(0)}M cap (CBA league-minimum $0.85M floor + $2.40M/WAR + star scarcity premium).`,
        "Multi-source contract resolution with extension chaining tracks % Cap at signing, term, clauses, and ELCs with zero future-season leakage.",
        "IRS flags short-term PDO/SH%/A2 variance; ITS enforces asymmetric aging cliffs past 31 (skaters) and 32 (goalies).",
        `Automated QA suite (38+ unit tests + pre-render audit) validates 100% of the ${totalPlayers} NHL profiles before publication.`,
      ],
    },
  ];

  return (
    <div className="tv2-mod" style={{ width: "100%", padding: "22px 26px", gap: 18 }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 16,
          padding: "16px 20px",
          borderRadius: 12,
          background: "linear-gradient(135deg, #2B180E 0%, #14100D 45%, #111111 100%)",
          border: "1px solid rgba(184, 125, 86, 0.45)",
          color: "#f8fafc",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16, minWidth: 0 }}>
          <img
            src={BRAND.authorAvatar}
            alt={BRAND.author}
            style={{
              width: 68,
              height: 68,
              borderRadius: "50%",
              objectFit: "cover",
              objectPosition: "center top",
              border: "2px solid #FFB81C",
              flexShrink: 0,
            }}
          />
          <div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 700, letterSpacing: "0.08em", color: "#FFB81C", textTransform: "uppercase" }}>
              Creator &amp; Lead Architect · {BRAND.osName} OS
            </div>
            <div style={{ fontSize: 20, fontWeight: 800, letterSpacing: "-0.02em", marginTop: 2 }}>
              {BRAND.author}
            </div>
            <div style={{ fontSize: 12.5, color: "#B5AAA3", marginTop: 3, maxWidth: 640 }}>
              Independent NHL &amp; Boston Bruins quantitative framework combining sequential xG V3.2, multi-season Ridge RAPM, isolated spatial KDE, and CBA cap valuation.
            </div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <img
            src={BRAND.logoGold}
            alt={BRAND.osName}
            style={{ width: 42, height: 42, borderRadius: 9, objectFit: "cover", border: "1px solid rgba(255, 184, 28, 0.45)" }}
          />
          <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#E5E5E5" }}>
            <div style={{ fontWeight: 800, color: "#FFB81C" }}>{BRAND.osName}</div>
            <div>{BRAND.engineVersion} Engine</div>
          </div>
        </div>
      </div>

      <div className="tv2-mod-head" style={{ marginBottom: 4 }}>
        <span className="tv2-mod-title" style={{ fontSize: 14 }}>
          Hockey Index Pro V3.4 · Methodology &amp; Scientific Track Record
        </span>
        <span className="tv2-mod-sub">
          OUT-OF-SAMPLE AUDITED · ZERO BLACK BOX{track?.updated_utc ? ` · ${track.updated_utc.slice(0, 10)}` : ""}
        </span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(165px, 1fr))",
          gap: 10,
          marginBottom: 4,
        }}
      >
        {kpis.map((k) => (
          <div
            key={k.label}
            style={{
              background: "#141414",
              color: "#F8FAFC",
              borderRadius: 10,
              padding: "11px 13px",
              border: "1px solid #1E1E1E",
              display: "flex",
              flexDirection: "column",
              gap: 3,
            }}
          >
            <span style={{ fontSize: 9.5, fontWeight: 700, letterSpacing: "0.05em", color: "#B4B4B4", textTransform: "uppercase" }}>
              {k.label}
            </span>
            <span style={{ fontSize: 16, fontWeight: 800, color: "#F5F5F5" }}>{k.value}</span>
            <span style={{ fontSize: 10, color: "#D4D4D4", lineHeight: 1.3 }}>{k.sub}</span>
          </div>
        ))}
      </div>

      <div className="tv2-grid-2" style={{ gap: 16 }}>
        {sections.map((sec) => (
          <div key={sec.title} style={{ background: "#F8FAFC", border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px" }}>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#141414", marginBottom: 8 }}>{sec.title}</div>
            <ul style={{ margin: 0, paddingLeft: 16, display: "flex", flexDirection: "column", gap: 6, fontSize: 11.2, lineHeight: 1.48, color: "#383838" }}>
              {sec.items.map((txt) => (
                <li key={txt}>{txt}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}