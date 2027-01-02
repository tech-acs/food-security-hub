import type { PolicyDecision, Recommendation } from "./policy-brief";
// Response shapes of the FSH API (v1), derived from docs/openapi.json and live responses.
// The OpenAPI contract does not declare response schemas, so these mirror observed payloads.

import type { AnaemiaCheck, FiesBySex, PeopleNumber, FewsSummary, M1Findings, M1Pt } from "./m1";
export type Availability = "available" | "missing" | "restricted" | "not_applicable";
/** projection: the newest period is a projection still running or to come. future_dated: another reference period ends
 * after today, so its basis is unconfirmed (never shown as current). */
export type Freshness = "current" | "stale" | "expired" | "unknown" | "projection" | "future_dated";
/** Why a country has no available value for an indicator (see the availability-matrix definitions). */
export type MissingCategory = "no_value_returned" | "failed_retrieval" | "not_acquired" | "blocked" | "no_source";
/** Family-level acquisition summary, derived from named components. */
export type ConnectionStatus = "connected" | "partial" | "sample-verified" | "blocked" | "planned";
export type ProductStage = "not_implemented" | "method_implemented" | "inputs_available" | "eligible_result" | "published";
export type Validation = "reviewed" | "provisional" | "not_assessed";
export type AdapterStatus = "planned" | "sample-verified" | "operational" | "blocked";
export type EvidenceType =
  | "observation"
  | "official_statistic"
  | "survey_estimate"
  | "analytical_assessment"
  | "consensus_classification"
  | "reanalysis"
  | "modelled_estimate"
  | "forecast"
  | "projection"
  | "scenario";

export const EVIDENCE_TYPES: EvidenceType[] = [
  "observation",
  "official_statistic",
  "survey_estimate",
  "analytical_assessment",
  "consensus_classification",
  "reanalysis",
  "modelled_estimate",
  "forecast",
  "projection",
  "scenario",
];

export interface Health {
  status: string;
  version: string;
  env: string;
  demo_mode: boolean;
  ai_enabled: boolean;
  database_ms: number;
  operational_datasets: number;
  failed_runs_total: number;
}

export interface ModuleSummary {
  id: string;
  name: string;
  kind: string;
  question: string;
  pilot: string;
  indicators: string[];
  products: string[];
  coverage?: {
    indicators_with_data: number;
    indicators_total: number;
    countries_with_any: number;
    latest_period_end: string | null;
    /** Kind of evidence of the latest period when it runs past today. */
    latest_period_type?: string | null;
  };
  product_stages?: Record<string, ProductStage>;
  /** Products whose input has alternatives: countries per alternative used, e.g. {household_resource: 0, wage_rate: 5}. */
  product_input_basis?: Record<string, Record<string, number>>;
}

export interface ModuleIndicator {
  id: string;
  name: string;
  definition: string;
  unit: string;
  countries_with_data: number;
  countries_total?: number;
  first_period?: string | null;
  last_period?: string | null;
}

export interface ProductReadiness {
  id: string;
  module_id: string;
  version: string;
  method_implemented: boolean;
  input_indicators: string[];
  input_status: string | null;
  inputs_missing_everywhere: string[];
  countries_with_inputs: string[];
  /** Inputs that can be met by any one of several indicators, in order of preference. */
  input_alternatives?: string[][];
  /** For those inputs, the indicator each country would use. */
  input_basis_by_country?: Record<string, string> | null;
  eligible_results: number;
  published_briefs: number;
  workflow: string | null;
  stage: ProductStage;
  /** How the result was evaluated: M1 products on request for every member State; others from persisted runs. */
  evaluation?: ProductEvaluation | null;
}

export interface ProductEvaluation {
  mode: "on_request" | "persisted";
  last_calculated: string | null;
  eligible: number;
  ineligible: number;
  countries_evaluated?: number;
  eligible_countries?: string[];
  ineligible_countries?: { iso3: string; failed_checks: { check: string; passed: boolean; detail: string }[]; gaps: { requirement: string; status: string }[] }[];
  /** Checks that failed, by name, with the number of countries (or runs) where they failed. */
  failed_checks: Record<string, number>;
  method_version?: string;
  method_versions?: string[];
  validity_policy?: string;
  input_versions?: { dataset_id: string; releases: number; latest_retrieved_at: string | null }[];
  runs_by_status?: Record<string, number>;
  review_status?: string;
  publication_status?: string;
}

export interface ModuleProduct {
  id: string;
  question: string;
  method: string;
  units: string;
  version: string;
  implemented: boolean;
  failure_behaviour: string;
  readiness?: ProductReadiness | null;
}

export interface ModuleDataset {
  id: string;
  name: string;
  family_id: string;
  adapter_status: AdapterStatus;
}

export interface ModuleDetail {
  id: string;
  name: string;
  kind: string;
  question: string;
  analysis: string;
  products_text: string;
  minimum: string;
  cadence: string;
  pilot: string;
  indicators: ModuleIndicator[];
  products: ModuleProduct[];
  datasets: ModuleDataset[];
  coverage_definition?: string;
}

export interface CountrySummary {
  iso3: string;
  iso2: string;
  name_en: string;
  name_fr: string;
  eca_subregion: string;
  is_island: boolean;
  recs: string[];
  indicators_available: number;
  indicators_total: number;
  indicators_current?: number;
  indicators_stale?: number;
  indicators_unconfirmed?: number;
  modules_without_data?: string[];
  latest_period_end: string | null;
}

export interface Period {
  start: string;
  end: string;
}

export interface ProfileIndicator {
  indicator_id: string;
  indicator_name: string;
  module_id: string;
  availability: Availability;
  observations: number;
  reference_period: Period | null;
  freshness: Freshness;
  missing_reason?: string | null;
  missing_category?: MissingCategory;
  quality_flags?: string[];
  markets?: number;
  commodities?: number;
  datasets: string[];
}

export interface CountryProfile {
  country: {
    iso3: string;
    name_en: string;
    name_fr: string;
    eca_subregion: string;
    is_island: boolean;
    recs: string[];
    /** ECA groupings (ECAStats snapshot) the country belongs to; absent from an older API. */
    groups?: CountryGroupRef[];
  };
  indicators: ProfileIndicator[];
}

