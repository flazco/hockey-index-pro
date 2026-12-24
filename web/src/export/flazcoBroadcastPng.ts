/* ============================================================================
   FLAZCO BROADCAST PNG STUDIO (2x RETINA CANVAS ENGINE)
   Exports ready-to-post X (@florianazcon) visuals without external deps.
   ============================================================================ */

export interface BroadcastLineupSkater {
  name: string;
  shortName: string;
  sweater?: number | null;
  pos: string;
  shoots: string;
  ovr: number;
  gp: number;
  g: number;
  a: number;
  pts: number;
  xgfPct: number;
}

export interface BroadcastLineupUnit {
  slot: string;
  identity: string;
  handedness?: string;
  estimated?: boolean;
  toiMin: number;
  xgfPct: number;
  xgf60: number;
  xga60: number;
  ozsPct: number;
  attGrade: string;
  defGrade: string;
  skaters: BroadcastLineupSkater[];
}

export interface BroadcastLineupPayload {
  season: string;
  gamesIndexed: number;
  isCustomLab: boolean;
  teamXgfPct: number;
  teamCfPct: number;
  teamGf: number;
  teamGa: number;
  noteTag?: string;
  noteText?: string;
  forwards: BroadcastLineupUnit[];
  defense: BroadcastLineupUnit[];
}

export interface BroadcastPlayerCardPayload {
  playerId: number;
  name: string;
  team: string;
  pos: string;
  shoots?: string;
  age?: number;
  sweater?: number | string | null;
  headshot?: string;
  archetype: string;
  ovr: number;
  warPct?: number;
  offPct: number;
  defPct: number;
  war84?: number;
  rapmOff60?: number;
  rapmDef60?: number;
  rapmNet60?: number;
  toi5v5?: number;
  gp: number;
  g: number;
  a: number;
  pts: number;
  p60?: number;
  ixg?: number;
  pace84Label: string;
  capHitM?: number;
  marketValueM?: number;
  surplusM?: number;
  s5?: {
    xgf_pct: number;
    cf_pct: number;
    xgf60: number;
    xga60: number;
    gf: number;
    ga: number;
    ozs_pct: number;
    att_grade: string;
    def_grade: string;
  };
  breakdown: Array<{ label: string; val: number; max: number }>;
  comps: Array<{ name: string; team: string; fit: number; pure: boolean }>;
}

const FONT_DISPLAY = '"Bebas Neue", "Oswald", "Arial Narrow", "Impact", sans-serif';
const FONT_SANS = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif';
const FONT_MONO = '"JetBrains Mono", "Consolas", "Courier New", monospace';

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
): void {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function fillStrokeBox(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
  fill: string | CanvasGradient,
  stroke?: string,
  lineWidth = 1
): void {
  roundRect(ctx, x, y, w, h, r);
  ctx.fillStyle = fill;
  ctx.fill();
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
}

function gradeColor(grade: string): string {
  if (grade.startsWith("A")) return "#4ADE80";
  if (grade.startsWith("B")) return "#FFB81C";
  if (grade.startsWith("C")) return "#E0A97E";
  return "#F26464";
}

function pctColor(pct: number): string {
  if (pct >= 53) return "#4ADE80";
  if (pct <= 47) return "#F26464";
  return "#FFB81C";
}

function truncateText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let out = text;
  while (out.length > 2 && ctx.measureText(out + "...").width > maxWidth) {
    out = out.slice(0, -1);
  }
  return out + "...";
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number, maxLines: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    const test = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(test).width <= maxWidth) {
      cur = test;
    } else {
      if (cur) lines.push(cur);
      cur = w;
      if (lines.length === maxLines - 1) break;
    }
  }
  if (cur && lines.length < maxLines) {
    lines.push(truncateText(ctx, cur, maxWidth));
  }
  return lines;
}

async function loadSafeImage(url?: string): Promise<HTMLImageElement | null> {
  if (!url) return null;
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    const timer = window.setTimeout(() => resolve(null), 2000);
    img.onload = () => {
      window.clearTimeout(timer);
      resolve(img);
    };
    img.onerror = () => {
      window.clearTimeout(timer);
      resolve(null);
    };
    img.src = url;
  });
}

