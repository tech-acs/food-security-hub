"use client";

import { STEP_KEYS, type WorkflowStep } from "@/lib/policy-brief";
import { useI18n } from "../Providers";

type RailStep = Pick<WorkflowStep, "n" | "key" | "done" | "who">;
const WHO: Partial<Record<WorkflowStep["key"], WorkflowStep["who"]>> = { review: "reviewer", publish: "publisher" };
/** The same steps before the brief exists. */
export const FIRST_STEPS: RailStep[] = STEP_KEYS.map((key, i) => ({ n: i + 1, key, done: false, who: WHO[key] ?? "author" }));

/** Bring a place on the page into view and move the focus there, opening it when it is folded. */
export function goTo(id: string) {
  const el = document.getElementById(id) ?? document.getElementById("pb-workflow");
  if (!el) return;
  if (el instanceof HTMLDetailsElement) el.open = true;
  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
  el.scrollIntoView({ block: "start" });
  el.focus({ preventScroll: true });
}

/** The numbered steps of a policy brief, the same before and after it is created. */
export function Rail({ steps, current }: { steps: RailStep[]; current: number | null }) {
  const { t } = useI18n();
  return (
    <ol className="pb-rail">
      {steps.map((s) => (
        <li key={s.key} className={s.done ? "is-done" : s.n === current ? "is-now" : undefined} aria-current={s.n === current ? "step" : undefined}>
          <button type="button" onClick={() => goTo(`pb-${s.key}`)}>
            <span className="pb-rail__n" aria-hidden="true">
              {s.done ? "✓" : s.n}
            </span>
            <span>
              {t(`pb.s.${s.key}`)}
              <span className="small muted">
                {" "}
                {t(`pb.who.${s.who}`)} · {t(s.done ? "pb.wf.done" : s.n === current ? "pb.wf.now" : "pb.wf.later")}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}
