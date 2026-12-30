"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import {
  SECTION_ANCHOR,
  changeText,
  figureContext,
  groupChecks,
  missingWaivers,
  needsReason,
  optionsFor,
  type Answer,
  type BriefCheck,
  type PolicyMeta,
  type PolicyWorkflowState,
  type PreviousBrief,
  type Recommendation,
  type Tier,
  type Verdict,
} from "@/lib/policy-brief";
import type { AIStatus, BriefClaim, ClaimCheck } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { DisabledReason, OutcomeBox, type Outcome } from "../m5common";
import { claimMarkers, claimShort } from "../briefs/BriefBody";
import { DecisionFields, OptionText, PlanFields, useHeld, type Framing } from "./fields";
import { DecisionBody } from "./parts";

type Saved = { version: number; claim_check: ClaimCheck };
type Dropped = { item: string; reasons: string[] }[];
type Judgment = { implications: string; recommendations: Recommendation[] };
type Editing<T> = { value: T; base: number; server: string };
const MAX_RECS = 8;

/** Bring a place on the page into view and move the focus there, opening it when it is folded. */
function goTo(id: string) {
  const el = document.getElementById(id) ?? document.getElementById("pb-workflow");
  if (!el) return;
  if (el instanceof HTMLDetailsElement) el.open = true;
  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
  el.scrollIntoView({ block: "start" });
  el.focus({ preventScroll: true });
}

/**
 * The numbered workflow of a policy brief, from the decision to publication, on one page. The server says which step is
 * next and what blocks it; submission and publication use the ordinary actions of the brief.
 */
export function PolicyWorkflow({ briefId, version, state, claims, sections }: { briefId: string; version: number; state: string; claims: BriefClaim[]; sections: { key: string; heading: string; body: string }[] }) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const token = auth?.token;
  const [meta, setMeta] = useState<PolicyMeta | null>(null);
  const [wf, setWf] = useState<PolicyWorkflowState | null>(null);
  const [ai, setAi] = useState(false);
  const [error, setError] = useState<Outcome | null>(null);
  const [notice, setNotice] = useState<Outcome | null>(null);
  const [tick, setTick] = useState(0);
  const base = `/api/v1/briefs/${encodeURIComponent(briefId)}`;

  useEffect(() => {
    if (!token) return;
    let live = true;
    void Promise.all([apiRequest<PolicyMeta>("/api/v1/policy-briefs/meta", { token }), apiGet<AIStatus>("/api/v1/ai/status", undefined, token)]).then(([m, s]) => {
      if (!live) return;
      if (m.ok) setMeta(m.data);
      else setError({ ok: false, status: m.status, message: m.message });
      setAi(s.ok && s.data.enabled);
    });
    return () => {
      live = false;
    };
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let live = true;
    void apiRequest<PolicyWorkflowState>(`${base}/workflow`, { token, timeoutMs: 60000 }).then((r) => {
      if (!live) return;
      if (r.ok) {
        setWf(r.data);
        setError(null);
      } else setError({ ok: false, status: r.status, message: r.message });
    });
    return () => {
      live = false;
    };
  }, [base, token, version, state, tick]);

  const refresh = useCallback(
    (message: string) => {
      setNotice({ ok: true, message });
      setTick((n) => n + 1);
      router.refresh();
    },
    [router],
  );
  const saved = useCallback((r: Saved) => refresh(fill(t(r.claim_check.passed ? "pb.saved" : "pb.savedProblems"), { v: r.version })), [refresh, t]);

  if (!token) return null;
  if (!wf || !meta)
    return (
      <section className="card" id="pb-workflow">
        <h2>{t("pb.wf.title")}</h2>
        {error ? <OutcomeBox outcome={error} /> : <p className="muted">{t("state.loading")}</p>}
      </section>
    );
  return (
    <section className="card pb-workflow" id="pb-workflow" aria-labelledby="pb-wf-h">
      <h2 id="pb-wf-h">{t("pb.wf.title")}</h2>
      <Rail wf={wf} />
      <OutcomeBox outcome={error ?? notice} />
      <Steps key={briefId} wf={wf} meta={meta} ai={ai} token={token} base={base} version={version} claims={claims} sections={sections} saved={saved} refresh={refresh} />
    </section>
  );
}

