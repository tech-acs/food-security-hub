"""Kept public answers: reused while nothing was loaded, never after, and the same with or without compression."""
import json
from datetime import UTC, datetime

import pytest

from app.config import get_settings
from app.db import session_scope
from app.models import IngestionRun
from app.services import food_security, public_cache
from app.services import subnational as sn

URL = "/api/v1/food-security/KEN/subnational"


@pytest.fixture()
def counted(monkeypatch):
    monkeypatch.setattr(get_settings(), "public_cache_seconds", 600)
    public_cache.clear()
    calls = []

    def fake(db, iso3):
        calls.append(iso3)
        return {"iso3": iso3, "call": len(calls), "text": "é" * 2000}
    monkeypatch.setattr(sn, "subnational", fake)
    yield calls
    public_cache.clear()


def test_an_answer_is_reused_until_a_source_is_loaded(client, counted):
    first = client.get(URL).json()
    assert client.get(URL).json() == first and len(counted) == 1
    assert client.get(URL.replace("KEN", "ETH")).json()["iso3"] == "ETH" and len(counted) == 2
    with session_scope() as s:
        s.add(IngestionRun(dataset_id="wfp-hdx-food-prices", scope="AFRICA", status="running"))
    assert client.get(URL).json()["call"] == 3  # a load began
    assert client.get(URL).json()["call"] == 3
    with session_scope() as s:
        s.query(IngestionRun).one().finished_at = datetime.now(UTC)
    assert client.get(URL).json()["call"] == 4  # and ended


def test_an_old_answer_is_made_again(client, counted, monkeypatch):
    client.get(URL)
    monkeypatch.setattr(public_cache.time, "monotonic", lambda t=public_cache.time.monotonic(): t + 601)
    client.get(URL)
    assert len(counted) == 2


def test_plain_and_compressed_readers_get_the_same(client, counted):
    a = client.get(URL, headers={"Accept-Encoding": "gzip"})
    b = client.get(URL, headers={"Accept-Encoding": "identity"})
    assert a.headers["content-encoding"] == "gzip" and "content-encoding" not in b.headers
    assert a.json() == b.json() == json.loads(b.content) and len(counted) == 1


def test_kept_answers_stay_within_their_memory_limit(client, counted, monkeypatch):
    monkeypatch.setattr(public_cache, "MAX_BYTES", 1)
    client.get(URL)
    assert client.get(URL).status_code == 200 and len(counted) == 2 and not public_cache._kept


def test_an_unknown_country_is_refused_and_not_kept(client, counted):
    assert client.get(URL.replace("KEN", "FRA")).status_code == 404
    assert not public_cache._kept


def test_errors_are_not_kept(client, counted, monkeypatch):
    assert client.get("/api/v1/food-security/KEN/summary?group=nope").status_code == 404
    monkeypatch.setattr(food_security, "country_summary", lambda *a, **k: {"ok": True})
    assert client.get("/api/v1/food-security/KEN/summary").json() == {"ok": True}


def test_many_at_once_make_the_answer_once(client, counted, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor

    def slow(db, iso3):
        counted.append(iso3)
        time.sleep(0.3)
        return {"iso3": iso3}
    monkeypatch.setattr(sn, "subnational", slow)
    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(lambda _: client.get(URL).json(), range(6)))
    assert got == [{"iso3": "KEN"}] * 6 and len(counted) == 1 and not public_cache._making


def test_signed_in_accounts_never_use_the_kept_table(client, counted, monkeypatch):
    from app.api import reference
    from app.main import app
    from app.models.common import Role
    from app.security import Principal, current_principal
    asked = []
    monkeypatch.setattr(reference, "_availability_matrix",
                        lambda db, p, module: asked.append(p.is_authenticated) or {"n": len(asked)})
    url = "/api/v1/availability-matrix"
    assert client.get(url).json() == client.get(url).json() == {"n": 1}
    app.dependency_overrides[current_principal] = lambda: Principal(id="u1", role=Role.analyst, name="A")
    try:
        assert [client.get(url).json()["n"] for _ in range(2)] == [2, 3]
    finally:
        app.dependency_overrides.pop(current_principal)
    assert asked == [False, True, True] and client.get(url).json() == {"n": 1}
