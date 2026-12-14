"use client";

import { useSyncExternalStore } from "react";

/** Countries pinned for side-by-side comparison on the landing page (shared by the map and the table). */
export const MAX_PINNED = 4;
let pinned: string[] = [];
const listeners = new Set<() => void>();

function emit() {
  for (const l of listeners) l();
}

export function togglePinned(iso3: string): boolean {
  if (pinned.includes(iso3)) {
    pinned = pinned.filter((x) => x !== iso3);
  } else {
    if (pinned.length >= MAX_PINNED) return false;
    pinned = [...pinned, iso3];
  }
  emit();
  return true;
}

export function clearPinned() {
  pinned = [];
  emit();
}

const EMPTY: string[] = [];

export function usePinned(): string[] {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => pinned,
    () => EMPTY,
  );
}
