import Link from "next/link";
import { Suspense } from "react";
import { apiGet } from "@/lib/api";
import { getServerToken } from "@/lib/auth-server";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { statusLabel } from "@/lib/i18n";
import { fmtDateTime, na } from "@/lib/format";
import type { BriefSummary } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { ReviewWorkspace } from "@/components/review/ReviewWorkspace";
import { OffsetPager } from "@/components/OffsetPager";

const PAGE = 50;

export const generateMetadata = pageTitle("shell.review.title");

const STATES = ["draft", "in_review", "changes_requested", "approved", "published", "corrected", "superseded"];

export default async function ReviewPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const state = typeof sp.state === "string" && STATES.includes(sp.state) ? sp.state : "";
  const brief = typeof sp.brief === "string" ? sp.brief : "";
  const oRaw = typeof sp.offset === "string" ? Number.parseInt(sp.offset, 10) : 0;
  const offset = Number.isFinite(oRaw) && oRaw > 0 ? oRaw : 0;
  const hrefFor = (o: number) => `/review?${new URLSearchParams({ ...(brief ? { brief } : {}), ...(state ? { state } : {}), offset: String(o) }).toString()}`;
  const { locale, t } = await getI18n();
  const token = await getServerToken();
  const res = token ? await apiGet<BriefSummary[]>("/api/v1/briefs", { state, offset, limit: PAGE }, token) : null;

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M9">M9</Link> · M5
        </p>
        <h1>{t("shell.review.title")}</h1>
        <p className="lede">{t("rv.intro")}</p>
      </div>

      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <ReviewWorkspace />
      </Suspense>

      {token ? (
        <section>
          <h2 id="rv-list">{t("rv.allBriefs")}</h2>
          <form className="filters" method="get" action="/review">
            {brief ? <input type="hidden" name="brief" value={brief} /> : null}
            <div className="field">
              <label htmlFor="rv-state">{t("brief.state")}</label>
              <select id="rv-state" name="state" defaultValue={state}>
                <option value="">{t("common.all")}</option>
                {STATES.map((s) => (
                  <option key={s} value={s}>
                    {statusLabel(locale, s)}
                  </option>
                ))}
              </select>
            </div>
            <button className="btn" type="submit">
              {t("common.apply")}
            </button>
            {state ? (
              <Link className="btn btn--secondary" href={brief ? `/review?brief=${brief}` : "/review"}>
                {t("common.reset")}
              </Link>
            ) : null}
          </form>
          {!res ? null : !res.ok ? (
            res.status === 401 || res.status === 403 ? (
              <p className="small muted">{t("brief.signinHint")}</p>
            ) : (
              <ErrorState t={t} status={res.status} message={res.message} />
            )
          ) : res.data.length === 0 ? (
            <EmptyState>{state ? t("state.empty") : t("review.none")}</EmptyState>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rv-list">
              <table className="data" aria-labelledby="rv-list">
                <thead>
                  <tr>
                    <th scope="col">{t("wb.briefTitle")}</th>
                    <th scope="col">{t("review.workflow")}</th>
                    <th scope="col">{t("brief.state")}</th>
                    <th scope="col">{t("brief.version")}</th>
                    <th scope="col">{t("review.created")}</th>
                  </tr>
                </thead>
                <tbody>
                  {res.data.map((b) => (
                    <tr key={b.id}>
                      <th scope="row">
                        <Link href={`/briefs/${b.id}`}>{b.title}</Link>
                        <div className="small muted">
                          <code>{b.id}</code> · <Link href={`/review?brief=${b.id}${state ? `&state=${state}` : ""}`}>{t("rv.openReview")}<span className="visually-hidden">: {b.title}</span></Link>
                        </div>
                      </th>
                      <td>
                        <code>{b.workflow}</code>
                      </td>
                      <td>
                        <StatusChip kind="brief" value={b.state} locale={locale} />
                      </td>
                      <td className="nowrap small">
                        v{b.current_version ?? na(locale)}
                        {b.published_version !== null ? ` · ${t("pub.publishedVersion")} v${b.published_version}` : ""}
                      </td>
                      <td className="nowrap">{fmtDateTime(b.created_at, locale)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {res?.ok ? <OffsetPager t={t} locale={locale} offset={offset} limit={PAGE} count={res.data.length} hrefFor={hrefFor} /> : null}
        </section>
      ) : null}
    </>
  );
}
