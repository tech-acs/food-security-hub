import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { AR, AR_NAMES, AR_STATUS } from "../lib/i18n-ar.ts";
import { PT, PT_NAMES, PT_STATUS } from "../lib/i18n-pt.ts";

// lib/i18n.ts imports its parts without a file extension, which node cannot follow: its texts are read from the source.
const src = ["i18n", "i18n-account", "i18n-console", "i18n-m1", "i18n-outlook", "i18n-pb"].map((f) => readFileSync(new URL(`../lib/${f}.ts`, import.meta.url), "utf8")).join("\n");
const english = new Map<string, string>();
for (const m of src.matchAll(/^ {2}"([\w.]+)":\s*("(?:[^"\\]|\\.)*")/gm)) if (!english.has(m[1])) english.set(m[1], JSON.parse(m[2]));
const slots = (s: string) => [...s.matchAll(/\{\w+\}/g)].map((m) => m[0]).sort();

for (const [name, dict, status, places] of [["ar", AR, AR_STATUS, AR_NAMES], ["pt", PT, PT_STATUS, PT_NAMES]] as const) {
  test(`${name}: every text exists in English and keeps its placeholders and module numbers`, () => {
    assert.ok(english.size > 1500);
    for (const [k, v] of Object.entries(dict)) {
      assert.ok(english.has(k), `${k} is not an English text`);
      assert.deepEqual(slots(v), slots(english.get(k)!), k);
      assert.ok(v.trim(), k);
      for (const code of english.get(k)!.match(/\b(?:M\d|W-[A-Z]+-\d+|[PA]\d\d|54|80%)(?!\d)/g) ?? []) assert.ok(v.includes(code), `${k} lost ${code}`);
    }
  });

  test(`${name}: all 54 member States have a name`, () => {
    const list = readFileSync(new URL("../components/account/countries.ts", import.meta.url), "utf8");
    const names = [...list.matchAll(/^ {2}\["[A-Z]{3}", "([^"]+)"/gm)].map((m) => m[1]);
    assert.equal(names.length, 54);
    assert.deepEqual(names.filter((n) => !places[n]), []);
    assert.equal(new Set(names.map((n) => places[n])).size, 54);
    for (const k of Object.keys(status)) assert.ok(src.includes(`${k}:`) || src.includes(`"${k}":`), k);
  });
}

test("Arabic and Portuguese cover the same texts", () => {
  assert.deepEqual(Object.keys(AR).sort(), Object.keys(PT).sort());
});

test("every indicator the API registers has a name in the three languages", async () => {
  const { INDICATOR_NAMES_AR, INDICATOR_NAMES_PT } = await import("../lib/indicators-ar-pt.ts");
  const registry = readFileSync(new URL("../../backend/app/registry/indicators.py", import.meta.url), "utf8");
  const ids = [...registry.matchAll(/dict\(id="(\w+)", name=/g)].map((m) => m[1]);
  assert.ok(ids.length > 70);
  for (const names of [INDICATOR_NAMES_AR, INDICATOR_NAMES_PT]) assert.deepEqual(ids.filter((i) => !names[i]), []);
  assert.deepEqual(Object.keys(INDICATOR_NAMES_AR).sort(), Object.keys(INDICATOR_NAMES_PT).sort());
});
