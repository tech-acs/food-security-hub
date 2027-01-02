# Data dictionary (core evidence entities)

Schema source of truth: `backend/app/models/`; migrations in `backend/migrations/versions/`.

## observations
One evidence record. Natural key: `(dataset_id, record_key)`, which makes retries idempotent.

| Column | Meaning |
|---|---|
| `dataset_id`, `release_id`, `first_release_id`, `ingestion_run_id` | Provenance: the dataset, latest confirming release, first release seen, and loading run |
| `record_key` | Deterministic hash of the provider's natural key (e.g. market, commodity, unit, price type, currency, flag, date) |
| `source_record_id` | Provider-side identifier, human readable |
| `original_provider` | Upstream originator as stated by the distributing platform |
| `upstream_key` | Normalized cross-portal key used to detect the same underlying record arriving via several platforms |
| `indicator_id` | `market_price`, `wage_rate`, `exchange_rate`, `import_value`, ... (see `indicators`) |
| `evidence_type` | observation, official_statistic, survey_estimate, analytical_assessment, consensus_classification, reanalysis, modelled_estimate, forecast, projection, scenario |
| `iso3`, `geography_level`, `geography_label`, `boundary_version`, `market_id` | Where |
| `represented_population`, `denominator` | Population basis where applicable (official assessment denominators are never substituted) |
| `commodity_id`, `grade`, `price_type`, `currency` | Price descriptors used by comparability rules |
| `original_value`, `original_unit` | As published |
| `value`, `unit`, `transformation` | Standardized value and the explicit transformation; `value` is null with `missing_reason` when not standardizable |
| `period_start`, `period_end`, `publication_date` | Reference period and publication date |
| `forecast` | Centre, system, initialization, lead, validity, calibration version (forecast products) |
| `availability` | available, missing, restricted, not_applicable |
| `missing_reason`, `suppression_reason` | Kept separately |
| `validation_status` | reviewed, provisional, not_assessed (human review status; automated checks never set `reviewed`) |
| `quality_flags` | e.g. `range_outlier`, `wfp_aggregate`, `zero_value_reported`, `revised_by_provider`, `direction_assumed`, `dry_season` (seasonal outlook: under 30 mm is normal), `who_differs` and `who_fallback` (anaemia: WHO's own value differs, or is the one used) |
| `uncertainty`, `method_version`, `attrs` | Uncertainty, adapter method version, provider extras |
| `restricted`, `is_demo` | Access control and demonstration-data separation |

Freshness is **derived** at read time and is not stored.

## Other entities
- `source_families` (P01–P12, A01–A09) → `datasets` (adapter status, access mode, licence, redistribution, blocked reason, next step).
- `source_releases`: immutable snapshot (object key, SHA-256, size, provider modification time, licence, status received/accepted/quarantined).
- `ingestion_runs`: status `running`, `succeeded`, `no_change`, `quarantined`, `failed` or `unavailable`, with stats, error and next step.
- `quarantine_items`: actionable validation findings (rule, severity, row reference, payload).
- `observation_revisions`: previous/current values when a provider revises a record.
- `product_runs` + `product_run_inputs`: reproducible analyses and their exact inputs; `stale` when an input is revised.
- `countries` (54), `recs`, `rec_memberships` (with validity dates), `modules` (M1–M9), `indicators`, `markets`, `commodities`.
- **Workflow (M5).**
  - `decision_questions`.
  - `evidence_packs`: frozen and hashed.
  - `briefs`: state, current and published version, review stages, `superseded_by`.
  - `brief_versions`: sections, claims, assumptions, content hash, claim check, edit kind, parent version, changed
    sections.
  - `review_items`: one per stage × section; human status, reviewer, `carried_forward_from`.
  - `review_comments`.
  - `publications`: kind (original, correction or update), status (current, corrected or superseded), and the
    artifacts with their SHA-256.
  - `verification_requests`: claims or observations, institution, blocking flag, status, history.
  - `decision_records`: status and history.
  - `action_items`: owner, deadline, follow-up date, status, supporting evidence, history.
- **Early warning (M7).** `watch_alerts`: rule id, version and status; geography and period; severity; values;
  evidence; trigger mode `analyst_review`; `automated_trigger_allowed`; review status; history.
- `users`, `audit_events`.
