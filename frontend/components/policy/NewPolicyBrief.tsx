"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { missingWaivers, type PolicyMeta, type Tier } from "@/lib/policy-brief";
import { roleAtLeast } from "@/lib/roles";
import type { Brief } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { OutcomeBox, RoleCallout, SignInCallout, type Outcome } from "../m5common";
import { LoadingState } from "../States";
import { Choice, DecisionFields, EMPTY_FRAMING, PlanFields } from "./fields";

/** Steps 1 and 2 of a policy brief: the decision and the evidence plan, recorded before any evidence is read. */
export function NewPolicyBrief({ countries, initial }: { countries: { iso3: string; name: string }[]; initial: string }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const staff = roleAtLeast(auth?.user.role, "analyst");
  const [meta, setMeta] = useState<PolicyMeta | null>(null);
  const [iso3, setIso3] = useState(initial);
  const [domainId, setDomain] = useState("");
  const [framing, setFraming] = useState(EMPTY_FRAMING);
  const [title, setTitle] = useState("");
  const [tiers, setTiers] = useState<Record<string, Tier>>({});
  const [waivers, setWaivers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  useEffect(() => {
    if (!staff || !auth?.token) return;
    let live = true;
    void apiRequest<PolicyMeta>("/api/v1/policy-briefs/meta", { token: auth.token }).then((r) => {
      if (!live) return;
      if (r.ok) setMeta(r.data);
      else setOutcome({ ok: false, status: r.status, message: r.message });
    });
    return () => {
      live = false;
    };
  }, [staff, auth?.token]);

  if (!auth) return <SignInCallout next={`/briefs/new${iso3 ? `?country=${iso3}` : ""}`} body={t("pb.need")} />;
  if (!staff) return <RoleCallout body={t("pb.need")} />;
  if (!meta) return outcome ? <OutcomeBox outcome={outcome} /> : <LoadingState label={t("state.loading")} />;
  const domain = meta.domains.find((d) => d.id === domainId) ?? meta.domains[0];

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (missingWaivers(domain.plan, tiers, waivers).length) return;
    setBusy(true);
    setOutcome(null);
    const r = await apiRequest<Brief>(`/api/v1/food-security/${iso3}/policy-brief`, {
      method: "POST",
      token: auth?.token,
      body: { ...framing, domain: domain.id, title: title.trim() || null, tiers, waivers },
      timeoutMs: 120000,
    });
    if (r.ok) return router.push(`/briefs/${r.data.id}`);
    setBusy(false);
    setOutcome({ ok: false, status: r.status, message: r.message });
  }

  return (
    <form onSubmit={create}>
      <section className="card" id="pb-decision" aria-labelledby="pb-new-1">
        <h2 id="pb-new-1">1. {t("pb.s.decision")}</h2>
        <div className="pb-pair">
          <div className="field">
            <label htmlFor="pb-country">
              {t("pb.new.country")}
              <span aria-hidden="true"> *</span>
            </label>
            <select id="pb-country" required value={iso3} onChange={(e) => setIso3(e.target.value)}>
              <option value="">—</option>
              {countries.map((c) => (
                <option key={c.iso3} value={c.iso3}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <Choice
            id="pb-domain"
            label={t("pb.domain")}
            options={meta.domains}
            value={domain.id}
            onChange={(v) => {
              setDomain(v);
              setTiers({});
              setWaivers({});
            }}
          />
        </div>
        <DecisionFields id="pbn" value={framing} onChange={setFraming} meta={meta} example={domain.example[locale]} cited={false} />
        <div className="field">
          <label htmlFor="pb-title">{t("pb.title")}</label>
          <input id="pb-title" type="text" maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
      </section>
      <section className="card" aria-labelledby="pb-new-2">
        <h2 id="pb-new-2">2. {t("pb.s.plan")}</h2>
        <PlanFields
          id="pbn-plan"
          meta={meta}
          plan={domain.plan}
          tiers={tiers}
          waivers={waivers}
          onChange={(a, b) => {
            setTiers(a);
            setWaivers(b);
          }}
        />
      </section>
      <button className="btn" type="submit" disabled={busy} aria-busy={busy}>
        {busy ? t("pb.new.creating") : t("pb.new.create")}
      </button>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}
