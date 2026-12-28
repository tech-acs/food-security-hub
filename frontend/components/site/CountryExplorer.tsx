"use client";

import Link from "next/link";
import { useId, useMemo, useRef, useState } from "react";
import { fmtInt, fmtNumber } from "@/lib/format";
import { statusLabel } from "@/lib/i18n";
import { COVERAGE_BREAKS, LAYER_LABEL, bandLabels, classOf, periodLabel, type LayerId } from "@/lib/map-layers";
import type { MapLayer } from "@/lib/types";
import { useI18n } from "@/components/Providers";
import { CountryGroupOptions } from "@/components/CountryGroupOptions";
import { findGroup, type GroupCategoryOption } from "@/lib/country-groups";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";

const VB = G.viewBox.split(/\s+/).map(Number); // minX minY width height

export interface ExplorerCountry {
  iso3: string;
  name: string;
  is_island: boolean;
  available: number;
  total: number;
  current: number;
  stale: number;
  unconfirmed: number;
  latest: string | null;
  modulesWithout: string[];
}

interface Shown {
  value: number;
  text: string;
  period: string | null;
  evidence: string | null;
  partial: boolean;
  persons: number | null;
}

/**
 * Landing-page country exploration: search, a map/list switch, a layer toggle, a filter by ECA grouping (subregional
 * office, REC or other ECAStats classification; its snapshot caveat shown under the filters) and a hover card.
 *
 * Every map shape and every list entry is a link to the country profile. Hover and keyboard focus show the hover
 * card; on touch, the first tap shows it and a second tap on the same country opens the profile. The hover card is
 * visual only (aria-hidden): each shape's accessible name carries the same text. The UN disclaimer sits on the map
 * itself as an attribution line. With the coverage layer the shading is the Hub's own data coverage; every other layer is the
 * latest national value of one source on fixed bands, never a severity classification.
 */
