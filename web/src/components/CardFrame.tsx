import { BRAND } from "../config/brand";
import type { CSSProperties, ReactNode } from "react";

export type CanvasFormat = "full" | "4x3" | "4x5";

interface MetaItem {
  label: string;
  value: string;
}

interface CardFrameProps {
  kicker: string;
  title: string;
  subtitle: string;
  format: CanvasFormat;
  meta: MetaItem[];
  updatedUtc: string;
  accentColor?: string;
  rightSlot?: ReactNode;
  controls?: ReactNode;
  children: ReactNode;
}

export function CardFrame({
  kicker,
  title,
  subtitle,
  format,
  meta,
  updatedUtc,
  accentColor = "#f43f5e",
  rightSlot,
  controls,
  children,
}: CardFrameProps) {
  const fmtClass = format === "full" ? "" : `fmt-${format}`;
  const dateShort = updatedUtc ? updatedUtc.slice(0, 16).replace("T", " ") + " UTC" : "";

  return (
    <div className={`canvas-wrapper ${fmtClass}`}>
      {controls && <div className="studio-controls-bar">{controls}</div>}

      <article
        id="export-card"
        className={`broadcast-card ${fmtClass}`}
        style={{ "--team-accent": accentColor } as CSSProperties}
      >
        <div className="bc-accent-bar" />

        <header className="bc-header">
          <div>
            <div className="bc-kicker">{kicker}</div>
            <h1 className="bc-title">{title}</h1>
            <p className="bc-subtitle">{subtitle}</p>
          </div>
          {rightSlot && <div className="bc-right-slot">{rightSlot}</div>}
        </header>

        <div className="bc-ribbon">
          {meta.map((m) => (
            <div className="bc-meta-cell" key={m.label}>
              <span className="bc-meta-label">{m.label}</span>
              <span className="bc-meta-val">{m.value}</span>
            </div>
          ))}
        </div>

        <section className="bc-body">{children}</section>

        <footer className="bc-footer">
          <span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><img src={BRAND.logoCutout} alt="FLAZCO" style={{ height: 30, width: "auto", objectFit: "contain", borderRadius: 0, border: "none", background: "transparent", boxShadow: "none", padding: 0, display: "block", flexShrink: 0 }} /><strong>{BRAND.cardSignature}</strong></span> · {BRAND.engineVersion} ENGINE (5v5 xG V3.2 · RIDGE RAPM · 10K MONTE CARLO)</span>
          <span>UPDATED {dateShort}</span>
        </footer>
      </article>
    </div>
  );
}