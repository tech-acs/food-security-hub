// Response shapes of the administration endpoints (backend: app/api/users.py, admin.py, data_requests.py, system.py).
import type { UserRow } from "@/lib/types";

export type AccountStatus = "pending" | "active" | "disabled";

export interface AdminUser extends UserRow {
  status: AccountStatus;
  organization: string | null;
  country: string | null;
  email_verified: boolean;
  approved_at: string | null;
}

export interface AuditRow {
  id: string;
  at: string;
  action: string;
  actor_id: string | null;
  actor: string;
  actor_role: string | null;
  entity_type: string;
  entity_id: string | null;
  target: string | null;
  detail: Record<string, unknown>;
}

export interface Invitation {
  id: string;
  email: string;
  role: string;
  state: "registered" | "expired" | "awaiting";
  created_at: string;
  last_sent_at: string | null;
  send_count: number;
  expires_at: string;
  registered_at: string | null;
  invited_by: string | null;
}

export interface InviteResult {
  invited: { email: string; link: string }[];
  skipped_registered: string[];
  mail_configured: boolean;
  warning: string;
}

export interface Bar {
  key: string | null;
  count: number;
}

export interface UserAnalytics {
  as_of: string;
  tiles: Record<"registered" | "active_status" | "pending" | "pending_confirmed" | "disabled" | "admins" | "signed_in_30d", number>;
  registrations_by_month: { month: string; count: number }[];
  sign_in_recency: Bar[];
  profile_completeness: { field: string; stated: number; share: number }[];
  countries: Bar[];
  gender: Bar[];
  roles: Bar[];
  organizations: Bar[];
}

export interface ApiKeyRow {
  id: string;
  prefix: string;
  label: string;
  organization: string | null;
  contact_email: string | null;
  rate_limit_per_hour: number | null;
  effective_rate_limit_per_hour: number;
  notes: string | null;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

export type RequestStatus = "new" | "in_review" | "awaiting_clarification" | "in_progress" | "closed";
export const REQUEST_STATUSES: RequestStatus[] = ["new", "in_review", "awaiting_clarification", "in_progress", "closed"];
export const RESOLUTIONS = ["fulfilled", "already_available", "unavailable", "out_of_scope", "withdrawn", "duplicate", "spam"] as const;
export const PRIORITIES = ["low", "normal", "high", "urgent"] as const;

export interface RequestRow {
  id: string;
  reference: string;
  created_at: string;
  name: string;
  email: string;
  organization: string | null;
  topic: string | null;
  indicator_ids: string[];
  country_codes: string[];
  status: RequestStatus;
  resolution: string | null;
  priority: string;
  assigned_to: string | null;
  target_date: string | null;
  needed_by: string | null;
  overdue: boolean;
  contact_ok: boolean;
}

export interface RequestList {
  requests: RequestRow[];
  counts: Record<RequestStatus | "all" | "overdue", number>;
  mail_configured: boolean;
}

export interface FulfilFile {
  name: string;
  bytes: number;
  rows: number;
  indicator_id: string;
  indicator_name: string;
  countries: string[];
  period: string;
}

export interface FulfilRun {
  id: string;
  run_key: string;
  state: "running" | "succeeded" | "failed" | "interrupted";
  owner: string;
  requested_by: string | null;
  started_at: string;
  finished_at: string | null;
  error: string | null;
  params: { indicator_ids: string[]; country_codes: string[]; start: string | null; end: string | null };
  files: FulfilFile[];
  withheld: { indicator_id: string; dataset_id: string; redistribution: string; rows: number }[];
  sendable: boolean;
}

export interface RequestDetail extends RequestRow {
  role_title: string | null;
  country: string | null;
  language: string;
  indicator_names: string[];
  spatial_scope: string | null;
  time_period: string | null;
  period_start: string | null;
  period_end: string | null;
  format_preferred: string | null;
  description: string;
  seen_on_platform: string | null;
  seen_link: string | null;
  reason: string | null;
  admin_note: string | null;
  message_to_requester: string | null;
  closed_at: string | null;
  already_available: { indicator_id: string; countries_with_data: number; first_period: string | null; last_period: string | null }[];
  events: { at: string; actor: string; type: string; old: string | null; new: string | null; note: string | null }[];
  fulfilment: FulfilRun | null;
  mail_configured: boolean;
}

export interface SendPreview {
  to: string[];
  cc: string[];
  subject: string;
  body: string;
  attachments: { name: string; bytes: number }[];
}

export type Health = "healthy" | "degraded" | "down" | "unknown";

export interface SystemEvent {
  id: string;
  at: string;
  source: string;
  level: "info" | "warning" | "error" | "critical";
  message: string;
  route: string | null;
  status_code: number | null;
  request_id: string | null;
  exception_type: string | null;
  release_sha: string | null;
  frontend_sha: string | null;
  issue_id: string | null;
  stack?: string | null;
}

export interface Check {
  name: string;
  status: Health;
  detail: string;
}

export interface SystemSummary {
  overall: Health;
  technical: Health;
  data_freshness: Health;
  checks: Check[];
  kpis: Record<string, number>;
  release: {
    backend_sha: string | null;
    frontend_sha: string | null;
    version: string;
    environment: string;
    commit_url_base: string | null;
    last_deployment: { sha: string; booted_at: string } | null;
  };
  recent_events: SystemEvent[];
}

export interface FreshnessRow {
  dataset_id: string;
  name: string;
  expected_cadence_days: number | null;
  last_success_at: string | null;
  days_since_success: number | null;
  latest_period_end: string | null;
  data_age_days: number | null;
  freshness: "fresh" | "lagging" | "stale" | "unknown";
  reason: string | null;
}

export interface SystemIssue {
  id: string;
  title: string;
  source: string;
  route: string | null;
  exception_type: string | null;
  severity: "low" | "medium" | "critical";
  status: "open" | "investigating" | "resolved" | "ignored" | "regression";
  first_seen: string;
  last_seen: string;
  count: number;
  assignee: string | null;
  resolution_note: string | null;
  resolved_at: string | null;
}

export interface UserReport {
  id: string;
  created_at: string;
  kind: "defect" | "feedback";
  category: string | null;
  message: string;
  page: string | null;
  email: string | null;
  status: "new" | "reviewing" | "resolved";
  issue_id: string | null;
  request_id: string | null;
}

export interface IssueDetail extends SystemIssue {
  events: SystemEvent[];
  latest_stack: string | null;
  reports: UserReport[];
}

export interface Deployments {
  commit_url_base: string | null;
  running_sha: string | null;
  deployments: { sha: string; environment: string; version: string | null; booted_at: string }[];
}