export function CountryExplorer({
  countries,
  layers,
  groups,
  title,
  description,
  disclaimer,
}: {
  countries: ExplorerCountry[];
  layers: MapLayer[] | null;
  /** ECA groupings; null when they could not be loaded (the filter says so rather than looking empty). */
  groups: GroupCategoryOption[] | null;
  title: string;
  description: string;
  disclaimer: string;
}) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [view, setView] = useState<"map" | "list">("map");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [layerId, setLayerId] = useState<LayerId>("coverage");
  const [region, setRegion] = useState("");
  const [card, setCard] = useState<{ iso: string; x: number; y: number } | null>(null);
  const pointer = useRef<string>("mouse");
  const wrap = useRef<HTMLDivElement>(null);
  const byIso = useMemo(() => new Map(countries.map((c) => [c.iso3, c])), [countries]);
  const layer = layerId === "coverage" ? null : (layers ?? []).find((l) => l.id === layerId) ?? null;
  const breaks = layer ? layer.breaks : COVERAGE_BREAKS;
  const group = region ? findGroup(groups, region) : null;
  const members = useMemo(() => (group ? new Set(group.members) : null), [group]);
  const q = query.trim().toLocaleLowerCase(locale);
  const matches = useMemo(
    () =>
      countries
        .filter((c) => !q || c.name.toLocaleLowerCase(locale).includes(q) || c.iso3.toLowerCase().includes(q))
        .filter((c) => !members || members.has(c.iso3))
        .sort((a, b) => a.name.localeCompare(b.name, locale)),
    [countries, q, locale, members],
  );
  const matchSet = useMemo(() => new Set(matches.map((m) => m.iso3)), [matches]);

  const shown = (iso: string): Shown | null => {
    if (layerId === "coverage") {
      const c = byIso.get(iso);
      if (!c || !c.total) return null;
      const v = (100 * c.available) / c.total;
      return { value: v, text: `${fmtInt(c.available, locale)}/${fmtInt(c.total, locale)}`, period: null, evidence: null, partial: false, persons: null };
    }
    const v = layer?.countries[iso];
    if (!v) return null;
    return {
      value: v.value,
      text: `${fmtNumber(v.value, locale, 1)} %`,
      period: periodLabel(v, locale),
      evidence: statusLabel(locale, v.evidence_type),
      partial: v.flags.includes("partial_area_coverage"),
      persons: v.persons ?? null,
    };
  };

  const onSearch = (v: string) => {
    setQuery(v);
    const qq = v.trim().toLocaleLowerCase(locale);
    const exact = countries.find((c) => c.name.toLocaleLowerCase(locale) === qq || c.iso3.toLowerCase() === qq);
    if (exact) setSelected(exact.iso3);
  };

  const place = (iso: string, clientX?: number, clientY?: number) => {
    const box = wrap.current?.getBoundingClientRect();
    if (!box) return;
    let x: number, y: number;
    if (clientX !== undefined && clientY !== undefined) {
      x = clientX - box.left;
      y = clientY - box.top;
    } else {
      const s = G.countries[iso];
      // preserveAspectRatio meet: the drawing is scaled uniformly and centred in the box
      const k = Math.min(box.width / VB[2], box.height / VB[3]);
      x = (box.width - VB[2] * k) / 2 + (s.cx - VB[0]) * k;
      y = (box.height - VB[3] * k) / 2 + (s.cy - VB[1]) * k;
    }
    setCard({ iso, x: Math.min(Math.max(x, 8), box.width - 8), y });
  };

  const unitLabel = layer ? layer.unit : t("lx.coverageUnit");

  return (
    <div className="cx">
      <div className="cx__bar">
        <div className="cx__search">
          <label htmlFor={`${uid}-q`}>{t("cx.search")}</label>
          <input
            id={`${uid}-q`}
            type="search"
            list={`${uid}-names`}
            value={query}
            autoComplete="off"
            placeholder={t("cx.searchPlaceholder")}
            onChange={(e) => onSearch(e.target.value)}
            aria-describedby={`${uid}-count`}
          />
          <datalist id={`${uid}-names`}>
            {countries.map((c) => (
              <option key={c.iso3} value={c.name} />
            ))}
          </datalist>
          <span id={`${uid}-count`} className="visually-hidden" aria-live="polite">
            {fmtInt(matches.length, locale)} {t("cx.matches")}
          </span>
        </div>
        <div className="seg seg--on-dark" role="group" aria-label={t("cx.viewLabel")}>
          <button type="button" className="seg__btn" aria-pressed={view === "map"} onClick={() => setView("map")}>
            {t("cx.map")}
          </button>
          <button type="button" className="seg__btn" aria-pressed={view === "list"} onClick={() => setView("list")}>
            {t("cx.list")}
          </button>
        </div>
      </div>
      <div className="cx__bar cx__bar--filters">
        <div className="cx__field">
          <label htmlFor={`${uid}-layer`}>{t("lx.layer")}</label>
          <select id={`${uid}-layer`} value={layerId} onChange={(e) => setLayerId(e.target.value as LayerId)}>
            <option value="coverage">{t("lx.coverage")}</option>
            {(layers ?? []).map((l) => (
              <option key={l.id} value={l.id}>
                {t(LAYER_LABEL[l.id])} ({fmtInt(Object.keys(l.countries).length, locale)})
              </option>
            ))}
          </select>
        </div>
        <div className="cx__field">
          <label htmlFor={`${uid}-region`}>{t("lx.region")}</label>
          <select id={`${uid}-region`} value={region} onChange={(e) => setRegion(e.target.value)} disabled={!groups} aria-describedby={group ? `${uid}-gnote` : undefined}>
            <option value="">{groups ? t("lx.allRegions") : t("grp.unavailable")}</option>
            {groups ? <CountryGroupOptions cats={groups} /> : null}
          </select>
        </div>
      </div>
      {group ? (
        <p id={`${uid}-gnote`} className="cx__group small">
          <strong>{group.name}</strong> · {fmtInt(group.count, locale)} {t("grp.countries")} · {t("grp.source")}
          {group.note ? <span className="cx__group-note">{group.note}</span> : null}
        </p>
      ) : null}

      {view === "map" ? (
        <div className="cx__mapwrap" ref={wrap} onMouseLeave={() => setCard(null)}>
          <svg className="hero-map" viewBox={G.viewBox} role="group" aria-labelledby={`${uid}-t ${uid}-d`} preserveAspectRatio="xMidYMid meet">
            <title id={`${uid}-t`}>{`${title} · ${t(LAYER_LABEL[layerId])}`}</title>
            <desc id={`${uid}-d`}>{description}</desc>
            <defs>
              <pattern id={`${uid}-hatch`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <line x1="0" y1="0" x2="0" y2="6" className="hx-hatch" />
              </pattern>
            </defs>
            {/* Western Sahara and the areas attributed to no country: neutral fill, no data */}
            {[...G.others, ...G.undetermined].map((o) => (
              <path key={o.id} d={o.d} className="hero-map__other">
                <title>{`${o.name}: ${t("map.other")}`}</title>
              </path>
            ))}
            {Object.entries(G.countries).map(([iso, s]) => {
              const c = byIso.get(iso);
              const name = c?.name ?? iso;
              const dim = (q || members) && !matchSet.has(iso);
              const v = shown(iso);
              const cls = v ? `hx-${classOf(v.value, breaks)}` : "hx-none";
              const fill = v ? undefined : `url(#${uid}-hatch)`;
              return (
                <Link
                  key={iso}
                  href={`/countries/${iso}`}
                  className={`hero-map__link${iso === selected ? " is-selected" : ""}${dim ? " is-dim" : ""}`}
                  aria-label={`${name}: ${v ? `${t(LAYER_LABEL[layerId])} ${v.text}${v.period ? ` (${v.period})` : ""}` : t("lx.noData")}. ${t("cx.openProfile")}`}
                  onMouseEnter={(e) => {
                    setSelected(iso);
                    place(iso, e.clientX, e.clientY);
                  }}
                  onMouseMove={(e) => place(iso, e.clientX, e.clientY)}
                  onFocus={() => {
                    setSelected(iso);
                    place(iso);
                  }}
                  onBlur={() => setCard(null)}
                  onPointerDown={(e) => {
                    pointer.current = e.pointerType;
                  }}
                  onClick={(e) => {
                    if (pointer.current === "touch" && selected !== iso) {
                      e.preventDefault();
                      setSelected(iso);
                      place(iso);
                    }
                  }}
                >
                  <path d={s.d} className={`hero-map__c ${cls}`} style={fill ? { fill } : undefined} />
                  {s.small ? <circle cx={s.cx} cy={s.cy} r={7} className={`hero-map__c hero-map__dot ${cls}`} style={fill ? { fill } : undefined} /> : null}
                </Link>
              );
            })}
            <UnBoundaryLines className="unb--hero" />
          </svg>
          {card ? hoverCard(card) : null}
          <p className="cx__attrib">{disclaimer}</p>
        </div>
      ) : (
        <div className="cx__list" role="region" aria-label={t("cx.list")} tabIndex={0}>
          {matches.length === 0 ? (
            <p>{t("cx.noMatch")}</p>
          ) : (
            <ul>
              {matches.map((c) => {
                const v = shown(c.iso3);
                return (
                  <li key={c.iso3}>
                    <Link className="cx__pick" href={`/countries/${c.iso3}`}>
                      {c.name}
                      {c.is_island ? <span className="cx__island"> · {t("cx.island")}</span> : null}
                    </Link>
                    <span className="small">{v ? v.text : t("lx.noData")}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      <div className="cx__legend small">
        <p className="cx__legend-title">
          <strong>{t(LAYER_LABEL[layerId])}</strong> · {unitLabel}
          {layer?.direction === "higher_better" ? ` · ${t("lx.higherBetter")}` : ""}
        </p>
        <ul className="hx-legend" aria-label={t("cx.legendLabel")}>
          {bandLabels(breaks, locale).map((b, k) => (
            <li key={b}>
              <span className={`hx-swatch hx-${k}`} aria-hidden="true" />
              {b}
            </li>
          ))}
          <li>
            <span className="hx-swatch hx-swatch--none" aria-hidden="true" />
            {t("lx.noData")}
          </li>
        </ul>
        <p className="cx__legend-note">
          {t("lx.brighter")} · {layer?.id === "stunting" ? t("lx.whoBands") : t("lx.fixedBands")}
          {layer ? ` · ${t("lx.source")}: ${layer.source}` : ""}
        </p>
        <p className="cx__legend-note">{layer ? t("lx.layerNote") : t("cx.legend")}</p>
        {layer?.id === "phase3" ? <p className="cx__legend-note">{t("lx.phase3Note")}</p> : null}
      </div>
    </div>
  );

  function hoverCard(c: { iso: string; x: number; y: number }) {
    const country = byIso.get(c.iso);
    const v = shown(c.iso);
    const flip = wrap.current && c.y > wrap.current.clientHeight * 0.55;
    return (
      <div className={`hx-card${flip ? " hx-card--above" : ""}`} style={{ left: c.x, top: c.y }} aria-hidden="true">
        <p className="hx-card__name">{country?.name ?? c.iso}</p>
        <p className="hx-card__value">{v ? v.text : t("lx.noData")}</p>
        <p className="hx-card__meta">
          {t(LAYER_LABEL[layerId])}
          {v?.period ? ` · ${v.period}` : ""}
        </p>
        {v?.evidence ? <p className="hx-card__meta">{v.evidence}</p> : null}
        {v?.persons ? <p className="hx-card__meta">{fmtInt(v.persons, locale)} {t("lx.persons")}</p> : null}
        {v?.partial ? <p className="hx-card__warn">{t("lx.partial")}</p> : null}
        <p className="hx-card__hint">{t("lx.openHint")}</p>
      </div>
    );
  }
}
