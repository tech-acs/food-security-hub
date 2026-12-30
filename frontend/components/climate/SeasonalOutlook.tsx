import { fmtMonth, fmtNumber } from "@/lib/format";
import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { OutlookCategory, OutlookUnit, OutlookVariable, SeasonalOutlook } from "@/lib/types";
import { EvidencePanel } from "../EvidencePanel";
import { Tag } from "../StatusChip";

const ORDER: OutlookCategory[] = ["below", "normal", "above", "none", "dry", "missing"];
const SIGN: Record<OutlookCategory, string> = { below: "▼", above: "▲", normal: "●", none: "○", dry: "–", missing: "–" };

const long = (v: OutlookVariable, c: OutlookCategory): MessageKey => (c === "below" || c === "above" ? `out.${v}.${c}` : c === "none" ? "out.noSignal" : `out.${c}`);
const short = (v: OutlookVariable, c: OutlookCategory): MessageKey => (c === "below" || c === "above" ? `out.short.${v}.${c}` : `out.short.${c}`);

/** NOAA's seasonal probabilities: how much of the country each category is favoured in, then every admin-1 unit. */
export function SeasonalOutlookSection({ id, S, o, locale, t }: { id: string; S: "h3"; o?: SeasonalOutlook; locale: Locale; t: Translator }) {
  if (!o?.available || !o.seasons?.length)
    return (
      <div className="era5">
        <S id={id}>{t("out.title")}</S>
        <div className="state state--empty">
          <span className="state__icon" aria-hidden="true">
            ○
          </span>
          <p>{t("out.none")}</p>
        </div>
      </div>
    );
  const months = (start: string, end: string) => `${fmtMonth(start, locale)} – ${fmtMonth(end, locale)}`;
  const method = fill(t("out.method"), { mm: o.dry_below_mm ?? 30 });
  return (
    <div className="era5 outlook">
      <S id={id}>{t("out.title")}</S>
      <p className="small muted">
        {fill(t("out.issued"), { month: fmtMonth(o.issue, locale) })}
        {o.freshness !== "current" ? (
          <>
            {" "}
            · <Tag flag>{t("out.old")}</Tag>
          </>
        ) : null}
      </p>
      <p className="small">{t("out.read")}</p>
      {(["rain", "temp"] as const).map((v) => {
        const used = ORDER.filter((c) => o.seasons!.some((s) => s[v].area_pct[c]));
        return (
          <div key={v} className="table-wrap" tabIndex={0} role="region" aria-labelledby={`${id}-${v}`}>
            <table className="data data--compact outlook__area">
              <caption id={`${id}-${v}`} className="small">
                {t(`out.${v}`)}
              </caption>
              <thead>
                <tr>
                  <th scope="col">{t("out.season")}</th>
                  <th scope="col" aria-hidden="true" />
                  {used.map((c) => (
                    <th scope="col" key={c} className="num">
                      <span aria-hidden="true" className={`outlook__key outlook--${v}-${c}`} /> {t(long(v, c))}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {o.seasons!.map((s) => (
                  <tr key={s.season}>
                    <th scope="row" className="nowrap">
                      {months(s.start, s.end)}
                    </th>
                    <td aria-hidden="true">
                      <span className="outlook__bar">
                        {used.map((c) => (s[v].area_pct[c] ? <span key={c} className={`outlook--${v}-${c}`} style={{ width: `${s[v].area_pct[c]}%` }} /> : null))}
                      </span>
                    </td>
                    {used.map((c) => (
                      <td key={c} className="num">
                        {fmtNumber(s[v].area_pct[c] ?? 0, locale, 0)}%
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
      {(["rain", "temp"] as const).map((v) => (
        <details key={v} className="disclosure">
          <summary>{t(v === "rain" ? "out.perUnitRain" : "out.perUnitTemp")}</summary>
          <p className="small muted">{t("out.cell")}</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t(v === "rain" ? "out.perUnitRain" : "out.perUnitTemp")}>
            <table className="data data--compact">
              <thead>
                <tr>
                  <th scope="col">{t("out.unit")}</th>
                  {o.seasons!.map((s) => (
                    <th scope="col" key={s.season}>
                      {months(s.start, s.end)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(o.units ?? []).map((u: OutlookUnit) => (
                  <tr key={u.code ?? u.unit}>
                    <th scope="row">{u.unit}</th>
                    {o.seasons!.map((s) => {
                      const x = u[v][String(s.season)];
                      const c = x?.category ?? "missing";
                      return (
                        <td key={s.season}>
                          <span aria-hidden="true">{SIGN[c]} </span>
                          {t(short(v, c))}
                          {x?.p && c !== "dry" ? (
                            <span className="small muted nowrap" style={{ display: "block" }}>
                              {[x.p.below, x.p.normal, x.p.above].map((n) => fmtNumber(n, locale, 0)).join(" / ")}
                            </span>
                          ) : null}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ))}
      <EvidencePanel
        t={t}
        title={`${t("evidence.panel")} · ${t("out.title")}`}
        unit={t("out.unitText")}
        period={months(o.seasons[0].start, o.seasons[o.seasons.length - 1].end)}
        source={
          <>
            NOAA CPC · NMME · <code>{o.dataset}</code>
          </>
        }
        method={method}
        status={<Tag>{t("out.evidenceType")}</Tag>}
      />
      <p className="small muted">{t("out.attribution")}</p>
    </div>
  );
}
