"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { PUBLIC_API_BASE } from "@/lib/api";
import { fmtInt, fmtMonth, fmtNumber } from "@/lib/format";
import type { Locale, MessageKey } from "@/lib/i18n";
import { boundsOf, fewsCurrent, fewsRangeEnds, fill, mergeFewsMaps } from "@/lib/m1";
import { TableTwin, Tip, useWidth, zeroDomain } from "./chartKit";

interface Zone {
  phase: number;
  assistance: boolean;
  d: string;
}
interface Scenario {
  scenario: "current" | "near_term" | "medium_term";
  period_start: string;
  period_end: string;
  ended: boolean;
  highest_phase: number;
  /** Null when the answer leaves this map's outlines out: they are loaded when the reader chooses it. */
  zones: Zone[] | null;
  settlements: (Zone & { points: [number, number][] })[] | null;
}
type Maps = { reporting_date: string; scenarios: Scenario[] };
interface People {
  month: string;
  scenario: "current" | "most_likely";
  low: number;
  high: number | null;
}
interface Fews {
  maps: Maps | null;
  people: People[];
  people_ended: boolean;
}

/** A published range in words: "500,000 – 750,000", "15,000,000 or more", "Under 100,000". */
export function fewsRangeText(r: { low: number; high: number | null }, locale: Locale, t: (k: MessageKey) => string): string {
  const { low, high } = fewsRangeEnds(r);
  if (high === null) return fill(t("m1.fw.over"), { v: fmtInt(low, locale) });
  return low === 0 ? fill(t("m1.fw.under"), { v: fmtInt(high, locale) }) : `${fmtInt(low, locale)} – ${fmtInt(high, locale)}`;
}

const H = 230;
const M = { top: 12, right: 12, bottom: 40, left: 56 };

/** One answer with the outlines of one map: they are nearly all of its size. An API that does not know `scenario` sends all. */
const load = (iso3: string, scenario: string): Promise<Fews> =>
  fetch(`${PUBLIC_API_BASE}/api/v1/food-security/${encodeURIComponent(iso3)}/fews-net?scenario=${scenario}`).then((r) => (r.ok ? (r.json() as Promise<Fews>) : Promise.reject(new Error(String(r.status)))));

/** FEWS NET's own assessment for the country: its phase maps and its monthly population ranges. An analyst's view beside
 * CH/IPC, in a section of its own: nothing here feeds the page's other figures. The zones are clipped to the UN outline
 * and the borders are the UN lines. `currentOnly` (Module 1) leaves the near and medium term to Module 7. */
export function FewsNet({ iso3, name, currentOnly = false }: { iso3: string; name: string; currentOnly?: boolean }) {
  const { t } = useI18n();
  const [got, setGot] = useState<{ iso3: string; data?: Fews } | null>(null);
  useEffect(() => {
    let live = true;
    load(iso3, currentOnly ? "current" : "shown").then(
      (data) => live && setGot({ iso3, data: currentOnly ? fewsCurrent(data, new Date().toISOString()) : data }),
      () => live && setGot({ iso3 }),
    );
    return () => {
      live = false;
    };
  }, [iso3, currentOnly]);
  const cur = got?.iso3 === iso3 ? got : null;
  const d = cur?.data;
  return (
    <div className={`m1-sn${currentOnly ? " m1-anchor" : ""}`} id="m1-fews-net">
      <h3>{fill(t("m1.fw.title"), { country: name })}</h3>
      {!cur ? (
        <p className="small muted">{t("m1.fw.loading")}</p>
      ) : !d ? (
        <p className="small muted">{t("m1.fw.failed")}</p>
      ) : !d.maps && !d.people.length ? (
        <p className="small m1-gap-note">{fill(t("m1.fw.none"), { country: name })}</p>
      ) : (
        <>
          <p className="small m1-layer-warn" role="note">
            {t("m1.fw.rule")}
          </p>
          {d.maps ? <PhaseMap key={iso3} iso3={iso3} name={name} maps={d.maps} /> : <p className="small">{t(currentOnly ? "m1.fw.leadNoMap" : "m1.fw.noMap")}</p>}
          {d.people.length ? <Ranges name={name} people={d.people} ended={d.people_ended} /> : <p className="small">{t("m1.fw.noPeople")}</p>}
          <p className="small muted">{t("m1.fw.source")}</p>
        </>
      )}
      {currentOnly ? (
        <p className="small">
          <Link href={`/modules/M7?country=${iso3}#m1-fews-net`}>{t("m1.fw.toM7")}</Link>
        </p>
      ) : null}
    </div>
  );
}