/** ECA country groupings (ECAStats snapshot classifications), from /api/v1/country-groups. */
export interface CountryGroup {
  id: string;
  name: string;
  name_fr: string;
  count: number;
  note: string | null;
  note_fr: string | null;
  members: { iso3: string; name_en: string; name_fr: string }[];
}
export interface CountryGroupCategory {
  id: string;
  name: string;
  name_fr: string;
  groups: CountryGroup[];
}
export interface CountryGroups {
  source: string;
  note: string;
  note_fr: string;
  categories: CountryGroupCategory[];
}
export type CountryGroupRef = Omit<CountryGroup, "members"> & { category: string };

/** A REC with its ECAStats membership (ECA country groupings) and caveat note in both languages. */
export interface RecSummary {
  code: string;
  name_en: string;
  name_fr: string;
  group_id?: string;
  count?: number;
  verification_note: string | null;
  note_fr?: string | null;
  membership?: string;
  members: string[];
}

export interface RecProfile {
  rec: RecSummary;
  coverage: {
    indicator_id: string;
    indicator_name: string;
    countries_with_data: string[];
    countries_missing: string[];
  }[];
  note: string;
}

export interface MatrixCell {
  iso3: string;
  indicator_id: string;
  availability: Availability;
  freshness: Freshness;
  first?: string | null;
  last: string | null;
  n: number;
  flags?: string[];
  missing_category?: MissingCategory;
}

export interface AvailabilityMatrix {
  countries: { iso3: string; name_en: string; name_fr?: string; is_island?: boolean; recs?: string[] }[];
  indicators: { id: string; name: string; module_id: string; unit?: string; stale_after_days?: number | null }[];
  cells: MatrixCell[];
  definitions?: Record<string, string>;
}

export interface Market {
  id: string;
  name: string;
  admin1: string | null;
  admin2: string | null;
  latitude: number | null;
  longitude: number | null;
  observations: number;
}

export interface Commodity {
  id: string;
  name: string;
  category: string;
  indicator_id: string;
  observations: number;
  latest: string | null;
}

export interface SeriesPoint {
  observation_id: string;
  period_start: string;
  value: number;
  original_value: number | null;
  original_unit: string | null;
  flags: string[];
  evidence_type: EvidenceType;
}

export interface Series {
  price_type: string;
  currency: string;
  unit: string;
  points: SeriesPoint[];
}

export interface SeriesSource {
  dataset_id: string;
  name: string;
  license: string;
  provider: string;
  platform: string;
}

export interface SeriesRelease {
  id: string;
  label: string;
  retrieved_at: string;
  checksum_sha256: string;
}

export interface SeriesResponse {
  indicator: { id: string; name: string };
  market: { id: string; name: string; admin1: string | null } | null;
  commodity: { id: string; name: string; category: string } | null;
  series: Series[];
  sources: SeriesSource[];
  releases: SeriesRelease[];
}

export interface ObservationRow {
  id: string;
  iso3: string;
  indicator_id: string;
  market_id: string | null;
  commodity_id: string | null;
  price_type: string | null;
  currency: string | null;
  value: number | null;
  unit: string;
  original_value: number | null;
  original_unit: string | null;
  period_start: string;
  period_end: string;
  evidence_type: EvidenceType;
  availability: Availability;
  validation_status: Validation;
  quality_flags: string[];
  /** The published interval, as on the observation itself (the same values in every table and export). */
  uncertainty?: { lower_bound?: number | null; upper_bound?: number | null; type?: string } | null;
  dataset_id: string;
  market_name?: string | null;
  commodity_name?: string | null;
  flow?: string | null;
  partner_iso3?: string | null;
}

export interface ObservationPage {
  total: number;
  /** true when the match count passed the API's cap: `total` is then a floor ("10,000+"). */
  total_capped?: boolean;
  page: number;
  page_size: number;
  /** Keyset cursors: pass as `after` / `before` for the next / previous page; null when there is none. */
  next_cursor?: string | null;
  prev_cursor?: string | null;
  items: ObservationRow[];
}

export interface ObservationDetail {
  observation_id: string;
  indicator: { id: string; name: string; definition: string };
  value: number | null;
  unit: string;
  original_value: number | null;
  original_unit: string | null;
  transformation: string | null;
  period: { start: string; end: string; publication_date: string | null };
  geography: {
    iso3: string;
    level: string;
    label: string;
    market_id: string | null;
    boundary_version: string | null;
  };
  commodity_id: string | null;
  price_type: string | null;
  currency: string | null;
  grade: string | null;
  status: {
    evidence_type: EvidenceType;
    availability: Availability;
    freshness: Freshness;
    validation: Validation;
    missing_reason: string | null;
    suppression_reason: string | null;
  };
  quality_flags: string[];
  uncertainty: unknown;
  source: {
    dataset_id: string;
    dataset_name: string;
    family_id: string;
    original_provider: string | null;
    distributing_platform: string | null;
    source_record_id: string | null;
    source_url: string | null;
    dataset_page: string | null;
    release_id: string | null;
    release_label: string | null;
    retrieved_at: string | null;
    checksum_sha256: string | null;
    license: string | null;
    redistribution: string | null;
  };
  method_version: string | null;
  upstream_key: string | null;
  is_demo: boolean;
  revisions: unknown[];
  shared_upstream: unknown[];
}

export interface SourceDataset {
  id: string;
  name: string;
  description: string | null;
  adapter_status: AdapterStatus;
  adapter_implemented: boolean;
  access_mode: string;
  auth_required: boolean;
  auth_note: string | null;
  license: string | null;
  redistribution: string | null;
  original_provider: string | null;
  distributing_platform: string | null;
  docs_url: string | null;
  cadence: string | null;
  blocked_reason: string | null;
  next_step: string | null;
  last_attempt_at: string | null;
  last_success_at: string | null;
  /** Accepted records holding an available value. */
  observations: number;
  /** All records, including placeholders for values the source did not return. */
  records?: number;
  countries_with_data?: number;
  first_period?: string | null;
  last_period?: string | null;
  indicators?: string[];
  modules?: string[];
  restricted?: boolean;
  verification_evidence: string | null;
  last_run: { id: string; status: string; scope: string; started_at: string; finished_at?: string | null } | null;
}

