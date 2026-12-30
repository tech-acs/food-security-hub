import { fmtMonth, fmtNumber } from "@/lib/format";
import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { ClimateSummary, OutlookCategory, OutlookSkill, OutlookUnit, OutlookVariable, SeasonalOutlook } from "@/lib/types";
import { EvidencePanel } from "../EvidencePanel";
import { Tag } from "../StatusChip";

const ORDER: OutlookCategory[] = ["below", "normal", "above", "none", "dry", "missing"];
const SIGN: Record<OutlookCategory, string> = { below: "▼", above: "▲", normal: "●", none: "○", dry: "–", missing: "–" };

const long = (v: OutlookVariable, c: OutlookCategory): MessageKey => (c === "below" || c === "above" ? `out.${v}.${c}` : c === "none" ? "out.noSignal" : `out.${c}`);
const short = (v: OutlookVariable, c: OutlookCategory): MessageKey => (c === "below" || c === "above" ? `out.short.${v}.${c}` : `out.short.${c}`);

function skillText(k: OutlookSkill | undefined, locale: Locale, t: Translator) {
  if (!k || k.status === "not_tested") return t(k?.why === "dry_season" ? "out.skill.dry" : "out.skill.not_tested");
  return (
    <>
      {t(`out.skill.${k.status}`)}
      <span className="small muted nowrap" style={{ display: "block" }}>
        {fill(t("out.skillNumbers"), { a: fmtNumber(100 * (k.rpss ?? 0), locale, 0), b: fmtNumber(100 * (k.real_rpss ?? 0), locale, 0) })}
      </span>
    </>
  );
}

/** NOAA's seasonal probabilities: how much of the country each category is favoured in, then every admin-1 unit. */
export function SeasonalOutlookSection({
  id,
  S,
  o,
  second = false,
  agreement,
  locale,
  t,
}: {
  id: string;
  S: "h3";
  o?: SeasonalOutlook;
  /** ECMWF's forecast instead of NOAA's: shown only when it has been loaded. */
  second?: boolean;
  agreement?: ClimateSummary["outlook_agreement"];
  locale: Locale;
  t: Translator;
}) {
  if (second && !o?.available) return null;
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
  const title = t(second ? "out2.title" : "out.title");
  const method = fill(t(second ? "out2.method" : "out.method"), { mm: o.dry_below_mm ?? 30 });
  return (
    <div className="era5 outlook">
      <S id={id}>{title}</S>
      <p className="small muted">
        {fill(t(second ? "out2.issued" : "out.issued"), { month: fmtMonth(o.issue, locale) })}
        {o.freshness !== "current" ? (
          <>
            {" "}
            · <Tag flag>{t("out.old")}</Tag>
          </>
        ) : null}
      </p>
      <p className="small">
        {t(second ? "out2.read" : "out.read")}{" "}
        {second
          ? null
          : o.skill_test
          ? fill(t("out.skillTested"), { a: o.skill_test.development[0], b: o.skill_test.development[1], c: o.skill_test.real[0], d: o.skill_test.real[1] })
          : t("out.skillUntested")}
      </p>
      {agreement?.length ? (
        <>
          <p className="small">{t("out2.agree")}</p>
          <ul className="small">
            {agreement.map((x) => (
              <li key={x.start}>
                {fill(t("out2.agreeRow"), {
                  season: months(x.start, x.end),
                  dry: fmtNumber(x.both_below, locale, 0),
                  wet: fmtNumber(x.both_above, locale, 0),
                  opp: fmtNumber(x.opposite, locale, 0),
                })}
              </li>
            ))}
          </ul>
        </>
      ) : null}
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
                  {v === "rain" && o.skill_test ? <th scope="col">{t("out.skill")}</th> : null}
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
                    {v === "rain" && o.skill_test ? <td>{skillText(s.skill, locale, t)}</td> : null}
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
            <table className="data data--compact" aria-label={t(v === "rain" ? "out.perUnitRain" : "out.perUnitTemp")}>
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
        title={`${t("evidence.panel")} · ${title}`}
        unit={t("out.unitText")}
        period={months(o.seasons[0].start, o.seasons[o.seasons.length - 1].end)}
        source={
          <>
            {second ? "ECMWF SEAS5 · Copernicus C3S" : "NOAA CPC · NMME"} · <code>{o.dataset}</code>
          </>
        }
        method={method}
        status={<Tag>{t("out.evidenceType")}</Tag>}
      />
      <p className="small muted">{t(second ? "out2.attribution" : "out.attribution")}</p>
    </div>
  );
}
