"use client";

import { fill } from "@/lib/m1";
import { TIER_ORDER, framingOptional, type Named, type PolicyDecision, type PolicyMeta, type Tier } from "@/lib/policy-brief";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";

export type Framing = Omit<PolicyDecision, "domain">;
export const EMPTY_FRAMING: Framing = { question: "", owner: "", purpose: "", why_now: "", stakes: "", persona: "", edition: "operational", audience_layer: "L2" };

/** [shortest, longest] text the API accepts (LIMITS in app/services/policy_brief.py). */
const LIMITS = { question: [15, 500], owner: [3, 200], purpose: [10, 300], why_now: [10, 800], stakes: [0, 800], persona: [0, 200] } as const;

/** The framing of a decision. `cited`: evidence exists, so figures may be given with their citation. */
export function DecisionFields({ id, value, onChange, meta, example, cited }: { id: string; value: Framing; onChange: (f: Framing) => void; meta: PolicyMeta; example?: string; cited: boolean }) {
  const { t } = useI18n();
  const optional = framingOptional(value);
  const set = (k: keyof Framing, v: string) => onChange({ ...value, [k]: v });

  function text(k: keyof typeof LIMITS, label: MessageKey, rows: number, required: boolean, hint?: string) {
    const [min, max] = LIMITS[k];
    const common = {
      id: `${id}-${k}`,
      value: value[k],
      required,
      minLength: min || undefined,
      maxLength: max,
      "aria-describedby": hint ? `${id}-${k}-h` : undefined,
    };
    return (
      <div className="field">
        <label htmlFor={`${id}-${k}`}>
          {t(label)}
          {required ? <span aria-hidden="true"> *</span> : null}
        </label>
        {rows > 1 ? <textarea {...common} rows={rows} onChange={(e) => set(k, e.target.value)} /> : <input {...common} type="text" onChange={(e) => set(k, e.target.value)} />}
        {hint ? (
          <p id={`${id}-${k}-h`} className="small muted">
            {hint}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="stack-form">
      {text("question", "pb.question", 2, true, example ? fill(t("pb.question.hint"), { example }) : undefined)}
      <div className="pb-pair">
        <Choice id={`${id}-layer`} label={t("pb.layer")} options={meta.layers} value={value.audience_layer} onChange={(v) => set("audience_layer", v)} hint={t("pb.layer.hint")} />
        <Choice id={`${id}-edition`} label={t("pb.edition")} options={meta.editions} value={value.edition} onChange={(v) => set("edition", v)} />
      </div>
      {optional ? <p className="small muted">{t("pb.optionalNote")}</p> : null}
      {text("owner", "pb.owner", 1, !optional)}
      {text("purpose", "pb.purpose", 2, !optional)}
      {text("why_now", "pb.why", 3, !optional, t(cited ? "pb.why.hintCited" : "pb.why.hint"))}
      {text("stakes", "pb.stakes", 2, false)}
      {text("persona", "pb.persona", 1, false)}
    </div>
  );
}

export function Choice({ id, label, options, value, onChange, hint }: { id: string; label: string; options: Named[]; value: string; onChange: (v: string) => void; hint?: string }) {
  const { locale } = useI18n();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={hint ? `${id}-h` : undefined}>
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label[locale]}
          </option>
        ))}
      </select>
      {hint ? (
        <p id={`${id}-h`} className="small muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

/** The evidence plan: a tier for each product, and a reason wherever required evidence is lowered or left out. */
export function PlanFields({
  id,
  meta,
  plan,
  tiers,
  waivers,
  onChange,
}: {
  id: string;
  meta: PolicyMeta;
  plan: Record<string, Tier>;
  tiers: Record<string, Tier>;
  waivers: Record<string, string>;
  onChange: (tiers: Record<string, Tier>, waivers: Record<string, string>) => void;
}) {
  const { locale, t } = useI18n();
  return (
    <div className="stack-form">
      <p className="small muted">{t("pb.plan.intro")}</p>
      {meta.products.map((p) => {
        const tier = tiers[p.id] ?? plan[p.id];
        const waive = plan[p.id] === "required" && tier !== "required";
        return (
          <div key={p.id} className="pb-pair">
            <div className="field">
              <label htmlFor={`${id}-${p.id}`}>{p.label[locale]}</label>
              <select id={`${id}-${p.id}`} value={tier} onChange={(e) => onChange({ ...tiers, [p.id]: e.target.value as Tier }, waivers)}>
                {TIER_ORDER.map((x) => (
                  <option key={x} value={x}>
                    {t(`pb.tier.${x}`)}
                  </option>
                ))}
              </select>
            </div>
            {waive ? (
              <div className="field">
                <label htmlFor={`${id}-${p.id}-w`}>
                  {t("pb.waiver")}
                  <span aria-hidden="true"> *</span>
                  <span className="visually-hidden">: {p.label[locale]}</span>
                </label>
                <input id={`${id}-${p.id}-w`} type="text" required minLength={10} maxLength={500} value={waivers[p.id] ?? ""} onChange={(e) => onChange(tiers, { ...waivers, [p.id]: e.target.value })} />
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
