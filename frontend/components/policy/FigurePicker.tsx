"use client";

import { useMemo, useState } from "react";
import { fmtNumber } from "@/lib/format";
import { fill } from "@/lib/m1";
import { distinctFigures, figureCards, type FigureCard } from "@/lib/policy-brief";
import type { BriefClaim } from "@/lib/types";
import { useI18n } from "../Providers";

/** The figures the given parts of the brief present, ready to be shown as cards. */
export function useFigures(parts: { heading: string; body: string }[], claims: BriefClaim[]): FigureCard[] {
  return useMemo(() => figureCards(parts, claims), [parts, claims]);
}

export function Figure({ f, children }: { f: FigureCard; children?: React.ReactNode }) {
  const { locale, t } = useI18n();
  return (
    <div className="pb-fig">
      <p className="pb-fig__value">{f.figure || (typeof f.value === "number" ? fmtNumber(f.value, locale, 1) : f.id)}</p>
      {f.share !== null ? (
        <span className="pb-fig__bar" aria-hidden="true">
          <span style={{ width: `${f.share}%` }} />
        </span>
      ) : null}
      {f.label ? <p className="small pb-fig__label">{f.label}</p> : null}
      <p className="small">
        {f.before} <mark>{f.figure}</mark>
        {f.after}
      </p>
      <p className="small muted">
        {f.id} · {f.section} ·{" "}
        <a href={`#claim-${f.id}`}>
          {t("pb.f.source")}
          <span className="visually-hidden"> {f.id}</span>
        </a>
      </p>
      {children}
    </div>
  );
}

/** A folded gallery of the figures with their sentence, searched by any word. `picked` marks those already chosen. */
export function FigurePicker({ id, figures: all, picked, onPick, label, action }: { id: string; figures: FigureCard[]; picked: string[]; onPick: (f: FigureCard) => void; label: string; action: string }) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const figures = distinctFigures(all, picked);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = figures.filter((f) => {
    const text = `${f.id} ${f.figure} ${f.label ?? ""} ${f.before} ${f.after} ${f.section}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  return (
    <details className="disclosure pb-picker">
      <summary>{fill(label, { n: figures.length })}</summary>
      {figures.length ? (
        <>
          <div className="field">
            <label htmlFor={`${id}-q`}>{t("pb.f.search")}</label>
            <input id={`${id}-q`} type="search" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && e.preventDefault()} />
          </div>
          <p className="small muted" role="status">
            {fill(t("pb.f.count"), { n: shown.length, all: figures.length })}
          </p>
          <ul className="pb-figs" tabIndex={0} aria-label={t("pb.f.list")}>
            {shown.map((f) => {
              const on = picked.includes(f.id);
              return (
                <li key={f.id} className={on ? "is-picked" : undefined}>
                  <Figure f={f}>
                    <button type="button" className="btn btn--secondary btn--small" disabled={on} onClick={() => onPick(f)}>
                      {on ? t("pb.f.added") : action}
                      <span className="visually-hidden">
                        {" "}
                        {f.figure} ({f.id})
                      </span>
                    </button>
                  </Figure>
                </li>
              );
            })}
          </ul>
        </>
      ) : (
        <p className="small">{t("pb.f.none")}</p>
      )}
    </details>
  );
}
