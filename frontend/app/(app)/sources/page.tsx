import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDate, fmtDateTime, fmtInt, na } from "@/lib/format";
import { indicatorName } from "@/lib/indicators-fr";
import { AcquisitionLine, ConnectionChip } from "@/components/readiness/Readiness";
import type { Locale, Translator } from "@/lib/i18n";
import type { AdapterStatus, SourceFamily } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";

export const metadata: Metadata = { title: "Sources" };

const STATUS_ORDER: AdapterStatus[] = ["operational", "sample-verified", "blocked", "planned"];

export default async function SourcesPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const statusFilter = STATUS_ORDER.find((s) => s === sp.status) ?? null;
  const { locale, t } = await getI18n();
  const res = await apiGet<SourceFamily[]>("/api/v1/sources");

  const header = (
    <div className="page-header">
      <p className="eyebrow">Data &amp; Methods</p>
      <h1>{t("sources.title")}</h1>
      <p className="lede">{t("sources.intro")}</p>
    </div>
  );
  if (!res.ok) {
    return (
      <>
        {header}
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  // ?status=operational (etc.) keeps only families with a dataset in that state, and only those datasets.
  const fams = [...res.data]
    .sort((a, b) => a.id.localeCompare(b.id, "en", { numeric: true }))
    .map((f) => (statusFilter ? { ...f, datasets: f.datasets.filter((d) => d.adapter_status === statusFilter) } : f))
    .filter((f) => !statusFilter || f.datasets.length > 0);
  const reviewed = fams.filter((f) => f.group === "reviewed");
  const additional = fams.filter((f) => f.group !== "reviewed");
  const all = res.data.flatMap((f) => f.datasets);
  const counts = STATUS_ORDER.map((s) => [s, all.filter((d) => d.adapter_status === s).length] as const);

  return (
    <>
      {header}
      <section className="card" aria-labelledby="src-legend">
        <h2 id="src-legend" style={{ marginTop: 0 }}>
          {t("sources.legend")}
        </h2>
        <ul className="chip-row chip-row--links">
          {counts.map(([s, n]) => (
            <li key={s}>
              <Link href={statusFilter === s ? "/sources" : `/sources?status=${s}`} aria-current={statusFilter === s ? "true" : undefined}>
                <StatusChip kind="adapter" value={s} locale={locale} label={`${statusLabelFor(s, t)}: ${fmtInt(n, locale)} ${t("sources.datasetsCount")}`} />
              </Link>
            </li>
          ))}
        </ul>
        <p className="small muted" style={{ marginBottom: 0 }}>
          {fmtInt(res.data.length, locale)} {t("sources.families")} · {fmtInt(all.length, locale)} {t("sources.datasetsCount")}.{" "}
          {t("sources.statusHelp")}
        </p>
        {statusFilter ? (
          <p className="small" role="status">
            {t("sources.filtered")}: <strong>{statusLabelFor(statusFilter, t)}</strong> · <Link href="/sources">{t("sources.showAll")}</Link>
          </p>
        ) : null}
      </section>

      <h2>{t("sources.reviewed")}</h2>
      {reviewed.length === 0 ? <EmptyState>{t("state.empty")}</EmptyState> : reviewed.map((f) => <Family key={f.id} f={f} locale={locale} t={t} />)}
      <h2>{t("sources.additional")}</h2>
      {additional.length === 0 ? (
        <EmptyState>{t("state.empty")}</EmptyState>
      ) : (
        additional.map((f) => <Family key={f.id} f={f} locale={locale} t={t} />)
      )}
    </>
  );
}

function hostOf(u: string): string {
  try {
    return new URL(u).hostname;
  } catch {
    return u;
  }
}

function statusLabelFor(s: AdapterStatus, t: Translator): string {
  return t(`sources.status.${s === "sample-verified" ? "sample" : s}` as "sources.status.planned");
}

function Family({ f, locale, t }: { f: SourceFamily; locale: Locale; t: Translator }) {
  return (
    <article className="card family" id={f.id} aria-labelledby={`fam-${f.id}`}>
      <div className="family__head">
        <h3 id={`fam-${f.id}`} style={{ marginTop: 0 }}>
          <span className="family__id">{f.id}</span>
          {f.name}
        </h3>
        <span className="small muted">
          {t("common.module")}:{" "}
          {f.modules.length
            ? f.modules.map((m, i) => (
                <span key={m}>
                  {i > 0 ? ", " : ""}
                  <Link href={`/modules/${m}`}>{m}</Link>
                </span>
              ))
            : na(locale)}
          {f.entry_url ? (
            <>
              {" · "}
              <a href={f.entry_url} target="_blank" rel="noopener noreferrer">
                {hostOf(f.entry_url)} ↗
              </a>
            </>
          ) : null}
        </span>
      </div>
      {f.connection ? (
        <div className="family__conn">
          <p className="chip-row" style={{ alignItems: "center" }}>
            <ConnectionChip c={f.connection} locale={locale} t={t} />
            <AcquisitionLine f={f} locale={locale} t={t} />
          </p>
          <ul className="small family__components" aria-label={t("conn.components")}>
            {f.connection.components.map((c) => (
              <li key={c.key}>
                <StatusChip kind="adapter" value={c.status} locale={locale} label={statusLabelFor(c.status, t)} />{" "}
                {locale === "fr" ? c.name_fr : c.name_en}
                {c.datasets.length ? (
                  <span className="muted">
                    {" "}
                    ({c.datasets.map((id, i) => (
                      <span key={id}>
                        {i > 0 ? ", " : ""}
                        <a href={`#ds-${id}`}>{id}</a>
                      </span>
                    ))})
                  </span>
                ) : (
                  <span className="muted"> · {t("conn.noDataset")}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {f.role ? <p className="small">{f.role}</p> : null}
      {f.priority ? (
        <p className="small muted">
          {locale === "fr" ? "Priorité" : "Priority"}: {f.priority}
        </p>
      ) : null}
      {f.datasets.length === 0 ? (
        <EmptyState>{locale === "fr" ? "Aucun jeu de données enregistré." : "No dataset registered."}</EmptyState>
      ) : (
        f.datasets.map((d) => (
          <div key={d.id} className="dataset" id={`ds-${d.id}`}>
            <div className="dataset__head">
              <StatusChip kind="adapter" value={d.adapter_status} locale={locale} prefix={t("sources.adapter")} />
              <span className="dataset__name">{d.name}</span>
              <code className="muted">{d.id}</code>
            </div>
            {d.description ? <p className="small">{d.description}</p> : null}
            <dl className="kv small">
              <dt>{t("sources.provider")}</dt>
              <dd>
                {d.original_provider ?? na(locale)}
                {d.distributing_platform && d.distributing_platform !== d.original_provider ? (
                  <span className="muted">
                    {" "}
                    · {t("sources.distributedBy")} {d.distributing_platform}
                  </span>
                ) : null}
              </dd>
              {d.indicators && d.indicators.length ? (
                <>
                  <dt>{t("sources.indicators")}</dt>
                  <dd>
                    {d.indicators.map((i, n) => (
                      <span key={i}>
                        {n > 0 ? ", " : ""}
                        {indicatorName(locale, i, i)}
                      </span>
                    ))}
                  </dd>
                </>
              ) : null}
              <dt>{t("sources.coverage")}</dt>
              <dd>
                {d.countries_with_data
                  ? `${fmtInt(d.countries_with_data, locale)} ${t("sources.countries")} · ${fmtDate(d.first_period ?? null, locale)} – ${fmtDate(d.last_period ?? null, locale)}`
                  : t("sources.noCoverage")}
              </dd>
              <dt>{t("sources.access")}</dt>
              <dd>
                <code>{d.access_mode}</code>
              </dd>
              <dt>{t("sources.auth")}</dt>
              <dd>
                {d.auth_required ? t("sources.yes") : t("sources.no")}
                {d.auth_note ? <span className="muted"> · {d.auth_note}</span> : null}
              </dd>
              <dt>{t("common.licence")}</dt>
              <dd>{d.license ?? na(locale)}</dd>
              <dt>{t("sources.redistribution")}</dt>
              <dd>{d.redistribution ?? na(locale)}</dd>
              {d.blocked_reason ? (
                <>
                  <dt>{t("sources.blocked")}</dt>
                  <dd>
                    <strong>{d.blocked_reason}</strong>
                  </dd>
                </>
              ) : null}
              <dt>{t("sources.next")}</dt>
              <dd>{d.next_step ?? na(locale)}</dd>
              <dt>{t("sources.lastRun")}</dt>
              <dd>
                {d.last_run ? (
                  <span className="chip-row" style={{ alignItems: "center" }}>
                    <StatusChip kind="run" value={d.last_run.status} locale={locale} />
                    <span>
                      {fmtDateTime(d.last_run.started_at, locale)} · {t("admin.scope")}: {d.last_run.scope}
                    </span>
                  </span>
                ) : (
                  <span className="muted">{t("sources.never")}</span>
                )}
                {d.last_success_at ? (
                  <span className="muted" style={{ display: "block" }}>
                    {t("overview.lastSuccess")}: {fmtDateTime(d.last_success_at, locale)}
                  </span>
                ) : null}
              </dd>
              <dt>{t("sources.acceptedValues")}</dt>
              <dd>
                {d.observations > 0 ? (
                  <Link href={`/evidence?dataset_id=${encodeURIComponent(d.id)}&availability=available`}>{fmtInt(d.observations, locale)}</Link>
                ) : (
                  fmtInt(0, locale)
                )}
                {d.records && d.records > d.observations ? (
                  <span className="muted">
                    {" "}
                    · {fmtInt(d.records - d.observations, locale)} {t("sources.placeholders")}
                  </span>
                ) : null}
              </dd>
              {d.cadence ? (
                <>
                  <dt>{locale === "fr" ? "Fréquence" : "Cadence"}</dt>
                  <dd>{d.cadence}</dd>
                </>
              ) : null}
              {d.verification_evidence ? (
                <>
                  <dt>{locale === "fr" ? "Vérification" : "Verification"}</dt>
                  <dd style={{ whiteSpace: "pre-line" }}>{d.verification_evidence}</dd>
                </>
              ) : null}
              {d.docs_url ? (
                <>
                  <dt>Docs</dt>
                  <dd>
                    <a href={d.docs_url} target="_blank" rel="noopener noreferrer">
                      {d.docs_url} ↗
                    </a>
                  </dd>
                </>
              ) : null}
            </dl>
          </div>
        ))
      )}
    </article>
  );
}
