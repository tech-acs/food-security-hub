import { PUBLIC_API_BASE } from "@/lib/api";
import type { Locale, Translator } from "@/lib/i18n";
import { fmtInt } from "@/lib/format";
import type { Publication } from "@/lib/types";
import { EDITIONS, EDITION_FORMATS, EXPORT_FORMATS } from "@/lib/roles";

/** Public download links for a fixed publication, each with its SHA-256 checksum and size. */
export function PublicationDownloads({
  pub,
  t,
  locale,
  compact = false,
}: {
  pub: Publication;
  t: Translator;
  locale: Locale;
  compact?: boolean;
}) {
  // The editions of a policy brief come first, then the full brief.
  const fmts: string[] = [...EDITIONS.flatMap((e) => EDITION_FORMATS.map((f) => `${e}-${f}`)), ...EXPORT_FORMATS].filter((f) => pub.formats[f]);
  const hasEditions = fmts.some((f) => f.includes("-"));
  const name = (f: string) => {
    if (!hasEditions) return f.toUpperCase();
    const [e, x] = f.includes("-") ? f.split("-") : ["L3", f];
    return `${t(`pb.ed.${e}` as "pb.ed.L1")} · ${x.toUpperCase()}`;
  };
  if (!fmts.length) return <span className="muted small">{t("lib.noFiles")}</span>;
  const href = (f: string) => `${PUBLIC_API_BASE}/api/v1/publications/${encodeURIComponent(pub.id)}/download/${f}`;
  if (compact) {
    return (
      <div>
        <ul className="download-list download-list--inline">
          {fmts.map((f) => (
            <li key={f}>
              <a href={href(f)} download>
                {name(f)}
                <span className="visually-hidden">
                  :
                  {t("lib.download")} {pub.brief_title ?? pub.brief_id} v{pub.brief_version}
                </span>
              </a>
            </li>
          ))}
        </ul>
        <details className="disclosure">
          <summary className="small">{t("lib.checksums")}</summary>
          <dl className="checksum-list">
            {fmts.map((f) => (
              <div key={f}>
                <dt>{name(f)}</dt>
                <dd>
                  <code>{pub.formats[f].sha256}</code>
                </dd>
              </div>
            ))}
          </dl>
        </details>
      </div>
    );
  }
  return (
    <ul className="download-list">
      {fmts.map((f) => (
        <li key={f}>
          <a href={href(f)} download>
            {t("lib.download")} {name(f)}
          </a>{" "}
          <span className="small muted">
            ({fmtInt(pub.formats[f].bytes, locale)} {t("lib.bytes")})
          </span>
          <div className="small">
            SHA-256: <code className="hash">{pub.formats[f].sha256}</code>
          </div>
        </li>
      ))}
    </ul>
  );
}