export interface FamilyComponent {
  key: string;
  name_en: string;
  name_fr: string;
  datasets: string[];
  status: AdapterStatus;
}

export interface FamilyConnection {
  status: ConnectionStatus;
  components: FamilyComponent[];
  connected_datasets: string[];
  /** Datasets with an ingestion run in progress right now (not merely operational). */
  running: string[];
  stalled: string[];
  last_success_at: string | null;
}

export interface SourceFamily {
  id: string;
  name: string;
  group: "reviewed" | "additional" | string;
  entry_url: string | null;
  modules: string[];
  role: string | null;
  priority: string | null;
  datasets: SourceDataset[];
  connection?: FamilyConnection;
}

export interface EligibilityCheck {
  check: string;
  passed: boolean;
  detail: string;
}

export interface ProductRun {
  id: string;
  product_id: string;
  product_version: string;
  module_id: string;
  status: string;
  params: Record<string, unknown>;
  eligibility: {
    eligible: boolean;
    checks: EligibilityCheck[];
    gaps: { requirement: string; status: string }[];
  };
  outputs: {
    percent_change: number;
    current_value: number;
    reference_value: number;
    unit: string;
    current_period: string;
    reference_period: string;
    formula: string;
    carried_flags: string[];
  } | null;
  stale_reason: string | null;
  created_at: string;
  inputs_hash: string;
  method: string;
  inputs: { observation_id: string; role: string; value_used: number; release_id: string }[];
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: string;
  must_change_password?: boolean;
}

export interface UserRow {
  id: string;
  email: string;
  name: string;
  role: "viewer" | "analyst" | "reviewer" | "publisher" | "admin";
  country_scope: string[] | null;
  can_access_restricted: boolean;
  is_active: boolean;
  must_change_password: boolean;
  created_at: string | null;
  last_login_at: string | null;
  password_changed_at: string | null;
}

export interface UserWithTempPassword {
  user: UserRow;
  temporary_password: string;
}

export interface IngestionRun {
  id: string;
  dataset_id: string;
  scope: string;
  trigger: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  release_id: string | null;
  stats: Record<string, unknown>;
  error: string | null;
  next_step: string | null;
}

export interface QuarantineResponse {
  summary: { rule: string; severity: string; count: number }[];
  items: {
    id: string;
    dataset_id: string;
    run_id: string;
    severity: string;
    rule: string;
    message: string;
    row_ref: string | null;
    created_at: string;
  }[];
}

// ---------------------------------------------------------------- workbench (Milestone 4 API)

export interface Vocabularies {
  evidence_type: string[];
  availability: string[];
  freshness: string[];
  validation: string[];
  adapter_status: string[];
  access_mode: string[];
  price_type: string[];
  flow: string[];
}

export type BasketKind = "official_meb" | "analyst_illustrative" | "programme";

export interface BasketItem {
  commodity_id: string;
  quantity: number;
  unit: string;
  label?: string;
}

export interface Basket {
  id: string;
  basket_key: string;
  version: number;
  name: string;
  iso3: string;
  kind: BasketKind | string;
  basis: string;
  household_size?: number | null;
  currency: string;
  items: BasketItem[];
  owner_institution: string;
  source_reference: string | null;
  non_food_assumption: string | null;
  created_at: string;
}

export interface Gap {
  requirement: string;
  status: string;
  blocking?: boolean;
}

export interface Eligibility {
  eligible: boolean;
  checks: EligibilityCheck[];
  gaps: Gap[];
  fallback?: string;
  language_rule?: string;
}

/** Generic persisted product run (price_pressure, import_bill_sensitivity, …). */
export interface GenericRun<O = Record<string, unknown>> {
  id: string;
  product_id: string;
  product_version?: string;
  status: string;
  params: Record<string, unknown>;
  eligibility: Eligibility;
  outputs: O | null;
  created_at: string;
}

export interface PricePressureOutputs {
  anomaly_pct: number;
  current_value: number;
  baseline_mean: number;
  baseline_years: number[];
  unit: string;
  period: string;
  watch_flag: boolean;
  watch_threshold_pct: number;
  rule_status: string;
  formula: string;
  baseline_observation_ids: string[];
}

export interface BasketRunResult {
  basket_run_id: string;
  purchasing_power_run_id: string;
  basket: Eligibility & {
    outputs: {
      basket_cost: number;
      currency: string;
      price_type: string;
      lines: {
        commodity_id: string;
        quantity: number;
        unit: string;
        unit_price: number;
        price_unit: string;
        cost: number;
        observation_id: string;
        period: string;
      }[];
      formula: string;
    } | null;
  };
  purchasing_power: Eligibility & {
    outputs: {
      resource_value: number;
      resource_kind: string;
      basis: string;
      basket_cost: number;
      currency: string;
      baskets_per_resource_unit: number | null;
      formula: string;
      population: string;
      non_food_assumption: string;
      labour_days_per_basket?: number;
    } | null;
  };
  basket_definition?: {
    id: string;
    key: string;
    version: number;
    kind: string;
    owner_institution: string;
    source_reference: string | null;
  };
}

/** not_reported_to_comtrade: legacy value kept for briefs frozen before it was renamed no_record_at_retrieval. */
export type ReportingStatus = "reported" | "no_record_at_retrieval" | "not_reported_to_comtrade" | "not_yet_acquired_by_hub";

export interface SupplyRow {
  iso3: string;
  import_reported: boolean;
  reporting_status: ReportingStatus | string;
  imports_t: number | null;
  import_quantity_reported: boolean;
  dependence_run: string;
  dependence_status: string;
  import_dependence_pct: number | null;
  concentration_run: string;
  concentration_status: string;
  hhi: number | null;
  band: string | null;
  top_partners: { partner_iso3: string; partner_name: string; share_pct: number; value: number; observation_id: string }[];
  gaps: Gap[];
}

