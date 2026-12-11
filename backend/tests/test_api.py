"""API behaviour: 54 profiles, permissions, restricted data protection, persisted product runs."""
from datetime import date

from sqlalchemy import select, update

from app.db import session_scope
from app.models import Observation, User
from app.registry.countries import COUNTRIES, members_on
from app.security import hash_password
from tests.test_ingestion import BASE, ingest


def make_user(role, restricted=False):
    with session_scope() as s:
        s.add(User(email=f"{role}@test.local", name=role, role=role, password_hash=hash_password("pw-" + role),
                   can_access_restricted=restricted))


def token(client, role):
    r = client.post("/api/v1/auth/login", json={"email": f"{role}@test.local", "password": "pw-" + role})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_all_54_profiles_resolve_with_indicator_coverage(client):
    assert len(client.get("/api/v1/countries").json()) == 54
    for iso3, *_ in COUNTRIES:
        r = client.get(f"/api/v1/countries/{iso3}/profile")
        assert r.status_code == 200
        rows = r.json()["indicators"]
        assert rows and all(x["availability"] in ("available", "missing") for x in rows)
        assert all(x.get("missing_reason") for x in rows if x["availability"] == "missing")
    assert client.get("/api/v1/countries/FRA/profile").status_code == 404


def test_rec_membership_respects_dates_and_continental_count():
    assert "BFA" in members_on("ECOWAS", date(2024, 12, 31))
    assert "BFA" not in members_on("ECOWAS", date(2025, 6, 1))
    union = set().union(*(members_on(r, date(2026, 1, 1)) for r in
                          ["AMU", "CEN-SAD", "COMESA", "EAC", "ECCAS", "ECOWAS", "IGAD", "SADC"]))
    assert len(union) <= 54  # overlapping memberships never double-count countries


def test_login_rejects_bad_password(client):
    make_user("analyst")
    assert client.post("/api/v1/auth/login", json={"email": "analyst@test.local", "password": "x"}).status_code == 401


def test_role_enforcement_on_jobs(client):
    make_user("analyst")
    make_user("admin")
    assert client.get("/api/v1/ingestion/runs").status_code == 401
    assert client.get("/api/v1/ingestion/runs", headers=token(client, "analyst")).status_code == 200
    body = {"dataset_id": "wfp-hdx-food-prices", "countries": ["ETH"]}
    assert client.post("/api/v1/ingestion/run", json=body, headers=token(client, "analyst")).status_code == 403
    bad = {"dataset_id": "wfp-hdx-food-prices", "countries": ["FRA"]}
    assert client.post("/api/v1/ingestion/run", json=bad, headers=token(client, "admin")).status_code == 400


def test_restricted_observations_hidden_from_unauthorized(client):
    ingest(BASE)
    with session_scope() as s:
        oid = s.scalar(select(Observation.id).limit(1))
        s.execute(update(Observation).where(Observation.id == oid).values(restricted=True))
    make_user("analyst")
    make_user("reviewer", restricted=True)
    assert client.get(f"/api/v1/observations/{oid}").status_code == 404
    assert client.get(f"/api/v1/observations/{oid}", headers=token(client, "analyst")).status_code == 404
    assert client.get(f"/api/v1/observations/{oid}", headers=token(client, "reviewer")).status_code == 200
    public_ids = [x["id"] for x in client.get("/api/v1/observations?iso3=ETH").json()["items"]]
    assert oid not in public_ids


PC = {"iso3": "ETH", "market_id": "wfp:ETH:1", "commodity_id": "wfp:67", "price_type": "retail",
      "current_period": "2026-09-01", "reference_period": "2026-01-01"}


def test_anonymous_cannot_persist_product_runs(client):
    ingest(BASE)
    assert client.post("/api/v1/products/price_change/run", json=PC).status_code == 401
    assert client.post("/api/v1/workflows/supply-import-risk",
                       json={"rec": "IGAD", "commodity": "wheat", "year": 2023}).status_code == 401


def test_price_change_run_persisted_with_lineage(client):
    ingest(BASE)
    make_user("analyst")
    r = client.post("/api/v1/products/price_change/run", json=PC, headers=token(client, "analyst")).json()
    assert r["status"] == "accepted" and len(r["inputs"]) == 2
    again = client.get(f"/api/v1/products/runs/{r['id']}").json()
    assert again["outputs"] == r["outputs"]
    panel = client.get(f"/api/v1/observations/{r['inputs'][0]['observation_id']}").json()
    assert panel["source"]["checksum_sha256"] and panel["source"]["release_id"]
    assert panel["status"]["evidence_type"] == "observation"


