"""Precomputed coverage summaries (materialized views) so profile, matrix and commodity requests never scan all
observations.

- `observation_coverage`: per country, indicator, dataset (migration 0003).
- `commodity_coverage`: market prices per commodity, country, price type, currency and unit (migration 0010).

Refreshed by the ingestion job after each successful load (off the request path). CONCURRENTLY keeps
readers unblocked during refresh.
"""
from sqlalchemy import text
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
# Drops both: the commodity view must go before observations can be dropped (tests, 0003 downgrade).
DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {COMMODITY_VIEW}, {VIEW}"


def create(conn: Connection) -> None:
    conn.execute(text(CREATE_SQL))
    conn.execute(text(INDEX_SQL))
    conn.execute(text(COMMODITY_CREATE_SQL))
    conn.execute(text(COMMODITY_INDEX_SQL))


def refresh(conn: Connection, concurrently: bool = True) -> None:
    mode = "CONCURRENTLY " if concurrently else ""
    conn.execute(text(f"REFRESH MATERIALIZED VIEW {mode}{VIEW}"))
    exists = conn.execute(text("select to_regclass(:v)"), {"v": COMMODITY_VIEW}).scalar()
    if exists:  # absent only between a code deploy and migration 0010
        conn.execute(text(f"REFRESH MATERIALIZED VIEW {mode}{COMMODITY_VIEW}"))
