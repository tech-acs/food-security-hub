import assert from "node:assert/strict";
import { test } from "node:test";
import { cycleText } from "../lib/cycle.ts";

test("the date of an analysis has its months in the reader's language", () => {
  assert.equal(cycleText("May 2026", "fr-FR"), "mai 2026");
  assert.equal(cycleText("Aug 2021", "fr-FR"), "août 2021");
  assert.equal(cycleText("Jan-May 2014", "fr-FR"), "janv. – mai 2014");
  assert.equal(cycleText("Oct 2026", "pt-PT").includes("Oct"), false);
});

test("English and labels of another form stay as the source gives them", () => {
  assert.equal(cycleText("Jan-May 2014", "en-GB"), "Jan-May 2014");
  for (const s of ["2026", "Round 3", "Xyz 2026", "May-Xyz 2026", ""]) assert.equal(cycleText(s, "fr-FR"), s);
});
