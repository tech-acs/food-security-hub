"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";

const W = 132;
const H = 34;
const PAD = 3;

/** A miniature trend for a summary card: one line, the interval as a light band where one is published, and the
 * latest point marked. Decorative for assistive technology apart from its text label, which gives the first and
 * latest values in words (the card states the latest value and the full chart sits further down the page). */
export function Sparkline({ pts, label }: { pts: { y: number; v: number; lo?: number; hi?: number }[]; label: string }) {
  if (pts.length < 2) return null;
  const xs = pts.map((p) => p.y);
  const vs = pts.flatMap((p) => [p.v, p.lo ?? p.v, p.hi ?? p.v]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const lo = Math.min(0, ...vs), hi = Math.max(...vs) || 1;
  const x = (y: number) => PAD + ((y - x0) / Math.max(1, x1 - x0)) * (W - 2 * PAD);
  const yy = (v: number) => H - PAD - ((v - lo) / Math.max(1e-9, hi - lo)) * (H - 2 * PAD);
  const band = pts.filter((p) => p.lo !== undefined && p.hi !== undefined);
  const last = pts.at(-1)!;
  return (
    <svg className="m1-spark" viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label}>
      {band.length >= 2 ? (
        <path className="m1-spark__band" d={`M${band.map((p) => `${x(p.y)},${yy(p.hi!)}`).join("L")}L${[...band].reverse().map((p) => `${x(p.y)},${yy(p.lo!)}`).join("L")}Z`} />
      ) : null}
      <path className="m1-spark__line" d={`M${pts.map((p) => `${x(p.y)},${yy(p.v)}`).join("L")}`} />
      <circle className="m1-spark__dot" cx={x(last.y)} cy={yy(last.v)} r={3} />
    </svg>
  );
}

/** A small "i" button that shows a note on hover, focus or click (Escape closes it). The note is also the button's
 * accessible description, so screen readers get it without opening anything. */
export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  const id = useId().replace(/:/g, "");
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  return (
    <span className="m1-info" ref={ref} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        className="m1-info__btn"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={`${id}-n`}
        onClick={() => setOpen(true)} // a tap also sends hover and focus: a toggle would close it at once
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
        }}
      >
        i
      </button>
      <span id={`${id}-n`} role="tooltip" className={`m1-info__pop${open ? " m1-info__pop--open" : ""}`}>
        {children}
      </span>
    </span>
  );
}
