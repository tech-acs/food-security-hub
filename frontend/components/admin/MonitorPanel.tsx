"use client";

import { useState } from "react";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import { MonitorIssues } from "./MonitorIssues";
import { MonitorOverview } from "./MonitorOverview";
import { MonitorDeployments, MonitorEvents, MonitorHealth, MonitorReports } from "./MonitorViews";
import { OpsPanel } from "./OpsPanel";

const VIEWS = ["overview", "issues", "events", "health", "jobs", "deployments", "reports"] as const;
type View = (typeof VIEWS)[number];

/** System Monitor: is the platform healthy, and is its data current. Admin session only. */
export function MonitorPanel({ token }: { token: string }) {
  const { t } = useI18n();
  const [view, setView] = useState<View>("overview");
  return (
    <section aria-labelledby="mon-title" className="adm-section">
      <h2 id="mon-title">{t("con.mon.title")}</h2>
      <p className="muted">{t("con.mon.intro")}</p>
      <div className="seg adm-subtabs" role="group" aria-label={t("con.mon.views")}>
        {VIEWS.map((v) => (
          <button key={v} type="button" className="seg__btn" aria-pressed={view === v} onClick={() => setView(v)}>
            {t(`con.mon.v.${v}` as MessageKey)}
          </button>
        ))}
      </div>
      {view === "overview" ? <MonitorOverview token={token} /> : null}
      {view === "issues" ? <MonitorIssues token={token} /> : null}
      {view === "events" ? <MonitorEvents token={token} /> : null}
      {view === "health" ? <MonitorHealth token={token} /> : null}
      {view === "jobs" ? <OpsPanel token={token} /> : null}
      {view === "deployments" ? <MonitorDeployments token={token} /> : null}
      {view === "reports" ? <MonitorReports token={token} /> : null}
    </section>
  );
}
