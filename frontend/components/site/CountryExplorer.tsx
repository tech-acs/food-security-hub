"use client";

import Link from "next/link";
import { useId, useMemo, useRef, useState } from "react";
import geo from "@/lib/geo/africa.json";
import { fmtDate, fmtInt } from "@/lib/format";
import { useI18n } from "@/components/Providers";

type Geo = {
  viewBox: string;
  countries: Record<string, { d: string; cx: number; cy: number; small: boolean }>;
  others: { id: string; name: string; d: string }[];
};
const G = geo as Geo;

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

/**
 * Landing-page country exploration: search, a map/list switch and a compact preview.
 *
 * Every map shape stays a link to the country profile. Hover and keyboard focus show the preview; on touch, the
 * first tap shows the preview and a second tap on the same country opens the profile, so touch users get the
 * same information. The list view carries the same preview data as text, including small island States.
 * Map shading encodes nothing: it is a locator map, not a measure of food insecurity or of coverage.
 */
export function CountryExplorer({ countries, title, description, disclaimer }: { countries: ExplorerCountry[]; title: string; description: string; disclaimer: string }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [view, setView] = useState<"map" | "list">("map");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const pointer = useRef<string>("mouse");
  const byIso = useMemo(() => new Map(countries.map((c) => [c.iso3, c])), [countries]);
  const q = query.trim().toLocaleLowerCase(locale);
  const matches = useMemo(
    () =>
      countries
        .filter((c) => !q || c.name.toLocaleLowerCase(locale).includes(q) || c.iso3.toLowerCase().includes(q))
        .sort((a, b) => a.name.localeCompare(b.name, locale)),
    [countries, q, locale],
  );
  const sel = selected ? byIso.get(selected) ?? null : null;

  const onSearch = (v: string) => {
    setQuery(v);
    const qq = v.trim().toLocaleLowerCase(locale);
    const exact = countries.find((c) => c.name.toLocaleLowerCase(locale) === qq || c.iso3.toLowerCase() === qq);
    if (exact) setSelected(exact.iso3);
  };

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

      {view === "map" ? (
        <svg className="hero-map" viewBox={G.viewBox} role="img" aria-labelledby={`${uid}-t ${uid}-d`} preserveAspectRatio="xMidYMid meet">
          <title id={`${uid}-t`}>{title}</title>
          <desc id={`${uid}-d`}>{description}</desc>
          {G.others.map((o) => (
            <path key={o.id} d={o.d} className="hero-map__other" />
          ))}
          {Object.entries(G.countries).map(([iso, s]) => {
            const c = byIso.get(iso);
            const name = c?.name ?? iso;
            const dim = q && !matches.some((m) => m.iso3 === iso);
            return (
              <Link
                key={iso}
                href={`/countries/${iso}`}
                className={`hero-map__link${iso === selected ? " is-selected" : ""}${dim ? " is-dim" : ""}`}
                aria-label={`${name}: ${t("cx.openProfile")}`}
                onMouseEnter={() => setSelected(iso)}
                onFocus={() => setSelected(iso)}
                onPointerDown={(e) => {
                  pointer.current = e.pointerType;
                }}
                onClick={(e) => {
                  if (pointer.current === "touch" && selected !== iso) {
                    e.preventDefault();
                    setSelected(iso);
                  }
                }}
              >
                <title>{name}</title>
                <path d={s.d} className="hero-map__c" />
                {s.small ? <circle cx={s.cx} cy={s.cy} r={7} className="hero-map__c hero-map__dot" /> : null}
              </Link>
            );
          })}
        </svg>
      ) : (
        <div className="cx__list" role="region" aria-label={t("cx.list")} tabIndex={0}>
          {matches.length === 0 ? (
            <p>{t("cx.noMatch")}</p>
          ) : (
            <ul>
              {matches.map((c) => (
                <li key={c.iso3}>
                  <button type="button" className="cx__pick" aria-pressed={selected === c.iso3} onClick={() => setSelected(c.iso3)}>
                    {c.name}
                    {c.is_island ? <span className="cx__island"> · {t("cx.island")}</span> : null}
                  </button>
                  <span className="small">
                    {fmtInt(c.available, locale)}/{fmtInt(c.total, locale)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <p className="cx__legend small">{t("cx.legend")}</p>
      <div className="cx__preview" aria-live="polite">
        {sel ? preview(sel) : <p className="small">{t("cx.hint")}</p>}
      </div>
      <p className="cx__disclaimer">{disclaimer}</p>
    </div>
  );

  function preview(c: ExplorerCountry) {
    return (
      <div>
        <p className="cx__name">
          <strong>{c.name}</strong> <span className="small">({c.iso3})</span>
        </p>
        <ul className="cx__facts small">
          <li>
            {fmtInt(c.available, locale)} {t("cx.of")} {fmtInt(c.total, locale)} {t("cx.indicatorsAny")}
          </li>
          <li>
            {fmtInt(c.current, locale)} {t("cx.current")} · {fmtInt(c.stale, locale)} {t("cx.stale")}
            {c.unconfirmed ? ` · ${fmtInt(c.unconfirmed, locale)} ${t("cx.unconfirmed")}` : ""}
          </li>
          <li>
            {t("cx.latest")}: {c.latest ? fmtDate(c.latest, locale) : "—"}
            {c.latest && c.latest > new Date().toISOString().slice(0, 10) ? ` (${t("fresh.future_dated")})` : ""}
          </li>
          <li>
            {t("cx.gaps")}: {c.modulesWithout.length ? c.modulesWithout.join(", ") : t("cx.noModuleGap")}
          </li>
        </ul>
        <p className="cx__actions">
          <Link className="btn btn--hero" href={`/countries/${c.iso3}`}>
            {t("cx.openProfileBtn")}
          </Link>
          <Link className="btn btn--hero-secondary" href={`/evidence?iso3=${c.iso3}&availability=available`}>
            {t("cx.openEvidence")}
          </Link>
        </p>
      </div>
    );
  }
}
