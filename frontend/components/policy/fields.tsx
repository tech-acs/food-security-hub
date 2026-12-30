"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { fill } from "@/lib/m1";
import { TIER_ORDER, dropStale, framingOptional, lacking, optionOf, optionsFor, type Held, type Named, type Option, type PolicyDecision, type PolicyMeta, type Tier } from "@/lib/policy-brief";
import { baseLocale, type MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";

export type Framing = Omit<PolicyDecision, "domain">;
export const EMPTY_FRAMING: Framing = { question: "", owner: "", purpose: "", why_now: "", stakes: "", persona: "", edition: "operational", audience_layer: "L2" };

/** [shortest, longest] text the API accepts (LIMITS in app/services/policy_brief.py). */
const LIMITS = { question: [15, 500], owner: [3, 200], purpose: [10, 300], why_now: [10, 800], stakes: [0, 800], persona: [0, 200] } as const;

/** What M1 holds for a country. `held` is null while unknown; `failed` when the server could not say. */
export function useHeld(iso3: string, token: string | undefined): { held: Held | null; failed: boolean } {
  const [got, setGot] = useState<{ iso3: string; held: Held | null } | null>(null);
  useEffect(() => {
    if (!iso3 || !token) return;
    let live = true;
    void apiRequest<{ held: Held }>(`/api/v1/food-security/${iso3}/policy-evidence`, { token, timeoutMs: 30000 }).then((r) => {
      if (live) setGot({ iso3, held: r.ok ? r.data.held : null });
    });
    return () => {
      live = false;
    };
  }, [iso3, token]);
  const now = got?.iso3 === iso3 ? got : null;
  return { held: now?.held ?? null, failed: now !== null && now.held === null };
}

const OWN = "__own";

/** A field answered from a list. "Write my own" opens a text box that starts with the chosen text. */
export function OptionText({
  id,
  label,
  options,
  value,
  onChange,
  limits: [min, max],
  rows = 1,
  required = false,
  hint,
  empty,
  held = null,
  evidence = [],
  context,
}: {
  id: string;
  label: string;
  options: Option[];
  value: string;
  onChange: (v: string) => void;
  limits: readonly [number, number];
  rows?: number;
  required?: boolean;
  hint?: string;
  empty?: string;
  held?: Held | null;
  evidence?: Named[];
  /** Names the field for screen readers where its label alone is not unique. */
  context?: string;
}) {
  const { locale, t } = useI18n();
  const [writing, setWriting] = useState(false);
  const chosen = optionOf(options, value);
  const own = writing || (value !== "" && !chosen);
  const name = (n: string) => evidence.find((e) => e.id === n)?.label[baseLocale(locale)] ?? n;
  const box = {
    id: `${id}-own`,
    "aria-label": `${label}${context ? ` (${context})` : ""}: ${t("pb.opt.ownText")}`,
    value,
    required,
    minLength: min || undefined,
    maxLength: max,
  };
  return (
    <div className="field pb-option">
      <label htmlFor={id}>
        {label}
        {required ? <span aria-hidden="true"> *</span> : null}
        {context ? <span className="visually-hidden">: {context}</span> : null}
      </label>
      <select
        id={id}
        required={required}
        aria-describedby={hint ? `${id}-h` : undefined}
        value={own ? OWN : (chosen?.id ?? "")}
        onChange={(e) => {
          const v = e.target.value;
          setWriting(v === OWN);
          if (v !== OWN) onChange(options.find((o) => o.id === v)?.label[baseLocale(locale)] ?? "");
        }}
      >
        <option value="">{empty ?? t(required ? "pb.opt.choose" : "pb.opt.none")}</option>
        {options.map((o) => {
          const lacks = lacking(o, held);
          return (
            <option key={o.id} value={o.id} disabled={lacks.length > 0}>
              {o.label[baseLocale(locale)]}
              {lacks.length ? ` (${fill(t("pb.opt.needs"), { what: lacks.map(name).join(", ") })})` : ""}
            </option>
          );
        })}
        <option value={OWN}>{t("pb.opt.own")}</option>
      </select>
      {own ? rows > 1 ? <textarea {...box} rows={rows} onChange={(e) => onChange(e.target.value)} /> : <input {...box} type="text" onChange={(e) => onChange(e.target.value)} /> : null}
      {chosen && !own && rows > 1 ? (
        <p className="pb-chosen" aria-hidden="true">
          {value}
        </p>
      ) : null}
      {hint ? (
        <p id={`${id}-h`} className="small muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

/** The framing of a decision. `cited`: evidence exists, so figures may be given with their citation. */
export function DecisionFields({ id, value, onChange, meta, domain, iso3, evidence, cited }: { id: string; value: Framing; onChange: (f: Framing) => void; meta: PolicyMeta; domain: string; iso3: string; evidence: ReturnType<typeof useHeld>; cited: boolean }) {
  const { locale, t } = useI18n();
  const optional = framingOptional(value);
  const { held, failed } = evidence;
  const blocked = held !== null && optionsFor(meta.options.question, domain, value.edition).every((o) => lacking(o, held).length > 0);
  const set = (k: keyof Framing, v: string) => onChange({ ...value, [k]: v });

  const text = (k: keyof typeof LIMITS, label: MessageKey, rows: number, required: boolean, hint?: string) => (
    <OptionText
      id={`${id}-${k}`}
      label={t(label)}
      options={optionsFor(meta.options[k], domain, value.edition)}
      value={value[k]}
      onChange={(v) => set(k, v)}
      limits={LIMITS[k]}
      rows={rows}
      required={required}
      hint={hint}
      held={held}
      evidence={meta.evidence}
    />
  );

  return (
    <div className="stack-form">
      <div className="pb-pair">
        <Choice id={`${id}-layer`} label={t("pb.layer")} options={meta.layers} value={value.audience_layer} onChange={(v) => set("audience_layer", v)} hint={t("pb.layer.hint")} />
        <Choice id={`${id}-edition`} label={t("pb.edition")} options={meta.editions} value={value.edition} onChange={(v) => onChange(dropStale({ ...value, edition: v }, meta.options, domain, held))} />
      </div>
      {optional ? <p className="small muted">{t("pb.optionalNote")}</p> : null}
      {text("question", "pb.question", 2, true, `${t("pb.question.hint")} ${t("pb.opt.question")}`)}
      <div aria-live="polite">{blocked ? <p className="small field-warning">{t("pb.opt.noQuestion")}</p> : null}</div>
      {iso3 && held ? (
        <details className="disclosure">
          <summary>{t("pb.opt.held")}</summary>
          <ul className="small">
            {held.map((h) => (
              <li key={h.id}>
                {meta.evidence.find((e) => e.id === h.id)?.label[baseLocale(locale)] ?? h.id}
                {h.period ? ` (${h.period})` : ""}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {failed ? <p className="small muted">{t("pb.opt.heldFail")}</p> : null}
      <p className="small muted">{t("pb.opt.adapt")}</p>
      {text("owner", "pb.owner", 1, !optional)}
      {text("purpose", "pb.purpose", 2, !optional)}
      {text("why_now", "pb.why", 3, !optional, `${t("pb.opt.true")} ${t(cited ? "pb.why.hintCited" : "pb.why.hint")}`)}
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
            {o.label[baseLocale(locale)]}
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
              <label htmlFor={`${id}-${p.id}`}>{p.label[baseLocale(locale)]}</label>
              <select id={`${id}-${p.id}`} value={tier} onChange={(e) => onChange({ ...tiers, [p.id]: e.target.value as Tier }, waivers)}>
                {TIER_ORDER.map((x) => (
                  <option key={x} value={x}>
                    {t(`pb.tier.${x}`)}
                  </option>
                ))}
              </select>
            </div>
            {waive ? (
              <OptionText
                id={`${id}-${p.id}-w`}
                label={t("pb.waiver")}
                context={p.label[baseLocale(locale)]}
                options={meta.options.waiver}
                value={waivers[p.id] ?? ""}
                onChange={(v) => onChange(tiers, { ...waivers, [p.id]: v })}
                limits={[10, 500]}
                required
              />
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
