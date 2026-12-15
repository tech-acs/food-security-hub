import Link from "next/link";
import type { Locale, Translator } from "@/lib/i18n";
import type { DeadlineItem, InsightCard, OverviewData } from "@/lib/types";
import { fmtDate, fmtInt, na } from "@/lib/format";
import { StatusChip } from "@/components/StatusChip";

function periodText(p: Record<string, unknown> | null, locale: Locale): string {
  if (!p) return "";
  if (typeof p.month === "string") return p.month;
  if (typeof p.year === "number" || typeof p.year === "string") return String(p.year);
  const start = typeof p.start === "string" ? p.start : null;
  const end = typeof p.end === "string" ? p.end : null;
  if (start && end) return `${fmtDate(start, locale)} – ${fmtDate(end, locale)}`;
  return "";
}

function Card({ c, t, locale }: { c: InsightCard; t: Translator; locale: Locale }) {
  const period = periodText(c.period, locale);
  return (
    <article className="insight card" aria-labelledby={`ins-${c.id}`}>
      <header className="insight__head">
        <h3 id={`ins-${c.id}`} className="insight__title">
          {c.title}
        </h3>
        <p className="chip-row">
          {c.kind === "publication" ? (
            <StatusChip kind="publication" value={c.publication_status} locale={locale} />
          ) : (
            <>
              <StatusChip kind="alert" value={c.review_status} locale={locale} />
              <span className="tag">{t("insight.experimental")}</span>
            </>
          )}
          <span className="tag">{c.kind === "publication" ? t("insight.reviewApproved") : t("insight.notPublished")}</span>
        </p>
      </header>
      <dl className="insight__body">
        <div>
          <dt>{t("insight.where")}</dt>
          <dd>
            {c.where}
            {period ? <span className="muted"> · {period}</span> : null}
          </dd>
        </div>
        <div>
          <dt>{t("insight.what")}</dt>
          <dd>{c.what_changed}</dd>
        </div>
        <div>
          <dt>{t("insight.why")}</dt>
          <dd>{c.why_it_matters || na(locale)}</dd>
        </div>
        <div>
          <dt>{t("insight.evidence")}</dt>
          <dd>
            <Link href={c.evidence.href}>
              {c.kind === "publication"
                ? `${t("insight.openBrief")} (${fmtInt(c.evidence.claims ?? 0, locale)} ${t("insight.claims")})`
                : `${t("insight.openAlert")} (${fmtInt(c.evidence.observations ?? 0, locale)} ${t("insight.records")})`}
            </Link>
            {c.limitations ? <div className="small muted">{c.limitations}</div> : null}
          </dd>
        </div>
      </dl>
    </article>
  );
}

const DEADLINE_KIND: Record<DeadlineItem["kind"], "deadline.action" | "deadline.followUp" | "deadline.verification" | "deadline.question"> = {
  action_deadline: "deadline.action",
  action_follow_up: "deadline.followUp",
  verification_due: "deadline.verification",
  question_deadline: "deadline.question",
};

export function OverviewInsights({ data, t, locale }: { data: OverviewData; t: Translator; locale: Locale }) {
  // Reviewed insights (published briefs) and experimental monitoring signals are never mixed in one list:
  // a signal is a rule firing on data that nobody has reviewed yet.
  const reviewed = data.insights.filter((c) => c.kind === "publication");
  const signals = data.insights.filter((c) => c.kind !== "publication");
  return (
    <>
      <section aria-labelledby="ins-h">
        <h2 id="ins-h">{t("insight.title")}</h2>
        <p className="muted small">{t("insight.intro")}</p>
        <h3 id="ins-rev-h">{t("insight.reviewedTitle")}</h3>
        <p className="muted small">{t("insight.reviewedIntro")}</p>
        {reviewed.length === 0 ? (
          <p className="state state--empty">
            {t("insight.reviewedNone")} <Link href="/library">{t("insight.libraryLink")}</Link>
          </p>
        ) : (
          <div className="insight-grid">
            {reviewed.map((c) => (
              <Card key={`${c.kind}-${c.id}`} c={c} t={t} locale={locale} />
            ))}
          </div>
        )}
        <h3 id="ins-sig-h">{t("insight.signalsTitle")}</h3>
        <p className="muted small">{t("insight.signalsIntro")}</p>
        {signals.length === 0 ? (
          <p className="state state--empty">{t("insight.signalsNone")}</p>
        ) : (
          <div className="insight-grid">
            {signals.map((c) => (
              <Card key={`${c.kind}-${c.id}`} c={c} t={t} locale={locale} />
            ))}
          </div>
        )}
      </section>

      {data.alerts || data.deadlines ? (
        <div className="grid-2">
          {data.alerts ? (
            <section className="card" aria-labelledby="alerts-h">
              <h2 id="alerts-h">{t("overview.alerts")}</h2>
              <p>
                <strong>{fmtInt(data.alerts.open, locale)}</strong> {t("overview.alertsOpen")} ·{" "}
                <strong>{fmtInt(data.alerts.escalated, locale)}</strong> {t("overview.alertsEscalated")}
              </p>
              <p className="small">
                <Link href="/early-warning">{t("overview.alertsLink")}</Link>
              </p>
            </section>
          ) : null}
          {data.deadlines ? (
            <section className="card" aria-labelledby="dl-h">
              <h2 id="dl-h">{t("overview.deadlines")}</h2>
              {data.deadlines.length === 0 ? (
                <p className="state state--empty">{t("overview.deadlinesNone")}</p>
              ) : (
                <ul className="checklist">
                  {data.deadlines.slice(0, 8).map((d, i) => (
                    <li key={`${d.kind}-${d.href}-${i}`}>
                      {d.overdue ? <StatusChip kind="flag" value="overdue" locale={locale} /> : <span className="tag">{fmtDate(d.date, locale)}</span>}
                      <span>
                        <Link href={d.href}>{d.title}</Link>{" "}
                        <span className="small muted">
                          {t(DEADLINE_KIND[d.kind])}
                          {d.owner ? ` · ${d.owner}` : ""}
                          {d.overdue ? ` · ${fmtDate(d.date, locale)}` : ""}
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
