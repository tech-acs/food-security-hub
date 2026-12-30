import Link from "next/link";
import type { Locale, Translator } from "@/lib/i18n";
import { fmtInt } from "@/lib/format";

/**
 * Previous/next pager for offset/limit list endpoints. These endpoints return no total, so "next" is offered when
 * the page came back full (more records may exist).
 */
export function OffsetPager({
  t,
  locale,
  offset,
  limit,
  count,
  hrefFor,
}: {
  t: Translator;
  locale: Locale;
  offset: number;
  limit: number;
  count: number;
  hrefFor: (offset: number) => string;
}) {
  if (offset === 0 && count < limit) return null;
  const hasNext = count >= limit;
  return (
    <nav className="pager" aria-label={t("common.page")}>
      <span role="status">
        {t("pager.records")} {fmtInt(count ? offset + 1 : 0, locale)}–{fmtInt(offset + count, locale)}
        {hasNext ? ` · ${t("pager.more")}` : ""}
      </span>
      <span className="pager__links">
        {offset > 0 ? (
          <Link className="btn btn--secondary" href={hrefFor(Math.max(0, offset - limit))} rel="prev" scroll={false}>
            <span className="dir-arrow" aria-hidden="true">←</span> {t("common.previous")}
          </Link>
        ) : (
          <span className="pager__disabled" aria-disabled="true">
            <span className="dir-arrow" aria-hidden="true">←</span> {t("common.previous")}
          </span>
        )}
        {hasNext ? (
          <Link className="btn btn--secondary" href={hrefFor(offset + limit)} rel="next" scroll={false}>
            {t("common.next")} <span className="dir-arrow" aria-hidden="true">→</span>
          </Link>
        ) : (
          <span className="pager__disabled" aria-disabled="true">
            {t("common.next")} <span className="dir-arrow" aria-hidden="true">→</span>
          </span>
        )}
      </span>
    </nav>
  );
}
