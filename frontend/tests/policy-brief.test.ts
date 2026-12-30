import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { SECTION_ANCHOR, changeText, dropStale, figureContext, lacking, optionOf, optionsFor, framingOptional, groupChecks, missingWaivers, needsReason, type BriefCheck, type Option, type PolicyMeta } from "../lib/policy-brief.ts";
import { PB_EN, PB_FR } from "../lib/i18n-pb.ts";

const server = readFileSync(new URL("../../backend/app/services/brief_checks.py", import.meta.url), "utf8");
const ids = [...server.matchAll(/_check\(\s*"([a-z_]+)"/g)].map((m) => m[1]).concat([...server.matchAll(/^ {8}\("([a-z]+)", "/gm)].map((m) => `wording_${m[1]}`));

test("every server check has a title in both languages", () => {
  assert.ok(ids.length > 20, `found ${ids.length}`);
  for (const id of ids) {
    assert.ok(`pb.k.${id}` in PB_EN, id);
    assert.ok(`pb.k.${id}` in PB_FR, id);
  }
});

test("every section a check names has a place on the page", () => {
  const page = ["PolicyWorkflow", "NewPolicyBrief"].map((f) => readFileSync(new URL(`../components/policy/${f}.tsx`, import.meta.url), "utf8")).join("\n");
  const actions = readFileSync(new URL("../components/briefs/BriefActions.tsx", import.meta.url), "utf8");
  for (const s of ["decision", "evidence", "summary", "findings", "gaps", "implications", "recommendations"]) {
    const a = SECTION_ANCHOR[s];
    assert.ok(a, s);
    assert.ok(a.startsWith("act-") ? actions.includes(`id="${a}"`) : page.includes(`id="${a}"`) || (page.includes("id={`pb-${s.key}`}") && page.includes(`k="${a.slice(3)}"`)), a);
  }
});

test("placeholders match between languages", () => {
  for (const [k, v] of Object.entries(PB_EN)) {
    const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
    assert.equal(ph(PB_FR[k as keyof typeof PB_FR]), ph(v), k);
  }
});

test("lowering required evidence needs a reason", () => {
  const plan = { a: "required", b: "optional" } as const;
  assert.deepEqual(missingWaivers(plan, { a: "required", b: "excluded" }, {}), []);
  assert.deepEqual(missingWaivers(plan, { a: "optional", b: "optional" }, { a: "short" }), ["a"]);
  assert.deepEqual(missingWaivers(plan, { a: "excluded", b: "optional" }, { a: "Not part of this decision" }), []);
});

test("explanations, exemptions, changes and check order", () => {
  assert.equal(needsReason({ needs_source: true }, { answer: "acceptable" }), true);
  assert.equal(needsReason({ needs_source: false }, { answer: "acceptable" }), false);
  assert.equal(needsReason({ needs_source: false }, { answer: "not_applicable" }), true);
  assert.equal(needsReason({ needs_source: true }, undefined), false);
  assert.equal(framingOptional({ audience_layer: "L4", edition: "operational" }), true);
  assert.equal(framingOptional({ audience_layer: "L1", edition: "operational" }), false);
  const f = (n: number, d: number) => n.toFixed(d);
  assert.equal(changeText({ change: -3.4, unit: "%", decimals: 1 }, "points", "unchanged", f), "−3.4 points");
  assert.equal(changeText({ change: 0, unit: "people", decimals: 0 }, "points", "unchanged", f), "unchanged");
  const c = (id: string, status: BriefCheck["status"]) => ({ id, status }) as BriefCheck;
  assert.deepEqual(groupChecks([c("a", "warn"), c("b", "pass"), c("c", "fail")]).todo.map((x) => x.id), ["c", "a"]);
});

test("a cited figure is shown with its sentence", () => {
  const text = "First line.\n27,212,933 people [c38], 12.5% [c39] of the population analysed, were in Phase 3 or above. The total was high (217,933,704 people [c3]).";
  const rest = "27,212,933 people, 12.5% of the population analysed, were in Phase 3 or above";
  assert.equal(figureContext([text], "c38"), `27,212,933 people · ${rest}`);
  assert.equal(figureContext([text], "c39"), `12.5% · ${rest}`);
  assert.equal(figureContext([text], "c3"), "217,933,704 people · The total was high (217,933,704 people).");
  assert.equal(figureContext(["Stunting, under 5 (survey): 33.8% [c13] in 2021, against 43.6% [c14] in 2016."], "c13"), "33.8% · Stunting, under 5 (survey): 33.8% in 2021, against 43.6% in 2016.");
  assert.equal(figureContext([text], "c9"), null);
  assert.ok(figureContext([`5% [c1] ${"word ".repeat(60)}`], "c1")!.length < 165);
});

const opt = (id: string, more: Partial<Option> = {}): Option => ({ id, label: { en: `${id} en`, fr: `${id} fr` }, domains: null, ...more });

test("listed answers follow the subject, the purpose and the evidence held", () => {
  const q = opt("q", { domains: ["acute"], editions: ["now"], needs: ["projection"] });
  const list = [q, opt("all")];
  assert.deepEqual(optionsFor(list, "acute", "now").map((o) => o.id), ["q", "all"]);
  assert.deepEqual(optionsFor(list, "acute", "back").map((o) => o.id), ["all"]);
  assert.deepEqual(optionsFor(list, "diets", "now").map((o) => o.id), ["all"]);
  assert.deepEqual(lacking(q, []), ["projection"]);
  assert.deepEqual(lacking(q, null), []); // unknown rules nothing out
  assert.deepEqual(lacking(q, [{ id: "projection", period: null }]), []);
  assert.equal(optionOf(list, "q fr")?.id, "q");
  assert.equal(optionOf(list, "my own words"), undefined);
});

test("a listed answer that no longer fits is emptied; own words stay", () => {
  const options = { question: [opt("q", { domains: ["acute"], needs: ["acute"] })], owner: [opt("o")] } as unknown as PolicyMeta["options"];
  const held = [{ id: "acute", period: null }];
  const v = { edition: "now", question: "q en", owner: "o fr" };
  assert.deepEqual(dropStale(v, options, "acute", held), v);
  assert.equal(dropStale(v, options, "diets", held).question, "");
  assert.equal(dropStale(v, options, "acute", []).question, "");
  assert.equal(dropStale(v, options, "diets", held).owner, "o fr");
  assert.equal(dropStale({ ...v, question: "Shall we act?" }, options, "diets", held).question, "Shall we act?");
});
