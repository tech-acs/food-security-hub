import type { Locale, Translator } from "@/lib/i18n";
import { statusLabel } from "@/lib/i18n";
import { fmtDateTime } from "@/lib/format";
import type { HistoryEntry } from "@/lib/types";

const SKIP = new Set(["at", "by", "event"]);

function detailText(e: HistoryEntry, locale: Locale): string {
  return Object.entries(e)
    .filter(([k, v]) => !SKIP.has(k) && v !== null && v !== undefined && v !== "")
    .map(([k, v]) => {
      if (k === "from" || k === "to") return `${k}: ${statusLabel(locale, String(v))}`;
      return `${k.replace(/_/g, " ")}: ${typeof v === "string" ? v : JSON.stringify(v)}`;
    })
    .join(" · ");
}

/** Append-only history (oldest first) rendered as an ordered timeline. `by` is the actor's user id. */
export function HistoryTimeline({ entries, t, locale, label }: { entries: HistoryEntry[]; t: Translator; locale: Locale; label?: string }) {
  if (!entries.length) return <p className="small muted">{t("m5.historyNone")}</p>;
  return (
    <ol className="timeline" aria-label={label ?? t("m5.history")}>
      {entries.map((e, i) => (
        <li key={i}>
          <span className="timeline__when">{fmtDateTime(e.at, locale)}</span>{" "}
          <strong>{statusLabel(locale, e.event)}</strong>
          <span className="small muted">
            {" "}
            · {t("m5.by")} {/^[0-9a-f]{32}$/.test(e.by) ? <code title={e.by}>{e.by.slice(0, 8)}</code> : <span>{e.by}</span>}
          </span>
          {detailText(e, locale) ? <div className="small">{detailText(e, locale)}</div> : null}
        </li>
      ))}
    </ol>
  );
}