export interface SupplyBriefing {
  rec: string;
  commodity: string;
  hs: string;
  year: number;
  members: string[];
  rows: SupplyRow[];
  product_run_ids: string[];
  regional: {
    members_reporting_imports: number;
    members_total: number;
    imports_t_reporting_members: number | null;
    note: string;
  };
  reporting_gaps: string[];
  not_yet_acquired: string[];
}

export interface ImportBillOutputs {
  rows: {
    scenario: string;
    assumptions: Record<string, number>;
    quantity_t: number | null;
    unit_value_usd_per_t: number | null;
    bill_usd: number | null;
    change_vs_baseline_usd?: number | null;
    bill_lcu: number | null;
  }[];
  label: string;
  formula: string;
  fx_source: string | null;
}

export interface EvidencePack {
  id: string;
  status: string;
  snapshot_hash: string;
  restricted: boolean;
  runs?: number;
  title?: string;
  frozen_at?: string;
}

export interface BriefClaim {
  id: string;
  kind: string;
  value: number | string | null;
  unit: string | null;
  refs: { run_id: string; path: string }[];
  label: string | null;
  observation_ids: string[];
}

export interface ClaimCheck {
  passed: boolean;
  problems: unknown[];
  checked_at: string;
  kind: string;
  note: string;
}

export interface PublicationFormat {
  sha256: string;
  bytes: number;
}

export interface Publication {
  id: string;
  brief_id: string;
  brief_title: string | null;
  workflow: string | null;
  brief_version: number;
  /** original | update | correction */
  kind: string;
  /** current | superseded | corrected */
  status: string;
  note: string | null;
  published_at: string;
  content_hash: string;
  evidence_pack_id: string;
  supersedes_id: string | null;
  formats: Record<string, PublicationFormat>;
  brief_state?: string;
}

export interface EvidenceStatus {
  updates_available: boolean;
  stale_runs: string[];
  /** Source notices cited in the brief that were withdrawn, edited or loaded as data since. */
  changed_notices?: string[];
  note: string | null;
}

export interface Brief {
  id: string;
  workflow: string;
  title: string;
  audience: string | null;
  state: string;
  geography: Record<string, unknown>;
  period: Record<string, unknown>;
  /** The version this response shows. */
  version: number;
  /** Working version for staff; the published version for public visitors. */
  current_version: number | null;
  evidence_pack_id: string;
  evidence_pack_snapshot_hash?: string | null;
  sections: { key: string; heading: string; body: string }[];
  claims: BriefClaim[];
  assumptions: string[];
  content_hash: string;
  generation: { method: string; ai: unknown; generated_at: string };
  claim_check: ClaimCheck;
  published_version: number | null;
  edit_kind?: string | null;
  changed_sections?: string[] | null;
  superseded_by_id?: string | null;
  /** Publication of this exact version, if any. */
  publication?: Publication | null;
  /** Policy briefs only: the framed decision, the recommendations, and checks added since the brief was cleared. */
  decision?: PolicyDecision;
  recommendations?: Recommendation[];
  checks_since_clearance?: { id: string; title: string; action: string }[];
  // Staff-only fields (absent for public visitors).
  review_stages?: string[];
  evidence_status?: EvidenceStatus;
  publication_blockers?: string[];
}

export interface BriefSummary {
  id: string;
  title: string;
  workflow: string;
  state: string;
  created_at: string;
  updated_at?: string | null;
  current_version?: number | null;
  published_version: number | null;
  superseded_by_id?: string | null;
}

export interface BriefVersionSummary {
  version: number;
  edit_kind: string | null;
  parent_version: number | null;
  changed_sections: string[] | null;
  content_hash: string;
  evidence_pack_id: string;
  claim_check_passed: boolean | null;
  created_by: string | null;
  created_by_name?: string | null;
  created_at: string;
  note: string | null;
  publication: Publication | null;
}

export interface AuditEvent {
  action: string;
  actor_id: string | null;
  /** Actor's display name (null for system events). */
  actor?: string | null;
  detail: Record<string, unknown> | null;
  at: string;
}

export interface ReviewComment {
  id: string;
  author: string;
  body: string;
  created_at: string;
}

export interface ReviewItem {
  id: string;
  version: number;
  stage: string;
  target: string;
  /** pending | approved | changes_requested | invalidated */
  status: string;
  reviewer: string | null;
  responded_at: string | null;
  carried_forward_from: string | null;
  current: boolean;
  comments: ReviewComment[];
}

export interface HistoryEntry {
  at: string;
  by: string;
  event: string;
  [k: string]: unknown;
}

export interface VerificationRequest {
  id: string;
  brief_id: string | null;
  claim_ids: string[];
  observation_ids: string[];
  addressed_to: string;
  contact: string | null;
  question: string;
  blocking: boolean;
  due_date: string | null;
  /** open | confirmed | disputed | withdrawn */
  status: string;
  response: string | null;
  responded_at: string | null;
  history: HistoryEntry[];
  created_at: string;
  overdue: boolean;
}

export interface BriefReview {
  brief_id: string;
  state: string;
  current_version: number;
  review_stages: string[];
  self_review_allowed: boolean;
  is_author: boolean;
  /** Who is expected to clear each stage (advisory; any reviewer may respond). */
  assignments: ReviewAssignment[];
  /** The caller may change assignments (an author, or a reviewer or higher, while the brief is not yet approved). */
  can_assign: boolean;
  items: ReviewItem[];
  verification_requests: VerificationRequest[];
  publication_blockers: string[];
}

export interface ReviewQueueEntry {
  brief_id: string;
  title: string;
  workflow: string;
  version: number;
  updated_at: string | null;
  is_author: boolean;
  can_review: boolean;
  pending: number;
  approved: number;
  total: number;
  review_stages: string[];
  assignments: ReviewAssignment[];
  /** Stages of this brief assigned to the caller. */
  assigned_to_me: string[];
  /** Pending items in the stages assigned to the caller. */
  my_pending: number;
  items: { id: string; stage: string; target: string; status: string; carried_forward: boolean }[];
}

