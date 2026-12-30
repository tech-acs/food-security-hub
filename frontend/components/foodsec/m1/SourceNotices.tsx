"use client";

import { useEffect, useState } from "react";
import { useAuth, useI18n } from "@/components/Providers";
import { StatusChip, Tag } from "@/components/StatusChip";
import { apiRequest } from "@/lib/api";
import { fmtDate, fmtInt, fmtMonth, fmtNumber } from "@/lib/format";
import { baseLocale, type Locale, type MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import { roleAtLeast } from "@/lib/roles";
import type { SourceNotice } from "@/lib/types";

/** The country's source notices: the approved ones that came with the summary; for analysts and above, every entry
 * with its review state (so a reviewer can compare a pending one with its document and approve it). */
export function useSourceNotices(iso3: string, published: SourceNotice[] | undefined): [SourceNotice[], (n: SourceNotice) => void] {
  const { auth } = useAuth();
  const staff = roleAtLeast(auth?.user.role, "analyst");
  const token = auth?.token;
  const [all, setAll] = useState<{ iso3: string; rows: SourceNotice[] } | null>(null);
  useEffect(() => {
    if (!staff || !token) return;
    let live = true;
    void apiRequest<{ notices: SourceNotice[] }>(`/api/v1/food-security/${iso3}/notices`, { token }).then((r) => {
      if (live && r.ok) setAll({ iso3, rows: r.data.notices });
    });
    return () => {
      live = false;
    };
  }, [staff, token, iso3]);
  const rows = staff && all?.iso3 === iso3 ? all.rows : (published ?? []);
  return [rows, (n) => setAll((a) => (a ? { ...a, rows: a.rows.map((x) => (x.id === n.id ? n : x)) } : a))];
}

/** A figure published as a rounded number of millions: "about 26.8 million". */
const millions = (v: number, locale: Locale) => fmtNumber(v / 1e6, locale, 1);

/** Published releases M1 does not hold as data, each in its own box, outside every series, map and median. */
export function SourceNotices({ notices, kinds, onChange }: { notices: SourceNotice[]; kinds: SourceNotice["kind"][]; onChange: (n: SourceNotice) => void }) {
  const rows = notices.filter((n) => kinds.includes(n.kind));
  return (
    <>
      {rows.map((n) => (
        <Notice key={n.id} n={n} onChange={onChange} />
      ))}
    </>
  );
}

function Notice({ n, onChange }: { n: SourceNotice; onChange: (n: SourceNotice) => void }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const span = (s: string, e: string) => `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
  const pct = (v: number) => `${fmtNumber(v, locale, 1)}%`;
  const internal = n.fingerprint !== undefined;
  const canReview = internal && roleAtLeast(auth?.user.role, "reviewer");

  async function decide(decision: "approved" | "withdrawn") {
    setBusy(true);
    setError(null);
    const r = await apiRequest<SourceNotice>(`/api/v1/source-notices/${n.id}/review`, { method: "POST", token: auth?.token, body: { decision, fingerprint: n.fingerprint } });
    setBusy(false);
    if (r.ok) onChange(r.data);
    else setError(r.message);
  }

  return (
    <aside className="m1-notice" aria-label={n.title[baseLocale(locale)]}>
      <p className="m1-notice__kind small">
        {t(`m1.no.k.${n.kind}` as MessageKey)} · {t("m1.no.notLoaded")}
      </p>
      <h3 className="m1-notice__title">{n.title[baseLocale(locale)]}</h3>
      <p className="small muted">
        {n.publisher}
        {n.document_date ? ` · ${fill(t("m1.no.documentDate"), { date: fmtDate(n.document_date, locale) })}` : ""}
      </p>
      {n.periods ? (
        <ul className="small">
          {n.periods.map((p) => (
            <li key={p.situation}>
              <strong>{fill(t("m1.no.people"), { n: millions(p.phase3plus, locale) })}</strong> · {span(p.start, p.end)}{" "}
              <Tag>{t(p.situation === "current" ? "m1.at.current_analysis" : "m1.at.projection")}</Tag> <Tag>{t(`m1.va.${p.validity}` as MessageKey)}</Tag>
              <div className="muted">{fill(t("m1.no.analysed"), { n: millions(p.population_analysed, locale) })}</div>
              {internal && p.reconciliation ? <div className={p.reconciliation.agrees ? "muted" : "m1-warn"}>{t(p.reconciliation.agrees ? "m1.no.agrees" : "m1.no.differs")}</div> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {n.survey ? (
        <>
          <ul className="small">
            {n.survey.estimates.map((e) => (
              <li key={e.measure}>
                {t(`m1.m.${e.measure}` as MessageKey)}: <strong>{pct(e.value)}</strong> ({pct(e.lower)}–{pct(e.upper)}, {n.survey!.interval}) · {fill(t("m1.no.children"), { n: fmtInt(e.n, locale) })}
              </li>
            ))}
          </ul>
          <p className="small">
            {fill(t("m1.no.fieldwork"), { period: span(`${n.survey.fieldwork.start}-01`, `${n.survey.fieldwork.end}-01`) })}{" "}
            {n.jme ? fill(t(n.jme.included ? "m1.no.jmeIn" : "m1.no.jmeOut"), { y: n.jme.latest_survey_year ?? "–", edition: n.jme.edition ?? "JME" }) : null}
          </p>
        </>
      ) : null}
      {n.areas ? (
        <p className="small">
          <strong>{fill(t("m1.no.areas"), { n: n.areas.serious_or_worse, of: n.areas.analysed })}</strong> · {span(n.areas.start, n.areas.end)}
        </p>
      ) : null}
      <p className="small">{n.scope[baseLocale(locale)]}</p>
      <p className="small muted">{n.caveat[baseLocale(locale)]}</p>
      <p className="small">
        {n.links.map((l, i) => (
          <span key={l.url}>
            {i ? " · " : ""}
            <a href={l.url} target="_blank" rel="noopener noreferrer">
              {l.label[baseLocale(locale)]}
            </a>
          </span>
        ))}
      </p>
      {!internal && n.review.reviewed_at ? <p className="small muted">{fill(t("m1.no.reviewed"), { date: fmtDate(n.review.reviewed_at, locale) })}</p> : null}
      {internal ? (
        <div className="m1-notice__staff small">
          <p>
            <StatusChip kind="review" value={n.review.state} locale={locale} label={t(`m1.no.st.${n.review.state}` as MessageKey)} />{" "}
            {n.loaded ? t("m1.no.retired") : null} {n.review.state !== "approved" ? t(n.transcribed_from === "document" ? "m1.no.fromDocument" : "m1.no.fromSecondary") : null}
          </p>
          {canReview ? (
            <p className="m1-actions">
              {n.review.state !== "approved" ? (
                <button type="button" className="btn btn--small" disabled={busy} onClick={() => decide("approved")}>
                  {t("m1.no.approve")}
                </button>
              ) : (
                <button type="button" className="btn btn--secondary btn--small" disabled={busy} onClick={() => decide("withdrawn")}>
                  {t("m1.no.withdraw")}
                </button>
              )}
            </p>
          ) : null}
          {error ? <p role="alert">{error}</p> : null}
        </div>
      ) : null}
    </aside>
  );
}