function Rail({ wf }: { wf: PolicyWorkflowState }) {
  const { t } = useI18n();
  const now = wf.steps.find((s) => s.n === wf.current);
  return (
    <>
      <ol className="pb-rail">
        {wf.steps.map((s) => (
          <li key={s.key} className={s.done ? "is-done" : s.n === wf.current ? "is-now" : undefined} aria-current={s.n === wf.current ? "step" : undefined}>
            <button type="button" onClick={() => goTo(`pb-${s.key}`)}>
              <span className="pb-rail__n" aria-hidden="true">
                {s.done ? "✓" : s.n}
              </span>
              <span>
                {t(`pb.s.${s.key}`)}
                <span className="small muted">
                  {" "}
                  {t(`pb.who.${s.who}`)} · {t(s.done ? "pb.wf.done" : s.n === wf.current ? "pb.wf.now" : "pb.wf.later")}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
      {now ? (
        <div className="pb-next">
          <p>
            <strong>
              {t("pb.wf.next")} ({t(`pb.who.${now.who}`)}): {now.n}. {t(`pb.s.${now.key}`)}.
            </strong>{" "}
            {now.next_action}{" "}
            <button type="button" className="btn btn--secondary btn--small" onClick={() => goTo(`pb-${now.key}`)}>
              {t("pb.wf.goto")} {now.n}
            </button>
          </p>
        </div>
      ) : (
        <p>{t("pb.wf.complete")}</p>
      )}
    </>
  );
}

function Step({ wf, k, children }: { wf: PolicyWorkflowState; k: PolicyWorkflowState["steps"][number]["key"]; children: React.ReactNode }) {
  const { t } = useI18n();
  const s = wf.steps.find((x) => x.key === k)!;
  return (
    <section className="pb-step" id={`pb-${s.key}`} aria-labelledby={`pb-${s.key}-h`} tabIndex={-1}>
      <h3 id={`pb-${s.key}-h`}>
        {s.n}. {t(`pb.s.${s.key}`)} <span className="tag">{t(s.done ? "pb.wf.done" : s.n === wf.current ? "pb.wf.now" : "pb.wf.later")}</span>
      </h3>
      {s.blockers.length ? (
        <ul className="checklist small">
          {s.blockers.map((b) => (
            <li key={b.check}>
              <CheckLine c={{ ...(wf.checks.find((c) => c.id === b.check) as BriefCheck) }} />
            </li>
          ))}
        </ul>
      ) : null}
      {children}
    </section>
  );
}

type StepProps = {
  wf: PolicyWorkflowState;
  meta: PolicyMeta;
  ai: boolean;
  token: string;
  base: string;
  version: number;
  claims: BriefClaim[];
  sections: { key: string; heading: string; body: string }[];
  saved: (r: Saved) => void;
  refresh: (m: string) => void;
};

function Steps(p: StepProps) {
  const { wf, meta, claims, version, sections } = p;
  const { locale, t } = useI18n();
  const claimMap = useMemo(() => new Map(claims.map((c) => [c.id, c])), [claims]);
  const claimsKey = useMemo(() => claims.map((c) => `${c.id}=${c.value}`).join(), [claims]);

  // An edit in progress survives other saves. It is sent for the current version only while what it started from (the
  // saved text and the numbering of the citations) is unchanged; otherwise the server refuses it and the text stays.
  const { domain: _domain, ...framing } = wf.decision;
  void _domain;
  const savedJudgment: Judgment = { implications: wf.implications, recommendations: wf.recommendations };
  const [frameEdit, setFrameEdit] = useState<Editing<Framing> | null>(null);
  const [judgeEdit, setJudgeEdit] = useState<Editing<Judgment> | null>(null);
  const stamp = (x: unknown) => `${claimsKey}|${JSON.stringify(x)}`;
  const baseOf = <T,>(e: Editing<T>, now: unknown) => (wf.version === version && e.server === stamp(now) ? version : e.base);

  const label = (list: { id: string; label: { en: string; fr: string } }[], id: string) => list.find((x) => x.id === id)?.label[locale] ?? id;
  const product = (id: string) => (id === "source_notices" ? t("pb.r.notices") : label(meta.products, id));
  const heading = (k: string) => (k === "decision" ? t("pb.s.decision") : k === "recommendations" ? t("pb.j.recs") : (sections.find((s) => s.key === k)?.heading ?? k));

  return (
    <>
      <Step wf={wf} k="decision">
        {frameEdit ? (
          <FrameEditor
            {...p}
            value={frameEdit.value}
            onChange={(value) => setFrameEdit({ ...frameEdit, value })}
            baseVersion={baseOf(frameEdit, framing)}
            close={() => setFrameEdit(null)}
          />
        ) : (
          <>
            <p className="small muted">
              {label(meta.domains, wf.decision.domain)} · {label(meta.layers, wf.decision.audience_layer)} · {label(meta.editions, wf.decision.edition)}
            </p>
            <DecisionBody d={wf.decision} claims={claimMap} t={t} locale={locale} />
            {wf.can.edit ? (
              <button type="button" className="btn btn--secondary btn--small" onClick={() => setFrameEdit({ value: framing, base: version, server: stamp(framing) })}>
                {t("pb.edit")}
              </button>
            ) : null}
          </>
        )}
      </Step>

      <Step wf={wf} k="plan">
        <ul className="checklist small">
          {wf.evidence.map((r) => (
            <li key={r.product_id}>
              <span>
                <strong>{product(r.product_id)}</strong> · {t(`pb.tier.${r.tier}`)}
                {r.waiver ? (
                  <>
                    {" "}
                    · {t("pb.waived")}: {r.waiver.reason}
                  </>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      </Step>

      <Step wf={wf} k="evidence">
        <p className="small">
          {fill(t("pb.ev.asOf"), { date: fmtDate(wf.as_of, locale) })}
          {wf.notices ? ` · ${fill(t("pb.ev.notices"), { n: wf.notices })}` : ""}
        </p>
        <ul className="checklist small">
          {wf.evidence.map((r) => (
            <li key={r.product_id}>
              <span>
                <strong>{product(r.product_id)}</strong>: {t(r.status === "accepted" ? "pb.ev.accepted" : r.status === "excluded" ? "pb.ev.excluded" : "pb.ev.missing")}
                {r.gaps.length ? ` (${r.gaps.join("; ")})` : ""}
              </span>
            </li>
          ))}
        </ul>
        {wf.previous ? <Previous p={wf.previous} /> : null}
        {wf.can.edit ? <Rebuild key={version} {...p} blocked={judgeEdit !== null || frameEdit !== null} /> : null}
      </Step>

      <Step wf={wf} k="draft">
        <p className="small">{t("pb.draft.body")}</p>
        {wf.can.edit ? (
          <button type="button" className="btn btn--secondary btn--small" onClick={() => goTo("act-edit")}>
            {t("pb.draft.link")}
          </button>
        ) : null}
      </Step>

      <Step wf={wf} k="judgment">
        <JudgmentEditor
          {...p}
          value={judgeEdit?.value ?? savedJudgment}
          dirty={judgeEdit !== null}
          onChange={(value) => setJudgeEdit((e) => (e ? { ...e, value } : { value, base: version, server: stamp(savedJudgment) }))}
          baseVersion={judgeEdit ? baseOf(judgeEdit, savedJudgment) : version}
          close={() => setJudgeEdit(null)}
        />
      </Step>

      <Step wf={wf} k="signoff">
        <Checks checks={wf.checks} />
        <SignOff key={wf.content_hash} {...p} heading={heading} />
      </Step>

      <Step wf={wf} k="review">
        {wf.clearance ? (
          <>
            <p>{fill(t("pb.r.by"), { name: wf.clearance.by, date: fmtDateTime(wf.clearance.at, locale) })}</p>
            {wf.clearance.self_review ? <p className="small field-warning">{t("pb.r.self")}</p> : null}
          </>
        ) : wf.can.clear ? (
          <Clearance key={`${wf.content_hash}-${wf.checklist.fingerprint}`} {...p} product={product} />
        ) : (
          <p className="small muted">{t("pb.r.waiting")}</p>
        )}
      </Step>

      <Step wf={wf} k="publish">
        <p className="small muted">{t("pb.p.waiting")}</p>
        {wf.state === "approved" ? (
          <button type="button" className="btn btn--secondary btn--small" onClick={() => goTo("act-h")}>
            {t("act.title")}
          </button>
        ) : null}
      </Step>
    </>
  );
}

function useSave() {
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  async function send<T>(call: Promise<ApiResult<T>>, done: (d: T) => void) {
    setBusy(true);
    setOutcome(null);
    const r = await call;
    setBusy(false);
    if (r.ok) done(r.data);
    else setOutcome({ ok: false, status: r.status, message: r.message });
  }
  return { busy, outcome, setOutcome, send };
}

type AIResult<T> = { status: string; error: string | null; proposal: (T & { dropped: Dropped }) | null };

/** Asks for suggestions. They fill unsaved boxes only; one that failed its check is named with the reason. */
function Suggest<T>({ task, base, token, onResult }: { task: "framing" | "judgment"; base: string; token: string; onResult: (p: T) => void }) {
  const { t } = useI18n();
  const { busy, outcome, setOutcome, send } = useSave();
  const [dropped, setDropped] = useState<Dropped | null>(null);
  return (
    <div>
      <button
        type="button"
        className="btn btn--secondary btn--small"
        disabled={busy}
        aria-busy={busy}
        onClick={() => {
          setDropped(null);
          void send(apiRequest<AIResult<T>>(`${base}/ai`, { method: "POST", token, body: { task, locale: null }, timeoutMs: 180000 }), (r) => {
            if (r.status !== "succeeded" || !r.proposal) return setOutcome({ ok: false, status: null, message: r.error ?? r.status });
            onResult(r.proposal);
            setDropped(r.proposal.dropped);
          });
        }}
      >
        {busy ? t("pb.ai.running") : t("pb.ai.suggest")}
      </button>
      <OutcomeBox outcome={outcome} />
      <div aria-live="polite">
        {dropped ? <p className="small">{t(`pb.ai.${task}`)}</p> : null}
        {dropped?.length ? (
          <>
            <p className="small">{t("pb.ai.dropped")}</p>
            <ul className="small">
              {dropped.map((d) => (
                <li key={d.item}>
                  <strong>{d.item}</strong>: {d.reasons.join("; ")}
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </div>
    </div>
  );
}

type EditorProps<T> = StepProps & { value: T; onChange: (v: T) => void; baseVersion: number; close: () => void };

function FrameEditor({ wf, meta, ai, base, token, saved, value, onChange, baseVersion, close }: EditorProps<Framing>) {
  const { t } = useI18n();
  const { busy, outcome, send } = useSave();
  const evidence = useHeld(wf.iso3, token);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void send(apiRequest<Saved>(`${base}/decision`, { method: "PUT", token, body: { ...value, base_version: baseVersion }, timeoutMs: 60000 }), (r) => {
          close();
          saved(r);
        });
      }}
    >
      {ai ? <Suggest<Partial<Framing>> task="framing" base={base} token={token} onResult={(s) => onChange({ ...value, owner: s.owner ?? value.owner, purpose: s.purpose ?? value.purpose, why_now: s.why_now ?? value.why_now })} /> : null}
      <DecisionFields id="pbd" value={value} onChange={onChange} meta={meta} domain={wf.decision.domain} iso3={wf.iso3} evidence={evidence} cited />
      <div className="btn-row">
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t("pb.saving") : t("pb.save")}
        </button>
        <button className="btn btn--secondary" type="button" disabled={busy} onClick={close}>
          {t("act.discard")}
        </button>
      </div>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}

function Previous({ p }: { p: PreviousBrief }) {
  const { locale, t } = useI18n();
  if (p.refusal)
    return (
      <p className="small">
        {t("pb.prev.title")}: {t("pb.prev.not")} ({p.refusal})
      </p>
    );
  const num = (v: number, d: number, unit: string) => `${fmtNumber(v, locale, d)}${unit === "%" ? "%" : ` ${unit}`}`;
  return (
    <details className="disclosure" open>
      <summary id="pb-prev-h">{t("pb.prev.title")}</summary>
      <p className="small">
        <Link className="obs-link" href={`/briefs/${p.brief_id}`}>{fill(t("pb.prev.of"), { date: fmtDate(p.as_of, locale) })}</Link>
      </p>
      {p.rows.length ? (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="pb-prev-h">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("pb.prev.measure")}</th>
                <th scope="col">{t("pb.prev.then")}</th>
                <th scope="col">{t("pb.prev.now")}</th>
                <th scope="col">{t("pb.prev.change")}</th>
              </tr>
            </thead>
            <tbody>
              {p.rows.map((r) => (
                <tr key={r.key}>
                  <th scope="row">{r.label}</th>
                  <td>
                    {num(r.then, r.decimals, r.unit)} <span className="small muted">({r.then_period})</span>
                  </td>
                  <td>
                    {num(r.now, r.decimals, r.unit)} <span className="small muted">({r.now_period})</span>
                  </td>
                  <td>{changeText(r, t("pb.prev.points"), t("pb.prev.unchanged"), (n, d) => fmtNumber(n, locale, d))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {p.not_compared.length ? (
        <p className="small muted">
          {t("pb.prev.not")}: {p.not_compared.map((x) => `${x.label} (${x.why})`).join("; ")}
        </p>
      ) : null}
      {p.actions.length ? (
        <>
          <p className="small">{t("pb.prev.actions")}</p>
          <ul className="small">
            {p.actions.map((a) => (
              <li key={a.id}>
                <strong>{a.actor}</strong>: {a.action}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </details>
  );
}

function Rebuild({ wf, meta, base, token, version, saved, blocked }: StepProps & { blocked: boolean }) {
  const { t } = useI18n();
  const { busy, outcome, send } = useSave();
  const plan = Object.fromEntries(wf.evidence.map((r) => [r.product_id, r.default_tier]));
  const [tiers, setTiers] = useState<Record<string, Tier>>(() => Object.fromEntries(wf.evidence.map((r) => [r.product_id, r.tier])));
  const [waivers, setWaivers] = useState<Record<string, string>>(() => Object.fromEntries(wf.evidence.filter((r) => r.waiver).map((r) => [r.product_id, r.waiver!.reason])));
  return (
    <details className="disclosure">
      <summary>{t("pb.ev.rebuild")}</summary>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (missingWaivers(plan, tiers, waivers).length) return;
          void send(apiRequest<Saved>(`${base}/evidence`, { method: "POST", token, body: { base_version: version, tiers, waivers }, timeoutMs: 120000 }), saved);
        }}
      >
        <p className="small">{t("pb.ev.rebuildHint")}</p>
        <PlanFields
          id="pbr"
          meta={meta}
          plan={plan}
          tiers={tiers}
          waivers={waivers}
          onChange={(a, b) => {
            setTiers(a);
            setWaivers(b);
          }}
        />
        <button className="btn" type="submit" disabled={busy || blocked} aria-busy={busy} aria-describedby={blocked ? "pb-rebuild-why" : undefined}>
          {busy ? t("pb.ev.rebuilding") : t("pb.ev.rebuild")}
        </button>
        {blocked ? <DisabledReason id="pb-rebuild-why">{t("pb.ev.saveFirst")}</DisabledReason> : null}
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function JudgmentEditor({ wf, meta, ai, base, token, claims, sections, saved, value, dirty, onChange, baseVersion, close }: EditorProps<Judgment> & { dirty: boolean }) {
  const { locale, t } = useI18n();
  const { busy, outcome, send } = useSave();
  const [spare, setSpare] = useState("");
  const recs = value.recommendations;
  // A recommendation may only rest on figures that the findings or the implications present.
  const shown = claimMarkers([...sections.filter((s) => ["summary", "findings", "changes"].includes(s.key)).map((s) => s.body), value.implications].join("\n"));
  const setRecs = (recommendations: Recommendation[]) => onChange({ ...value, recommendations });
  const setRec = (i: number, change: Partial<Recommendation>) => setRecs(recs.map((r, j) => (j === i ? { ...r, ...change } : r)));
  const texts = [...sections.map((s) => s.body), value.implications];
  const name = (id: string) => {
    const words = figureContext(texts, id);
    if (words) return `${id}: ${words}`;
    const c = claims.find((x) => x.id === id);
    return c ? claimShort(c, locale) : id;
  };

  if (!wf.can.edit) return null;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void send(
          apiRequest<Saved>(`${base}/judgment`, { method: "PUT", token, body: { base_version: baseVersion, implications: value.implications, recommendations: recs }, timeoutMs: 60000 }),
          (r) => {
            close();
            saved(r);
          },
        );
      }}
    >
      {ai ? (
        <Suggest<Judgment>
          task="judgment"
          base={base}
          token={token}
          onResult={(s) => {
            const written = value.implications.trim() !== "";
            setSpare(written ? s.implications : "");
            onChange({ implications: written ? value.implications : s.implications, recommendations: [...recs, ...s.recommendations].slice(0, MAX_RECS) });
          }}
        />
      ) : null}
      {spare ? (
        <div className="small">
          <p>{t("pb.ai.replace")}</p>
          <div className="ai-text">{spare}</div>
        </div>
      ) : null}
      <div className="field">
        <label htmlFor="pbj-impl">{t("pb.j.implications")}</label>
        <textarea id="pbj-impl" rows={6} value={value.implications} aria-describedby="pbj-impl-h" onChange={(e) => onChange({ ...value, implications: e.target.value })} />
        <p id="pbj-impl-h" className="small muted">
          {t("pb.j.implHint")}
        </p>
      </div>
      {recs.map((r, i) => (
        <fieldset key={i} className="pb-rec">
          <legend>
            {t("pb.j.rec")} P{i + 1} {r.ai_assisted ? <span className="tag tag--experimental">{t("pb.j.ai")}</span> : null}
          </legend>
          <div className="pb-pair">
            <OptionText
              id={`pbj-${i}-actor`}
              label={t("pb.j.actor")}
              context={`P${i + 1}`}
              options={optionsFor(meta.options.owner, wf.decision.domain)}
              value={r.actor}
              onChange={(actor) => setRec(i, { actor })}
              limits={[3, 200]}
              required
            />
            <div className="field">
              <label htmlFor={`pbj-${i}-when`}>{t("pb.j.horizon")}</label>
              <select id={`pbj-${i}-when`} value={r.horizon} onChange={(e) => setRec(i, { horizon: e.target.value })}>
                {meta.horizons.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.label[locale]}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor={`pbj-${i}-action`}>{t("pb.j.action")}</label>
            <textarea id={`pbj-${i}-action`} rows={3} required minLength={15} maxLength={600} value={r.action} onChange={(e) => setRec(i, { action: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`pbj-${i}-effect`}>{t("pb.j.effect")}</label>
            <textarea id={`pbj-${i}-effect`} rows={2} required minLength={10} maxLength={400} value={r.expected_effect} onChange={(e) => setRec(i, { expected_effect: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`pbj-${i}-ev`}>{t("pb.j.evidence")}</label>
            {r.evidence.length ? (
              <ul className="small pb-evidence">
                {r.evidence.map((id) => (
                  <li key={id}>
                    {name(id)}{" "}
                    <button type="button" className="btn btn--secondary btn--small" onClick={() => setRec(i, { evidence: r.evidence.filter((x) => x !== id) })}>
                      {t("pb.j.remove")}
                      <span className="visually-hidden"> {id}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            <select id={`pbj-${i}-ev`} value="" onChange={(e) => e.target.value && setRec(i, { evidence: [...r.evidence, e.target.value] })}>
              <option value="">{t("pb.j.pick")}</option>
              {shown
                .filter((id) => !r.evidence.includes(id) && claims.some((c) => c.id === id))
                .map((id) => (
                  <option key={id} value={id}>
                    {name(id)}
                  </option>
                ))}
            </select>
          </div>
          <div className="btn-row">
            {i ? (
              <button type="button" className="btn btn--secondary btn--small" onClick={() => setRecs([...recs.slice(0, i - 1), r, recs[i - 1], ...recs.slice(i + 1)])}>
                {t("pb.j.up")}
                <span className="visually-hidden"> P{i + 1}</span>
              </button>
            ) : null}
            <button type="button" className="btn btn--secondary btn--small" onClick={() => setRecs(recs.filter((_, j) => j !== i))}>
              {t("pb.j.remove")}
              <span className="visually-hidden"> P{i + 1}</span>
            </button>
          </div>
        </fieldset>
      ))}
      <div className="btn-row">
        <button
          type="button"
          className="btn btn--secondary"
          disabled={recs.length >= MAX_RECS}
          onClick={() => setRecs([...recs, { id: "", actor: "", action: "", horizon: "immediate", expected_effect: "", evidence: [], ai_assisted: false }])}
        >
          {t("pb.j.add")}
        </button>
        <button className="btn" type="submit" disabled={busy || !dirty}>
          {busy ? t("pb.saving") : t("pb.save")}
        </button>
        {dirty ? (
          <>
            <button type="button" className="btn btn--secondary" disabled={busy} onClick={close}>
              {t("act.discard")}
            </button>
            <span className="small" role="status">
              {t("pb.j.unsaved")}
            </span>
          </>
        ) : null}
      </div>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}

function CheckLine({ c }: { c: BriefCheck }) {
  const { t } = useI18n();
  const mark = { pass: ["good", "✓"], warn: ["warning", "!"], fail: ["critical", "✕"] }[c.status];
  const target = SECTION_ANCHOR[c.section];
  return (
    <>
      <span className={`chip chip--${mark[0]}`}>
        <span className="chip__icon" aria-hidden="true">
          {mark[1]}
        </span>
        {t(`pb.c.${c.status}`)}
      </span>
      <span className="pb-check">
        <strong>{t(`pb.k.${c.id}` as MessageKey)}</strong> <span className="muted">({t(`pb.g.${c.group}` as MessageKey)})</span>
        <br />
        {c.detail}
        {c.action ? (
          <>
            <br />
            {t("pb.c.do")} {c.action}
          </>
        ) : null}
      </span>
      {c.status !== "pass" && target ? (
        <button type="button" className="btn btn--secondary btn--small" onClick={() => goTo(target)}>
          {t("pb.wf.goto")}
          <span className="visually-hidden">: {t(`pb.k.${c.id}` as MessageKey)}</span>
        </button>
      ) : null}
    </>
  );
}

function Checks({ checks }: { checks: BriefCheck[] }) {
  const { t } = useI18n();
  const { todo, passed } = groupChecks(checks);
  const list = (rows: BriefCheck[]) => (
    <ul className="checklist small">
      {rows.map((c) => (
        <li key={c.id}>
          <CheckLine c={c} />
        </li>
      ))}
    </ul>
  );
  const fails = todo.filter((c) => c.status === "fail").length;
  return (
    <>
      <p>{fill(t("pb.c.summary"), { f: fails, w: todo.length - fails, p: passed.length })}</p>
      {todo.length ? list(todo) : null}
      <details className="disclosure">
        <summary>{t("pb.c.showPassed")}</summary>
        {list(passed)}
      </details>
    </>
  );
}

function SignOff({ wf, base, token, refresh, heading }: StepProps & { heading: (k: string) => string }) {
  const { locale, t } = useI18n();
  const { busy, outcome, send } = useSave();
  const [read, setRead] = useState<string[]>([]);
  const failing = wf.checks.some((c) => c.status === "fail");
  if (wf.signoff) {
    return (
      <p>
        {fill(t("pb.so.done"), { name: wf.signoff.by, date: fmtDateTime(wf.signoff.at, locale) })} {wf.can.sign ? t("pb.so.submit") : null}{" "}
        {wf.can.sign ? (
          <button type="button" className="btn btn--secondary btn--small" onClick={() => goTo("act-h")}>
            {t("pb.so.link")}
          </button>
        ) : null}
      </p>
    );
  }
  if (!wf.can.sign) return <p className="small muted">{t("pb.so.onlyAuthor")}</p>;
  if (failing) return <p className="small">{t("pb.so.notYet")}</p>;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void send(apiRequest<{ version: number }>(`${base}/signoff`, { method: "PUT", token, body: { content_hash: wf.content_hash, sections: read }, timeoutMs: 60000 }), () => refresh(t("pb.so.saved")));
      }}
    >
      <h4>{t("pb.so.title")}</h4>
      <p className="small">{t("pb.so.intro")}</p>
      <fieldset className="stage-fieldset">
        <legend>{t("pb.so.read")}</legend>
        {wf.sign_sections.map((k) => (
          <label key={k} className="inline-check">
            <input type="checkbox" checked={read.includes(k)} onChange={(e) => setRead((cur) => (e.target.checked ? [...cur, k] : cur.filter((x) => x !== k)))} />
            {heading(k)}
          </label>
        ))}
      </fieldset>
      <button className="btn" type="submit" disabled={busy || read.length < wf.sign_sections.length}>
        {busy ? t("pb.saving") : t("pb.so.sign")}
      </button>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}

function Clearance({ wf, base, token, refresh, product }: StepProps & { product: (id: string) => string }) {
  const { locale, t } = useI18n();
  const { busy, outcome, send } = useSave();
  const mine = wf.my_clearance;
  const [answers, setAnswers] = useState<Record<string, Answer>>(mine?.answers ?? {});
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>(mine?.suitability ?? {});
  const [note, setNote] = useState(mine?.note ?? "");
  const [confirm, setConfirm] = useState(false);

  function save(authorize: boolean) {
    void send(
      apiRequest<{ authorized: boolean }>(`${base}/clearance`, {
        method: "PUT",
        token,
        body: { content_hash: wf.content_hash, checklist_fingerprint: wf.checklist.fingerprint, answers, suitability: verdicts, note: note.trim() || null, authorize },
        timeoutMs: 60000,
      }),
      (r) => refresh(t(r.authorized ? "pb.r.authorized" : "pb.r.saved")),
    );
  }

  return (
    <div>
      {wf.open_items ? (
        <p>
          {fill(t("pb.r.sections"), { n: wf.open_items })} <Link href={`/review?brief=${encodeURIComponent(wf.brief_id)}`}>{t("pb.r.open")}</Link>
        </p>
      ) : null}
      <h4>{t("pb.r.checklist")}</h4>
      <p className="small muted">{t("pb.r.intro")}</p>
      {wf.checklist.items.map((it, n) => {
        const a = answers[it.id];
        return (
          <fieldset key={it.id} className="pb-rec">
            <legend>
              {n + 1}. {it.label[locale]}
            </legend>
            {(["acceptable", "changes_required", ...(it.allow_na ? (["not_applicable"] as const) : [])] as const).map((v) => (
              <label key={v} className="inline-check">
                <input type="radio" name={`pbc-${it.id}`} checked={a?.answer === v} onChange={() => setAnswers({ ...answers, [it.id]: { ...a, answer: v } })} />
                {t(`pb.r.${v}`)}
              </label>
            ))}
            {needsReason(it, a) ? (
              <div className="field">
                <label htmlFor={`pbc-${it.id}-r`}>{t(a?.answer === "acceptable" ? "pb.r.source" : "pb.r.reason")}</label>
                <textarea id={`pbc-${it.id}-r`} rows={2} maxLength={2000} value={a?.reason ?? ""} onChange={(e) => setAnswers({ ...answers, [it.id]: { ...a, reason: e.target.value } })} />
              </div>
            ) : null}
          </fieldset>
        );
      })}
      <h4>{t("pb.r.evidence")}</h4>
      {wf.judged_products.map((pid) => {
        const v = verdicts[pid];
        return (
          <fieldset key={pid} className="pb-rec">
            <legend>{product(pid)}</legend>
            {(["suitable", "limited", "unsuitable"] as const).map((x) => (
              <label key={x} className="inline-check">
                <input type="radio" name={`pbv-${pid}`} checked={v?.verdict === x} onChange={() => setVerdicts({ ...verdicts, [pid]: { ...v, verdict: x } })} />
                {t(`pb.r.${x}`)}
              </label>
            ))}
            {v?.verdict && v.verdict !== "suitable" ? (
              <div className="field">
                <label htmlFor={`pbv-${pid}-r`}>{t("pb.r.reason")}</label>
                <textarea id={`pbv-${pid}-r`} rows={2} maxLength={2000} value={v.reason ?? ""} onChange={(e) => setVerdicts({ ...verdicts, [pid]: { ...v, reason: e.target.value } })} />
              </div>
            ) : null}
          </fieldset>
        );
      })}
      <div className="field">
        <label htmlFor="pbc-note">{t("pb.r.note")}</label>
        <textarea id="pbc-note" rows={2} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      {mine?.problems.length ? (
        <>
          <p className="small">{t("pb.r.open.list")}</p>
          <ul className="small">
            {mine.problems.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      ) : null}
      <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => save(false)}>
        {busy ? t("pb.saving") : t("pb.r.save")}
      </button>
      <div className="action-block action-block--publish">
        <label className="inline-check">
          <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
          {t("pb.r.confirm")}
        </label>
        <div className="btn-row">
          <button type="button" className="btn" disabled={busy || !confirm || wf.open_items > 0} onClick={() => save(true)}>
            {t("pb.r.authorize")}
          </button>
        </div>
      </div>
      <OutcomeBox outcome={outcome} />
    </div>
  );
}
