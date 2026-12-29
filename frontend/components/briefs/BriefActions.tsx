"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest } from "@/lib/api";
import { statusLabel } from "@/lib/i18n";
import { REVIEW_STAGES, roleAtLeast } from "@/lib/roles";
import type { ClaimCheck, Publication } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { OutcomeBox, type Outcome } from "../m5common";
import { ReviewerSelect, useReviewers } from "../review/assignees";
import { AIAssist } from "./AIAssist";
import { ClaimCheckBox } from "./ClaimCheckBox";
import { claimMarkers } from "./BriefBody";

type Section = { key: string; heading: string; body: string };
type Done = (message: string, check?: ClaimCheck) => void;
type VersionResult = { id: string; state: string; version: number; changed_sections: string[]; claim_check: ClaimCheck };

/**
 * Workflow actions for staff. Controls are offered only when the signed-in role and the brief state allow them;
 * the API enforces every rule and its refusal message is shown verbatim.
 */
export function BriefActions({
  briefId,
  state,
  currentVersion,
  viewingVersion,
  sections,
  reviewStages,
  publishedVersion,
  policy = false,
}: {
  briefId: string;
  state: string;
  currentVersion: number;
  viewingVersion: number;
  /** Sections of the current version (null when another version is being viewed). */
  sections: Section[] | null;
  reviewStages: string[];
  publishedVersion: number | null;
  /** A policy brief: its evidence and its judgment are changed in its workflow, not here. */
  policy?: boolean;
}) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const role = auth?.user.role;
  // Success notices live here, not in the forms: a form unmounts when the state it acts on changes.
  const [notice, setNotice] = useState<{ message: string; check?: ClaimCheck } | null>(null);

  if (!auth) {
    return (
      <section className="card actions-card" aria-labelledby="act-h">
        <h2 id="act-h">{t("act.title")}</h2>
        <p className="small">{t("m5.signInTab")}</p>
        <Link className="btn btn--secondary" href={`/signin?next=/briefs/${encodeURIComponent(briefId)}`}>
          {t("auth.signIn")}
        </Link>
      </section>
    );
  }

  const analyst = roleAtLeast(role, "analyst");
  const publisher = roleAtLeast(role, "publisher");
  const canSubmit = analyst && (state === "draft" || state === "changes_requested");
  const canEdit = analyst && state !== "superseded" && sections !== null;
  const canRedraft = analyst && !policy && state !== "superseded";
  const canPublish = publisher && state === "approved";
  const canSupersede = publisher && (state === "published" || state === "corrected");
  const done: Done = (message, check) => {
    setNotice({ message, check });
    router.refresh();
  };
  const none = !canSubmit && !canEdit && !canRedraft && !canPublish && !canSupersede;

  return (
    <section className="card actions-card" aria-labelledby="act-h">
      <h2 id="act-h">{t("act.title")}</h2>
      <p className="small muted">
        {t("auth.role")}: <strong>{role}</strong> · {t("brief.state")}: <strong>{statusLabel(locale, state)}</strong> · {t("m5.currentVersion")} v
        {currentVersion}
      </p>
      {viewingVersion !== currentVersion ? <p className="small">{t("act.otherVersion")}</p> : null}
      {none ? <p className="small">{t("act.none")}</p> : null}
      <OutcomeBox outcome={notice ? { ok: true, message: notice.message } : null} />
      {notice?.check ? <ClaimCheckBox check={notice.check} t={t} locale={locale} headingLevel={3} explain /> : null}
      {canSubmit ? <SubmitForm briefId={briefId} reviewStages={reviewStages} token={auth.token} onDone={done} /> : null}
      {canPublish ? <PublishForm briefId={briefId} hasEarlier={publishedVersion !== null} token={auth.token} onDone={done} /> : null}
      {canEdit && sections ? <EditForm key={currentVersion} briefId={briefId} sections={policy ? sections.filter((s) => s.key !== "changes" && s.key !== "implications") : sections} token={auth.token} onDone={done} /> : null}
      {canEdit ? <AIAssist key={`ai-${currentVersion}`} briefId={briefId} token={auth.token} onApplied={done} /> : null}
      {canRedraft ? <RedraftForm briefId={briefId} token={auth.token} onDone={done} /> : null}
      {canSupersede ? <SupersedeForm briefId={briefId} token={auth.token} onDone={done} /> : null}
      {!publisher && state === "approved" ? <p className="small muted">{t("act.publishNeedsRole")}</p> : null}
    </section>
  );
}

