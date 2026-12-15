"use client";

import "./admin.css";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useRef } from "react";
import type { MessageKey } from "@/lib/i18n";
import { ROLE_RANK } from "@/lib/roles";
import { AccountPanel } from "../account/AccountPanel";
import { useAuth, useI18n } from "../Providers";
import { ApiKeysPanel } from "./ApiKeysPanel";
import { MonitorPanel } from "./MonitorPanel";
import { PipelinePanel } from "./PipelinePanel";
import { RequestsPanel } from "./RequestsPanel";
import { UsersTab } from "./UsersTab";

type TabId = "account" | "pipeline" | "requests" | "users" | "keys" | "monitor";
type TabDef = { id: TabId; label: MessageKey; min: number };

// `min` is the role rank needed to see the tab. Admin tabs are never shown, disabled, to anyone else; the API's 403
// is the real control and each admin panel shows it if it comes back.
const TABS: TabDef[] = [
  { id: "account", label: "con.tab.account", min: 0 },
  { id: "pipeline", label: "con.tab.pipeline", min: ROLE_RANK.analyst },
  { id: "requests", label: "con.tab.requests", min: ROLE_RANK.admin },
  { id: "users", label: "con.tab.users", min: ROLE_RANK.admin },
  { id: "keys", label: "con.tab.keys", min: ROLE_RANK.admin },
  { id: "monitor", label: "con.tab.monitor", min: ROLE_RANK.admin },
];

/** Account for everyone signed in, the data pipeline for analysts, and requests, users, API keys and the
 *  System Monitor for administrators. */
export function AdminConsole() {
  const { t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  if (!auth) {
    return (
      <div className="callout callout--warning" role="status">
        <span className="callout__icon" aria-hidden="true">
          !
        </span>
        <div>
          <p className="callout__title">{t("auth.required")}</p>
          <p>{t("auth.requiredBody")}</p>
          <p>
            <Link className="btn" href="/signin?next=/admin">
              {t("auth.signIn")}
            </Link>
          </p>
        </div>
      </div>
    );
  }

  const rank = ROLE_RANK[auth.user.role] ?? 0;
  const tabs = TABS.filter((x) => rank >= x.min);
  const asked = search.get("tab");
  const active: TabId = tabs.find((x) => x.id === asked)?.id ?? (tabs.length > 1 ? tabs[1].id : "account");

  function go(id: TabId, focus = false) {
    const sp = new URLSearchParams(search.toString());
    sp.set("tab", id);
    router.replace(`${pathname}?${sp.toString()}`, { scroll: false });
    if (focus) tabRefs.current[id]?.focus();
  }

  function onKey(e: React.KeyboardEvent, i: number) {
    let j = -1;
    if (e.key === "ArrowRight") j = (i + 1) % tabs.length;
    else if (e.key === "ArrowLeft") j = (i - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = tabs.length - 1;
    if (j < 0) return;
    e.preventDefault();
    go(tabs[j].id, true);
  }

  const token = auth.token;
  return (
    <div className="adm">
      <div className="adm-tabs" role="tablist" aria-label={t("con.tabsLabel")}>
        {tabs.map((x, i) => (
          <button
            key={x.id}
            ref={(el) => {
              tabRefs.current[x.id] = el;
            }}
            type="button"
            role="tab"
            id={`adm-tab-${x.id}`}
            aria-selected={active === x.id}
            aria-controls={`adm-panel-${x.id}`}
            tabIndex={active === x.id ? 0 : -1}
            className="adm-tabs__tab"
            onClick={() => go(x.id)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {t(x.label)}
          </button>
        ))}
      </div>
      <div className="adm-panel" role="tabpanel" id={`adm-panel-${active}`} aria-labelledby={`adm-tab-${active}`} tabIndex={0}>
        {active === "account" ? <AccountPanel /> : null}
        {active === "pipeline" ? <PipelinePanel token={token} /> : null}
        {active === "requests" ? <RequestsPanel token={token} /> : null}
        {active === "users" ? <UsersTab token={token} selfId={auth.user.id} /> : null}
        {active === "keys" ? <ApiKeysPanel token={token} /> : null}
        {active === "monitor" ? <MonitorPanel token={token} /> : null}
      </div>
    </div>
  );
}
