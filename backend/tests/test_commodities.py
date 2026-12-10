"""Commodity view: coverage per country (missing is not zero) and the matched-market year-on-year change."""
from tests.test_ingestion import HEADER, ingest, row


def test_commodity_overview_uses_matched_markets_and_lists_missing_countries(client):
    csv = (HEADER + row("2025-09-15", 1000, market_id="1") + row("2026-09-15", 1200, market_id="1")
           + row("2025-09-15", 1000, market_id="2") + row("2026-09-15", 1100, market_id="2")
           + row("2026-09-15", 5000, market_id="3")  # no year-earlier price: excluded from the change
           + row("2026-09-15", 300, unit="Day", commodity_id="900", name="Wage (casual labour)"))
    assert ingest(csv)["status"] == "succeeded"

    idx = client.get("/api/v1/commodity-overview").json()
    maize = next(c for c in idx if c["id"] == "wfp:67")
    assert maize["countries"] == 1 and maize["markets"] == 3

    r = client.get("/api/v1/commodity-overview/wfp:67")
    assert r.status_code == 200, r.text
    body = r.json()
    eth = next(c for c in body["countries"] if c["iso3"] == "ETH")
    assert eth["availability"] == "available" and eth["price_type"] == "retail"
    assert eth["yoy_change_pct"] == 15.0 and eth["yoy_matched_markets"] == 2 and eth["latest_markets"] == 3
    assert eth["latest_month"] == "2026-09-01"
    ken = next(c for c in body["countries"] if c["iso3"] == "KEN")
    assert ken["availability"] == "missing" and "yoy_change_pct" not in ken
    assert len(body["countries"]) == 54 and body["summary"]["countries_with_data"] == 1
    assert "not an accepted product run" in body["method"]
    assert client.get("/api/v1/commodity-overview/nope").status_code == 404