export interface ReviewAssignment {
  stage: string;
  reviewer_id: string;
  reviewer_name: string | null;
}

/** GET /reviewers: active users who can be assigned a review stage. */
export interface Reviewer {
  id: string;
  name: string;
  role: string;
}

export interface DecisionQuestion {
  id: string;
  question: string;
  workflow: string;
  owner_institution: string | null;
  deadline: string | null;
  geography: Record<string, unknown>;
  period: Record<string, unknown>;
  evidence_requirements: string[];
  /** open | answered | closed */
  status: string;
  created_at: string;
  history?: HistoryEntry[];
  briefs?: { id: string; title: string; state: string }[];
}

export interface EvidenceRef {
  kind: "brief" | "publication" | "observation" | "url" | "note" | string;
  id: string;
  note: string | null;
  added_at?: string;
}

export interface ActionItem {
  id: string;
  decision_id: string;
  description: string;
  responsible_institution: string;
  responsible_person: string | null;
  deadline: string | null;
  follow_up_date: string | null;
  /** planned | in_progress | done | blocked | cancelled */
  status: string;
  overdue: boolean;
  follow_up_due: boolean;
  supporting_evidence: EvidenceRef[];
  history: HistoryEntry[];
  created_at: string;
  updated_at: string | null;
}

export interface DecisionRecord {
  id: string;
  question_id: string | null;
  publication_id: string | null;
  brief_id: string | null;
  brief_title: string | null;
  decided_by_institution: string;
  decision_date: string;
  summary: string;
  /** recorded | revised | rescinded */
  status: string;
  history: HistoryEntry[];
  created_at: string;
  actions: ActionItem[];
}

export interface RegisterSummary {
  decisions: number;
  actions: Record<string, number>;
  overdue: number;
  follow_up_due: number;
  open_verifications: number;
  in_review: number;
}

export interface TradeCoverageCell {
  iso3: string;
  year: number;
  status: "reported" | "gap" | string;
}

// ---------------------------------------------------------------- M7 early warning (watch rules and alerts)
export interface WatchRule {
  id: string;
  version: string;
  module_id: string;
  /** experimental until a documented evaluation exists */
  status: string;
  title: string;
  question: string;
  inputs: string[];
  logic: string;
  thresholds: Record<string, number>;
  /** How the rule did on years it was not chosen on, against national cereal yields. */
  evaluation: { years: [number, number]; countries: number; shortfall_pct: number; events: number; hit_rate_pct: number; false_alarm_rate_pct: number; false_alarm_ratio_pct: number } | null;
  limitations: string;
  inactive_reason?: string;
  trigger_mode: string;
  display: string;
  automated_trigger_allowed: boolean;
  policy_reason: string;
  active: boolean;
}

export interface WatchAlert {
  id: string;
  rule_id: string;
  rule_version: string;
  rule_status: string;
  module_id: string;
  iso3: string;
  geography_label: string | null;
  commodity_id: string | null;
  period_start: string;
  period_end: string;
  /** watch | warning */
  severity: string;
  summary: string;
  values: Record<string, unknown>;
  evidence: { observation_ids?: string[]; baseline_observation_ids?: string[]; run_ids?: string[] };
  trigger_mode: string;
  automated_trigger_allowed: boolean;
  /** open | dismissed | escalated | resolved | retired */
  status: string;
  review_note: string | null;
  linked_question_id: string | null;
  history: HistoryEntry[];
  first_seen_at: string;
  last_evaluated_at: string;
}

export interface WatchAlertsResponse {
  counts: Record<string, number>;
  alerts: WatchAlert[];
  note: string;
}

export interface WatchEvaluateStats {
  rules: string[];
  countries: number;
  candidates: number;
  created: number;
  updated: number;
  retired: number;
}

// ---------------------------------------------------------------- M5 climate summary
export interface ClimateCheck {
  check: string;
  passed: boolean;
  detail: string;
}

export interface RainfallOutputs {
  weighted_anomaly_pct?: number;
  area_share_deficit_pct?: number;
  area_share_surplus_pct?: number;
  deficit_below_pct?: number;
  surplus_above_pct?: number;
  units?: number;
  units_expected?: number;
  coverage?: number;
  contains_prelim?: boolean;
  units_in_deficit?: string[];
  formula?: string;
  interpretation?: string;
}

export interface RainfallSummary {
  available: boolean;
  reason?: string;
  dekad?: string;
  checks?: ClimateCheck[];
  gaps?: { requirement: string; status: string }[];
  outputs?: RainfallOutputs;
  units?: { unit: string; value: number | null; prelim: boolean }[];
  source?: string;
  /** Dataset id of the one rainfall series used (CHIRPS v3 Hub-processed, or the v2 history). */
  series?: string;
  baseline?: string;
  method?: string;
}

export interface ClimateSummary {
  iso3: string;
  rainfall: Record<string, RainfallSummary>;
  agricultural_stress: {
    dekad: string;
    source: string;
    regions: { region: string; asi_pct: number | null; observation_id: string }[];
    note: string;
  } | null;
  /** ERA5-Land temperature and soil moisture (Hub-processed), latest month and the national 24-month series. */
  temperature_soil?: Era5Summary;
  /** NOAA NMME seasonal probabilities per admin-1 unit, newest issue. */
  seasonal_outlook?: SeasonalOutlook;
  /** ECMWF SEAS5 (Copernicus C3S): a second forecast, three seasons, not calibrated. */
  second_outlook?: SeasonalOutlook;
  /** Per season given by both: % of the area where they favour the same outer third of rainfall, or opposite ones. */
  outlook_agreement?: { start: string; end: string; both_below: number; both_above: number; opposite: number }[];
}

export type Admin1LayerId = "vhi" | "stress" | "rain3m" | "water" | "density";
export interface Admin1Layer {
  id: Admin1LayerId;
  indicator: string;
  dataset: string;
  period_start: string;
  period_end: string;
  freshness: string;
  breaks: number[];
  low_is_bad: boolean;
  unit: string;
  source: string;
  values: Record<string, number>;
  /** Population layer only: people per unit (the map shows people per km²). */
  people?: Record<string, number>;
}
export interface Admin1Map {
  available: boolean;
  reason?: string;
  iso3: string;
  layers: Admin1Layer[];
  units: { pcode: string; name: string; d: string; cx: number; cy: number }[];
  boundary?: { source: string; licence: string; boundary_version: string; disclaimer: string };
  people_under_stress?: { units: number; of_units: number; people: number; pct: number; min_area_pct: number };
}

