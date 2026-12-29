// Role ranks mirror the API (app/models/common.py ROLE_RANK). The API enforces every rule; the UI uses these
// ranks only to decide which controls to offer.
export const ROLE_RANK: Record<string, number> = { viewer: 0, analyst: 1, reviewer: 2, publisher: 3, admin: 4 };

export type Role = "viewer" | "analyst" | "reviewer" | "publisher" | "admin";

export function roleAtLeast(role: string | null | undefined, min: Role): boolean {
  if (!role) return false;
  return (ROLE_RANK[role] ?? -1) >= ROLE_RANK[min];
}

/** Review stages in their fixed server order. */
export const REVIEW_STAGES = ["technical", "statistical", "policy"] as const;
/** Brief section keys in their fixed server order. */
export const SECTION_KEYS = ["decision", "summary", "findings", "changes", "implications", "recommendations", "gaps", "assumptions", "methods", "sources"] as const;
/** Export / publication formats served by the API. */
export const EXPORT_FORMATS = ["html", "pdf", "docx", "json", "csv"] as const;
/** The shorter editions of a policy brief, stored as e.g. "L1-pdf". The full technical brief uses EXPORT_FORMATS. */
export const EDITIONS = ["L1", "L2", "L4"] as const;
export const EDITION_FORMATS = ["pdf", "docx", "html"] as const;
