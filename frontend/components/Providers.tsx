"use client";

import { createContext, useContext, useMemo, useSyncExternalStore } from "react";
import { getTranslator, type Locale, type Translator } from "@/lib/i18n";
import { endSession, getAuthServerSnapshot, getAuthSnapshot, setAuth, startSession, subscribeAuth, type AuthState } from "@/lib/auth-store";
import type { AuthUser } from "@/lib/types";

const LocaleCtx = createContext<{ locale: Locale; t: Translator }>({ locale: "en", t: getTranslator("en") });

export function AppProviders({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  const value = useMemo(() => ({ locale, t: getTranslator(locale) }), [locale]);
  return <LocaleCtx.Provider value={value}>{children}</LocaleCtx.Provider>;
}

export function useI18n() {
  return useContext(LocaleCtx);
}

interface Auth {
  auth: AuthState | null;
  /** Start a session with a token the API just issued; false when the website could not keep it. */
  signIn: (token: string, user: AuthUser) => Promise<boolean>;
  /** Show a changed profile (the session stays the same). */
  updateUser: (user: AuthUser) => void;
  /** Revoke the session on the server and forget it; false when that failed and the user is still signed in. */
  signOut: () => Promise<boolean>;
}

export function useAuth(): Auth {
  const auth = useSyncExternalStore(subscribeAuth, getAuthSnapshot, getAuthServerSnapshot);
  return {
    auth,
    signIn: startSession,
    updateUser: (user) => {
      if (auth) setAuth({ token: auth.token, user });
    },
    signOut: endSession,
  };
}