export type OutlookVariable = "rain" | "temp";
/** The favoured third, `none` (no clear signal), `dry` (a season usually dry: rainfall chances not counted) or `missing`. */
export type OutlookCategory = "below" | "normal" | "above" | "none" | "dry" | "missing";
export type OutlookBlock = { area_pct: Partial<Record<OutlookCategory, number>>; units: Partial<Record<OutlookCategory, number>> };
export type OutlookCell = { category: OutlookCategory | null; p: { below: number; normal: number; above: number } | null; normal_mm: number | null; observation_id: string };
export interface OutlookUnit {
  unit: string;
  code: string | null;
  rain: Record<string, OutlookCell>;
  temp: Record<string, OutlookCell>;
}
/** How the rainfall forecast did on past seasons, in this country, for this season and lead. */
export interface OutlookSkill {
  status: "confirmed" | "not_confirmed" | "not_tested";
  why?: "dry_season" | "too_few_years" | "no_test";
  /** Improvement over always saying 33%, as a fraction: re-run forecasts, then the really issued ones. */
  rpss?: number;
  real_rpss?: number;
  roc?: number;
}
export interface SeasonalOutlook {
  available: boolean;
  reason?: string;
  issue?: string;
  published?: string | null;
  freshness?: string;
  dataset?: string;
  favoured_from_pct?: number;
  dry_below_mm?: number;
  seasons?: { season: number; start: string; end: string; rain: OutlookBlock; temp: OutlookBlock; skill?: OutlookSkill }[];
  /** What the test of past forecasts covered; null until it has been run. */
  skill_test?: { method: string; built: string; development: [number, number]; real: [number, number] } | null;
  units?: OutlookUnit[];
  source?: string;
  method?: string;
}

export interface Era5Unit {
  unit: string;
  code: string;
  t2m: number | null;
  t2m_anom: number | null;
  t2m_z: number | null;
  sm: number | null;
  sm_pct: number | null;
  sm_z: number | null;
  prelim: boolean;
  low_baseline: boolean;
  shared: boolean;
}

export interface Era5Point {
  month: string;
  t2m_anom_c: number | null;
  sm_pct: number | null;
  prelim: boolean;
}

export interface Era5Summary {
  available: boolean;
  reason?: string;
  month?: string;
  prelim?: boolean;
  dataset?: string;
  baseline?: string;
  source?: string;
  method?: string;
  national?: {
    t2m_c: number | null;
    t2m_anom_c: number | null;
    sm_m3m3: number | null;
    sm_pct: number | null;
    sm_pct_units: number;
    sm_units: number;
    sm_pct_min_share: number;
    units: number;
    units_expected: number;
    units_low_baseline: number;
    units_drier: string[];
    units_wetter: string[];
    units_warmer: string[];
    units_cooler: string[];
    units_t_assessed: number;
    units_sm_assessed: number;
    z_band: number;
  };
  units?: Era5Unit[];
  series?: Era5Point[];
}

export interface UncertaintyInterval {
  lower_bound: number | null;
  upper_bound: number | null;
  type?: string;
}

// ---------------------------------------------------------------- operations (admin)
export interface OpsIssue {
  severity: "warning" | "critical";
  area: string;
  subject: string;
  message: string;
}
export interface OpsJob {
  job: string;
  kind: string;
  description: string;
  interval_hours: number | null;
  last_status: string | null;
  last_started_at: string | null;
  last_finished_at: string | null;
  next_due_at: string | null;
  overdue: boolean;
  active: boolean;
}
export interface OpsSource {
  dataset_id: string;
  name: string;
  expected_cadence_days: number | null;
  last_success_at: string | null;
  days_since_success: number | null;
  state: string;
  /** Countries (or files) loaded before, and how many missed their scheduled refresh. */
  scopes: number;
  scopes_behind: number;
  latest_period_end: string | null;
  data_age_days: number | null;
}
export interface OpsGrowth {
  since: string;
  database_bytes: number;
  object_bytes: number;
}
export interface OpsStatus {
  overall: "ok" | "warning" | "critical";
  issues: OpsIssue[];
  scheduler: { enabled: boolean; this_process_active: boolean; last_tick: string | null; current_job: string | null; active_somewhere?: boolean };
  jobs: OpsJob[];
  sources: OpsSource[];
  storage: {
    latest: null | {
      database_bytes: number;
      object_store: { files: number; bytes: number };
      backups: { files: number; bytes: number };
      disk: { total_bytes: number; free_bytes: number } | null;
    };
    recorded_at?: string;
    growth_7d?: OpsGrowth | null;
    growth_30d?: OpsGrowth | null;
    note?: string;
  };
  backups: { keep: number; interval_days: number; sets: { timestamp: string; created_at: string; database_bytes: number; objects_bytes: number; observations: number | null }[] };
  restore_test: null | { status: string; started_at: string; finished_at: string | null; detail: Record<string, unknown> };
}
export interface JobRunRow {
  id: string;
  job: string;
  trigger: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  seconds: number | null;
  error: string | null;
  detail: Record<string, unknown>;
}

// ---------------------------------------------------------------- overview
export interface InsightCard {
  kind: "publication" | "alert";
  id: string;
  title: string;
  where: string;
  period: Record<string, unknown> | null;
  what_changed: string;
  why_it_matters: string;
  limitations: string | null;
  evidence: { href: string; claims?: number; observations?: number; evidence_pack_id?: string };
  review_status: string;
  publication_status: string;
  publication_kind?: string;
  date: string | null;
}
export interface DeadlineItem {
  kind: "action_deadline" | "action_follow_up" | "verification_due" | "question_deadline";
  date: string;
  overdue: boolean;
  status: string;
  title: string;
  owner: string | null;
  href: string;
  blocking?: boolean;
}
export interface OverviewData {
  insights: InsightCard[];
  alerts: { open: number; escalated: number; by_status: Record<string, number> } | null;
  deadlines: DeadlineItem[] | null;
}

