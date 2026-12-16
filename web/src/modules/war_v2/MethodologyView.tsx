export function MethodologyView({ totalPlayers, salaryCapM }: { totalPlayers: number; salaryCapM: number }) {
  const sections = [
    {
      title: "1. Single Source of Truth (SSOT) & Data Inputs",
      items: [
        "NHL Official Play-by-Play & Shifts: coordinates, shot types, score-state, zone starts, and 5v5 on-ice lineups.",
        "Natural Stat Trick (5v5 SVA): score-and-venue-adjusted xGF/60, xGA/60, CF%, HDCF%, PDO, PP/PK rates.",
        "MoneyPuck (3-Season History): flurry-adjusted xG, rebounds, puck freezes vs expected, shifts & On-The-Fly starts.",
        "NHL EDGE Optical Tracking: max skating speed, 20+ mph bursts, hardest shot, and DZ/NZ/OZ zone time shares.",
        "PuckPedia Contracts: cap hits, expiry status/year, clauses, and Entry-Level Contract (ELC) detection.",
      ],
    },
    {
      title: "2. Cohort-Isolated Scoring & Index OVR (55 + 15·Z)",
      items: [
        "Players are evaluated strictly inside 4 sealed cohorts: Centers (C), Wingers (W), Defensemen (D), and Goalies (G).",
        "Hybrid centers/wingers are assigned by 5v5 faceoff volume (threshold: >= 12.0 FO/60 at 5v5 -> Center).",
        "Every sub-metric is Bayesian-shrunk toward the cohort mean: (n * X_obs + k * mu) / (n + k) to prevent small-sample outliers.",
        "Index OVR maps the weighted composite Z-score onto [10, 99] via clip(55 + 15 * Z, 10, 99), where 55 equals a league-average starter.",
        "Special teams (PP/PK) remain neutral (0.0 Z, displayed N/A) below 15 minutes of usage so players are never penalized for coach deployment.",
      ],
    },
    {
      title: "3. Isolated Impact (RAPM ±1 SE) & Spatial Maps",
      items: [
        "5v5 Ridge-regularized RAPM isolates offensive (xGF/60 FOR) and defensive (xGA/60 SAVED) impact from teammates, opponents, score, and zone starts.",
        "Sign convention is unified across every chart: positive values always indicate better performance (SAVED / SUPPRESSED).",
        "Defensemen receive a 6-zone 5v5 On-Ice Defensive Map comparing opponent xGA/60 conceded in each rink zone against the NHL defensemen baseline.",
        "Skaters display ixG origin (Cycle vs Transition/Rush vs Rebound) and 5v5 Playmaking proxy (Teammate xGF/60 = On-Ice xGF/60 - 5v5 ixG/60).",
      ],
    },
    {
      title: "4. 3Y True WAR, Fair Value & Backtest Validation",
      items: [
        "3Y True WAR blends 26-27 (50%), 25-26 (33%), and 24-25 (17%) weighted by playing-time reliability.",
        `Market Fair Value converts projected 84-GP WAR into annual $M at a $${salaryCapM.toFixed(0)}M salary cap (base $0.775M + $2.05M/WAR + star premium).`,
        "IRS (Short-Term Variance) flags PDO, SH% vs xSH%, and secondary-assist luck; ITS (Structural Trajectory) enforces asymmetric aging curves past 31 (skaters) / 32 (goalies).",
        `Automated pre-render QA validates 100% of the ${totalPlayers} NHL profiles before publication (year-to-year WAR stability: r = 0.67 - 0.68 across 670+ skaters).`,
      ],
    },
  ];

  return (
    <div className="tv2-mod" style={{ width: "100%", maxWidth: 1080, padding: "22px 26px", gap: 18 }}>
      <div className="tv2-mod-head" style={{ marginBottom: 4 }}>
        <span className="tv2-mod-title" style={{ fontSize: 14 }}>Hockey Index Pro V2 · Methodology &amp; Calibration Reference</span>
        <span className="tv2-mod-sub">TRANSPARENT · AUDITABLE · ZERO BLACK BOX</span>
      </div>

      <div className="tv2-grid-2" style={{ gap: 16 }}>
        {sections.map((sec) => (
          <div key={sec.title} style={{ background: "#F8FAFC", border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px" }}>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#0F172A", marginBottom: 8 }}>{sec.title}</div>
            <ul style={{ margin: 0, paddingLeft: 16, display: "flex", flexDirection: "column", gap: 6, fontSize: 11.2, lineHeight: 1.48, color: "#334155" }}>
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