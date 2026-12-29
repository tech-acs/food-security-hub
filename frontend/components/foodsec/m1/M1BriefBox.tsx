"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth, useI18n } from "@/components/Providers";
import { StatusChip } from "@/components/StatusChip";
import { apiRequest } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { fill } from "@/lib/m1";
import { roleAtLeast } from "@/lib/roles";
import type { Brief, M1CountryBrief } from "@/lib/types";

/** Review and publication of the country's M1 results: the published country brief, if any, for everyone; for
 * analysts, the country's briefs in every state and the step that drafts a new one (the API persists the four M1
 * results, freezes them in an evidence pack and drafts the text; review and publication follow the usual rules). */
export function M1BriefBox({ iso3, name, published }: { iso3: string; name: string; published: M1CountryBrief | null }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const staff = roleAtLeast(auth?.user.role, "analyst");
  const [briefs, setBriefs] = useState<M1CountryBrief[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!staff || !auth?.token) return;
    let live = true;
    void apiRequest<M1CountryBrief[]>(`/api/v1/food-security/${iso3}/briefs`, { token: auth.token }).then((r) => {
      if (live) setBriefs(r.ok ? r.data : []);
    });
    return () => {
      live = false;
    };
  }, [staff, auth?.token, iso3]);

  async function prepare() {
    setBusy(true);
    setError(null);
    const r = await apiRequest<Brief>(`/api/v1/food-security/${iso3}/brief`, { method: "POST", token: auth?.token, body: {} });
    if (!r.ok) {
      setBusy(false);
      return setError(r.message);
    }
    router.push(`/briefs/${r.data.id}`);
  }

  return (
    <div className="m1-brief">
      <h3>{t("m1.rv.title")}</h3>
      {published?.publication ? (
        <p className="small">
          {fill(t("m1.rv.published"), { title: published.title, v: published.publication.version, date: fmtDate(published.publication.published_at, locale) })}{" "}
          <Link href={`/briefs/${published.id}`}>{t("m1.rv.open")}</Link>
        </p>
      ) : (
        <p className="small muted">{t("m1.rv.none")}</p>
      )}
      {staff ? (
        <div className="m1-brief__staff">
          <p className="small">{fill(t("pb.box.policy"), { country: name })}</p>
          <p className="m1-actions">
            <Link className="btn btn--small" href={`/briefs/new?country=${iso3}`}>
              {t("pb.new.title")}
            </Link>
          </p>
          <p className="small">{fill(t("m1.rv.staff"), { country: name })}</p>
          <p className="m1-actions">
            <button type="button" className="btn btn--secondary btn--small" onClick={prepare} disabled={busy} aria-busy={busy}>
              {busy ? t("m1.rv.preparing") : t("m1.rv.prepare")}
            </button>
          </p>
          {error ? (
            <p className="small" role="alert">
              {error}
            </p>
          ) : null}
          {briefs?.length ? (
            <>
              <p className="small">{t("m1.rv.existing")}</p>
              <ul className="small m1-brief__list">
                {briefs.map((b) => (
                  <li key={b.id}>
                    <Link href={`/briefs/${b.id}`}>{b.title}</Link> <StatusChip kind="brief" value={b.state} locale={locale} />
                    {b.as_of ? <span className="muted"> · {fill(t("m1.rv.asOf"), { date: fmtDate(b.as_of, locale) })}</span> : null}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