function SubmitForm({ briefId, reviewStages, token, onDone }: { briefId: string; reviewStages: string[]; token: string; onDone: Done }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const [stages, setStages] = useState<string[]>(reviewStages.length ? reviewStages : ["technical"]);
  const reviewers = useReviewers(token);
  const [assignees, setAssignees] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<{ state: string; review_stages: string[] }>(`/api/v1/briefs/${encodeURIComponent(briefId)}/submit`, {
      method: "POST",
      token,
      body: {
        stages,
        assignees: Object.fromEntries(stages.filter((s) => assignees[s]).map((s) => [s, assignees[s]])),
      },
      timeoutMs: 60000,
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    onDone(`${t("act.submitted")} ${statusLabel(locale, res.data.state)} · ${res.data.review_stages.map((s) => t(`stage.${s}` as "stage.technical")).join(", ")}`);
  }

  return (
    <form className="action-block" onSubmit={submit}>
      <h3>{t("act.submit")}</h3>
      <fieldset className="stage-fieldset">
        <legend>{t("act.stages")}</legend>
        {REVIEW_STAGES.map((s) => (
          <label key={s} className="inline-check">
            <input
              type="checkbox"
              checked={stages.includes(s)}
              onChange={(e) => setStages((cur) => (e.target.checked ? [...cur, s] : cur.filter((x) => x !== s)))}
            />
            {t(`stage.${s}`)}
          </label>
        ))}
      </fieldset>
      <p className="small muted">{t("act.stagesHint")}</p>
      {reviewers && reviewers.length && stages.length ? (
        <fieldset className="stage-fieldset">
          <legend>{t("act.assignees")}</legend>
          {REVIEW_STAGES.filter((s) => stages.includes(s)).map((s) => (
            <ReviewerSelect
              key={s}
              id={`sub-as-${s}`}
              label={t(`stage.${s}`)}
              value={assignees[s] ?? ""}
              reviewers={reviewers}
              selfId={auth?.user.id}
              onChange={(v) => setAssignees((cur) => ({ ...cur, [s]: v }))}
            />
          ))}
          <p className="small muted">{t("rv.assignHint")}</p>
        </fieldset>
      ) : null}
      <button className="btn" type="submit" disabled={busy || stages.length === 0} aria-describedby={stages.length === 0 ? "submit-why" : undefined}>
        {busy ? t("wb.running") : t("act.submit")}
      </button>
      {stages.length === 0 ? (
        <p id="submit-why" className="small">
          {t("act.stagesNone")}
        </p>
      ) : null}
      <OutcomeBox outcome={outcome} />
    </form>
  );
}

function PublishForm({ briefId, hasEarlier, token, onDone }: { briefId: string; hasEarlier: boolean; token: string; onDone: Done }) {
  const { t } = useI18n();
  const [kind, setKind] = useState<"update" | "correction">("update");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const noteRequired = hasEarlier && kind === "correction";

  async function publish(e: React.FormEvent) {
    e.preventDefault();
    if (noteRequired && !note.trim()) {
      setOutcome({ ok: false, status: 422, message: t("act.noticeRequired") });
      return;
    }
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<Publication>(`/api/v1/briefs/${encodeURIComponent(briefId)}/publish`, {
      method: "POST",
      token,
      body: { kind: hasEarlier ? kind : null, note: note.trim() || null },
      timeoutMs: 120000, // every edition is written, and those of a policy brief are 14 files
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    onDone(`${t("act.published")} v${res.data.brief_version} · ${t(`pubkind.${res.data.kind}` as "pubkind.original")} · ${res.data.id}`);
  }

  return (
    <form className="action-block action-block--publish" onSubmit={publish}>
      <h3>{t("act.publish")}</h3>
      <p className="small">{t("act.publishIntro")}</p>
      {hasEarlier ? (
        <fieldset className="stage-fieldset">
          <legend>{t("act.kind")}</legend>
          <label className="inline-check">
            <input type="radio" name="pub-kind" value="update" checked={kind === "update"} onChange={() => setKind("update")} />
            {t("pubkind.update")}
          </label>
          <label className="inline-check">
            <input type="radio" name="pub-kind" value="correction" checked={kind === "correction"} onChange={() => setKind("correction")} />
            {t("pubkind.correction")}
          </label>
        </fieldset>
      ) : (
        <p className="small muted">{t("act.firstPublication")}</p>
      )}
      <div className="field">
        <label htmlFor="pub-note">
          {noteRequired ? t("act.correctionNotice") : t("act.publicationNote")}
          {noteRequired ? <span aria-hidden="true"> *</span> : null}
        </label>
        <textarea id="pub-note" rows={3} value={note} required={noteRequired} aria-required={noteRequired} onChange={(e) => setNote(e.target.value)} maxLength={4000} />
      </div>
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("wb.running") : t("act.publish")}
      </button>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}

function EditForm({ briefId, sections, token, onDone }: { briefId: string; sections: Section[]; token: string; onDone: Done }) {
  const { locale, t } = useI18n();
  const [bodies, setBodies] = useState<Record<string, string>>(() => Object.fromEntries(sections.map((s) => [s.key, s.body])));
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const changed = sections.filter((s) => bodies[s.key] !== s.body).map((s) => s.key);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!changed.length) return setOutcome({ ok: false, status: 422, message: t("act.noChange") });
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<VersionResult>(`/api/v1/briefs/${encodeURIComponent(briefId)}/sections`, {
      method: "PUT",
      token,
      body: { sections: Object.fromEntries(changed.map((k) => [k, bodies[k]])), note: note.trim() || null },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    onDone(
      `${t("act.saved")} v${res.data.version} · ${statusLabel(locale, res.data.state)} · ${t("m5.changed")}: ${res.data.changed_sections.join(", ") || t("common.none")}`,
      res.data.claim_check,
    );
  }

  return (
    <details id="act-edit" className="disclosure action-block">
      <summary>{t("act.edit")}</summary>
      <form onSubmit={save}>
        <p className="small">{t("act.editIntro")}</p>
        <p className="small muted">{t("m5.claimCheckExplain")}</p>
        {sections.map((s) => {
          const lost = claimMarkers(s.body).filter((m) => !claimMarkers(bodies[s.key]).includes(m));
          return (
            <div className="field" key={s.key}>
              <label htmlFor={`edit-${s.key}`}>
                {s.heading} <code className="small">{s.key}</code>
                {bodies[s.key] !== s.body ? <span className="tag">{t("m5.edited")}</span> : null}
              </label>
              <textarea
                id={`edit-${s.key}`}
                rows={Math.min(14, Math.max(4, s.body.split("\n").length + 1))}
                value={bodies[s.key]}
                onChange={(e) => setBodies((b) => ({ ...b, [s.key]: e.target.value }))}
                aria-describedby={lost.length ? `edit-${s.key}-lost` : undefined}
                spellCheck
              />
              {lost.length ? (
                <p id={`edit-${s.key}-lost`} className="small field-warning" role="status">
                  <span aria-hidden="true">! </span>
                  {t("act.markersRemoved")} {lost.map((m) => `[${m}]`).join(" ")}
                </p>
              ) : null}
            </div>
          );
        })}
        <div className="field">
          <label htmlFor="edit-note">{t("act.versionNote")}</label>
          <input id="edit-note" type="text" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
        </div>
        <div className="btn-row">
          <button className="btn" type="submit" disabled={busy}>
            {busy ? t("wb.running") : t("act.saveVersion")}
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            disabled={busy || !changed.length}
            onClick={() => setBodies(Object.fromEntries(sections.map((s) => [s.key, s.body])))}
          >
            {t("act.discard")}
          </button>
        </div>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function RedraftForm({ briefId, token, onDone }: { briefId: string; token: string; onDone: Done }) {
  const { locale, t } = useI18n();
  const [packId, setPackId] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<VersionResult>(`/api/v1/briefs/${encodeURIComponent(briefId)}/redraft`, {
      method: "POST",
      token,
      body: { pack_id: packId.trim(), note: note.trim() || null },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setPackId("");
    onDone(
      `${t("act.redrafted")} v${res.data.version} · ${statusLabel(locale, res.data.state)} · ${t("m5.changed")}: ${res.data.changed_sections.join(", ") || t("common.none")}`,
      res.data.claim_check,
    );
  }

  return (
    <details className="disclosure action-block">
      <summary>{t("act.redraft")}</summary>
      <form onSubmit={run}>
        <p className="small">{t("act.redraftIntro")}</p>
        <div className="filters filters--plain">
          <div className="field field--grow">
            <label htmlFor="rd-pack">{t("act.packId")}</label>
            <input id="rd-pack" type="text" required value={packId} onChange={(e) => setPackId(e.target.value)} spellCheck={false} autoComplete="off" />
          </div>
          <div className="field field--grow">
            <label htmlFor="rd-note">{t("act.versionNote")}</label>
            <input id="rd-note" type="text" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <button className="btn" type="submit" disabled={busy || !packId.trim()}>
            {busy ? t("wb.running") : t("act.redraft")}
          </button>
        </div>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function SupersedeForm({ briefId, token, onDone }: { briefId: string; token: string; onDone: Done }) {
  const { t } = useI18n();
  const [pubs, setPubs] = useState<Publication[] | null>(null);
  const [by, setBy] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  useEffect(() => {
    let live = true;
    apiGet<Publication[]>("/api/v1/publications").then((r) => {
      if (live) setPubs(r.ok ? r.data.filter((p) => p.brief_id !== briefId) : []);
    });
    return () => {
      live = false;
    };
  }, [briefId]);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<{ state: string; superseded_by_id: string }>(`/api/v1/briefs/${encodeURIComponent(briefId)}/supersede`, {
      method: "POST",
      token,
      body: { by_brief_id: by.trim(), note: note.trim() },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    onDone(`${t("act.superseded")} ${res.data.superseded_by_id}`);
  }

  return (
    <details className="disclosure action-block">
      <summary>{t("act.supersede")}</summary>
      <form onSubmit={run}>
        <p className="small">{t("act.supersedeIntro")}</p>
        <div className="field">
          <label htmlFor="sup-by">{t("act.supersedeBy")}</label>
          <select id="sup-by" required value={by} onChange={(e) => setBy(e.target.value)}>
            <option value="">{pubs === null ? t("state.loading") : pubs.length ? t("common.none") : t("act.supersedeNone")}</option>
            {(pubs ?? []).map((p) => (
              <option key={p.id} value={p.brief_id}>
                {p.brief_title ?? p.brief_id} · v{p.brief_version}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="sup-note">
            {t("act.supersedeNote")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id="sup-note" rows={2} required minLength={3} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <button className="btn" type="submit" disabled={busy || !by || note.trim().length < 3}>
          {busy ? t("wb.running") : t("act.supersede")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}
