import Link from "next/link";
import type { Locale, Translator } from "@/lib/i18n";
import { fmtNumber } from "@/lib/format";
import { fill } from "@/lib/m1";
import type { WatchRule } from "@/lib/types";
import { StatusChip } from "../StatusChip";

/** Public documentation of every watch rule: logic, thresholds, inputs, limitations and trigger policy. */
export function WatchRules({ rules, t, locale, headingLevel = 2 }: { rules: WatchRule[]; t: Translator; locale: Locale; headingLevel?: 2 | 3 }) {
  const H = `h${headingLevel}` as "h2";
  const S = `h${headingLevel + 1}` as "h3";
  return (
    <section aria-labelledby="rules-h">
      <H id="rules-h">{t("ew.rules")}</H>
      <p className="small muted">{t("ew.rulesIntro")}</p>
      <div className="rule-list">
        {rules.map((r) => (
          <article key={r.id} className={`card rule${r.active ? "" : " rule--inactive"}`} aria-labelledby={`rule-${r.id}`}>
            <S id={`rule-${r.id}`} style={{ marginTop: 0 }}>
              <code>{r.id}</code> {r.title}
            </S>
            <p className="chip-row" style={{ alignItems: "center" }}>
              <span className="tag">v{r.version}</span>
              <ExperimentalBadge t={t} status={r.status} />
              <StatusChip
                kind="check"
                value={r.active ? "passed" : "failed"}
                locale={locale}
                label={r.active ? t("ew.active") : t("ew.inactive")}
                prefix={t("ew.ruleState")}
              />
              <Link className="small" href={`/modules/${r.module_id}`}>
                {r.module_id}
              </Link>
            </p>
            {!r.active ? (
              <div className="callout callout--warning" role="note">
                <span className="callout__icon" aria-hidden="true">
                  !
                </span>
                <div>
                  <p className="callout__title">{t("ew.inactiveTitle")}</p>
                  {r.inactive_reason ? <p>{r.inactive_reason}</p> : null}
                  <p className="small">{t("ew.inactiveExplain")}</p>
                </div>
              </div>
            ) : null}
            <p>
              <strong>{t("module.question")}:</strong> {r.question}
            </p>
            <dl className="kv kv--compact">
              <div>
                <dt>{t("ew.logic")}</dt>
                <dd>{r.logic}</dd>
              </div>
              <div>
                <dt>{t("ew.inputs")}</dt>
                <dd>
                  <ul className="plain-list">
                    {(Array.isArray(r.inputs) ? r.inputs : [String(r.inputs)]).map((x, i) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                </dd>
              </div>
              <div>
                <dt>{t("ew.thresholds")}</dt>
                <dd>
                  <ul className="plain-list">
                    {Object.entries(r.thresholds ?? {}).map(([k, v]) => (
                      <li key={k}>
                        <code>{k}</code> = {typeof v === "number" ? fmtNumber(v, locale, 4) : String(v)}
                      </li>
                    ))}
                  </ul>
                </dd>
              </div>
              <div>
                <dt>{t("ew.limitations")}</dt>
                <dd>{r.limitations}</dd>
              </div>
              <div>
                <dt>{t("ew.triggerMode")}</dt>
                <dd>
                  <code>{r.trigger_mode}</code> · {r.trigger_mode === "analyst_review" ? t("ew.analystReview") : r.trigger_mode}
                </dd>
              </div>
              <div>
                <dt>{t("ew.automated")}</dt>
                <dd>
                  <StatusChip
                    kind="check"
                    value={r.automated_trigger_allowed ? "passed" : "failed"}
                    locale={locale}
                    label={r.automated_trigger_allowed ? t("ew.yes") : t("ew.no")}
                  />{" "}
                  {r.policy_reason}
                </dd>
              </div>
              <div>
                <dt>{t("ew.evaluation")}</dt>
                <dd>
                  {r.evaluation
                    ? fill(t("ew.tested"), {
                        from: r.evaluation.years[0],
                        to: r.evaluation.years[1],
                        n: r.evaluation.countries,
                        cut: Math.abs(r.evaluation.shortfall_pct),
                        hit: fmtNumber(r.evaluation.hit_rate_pct, locale, 0),
                        events: r.evaluation.events,
                        quiet: fmtNumber(r.evaluation.false_alarm_rate_pct, locale, 0),
                        far: fmtNumber(r.evaluation.false_alarm_ratio_pct, locale, 0),
                      })
                    : t("ew.noEvaluation")}
                </dd>
              </div>
            </dl>
          </article>
        ))}
      </div>
    </section>
  );
}

export function ExperimentalBadge({ t, status }: { t: Translator; status: string }) {
  return status === "experimental" ? (
    <span className="tag tag--experimental">
      <span aria-hidden="true">⚗ </span>
      {t("ew.experimental")}
    </span>
  ) : (
    <span className="tag">{status}</span>
  );
}

/** The standing statement shown wherever watch rules or alerts appear. */
export function ExperimentalNotice({ t }: { t: Translator }) {
  return (
    <div className="callout callout--warning" role="note">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("ew.noticeTitle")}</p>
        <p>{t("ew.notice")}</p>
      </div>
    </div>
  );
}