export interface AIStatus {
  enabled: boolean;
  provider: string | null;
  model: string | null;
  prompt_version: string;
  tasks: string[];
  reason: string | null;
  limits: { monthly_tokens: number; monthly_cost_usd: number; max_tokens_per_request: number; timeout_seconds: number; restricted_packs_allowed: boolean };
  usage?: { since: string; tokens: number; cost_usd: number; requests: number };
}

export interface AIProposal {
  sections?: { key: string; heading: string; body: string }[];
  explanation?: string;
  questions?: { question: string; claim_ids: string[]; why: string }[];
  missing_evidence?: string[];
  conflicts?: string[];
  reviewer_notes?: string[];
  claims_no_longer_cited?: string[];
}

export interface AIRequestRow {
  id: string;
  task: "draft" | "explain" | "translate" | "questions";
  target_locale: string | null;
  brief_id: string;
  brief_version: number;
  evidence_pack_id: string;
  evidence_pack_hash: string | null;
  provider: string;
  model: string;
  served_model: string | null;
  prompt_version: string;
  status: "succeeded" | "refused" | "failed" | "blocked";
  usage: { input_tokens: number; output_tokens: number; cost_usd: number; duration_ms: number | null };
  proposal: AIProposal | null;
  claim_check: ClaimCheck | null;
  error: string | null;
  created_at: string;
  applied_version: number | null;
}

export interface CommodityIndexRow {
  id: string;
  name: string;
  category: string | null;
  countries: number;
  markets: number;
  observations: number;
  latest_period_end: string | null;
}

export interface CommodityCountryRow {
  iso3: string;
  name_en: string;
  name_fr: string;
  is_island: boolean;
  availability: "available" | "missing";
  freshness: Freshness;
  series_count?: number;
  price_type?: string | null;
  currency?: string | null;
  unit?: string | null;
  markets?: number;
  observations?: number;
  first_period?: string;
  last_period?: string;
  latest_month?: string;
  latest_median_price?: number | null;
  latest_markets?: number;
  yoy_change_pct?: number | null;
  yoy_matched_markets?: number;
  yoy_note?: string;
}

export interface CommodityOverview {
  commodity: { id: string; name: string; category: string | null; hs_codes: string[] | null };
  countries: CommodityCountryRow[];
  method: string;
  summary: { countries_with_data: number; countries_missing: number; countries_with_change: number };
}

/** Public landing map layer (`/landing/map`): latest comparable national value per country. */
export interface MapLayerValue {
  value: number;
  period_start: string;
  period_end: string;
  evidence_type: string;
  flags: string[];
  observation_id: string;
  persons?: number | null;
}
export interface MapLayer {
  id: "stunting" | "poverty" | "phase3" | "social_assistance";
  indicator_id: string;
  unit: string;
  breaks: number[];
  direction: "higher_worse" | "higher_better";
  breaks_note: string;
  source: string;
  countries: Record<string, MapLayerValue>;
}
export interface MapLayers {
  layers: MapLayer[];
  note: string;
}

/** `/landing/prices`: year-on-year changes of the most widely priced commodities. */
export interface PriceStripItem {
  commodity_id: string;
  commodity: string;
  iso3: string;
  name_en: string;
  name_fr: string;
  month: string;
  change_pct: number;
  markets: number;
  price_type: string | null;
}
export interface PriceStrip {
  items: PriceStripItem[];
  summary: { items: number; median_change_pct: number | null; latest_month: string | null };
  method: string;
}

/** `/landing/briefs`: current publications for the landing carousel. */
export interface LandingBrief {
  publication_id: string;
  brief_id: string;
  version: number;
  title: string;
  workflow: string;
  kind: string;
  published_at: string;
  countries: string[];
  rec: string | null;
  period: Record<string, unknown>;
  summary: string;
}

