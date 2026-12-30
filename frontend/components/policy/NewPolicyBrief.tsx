"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { STEP_KEYS, dropStale, missingWaivers, optionOf, type Option, type PolicyMeta, type Tier } from "@/lib/policy-brief";
import { roleAtLeast } from "@/lib/roles";
import type { Brief } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { OutcomeBox, RoleCallout, SignInCallout, type Outcome } from "../m5common";
import { LoadingState } from "../States";
import { fill } from "@/lib/m1";
import { FIRST_STEPS, Rail } from "./Rail";
import { Choice, DecisionFields, EMPTY_FRAMING, OptionText, PlanFields, useHeld } from "./fields";
import { baseLocale } from "@/lib/i18n";

/**
 * The page of a policy brief before it exists. Steps 1 and 2 are recorded before any evidence is read; the other seven then
 * open under the same numbered list, on the brief's own address.
 */
export function NewPolicyBrief({ countries, initial }: { countries: { iso3: string; name: string }[]; initial: string }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const staff = roleAtLeast(auth?.user.role, "analyst");
  const [meta, setMeta] = useState<PolicyMeta | null>(null);
  const [iso3, setIso3] = useState(initial);
  const [domainId, setDomain] = useState("");
  const [framing, setFraming] = useState(EMPTY_FRAMING);
  const [title, setTitle] = useState(""); // own words, or the template of a listed title
  const [tiers, setTiers] = useState<Record<string, Tier>>({});
  const [waivers, setWaivers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const evidence = useHeld(iso3, staff ? auth?.token : undefined);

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
  // A listed answer that no longer fits the subject, the purpose or the country is not shown and not sent.
  const shown = dropStale(framing, meta.options, domain.id, evidence.held);
  const country = countries.find((c) => c.iso3 === iso3)?.name;
  const named = (x: string) => fill(x, { country: country ?? "…", subject: domain.label[baseLocale(locale)].charAt(0).toLowerCase() + domain.label[baseLocale(locale)].slice(1) });
  const titles: Option[] = meta.options.title.map((o) => ({ ...o, label: { en: named(o.label.en), fr: named(o.label.fr) } }));

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (missingWaivers(domain.plan, tiers, waivers).length) return;
    setBusy(true);
    setOutcome(null);
    const r = await apiRequest<Brief>(`/api/v1/food-security/${iso3}/policy-brief`, {
      method: "POST",
      token: auth?.token,
      body: { ...shown, domain: domain.id, title: named(title).trim() || null, tiers, waivers },
      timeoutMs: 120000,
    });
    if (r.ok) return router.push(`/briefs/${r.data.id}`);
    setBusy(false);
    setOutcome({ ok: false, status: r.status, message: r.message });
  }

  return (
    <form onSubmit={create} className="card pb-workflow" id="pb-workflow" aria-labelledby="pb-wf-h">
      <h2 id="pb-wf-h">{t("pb.wf.title")}</h2>
      <Rail steps={FIRST_STEPS} current={1} />
      <section className="pb-step" id="pb-decision" aria-labelledby="pb-new-1" tabIndex={-1}>
        <h3 id="pb-new-1">1. {t("pb.s.decision")}</h3>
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
        <DecisionFields id="pbn" value={shown} onChange={setFraming} meta={meta} domain={domain.id} iso3={iso3} evidence={evidence} cited={false} />
        <OptionText
          id="pb-title"
          label={t("pb.title")}
          options={country ? titles : []}
          value={named(title)}
          onChange={(v) => {
            const o = optionOf(titles, v);
            setTitle(o ? meta.options.title.find((x) => x.id === o.id)!.label[baseLocale(locale)] : v);
          }}
          limits={[0, 300]}
          empty={t("pb.opt.autoTitle")}
        />
      </section>
      <section className="pb-step" id="pb-plan" aria-labelledby="pb-new-2" tabIndex={-1}>
        <h3 id="pb-new-2">2. {t("pb.s.plan")}</h3>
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
      <p className="small muted">{t("pb.first.rest")}:</p>
      {STEP_KEYS.slice(2).map((k, i) => (
        <section key={k} className="pb-step pb-step--later" id={`pb-${k}`} aria-labelledby={`pb-new-${i + 3}`} tabIndex={-1}>
          <h3 id={`pb-new-${i + 3}`}>
            {i + 3}. {t(`pb.s.${k}`)} <span className="tag">{t("pb.wf.later")}</span>
          </h3>
          <p className="small muted">{t(`pb.first.${k as Exclude<typeof k, "decision" | "plan">}`)}</p>
        </section>
      ))}
    </form>
  );
}
