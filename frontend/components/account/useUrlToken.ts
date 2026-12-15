"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";

/**
 * Read `?token=` once, then remove it from the address bar (and so from history, screenshots and the Referer of
 * any later link). The value is kept in state, so the form still has it after the URL changes.
 */
export function useUrlToken(): string | null {
  const search = useSearchParams();
  const [token] = useState(() => search.get("token"));
  useEffect(() => {
    if (!token) return;
    const url = new URL(window.location.href);
    if (url.searchParams.has("token")) {
      url.searchParams.delete("token");
      window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
    }
  }, [token]);
  return token;
}
