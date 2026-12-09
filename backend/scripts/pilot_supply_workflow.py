"""Integration check on real data: regional supply and import-risk briefing (pilot workflow 2).

Usage: python scripts/pilot_supply_workflow.py <email> <password> [REC] [commodity] [year] [assume-zero-exports|strict] [base-url]
With 'assume-zero-exports' (default), a missing Comtrade export record is treated as zero exports; this is an explicit
analyst assumption that is stored on each run and printed in the brief's Assumptions section.
"""
import json
import sys

import httpx

email, pw = sys.argv[1], sys.argv[2]
REC = sys.argv[3] if len(sys.argv) > 3 else "IGAD"
COMM = sys.argv[4] if len(sys.argv) > 4 else "wheat"
YEAR = int(sys.argv[5]) if len(sys.argv) > 5 else 2023
ZERO_EXPORTS = (sys.argv[6] if len(sys.argv) > 6 else "assume-zero-exports") == "assume-zero-exports"
BASE = sys.argv[7] if len(sys.argv) > 7 else "http://localhost:8000"
c = httpx.Client(base_url=BASE, timeout=300)
h = {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["token"]}


def ok(r):
    if r.status_code >= 400:
        sys.exit(f"{r.request.method} {r.request.url} -> {r.status_code} {r.text[:400]}")
    return r.json()


reg = ok(c.post("/api/v1/workflows/supply-import-risk", headers=h, json={"rec": REC, "commodity": COMM, "year": YEAR,
                                                                        "assume_zero_exports_when_unreported": ZERO_EXPORTS}))
print(f"{REC} {COMM} {YEAR}: members {len(reg['members'])}, reporting imports {reg['regional']['members_reporting_imports']}")
print("not reported to UN Comtrade:", reg["reporting_gaps"], "| not yet acquired by the Hub:", reg["not_yet_acquired"])
for r in reg["rows"]:
    top = ", ".join(f"{p['partner_name']} {p['share_pct']}%" for p in r["top_partners"])
    print(f"  {r['iso3']}: imports {r['imports_t']} t | dependence {r['dependence_status']} {r['import_dependence_pct']} | "
          f"HHI {r['concentration_status']} {r['hhi']} {r['band'] or ''} | {top}")
runs = list(reg["product_run_ids"])
first = next((r for r in reg["rows"] if r["import_quantity_reported"]), None)  # scenario needs a quantity
if first:
    bill = ok(c.post("/api/v1/products/import_bill_sensitivity/run", headers=h, json={
        "iso3": first["iso3"], "commodity": COMM, "year": YEAR,
        "scenarios": [{"name": "world price +20%", "price_change_pct": 20},
                      {"name": "import volume +15%", "quantity_change_pct": 15}]}))
    print("import bill", first["iso3"], bill["status"], [x["bill_usd"] for x in (bill["outputs"] or {}).get("rows", [])])
    runs.append(bill["id"])
pack = ok(c.post("/api/v1/evidence-packs", headers=h, json={"title": f"{REC} {COMM} supply and import risk {YEAR}",
                                                           "product_run_ids": runs}))
brief = ok(c.post("/api/v1/briefs/draft", headers=h, json={
    "workflow": "supply_import_risk", "pack_id": pack["id"], "title": f"{REC}: {COMM} supply and import-risk briefing, {YEAR}",
    "audience": "REC secretariat technical staff", "geography": {"rec": REC, "members": reg["members"]},
    "period": {"year": YEAR}}))
print("pack", pack["id"], "| brief", brief["id"], brief["state"], "| claims", len(brief["claims"]),
      "| automated claim check passed:", brief["claim_check"]["passed"], brief["claim_check"]["problems"][:3])
for sec in brief["sections"][:3]:
    print(f"\n## {sec['heading']}\n{sec['body']}")
json.dump({"regional": reg, "brief": brief}, open("pilot_supply_brief.json", "w"), indent=1, default=str)
