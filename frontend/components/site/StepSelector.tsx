"use client";

import Link from "next/link";
import { useId, useRef, useState } from "react";

export interface StepItem {
  key: string;
  title: string;
  body: string;
  /** What exists at this stage right now, read from records (never from viewing the step). */
  state: string;
  artefact: string;
  action: { label: string; href: string; note?: string } | null;
}

/**
 * "From source to decision" as an accessible tab set (arrow keys, Home/End). Selecting a step only shows its
 * explanation; it never marks anything complete.
 */
export function StepSelector({ steps, label, stateLabel, artefactLabel }: { steps: StepItem[]; label: string; stateLabel: string; artefactLabel: string }) {
  const uid = useId().replace(/:/g, "");
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const focus = (i: number) => {
    const n = (i + steps.length) % steps.length;
    setActive(n);
    tabs.current[n]?.focus();
  };
  const s = steps[active];
  return (
    <div className="stepsel">
      <div className="stepsel__tabs" role="tablist" aria-label={label}>
        {steps.map((st, i) => (
          <button
            key={st.key}
            ref={(el) => {
              tabs.current[i] = el;
            }}
            id={`${uid}-tab-${i}`}
            type="button"
            role="tab"
            aria-selected={i === active}
            aria-controls={`${uid}-panel`}
            tabIndex={i === active ? 0 : -1}
            className="stepsel__tab"
            onClick={() => setActive(i)}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight" || e.key === "ArrowDown") {
                e.preventDefault();
                focus(i + 1);
              } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
                e.preventDefault();
                focus(i - 1);
              } else if (e.key === "Home") {
                e.preventDefault();
                focus(0);
              } else if (e.key === "End") {
                e.preventDefault();
                focus(steps.length - 1);
              }
            }}
          >
            <span className="step__n" aria-hidden="true">
              {i + 1}
            </span>
            {st.title}
          </button>
        ))}
      </div>
      <div className="stepsel__panel" role="tabpanel" id={`${uid}-panel`} aria-labelledby={`${uid}-tab-${active}`} tabIndex={0}>
        <h3>{s.title}</h3>
        <p>{s.body}</p>
        <dl className="kv small">
          <dt>{artefactLabel}</dt>
          <dd>{s.artefact}</dd>
          <dt>{stateLabel}</dt>
          <dd>{s.state}</dd>
        </dl>
        {s.action ? (
          <p>
            <Link className="link-arrow" href={s.action.href}>
              {s.action.label} <span className="dir-arrow" aria-hidden="true">→</span>
            </Link>
            {s.action.note ? <span className="small muted"> {s.action.note}</span> : null}
          </p>
        ) : null}
      </div>
    </div>
  );
}
