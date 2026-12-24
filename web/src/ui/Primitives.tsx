import type { ReactNode } from "react";

export type FzTone = "default" | "gold" | "brown" | "pos" | "neg";

export interface FzKpiItem {
  label: string;
  value: string | number;
  sub?: string;
  tone?: FzTone;
  highlight?: boolean;
}

export function FzKpiStrip({ items, columns }: { items: FzKpiItem[]; columns?: number }) {
  const cols = columns ?? items.length;
  return (
    <div
      className="fz-kpi-strip"
      style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
    >
      {items.map((it) => (
        <div key={it.label} className={`fz-kpi-card ${it.highlight ? "highlight" : ""}`}>
          <span className="fz-kpi-lbl">{it.label}</span>
          <strong className={`fz-kpi-val ${it.tone && it.tone !== "default" ? `tone-${it.tone}` : ""}`}>
            {it.value}
          </strong>
          {it.sub && <span className="fz-kpi-sub">{it.sub}</span>}
        </div>
      ))}
    </div>
  );
}

export function FzPanel({
  kicker,
  title,
  subtitle,
  right,
  accent = "default",
  flush = false,
  className = "",
  children,
}: {
  kicker?: string;
  title?: string;
  subtitle?: string;
  right?: ReactNode;
  accent?: "default" | "gold" | "brown";
  flush?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const accentCls = accent !== "default" ? `accent-${accent}` : "";
  const hasHeader = Boolean(kicker || title || subtitle || right);
  return (
    <section className={`fz-panel ${accentCls} ${className}`.trim()}>
      {hasHeader && (
        <div className="fz-panel-head">
          <div className="fz-panel-head-left">
            {kicker && <span className="fz-kicker">{kicker}</span>}
            {title && <h3 className="fz-panel-title">{title}</h3>}
            {subtitle && <span className="fz-panel-sub">{subtitle}</span>}
          </div>
          {right && <div>{right}</div>}
        </div>
      )}
      <div className={`fz-panel-body ${flush ? "flush" : ""}`}>{children}</div>
    </section>
  );
}

export function FzSegmented<T extends string>({
  options,
  value,
  onChange,
  size = "md",
}: {
  options: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (next: T) => void;
  size?: "sm" | "md";
}) {
  return (
    <div className={`fz-seg ${size === "sm" ? "sm" : ""}`} role="tablist">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          role="tab"
          aria-selected={value === opt.value}
          className={`fz-seg-btn ${value === opt.value ? "active" : ""}`}
          onClick={() => onChange(opt.value)}
        >
          <span>{opt.label}</span>
          {opt.count != null && <span className="fz-seg-cnt">{opt.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function FzBadge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "gold" | "brown" | "pos" | "neg" | "solid";
}) {
  return <span className={`fz-badge ${tone}`}>{children}</span>;
}

export function FzProbBar({
  leftPct,
  leftColor = "#FFB81C",
  rightColor = "#555555",
  height = 6,
}: {
  leftPct: number;
  leftColor?: string;
  rightColor?: string;
  height?: number;
}) {
  const clamped = Math.max(0, Math.min(100, leftPct));
  return (
    <div className="fz-prob-track" style={{ height }}>
      <div style={{ width: `${clamped}%`, background: leftColor, transition: "width 0.25s ease" }} />
      <div style={{ width: `${100 - clamped}%`, background: rightColor, transition: "width 0.25s ease" }} />
    </div>
  );
}

export function FzEmptyState({ title, detail }: { title: string; detail?: string }) {
  return (
    <div className="fz-empty">
      <div className="fz-empty-title">{title}</div>
      {detail && <div className="fz-empty-detail">{detail}</div>}
    </div>
  );
}
