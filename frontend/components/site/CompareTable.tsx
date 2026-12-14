"use client";

import Link from "next/link";
import { useId, useMemo, useState } from "react";
import { fmtInt, fmtNumber } from "@/lib/format";
import { statusLabel } from "@/lib/i18n";
import { MAX_PINNED, clearPinned, togglePinned, usePinned } from "@/lib/compare-store";
import { LAYER_LABEL, periodLabel } from "@/lib/map-layers";
import type { MapLayer } from "@/lib/types";
import { useI18n } from "@/components/Providers";
import type { ExplorerCountry, ExplorerRegion } from "./CountryExplorer";

type SortKey = "name" | "coverage" | MapLayer["id"];

/**
 * Countries x map layers: the map's table view and the comparison tool. A region filter narrows the rows; pins
 * (shared with the map preview) keep up to four countries together; any column sorts, missing values last.
 */
export function CompareTable({ countries, layers, regions }: { countries: ExplorerCountry[]; layers: MapLayer[]; regions: ExplorerRegion[] }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const pinned = usePinned();
  const [region, setRegion] = useState("");
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "name", desc: false });
  const [note, setNote] = useState("");

  const valueOf = (c: ExplorerCountry, key: SortKey): number | string | null => {
    if (key === "name") return c.name;
    if (key === "coverage") return c.total ? (100 * c.available) / c.total : null;
    return layers.find((l) => l.id === key)?.countries[c.iso3]?.value ?? null;
  };

  const rows = useMemo(() => {
    const members = region ? new Set(regions.find((r) => r.code === region)?.members ?? []) : null;
    const list = countries.filter((c) => (!members || members.has(c.iso3)) && (!pinnedOnly || pinned.includes(c.iso3)));
    return list.sort((a, b) => {
      const va = valueOf(a, sort.key), vb = valueOf(b, sort.key);
      if (va === null && vb === null) return a.name.localeCompare(b.name, locale);
      if (va === null) return 1; // missing last, whatever the direction
      if (vb === null) return -1;
      const d = typeof va === "string" ? va.localeCompare(String(vb), locale) : va - (vb as number);
      return sort.desc ? -d : d;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [countries, layers, regions, region, pinnedOnly, pinned, sort, locale]);

  const header = (key: SortKey, label: string) => {
    const active = sort.key === key;
    return (
      <th scope="col" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}>
        <button type="button" className="cmp__sort" onClick={() => setSort({ key, desc: active ? !sort.desc : key !== "name" })}>
          {label}
          <span aria-hidden="true">{active ? (sort.desc ? " ▼" : " ▲") : " ↕"}</span>
        </button>
      </th>
    );
  };

  const downloadCsv = () => {
    const esc = (x: string | number | null) => {
      const s = x === null ? "" : String(x);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const head = ["country", "iso3", "hub_indicators_with_data", "hub_indicators_total"];
    for (const l of layers) head.push(l.indicator_id, `${l.indicator_id}_period_start`, `${l.indicator_id}_period_end`, `${l.indicator_id}_evidence_type`);
    const body = rows.map((c) => {
      const r: (string | number | null)[] = [c.name, c.iso3, c.available, c.total];
      for (const l of layers) {
        const v = l.countries[c.iso3];
        r.push(v ? v.value : null, v?.period_start ?? null, v?.period_end ?? null, v?.evidence_type ?? null);
      }
      return r.map(esc).join(",");
    });
    const blob = new Blob([[head.join(","), ...body].join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `fsh-compare${region ? `-${region.toLowerCase()}` : ""}-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="cmp">
      <div className="cmp__bar">
        <div className="field">
          <label htmlFor={`${uid}-region`}>{t("lx.region")}</label>
          <select id={`${uid}-region`} value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">{t("lx.allRegions")}</option>
            {regions.map((r) => (
              <option key={r.code} value={r.code}>
                {r.code} · {r.name}
              </option>
            ))}
          </select>
        </div>
        <label className="cmp__check">
          <input type="checkbox" checked={pinnedOnly} onChange={(e) => setPinnedOnly(e.target.checked)} disabled={!pinned.length} />
          {t("cmp.pinnedOnly")}
        </label>
        <button type="button" className="btn btn--secondary" onClick={clearPinned} disabled={!pinned.length}>
          {t("cmp.clear")}
        </button>
        <button type="button" className="btn btn--secondary" onClick={downloadCsv}>
          {t("cmp.download")}
        </button>
        <p className="small cmp__count" role="status">
          {fmtInt(rows.length, locale)} {t("cmp.shown")} · {fmtInt(pinned.length, locale)}/{fmtInt(MAX_PINNED, locale)} {t("cmp.pinned")}
          {note ? ` · ${note}` : ""}
        </p>
      </div>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="compare-h">
        <table className="data cmp__table">
          <thead>
            <tr>
              <th scope="col">
                <span className="visually-hidden">{t("cmp.pin")}</span>
              </th>
              {header("name", t("cmp.country"))}
              {header("coverage", t("lx.coverage"))}
              {layers.map((l) => (
                <th key={l.id} scope="col" aria-sort={sort.key === l.id ? (sort.desc ? "descending" : "ascending") : "none"}>
                  <button type="button" className="cmp__sort" onClick={() => setSort({ key: l.id, desc: sort.key === l.id ? !sort.desc : true })}>
                    {t(LAYER_LABEL[l.id])}
                    <span aria-hidden="true">{sort.key === l.id ? (sort.desc ? " ▼" : " ▲") : " ↕"}</span>
                  </button>
                  <span className="cmp__unit">{l.unit}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => {
              const isPinned = pinned.includes(c.iso3);
              return (
                <tr key={c.iso3} className={isPinned ? "is-pinned" : undefined}>
                  <td>
                    <input
                      type="checkbox"
                      checked={isPinned}
                      aria-label={`${t("cmp.pin")} ${c.name}`}
                      onChange={() => {
                        setNote(togglePinned(c.iso3) ? "" : t("cmp.max"));
                      }}
                    />
                  </td>
                  <th scope="row">
                    <Link href={`/countries/${c.iso3}`}>{c.name}</Link>
                  </th>
                  <td className="num">
                    {fmtInt(c.available, locale)}/{fmtInt(c.total, locale)}
                  </td>
                  {layers.map((l) => {
                    const v = l.countries[c.iso3];
                    return (
                      <td key={l.id} className="num">
                        {v ? (
                          <>
                            {fmtNumber(v.value, locale, 1)}
                            <span className="cmp__period">
                              {periodLabel(v, locale)}
                              {v.evidence_type !== "survey_estimate" ? ` · ${statusLabel(locale, v.evidence_type)}` : ""}
                              {v.flags.includes("partial_area_coverage") ? ` · ${t("lx.partial")}` : ""}
                            </span>
                          </>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
