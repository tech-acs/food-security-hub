"use client";

import { useState } from "react";

/** Copies the current page address (which holds the whole overview state) to the clipboard. */
export function CopyLinkButton({ label, done }: { label: string; done: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <>
      <button
        type="button"
        className="btn btn--secondary"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(window.location.href);
            setCopied(true);
            setTimeout(() => setCopied(false), 2500);
          } catch {
            window.prompt(label, window.location.href);
          }
        }}
      >
        {label}
      </button>
      <span className="visually-hidden" role="status" aria-live="polite">
        {copied ? done : ""}
      </span>
    </>
  );
}
