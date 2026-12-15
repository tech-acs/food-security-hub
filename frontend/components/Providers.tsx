"use client";

import { createContext, useContext, useMemo, useSyncExternalStore } from "react";
import { getTranslator, type Locale, type Translator } from "@/lib/i18n";
import { apiRequest } from "@/lib/api";
import { getAuthServerSnapshot, getAuthSnapshot, setAuth, subscribeAuth, type AuthState } from "@/lib/auth-store";

const LocaleCtx = createContext<{ locale: Locale; t: Translator }>({ locale: "en", t: getTranslator("en") });

export function AppProviders({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  const value = useMemo(() => ({ locale, t: getTranslator(locale) }), [locale]);
  return <LocaleCtx.Provider value={value}>{children}</LocaleCtx.Provider>;
}

export function useI18n() {
  return useContext(LocaleCtx);
}

export function useAuth(): { auth: AuthState | null; signIn: (a: AuthState) => void; signOut: () => void } {
  const auth = useSyncExternalStore(subscribeAuth, getAuthSnapshot, getAuthServerSnapshot);
  return {
    auth,
    signIn: (a) => setAuth(a),
    signOut: () => {
      // Revoke the token itself on the server (this browser only), not just forget it here: a copied token would
      // otherwise stay valid until it expires. Fire and forget; the local sign-out never waits for the network.
      if (auth?.token) void apiRequest("/api/v1/auth/logout", { method: "POST", token: auth.token });
      setAuth(null);
    },
  };
}
