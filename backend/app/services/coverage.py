"""Precomputed coverage summary (materialized view) so profile and matrix requests never scan all observations.

Refreshed by the ingestion job after each successful load (off the request path). CONCURRENTLY keeps
readers unblocked during refresh.
"""
from sqlalchemy import text
from sqlalchemy.engine import Connection

VIEW = "observation_coverage"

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
DROP_SQL = f"DROP MATERIALIZED VIEW IF EXISTS {VIEW}"


def create(conn: Connection) -> None:
    conn.execute(text(CREATE_SQL))
    conn.execute(text(INDEX_SQL))


def refresh(conn: Connection, concurrently: bool = True) -> None:
    conn.execute(text(f"REFRESH MATERIALIZED VIEW {'CONCURRENTLY ' if concurrently else ''}{VIEW}"))
