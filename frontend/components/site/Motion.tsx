"use client";

import { useEffect, useRef, useState } from "react";

const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * A number that counts up once when it scrolls into view. `children` is the final value as the server formatted
 * it: that is what renders without JavaScript, under reduced motion, and what assistive technology reads.
 */
export function CountUp({ value, children }: { value: number; children: React.ReactNode }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [shown, setShown] = useState<number | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || reduced() || !("IntersectionObserver" in window) || value <= 0) return;
    let raf = 0;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        io.disconnect();
        const t0 = performance.now(), dur = 1100;
        const step = (now: number) => {
          const p = Math.min(1, (now - t0) / dur);
          setShown(p < 1 ? value * (1 - Math.pow(1 - p, 3)) : null);
          if (p < 1) raf = requestAnimationFrame(step);
        };
        setShown(0);
        raf = requestAnimationFrame(step);
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [value]);
  const lang = typeof document !== "undefined" ? document.documentElement.lang || "en" : "en";
  return (
    <span ref={ref} className="count-up">
      {shown === null ? (
        children
      ) : (
        <>
          <span aria-hidden="true">{new Intl.NumberFormat(lang).format(Math.round(shown))}</span>
          <span className="visually-hidden">{children}</span>
        </>
      )}
    </span>
  );
}

/**
 * Fades sections in as they scroll into view. Content is fully visible without JavaScript and under
 * prefers-reduced-motion: the hidden starting state is applied only after this component has run.
 */
export function RevealOnScroll({ selector = ".land-section, .cta-band" }: { selector?: string }) {
  useEffect(() => {
    if (reduced() || !("IntersectionObserver" in window)) return;
    const els = Array.from(document.querySelectorAll<HTMLElement>(selector)).filter((el) => {
      const r = el.getBoundingClientRect();
      return r.top > window.innerHeight; // only what is still below the fold
    });
    if (!els.length) return;
    for (const el of els) el.classList.add("reveal");
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("is-visible");
            io.unobserve(e.target);
          }
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.05 },
    );
    for (const el of els) io.observe(el);
    return () => io.disconnect();
  }, [selector]);
  return null;
}
