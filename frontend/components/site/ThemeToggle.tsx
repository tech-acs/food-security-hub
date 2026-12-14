"use client";

import { useSyncExternalStore } from "react";
import { THEME_KEY } from "@/lib/theme";
import { useI18n } from "@/components/Providers";

type Theme = "system" | "light" | "dark";
const NEXT: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
const GLYPH: Record<Theme, string> = { system: "◐", light: "☀", dark: "☾" };

function read(): Theme {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

const listeners = new Set<() => void>();
function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

/** Cycles System → Light → Dark. The choice is a per-browser convenience kept in localStorage. */
export function ThemeToggle() {
  const { t } = useI18n();
  const theme = useSyncExternalStore(subscribe, read, () => "system" as Theme);
  const apply = (next: Theme) => {
    try {
      if (next === "system") localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, next);
    } catch {
      /* storage blocked: the choice lasts for this page only */
    }
    if (next === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", next);
    listeners.forEach((cb) => cb());
  };
  const name = t(`theme.${theme}`);
  return (
    <button type="button" className="header-btn theme-toggle" onClick={() => apply(NEXT[theme])} aria-label={`${t("theme.label")}: ${name}`} title={`${t("theme.label")}: ${name}`}>
      <span aria-hidden="true">{GLYPH[theme]}</span>
      <span className="header-btn__long" aria-hidden="true">
        {" "}
        {name}
      </span>
    </button>
  );
}
