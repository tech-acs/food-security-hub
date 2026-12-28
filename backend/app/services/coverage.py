"""Precomputed coverage summaries (materialized views) so profile, matrix and commodity requests never scan all
observations.

- `observation_coverage`: per country, indicator, dataset (migration 0003).
- `commodity_coverage`: market prices per commodity, country, price type, currency and unit (migration 0010).
- `observation_flags`: quality flags carried by available records, per country, indicator and flag (migration 0014),
  so cards and profiles can repeat a provisional-basis warning without reading the records.
- `commodity_records`: every record of every indicator that names a commodity, whatever its availability, per
  commodity, indicator, country and market (migration 0018), for the commodity filter lists.

Refreshed by the ingestion job after each successful load (off the request path). CONCURRENTLY keeps
readers unblocked during refresh.
"""
import logging
from datetime import UTC, datetime

from sqlalchemy import text

log = logging.getLogger("fsh.coverage")
from sqlalchemy.engine import Connection

VIEW = "observation_coverage"
COMMODITY_VIEW = "commodity_coverage"

CREATE_SQL = f"""
CREATE MATERIALIZED VIEW IF NOT EXISTS {VIEW} AS
SELECT iso3, indicator_id, dataset_id, restricted,
       count(*) FILTER (WHERE availability = 'available') AS n_available,
       count(*) AS n_records,
       min(period_start) FILTER (WHERE availability = 'available') AS first_period,
       max(period_end) FILTER (WHERE availability = 'available') AS last_period,
       count(DISTINCT market_id) AS markets,
       count(DISTINCT commodity_id) AS commodities
FROM observations
GROUP BY iso3, indicator_id, dataset_id, restricted
"""
INDEX_SQL = f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{VIEW} ON {VIEW} (iso3, indicator_id, dataset_id, restricted)"

# Key columns are coalesced to '' so the unique index (required for CONCURRENTLY) covers every row.
COMMODITY_CREATE_SQL = f"""
CREATE MATERIALIZED VIEW IF NOT EXISTS {COMMODITY_VIEW} AS
SELECT commodity_id, iso3, coalesce(price_type, '') AS price_type, coalesce(currency, '') AS currency,
       coalesce(unit, '') AS unit, restricted,
       count(*) AS n_available,
       count(DISTINCT market_id) AS markets,
       min(period_start) AS first_period,
       max(period_end) AS last_period
FROM observations
WHERE indicator_id = 'market_price' AND availability = 'available' AND commodity_id IS NOT NULL
  AND value IS NOT NULL
GROUP BY commodity_id, iso3, coalesce(price_type, ''), coalesce(currency, ''), coalesce(unit, ''), restricted
"""
COMMODITY_INDEX_SQL = (f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{COMMODITY_VIEW} ON {COMMODITY_VIEW} "
                       "(commodity_id, iso3, price_type, currency, unit, restricted)")
COMMODITY_DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {COMMODITY_VIEW}"

FLAGS_VIEW = "observation_flags"
FLAGS_CREATE_SQL = f"""
CREATE MATERIALIZED VIEW IF NOT EXISTS {FLAGS_VIEW} AS
SELECT o.iso3, o.indicator_id, o.restricted, f.flag, count(*) AS n, max(o.period_end) AS last_period
FROM observations o
CROSS JOIN LATERAL json_array_elements_text(o.quality_flags) AS f(flag)
WHERE o.availability = 'available' AND json_typeof(o.quality_flags) = 'array'
  AND o.quality_flags::text <> '[]'
GROUP BY o.iso3, o.indicator_id, o.restricted, f.flag
"""
FLAGS_INDEX_SQL = (f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{FLAGS_VIEW} ON {FLAGS_VIEW} "
                   "(iso3, indicator_id, restricted, flag)")
FLAGS_DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {FLAGS_VIEW}"

RECORDS_VIEW = "commodity_records"
RECORDS_CREATE_SQL = f"""
CREATE MATERIALIZED VIEW IF NOT EXISTS {RECORDS_VIEW} AS
SELECT iso3, coalesce(market_id, '') AS market_id, commodity_id, indicator_id, restricted,
       count(*) AS n_records, max(period_end) AS last_period
FROM observations
WHERE commodity_id IS NOT NULL
GROUP BY iso3, coalesce(market_id, ''), commodity_id, indicator_id, restricted
"""
RECORDS_INDEX_SQL = (f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{RECORDS_VIEW} ON {RECORDS_VIEW} "
                     "(iso3, market_id, commodity_id, indicator_id, restricted)")
RECORDS_DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {RECORDS_VIEW}"
# Drops all: the views must go before observations can be dropped (tests, 0003 downgrade).
DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {RECORDS_VIEW}, {FLAGS_VIEW}, {COMMODITY_VIEW}, {VIEW}"


def create(conn: Connection) -> None:
    conn.execute(text(CREATE_SQL))
    conn.execute(text(INDEX_SQL))
    conn.execute(text(COMMODITY_CREATE_SQL))
    conn.execute(text(COMMODITY_INDEX_SQL))
    conn.execute(text(FLAGS_CREATE_SQL))
    conn.execute(text(FLAGS_INDEX_SQL))
    conn.execute(text(RECORDS_CREATE_SQL))
    conn.execute(text(RECORDS_INDEX_SQL))


def refresh(conn: Connection, concurrently: bool = True) -> None:
    mode = "CONCURRENTLY " if concurrently else ""
    conn.execute(text(f"REFRESH MATERIALIZED VIEW {mode}{VIEW}"))
    for view in (COMMODITY_VIEW, FLAGS_VIEW, RECORDS_VIEW):  # absent only between a code deploy and its migration
        if conn.execute(text("select to_regclass(:v)"), {"v": view}).scalar():
            conn.execute(text(f"REFRESH MATERIALIZED VIEW {mode}{view}"))
    # A refresh marker read by the response caches' version key: a scheduled load refreshes the views after its
    # run has finished, so a cache keyed on runs alone could keep the pre-refresh counts.
    # In a savepoint: if the role may not comment on the view, the refresh itself still commits.
    try:
        with conn.begin_nested():
            conn.execute(text(f"COMMENT ON MATERIALIZED VIEW {VIEW} IS 'refreshed {datetime.now(UTC).isoformat()}'"))
    except Exception:  # noqa: BLE001
        log.warning("coverage refresh marker not written", exc_info=True)
