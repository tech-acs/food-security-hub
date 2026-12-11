"use client";

import { useEffect, useState } from "react";
import { apiGet, apiRequest } from "@/lib/api";
import type { ReviewAssignment, Reviewer } from "@/lib/types";
import { useI18n } from "../Providers";
import { OutcomeBox, type Outcome } from "../m5common";

/** Active users who can be assigned a review stage; null while loading or when the list is not available. */
export function useReviewers(token: string | null | undefined, enabled = true): Reviewer[] | null {
  const [rows, setRows] = useState<{ token: string; list: Reviewer[] } | null>(null);
  useEffect(() => {
    if (!token || !enabled) return;
    let cancelled = false;
    apiGet<Reviewer[]>("/api/v1/reviewers", undefined, token).then((res) => {
      if (!cancelled && res.ok) setRows({ token, list: res.data });
    });
    return () => {
      cancelled = true;
    };
  }, [token, enabled]);
  return rows && rows.token === token ? rows.list : null;
}

/** Reviewer picker; "" means nobody. Authors are left in the list: the server explains why it refuses them. */
export function ReviewerSelect({
  id,
  value,
  reviewers,
  selfId,
  onChange,
  disabled,
  label,
}: {
  id: string;
  value: string;
  reviewers: Reviewer[];
  selfId?: string;
  onChange: (v: string) => void;
  disabled?: boolean;
  label: string;
}) {
  const { t } = useI18n();
  // Keep a current assignee selectable even when they no longer qualify (deactivated or demoted).
  return (
    <div className="field field--inline">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
        <option value="">{t("rv.nobody")}</option>
        {value && !reviewers.some((r) => r.id === value) ? <option value={value}>{value}</option> : null}
        {reviewers.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
            {r.id === selfId ? ` (${t("rv.you")})` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Assignment control for one stage of a brief (review detail). */
export function StageAssignment({
  briefId,
  stage,
  current,
  reviewers,
  selfId,
  canAssign,
  token,
  onChanged,
}: {
  briefId: string;
  stage: string;
  current: ReviewAssignment | undefined;
  reviewers: Reviewer[] | null;
  selfId: string;
  canAssign: boolean;
  token: string;
  onChanged: (o: Outcome) => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const who = current ? (current.reviewer_id === selfId ? `${current.reviewer_name ?? current.reviewer_id} (${t("rv.you")})` : current.reviewer_name ?? current.reviewer_id) : null;

  if (!canAssign || !reviewers) {
    return (
      <p className="small">
        {t("rv.assignee")}: {who ? <strong>{who}</strong> : <span className="muted">{t("rv.nobody")}</span>}
      </p>
    );
  }

  async function change(v: string) {
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<{ assignments: ReviewAssignment[] }>(
      `/api/v1/briefs/${encodeURIComponent(briefId)}/assignments/${encodeURIComponent(stage)}`,
      { method: "PUT", token, body: { reviewer_id: v || null } },
    );
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    const name = reviewers?.find((r) => r.id === v)?.name;
    onChanged({ ok: true, message: v ? `${t("rv.assignSaved")}: ${t(`stage.${stage}` as "stage.technical")} · ${name ?? v}` : `${t("rv.assignCleared")}: ${t(`stage.${stage}` as "stage.technical")}` });
  }

  return (
    <div className="stage-assign">
      <ReviewerSelect
        id={`as-${stage}`}
        label={t("rv.assignee")}
        value={current?.reviewer_id ?? ""}
        reviewers={reviewers}
        selfId={selfId}
        onChange={change}
        disabled={busy}
      />
      <OutcomeBox outcome={outcome} />
    </div>
  );
}
