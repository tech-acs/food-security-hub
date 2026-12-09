"""Integration check on real data: national food-price and affordability review (pilot workflow 1).

Usage: python scripts/pilot_price_workflow.py <analyst-email> <password> [base-url]
Creates a versioned analyst basket (clearly labelled as illustrative, not an official MEB), runs price change,
price pressure and affordability at one market, freezes an evidence pack and drafts a brief.
"""
import json
import sys

import httpx

email, pw = sys.argv[1], sys.argv[2]
BASE = sys.argv[3] if len(sys.argv) > 3 else "http://localhost:8000"
c = httpx.Client(base_url=BASE, timeout=120)
h = {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["token"]}


def ok(r):
    if r.status_code >= 400:
        sys.exit(f"{r.request.method} {r.request.url} -> {r.status_code} {r.text[:400]}")
    return r.json()


comms = {x["name"]: x["id"] for x in ok(c.get("/api/v1/commodities", params={"iso3": "ETH"}))}
market = next(m["id"] for m in ok(c.get("/api/v1/markets", params={"iso3": "ETH"})) if m["name"] == "Arba Minch")
basket = ok(c.post("/api/v1/baskets", headers=h, json={
    "basket_key": "eth-analyst-cereal-pulse", "name": "Illustrative analyst cereal-pulse basket", "iso3": "ETH",
    "kind": "analyst_illustrative", "basis": "other", "currency": "ETB", "owner_institution": "ECA (analyst test)",
    "source_reference": "Illustrative only; replace with an agreed national basket/MEB",
    "non_food_assumption": "Food items only; non-food needs excluded.",
    "items": [{"commodity_id": comms["Maize (white)"], "quantity": 15, "unit": "kg", "label": "maize"},
              {"commodity_id": comms["Wheat"], "quantity": 5, "unit": "kg", "label": "wheat"},
              {"commodity_id": comms["Beans (haricot)"], "quantity": 3, "unit": "kg", "label": "haricot beans"}]}))
runs = []
pc = ok(c.post("/api/v1/products/price_change/run", headers=h, json={
    "iso3": "ETH", "market_id": market, "commodity_id": comms["Maize (white)"], "price_type": "retail",
    "current_period": "2026-09-01", "reference_period": "2026-01-01"}))
runs.append(pc["id"])
pp = ok(c.post("/api/v1/products/price_pressure/run", headers=h, json={
    "iso3": "ETH", "market_id": market, "commodity_id": comms["Maize (white)"], "period": "2026-09-01"}))
runs.append(pp["id"])
af = ok(c.post("/api/v1/products/affordability/run-basket", headers=h, json={
    "basket_id": basket["id"], "market_id": market, "period": "2026-09-01"}))
runs += [af["basket_run_id"], af["purchasing_power_run_id"]]
print("price_change", pc["status"], (pc["outputs"] or {}).get("percent_change"))
print("price_pressure", pp["status"], (pp["outputs"] or {}).get("anomaly_pct"), pp["eligibility"]["checks"][0]["detail"])
print("basket", af["basket"]["eligible"], (af["basket"]["outputs"] or {}).get("basket_cost"))
print("purchasing_power", af["purchasing_power"]["eligible"], (af["purchasing_power"]["outputs"] or {}).get("labour_days_per_basket"))
pack = ok(c.post("/api/v1/evidence-packs", headers=h, json={"title": "ETH Arba Minch food prices, Sep 2026",
                                                           "product_run_ids": runs}))
brief = ok(c.post("/api/v1/briefs/draft", headers=h, json={
    "workflow": "price_affordability", "pack_id": pack["id"], "title": "Ethiopia: food-price review, Arba Minch, September 2026",
    "audience": "ECA technical team", "geography": {"iso3": ["ETH"], "market_id": market},
    "period": {"month": "2026-09"}}))
print("pack", pack["id"], pack["snapshot_hash"][:12], "| brief", brief["id"], brief["state"],
      "| claims", len(brief["claims"]), "| automated claim check passed:", brief["claim_check"]["passed"])
for sec in brief["sections"]:
    print(f"\n## {sec['heading']}\n{sec['body']}")
json.dump(brief, open("pilot_price_brief.json", "w"), indent=1, default=str)