function PhaseMap({ iso3, name, maps: first }: { iso3: string; name: string; maps: Maps }) {
  const { t, locale } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [maps, setMaps] = useState(first);
  // the map the answer came with: the one running today, else the last one
  const [shown, setShown] = useState(() => {
    const drawn = first.scenarios.filter((s) => s.zones);
    return (drawn.find((s) => !s.ended) ?? drawn[drawn.length - 1] ?? first.scenarios[0]).scenario;
  });
  // the map asked for and not here yet: the one on screen stays, under its own title, until it arrives
  const [wait, setWait] = useState<{ scenario: Scenario["scenario"]; failed?: boolean } | null>(null);
  const asked = useRef<string | null>(null);
  const choose = (x: Scenario) => {
    asked.current = x.scenario;
    if (x.zones) {
      setWait(null);
      setShown(x.scenario);
      return;
    }
    setWait({ scenario: x.scenario });
    load(iso3, x.scenario).then(
      (d) => {
        const got = d.maps && mergeFewsMaps(maps, d.maps);
        const ok = got?.scenarios.some((s) => s.scenario === x.scenario && s.zones);
        if (ok) setMaps((m) => mergeFewsMaps(m, d.maps!));
        if (asked.current !== x.scenario) return; // another map was chosen meanwhile
        setWait(ok ? null : { scenario: x.scenario, failed: true });
        if (ok) setShown(x.scenario);
      },
      () => asked.current === x.scenario && setWait({ scenario: x.scenario, failed: true }),
    );
  };
  const outline = G.countries[iso3]?.d ?? "";
  const vb = useMemo(() => boundsOf([outline]), [outline]);
  const s = maps.scenarios.find((x) => x.scenario === shown) ?? maps.scenarios[0];
  const areas = s.zones ?? [], camps = s.settlements ?? [];
  const span = (x: Scenario) => {
    const a = fmtMonth(x.period_start, locale), b = fmtMonth(x.period_end, locale);
    return a === b ? a : `${a} – ${b}`;
  };
  const ph = (p: number) => t(`m1.ph.${p}` as MessageKey);
  const title = fill(t("m1.fw.mapTitle"), { country: name, period: span(s) });
  // "(!)" marks a phase that already counts food assistance, as on FEWS NET's own maps
  const list = (zs: Zone[]) =>
    [...new Set([...zs].sort((a, b) => a.phase - b.phase || +a.assistance - +b.assistance).map((z) => ph(z.phase) + (z.assistance ? " (!)" : "")))].join(", ");
  const zones = list(areas), sites = list(camps);
  const assisted = [...areas, ...camps].some((z) => z.assistance);
  const r = Math.max(vb[2], vb[3]) * 0.011;
  return (
    <figure className="africa-map m1-map m1-fw" aria-labelledby={`${uid}-h`}>
      <h4 className="m1-map__heading" id={`${uid}-h`}>
        {title}
      </h4>
      {maps.scenarios.length > 1 ? (
      <div className="seg m1-fw__full" role="group" aria-label={t("m1.fw.scenario")}>
        {maps.scenarios.map((x) => (
          <button key={x.scenario} type="button" className="seg__btn" aria-pressed={x.scenario === s.scenario} aria-busy={wait?.scenario === x.scenario && !wait.failed} onClick={() => choose(x)}>
            {t(`m1.fw.s.${x.scenario}` as MessageKey)} · {span(x)}
          </button>
        ))}
      </div>
      ) : null}
      <p className="small muted m1-fw__full" role="status" hidden={!wait}>
        {wait ? t(wait.failed ? "m1.fw.failed" : "m1.fw.loading") : ""}
      </p>
      {s.ended ? <p className="small m1-warn m1-fw__full">{t("m1.fw.ended")}</p> : null}
      <div className="m1-map__wrap">
        <svg viewBox={vb.join(" ")} role="img" aria-labelledby={`${uid}-t`} preserveAspectRatio="xMidYMid meet">
          <title id={`${uid}-t`}>{`${title}. ${fill(t("m1.fw.zones"), { list: zones })}`}</title>
          <defs>
            <clipPath id={`${uid}-c`}>
              <path d={outline} />
            </clipPath>
            <pattern id={`${uid}-n`} width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="3" height="3" className="map-hatch-bg" />
              <line x1="0" y1="0" x2="0" y2="3" className="map-hatch-line" />
            </pattern>
            <pattern id={`${uid}-a`} width="2" height="2" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
              <line x1="0" y1="0" x2="0" y2="2" className="m1-fw__assist" />
            </pattern>
          </defs>
          {Object.entries(G.countries)
            .filter(([c]) => c !== iso3)
            .map(([c, x]) => (
              <path key={c} d={x.d} className="map-other-fill" aria-hidden="true" />
            ))}
          {[...G.others, ...G.undetermined].map((o) => (
            <path key={o.id} d={o.d} className="map-other-fill" aria-hidden="true" />
          ))}
          <path d={outline} fill={`url(#${uid}-n)`} />
          <g clipPath={`url(#${uid}-c)`}>
            {areas.map((z, k) => (
              <g key={k}>
                <path d={z.d} className={`m1-ipc${z.phase}`} fillRule="evenodd" />
                {z.assistance ? <path d={z.d} fill={`url(#${uid}-a)`} fillRule="evenodd" /> : null}
              </g>
            ))}
            {camps.filter((z) => z.d).map((z, k) => (
              <path key={k} d={z.d} className={`m1-ipc${z.phase} m1-fw__site`} fillRule="evenodd" />
            ))}
          </g>
          <UnBoundaryLines />
          {camps.flatMap((z, k) =>
            z.points.map(([x, y], j) => <circle key={`${k}-${j}`} cx={x} cy={y} r={r} className={`m1-ipc${z.phase} m1-fw__site`} />),
          )}
        </svg>
        <p className="small muted m1-map__attrib">{G.disclaimer}</p>
      </div>
      <figcaption className="m1-map__side">
        <ul className="map-legend">
          {[1, 2, 3, 4, 5].map((p) => (
            <li key={p}>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className={`m1-ipc${p}`} />
              </svg>
              {ph(p)}
            </li>
          ))}
          <li>
            <svg width="18" height="12" aria-hidden="true">
              <rect width="18" height="12" rx="2" fill={`url(#${uid}-n)`} />
            </svg>
            {t("m1.fw.unmapped")}
          </li>
          {areas.some((z) => z.assistance) ? (
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className="m1-ipc3" />
                <rect width="18" height="12" rx="2" fill={`url(#${uid}-a)`} />
              </svg>
              {t("m1.fw.assistKey")}
            </li>
          ) : null}
        </ul>
        <p className="small">{fill(t("m1.fw.zones"), { list: zones })}</p>
        {sites ? <p className="small">{fill(t("m1.fw.sites"), { list: sites })}</p> : null}
        {assisted ? <p className="small">{t("m1.fw.assist")}</p> : null}
        <p className="small muted">{fill(t("m1.fw.report"), { month: fmtMonth(maps.reporting_date, locale) })}</p>
      </figcaption>
    </figure>
  );
}

