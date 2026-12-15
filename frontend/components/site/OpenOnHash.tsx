"use client";

import { useEffect } from "react";

/**
 * Opens the <details> named in the address, on load and whenever the hash changes, with every <details> around it.
 * The target may be a <details> itself (#faq-ai) or a section holding one directly (#faq), so a question inside
 * the closed FAQ block still opens and scrolls into view.
 */
export function OpenOnHash() {
  useEffect(() => {
    const open = () => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      const el = id ? document.getElementById(id) : null;
      if (!el) return;
      const target = el instanceof HTMLDetailsElement ? el : el.querySelector<HTMLDetailsElement>(":scope > details");
      let wasHidden = false;
      for (let d: HTMLDetailsElement | null = target; d; d = d.parentElement?.closest("details") ?? null) {
        if (!d.open && d !== target) wasHidden = true;
        d.open = true;
      }
      if (wasHidden) el.scrollIntoView();
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, []);
  return null;
}
