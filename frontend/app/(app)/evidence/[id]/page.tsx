import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDate, fmtDateTime, fmtNumber, na } from "@/lib/format";
import type { Commodity, ObservationDetail } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { StatusChip, Tag } from "@/components/StatusChip";
import { EvidencePanel } from "@/components/EvidencePanel";
import { indicatorDefinition } from "@/lib/indicators-fr";

export const metadata: Metadata = { title: "Evidence record" };

type SP = Promise<Record<string, string | string[] | undefined>>;

function safeBack(v: unknown): string {
  // Only accept a query string for /evidence (no open redirects).
  if (typeof v !== "string" || !v.startsWith("?") || v.includes("//")) return "/evidence";
  return `/evidence${v}`;
}

export default async function EvidenceRecordPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: SP }) {
  const { id } = await params;
  const sp = await searchParams;
  const back = safeBack(sp.back);
  const { locale, t } = await getI18n();
  const res = await apiGet<ObservationDetail>(`/api/v1/observations/${encodeURIComponent(id)}`);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{t("evidence.panel")}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  const o = res.data;
  const commodities = o.commodity_id ? await apiGet<Commodity[]>("/api/v1/commodities", { iso3: o.geography.iso3 }) : null;
  const commodityName = commodities?.ok ? commodities.data.find((c) => c.id === o.commodity_id)?.name : undefined;
  const s = o.source;

  return (
    <>
      <p className="breadcrumb">
        <Link href={back}>← {t("evidence.back")}</Link>
      </p>
      <div className="page-header">
        <p className="eyebrow">
          {t("evidence.panel")} · <code>{o.observation_id}</code>
        </p>
        <h1>
          {o.indicator.name}
          {commodityName ? ` · ${commodityName}` : ""}
        </h1>
        <p className="lede">
          {o.geography.label} · <Link href={`/countries/${o.geography.iso3}`}>{o.geography.iso3}</Link>
        </p>
      </div>

      {o.is_demo ? (
        <div className="callout callout--critical" role="note">
          <span className="callout__icon" aria-hidden="true">
            ⚠
          </span>
          <p>{t("demo.banner")}</p>
        </div>
      ) : null}

      <div className="with-panel">
        <div>
          <section className="card" aria-labelledby="ev-value">
            <h2 id="ev-value">{t("common.value")}</h2>
            <p className="result-figure">
              {fmtNumber(o.value, locale, 4)} <span style={{ fontSize: "1.1rem" }}>{o.unit}</span>
            </p>
            <dl className="kv">
              <dt>{t("common.original")}</dt>
              <dd>{o.original_value !== null ? `${fmtNumber(o.original_value, locale, 4)} ${o.original_unit ?? ""}` : na(locale)}</dd>
              <dt>{t("evidence.transformation")}</dt>
              <dd>{o.transformation ?? na(locale)}</dd>
              <dt>{t("common.referencePeriod")}</dt>
              <dd>
                {fmtDate(o.period.start, locale)} – {fmtDate(o.period.end, locale)}
                {o.period.publication_date ? ` · ${t("evidence.published")} ${fmtDate(o.period.publication_date, locale)}` : ""}
              </dd>
              <dt>{t("evidence.geography")}</dt>
              <dd>
                {o.geography.label} ({o.geography.level}
                {o.geography.market_id ? `, ${o.geography.market_id}` : ""})
              </dd>
              <dt>{t("common.commodity")}</dt>
              <dd>
                {commodityName ?? na(locale)} {o.commodity_id ? <code className="muted">{o.commodity_id}</code> : null}
              </dd>
              <dt>{t("common.priceType")}</dt>
              <dd>
                {o.price_type ?? na(locale)} · {o.currency ?? na(locale)} · {t("evidence.grade")}: {o.grade ?? na(locale)}
              </dd>
              <dt>{t("evidence.definition")}</dt>
              <dd>{indicatorDefinition(locale, o.indicator.id, o.indicator.definition)}</dd>
            </dl>
          </section>

          <section className="card" aria-labelledby="ev-source">
            <h2 id="ev-source">{t("common.source")}</h2>
            <dl className="kv">
              <dt>{t("evidence.provider")}</dt>
              <dd>{s.original_provider ?? na(locale)}</dd>
              <dt>{t("evidence.platform")}</dt>
              <dd>{s.distributing_platform ?? na(locale)}</dd>
              <dt>{t("evidence.dataset")}</dt>
              <dd>
                {s.dataset_name} <code>{s.dataset_id}</code> ·{" "}
                <Link href={`/sources#${s.family_id}`}>{s.family_id}</Link>
              </dd>
              <dt>{t("evidence.release")}</dt>
              <dd>
                {s.release_label ?? na(locale)}
                {s.release_id ? (
                  <>
                    {" "}
                    <code className="muted">{s.release_id}</code>
                  </>
                ) : null}
              </dd>
              <dt>{t("evidence.retrieved")}</dt>
              <dd>{fmtDateTime(s.retrieved_at, locale)}</dd>
              <dt>{t("evidence.checksum")}</dt>
              <dd>
                <code>{s.checksum_sha256 ?? na(locale)}</code>
              </dd>
              <dt>{t("common.licence")}</dt>
              <dd>{s.license ?? na(locale)}</dd>
              <dt>{t("evidence.redistribution")}</dt>
              <dd>{s.redistribution ?? na(locale)}</dd>
              <dt>{t("evidence.links")}</dt>
              <dd>
                {s.dataset_page ? (
                  <a href={s.dataset_page} rel="noopener noreferrer" target="_blank">
                    {locale === "fr" ? "Page du jeu de données" : "Dataset page"} ↗
                  </a>
                ) : null}
                {s.dataset_page && s.source_url ? " · " : null}
                {s.source_url ? (
                  <a href={s.source_url} rel="noopener noreferrer" target="_blank">
                    {locale === "fr" ? "Fichier source" : "Source file"} ↗
                  </a>
                ) : null}
                {!s.dataset_page && !s.source_url ? na(locale) : null}
                {s.source_record_id ? (
                  <span className="small muted" style={{ display: "block" }}>
                    source_record_id: <code>{s.source_record_id}</code>
                  </span>
                ) : null}
              </dd>
            </dl>
          </section>

          <section className="card" aria-labelledby="ev-status">
            <h2 id="ev-status">{t("common.status")}</h2>
            <dl className="kv">
              <dt>{t("common.evidenceType")}</dt>
              <dd>
                <span className="tag">{o.status.evidence_type}</span>
              </dd>
              <dt>{t("common.availability")}</dt>
              <dd>
                <StatusChip kind="availability" value={o.status.availability} locale={locale} />
              </dd>
              <dt>{t("common.freshness")}</dt>
              <dd>
                <StatusChip kind="freshness" value={o.status.freshness} locale={locale} />
              </dd>
              <dt>{t("common.validation")}</dt>
              <dd>
                <StatusChip kind="validation" value={o.status.validation} locale={locale} />
              </dd>
              {o.status.missing_reason ? (
                <>
                  <dt>{t("common.missingReason")}</dt>
                  <dd>{o.status.missing_reason}</dd>
                </>
              ) : null}
              {o.status.suppression_reason ? (
                <>
                  <dt>Suppression</dt>
                  <dd>{o.status.suppression_reason}</dd>
                </>
              ) : null}
              <dt>{t("common.flags")}</dt>
              <dd>
                {o.quality_flags.length ? (
                  <span className="chip-row">
                    {o.quality_flags.map((q) => (
                      <Tag key={q} flag>
                        {q}
                      </Tag>
                    ))}
                  </span>
                ) : (
                  t("common.none")
                )}
              </dd>
              <dt>{t("evidence.methodVersion")}</dt>
              <dd>
                <code>{o.method_version ?? na(locale)}</code>
              </dd>
              <dt>upstream_key</dt>
              <dd>
                <code>{o.upstream_key ?? na(locale)}</code>
              </dd>
            </dl>
          </section>

          <section className="card" aria-labelledby="ev-rev">
            <h2 id="ev-rev">{t("evidence.revisions")}</h2>
            {o.revisions.length === 0 ? (
              <p className="muted">{t("evidence.revisionsNone")}</p>
            ) : (
              <pre className="mono small" style={{ whiteSpace: "pre-wrap" }}>
                {JSON.stringify(o.revisions, null, 2)}
              </pre>
            )}
            <h3>{t("evidence.sharedUpstream")}</h3>
            {o.shared_upstream.length === 0 ? (
              <p className="muted">{t("evidence.sharedNone")}</p>
            ) : (
              <pre className="mono small" style={{ whiteSpace: "pre-wrap" }}>
                {JSON.stringify(o.shared_upstream, null, 2)}
              </pre>
            )}
          </section>
        </div>

        <EvidencePanel
          t={t}
          unit={o.unit}
          period={`${fmtDate(o.period.start, locale)} – ${fmtDate(o.period.end, locale)}`}
          source={`${s.original_provider ?? s.dataset_name} · ${s.distributing_platform ?? ""}`}
          method={<code>{o.method_version ?? na(locale)}</code>}
          status={
            <>
              <StatusChip kind="availability" value={o.status.availability} locale={locale} />
              <StatusChip kind="freshness" value={o.status.freshness} locale={locale} />
              <StatusChip kind="validation" value={o.status.validation} locale={locale} />
            </>
          }
        />
      </div>
    </>
  );
}