/** "YYYY-MM-01" of a month counted as year × 12 + month (1 to 12). */
const isoMonth = (v: number) => `${Math.floor((v - 1) / 12)}-${String(((v - 1) % 12) + 1).padStart(2, "0")}-01`;

function Ranges({ name, people, ended }: { name: string; people: People[]; ended: boolean }) {
  const { t, locale } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const dom = zeroDomain(Math.max(...people.map((p) => p.high ?? p.low * 1.1)));
  const iw = Math.max(120, W - M.left - M.right), ih = H - M.top - M.bottom;
  // a month is a month wide: those FEWS NET did not publish stay visible as gaps
  const at = people.map((p) => +p.month.slice(0, 4) * 12 + +p.month.slice(5, 7));
  const n = at[at.length - 1] - at[0] + 1;
  const months = Array.from({ length: n }, (_, k) => isoMonth(at[0] + k));
  const band = iw / n, bw = Math.max(3, Math.min(20, band - 2));
  const y = (v: number) => M.top + ih - (v / dom.hi) * ih;
  const short = (v: number) => (v >= 1e6 ? `${fmtNumber(v / 1e6, locale, 1)} M` : v >= 1e3 ? `${fmtNumber(v / 1e3, locale, 0)} k` : fmtInt(v, locale));
  const range = (p: People) => fewsRangeText(p, locale, t);
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / 70))));
  const title = fill(t("m1.fw.peopleTitle"), { country: name });
  const h = hover === null ? null : people[hover];
  const onKey = (e: React.KeyboardEvent) => {
    const n = people.length;
    if (e.key === "ArrowRight") setHover((k) => (k === null ? 0 : Math.min(n - 1, k + 1)));
    else if (e.key === "ArrowLeft") setHover((k) => (k === null ? n - 1 : Math.max(0, k - 1)));
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      {ended ? <p className="small m1-warn">{t("m1.fw.ended")}</p> : null}
      <ul className="chart__legend m1-legend">
        <li>
          <span className="m1-swatch m1-k2" aria-hidden="true" />
          {t("m1.fw.current")}
        </li>
        {people.some((p) => p.scenario !== "current") ? (
          <li>
            <span className="m1-swatch m1-k3" aria-hidden="true" />
            {t("m1.fw.likely")}
          </li>
        ) : null}
      </ul>
      <div className="chart__plot" ref={wrap} tabIndex={0} role="group" onKeyDown={onKey} onBlur={() => setHover(null)} onPointerLeave={() => setHover(null)} aria-label={`${title}. ${t("m1.ch.keys")}`}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          {dom.ticks.map((v) => (
            <g key={v}>
              <line className="gridline" x1={M.left} x2={M.left + iw} y1={y(v)} y2={y(v)} />
              <text className="axis-text" x={M.left - 6} y={y(v) + 4} textAnchor="end">
                {short(v)}
              </text>
            </g>
          ))}
          {people.map((p, k) => {
            const x0 = M.left + band * (at[k] - at[0]), cx = x0 + band / 2;
            const top = y(p.high ?? dom.hi), bot = y(p.low);
            return (
              <g key={p.month} onPointerEnter={() => setHover(k)} onPointerDown={() => setHover(k)}>
                <rect x={x0} y={M.top} width={band} height={ih} fill="transparent" />
                <rect x={cx - bw / 2} y={top} width={bw} height={Math.max(2, bot - top)} rx="2" className={`m1-col m1-f${p.scenario === "current" ? 2 : 3}${hover === k ? " is-active" : ""}`} opacity={p.high === null ? 0.55 : 1} />
              </g>
            );
          })}
          {months.map((m, k) =>
            k % every === 0 ? (
              <text key={m} className="axis-text" x={M.left + band * (k + 0.5)} y={H - 22} textAnchor="middle">
                {fmtMonth(m, locale)}
              </text>
            ) : null,
          )}
        </svg>
        {h && hover !== null ? (
          <Tip x={M.left + band * (at[hover] - at[0])} y={M.top} width={W}>
            <div className="chart__tooltip-value">{range(h)}</div>
            <div>
              {fmtMonth(h.month, locale)} · {t(h.scenario === "current" ? "m1.fw.current" : "m1.fw.likely")}
            </div>
          </Tip>
        ) : null}
      </div>
      <p className="small muted">{t("m1.fw.peopleNote")}</p>
      <TableTwin summary={t("m1.fw.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("m1.fw.month")}</th>
              <th scope="col">{t("m1.fw.scenario")}</th>
              <th scope="col" className="num">{t("m1.fw.range")}</th>
            </tr>
          </thead>
          <tbody>
            {[...people].reverse().map((p) => (
              <tr key={p.month}>
                <th scope="row">{fmtMonth(p.month, locale)}</th>
                <td>{t(p.scenario === "current" ? "m1.fw.current" : "m1.fw.likely")}</td>
                <td className="num">{range(p)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}
