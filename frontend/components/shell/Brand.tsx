import Image from "next/image";
import Link from "next/link";

/**
 * ECA logo and platform name. Always links to the landing page. The logo sits on a white tile so the official
 * UN blue reads on the dark bars; the link is named by the visible title, so the image itself is decorative.
 */
export function Brand({ title, tagline, compact = false }: { title: string; tagline?: string; compact?: boolean }) {
  return (
    <Link href="/" className={compact ? "brand brand--compact" : "brand"}>
      <span className="brand__logo">
        <Image src="/eca-logo.png" alt="" width={335} height={120} priority />
      </span>
      <span className="brand__text">
        <span className="brand__title">{title}</span>
        {tagline ? <span className="brand__tagline">{tagline}</span> : null}
      </span>
    </Link>
  );
}
