import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDateTime, fmtInt } from "@/lib/format";
import type { Locale, Translator } from "@/lib/i18n";
import type { AdapterStatus, SourceFamily } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";

export const metadata: Metadata = { title: "Sources" };

const STATUS_ORDER: AdapterStatus[] = ["operational", "sample-verified", "blocked", "planned"];

export default async function SourcesPage() {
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
  const fams = [...res.data].sort((a, b) => a.id.localeCompare(b.id, "en", { numeric: true }));
  const reviewed = fams.filter((f) => f.group === "reviewed");
  const additional = fams.filter((f) => f.group !== "reviewed");
  const all = fams.flatMap((f) => f.datasets);
  const counts = STATUS_ORDER.map((s) => [s, all.filter((d) => d.adapter_status === s).length] as const);

  return (
    <>
      {header}
      <section className="card" aria-labelledby="src-legend">
        <h2 id="src-legend" style={{ marginTop: 0 }}>
          {t("sources.legend")}
        </h2>
        <p className="chip-row">
          {counts.map(([s, n]) => (
            <StatusChip key={s} kind="adapter" value={s} locale={locale} label={`${s}: ${n} ${t("sources.datasetsCount")}`} />
          ))}
        </p>
        <p className="small muted" style={{ marginBottom: 0 }}>
          {fams.length} {locale === "fr" ? "familles" : "families"} · {all.length} {t("sources.datasetsCount")}
        </p>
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
            : "—"}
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
          <div key={d.id} className="dataset">
            <div className="dataset__head">
              <StatusChip kind="adapter" value={d.adapter_status} locale={locale} prefix={t("sources.adapter")} />
              <span className="dataset__name">{d.name}</span>
              <code className="muted">{d.id}</code>
            </div>
            {d.description ? <p className="small">{d.description}</p> : null}
            <dl className="kv small">
              <dt>{t("sources.access")}</dt>
              <dd>
                <code>{d.access_mode}</code>
              </dd>
              <dt>{t("sources.auth")}</dt>
              <dd>
                {d.auth_required ? t("sources.yes") : t("sources.no")}
                {d.auth_note ? <span className="muted"> — {d.auth_note}</span> : null}
              </dd>
              <dt>{t("common.licence")}</dt>
              <dd>{d.license ?? "—"}</dd>
              <dt>{t("sources.redistribution")}</dt>
              <dd>{d.redistribution ?? "—"}</dd>
              {d.blocked_reason ? (
                <>
                  <dt>{t("sources.blocked")}</dt>
                  <dd>
                    <strong>{d.blocked_reason}</strong>
                  </dd>
                </>
              ) : null}
              <dt>{t("sources.next")}</dt>
              <dd>{d.next_step ?? "—"}</dd>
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
              <dt>{t("common.observations")}</dt>
              <dd>
                {d.observations > 0 ? (
                  <Link href={`/evidence?dataset_id=${encodeURIComponent(d.id)}`}>{fmtInt(d.observations, locale)}</Link>
                ) : (
                  fmtInt(0, locale)
                )}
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
