// Pure helpers and types for M1 policy briefs. The server owns the workflow rules (app/services/policy_brief.py).
export type L10n = { en: string; fr: string };
export type Named = { id: string; label: L10n };
export type Tier = "required" | "strongly_recommended" | "optional" | "excluded";
export const TIER_ORDER: Tier[] = ["required", "strongly_recommended", "optional", "excluded"];

export interface PolicyMeta {
  products: Named[];
  layers: Named[];
  editions: Named[];
  horizons: Named[];
  domains: (Named & { plan: Record<string, Tier> })[];
  options: Record<OptionField, Option[]>;
  evidence: Named[];
}
export type OptionField = "question" | "owner" | "purpose" | "why_now" | "stakes" | "persona" | "title" | "waiver";
/** A ready-made answer. `domains` null: for every subject. `needs`: the evidence M1 must hold for the country. */
export type Option = Named & { domains: string[] | null; editions?: string[]; needs?: string[] };
/** The evidence M1 holds for a country and its period: never a figure, as the decision comes first. */
export type Held = { id: string; period: string | null }[];
export interface PolicyDecision {
  question: string;
  domain: string;
  owner: string;
  purpose: string;
  why_now: string;
  stakes: string;
  persona: string;
  edition: string;
  audience_layer: string;
}
export interface Recommendation {
  id: string;
  actor: string;
  action: string;
  horizon: string;
  expected_effect: string;
  evidence: string[];
  ai_assisted: boolean;
}
export interface BriefCheck {
  id: string;
  group: string;
  title: string;
  status: "pass" | "warn" | "fail";
  detail: string;
  section: string;
  action: string | null;
  /** How it can be put right: a text the AI may propose, a new reading of the evidence, a first suggestion; or null. */
  fix: "ai" | "rebuild" | "suggest" | null;
}
/** Corrections the AI proposes for failed checks. The server has tried them: `open` lists the checks they do not settle. */
export interface FixProposal {
  checks: string[];
  changes: { target: string; text: string; before: string }[];
  explanation: string;
  fixed: string[];
  open: string[];
  dropped: { item: string; reasons: string[] }[];
}
export const STEP_KEYS = ["decision", "plan", "evidence", "draft", "implications", "recommendations", "signoff", "review", "publish"] as const;
export interface WorkflowStep {
  n: number;
  key: (typeof STEP_KEYS)[number];
  done: boolean;
  who: "author" | "reviewer" | "publisher";
  next_action: string | null;
  blockers: { check: string; text: string; section: string; action: string }[];
}
export type Answer = { answer?: "acceptable" | "changes_required" | "not_applicable" | null; reason?: string };
export type Verdict = { verdict?: "suitable" | "limited" | "unsuitable" | null; reason?: string };
export interface PreviousBrief {
  refusal?: string;
  brief_id: string;
  title: string;
  as_of: string;
  rows: { key: string; label: string; unit: string; decimals: number; then: number; now: number; then_period: string; now_period: string; change: number }[];
  not_compared: { label: string; why: string }[];
  actions: { id: string; actor: string; action: string }[];
}
export interface PolicyWorkflowState {
  brief_id: string;
  iso3: string;
  state: string;
  version: number;
  content_hash: string;
  as_of: string;
  decision: PolicyDecision;
  steps: WorkflowStep[];
  current: number | null;
  checks: BriefCheck[];
  evidence: { product_id: string; tier: Tier; default_tier: Tier; status: string; gaps: string[]; waiver: { reason: string } | null }[];
  notices: number;
  previous: PreviousBrief | null;
  implications: string;
  recommendations: Recommendation[];
  sign_sections: string[];
  signoff: { by: string; at: string } | null;
  checklist: { version: string; fingerprint: string; items: { id: string; label: L10n; allow_na: boolean; needs_source: boolean }[] };
  judged_products: string[];
  open_items: number;
  my_clearance: { answers: Record<string, Answer>; suitability: Record<string, Verdict>; note: string | null; authorized: boolean; problems: string[] } | null;
  clearance: { by: string; at: string; self_review: boolean } | null;
  can: { edit: boolean; sign: boolean; clear: boolean };
}

/** Where on the page each section a check can name is corrected. Tests hold it to the server's sections. */
export const SECTION_ANCHOR: Record<string, string> = {
  decision: "pb-decision",
  evidence: "pb-evidence",
  summary: "act-edit",
  findings: "act-edit",
  gaps: "act-edit",
  implications: "pb-implications",
  recommendations: "pb-recommendations",
};

/** The ready-made answers for a subject and, for questions, the purpose of the edition. */
export function optionsFor(list: Option[], domain: string, edition?: string): Option[] {
  return list.filter((o) => (!o.domains || o.domains.includes(domain)) && (!edition || !o.editions || o.editions.includes(edition)));
}

/** What M1 lacks for a question in this country. Null evidence: not known yet, so nothing is ruled out. */
export function lacking(o: Option, held: Held | null): string[] {
  return held ? (o.needs ?? []).filter((n) => !held.some((h) => h.id === n)) : [];
}