// ------------------------------------------------------------------ M1 food security and nutrition
export interface FsCheck {
  check: string;
  passed: boolean;
  detail: string;
}
export interface FsAnalysis {
  situation: "current" | "projected";
  period_start: string;
  period_end: string;
  phase3plus: number | null;
  population_analysed: number | null;
  share_phase3plus_pct: number | null;
  classification_system: string;
  analysis_cycle: string;
  flags: string[];
  analysed_share_of_national_pct?: number;
  /** Year of the national population that share is of: the analysis's own year, else the nearest year held. */
  national_population_year?: number | null;
  /** People by household phase ("1".."5", "3+", "4+") and their share of the population analysed. */
  phases?: Partial<Record<"1" | "2" | "3" | "4" | "5" | "3+" | "4+", number | null>>;
  phase_share_pct?: Partial<Record<"1" | "2" | "3" | "4" | "5" | "3+" | "4+", number | null>>;
  phase4plus?: number | null;
  /** Official area classifications: areas analysed per phase ("5" = Famine). */
  areas_by_phase?: Partial<Record<"1" | "2" | "3" | "4" | "5", number>>;
  highest_area_phase?: number | null;
  famine_areas?: number;
  areas_analysed?: number;
  /** M1 validity policy (app/analytics/validity.py): kept apart, never merged into one "status". */
  assessment_type?: "current_analysis" | "projection";
  validity?: "active" | "upcoming" | "historical" | "expired_projection";
  coverage?: "full" | "partial" | "unknown";
  evidence_age_days?: number;
  /** Geographic comparability with the previous assessment of the same type (assessment timeline 1.2.0). */
  comparability?: FsComparability;
}
export interface FsComparability {
  previous: string | null;
  areas_common: number;
  areas_added: number;
  areas_dropped: number;
  same_areas: boolean;
  /** Areas common to both periods as a share of all areas in either (percent); null for the first period. */
  areas_overlap_pct?: number | null;
  population_change_pct: number | null;
  comparable: boolean;
  reasons: string[];
}
export interface FsPoint {
  indicator: string;
  value: number | null;
  period: string;
  period_start: string;
  period_end: string;
  dataset: string;
  evidence_type: string;
  unit: string | null;
  uncertainty: { lower_bound?: number | null; upper_bound?: number | null; type?: string } | null;
  flags: string[];
  observation_id: string;
}
interface FsProduct<O> {
  eligible: boolean;
  checks: FsCheck[];
  gaps: { requirement: string; status: string }[];
  outputs: O | null;
  inputs: number;
}
export interface FoodSecuritySummary {
  iso3: string;
  acute_fi_situation: FsProduct<{
    current: FsAnalysis;
    projected: FsAnalysis | null;
    change_phase3plus: number | null;
    same_cycle: boolean;
    later_partial_analyses: FsAnalysis[];
    /** "valid" when an assessment of the usual area is in force today (its reference period is running). */
    status: "valid" | "none_valid";
    valid_now: FsAnalysis | null;
    /** Running today for part of the usual area only (when nothing broader is in force). */
    partial_now?: FsAnalysis | null;
    upcoming: FsAnalysis | null;
    as_of: string;
    validity_policy: string;
    /** The population the latest current analysis is compared with, and its year. */
    national_population: number | null;
    national_population_year: number | null;
  }>;
  assessment_timeline: FsProduct<{
    periods: FsAnalysis[];
    first: string;
    last: string;
    systems: string[];
    years_with_current_analysis: number[];
    years_without_current_analysis: number[];
  }>;
  nutrition_diet_profile: FsProduct<{
    rows: { domain: string; indicator: string; label: string; latest: FsPoint | null; earlier: FsPoint | null; change?: number }[];
  }>;
  source_comparison: FsProduct<{
    years: number[];
    table: { measure: string; label: string; construct: string; cells: Record<string, FsPoint> }[];
  }>;
  /** Deterministic findings, concerns and limitations against a comparison group (M1 dashboard). */
  findings: M1Findings;
  /** The country's full series per non-acute measure (compact points with ids and bounds). */
  series: Record<string, M1Pt[]>;
  /** The latest published number of people behind each share, by the share's measure id. */
  people?: Record<string, PeopleNumber>;
  /** Food insecurity among adult women and men, per measure; empty when the Hub holds none for the country. */
  fies_by_sex?: FiesBySex[];
  /** Anaemia in women: the value shown against WHO's own; null without a value, absent from an older API. */
  anaemia_check?: AnaemiaCheck | null;
  /** FEWS NET's own current assessment, never a CH/IPC figure; null when it maps no current scenario. */
  fews_net?: FewsSummary | null;
  /** Conflict context from UCDP (context only, never a measure of food insecurity). */
  conflict?: ConflictContext;
  /** The latest published country brief (reviewed); null when none is published. */
  brief?: M1CountryBrief | null;
  /** What M1 holds and when it was imported: kept apart from whether an assessment applies today. */
  availability?: { dataset_id: string; source_published_at: string | null; last_import_at: string | null; last_checked_at: string | null; latest_period: { start: string; end: string } | null };
  /** Approved notices of published releases the Hub does not hold as data. */
  notices?: SourceNotice[];
}

type Bilingual = Record<"en" | "fr", string>;
/** A published release M1 does not hold as data (app/registry/source_notices.py). `fingerprint` and `transcribed_from`
 * come only to staff. */
export interface SourceNotice {
  id: string;
  iso3: string;
  kind: "acute_food_insecurity" | "survey" | "acute_malnutrition" | "outlook";
  title: Bilingual;
  publisher: string;
  document_date: string | null;
  links: { label: Bilingual; url: string }[];
  scope: Bilingual;
  caveat: Bilingual;
  periods?: { situation: "current" | "projected"; start: string; end: string; phase3plus: number; population_analysed: number; validity: string; loaded: boolean; reconciliation: { agrees: boolean } | null }[];
  loaded?: boolean;
  survey?: { year: number; fieldwork: { start: string; end: string }; interval: string; estimates: { measure: string; value: number; lower: number; upper: number; n: number }[] };
  jme?: { included: boolean; latest_survey_year: number | null; edition: string | null };
  areas?: { start: string; end: string; unit: string; analysed: number; serious_or_worse: number };
  review: { state: "pending" | "approved" | "withdrawn"; reviewed_at: string | null };
  fingerprint?: string;
  transcribed_from?: "document" | "secondary";
}

/** An M1 country brief (GET /food-security/{iso3}/briefs): every state for analysts, published ones for the public. */
export interface M1CountryBrief {
  id: string;
  title: string;
  state: string;
  created_at: string;
  as_of: string | null;
  current_version: number | null;
  published_version: number | null;
  publication: { id: string; published_at: string; kind: string; version: number } | null;
}

export type ConflictViolenceType = "state_based" | "non_state" | "one_sided";

export interface ConflictWindow {
  start: string;
  end: string;
  events: number;
  deaths: number;
  deaths_low: number;
  deaths_high: number;
  deaths_civilians: number;
  by_type: Record<ConflictViolenceType, { events: number; deaths: number }>;
  months_candidate: number;
  events_country_level: number;
  events_not_clear: number;
}

export interface ConflictPoint {
  month: string;
  events: number | null;
  deaths: number | null;
  deaths_low: number | null;
  deaths_high: number | null;
  candidate: boolean;
}

export interface ConflictContext {
  available: boolean;
  reason?: string;
  reloading?: boolean;
  dataset?: string;
  month?: string;
  first_month?: string;
  candidate?: boolean;
  release?: string;
  last12?: ConflictWindow | null;
  prev12?: ConflictWindow | null;
  change_deaths_pct?: number | null;
  /** Every admin-1 area with an event in the last 12 months, most deaths first. */
  areas?: { code: string; name: string; events: number; deaths: number }[];
  /** False while a month of the window holds its ten areas with most deaths only: the totals are then lower bounds. */
  areas_complete?: boolean;
  excluded_no_country_area?: Record<string, number> | null;
  series?: ConflictPoint[];
  observation_ids?: string[];
  source?: string;
  citation?: string;
  licence?: string;
  docs?: string;
  method?: string;
}
