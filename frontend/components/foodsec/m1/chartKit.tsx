"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/** Width of an element, followed as it resizes (charts draw at their real size, so text stays crisp). */
export function useWidth<T extends HTMLElement>(initial = 640): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((es) => {
      const cw = Math.round(es[0].contentRect.width);
      if (cw > 0) setW(cw);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

function niceStep(range: number, count: number): number {
  const raw = range / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
  const n = raw / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
}

/** A zero-based axis up to a round number above `max`, with about `count` ticks. */
export function zeroDomain(max: number, count = 4): { hi: number; ticks: number[] } {
  const m = max > 0 ? max : 1;
  const step = niceStep(m, count);
  const hi = Math.ceil(m / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= hi + step / 2; v += step) ticks.push(Number(v.toPrecision(12)));
  return { hi, ticks };
}

/** A bar whose data end (right, or top) is rounded 4px and whose baseline end is square. */
export function barPath(x: number, y: number, w: number, h: number, dir: "right" | "up", r = 4): string {
  if (w <= 0 || h <= 0) return "";
  if (dir === "right") {
    const rr = Math.min(r, w, h / 2);
    return `M${x},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h - rr}Q${x + w},${y + h} ${x + w - rr},${y + h}H${x}Z`;
  }
  const rr = Math.min(r, h, w / 2);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}

/** Tooltip box placed inside a positioned wrapper, kept on screen. */
export function Tip({ x, y, width, children }: { x: number; y: number; width: number; children: ReactNode }) {
  const left = Math.max(4, Math.min(x + 14, width - 240));
  return (
    <div className="chart__tooltip" style={{ left, top: Math.max(0, y) }} aria-hidden="true">
      {children}
    </div>
  );
}

/** A "show as table" twin under a chart. */
export function TableTwin({ summary, children, open = false }: { summary: string; children: ReactNode; open?: boolean }) {
  return (
    <details className="m1-twin" open={open}>
      <summary className="small">{summary}</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={summary}>
        {children}
      </div>
    </details>
  );
}

/** Offer a CSV for download, built in the browser from the values shown. */
export function CsvButton({ name, csv, label }: { name: string; csv: () => string; label: string }) {
  return (
    <button
      type="button"
      className="btn btn--secondary btn--small"
      onClick={() => {
        const url = URL.createObjectURL(new Blob([csv()], { type: "text/csv;charset=utf-8" }));
        const a = document.createElement("a");
        a.href = url;
        a.download = name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }}
    >
      {label}
    </button>
  );
}
