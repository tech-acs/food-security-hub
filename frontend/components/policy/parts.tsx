import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import type { PolicyDecision, Recommendation } from "@/lib/policy-brief";
import type { Brief, BriefClaim } from "@/lib/types";
import { BriefBody } from "../briefs/BriefBody";

type Common = { claims: Map<string, BriefClaim>; t: Translator; locale: Locale; linkClaims?: boolean };

export function DecisionBody({ d, claims, t, locale, linkClaims }: Common & { d: PolicyDecision }) {
  const rows: [MessageKey, string][] = [
    ["pb.parts.for", d.owner],
    ["pb.parts.purpose", d.purpose],
    ["pb.parts.why", d.why_now],
    ["pb.parts.stakes", d.stakes],
  ];
  return (
    <>
      <p>
        <strong>{d.question}</strong>
      </p>
      <dl className="pb-dl">
        {rows
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <div key={k}>
              <dt>{t(k)}</dt>
              <dd>
                <BriefBody text={v} claims={claims} locale={locale} linkClaims={linkClaims} />
              </dd>
            </div>
          ))}
      </dl>
    </>
  );
}

export function RecommendationList({ recs, claims, t, locale, linkClaims }: Common & { recs: Recommendation[] }) {
  if (!recs.length) return <p className="muted">{t("pb.parts.none")}</p>;
  return (
    <ol className="pb-recs">
      {recs.map((r) => (
        <li key={r.id}>
          <p>
            <strong>
              {r.id} · {r.actor}
            </strong>{" "}
            <span className="tag">{t(`pb.h.${r.horizon}` as MessageKey)}</span> {r.ai_assisted ? <span className="tag tag--experimental">{t("pb.j.ai")}</span> : null}
          </p>
          <BriefBody text={r.action} claims={claims} locale={locale} linkClaims={linkClaims} />
          <div className="small">
            <strong>{t("pb.parts.effect")}</strong> <BriefBody text={r.expected_effect} claims={claims} locale={locale} linkClaims={linkClaims} />
            {r.evidence.length ? (
              <>
                <strong>{t("pb.parts.evidence")}</strong> <BriefBody text={r.evidence.map((i) => `[${i}]`).join(" ")} claims={claims} locale={locale} linkClaims={linkClaims} />
              </>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Shown on a cleared brief that fails checks added after its clearance. */
export function OlderChecks({ b, t }: { b: Brief; t: Translator }) {
  if (!b.checks_since_clearance?.length) return null;
  return (
    <div className="callout callout--warning" role="note">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("pb.older.title")}</p>
        <ul>
          {b.checks_since_clearance.map((c) => (
            <li key={c.id}>{t(`pb.k.${c.id}` as MessageKey)}</li>
          ))}
        </ul>
        <p className="small">{t("pb.older.body")}</p>
      </div>
    </div>
  );
}
