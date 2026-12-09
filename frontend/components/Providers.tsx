"use client";

import { createContext, useContext, useMemo, useSyncExternalStore } from "react";
import { getTranslator, type Locale, type Translator } from "@/lib/i18n";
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
  return { auth, signIn: (a) => setAuth(a), signOut: () => setAuth(null) };
}
