import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getServerToken } from "@/lib/auth-server";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { statusLabel, type Locale, type Translator } from "@/lib/i18n";
import { fmtDateTime, fmtNumber, na } from "@/lib/format";
import type { AuditEvent, Brief, BriefClaim, BriefVersionSummary, EvidencePack, Publication } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { BriefBody } from "@/components/briefs/BriefBody";
import { ClaimCheckBox } from "@/components/briefs/ClaimCheckBox";
import { BriefActions } from "@/components/briefs/BriefActions";
import { ExportLinks } from "@/components/briefs/ExportLinks";
import { PublicationDownloads } from "@/components/PublicationDownloads";
import { DecisionBody, OlderChecks, RecommendationList } from "@/components/policy/parts";
import { PolicyWorkflow } from "@/components/policy/PolicyWorkflow";
import { VerificationPanel } from "@/components/verification/VerificationPanel";

export const generateMetadata = pageTitle("ev.brief", { robots: { index: false } });

function SignInNeeded({ t, id }: { t: Translator; id: string }) {
  return (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("auth.required")}</p>
        <p>{t("brief.signin")}</p>
        <p className="small muted">{t("brief.signinHint")}</p>
        <p>
          <Link className="btn" href={`/signin?next=/briefs/${encodeURIComponent(id)}`}>
            {t("auth.signIn")}
          </Link>
        </p>
      </div>
    </div>
  );
}

/** A figure summed over many areas rests on hundreds of observations: a long list is folded. */
function ObservationLinks({ ids, locale }: { ids: string[]; locale: Locale }) {
  if (!ids.length) return na(locale);
  const links = ids.map((o) => (
    <Link key={o} href={`/evidence/${o}`} className="obs-link" prefetch={false}>
      {o}
    </Link>
  ));
  return ids.length <= 5 ? (
    links
  ) : (
    <details className="disclosure">
      <summary>{fmtNumber(ids.length, locale)}</summary>
      {links}
    </details>
  );
}

