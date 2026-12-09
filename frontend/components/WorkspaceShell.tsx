import Link from "next/link";
import type { Translator } from "@/lib/i18n";

/** Honest placeholder for a workspace that has not been built yet. */
export function WorkspaceShell({
  t,
  moduleId,
  title,
  body,
  children,
}: {
  t: Translator;
  moduleId: string;
  title: string;
  body: string;
  children?: React.ReactNode;
}) {
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href={`/modules/${moduleId}`}>{moduleId}</Link> · {t("common.milestone5")}
        </p>
        <h1>{title}</h1>
      </div>
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <div>
          <p className="callout__title">{t("common.milestone5")}</p>
          <p>{body}</p>
          <p className="muted">{t("shell.notYet")}</p>
        </div>
      </div>
      {children}
    </>
  );
}
