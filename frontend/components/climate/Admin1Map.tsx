"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { TableTwin } from "@/components/foodsec/m1/chartKit";
import { apiGet } from "@/lib/api";
import { fmtInt, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { boundsOf, fill } from "@/lib/m1";
import { bandLabels, classOf, periodLabel } from "@/lib/map-layers";
import type { Admin1LayerId, Admin1Map as Data } from "@/lib/types";
import { Tag } from "../StatusChip";

const UNIT: Record<Admin1LayerId, MessageKey> = { vhi: "a1.index", stress: "a1.ofArea", rain3m: "a1.pctAvg", water: "a1.pctAvg", density: "a1.perKm2" };

/** Vegetation, rainfall, water use and population per admin-1 unit, on the OCHA units clipped to the UN polygons. The
 * darker class is always the one to look at first; a table carries the same values. */
export function Admin1Map({ iso3, name }: { iso3: string; name: string }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [state, setState] = useState<{ iso3: string; data: Data | null } | null>(null);
  const [pick, setPick] = useState<Admin1LayerId | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  useEffect(() => {
    const stop = new AbortController();
    void apiGet<Data>(`/api/v1/climate/${encodeURIComponent(iso3)}/admin1-map`, undefined, null, stop.signal).then((r) => {
      if (!stop.signal.aborted) setState({ iso3, data: r.ok ? r.data : null });
    });
    return () => stop.abort();
  }, [iso3]);
  const data = state?.iso3 === iso3 ? state.data : undefined;
  const vb = useMemo(() => boundsOf((data?.units ?? []).map((u) => u.d)), [data]);

  if (data === undefined) return <p className="small muted">{t("m1.f.loading")}</p>;
  if (data === null) return <p className="small m1-warn">{t("a1.error")}</p>;
  if (!data.available) return <p className="small muted">{t("a1.none")}</p>;
  const layer = data.layers.find((l) => l.id === pick) ?? data.layers[0];
  const people = data.layers.find((l) => l.id === "density")?.people;
  const digits = layer.id === "density" || layer.id === "rain3m" ? 0 : 1;
  const cls = (v: number) => {
    const k = classOf(v, layer.breaks);
    return layer.low_is_bad ? layer.breaks.length - k : k;
  };
  const text = (v: number | undefined) => (v === undefined ? t("a1.noValue") : `${fmtNumber(v, locale, digits)} ${t(UNIT[layer.id])}`);
  const bands = bandLabels(layer.breaks, locale).map((label, k) => ({ label, k: layer.low_is_bad ? layer.breaks.length - k : k }));
  const period = periodLabel(layer, locale);
  const unit = data.units.find((u) => u.pcode === focus);
  // Shown only while the vegetation data is recent: it speaks about now.
  const s = data.layers.find((l) => l.id === "stress")?.freshness === "current" ? data.people_under_stress : undefined;
  // A modelled count is good to three figures at most.
  const about = (n: number) => fmtInt(Number(n.toPrecision(3)), locale);
  const rows = [...data.units].sort((a, b) => a.name.localeCompare(b.name, locale));

  return (
    <div className="a1">
      <div className="field a1__pick">
        <label htmlFor={`${uid}-l`}>{t("a1.layer")}</label>
        <select id={`${uid}-l`} value={layer.id} onChange={(e) => setPick(e.target.value as Admin1LayerId)}>
          {data.layers.map((l) => (
            <option key={l.id} value={l.id}>
              {t(`a1.${l.id}`)}
            </option>
          ))}
        </select>
      </div>
      <p className="small">{t(`a1.${layer.id}.note`)}</p>
      <figure className="africa-map m1-map" aria-labelledby={`${uid}-h`}>
        <p className="m1-map__heading" id={`${uid}-h`}>
          <strong>
            {t(`a1.${layer.id}`)} · {name} · {period}
          </strong>{" "}
          {layer.freshness === "current" ? null : <Tag flag>{t("a1.old")}</Tag>}
        </p>
        <div className="m1-map__wrap">
          <svg viewBox={vb.join(" ")} role="img" aria-labelledby={`${uid}-h`} preserveAspectRatio="xMidYMid meet" onMouseLeave={() => setFocus(null)}>
            <defs>
              <pattern id={`${uid}-p`} width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="3" height="3" className="map-hatch-bg" />
                <line x1="0" y1="0" x2="0" y2="3" className="map-hatch-line" />
              </pattern>
            </defs>
            {Object.entries(G.countries)
              .filter(([c]) => c !== iso3)
              .map(([c, x]) => (
                <path key={c} d={x.d} className="map-other-fill" />
              ))}
            {[...G.others, ...G.undetermined].map((o) => (
              <path key={o.id} d={o.d} className="map-other-fill" />
            ))}
            {data.units.map((u) => {
              const v = layer.values[u.pcode];
              return (
                <path
                  key={u.pcode}
                  d={u.d}
                  className={`map-shape ${v === undefined ? "map-missing" : `map-s${cls(v) + 1}`} m1-adm1`}
                  fill={v === undefined ? `url(#${uid}-p)` : undefined}
                  onMouseEnter={() => setFocus(u.pcode)}
                >
                  <title>{`${u.name}: ${text(v)}`}</title>
                </path>
              );
            })}
            <UnBoundaryLines />
          </svg>
          <p className="small muted m1-map__attrib">{t("map.disclaimer")}</p>
        </div>
        <figcaption className="m1-map__side">
          <p className="small a1__focus">
            {unit ? (
              <>
                <strong>{unit.name}</strong>: {text(layer.values[unit.pcode])}
                {layer.id === "density" && people?.[unit.pcode] !== undefined ? ` · ${about(people[unit.pcode])}` : ""}
              </>
            ) : (
              <strong>{t(UNIT[layer.id])}</strong>
            )}
          </p>
          <ul className="map-legend">
            {bands.map((b) => (
              <li key={b.k}>
                <svg width="18" height="12" aria-hidden="true">
                  <rect width="18" height="12" rx="2" className={`map-shape map-s${b.k + 1}`} />
                </svg>
                {b.label}
              </li>
            ))}
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className="map-shape" fill={`url(#${uid}-p)`} />
              </svg>
              {t("a1.noValue")}
            </li>
          </ul>
          <p className="small muted">
            {t("a1.source")}: {layer.source}. {t("m1.sn.boundary")} {data.boundary ? `${data.boundary.source} · ${data.boundary.boundary_version} · ${data.boundary.licence}` : ""}
          </p>
        </figcaption>
      </figure>
      {s ? (
        <p className="small">
          {fill(t("a1.people"), { n: about(s.people), pct: fmtNumber(s.pct, locale, 0), units: s.units, of: s.of_units, min: s.min_area_pct })}
        </p>
      ) : null}
      <TableTwin summary={t("a1.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{t("a1.table")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("a1.unit")}</th>
              {data.layers.map((l) => (
                <th key={l.id} scope="col" className="num">
                  {t(`a1.${l.id}`)}
                  <span className="small muted" style={{ display: "block" }}>
                    {t(UNIT[l.id])} · {periodLabel(l, locale)}
                  </span>
                </th>
              ))}
              {people ? (
                <th scope="col" className="num">
                  {t("a1.persons")}
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.pcode}>
                <th scope="row">{u.name}</th>
                {data.layers.map((l) => (
                  <td key={l.id} className="num">
                    {l.values[u.pcode] === undefined ? "–" : fmtNumber(l.values[u.pcode], locale, l.id === "density" || l.id === "rain3m" ? 0 : 1)}
                  </td>
                ))}
                {people ? <td className="num">{people[u.pcode] === undefined ? "–" : about(people[u.pcode])}</td> : null}
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </div>
  );
}