function ClaimsTable({ claims, t, locale }: { claims: BriefClaim[]; t: Translator; locale: Locale }) {
  return (
    <section className="card">
      <h2 id="claims-h" style={{ marginTop: 0 }}>
        {t("brief.claims")} ({claims.length})
      </h2>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="claims-h">
        <table className="data" aria-labelledby="claims-h">
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col" className="num">
                {t("common.value")}
              </th>
              <th scope="col">{t("common.unit")}</th>
              <th scope="col">{t("brief.refs")}</th>
              <th scope="col">{t("brief.observations")}</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((c) => (
              <tr key={c.id} id={`claim-${c.id}`} className="claim-row">
                <th scope="row">
                  <code>{c.id}</code>
                  {c.label ? <div className="small muted">{c.label}</div> : null}
                </th>
                <td className="num">{typeof c.value === "number" ? fmtNumber(c.value, locale, 4) : String(c.value ?? na(locale))}</td>
                <td>{c.unit || na(locale)}</td>
                <td className="small">
                  {c.refs.map((r, i) => (
                    <span key={i} style={{ display: "block" }}>
                      <code>{r.run_id}</code> · <code>{r.path}</code>
                    </span>
                  ))}
                </td>
                <td className="small">
                  <ObservationLinks ids={c.observation_ids} locale={locale} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Sections({ b, t, locale, markChanged }: { b: Brief; t: Translator; locale: Locale; markChanged: boolean }) {
  const claims = new Map(b.claims.map((c) => [c.id, c]));
  const changed = new Set(b.changed_sections ?? []);
  // A policy brief also has its decision, first, and its recommendations, after the implications.
  const parts: { key: string; heading: string; content: React.ReactNode }[] = b.sections.map((s) => ({ ...s, content: <BriefBody text={s.body} claims={claims} locale={locale} /> }));
  if (b.decision) {
    const at = parts.findIndex((s) => s.key === "implications") + 1;
    parts.splice(at, 0, { key: "recommendations", heading: t("pb.j.recs"), content: <RecommendationList recs={b.recommendations ?? []} claims={claims} t={t} locale={locale} /> });
    parts.unshift({ key: "decision", heading: t("pb.s.decision"), content: <DecisionBody d={b.decision} claims={claims} t={t} locale={locale} /> });
  }
  return (
    <>
      {parts.map((s) => (
        <section key={s.key} className="card brief-section" aria-labelledby={`sec-${s.key}`}>
          <h2 id={`sec-${s.key}`} style={{ marginTop: 0 }}>
            {s.heading}{" "}
            {markChanged && changed.has(s.key) ? (
              <span className="tag tag--changed">
                <span aria-hidden="true">△ </span>
                {t("m5.changedInVersion")} v{b.version}
              </span>
            ) : null}
          </h2>
          {s.content}
        </section>
      ))}
    </>
  );
}

/** Notice for a fixed publication: kind, date, correction note and status. */
function PublicationNotice({ pub, t, locale, latestHref }: { pub: Publication; t: Translator; locale: Locale; latestHref?: string }) {
  const replaced = pub.status !== "current";
  return (
    <div className={`callout ${pub.kind === "correction" || replaced ? "callout--warning" : "callout--info"}`} role="note">
      <span className="callout__icon" aria-hidden="true">
        {replaced ? "!" : "✓"}
      </span>
      <div>
        <p className="callout__title">
          {t(`pubkind.${pub.kind}` as "pubkind.original")} · {t("pub.publishedOn")} {fmtDateTime(pub.published_at, locale)}
        </p>
        <p className="chip-row" style={{ alignItems: "center" }}>
          <StatusChip kind="publication" value={pub.status} locale={locale} prefix={t("pub.status")} label={t(`pubst.${pub.status}` as "pubst.current")} />
          <span className="tag">
            {t("brief.version")} {pub.brief_version}
          </span>
        </p>
        {pub.note ? (
          <p>
            <strong>{pub.kind === "correction" ? t("pub.correctionNote") : t("pub.note")}:</strong> {pub.note}
          </p>
        ) : null}
        {replaced && latestHref ? (
          <p>
            {t("pub.replaced")} <Link href={latestHref}>{t("pub.seeLatest")}</Link>
          </p>
        ) : null}
        <p className="small muted">
          {t("brief.contentHash")}: <code className="hash">{pub.content_hash}</code>
        </p>
      </div>
    </div>
  );
}

function aiLine(ai: unknown, label: string): string {
  if (!ai || typeof ai !== "object") return " · AI: none";
  const a = ai as { model?: string; prompt_version?: string; request_id?: string; applied_by?: string };
  return ` · ${label}: ${a.model ?? "?"} (${a.prompt_version ?? "?"}, request ${a.request_id ?? "?"})`;
}

export default async function BriefPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  const sp = await searchParams;
  const vRaw = typeof sp.version === "string" ? Number.parseInt(sp.version, 10) : NaN;
  const version = Number.isFinite(vRaw) && vRaw > 0 ? vRaw : undefined;
  const { locale, t } = await getI18n();
  const token = await getServerToken();

  const res = await apiGet<Brief>(`/api/v1/briefs/${encodeURIComponent(id)}`, { version }, token);
  const header = (
    <p className="breadcrumb">
      {token ? <Link href="/review">{t("nav.review")}</Link> : <Link href="/library">{t("nav.library")}</Link>} / <code>{id}</code>
    </p>
  );
  if (!res.ok) {
    return (
      <>
        {header}
        <h1>{res.status === 404 ? t("state.notFound") : t("review.list")}</h1>
        {res.status === 401 || res.status === 403 ? (
          <SignInNeeded t={t} id={id} />
        ) : res.status === 404 ? (
          <>
            <p>{token ? t("brief.notFound") : t("brief.notPublished")}</p>
            {!token ? <SignInNeeded t={t} id={id} /> : null}
          </>
        ) : (
          <ErrorState t={t} status={res.status} message={res.message} />
        )}
      </>
    );
  }
  const b = res.data;
  const internal = Array.isArray(b.publication_blockers);
  return internal ? <StaffView b={b} token={token!} t={t} locale={locale} header={header} /> : <PublicView b={b} t={t} locale={locale} header={header} />;
}

async function PublicView({ b, t, locale, header }: { b: Brief; t: Translator; locale: Locale; header: React.ReactNode }) {
  const history = await apiGet<Publication[]>("/api/v1/publications", { include_history: "true" });
  const pubs = history.ok ? history.data.filter((p) => p.brief_id === b.id) : [];
  const pub = b.publication ?? null;
  return (
    <>
      {header}
      <div className="page-header">
        <p className="eyebrow">
          {b.workflow} · M9 · {t("lib.title")}
        </p>
        <h1>{b.title}</h1>
        <p className="chip-row" style={{ alignItems: "center" }}>
          <StatusChip kind="brief" value={b.state} locale={locale} prefix={t("brief.state")} />
          <span className="tag">
            {t("pub.publishedVersion")} v{b.version}
          </span>
        </p>
      </div>
      {b.superseded_by_id ? (
        <div className="callout callout--warning" role="note">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <p>
            {t("pub.supersededBy")} <Link href={`/briefs/${b.superseded_by_id}`}>{t("pub.seeSuperseding")}</Link>
          </p>
        </div>
      ) : null}
      {pub ? <PublicationNotice pub={pub} t={t} locale={locale} latestHref={b.version !== b.published_version ? `/briefs/${b.id}` : undefined} /> : null}
      <OlderChecks b={b} t={t} />

      <div className="with-panel">
        <article>
          <Sections b={b} t={t} locale={locale} markChanged={false} />
          <ClaimsTable claims={b.claims} t={t} locale={locale} />
        </article>
        <aside aria-label={t("lib.downloads")}>
          <section className="card" aria-labelledby="dl-h">
            <h2 id="dl-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
              {t("lib.downloads")}
            </h2>
            {pub ? <PublicationDownloads pub={pub} t={t} locale={locale} /> : <p className="small muted">{t("lib.noFiles")}</p>}
            <p className="small muted">{t("lib.checksumHint")}</p>
          </section>
          {pubs.length > 1 ? (
            <section className="card" aria-labelledby="ph-h">
              <h2 id="ph-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
                {t("pub.history")}
              </h2>
              <ul className="plain-list">
                {pubs.map((p) => (
                  <li key={p.id}>
                    <Link href={`/briefs/${b.id}?version=${p.brief_version}`} aria-current={p.brief_version === b.version ? "page" : undefined}>
                      v{p.brief_version}
                    </Link>{" "}
                    · {t(`pubkind.${p.kind}` as "pubkind.original")} · {t(`pubst.${p.status}` as "pubst.current")} · {fmtDateTime(p.published_at, locale)}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          <section className="evidence-panel">
            <p className="evidence-panel__title">{t("brief.pack")}</p>
            <dl className="evidence-panel__list">
              <div>
                <dt>ID</dt>
                <dd>
                  <code>{b.evidence_pack_id}</code>
                </dd>
              </div>
              <div>
                <dt>{t("wb.snapshot")}</dt>
                <dd>
                  <code>{b.evidence_pack_snapshot_hash ?? na(locale)}</code>
                </dd>
              </div>
              <div>
                <dt>{t("brief.assumptions")}</dt>
                <dd>
                  {b.assumptions?.length ? (
                    <ul style={{ margin: 0, paddingLeft: "1rem" }}>
                      {b.assumptions.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  ) : (
                    t("common.none")
                  )}
                </dd>
              </div>
            </dl>
          </section>
        </aside>
      </div>
    </>
  );
}

function auditDetail(a: AuditEvent, locale: Locale): string {
  if (!a.detail) return "";
  return Object.entries(a.detail)
    .map(([k, v]) => `${k}: ${k === "from" || k === "to" ? statusLabel(locale, String(v)) : typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(" · ");
}

async function StaffView({ b, token, t, locale, header }: { b: Brief; token: string; t: Translator; locale: Locale; header: React.ReactNode }) {
  const [pack, versions, audit] = await Promise.all([
    apiGet<EvidencePack>(`/api/v1/evidence-packs/${encodeURIComponent(b.evidence_pack_id)}`, undefined, token),
    apiGet<BriefVersionSummary[]>(`/api/v1/briefs/${encodeURIComponent(b.id)}/versions`, undefined, token),
    apiGet<AuditEvent[]>(`/api/v1/briefs/${encodeURIComponent(b.id)}/audit`, undefined, token),
  ]);
  const current = b.current_version ?? b.version;
  const viewingCurrent = b.version === current;
  const blockers = b.publication_blockers ?? [];
  const pub = b.publication ?? null;

  return (
    <>
      {header}
      <div className="page-header">
        <p className="eyebrow">{b.workflow} · M9</p>
        <h1>{b.title}</h1>
        <p className="chip-row" style={{ alignItems: "center" }}>
          <StatusChip kind="brief" value={b.state} locale={locale} prefix={t("brief.state")} />
          <span className="tag">
            {t("m5.viewing")} v{b.version}
          </span>
          <span className="tag">
            {t("m5.currentVersion")} v{current}
          </span>
          <span className="tag">{b.published_version !== null ? `${t("pub.publishedVersion")} v${b.published_version}` : t("pub.notPublished")}</span>
        </p>
      </div>

      {!viewingCurrent ? (
        <div className="callout callout--info" role="note">
          <span className="callout__icon" aria-hidden="true">
            ○
          </span>
          <p>
            {t("m5.viewingOld")} v{b.version}. <Link href={`/briefs/${b.id}`}>{t("m5.viewCurrent")} (v{current})</Link>
          </p>
        </div>
      ) : null}
      {b.evidence_status?.updates_available ? (
        <div className="callout callout--warning" role="alert">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div>
            <p className="callout__title">{t("m5.updatesAvailable")}</p>
            <p>{t("m5.updatesBody")}</p>
            {b.evidence_status.note ? <p className="small">{b.evidence_status.note}</p> : null}
            {b.evidence_status.stale_runs.length ? (
              <p className="small">
                {t("m5.staleRuns")}:{" "}
                {b.evidence_status.stale_runs.map((r) => (
                  <code key={r}>{r} </code>
                ))}
              </p>
            ) : null}
            {b.evidence_status.changed_notices?.length ? (
              <p className="small">
                {t("m5.changedNotices")}:{" "}
                {b.evidence_status.changed_notices.map((r) => (
                  <code key={r}>{r} </code>
                ))}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
      {b.superseded_by_id ? (
        <div className="callout callout--warning" role="note">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <p>
            {t("pub.supersededBy")} <Link href={`/briefs/${b.superseded_by_id}`}>{t("pub.seeSuperseding")}</Link>
          </p>
        </div>
      ) : null}
      {pub ? <PublicationNotice pub={pub} t={t} locale={locale} /> : null}
      <OlderChecks b={b} t={t} />

      {b.decision && viewingCurrent ? (
        <PolicyWorkflow briefId={b.id} version={current} state={b.state} claims={b.claims} sections={b.sections} reviewStages={b.review_stages ?? []} publishedVersion={b.published_version} />
      ) : null}

      {b.decision ? null : <BriefActions
        briefId={b.id}
        state={b.state}
        currentVersion={current}
        viewingVersion={b.version}
        sections={viewingCurrent ? b.sections : null}
        reviewStages={b.review_stages ?? []}
        publishedVersion={b.published_version}
      />}

      <div className="with-panel">
        <article>
          {b.changed_sections?.length ? (
            <p className="small">
              <span className="tag tag--changed">
                <span aria-hidden="true">△ </span>
                {t("m5.changed")}
              </span>{" "}
              {b.changed_sections.join(", ")} ({b.edit_kind})
            </p>
          ) : null}
          <Sections b={b} t={t} locale={locale} markChanged />
          <ClaimsTable claims={b.claims} t={t} locale={locale} />
        </article>

        <aside aria-label={t("brief.pack")}>
          <section className={`card blockers ${blockers.length ? "blockers--open" : "blockers--clear"}`} aria-labelledby="bl-h">
            <h2 id="bl-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
              {t("pub.blockers")}
            </h2>
            {blockers.length ? (
              <ul className="checklist small">
                {blockers.map((x, i) => (
                  <li key={i}>
                    <StatusChip kind="check" value="failed" locale={locale} label={t("pub.blocker")} />
                    <span>{x}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p>
                <StatusChip kind="check" value="passed" locale={locale} label={t("pub.noBlockers")} />
              </p>
            )}
            <p className="small muted">{t("pub.blockersNote")}</p>
            <p className="small">
              <Link href={b.decision ? "#pb-review" : `/review?brief=${b.id}`}>{t("rv.openReview")}</Link>
            </p>
          </section>

          <ClaimCheckBox check={b.claim_check} t={t} locale={locale} explain />

          {pub ? (
            <section className="card" aria-labelledby="pdl-h">
              <h2 id="pdl-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
                {t("lib.downloads")}
              </h2>
              <PublicationDownloads pub={pub} t={t} locale={locale} compact />
            </section>
          ) : null}
          <ExportLinks briefId={b.id} version={b.version} published={pub !== null} policy={!!b.decision} />

          <section className="evidence-panel">
            <p className="evidence-panel__title">{t("brief.pack")}</p>
            <dl className="evidence-panel__list">
              <div>
                <dt>ID</dt>
                <dd>
                  <code>{b.evidence_pack_id}</code>
                </dd>
              </div>
              <div>
                <dt>{t("wb.snapshot")}</dt>
                <dd>
                  <code>{pack.ok ? pack.data.snapshot_hash : (b.evidence_pack_snapshot_hash ?? `${na(locale)} (${pack.message})`)}</code>
                </dd>
              </div>
              {pack.ok ? (
                <div>
                  <dt>{t("common.status")}</dt>
                  <dd>
                    {pack.data.status}
                    {pack.data.frozen_at ? ` · ${fmtDateTime(pack.data.frozen_at, locale)}` : ""}
                    {pack.data.restricted ? ` · ${t("m5.restricted")}` : ""}
                  </dd>
                </div>
              ) : null}
              <div>
                <dt>{t("brief.contentHash")}</dt>
                <dd>
                  <code>{b.content_hash}</code>
                </dd>
              </div>
              <div>
                <dt>{t("brief.generation")}</dt>
                <dd>
                  {b.generation?.method}
                  {aiLine(b.generation?.ai, t("brief.aiAssisted"))} · {fmtDateTime(b.generation?.generated_at, locale)}
                </dd>
              </div>
              <div>
                <dt>{t("act.stages")}</dt>
                <dd>{(b.review_stages ?? []).map((s) => t(`stage.${s}` as "stage.technical")).join(", ") || na(locale)}</dd>
              </div>
              <div>
                <dt>{t("brief.assumptions")}</dt>
                <dd>
                  {b.assumptions?.length ? (
                    <ul style={{ margin: 0, paddingLeft: "1rem" }}>
                      {b.assumptions.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  ) : (
                    t("common.none")
                  )}
                </dd>
              </div>
            </dl>
          </section>
        </aside>
      </div>

      <section className="card">
        <h2 id="ver-h" style={{ marginTop: 0 }}>
          {t("m5.versions")}
        </h2>
        {!versions.ok ? (
          <ErrorState t={t} status={versions.status} message={versions.message} />
        ) : (
          <nav aria-labelledby="ver-h">
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m5.versions")}>
              <table className="data" aria-label={t("m5.versions")}>
                <thead>
                  <tr>
                    <th scope="col">{t("brief.version")}</th>
                    <th scope="col">{t("m5.editKind")}</th>
                    <th scope="col">{t("m5.changed")}</th>
                    <th scope="col">{t("brief.claimCheckShort")}</th>
                    <th scope="col">{t("pub.status")}</th>
                    <th scope="col">{t("review.created")}</th>
                  </tr>
                </thead>
                <tbody>
                  {[...versions.data].reverse().map((v) => (
                    <tr key={v.version} className={v.version === b.version ? "row--selected" : undefined}>
                      <th scope="row">
                        <Link href={`/briefs/${b.id}?version=${v.version}`} aria-current={v.version === b.version ? "page" : undefined}>
                          v{v.version}
                        </Link>
                        {v.version === current ? <span className="small muted"> · {t("m5.current")}</span> : null}
                        {v.note ? <div className="small muted">{v.note}</div> : null}
                      </th>
                      <td>
                        <code>{v.edit_kind ?? na(locale)}</code>
                        {v.parent_version ? <div className="small muted">← v{v.parent_version}</div> : null}
                      </td>
                      <td className="small">{v.changed_sections?.length ? v.changed_sections.join(", ") : na(locale)}</td>
                      <td>
                        <StatusChip kind="check" value={v.claim_check_passed ? "passed" : "failed"} locale={locale} />
                      </td>
                      <td>
                        {v.publication ? (
                          <StatusChip
                            kind="publication"
                            value={v.publication.status}
                            locale={locale}
                            label={`${t(`pubkind.${v.publication.kind}` as "pubkind.original")} · ${t(`pubst.${v.publication.status}` as "pubst.current")}`}
                          />
                        ) : (
                          <span className="muted small">{t("pub.notPublished")}</span>
                        )}
                      </td>
                      <td className="nowrap small">
                        {fmtDateTime(v.created_at, locale)}
                        {v.created_by ? <div className="muted">{v.created_by_name ?? <code>{v.created_by.slice(0, 8)}</code>}</div> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </nav>
        )}
      </section>

      <VerificationPanel briefId={b.id} headingId="vr-brief-h" />

      <section className="card">
        <details className="disclosure">
          <summary>
            <h2 id="audit-h" className="summary-heading">
              {t("m5.audit")} {audit.ok ? `(${audit.data.length})` : ""}
            </h2>
          </summary>
          {!audit.ok ? (
            <ErrorState t={t} status={audit.status} message={audit.message} />
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="audit-h">
              <table className="data" aria-labelledby="audit-h">
                <thead>
                  <tr>
                    <th scope="col">{t("m5.when")}</th>
                    <th scope="col">{t("m5.auditAction")}</th>
                    <th scope="col">{t("m5.actor")}</th>
                    <th scope="col">{t("common.details")}</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.data.map((a, i) => (
                    <tr key={i}>
                      <th scope="row" className="nowrap small">
                        {fmtDateTime(a.at, locale)}
                      </th>
                      <td>
                        <code>{a.action}</code>
                      </td>
                      <td>{a.actor ?? (a.actor_id ? <code>{a.actor_id.slice(0, 8)}</code> : t("m5.system"))}</td>
                      <td className="small">{auditDetail(a, locale)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </details>
      </section>
    </>
  );
}
