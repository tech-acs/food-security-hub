"use client";

import { useId, useState } from "react";
import type { M1Pt } from "@/lib/m1";
import { useI18n } from "@/components/Providers";
import { TableTwin, Tip, useWidth, zeroDomain } from "./chartKit";

export interface TrendSeries {
  key: string;
  label: string;
  /** line: an annual series (breaks over a gap of more than a year); points: survey estimates, never joined. */
  kind: "line" | "points";
  /** Categorical slot, in fixed order: 1, 2, 3. */
  slot: 1 | 2 | 3;
  pts: M1Pt[];
}

const H = 230;
const M = { top: 12, right: 70, bottom: 30, left: 44 };

/**
 * One measure family over time on one zero-based axis: annual lines (with a confidence band when the source gives
 * bounds), survey points (with whiskers), optional reference thresholds. Crosshair and tooltip on pointer and
 * keyboard; a legend for two series or more; a table twin underneath.
 */
export function TrendChart({
  title,
  series,
  fmt,
  thresholds = [],
  note,
}: {
  title: string;
  series: TrendSeries[];
  fmt: (v: number, p?: M1Pt) => string;
  thresholds?: { v: number; label: string }[];
  note?: string;
}) {
  const { t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const shown = series.filter((s) => s.pts.length);
  const years = [...new Set(shown.flatMap((s) => s.pts.map((p) => p.y)))].sort((a, b) => a - b);
  if (!shown.length) {
    return (
      <figure className="chart m1-chart">
        <figcaption className="chart__title">{title}</figcaption>
        <p className="small muted">{t("m1.ch.noData")}</p>
      </figure>
    );
  }
  const y0 = years[0] - 0.5, y1 = years[years.length - 1] + 0.5;
  const top = Math.max(...shown.flatMap((s) => s.pts.map((p) => p.hi ?? p.v)), ...thresholds.map((x) => x.v * 1.08));
  const dom = zeroDomain(top);
  const iw = Math.max(120, W - M.left - M.right), ih = H - M.top - M.bottom;
  const x = (y: number) => M.left + ((y - y0) / (y1 - y0)) * iw;
  const yy = (v: number) => M.top + ih - (v / dom.hi) * ih;
  const span = years[years.length - 1] - years[0];
  const fit = Math.max(2, Math.floor(iw / 56));
  const step = [1, 2, 5, 10, 20].find((s) => span / s <= fit) ?? 25;
  const xTicks: number[] = [];
  for (let y = Math.ceil(years[0] / step) * step; y <= years[years.length - 1]; y += step) xTicks.push(y);
  if (!xTicks.length) xTicks.push(years[0]);
  const odd = (p: M1Pt) => (p.f ?? []).includes("below_threshold");
  const active = hover === null ? null : years[hover];

  const segments = (pts: M1Pt[]) => {
    const out: M1Pt[][] = [];
    for (const p of pts) {
      const cur = out.at(-1);
      if (cur && p.y - cur[cur.length - 1].y <= 1) cur.push(p);
      else out.push([p]);
    }
    return out;
  };
  const onKey = (e: React.KeyboardEvent) => {
    const n = years.length;
    if (e.key === "ArrowRight") setHover((h) => (h === null ? 0 : Math.min(n - 1, h + 1)));
    else if (e.key === "ArrowLeft") setHover((h) => (h === null ? n - 1 : Math.max(0, h - 1)));
    else if (e.key === "Home") setHover(0);
    else if (e.key === "End") setHover(n - 1);
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };
  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
    const px = e.clientX - box.left;
    let best = 0;
    years.forEach((y, i) => {
      if (Math.abs(x(y) - px) < Math.abs(x(years[best]) - px)) best = i;
    });
    setHover(best);
  };

  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      {shown.length > 1 ? (
        <ul className="chart__legend m1-legend" aria-label={title}>
          {shown.map((s) => (
            <li key={s.key}>
              <svg width="22" height="12" aria-hidden="true">
                {s.kind === "line" ? (
                  <line x1="1" x2="21" y1="6" y2="6" className={`m1-line m1-c${s.slot}`} />
                ) : (
                  <circle cx="11" cy="6" r="4.5" className={`m1-dot m1-c${s.slot}`} />
                )}
              </svg>
              {s.label}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="chart__plot" ref={wrap} tabIndex={0} role="group" onKeyDown={onKey} onBlur={() => setHover(null)} aria-label={`${title}. ${t("m1.ch.keys")}`}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          {dom.ticks.map((v) => (
            <g key={v}>
              <line className="gridline" x1={M.left} x2={M.left + iw} y1={yy(v)} y2={yy(v)} />
              <text className="axis-text" x={M.left - 6} y={yy(v) + 4} textAnchor="end">
                {fmt(v)}
              </text>
            </g>
          ))}
          {xTicks.map((y) => (
            <text key={y} className="axis-text" x={x(y)} y={H - 10} textAnchor="middle">
              {y}
            </text>
          ))}
          {thresholds.map((th) => (
            <g key={th.v}>
              <line className="m1-threshold" x1={M.left} x2={M.left + iw} y1={yy(th.v)} y2={yy(th.v)} />
              <text className="axis-text" x={M.left + iw + 4} y={yy(th.v) + 4}>
                {th.label}
              </text>
            </g>
          ))}
          {shown.map((s) =>
            s.kind === "line" ? (
              <g key={s.key}>
                {segments(s.pts).map((seg, i) => {
                  const band = seg.every((p) => p.lo !== undefined && p.hi !== undefined) && seg.length > 1;
                  return (
                    <g key={i}>
                      {band ? (
                        <path
                          className={`m1-band m1-c${s.slot}`}
                          d={`M${seg.map((p) => `${x(p.y)},${yy(p.hi!)}`).join("L")}L${[...seg].reverse().map((p) => `${x(p.y)},${yy(p.lo!)}`).join("L")}Z`}
                        />
                      ) : null}
                      {seg.length > 1 ? (
                        <path className={`m1-line m1-c${s.slot}`} d={`M${seg.map((p) => `${x(p.y)},${yy(p.v)}`).join("L")}`} />
                      ) : (
                        <circle className={`m1-dot m1-c${s.slot}`} cx={x(seg[0].y)} cy={yy(seg[0].v)} r={4.5} />
                      )}
                    </g>
                  );
                })}
                {s.pts.map((p, i) =>
                  odd(p) || p.y === active ? (
                    <circle key={i} className={`m1-dot m1-c${s.slot}${odd(p) && p.y !== active ? " m1-dot--hollow" : ""}`} cx={x(p.y)} cy={yy(p.v)} r={4.5} />
                  ) : null,
                )}
              </g>
            ) : (
              <g key={s.key}>
                {s.pts.map((p, i) => (
                  <g key={i}>
                    {p.lo !== undefined && p.hi !== undefined ? <line className={`m1-whisker m1-c${s.slot}`} x1={x(p.y)} x2={x(p.y)} y1={yy(p.lo)} y2={yy(p.hi)} /> : null}
                    <circle className={`m1-dot m1-c${s.slot}`} cx={x(p.y)} cy={yy(p.v)} r={p.y === active ? 6 : 4.5} />
                  </g>
                ))}
              </g>
            ),
          )}
          {active !== null ? <line className="crosshair" x1={x(active)} x2={x(active)} y1={M.top} y2={M.top + ih} /> : null}
          <rect
            x={M.left}
            y={M.top}
            width={iw}
            height={ih}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
            onPointerDown={onMove}
          />
        </svg>
        {active !== null ? (
          <Tip x={x(active)} y={M.top} width={W}>
            <div className="chart__tooltip-value">{active}</div>
            {shown.map((s) => {
              const p = s.pts.filter((q) => q.y === active).at(-1);
              return (
                <div key={s.key}>
                  <span className={`chart__tooltip-key m1-key m1-k${s.slot}`} />
                  {s.label}: <strong>{p ? fmt(p.v, p) : "–"}</strong>
                  {p && p.p !== String(p.y) ? <span className="muted"> ({p.p})</span> : null}
                  {p && p.lo !== undefined && p.hi !== undefined ? (
                    <span className="muted">
                      {" "}
                      [{fmt(p.lo)}–{fmt(p.hi)}]
                    </span>
                  ) : null}
                </div>
              );
            })}
          </Tip>
        ) : null}
      </div>
      {note ? <p className="small muted m1-note">{note}</p> : null}
      <TableTwin summary={t("m1.ch.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("m1.ch.year")}</th>
              {shown.map((s) => (
                <th key={s.key} scope="col">
                  {s.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...years].reverse().map((y) => (
              <tr key={y}>
                <th scope="row">{y}</th>
                {shown.map((s) => {
                  const p = s.pts.filter((q) => q.y === y).at(-1);
                  return (
                    <td key={s.key}>
                      {p ? fmt(p.v, p) : "–"}
                      {p && p.p !== String(p.y) ? <span className="small muted"> ({p.p})</span> : null}
                      {p && p.lo !== undefined && p.hi !== undefined ? (
                        <span className="small muted">
                          {" "}
                          [{fmt(p.lo)}–{fmt(p.hi)}] {t("m1.ch.ci")}
                        </span>
                      ) : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}
