"use client";

import { useState } from "react";
import { fmtInt, fmtMonth, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import { ApiError, Loading, useApi } from "./common";
import type { Bar, UserAnalytics as Analytics } from "./types";

type Tip = { x: number; y: number; text: string } | null;

/** A card holding one single-series chart, its hover tooltip and a table view. */
function Card({
  title,
  sub,
  rows,
  children,
  tip,
}: {
  title: string;
  sub?: string;
  rows: [string, string][];
  children: React.ReactNode;
  tip: Tip;
}) {
  const { t } = useI18n();
  return (
    <figure className="an-card">
      <h4>{title}</h4>
      {sub ? <p className="chart__sub small muted">{sub}</p> : null}
      {children}
      {tip ? (
        <div className="an-tooltip" style={{ left: tip.x, top: tip.y }} role="presentation">
          {tip.text}
        </div>
      ) : null}
      <details>
        <summary>{t("con.an.table")}</summary>
        <table className="data data--compact">
          <tbody>
            {rows.map(([k, v], i) => (
              <tr key={i}>
                <th scope="row">{k}</th>
                <td>{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

/** Horizontal bars, one hue, value at the tip; "Not stated" always kept as its own bar. */
function HBars({ title, sub, bars, label, fmt }: { title: string; sub?: string; bars: Bar[]; label: (k: string | null) => string; fmt?: (n: number) => string }) {
  const { locale } = useI18n();
  const [tip, setTip] = useState<Tip>(null);
  const max = Math.max(1, ...bars.map((b) => b.count));
  const show = fmt ?? ((n: number) => fmtInt(n, locale));
  return (
    <Card title={title} sub={sub} tip={tip} rows={bars.map((b) => [label(b.key), show(b.count)])}>
      <ul className="an-hbars" onMouseLeave={() => setTip(null)}>
        {bars.map((b, i) => (
          <li key={`${b.key}-${i}`} className="an-hbar">
            <span className={`an-hbar__label${b.key === null ? " an-hbar__label--none" : ""}`} title={label(b.key)}>
              {label(b.key)}
            </span>
            <span
              className="an-hbar__track"
              onMouseMove={(e) => {
                const card = (e.currentTarget.closest(".an-card") as HTMLElement).getBoundingClientRect();
                setTip({ x: e.clientX - card.left + 12, y: e.clientY - card.top + 12, text: `${label(b.key)}: ${show(b.count)}` });
              }}
            >
              <span className={`an-hbar__bar${b.count === 0 ? " an-hbar__bar--zero" : ""}`} style={{ width: `${(b.count / max) * 85}%` }} />
              <span className="an-hbar__value">{show(b.count)}</span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Registrations per month: columns from one baseline; labels only on the peak and the latest month. */
function Columns({ data }: { data: { month: string; count: number }[] }) {
  const { locale, t } = useI18n();
  const [tip, setTip] = useState<Tip>(null);
  const W = 360;
  const H = 150;
  const pad = { l: 4, r: 4, t: 16, b: 22 };
  const band = (W - pad.l - pad.r) / data.length;
  const bw = Math.min(24, band - 4);
  const max = Math.max(1, ...data.map((d) => d.count));
  const peak = data.reduce((a, d, i) => (d.count > data[a].count ? i : a), 0);
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const base = H - pad.b;
  const label = (m: string) => fmtMonth(`${m}-01`, locale);
  return (
    <Card title={t("con.an.registrations")} sub={t("con.an.registrationsSub")} tip={tip} rows={data.map((d) => [label(d.month), fmtInt(d.count, locale)])}>
      <svg className="an-cols" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("con.an.registrations")} onMouseLeave={() => setTip(null)}>
        <line className="an-axis" x1={pad.l} x2={W - pad.r} y1={base} y2={base} />
        {data.map((d, i) => {
          const cx = pad.l + band * i + band / 2;
          const top = y(d.count);
          const h = base - top;
          const r = Math.min(4, h);
          // 4px rounded data end, square at the baseline
          const path =
            h <= 0
              ? ""
              : `M${cx - bw / 2},${base} V${top + r} Q${cx - bw / 2},${top} ${cx - bw / 2 + r},${top} H${cx + bw / 2 - r} Q${cx + bw / 2},${top} ${cx + bw / 2},${top + r} V${base} Z`;
          return (
            <g key={d.month}>
              <rect
                className="an-col-hit"
                x={pad.l + band * i}
                y={pad.t}
                width={band}
                height={base - pad.t}
                onMouseMove={(e) => {
                  const card = ((e.currentTarget as SVGElement).closest(".an-card") as HTMLElement).getBoundingClientRect();
                  setTip({ x: e.clientX - card.left + 12, y: e.clientY - card.top + 12, text: `${label(d.month)}: ${fmtInt(d.count, locale)}` });
                }}
              />
              {path ? <path className="an-col" d={path} /> : null}
              {(i === peak || i === data.length - 1) && d.count > 0 ? (
                <text className="an-label" x={cx} y={top - 4} textAnchor="middle">
                  {fmtInt(d.count, locale)}
                </text>
              ) : null}
              {i % 3 === 2 || i === 0 ? (
                <text x={cx} y={H - 6} textAnchor="middle">
                  {label(d.month)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </Card>
  );
}

const TILES: [keyof Analytics["tiles"], MessageKey, MessageKey | null][] = [
  ["registered", "con.an.t.registered", null],
  ["active_status", "con.an.t.active", "con.an.t.activeMeta"],
  ["pending", "con.an.t.pending", "con.an.t.pendingMeta"],
  ["admins", "con.an.t.admins", null],
  ["signed_in_30d", "con.an.t.signedIn", null],
];

/** Registered-user analytics (admin only; self-stated profile fields, never inferred). */
export function UserAnalyticsPanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<Analytics>("/api/v1/admin/analytics/users", token);
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const a = q.data.data;
  const notStated = t("con.an.notStated");
  const plain = (k: string | null) => k ?? notStated;
  const top = (bars: Bar[], n = 10): Bar[] => {
    const stated = bars.filter((b) => b.key !== null);
    const none = bars.filter((b) => b.key === null);
    const rest = stated.slice(n).reduce((s, b) => s + b.count, 0);
    return [...stated.slice(0, n), ...(rest ? [{ key: t("con.an.other"), count: rest }] : []), ...none];
  };
  return (
    <section aria-labelledby="an-title" className="adm-section">
      <h2 id="an-title">{t("con.an.title")}</h2>
      <p className="muted small">{t("con.an.intro")}</p>
      <div className="stat-grid stat-grid--small">
        {TILES.map(([k, label, meta]) => (
          <div className="stat stat--compact" key={k}>
            <div className="stat__value">{fmtInt(a.tiles[k], locale)}</div>
            <p className="stat__label">{t(label)}</p>
            {meta ? (
              <p className="stat__meta">
                {k === "pending" ? `${fmtInt(a.tiles.pending_confirmed, locale)} ${t(meta)}` : t(meta)}
              </p>
            ) : null}
          </div>
        ))}
      </div>
      <div className="an-grid">
        <Columns data={a.registrations_by_month} />
        <HBars
          title={t("con.an.recency")}
          bars={a.sign_in_recency}
          label={(k) => t(`con.an.rec.${k}` as MessageKey)}
        />
        <HBars
          title={t("con.an.completeness")}
          sub={t("con.an.completenessSub")}
          bars={a.profile_completeness.map((c) => ({ key: c.field, count: Math.round(c.share * 1000) / 10 }))}
          label={(k) => t(`con.an.field.${k}` as MessageKey)}
          fmt={(n) => `${fmtNumber(n, locale, 0)} %`}
        />
        <HBars title={t("con.an.countries")} bars={top(a.countries)} label={plain} />
        <HBars title={t("con.an.gender")} bars={a.gender} label={(k) => (k ? t(`con.an.g.${k}` as MessageKey) : notStated)} />
        <HBars title={t("con.an.roles")} bars={a.roles} label={(k) => k ?? notStated} />
        <HBars title={t("con.an.orgs")} bars={a.organizations} label={plain} />
      </div>
    </section>
  );
}
