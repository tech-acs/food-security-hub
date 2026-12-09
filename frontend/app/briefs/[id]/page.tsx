import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getServerToken } from "@/lib/auth-server";
import { getI18n } from "@/lib/locale-server";
import type { Locale, Translator } from "@/lib/i18n";
import { fmtDateTime, fmtNumber } from "@/lib/format";
import type { Brief, BriefClaim, EvidencePack } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";

export const metadata: Metadata = { title: "Brief", robots: { index: false } };

function claimText(c: BriefClaim, locale: Locale): string {
  const v = typeof c.value === "number" ? fmtNumber(c.value, locale, 4) : String(c.value ?? "—");
  const refs = c.refs.map((r) => `${r.run_id} · ${r.path}`).join("; ");
  return `${c.id}: ${v}${c.unit ? ` ${c.unit}` : ""}${c.label ? ` (${c.label})` : ""} — ${refs}`;
}

/** Render a section body, turning [cN] markers into links to the claim table (with a tooltip). */
function Body({ text, claims, locale }: { text: string; claims: Map<string, BriefClaim>; locale: Locale }) {
  return (
    <>
      {text.split("\n").map((line, li) => (
        <p key={li}>
          {line.split(/(\[c\d+\])/g).map((part, pi) => {
            const m = /^\[(c\d+)\]$/.exec(part);
            if (!m) return <span key={pi}>{part}</span>;
            const c = claims.get(m[1]);
            return (
              <a
                key={pi}
                href={`#claim-${m[1]}`}
                className={c ? "claim-marker" : "claim-marker claim-marker--missing"}
                title={c ? claimText(c, locale) : `${m[1]}: not found in claims`}
                aria-label={c ? `Claim ${claimText(c, locale)}` : `${m[1]}: not found in claims`}
              >
                [{m[1]}]
              </a>
            );
          })}
        </p>
      ))}
    </>
  );
}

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

export default async function BriefPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { locale, t } = await getI18n();
  const token = await getServerToken();

  const header = (
    <p className="breadcrumb">
      <Link href="/review">{t("nav.review")}</Link> / <code>{id}</code>
    </p>
  );
  if (!token) {
    return (
      <>
        {header}
        <h1>{t("review.list")}</h1>
        <SignInNeeded t={t} id={id} />
      </>
    );
  }

  const res = await apiGet<Brief>(`/api/v1/briefs/${encodeURIComponent(id)}`, undefined, token);
  if (!res.ok) {
    return (
      <>
        {header}
        <h1>{res.status === 404 ? t("state.notFound") : t("review.list")}</h1>
        {res.status === 401 || res.status === 403 ? (
          <SignInNeeded t={t} id={id} />
        ) : res.status === 404 ? (
          <p>{t("brief.notFound")}</p>
        ) : (
          <ErrorState t={t} status={res.status} message={res.message} />
        )}
      </>
    );
  }
  const b = res.data;
  const pack = await apiGet<EvidencePack>(`/api/v1/evidence-packs/${encodeURIComponent(b.evidence_pack_id)}`, undefined, token);
  const claims = new Map(b.claims.map((c) => [c.id, c]));
  const problems = b.claim_check?.problems ?? [];

  return (
    <>
      {header}
      <div className="page-header">
        <p className="eyebrow">
          {b.workflow} · M9
        </p>
        <h1>{b.title}</h1>
        <p className="chip-row" style={{ alignItems: "center" }}>
          <StatusChip kind="brief" value={b.state} locale={locale} prefix={t("brief.state")} />
          <span className="tag">
            {t("brief.version")} {b.version}
          </span>
          {b.published_version !== null ? <span className="tag">published v{b.published_version}</span> : null}
        </p>
      </div>

      <div className="with-panel">
        <article>
          {b.sections.map((s) => (
            <section key={s.key} className="card brief-section" aria-labelledby={`sec-${s.key}`}>
              <h2 id={`sec-${s.key}`} style={{ marginTop: 0 }}>
                {s.heading}
              </h2>
              <Body text={s.body} claims={claims} locale={locale} />
            </section>
          ))}

          <section className="card" aria-labelledby="claims-h">
            <h2 id="claims-h" style={{ marginTop: 0 }}>
              {t("brief.claims")} ({b.claims.length})
            </h2>
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="claims-h">
              <table className="data">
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
                  {b.claims.map((c) => (
                    <tr key={c.id} id={`claim-${c.id}`} className="claim-row">
                      <th scope="row">
                        <code>{c.id}</code>
                        {c.label ? <div className="small muted">{c.label}</div> : null}
                      </th>
                      <td className="num">{typeof c.value === "number" ? fmtNumber(c.value, locale, 4) : String(c.value ?? "—")}</td>
                      <td>{c.unit ?? "—"}</td>
                      <td className="small">
                        {c.refs.map((r, i) => (
                          <span key={i} style={{ display: "block" }}>
                            <code>{r.run_id}</code> · <code>{r.path}</code>
                          </span>
                        ))}
                      </td>
                      <td className="small">
                        {c.observation_ids.length
                          ? c.observation_ids.map((o) => (
                              <Link key={o} href={`/evidence/${o}`} style={{ display: "block" }}>
                                {o}
                              </Link>
                            ))
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </article>

        <aside aria-label={t("brief.pack")}>
          <section className={`card claim-check claim-check--${b.claim_check?.passed ? "pass" : "fail"}`} aria-labelledby="cc-h">
            <h2 id="cc-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
              {t("brief.claimCheck")}
            </h2>
            <p>
              <StatusChip kind="check" value={b.claim_check?.passed ? "passed" : "failed"} locale={locale} />
            </p>
            <p className="small">{b.claim_check?.note}</p>
            <p className="small muted">
              {b.claim_check?.kind} · {fmtDateTime(b.claim_check?.checked_at, locale)}
            </p>
            <p className="small">
              <strong>{t("brief.problems")}:</strong> {problems.length === 0 ? t("common.none") : null}
            </p>
            {problems.length ? (
              <ul className="small">
                {problems.map((p, i) => (
                  <li key={i}>{typeof p === "string" ? p : JSON.stringify(p)}</li>
                ))}
              </ul>
            ) : null}
          </section>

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
                  <code>{pack.ok ? pack.data.snapshot_hash : `— (${pack.ok ? "" : pack.message})`}</code>
                </dd>
              </div>
              {pack.ok ? (
                <div>
                  <dt>{t("common.status")}</dt>
                  <dd>
                    {pack.data.status}
                    {pack.data.frozen_at ? ` · ${fmtDateTime(pack.data.frozen_at, locale)}` : ""}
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
                  {b.generation?.ai ? ` · AI: ${JSON.stringify(b.generation.ai)}` : " · AI: none"} · {fmtDateTime(b.generation?.generated_at, locale)}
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
          <p className="small muted" style={{ marginTop: "0.75rem" }}>
            {t("wb.reviewLater")}
          </p>
        </aside>
      </div>
    </>
  );
}
