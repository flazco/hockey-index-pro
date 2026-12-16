import { useState } from "react";

interface BrandFooterProps {
  rightLabel: string;
  updatedUtc: string;
}

export function BrandFooter({ rightLabel, updatedUtc }: BrandFooterProps) {
  const [logoError, setLogoError] = useState(false);
  const dateShort = updatedUtc ? updatedUtc.slice(0, 16).replace("T", " ") + " UTC" : "";

  return (
    <footer className="hi-footer">
      <div className="hi-footer-brand">
        {!logoError ? (
          <img
            className="hi-footer-logo"
            src="/brand/Hockey-Index_LogoWB.png"
            alt="Hockey Index PRO"
            onError={() => setLogoError(true)}
          />
        ) : (
          <span className="hi-footer-monogram" aria-hidden="true">
            HI
          </span>
        )}
        <span className="hi-footer-title">HOCKEY INDEX</span>
        <span className="hi-footer-pro">PRO</span>
        <span className="hi-footer-sep">·</span>
        <span className="hi-footer-handle">@HOCKEYINDEX</span>
      </div>

      <div className="hi-footer-meta">
        <span>{rightLabel}</span>
        {dateShort && (
          <>
            <span className="hi-footer-sep">·</span>
            <span>{dateShort}</span>
          </>
        )}
      </div>
    </footer>
  );
}