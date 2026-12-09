from alembic import context
from sqlalchemy import create_engine

import app.models  # noqa: F401
from app.config import get_settings
from app.db import Base

target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # Only manage this application's tables; ignore PostGIS/Tiger/topology objects shipped by the image.
    if type_ == "table":
        return name in target_metadata.tables
    return True


def run_migrations_online() -> None:
    url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url
    engine = create_engine(url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True,
                          include_object=include_object, include_schemas=False)
        with context.begin_transaction():
            if conn.dialect.name == "postgresql":
                conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS postgis")
            context.run_migrations()


run_migrations_online()
