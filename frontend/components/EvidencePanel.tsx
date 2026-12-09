import type { Translator } from "@/lib/i18n";

/**
 * Concise evidence panel shown beside every metric or chart:
 * unit, reference period, source, method and status.
 */
export function EvidencePanel({
  t,
  title,
  unit,
  period,
  source,
  method,
  status,
  extra,
}: {
  t: Translator;
  title?: string;
  unit: React.ReactNode;
  period: React.ReactNode;
  source: React.ReactNode;
  method: React.ReactNode;
  status: React.ReactNode;
  extra?: React.ReactNode;
}) {
  return (
    <aside className="evidence-panel" aria-label={title ?? t("evidence.panel")}>
      <p className="evidence-panel__title">
        <span aria-hidden="true">ⓘ </span>
        {title ?? t("evidence.panel")}
      </p>
      <dl className="evidence-panel__list">
        <div>
          <dt>{t("common.unit")}</dt>
          <dd>{unit}</dd>
        </div>
        <div>
          <dt>{t("common.referencePeriod")}</dt>
          <dd>{period}</dd>
        </div>
        <div>
          <dt>{t("common.source")}</dt>
          <dd>{source}</dd>
        </div>
        <div>
          <dt>{t("common.method")}</dt>
          <dd>{method}</dd>
        </div>
        <div>
          <dt>{t("common.status")}</dt>
          <dd className="chip-row">{status}</dd>
        </div>
      </dl>
      {extra}
    </aside>
  );
}