function triggerDownload(canvas: HTMLCanvasElement, filename: string): void {
  const url = canvas.toDataURL("image/png");
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

function fmtSigned(v: number | undefined, dec = 2): string {
  if (v == null || Number.isNaN(v)) return "--";
  return `${v > 0 ? "+" : ""}${v.toFixed(dec)}`;
}

function fmtMoney(v: number | undefined, signed = false): string {
  if (v == null || Number.isNaN(v)) return "--";
  const abs = Math.abs(v).toFixed(2);
  return signed ? `${v >= 0 ? "+" : "-"}$${abs}M` : `$${abs}M`;
}

/* ============================================================================
   1. EXPORT 16:9 LINEUP & TACTICS CARD (1920 x 1080)
   ============================================================================ */
export async function exportLineupBroadcastPng(payload: BroadcastLineupPayload): Promise<void> {
  if (document.fonts?.ready) {
    await document.fonts.ready;
  }

  const W = 1920;
  const H = 1080;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  // Carbon background + subtle Bruins Gold / Heritage Brown radial glow
  ctx.fillStyle = "#080808";
  ctx.fillRect(0, 0, W, H);
  const bgGlow = ctx.createRadialGradient(280, 90, 40, 280, 90, 920);
  bgGlow.addColorStop(0, "rgba(94, 52, 29, 0.28)");
  bgGlow.addColorStop(0.5, "rgba(255, 184, 28, 0.05)");
  bgGlow.addColorStop(1, "rgba(8, 8, 8, 0)");
  ctx.fillStyle = bgGlow;
  ctx.fillRect(0, 0, W, H);

  // Top gold broadcast bar
  ctx.fillStyle = "#FFB81C";
  ctx.fillRect(0, 0, W, 6);

  // Header
  ctx.fillStyle = "#FFB81C";
  ctx.font = `700 18px ${FONT_MONO}`;
  ctx.fillText(
    payload.isCustomLab
      ? "FLAZCO OS  \u00b7  CUSTOM LINEUP SIMULATION"
      : "FLAZCO OS  \u00b7  BOSTON BRUINS 5v5 LINES & TACTICS",
    56,
    58
  );

  ctx.fillStyle = "#FFFFFF";
  ctx.font = `700 54px ${FONT_DISPLAY}`;
  ctx.fillText("BOSTON BRUINS LINEUP & CHEMISTRY LAB", 56, 114);

  const seasonLabel = `${payload.season.slice(0, 4)}-${payload.season.slice(6)}`;
  ctx.fillStyle = "#A8A8A8";
  ctx.font = `600 18px ${FONT_MONO}`;
  ctx.fillText(
    `${seasonLabel}  \u00b7  ${payload.gamesIndexed} BOS GP  \u00b7  5v5 TEAM: ${payload.teamXgfPct.toFixed(1)}% xGF%  \u00b7  ${payload.teamCfPct.toFixed(1)}% CF%  \u00b7  ${payload.teamGf}-${payload.teamGa} GF-GA`,
    56,
    144
  );

  // Top-right badge
  fillStrokeBox(ctx, W - 360, 42, 304, 84, 12, "#111111", "rgba(255, 184, 28, 0.35)", 1.5);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `700 26px ${FONT_DISPLAY}`;
  ctx.textAlign = "right";
  ctx.fillText("FLAZCO  \u00b7  @florianazcon", W - 78, 78);
  ctx.fillStyle = "#B87D56";
  ctx.font = `700 14px ${FONT_MONO}`;
  ctx.fillText("#NHLBruins  #Flazco", W - 78, 108);
  ctx.textAlign = "left";

  // Columns layout (balanced so D1-D3 tiles fit full names + stats cleanly)
  const leftX = 50;
  const leftW = 1044;
  const rightX = 1118;
  const rightW = 752;
  const startY = 178;

  // Section titles
  ctx.fillStyle = "#FFB81C";
  ctx.font = `700 15px ${FONT_MONO}`;
  ctx.fillText("5v5 FORWARD LINES (F1-F4)  \u00b7  LW / C / RW + UNIT GRADES", leftX, startY);
  ctx.fillStyle = "#D89B6E";
  ctx.fillText("5v5 DEFENSE PAIRS (D1-D3)  \u00b7  LD / RD + HANDEDNESS", rightX, startY);

  const drawUnitCard = (
    u: BroadcastLineupUnit,
    x: number,
    y: number,
    w: number,
    h: number,
    isDef: boolean
  ) => {
    const isTop = u.slot === "F1" || u.slot === "D1";
    fillStrokeBox(
      ctx,
      x,
      y,
      w,
      h,
      12,
      "#101010",
      isTop ? "rgba(255, 184, 28, 0.42)" : "rgba(255, 255, 255, 0.10)",
      isTop ? 1.5 : 1
    );

    // Slot badge
    fillStrokeBox(
      ctx,
      x + 12,
      y + 12,
      48,
      h - 24,
      9,
      isDef ? "rgba(94, 52, 29, 0.34)" : "rgba(255, 184, 28, 0.12)",
      isDef ? "rgba(184, 125, 86, 0.45)" : "rgba(255, 184, 28, 0.35)",
      1
    );
    ctx.fillStyle = isDef ? "#E0A97E" : "#FFB81C";
    ctx.font = `700 28px ${FONT_DISPLAY}`;
    ctx.textAlign = "center";
    ctx.fillText(u.slot, x + 36, y + h / 2 + 10);
    ctx.textAlign = "left";

    // Right summary box
    const sumW = isDef ? 222 : 242;
    const sumX = x + w - sumW - 12;
    fillStrokeBox(ctx, sumX, y + 12, sumW, h - 24, 9, "#090909", "rgba(255, 255, 255, 0.09)", 1);

    // Skater tiles
    const tilesX = x + 70;
    const tilesTotalW = sumX - tilesX - 10;
    const nSk = Math.max(1, u.skaters.length);
    const gap = 8;
    const tileW = (tilesTotalW - gap * (nSk - 1)) / nSk;

    u.skaters.forEach((sk, idx) => {
      const tx = tilesX + idx * (tileW + gap);
      const ty = y + 12;
      const th = h - 24;
      fillStrokeBox(ctx, tx, ty, tileW, th, 9, "#080808", "rgba(255, 255, 255, 0.08)", 1);

      // OVR pill
      fillStrokeBox(ctx, tx + tileW - 44, ty + 11, 34, 24, 6, "rgba(255, 184, 28, 0.16)", "rgba(255, 184, 28, 0.42)", 1);
      ctx.fillStyle = "#FFB81C";
      ctx.font = `800 14px ${FONT_MONO}`;
      ctx.textAlign = "center";
      ctx.fillText(String(sk.ovr), tx + tileW - 27, ty + 28);
      ctx.textAlign = "left";

      // Name & meta
      ctx.fillStyle = "#FFFFFF";
      ctx.font = `700 16px ${FONT_SANS}`;
      ctx.fillText(truncateText(ctx, sk.name, tileW - 60), tx + 12, ty + 30);

      ctx.fillStyle = "#9A9A9A";
      ctx.font = `600 12px ${FONT_MONO}`;
      const sw = sk.sweater != null ? `#${sk.sweater} \u00b7 ` : "";
      ctx.fillText(`${sw}${sk.pos} \u00b7 ${sk.shoots}H`, tx + 12, ty + 52);

      // Divider
      ctx.fillStyle = "rgba(255, 255, 255, 0.07)";
      ctx.fillRect(tx + 12, ty + th - 40, tileW - 24, 1);

      // Stats footer
      ctx.fillStyle = "#D4D4D4";
      ctx.font = `600 12px ${FONT_MONO}`;
      ctx.fillText(`${sk.gp}GP ${sk.g}-${sk.a}-${sk.pts}`, tx + 12, ty + th - 15);

      ctx.fillStyle = pctColor(sk.xgfPct);
      ctx.font = `800 13px ${FONT_MONO}`;
      ctx.textAlign = "right";
      ctx.fillText(`${sk.xgfPct.toFixed(1)}%`, tx + tileW - 12, ty + th - 15);
      ctx.textAlign = "left";
    });

    // Unit Summary Header
    ctx.fillStyle = "#FFB81C";
    ctx.font = `800 12px ${FONT_MONO}`;
    ctx.fillText(truncateText(ctx, u.identity, sumW - 86), sumX + 12, y + 32);

    const badgeTxt = u.estimated ? "EST. LAB" : `${Math.round(u.toiMin)}m`;
    ctx.fillStyle = u.estimated ? "#E0A97E" : "#FFB81C";
    ctx.font = `700 12px ${FONT_MONO}`;
    ctx.textAlign = "right";
    ctx.fillText(u.handedness ? `${u.handedness} \u00b7 ${badgeTxt}` : badgeTxt, sumX + sumW - 12, y + 32);
    ctx.textAlign = "left";

    // 3 grade boxes (ATT / DEF / xGF%)
    const gW = (sumW - 32) / 3;
    const gY = y + 44;
    const gH = 54;
    const boxes = [
      { lbl: "ATT", val: u.attGrade, col: gradeColor(u.attGrade), size: 24 },
      { lbl: "DEF", val: u.defGrade, col: gradeColor(u.defGrade), size: 24 },
      { lbl: "xGF%", val: `${u.xgfPct.toFixed(1)}%`, col: pctColor(u.xgfPct), size: 20 },
    ];
    boxes.forEach((b, i) => {
      const bx = sumX + 12 + i * (gW + 4);
      fillStrokeBox(ctx, bx, gY, gW, gH, 6, "#121212", "rgba(255,255,255,0.08)", 1);
      ctx.fillStyle = "#8C8C8C";
      ctx.font = `700 10px ${FONT_MONO}`;
      ctx.textAlign = "center";
      ctx.fillText(b.lbl, bx + gW / 2, gY + 16);
      ctx.fillStyle = b.col;
      ctx.font = `700 ${b.size}px ${FONT_DISPLAY}`;
      ctx.fillText(b.val, bx + gW / 2, gY + 44);
    });
    ctx.textAlign = "left";

    // OZS% bar + xG/60
    const barY = y + h - 38;
    ctx.fillStyle = "#9A9A9A";
    ctx.font = `600 11px ${FONT_MONO}`;
    ctx.fillText(`OZS ${Math.round(u.ozsPct)}%`, sumX + 12, barY);
    ctx.textAlign = "right";
    ctx.fillText(`${u.xgf60.toFixed(2)}/${u.xga60.toFixed(2)} xG/60`, sumX + sumW - 12, barY);
    ctx.textAlign = "left";

    const trackW = sumW - 24;
    fillStrokeBox(ctx, sumX + 12, barY + 8, trackW, 7, 4, "rgba(242, 100, 100, 0.30)");
    const fillW = Math.max(4, Math.min(trackW, (trackW * u.ozsPct) / 100));
    fillStrokeBox(ctx, sumX + 12, barY + 8, fillW, 7, 4, "#FFB81C");
  };

  // Render F1-F4
  const fRowH = 186;
  const fGap = 16;
  payload.forwards.slice(0, 4).forEach((fl, i) => {
    drawUnitCard(fl, leftX, startY + 16 + i * (fRowH + fGap), leftW, fRowH, false);
  });

  // Render D1-D3
  const dRowH = 186;
  const dGap = 16;
  payload.defense.slice(0, 3).forEach((dp, i) => {
    drawUnitCard(dp, rightX, startY + 16 + i * (dRowH + dGap), rightW, dRowH, true);
  });

  // Assistant GM Tactical Note panel under D3
  const noteY = startY + 16 + 3 * (dRowH + dGap);
  const noteH = 186;
  const noteGrad = ctx.createLinearGradient(rightX, noteY, rightX + rightW, noteY + noteH);
  noteGrad.addColorStop(0, "rgba(94, 52, 29, 0.42)");
  noteGrad.addColorStop(1, "rgba(16, 16, 16, 0.96)");
  fillStrokeBox(ctx, rightX, noteY, rightW, noteH, 12, noteGrad, "rgba(255, 184, 28, 0.35)", 1.5);
  ctx.fillStyle = "#FFB81C";
  ctx.fillRect(rightX, noteY + 14, 4, noteH - 28);

  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 14px ${FONT_MONO}`;
  ctx.fillText(`ASSISTANT GM TACTICAL NOTE  \u00b7  ${payload.noteTag ?? "5v5 ENGINE"}`, rightX + 24, noteY + 40);

  ctx.fillStyle = "#F0F0F0";
  ctx.font = `500 20px ${FONT_SANS}`;
  const noteLines = wrapText(
    ctx,
    payload.noteText ?? "Boston's 5v5 combinations are evaluated directly from NHL stint-level expected goals and zone starts.",
    rightW - 48,
    4
  );
  noteLines.forEach((ln, idx) => {
    ctx.fillText(ln, rightX + 24, noteY + 78 + idx * 28);
  });

  // Footer
  ctx.fillStyle = "rgba(255, 255, 255, 0.10)";
  ctx.fillRect(56, H - 56, W - 112, 1);
  ctx.fillStyle = "#969696";
  ctx.font = `600 14px ${FONT_MONO}`;
  ctx.fillText("FLAZCO  \u00b7  Boston Bruins & NHL Analytics OS  \u00b7  stints_xg.parquet RAPM Engine", 56, H - 26);
  ctx.fillStyle = "#FFB81C";
  ctx.textAlign = "right";
  ctx.fillText("@florianazcon  \u00b7  #NHLBruins  #Flazco", W - 56, H - 26);
  ctx.textAlign = "left";

  const tag = payload.isCustomLab ? "custom_lab" : "lineup";
  triggerDownload(canvas, `flazco_bos_${tag}_${seasonLabel}.png`);
}

/* ============================================================================
   2. EXPORT 4:5 #FLAZCOSTATS PLAYER CARD (1200 x 1500)
   ============================================================================ */
export async function exportPlayerCardPng(payload: BroadcastPlayerCardPayload): Promise<void> {
  if (document.fonts?.ready) {
    await document.fonts.ready;
  }

  const W = 1200;
  const H = 1500;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const avatarImg = await loadSafeImage(payload.headshot);

  // Background
  ctx.fillStyle = "#080808";
  ctx.fillRect(0, 0, W, H);
  const glow = ctx.createRadialGradient(220, 180, 40, 220, 180, 740);
  glow.addColorStop(0, "rgba(94, 52, 29, 0.34)");
  glow.addColorStop(0.55, "rgba(255, 184, 28, 0.06)");
  glow.addColorStop(1, "rgba(8, 8, 8, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = "#FFB81C";
  ctx.fillRect(0, 0, W, 8);

  // Top broadcast strip
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 18px ${FONT_MONO}`;
  ctx.fillText("#FLAZCOSTATS  \u00b7  2026-27 PLAYER ANALYTICS CARD", 54, 56);
  ctx.textAlign = "right";
  ctx.fillStyle = "#E0A97E";
  ctx.fillText("FLAZCO  \u00b7  @florianazcon", W - 54, 56);
  ctx.textAlign = "left";

  // Hero identity panel
  const heroGrad = ctx.createLinearGradient(54, 82, W - 54, 250);
  heroGrad.addColorStop(0, "rgba(94, 52, 29, 0.44)");
  heroGrad.addColorStop(1, "#111111");
  fillStrokeBox(ctx, 54, 82, W - 108, 174, 16, heroGrad, "rgba(255, 184, 28, 0.36)", 1.5);

  // Circular portrait or sweater emblem
  const cx = 148;
  const cy = 169;
  const rad = 58;
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, rad, 0, Math.PI * 2);
  ctx.closePath();
  ctx.fillStyle = "#171717";
  ctx.fill();
  ctx.clip();
  if (avatarImg) {
    ctx.drawImage(avatarImg, cx - rad, cy - rad, rad * 2, rad * 2);
  } else {
    ctx.fillStyle = "#FFB81C";
    ctx.font = `700 42px ${FONT_DISPLAY}`;
    ctx.textAlign = "center";
    ctx.fillText(payload.sweater != null ? `#${payload.sweater}` : payload.pos, cx, cy + 9);
    ctx.fillStyle = "#B87D56";
    ctx.font = `800 13px ${FONT_MONO}`;
    ctx.fillText(payload.team, cx, cy + 31);
    ctx.textAlign = "left";
  }
  ctx.restore();
  ctx.beginPath();
  ctx.arc(cx, cy, rad, 0, Math.PI * 2);
  ctx.strokeStyle = "#FFB81C";
  ctx.lineWidth = 3;
  ctx.stroke();

  // Name + subline
  ctx.fillStyle = "#FFFFFF";
  ctx.font = `700 62px ${FONT_DISPLAY}`;
  const titleTxt = payload.sweater != null ? `${payload.name.toUpperCase()}  #${payload.sweater}` : payload.name.toUpperCase();
  ctx.fillText(truncateText(ctx, titleTxt, W - 360), 232, 158);

  ctx.fillStyle = "#D4D4D4";
  ctx.font = `600 18px ${FONT_MONO}`;
  const subParts = [
    payload.team,
    payload.shoots ? `${payload.pos} (${payload.shoots}H)` : payload.pos,
    payload.age ? `AGE ${payload.age}` : null,
    payload.capHitM != null ? `${fmtMoney(payload.capHitM)} AAV` : null,
  ].filter(Boolean);
  ctx.fillText(subParts.join("  \u00b7  "), 232, 194);

  // Archetype pill (width hugs text cleanly)
  ctx.font = `800 14px ${FONT_MONO}`;
  const archTxt = truncateText(ctx, payload.archetype.toUpperCase(), W - 360);
  const archW = Math.max(140, Math.min(W - 320, Math.ceil(ctx.measureText(archTxt).width) + 28));
  fillStrokeBox(ctx, 232, 210, archW, 30, 6, "rgba(255, 184, 28, 0.14)", "rgba(255, 184, 28, 0.40)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.fillText(archTxt, 246, 230);

  // 4 Pillar boxes
  const pY = 282;
  const pH = 148;
  const pGap = 16;
  const pW = (W - 108 - pGap * 3) / 4;
  const pillars = [
    {
      lbl: "FLAZCO OVR",
      val: String(payload.ovr),
      sub: payload.warPct != null ? `${payload.warPct}th pct NHL` : "League index",
      col: "#FFB81C",
    },
    {
      lbl: "OFFENSE PCT",
      val: String(payload.offPct),
      sub: `RAPM ${fmtSigned(payload.rapmOff60, 2)}/60`,
      col: payload.offPct >= 75 ? "#4ADE80" : "#FFB81C",
    },
    {
      lbl: "DEFENSE PCT",
      val: String(payload.defPct),
      sub: `RAPM ${fmtSigned(payload.rapmDef60, 2)}/60`,
      col: payload.defPct >= 75 ? "#4ADE80" : payload.defPct <= 35 ? "#F26464" : "#E0A97E",
    },
    {
      lbl: "84-GP WAR",
      val: fmtSigned(payload.war84, 2),
      sub: payload.toi5v5 != null ? `${Math.round(payload.toi5v5)} min 5v5` : "2026-27",
      col: (payload.war84 ?? 0) >= 2 ? "#4ADE80" : (payload.war84 ?? 0) < 0 ? "#F26464" : "#FFB81C",
    },
  ];
  pillars.forEach((pl, i) => {
    const px = 54 + i * (pW + pGap);
    fillStrokeBox(ctx, px, pY, pW, pH, 12, "#111111", i === 0 ? "rgba(255,184,28,0.40)" : "rgba(255,255,255,0.10)", 1.2);
    ctx.fillStyle = "#9A9A9A";
    ctx.font = `700 14px ${FONT_MONO}`;
    ctx.fillText(pl.lbl, px + 18, pY + 34);
    ctx.fillStyle = pl.col;
    ctx.font = `700 58px ${FONT_DISPLAY}`;
    ctx.fillText(pl.val, px + 18, pY + 100);
    ctx.fillStyle = "#8C8C8C";
    ctx.font = `600 14px ${FONT_MONO}`;
    ctx.fillText(pl.sub, px + 18, pY + 128);
  });

  // Middle Row: Production + Contract (left) & 5v5 Control (right)
  const midY = 456;
  const midH = 264;
  const halfW = (W - 108 - 18) / 2;

  // Left: Production & Cap
  fillStrokeBox(ctx, 54, midY, halfW, midH, 14, "#101010", "rgba(255, 184, 28, 0.25)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 14px ${FONT_MONO}`;
  ctx.fillText("2026-27 PRODUCTION & CAP EFFICIENCY", 76, midY + 34);

  const prodLine = `${payload.gp} GP  \u00b7  ${payload.g}G - ${payload.a}A - ${payload.pts} PTS`;
  let prodSize = 40;
  ctx.font = `700 ${prodSize}px ${FONT_DISPLAY}`;
  while (ctx.measureText(prodLine).width > halfW - 44 && prodSize > 26) {
    prodSize -= 2;
    ctx.font = `700 ${prodSize}px ${FONT_DISPLAY}`;
  }
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(prodLine, 76, midY + 92);

  ctx.fillStyle = "#B8B8B8";
  ctx.font = `600 16px ${FONT_MONO}`;
  ctx.fillText(`84-GP PACE: ${payload.pace84Label}`, 76, midY + 124);
  if (payload.p60 != null || payload.ixg != null) {
    ctx.fillStyle = "#969696";
    ctx.font = `600 15px ${FONT_MONO}`;
    ctx.fillText(
      `P/60: ${payload.p60 != null ? payload.p60.toFixed(2) : "--"}   \u00b7   ixG: ${payload.ixg != null ? payload.ixg.toFixed(2) : "--"}`,
      76,
      midY + 150
    );
  }

  // Cap mini row
  const capY = midY + 174;
  const cW = (halfW - 56) / 3;
  const capItems = [
    { lbl: "CAP HIT", val: fmtMoney(payload.capHitM), col: "#FFFFFF" },
    { lbl: "FAIR VALUE", val: fmtMoney(payload.marketValueM), col: "#FFB81C" },
    { lbl: "SURPLUS / YR", val: fmtMoney(payload.surplusM, true), col: (payload.surplusM ?? 0) >= 0 ? "#4ADE80" : "#F26464" },
  ];
  capItems.forEach((ci, idx) => {
    const cxBox = 76 + idx * (cW + 6);
    fillStrokeBox(ctx, cxBox, capY, cW, 68, 8, "#080808", "rgba(255,255,255,0.08)", 1);
    ctx.fillStyle = "#8C8C8C";
    ctx.font = `700 11px ${FONT_MONO}`;
    ctx.fillText(ci.lbl, cxBox + 12, capY + 22);
    ctx.fillStyle = ci.col;
    ctx.font = `700 26px ${FONT_DISPLAY}`;
    ctx.fillText(ci.val, cxBox + 12, capY + 54);
  });

  // Right: 5v5 Territorial Control
  const rx = 54 + halfW + 18;
  fillStrokeBox(ctx, rx, midY, halfW, midH, 14, "#101010", "rgba(184, 125, 86, 0.32)", 1);
  ctx.fillStyle = "#E0A97E";
  ctx.font = `800 14px ${FONT_MONO}`;
  ctx.fillText("5v5 ON-ICE IMPACT & TERRITORIAL CONTROL", rx + 22, midY + 34);

  if (payload.s5) {
    const s5 = payload.s5;
    ctx.fillStyle = pctColor(s5.xgf_pct);
    ctx.font = `700 54px ${FONT_DISPLAY}`;
    ctx.fillText(`${s5.xgf_pct.toFixed(1)}% xGF%`, rx + 22, midY + 100);

    ctx.fillStyle = "#D4D4D4";
    ctx.font = `600 16px ${FONT_MONO}`;
    ctx.fillText(`CF%: ${s5.cf_pct.toFixed(1)}%   \u00b7   GF-GA: ${s5.gf}-${s5.ga}   \u00b7   OZS: ${Math.round(s5.ozs_pct)}%`, rx + 22, midY + 134);
    ctx.fillStyle = "#969696";
    ctx.font = `600 15px ${FONT_MONO}`;
    ctx.fillText(`xGF/60: ${s5.xgf60.toFixed(2)}   \u00b7   xGA/60: ${s5.xga60.toFixed(2)}`, rx + 22, midY + 160);

    const gBoxes = [
      { lbl: "ATT GRADE", val: s5.att_grade, col: gradeColor(s5.att_grade) },
      { lbl: "DEF GRADE", val: s5.def_grade, col: gradeColor(s5.def_grade) },
      { lbl: "RAPM NET/60", val: fmtSigned(payload.rapmNet60, 2), col: "#FFB81C" },
    ];
    gBoxes.forEach((gb, idx) => {
      const gx = rx + 22 + idx * (cW + 6);
      fillStrokeBox(ctx, gx, capY, cW, 68, 8, "#080808", "rgba(255,255,255,0.08)", 1);
      ctx.fillStyle = "#8C8C8C";
      ctx.font = `700 11px ${FONT_MONO}`;
      ctx.fillText(gb.lbl, gx + 12, capY + 22);
      ctx.fillStyle = gb.col;
      ctx.font = `700 28px ${FONT_DISPLAY}`;
      ctx.fillText(gb.val, gx + 12, capY + 54);
    });
  } else {
    ctx.fillStyle = "#FFB81C";
    ctx.font = `700 54px ${FONT_DISPLAY}`;
    ctx.fillText(`${fmtSigned(payload.rapmNet60, 3)} RAPM`, rx + 22, midY + 100);
    ctx.fillStyle = "#D4D4D4";
    ctx.font = `600 16px ${FONT_MONO}`;
    ctx.fillText(`OFF: ${fmtSigned(payload.rapmOff60, 3)}/60   \u00b7   DEF: ${fmtSigned(payload.rapmDef60, 3)}/60`, rx + 22, midY + 136);
    ctx.fillStyle = "#969696";
    ctx.fillText(`5v5 Sample: ${payload.toi5v5 != null ? `${Math.round(payload.toi5v5)} min` : "--"}`, rx + 22, midY + 164);
  }

  // 6-Pillar WAR Breakdown panel
  const brY = 746;
  const brH = 392;
  fillStrokeBox(ctx, 54, brY, W - 108, brH, 14, "#101010", "rgba(255, 255, 255, 0.10)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 15px ${FONT_MONO}`;
  ctx.fillText("6-PILLAR WAR DECOMPOSITION (84-GAME BASIS)", 78, brY + 38);

  const trackX = 280;
  const trackW = 710;
  const midTrack = trackX + trackW / 2;

  payload.breakdown.forEach((row, idx) => {
    const ry = brY + 76 + idx * 50;
    ctx.fillStyle = "#E0E0E0";
    ctx.font = `700 17px ${FONT_MONO}`;
    ctx.fillText(row.label.toUpperCase(), 78, ry + 16);

    fillStrokeBox(ctx, trackX, ry + 2, trackW, 18, 9, "rgba(255, 255, 255, 0.08)");
    ctx.fillStyle = "rgba(255, 255, 255, 0.35)";
    ctx.fillRect(midTrack, ry, 2, 22);

    const frac = Math.min(0.5, Math.abs(row.val) / (row.max * 2));
    const bw = Math.max(4, trackW * frac);
    const isPos = row.val >= 0;
    fillStrokeBox(ctx, isPos ? midTrack : midTrack - bw, ry + 2, bw, 18, 9, isPos ? "#FFB81C" : "#F26464");

    ctx.fillStyle = isPos ? "#4ADE80" : "#F26464";
    ctx.font = `800 19px ${FONT_MONO}`;
    ctx.textAlign = "right";
    ctx.fillText(fmtSigned(row.val, 2), W - 82, ry + 17);
    ctx.textAlign = "left";
  });

  // NHL Comps Strip
  const compY = 1164;
  const compH = 236;
  fillStrokeBox(ctx, 54, compY, W - 108, compH, 14, "#101010", "rgba(255, 184, 28, 0.24)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 15px ${FONT_MONO}`;
  ctx.fillText("CLOSEST NHL ARCHETYPE COMPARABLES (6-METRIC Z-SCORE)", 78, compY + 38);

  const cGridW = (W - 108 - 48 - 16) / 2;
  payload.comps.slice(0, 4).forEach((c, idx) => {
    const col = idx % 2;
    const row = Math.floor(idx / 2);
    const bx = 78 + col * (cGridW + 16);
    const by = compY + 60 + row * 78;
    fillStrokeBox(ctx, bx, by, cGridW, 64, 10, "#080808", "rgba(255, 255, 255, 0.09)", 1);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = `700 20px ${FONT_SANS}`;
    ctx.fillText(truncateText(ctx, c.name, cGridW - 170), bx + 16, by + 29);
    ctx.fillStyle = "#969696";
    ctx.font = `600 13px ${FONT_MONO}`;
    ctx.fillText(c.team, bx + 16, by + 50);

    const pillTxt = c.pure ? `PURE ${c.fit}%` : `BLEND ${c.fit}%`;
    fillStrokeBox(
      ctx,
      bx + cGridW - 134,
      by + 16,
      118,
      32,
      7,
      c.pure ? "rgba(255, 184, 28, 0.16)" : "rgba(184, 125, 86, 0.18)",
      c.pure ? "rgba(255, 184, 28, 0.45)" : "rgba(184, 125, 86, 0.45)",
      1
    );
    ctx.fillStyle = c.pure ? "#FFB81C" : "#E0A97E";
    ctx.font = `800 14px ${FONT_MONO}`;
    ctx.textAlign = "center";
    ctx.fillText(pillTxt, bx + cGridW - 75, by + 37);
    ctx.textAlign = "left";
  });

  // Footer
  ctx.fillStyle = "rgba(255, 255, 255, 0.10)";
  ctx.fillRect(54, H - 68, W - 108, 1);
  ctx.fillStyle = "#969696";
  ctx.font = `600 15px ${FONT_MONO}`;
  ctx.fillText("FLAZCO OS  \u00b7  xG / RAPM & 84-GP WAR Engine", 54, H - 32);
  ctx.fillStyle = "#FFB81C";
  ctx.textAlign = "right";
  ctx.fillText("@florianazcon  \u00b7  #NHLBruins  #Flazco", W - 54, H - 32);
  ctx.textAlign = "left";

  const slug = payload.name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
  triggerDownload(canvas, `flazco_card_${slug}_2026-27.png`);
}


/* ============================================================================
   3. EXPORT 16:9 POSTGAME SCOREBOARD & xG SUMMARY (1920 x 1080)
   ============================================================================ */
export interface BroadcastPostgameTeam {
  abbrev: string;
  name: string;
  score: number;
  xg: number;
  sog: number;
  isBos?: boolean;
}

export interface BroadcastPostgamePeriod {
  label: string;
  leftVal: number | string;
  rightVal: number | string;
}

export interface BroadcastPostgameMetric {
  label: string;
  leftDisplay: string;
  rightDisplay: string;
  leftNum: number;
  rightNum: number;
}

export interface BroadcastPostgameGoalie {
  name: string;
  team: string;
  saves: number;
  shots: number;
  svPct: number;
  xSvPct?: number;
  gsax: number;
  toi?: string;
}

export interface BroadcastPostgameStar {
  rank: number;
  name: string;
  team: string;
  sweater?: number | string | null;
  line: string;
}

export interface BroadcastPostgamePayload {
  gameDate: string;
  statusLabel: string;
  venue?: string;
  leftTeam: BroadcastPostgameTeam;
  rightTeam: BroadcastPostgameTeam;
  periods: BroadcastPostgamePeriod[];
  dtwLeftPct: number;
  dtwRightPct: number;
  dtwTag?: string;
  xg5v5Left?: number;
  xg5v5Right?: number;
  metrics: BroadcastPostgameMetric[];
  goalies: BroadcastPostgameGoalie[];
  stars: BroadcastPostgameStar[];
}

export async function exportPostgameBroadcastPng(payload: BroadcastPostgamePayload): Promise<void> {
  if (document.fonts?.ready) {
    await document.fonts.ready;
  }

  const W = 1920;
  const H = 1080;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const leftCol = payload.leftTeam.isBos ? "#FFB81C" : "#5EA2FF";
  const rightCol = payload.rightTeam.isBos ? "#FFB81C" : "#5EA2FF";

  // Carbon background + subtle Bruins Gold / Heritage Brown glow
  ctx.fillStyle = "#080808";
  ctx.fillRect(0, 0, W, H);
  const glow = ctx.createRadialGradient(W / 2, 140, 60, W / 2, 140, 960);
  glow.addColorStop(0, "rgba(94, 52, 29, 0.30)");
  glow.addColorStop(0.55, "rgba(255, 184, 28, 0.05)");
  glow.addColorStop(1, "rgba(8, 8, 8, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  // Top broadcast strip
  ctx.fillStyle = "#FFB81C";
  ctx.fillRect(0, 0, W, 6);

  // Header
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 17px ${FONT_MONO}`;
  ctx.fillText("FLAZCO OS  \u00b7  POSTGAME BROADCAST REPORT", 54, 50);

  ctx.fillStyle = "#A8A8A8";
  ctx.font = `600 15px ${FONT_MONO}`;
  const subHead = [payload.statusLabel.toUpperCase(), payload.gameDate, payload.venue].filter(Boolean).join("  \u00b7  ");
  ctx.fillText(subHead, 54, 76);

  ctx.textAlign = "right";
  ctx.fillStyle = "#FFB81C";
  ctx.font = `700 28px ${FONT_DISPLAY}`;
  ctx.fillText("FLAZCO  \u00b7  @florianazcon", W - 54, 54);
  ctx.fillStyle = "#B87D56";
  ctx.font = `700 14px ${FONT_MONO}`;
  ctx.fillText("#NHLBruins  #Flazco", W - 54, 78);
  ctx.textAlign = "left";

  // 1. SCOREBOARD HERO BANNER (y: 98..296)
  const heroY = 98;
  const heroH = 198;
  const heroGrad = ctx.createLinearGradient(54, heroY, W - 54, heroY + heroH);
  heroGrad.addColorStop(0, "rgba(255, 184, 28, 0.09)");
  heroGrad.addColorStop(0.5, "#101010");
  heroGrad.addColorStop(1, "rgba(94, 162, 255, 0.09)");
  fillStrokeBox(ctx, 54, heroY, W - 108, heroH, 16, heroGrad, "rgba(255, 184, 28, 0.30)", 1.5);

  // Left Team Block
  fillStrokeBox(ctx, 82, heroY + 34, 86, 86, 14, "#0A0A0A", leftCol, 2);
  ctx.fillStyle = leftCol;
  ctx.font = `700 38px ${FONT_DISPLAY}`;
  ctx.textAlign = "center";
  ctx.fillText(payload.leftTeam.abbrev, 125, heroY + 90);
  ctx.textAlign = "left";

  const leftName = payload.leftTeam.name.toUpperCase();
  let leftSize = 42;
  ctx.font = `700 ${leftSize}px ${FONT_DISPLAY}`;
  while (ctx.measureText(leftName).width > 428 && leftSize > 26) {
    leftSize -= 2;
    ctx.font = `700 ${leftSize}px ${FONT_DISPLAY}`;
  }
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(leftName, 188, heroY + 76);
  ctx.fillStyle = "#B4B4B4";
  ctx.font = `600 17px ${FONT_MONO}`;
  ctx.fillText(`${payload.leftTeam.xg.toFixed(2)} xG  \u00b7  ${payload.leftTeam.sog} SOG`, 188, heroY + 108);

  // Left Score
  ctx.fillStyle = payload.leftTeam.score >= payload.rightTeam.score ? leftCol : "#D8D8D8";
  ctx.font = `700 108px ${FONT_DISPLAY}`;
  ctx.textAlign = "right";
  ctx.fillText(String(payload.leftTeam.score), 710, heroY + 124);

  // Right Score
  ctx.fillStyle = payload.rightTeam.score >= payload.leftTeam.score ? rightCol : "#D8D8D8";
  ctx.textAlign = "left";
  ctx.fillText(String(payload.rightTeam.score), 1210, heroY + 124);

  // Right Team Block
  fillStrokeBox(ctx, W - 168, heroY + 34, 86, 86, 14, "#0A0A0A", rightCol, 2);
  ctx.fillStyle = rightCol;
  ctx.font = `700 38px ${FONT_DISPLAY}`;
  ctx.textAlign = "center";
  ctx.fillText(payload.rightTeam.abbrev, W - 125, heroY + 90);

  const rightName = payload.rightTeam.name.toUpperCase();
  let rightSize = 42;
  ctx.font = `700 ${rightSize}px ${FONT_DISPLAY}`;
  while (ctx.measureText(rightName).width > 428 && rightSize > 26) {
    rightSize -= 2;
    ctx.font = `700 ${rightSize}px ${FONT_DISPLAY}`;
  }
  ctx.textAlign = "right";
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(rightName, W - 188, heroY + 76);
  ctx.fillStyle = "#B4B4B4";
  ctx.font = `600 17px ${FONT_MONO}`;
  ctx.fillText(`${payload.rightTeam.xg.toFixed(2)} xG  \u00b7  ${payload.rightTeam.sog} SOG`, W - 188, heroY + 108);
  ctx.textAlign = "left";

  // Center Linescore Box (x: 742..1178)
  const lsX = 746;
  const lsW = 428;
  fillStrokeBox(ctx, lsX, heroY + 22, lsW, heroH - 44, 12, "#090909", "rgba(255, 255, 255, 0.10)", 1);

  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 12px ${FONT_MONO}`;
  ctx.textAlign = "center";
  ctx.fillText(payload.statusLabel.toUpperCase(), lsX + lsW / 2, heroY + 46);

  const periods = payload.periods.length
    ? payload.periods
    : [{ label: "TOT", leftVal: payload.leftTeam.score, rightVal: payload.rightTeam.score }];
  const colCount = periods.length;
  const teamColW = 76;
  const pColW = (lsW - teamColW - 24) / colCount;

  // Period headers
  ctx.fillStyle = "#8C8C8C";
  ctx.font = `700 13px ${FONT_MONO}`;
  periods.forEach((per, idx) => {
    const cx = lsX + teamColW + 12 + idx * pColW + pColW / 2;
    ctx.fillText(per.label, cx, heroY + 78);
  });

  // Divider
  ctx.fillStyle = "rgba(255,255,255,0.08)";
  ctx.fillRect(lsX + 14, heroY + 88, lsW - 28, 1);

  // Left team row
  ctx.textAlign = "left";
  ctx.fillStyle = leftCol;
  ctx.font = `800 16px ${FONT_MONO}`;
  ctx.fillText(payload.leftTeam.abbrev, lsX + 18, heroY + 116);
  ctx.textAlign = "center";
  periods.forEach((per, idx) => {
    const cx = lsX + teamColW + 12 + idx * pColW + pColW / 2;
    ctx.fillStyle = idx === colCount - 1 ? leftCol : "#E6E6E6";
    ctx.font = idx === colCount - 1 ? `800 18px ${FONT_MONO}` : `600 16px ${FONT_MONO}`;
    ctx.fillText(String(per.leftVal), cx, heroY + 116);
  });

  // Right team row
  ctx.textAlign = "left";
  ctx.fillStyle = rightCol;
  ctx.font = `800 16px ${FONT_MONO}`;
  ctx.fillText(payload.rightTeam.abbrev, lsX + 18, heroY + 148);
  ctx.textAlign = "center";
  periods.forEach((per, idx) => {
    const cx = lsX + teamColW + 12 + idx * pColW + pColW / 2;
    ctx.fillStyle = idx === colCount - 1 ? rightCol : "#E6E6E6";
    ctx.font = idx === colCount - 1 ? `800 18px ${FONT_MONO}` : `600 16px ${FONT_MONO}`;
    ctx.fillText(String(per.rightVal), cx, heroY + 148);
  });
  ctx.textAlign = "left";

  // 2. DESERVE-TO-WIN O'METER STRIP (y: 316..428)
  const dtwY = 316;
  const dtwH = 112;
  fillStrokeBox(ctx, 54, dtwY, W - 108, dtwH, 12, "#101010", "rgba(255, 255, 255, 0.10)", 1);

  ctx.fillStyle = "#A0A0A0";
  ctx.font = `800 13px ${FONT_MONO}`;
  ctx.fillText("DESERVE-TO-WIN O'METER (5,000 xG SIMULATIONS)", 78, dtwY + 28);

  if (payload.dtwTag) {
    ctx.font = `800 13px ${FONT_MONO}`;
    const tagW = Math.ceil(ctx.measureText(payload.dtwTag).width) + 26;
    fillStrokeBox(ctx, W - 78 - tagW, dtwY + 11, tagW, 26, 6, "rgba(255, 184, 28, 0.14)", "rgba(255, 184, 28, 0.40)", 1);
    ctx.fillStyle = "#FFB81C";
    ctx.textAlign = "center";
    ctx.fillText(payload.dtwTag, W - 78 - tagW / 2, dtwY + 29);
    ctx.textAlign = "left";
  }

  ctx.fillStyle = leftCol;
  ctx.font = `700 28px ${FONT_DISPLAY}`;
  ctx.fillText(`${payload.leftTeam.abbrev}  ${payload.dtwLeftPct.toFixed(1)}%`, 78, dtwY + 62);

  ctx.fillStyle = rightCol;
  ctx.textAlign = "right";
  ctx.fillText(`${payload.dtwRightPct.toFixed(1)}%  ${payload.rightTeam.abbrev}`, W - 78, dtwY + 62);
  ctx.textAlign = "left";

  const barX = 78;
  const barW = W - 156;
  const barY = dtwY + 72;
  const leftFrac = Math.max(0.05, Math.min(0.95, payload.dtwLeftPct / 100));
  fillStrokeBox(ctx, barX, barY, barW, 14, 7, rightCol);
  fillStrokeBox(ctx, barX, barY, barW * leftFrac, 14, 7, leftCol);
  ctx.fillStyle = "#080808";
  ctx.fillRect(barX + barW / 2 - 1, barY - 2, 2, 18);

  ctx.fillStyle = "#969696";
  ctx.font = `600 13px ${FONT_MONO}`;
  ctx.fillText(
    `Expected Score: ${payload.leftTeam.xg.toFixed(2)} - ${payload.rightTeam.xg.toFixed(2)}`,
    78,
    dtwY + 102
  );
  if (payload.xg5v5Left != null && payload.xg5v5Right != null) {
    ctx.textAlign = "right";
    ctx.fillText(
      `5v5 xG: ${payload.xg5v5Left.toFixed(2)} - ${payload.xg5v5Right.toFixed(2)}`,
      W - 78,
      dtwY + 102
    );
    ctx.textAlign = "left";
  }

  // 3. MAIN 2-COLUMN BODY (y: 448..1002)
  const bodyY = 448;
  const bodyH = 554;
  const leftPanX = 54;
  const leftPanW = 1044;
  const rightPanX = 1122;
  const rightPanW = 744;

  // Left Panel: Game Summary & xG Tactical Profile
  fillStrokeBox(ctx, leftPanX, bodyY, leftPanW, bodyH, 14, "#101010", "rgba(255, 184, 28, 0.24)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 15px ${FONT_MONO}`;
  ctx.fillText("GAME SUMMARY & xG TACTICAL PROFILE", leftPanX + 24, bodyY + 34);
  ctx.textAlign = "right";
  const vsRightX = leftPanX + leftPanW - 24;
  ctx.fillStyle = rightCol;
  ctx.fillText(payload.rightTeam.abbrev, vsRightX, bodyY + 34);
  const rw = ctx.measureText(payload.rightTeam.abbrev).width;
  ctx.fillStyle = "#888888";
  ctx.fillText("  vs  ", vsRightX - rw, bodyY + 34);
  const vw = ctx.measureText("  vs  ").width;
  ctx.fillStyle = leftCol;
  ctx.fillText(payload.leftTeam.abbrev, vsRightX - rw - vw, bodyY + 34);
  ctx.textAlign = "left";

  const metrics = payload.metrics.slice(0, 9);
  const mStartY = bodyY + 62;
  const mStep = Math.min(54, Math.floor((bodyH - 78) / Math.max(1, metrics.length)));

  metrics.forEach((m, idx) => {
    const ry = mStartY + idx * mStep;
    const total = Math.max(0.0001, m.leftNum + m.rightNum);
    const lShare = Math.max(0.06, Math.min(0.94, m.leftNum / total));

    ctx.fillStyle = "#FFFFFF";
    ctx.font = `800 16px ${FONT_MONO}`;
    ctx.fillText(m.leftDisplay, leftPanX + 24, ry + 16);

    ctx.fillStyle = "#A8A8A8";
    ctx.font = `700 13px ${FONT_MONO}`;
    ctx.textAlign = "center";
    ctx.fillText(m.label.toUpperCase(), leftPanX + leftPanW / 2, ry + 15);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = `800 16px ${FONT_MONO}`;
    ctx.textAlign = "right";
    ctx.fillText(m.rightDisplay, leftPanX + leftPanW - 24, ry + 16);
    ctx.textAlign = "left";

    const bx = leftPanX + 24;
    const bw = leftPanW - 48;
    const by = ry + 24;
    fillStrokeBox(ctx, bx, by, bw, 10, 5, rightCol);
    fillStrokeBox(ctx, bx, by, bw * lShare, 10, 5, leftCol);
    ctx.fillStyle = "#080808";
    ctx.fillRect(bx + bw / 2 - 1, by - 1, 2, 12);
  });

  // Right Top Panel: Goalie Duel (GSAx & Splits)
  const gH = 266;
  fillStrokeBox(ctx, rightPanX, bodyY, rightPanW, gH, 14, "#101010", "rgba(184, 125, 86, 0.34)", 1);
  ctx.fillStyle = "#E0A97E";
  ctx.font = `800 15px ${FONT_MONO}`;
  ctx.fillText("GOALIE DUEL  \u00b7  GSAx & EXPECTED SV%", rightPanX + 24, bodyY + 34);

  payload.goalies.slice(0, 2).forEach((g, idx) => {
    const gy = bodyY + 54 + idx * 98;
    fillStrokeBox(ctx, rightPanX + 20, gy, rightPanW - 40, 86, 10, "#080808", "rgba(255, 255, 255, 0.09)", 1);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = `700 22px ${FONT_SANS}`;
    ctx.fillText(truncateText(ctx, g.name, 340), rightPanX + 38, gy + 34);

    ctx.fillStyle = "#9A9A9A";
    ctx.font = `600 14px ${FONT_MONO}`;
    const toiPart = g.toi ? `  \u00b7  ${g.toi}` : "";
    const xsvPart = g.xSvPct != null ? ` (xSV ${g.xSvPct.toFixed(3)})` : "";
    ctx.fillText(
      `${g.team}${toiPart}  \u00b7  ${g.saves}/${g.shots} SV  \u00b7  ${g.svPct.toFixed(3)}${xsvPart}`,
      rightPanX + 38,
      gy + 64
    );

    const gsaxPos = g.gsax >= 0;
    const badgeW = 128;
    const badgeX = rightPanX + rightPanW - 36 - badgeW;
    fillStrokeBox(
      ctx,
      badgeX,
      gy + 17,
      badgeW,
      52,
      8,
      gsaxPos ? "rgba(74, 222, 128, 0.14)" : "rgba(242, 100, 100, 0.14)",
      gsaxPos ? "rgba(74, 222, 128, 0.45)" : "rgba(242, 100, 100, 0.45)",
      1
    );
    ctx.fillStyle = "#A0A0A0";
    ctx.font = `700 10px ${FONT_MONO}`;
    ctx.textAlign = "center";
    ctx.fillText("GSAx", badgeX + badgeW / 2, gy + 33);
    ctx.fillStyle = gsaxPos ? "#4ADE80" : "#F26464";
    ctx.font = `700 28px ${FONT_DISPLAY}`;
    ctx.fillText(fmtSigned(g.gsax, 2), badgeX + badgeW / 2, gy + 61);
    ctx.textAlign = "left";
  });

  // Right Bottom Panel: Three Stars of the Game
  const sY = bodyY + gH + 22;
  const sH = bodyH - gH - 22;
  fillStrokeBox(ctx, rightPanX, sY, rightPanW, sH, 14, "#101010", "rgba(255, 184, 28, 0.24)", 1);
  ctx.fillStyle = "#FFB81C";
  ctx.font = `800 15px ${FONT_MONO}`;
  ctx.fillText("THREE STARS OF THE GAME", rightPanX + 24, sY + 34);

  payload.stars.slice(0, 3).forEach((st, idx) => {
    const sy = sY + 52 + idx * 68;
    fillStrokeBox(ctx, rightPanX + 20, sy, rightPanW - 40, 58, 9, "#080808", "rgba(255, 255, 255, 0.08)", 1);

    fillStrokeBox(ctx, rightPanX + 32, sy + 11, 44, 36, 7, "rgba(255, 184, 28, 0.16)", "rgba(255, 184, 28, 0.42)", 1);
    ctx.fillStyle = "#FFB81C";
    ctx.font = `800 18px ${FONT_MONO}`;
    ctx.textAlign = "center";
    ctx.fillText(`${st.rank}\u2605`, rightPanX + 54, sy + 35);
    ctx.textAlign = "left";

    ctx.fillStyle = "#FFFFFF";
    ctx.font = `700 19px ${FONT_SANS}`;
    const swTxt = st.sweater != null ? ` #${st.sweater}` : "";
    ctx.fillText(truncateText(ctx, `${st.name}${swTxt}`, 350), rightPanX + 92, sy + 28);

    ctx.fillStyle = "#9A9A9A";
    ctx.font = `600 13px ${FONT_MONO}`;
    ctx.fillText(st.team, rightPanX + 92, sy + 48);

    ctx.fillStyle = "#FFB81C";
    ctx.font = `700 16px ${FONT_MONO}`;
    ctx.textAlign = "right";
    ctx.fillText(truncateText(ctx, st.line, 260), rightPanX + rightPanW - 36, sy + 35);
    ctx.textAlign = "left";
  });

  // Footer
  ctx.fillStyle = "rgba(255, 255, 255, 0.10)";
  ctx.fillRect(54, H - 56, W - 108, 1);
  ctx.fillStyle = "#969696";
  ctx.font = `600 14px ${FONT_MONO}`;
  ctx.fillText("FLAZCO  \u00b7  Boston Bruins & NHL Analytics OS  \u00b7  xG / GSAx Postgame Engine", 54, H - 26);
  ctx.fillStyle = "#FFB81C";
  ctx.textAlign = "right";
  ctx.fillText("@florianazcon  \u00b7  #NHLBruins  #Flazco", W - 54, H - 26);
  ctx.textAlign = "left";

  const cleanDate = payload.gameDate.replace(/[^0-9-]+/g, "") || "game";
  triggerDownload(
    canvas,
    `flazco_postgame_${payload.leftTeam.abbrev.toLowerCase()}_${payload.rightTeam.abbrev.toLowerCase()}_${cleanDate}.png`
  );
}