/** The option a stored text came from, whichever language it was chosen in. */
export function optionOf(list: Option[], value: string): Option | undefined {
  return list.find((o) => o.label.en === value || o.label.fr === value);
}

/** Each figure once: at its first mention, or the mention already chosen. */
export function distinctFigures(cards: FigureCard[], picked: string[]): FigureCard[] {
  const first = new Map<string, FigureCard>();
  for (const c of cards) if (!first.has(c.same) || (picked.includes(c.id) && !picked.includes(first.get(c.same)!.id))) first.set(c.same, c);
  return cards.filter((c) => first.get(c.same) === c);
}

/** After another subject, purpose or country is chosen: empties the ready-made answers that no longer fit. Own words stay. */
export function dropStale<T extends { edition: string }>(value: T, options: PolicyMeta["options"], domain: string, held: Held | null): T {
  const out: Record<string, unknown> = { ...value };
  for (const [k, list] of Object.entries(options)) {
    const text = out[k];
    const o = typeof text === "string" && text ? optionOf(list, text) : undefined;
    if (o && (!optionsFor([o], domain, value.edition).length || lacking(o, held).length)) out[k] = "";
  }
  return out as T;
}

/** Required products the author lowered or left out without a sufficient reason. */
export function missingWaivers(plan: Record<string, Tier>, tiers: Record<string, Tier>, waivers: Record<string, string>): string[] {
  return Object.keys(plan).filter((p) => plan[p] === "required" && (tiers[p] ?? plan[p]) !== "required" && (waivers[p] ?? "").trim().length < 10);
}

/** The framing fields are optional for the public edition and for a look back. */
export function framingOptional(d: Pick<PolicyDecision, "audience_layer" | "edition">): boolean {
  return d.audience_layer === "L4" || d.edition === "retrospective";
}

/** Items of the checklist that still need an explanation, by the server's rules. */
export function needsReason(item: { needs_source: boolean }, a: Answer | undefined): boolean {
  return !!a?.answer && (a.answer !== "acceptable" || item.needs_source);
}

/** The text of a change: the difference of the printed values, in points for a share. Up or down, never better or worse. */
export function changeText(r: { change: number; unit: string; decimals: number }, points: string, unchanged: string, fmt: (n: number, d: number) => string): string {
  if (!r.change) return unchanged;
  return `${r.change > 0 ? "+" : "−"}${fmt(Math.abs(r.change), r.decimals)} ${r.unit === "%" ? points : r.unit}`.trim();
}

export function groupChecks(checks: BriefCheck[]): { todo: BriefCheck[]; passed: BriefCheck[] } {
  const rank = { fail: 0, warn: 1, pass: 2 };
  return {
    todo: checks.filter((c) => c.status !== "pass").sort((a, b) => rank[a.status] - rank[b.status]),
    passed: checks.filter((c) => c.status === "pass"),
  };
}

export interface FigureCard {
  id: string;
  /** The figure as the text prints it, for example "12.5%". */
  figure: string;
  before: string;
  after: string;
  /** The heading of the part that presents it. */
  section: string;
  label: string | null;
  value: number | string | null;
  /** 0 to 100 when the figure is a percentage of a whole. */
  share: number | null;
  /** The same figure cited again (summary and findings) has the same key. */
  same: string;
}

/** A cited figure and the sentence it stands in, cut around the figure. */
export function figureParts(texts: string[], id: string): { figure: string; before: string; after: string; at: number } | null {
  const marker = `[${id}]`;
  for (const [n, text] of texts.entries()) {
    for (const line of text.split("\n")) {
      const at = line.indexOf(marker);
      if (at < 0) continue;
      const from = line.lastIndexOf(". ", at) + 1;
      const to = line.indexOf(". ", at);
      const clean = (x: string) => x.replace(/\s*\[c\d+\]/g, "").replace(/\s+/g, " ").trim();
      const lead = line.slice(from, at);
      const figure = clean(lead.split(/\]|[:;,(]\s|\(/).pop() ?? "");
      const before = clean(lead);
      return { figure, before: before.endsWith(figure) ? before.slice(0, before.length - figure.length).trimEnd() : before, after: clean(`x${line.slice(at, to < 0 ? undefined : to)}`).slice(1), at: n };
    }
  }
  return null;
}

/** Every figure the parts cite, in the order they present them. */
export function figureCards(parts: { heading: string; body: string }[], claims: { id: string; value: number | string | null; label: string | null; refs: unknown }[]): FigureCard[] {
  const known = new Map(claims.map((c) => [c.id, c]));
  const texts = parts.map((p) => p.body);
  const ids = [...new Set([...texts.join("\n").matchAll(/\[(c\d+)\]/g)].map((m) => m[1]))].filter((id) => known.has(id));
  return ids.map((id) => {
    const { at, ...p } = figureParts(texts, id)!;
    const c = known.get(id)!;
    const pct = /%$/.test(p.figure) && typeof c.value === "number" && c.value >= 0 && c.value <= 100;
    return { id, ...p, section: parts[at].heading, label: c.label && !/^[a-z0-9_]+$/.test(c.label) ? c.label : null, value: c.value, share: pct ? (c.value as number) : null, same: JSON.stringify(c.refs) };
  });
}
