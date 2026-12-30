"""Isolated test database (separate Postgres database `fsh_test`); synthetic fixtures live only here."""
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

os.environ.setdefault("FSH_ENV", "test")
os.environ.setdefault("FSH_PUBLIC_CACHE_SECONDS", "0")  # tests change rows directly; test_public_cache turns it on
os.environ.setdefault("FSH_SECRET_KEY", "test-secret-key-not-for-use-anywhere-else-000")

from app.config import get_settings  # noqa: E402
from app.db import Base, set_engine, session_scope  # noqa: E402
import app.models  # noqa: E402,F401
from app.registry.seed import seed_reference  # noqa: E402

TEST_URL = os.environ.get("FSH_TEST_DATABASE_URL") or str(
    make_url(get_settings().database_url).set(database="fsh_test").render_as_string(hide_password=False))


@pytest.fixture(scope="session")
def engine(tmp_path_factory):
    admin = create_engine(make_url(TEST_URL).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.scalar(text("select 1 from pg_database where datname='fsh_test'")):
            c.execute(text("create database fsh_test"))
    admin.dispose()
    eng = create_engine(TEST_URL)
    settings = get_settings()
    settings.object_store_dir = tmp_path_factory.mktemp("objects")
    settings.http_cache_dir = tmp_path_factory.mktemp("cache")
    set_engine(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def db(engine):
    from app.services import coverage
    with engine.begin() as c:
        c.exec_driver_sql(coverage.DROP_SQL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        coverage.create(c)
    with session_scope() as s:
        seed_reference(s)
    yield engine


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


class RealMailAttempted(BaseException):
    """BaseException on purpose: a sender ending in `except Exception` cannot swallow it, so no test can deliver
    real mail, even through a background task."""


@pytest.fixture(autouse=True)
def _no_real_mail(monkeypatch):
    import smtplib

    def refuse(*a, **k):
        raise RealMailAttempted("a test tried to open a real SMTP connection")
    monkeypatch.setattr(smtplib, "SMTP", refuse)
    monkeypatch.setattr(smtplib, "SMTP_SSL", refuse)


@pytest.fixture()
def outbox(monkeypatch):
    """Configure email and capture what would be delivered."""
    from app.services import mailer
    sent = []
    cfg = get_settings()
    monkeypatch.setattr(cfg, "smtp_host", "smtp.test.invalid")
    monkeypatch.setattr(cfg, "smtp_from", "Hub <no-reply@test.invalid>")
    monkeypatch.setattr(mailer, "_deliver", lambda msg: sent.append(msg))
    return sent