def test_price_change_unit_mismatch_rejected_via_api(client):
    ingest(BASE)
    make_user("analyst")
    r = client.post("/api/v1/products/price_change/run", json=PC | {
        "reference_period": "2026-09-01", "reference_commodity_id": "wfp:900"}, headers=token(client, "analyst")).json()
    assert r["status"] == "ineligible" and r["outputs"] is None


def test_health(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["ai_enabled"] is False


def _afford(client, basket, period="2026-09-01"):
    make_user("analyst")
    return client.post("/api/v1/products/affordability/run", headers=token(client, "analyst"), json={
        "iso3": "ETH", "market_id": "wfp:ETH:1", "period": period, "basket_name": "test analyst basket",
        "basket": basket, "currency": "ETB"}).json()


def test_affordability_with_matched_wage(client):
    ingest(BASE)
    r = _afford(client, [{"commodity_id": "wfp:67", "quantity": 15, "unit": "kg"}])
    assert r["basket"]["eligible"] and r["basket"]["outputs"]["basket_cost"] == 1290.0
    pp = r["purchasing_power"]
    assert pp["eligible"] and pp["outputs"]["labour_days_per_basket"] == 4.3


def test_affordability_incomplete_basket_has_no_total_and_falls_back(client):
    ingest(BASE)
    r = _afford(client, [{"commodity_id": "wfp:67", "quantity": 15, "unit": "kg"},
                         {"commodity_id": "wfp:999", "quantity": 1, "unit": "L"}])
    assert not r["basket"]["eligible"] and "basket_cost" not in r["basket"]["outputs"]
    assert r["purchasing_power"]["fallback"] == "food_price_pressure_review"


def test_affordability_without_resource_blocks_language(client):
    ingest(BASE)
    r = _afford(client, [{"commodity_id": "wfp:67", "quantity": 15, "unit": "kg"}], period="2026-01-01")
    assert r["basket"]["eligible"]  # price evidence alone is fine for price pressure
    pp = r["purchasing_power"]
    assert not pp["eligible"] and pp["outputs"] is None and "not permitted" in pp["language_rule"]


def test_observation_total_is_capped_for_broad_filters(client, monkeypatch):
    from app.api import evidence
    ingest(BASE)
    full = client.get("/api/v1/observations?page_size=5").json()
    assert full["total_capped"] is False and full["total"] >= 3
    monkeypatch.setattr(evidence, "COUNT_CAP", 2)
    capped = client.get("/api/v1/observations?page_size=5").json()
    assert capped["total"] == 2 and capped["total_capped"] is True
    assert len(capped["items"]) == min(5, full["total"])
    # newest first, ties broken by id
    keys = [(x["period_start"], x["id"]) for x in full["items"]]
    assert [k[0] for k in keys] == sorted([k[0] for k in keys], reverse=True)

def test_observation_cursor_paging_matches_offset_order(client):
    """Walking next/prev cursors visits every row once, in the same order as the offset listing, ties included."""
    ingest(BASE)
    with session_scope() as s:  # copies sharing one period_start, so the id tie-break is exercised
        src = s.scalars(select(Observation)).first()
        cols = {c.key: getattr(src, c.key) for c in Observation.__table__.columns if c.key not in ("id", "created_at")}
        for i in range(4):
            s.add(Observation(**{**cols, "record_key": f"tie-{i}"}))
    full = [x["id"] for x in client.get("/api/v1/observations?page_size=500").json()["items"]]
    assert len(full) >= 7
    first = client.get("/api/v1/observations?page_size=2").json()
    assert first["prev_cursor"] is None and first["next_cursor"]
    pages, r = [first], first
    while r["next_cursor"]:
        r = client.get(f"/api/v1/observations?page_size=2&after={r['next_cursor']}").json()
        assert r["prev_cursor"]
        pages.append(r)
    assert [x["id"] for pg in pages for x in pg["items"]] == full
    # back from the last page to the first through prev cursors
    back, r = [pages[-1]], pages[-1]
    while r["prev_cursor"]:
        r = client.get(f"/api/v1/observations?page_size=2&before={r['prev_cursor']}").json()
        assert r["next_cursor"]
        back.append(r)
    assert [[x["id"] for x in pg["items"]] for pg in reversed(back)] == [[x["id"] for x in pg["items"]] for pg in pages]
    assert back[-1]["prev_cursor"] is None
    # same filters apply in cursor mode
    eth = client.get(f"/api/v1/observations?iso3=ETH&page_size=1&after={first['next_cursor']}").json()
    assert all(x["iso3"] == "ETH" for x in eth["items"])


def test_observation_cursor_rejects_bad_input(client):
    assert client.get("/api/v1/observations?after=not-a-cursor").status_code == 422
    assert client.get("/api/v1/observations?after=MjAyNi0wMS0wMQ&before=MjAyNi0wMS0wMQ").status_code == 422
