"""Measure representative interactive API queries (median/p95 over N calls).
Usage: python scripts/bench.py [base] [n] [analyst-email] [password]   (credentials needed for product runs)"""
import statistics
import sys
import time

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
QUERIES = [
    ("health", "GET", "/health", None),
    ("country list (54)", "GET", "/api/v1/countries", None),
    ("country profile ETH", "GET", "/api/v1/countries/ETH/profile", None),
    ("availability matrix 54xN", "GET", "/api/v1/availability-matrix", None),
    ("observations page (ETH, 100)", "GET", "/api/v1/observations?iso3=ETH&page_size=100", None),
    ("series (Arba Minch maize)", "GET", "/api/v1/series?iso3=ETH&market_id=wfp:ETH:3657&commodity_id=wfp:67", None),
    ("price_change run (persisted)", "POST", "/api/v1/products/price_change/run",
     {"iso3": "ETH", "market_id": "wfp:ETH:3657", "commodity_id": "wfp:67", "price_type": "retail",
      "current_period": "2026-09-01", "reference_period": "2026-01-01"}),
    ("watch rules (public)", "GET", "/api/v1/watch/rules", None),
    ("climate summary ETH (public)", "GET", "/api/v1/climate/ETH/summary", None),
    ("publications list (public)", "GET", "/api/v1/publications", None),
    ("watch alerts page (analyst)", "GET", "/api/v1/watch/alerts?limit=50", None),
    ("review queue (reviewer+)", "GET", "/api/v1/review/queue", None),
    ("decision register summary (analyst)", "GET", "/api/v1/register/summary", None),
]
AUTH_ONLY = {"watch alerts page (analyst)", "review queue (reviewer+)", "decision register summary (analyst)"}
HEADERS = {}
with httpx.Client(base_url=BASE, timeout=60) as c:
    if len(sys.argv) > 4:
        tok = c.post("/api/v1/auth/login", json={"email": sys.argv[3], "password": sys.argv[4]}).json()["token"]
        HEADERS = {"Authorization": f"Bearer {tok}"}
    else:
        QUERIES = [q for q in QUERIES if q[1] == "GET" and q[0] not in AUTH_ONLY]
    print("| Query | first call ms | median ms | p95 ms | n |\n|---|---|---|---|---|")
    for name, m, path, body in QUERIES:
        t_cold = time.perf_counter()
        c.request(m, path, json=body, headers=HEADERS)  # warm (first call may fill caches)
        cold = (time.perf_counter() - t_cold) * 1000
        ts = []
        for _ in range(N):
            t0 = time.perf_counter()
            r = c.request(m, path, json=body, headers=HEADERS)
            ts.append((time.perf_counter() - t0) * 1000)
            r.raise_for_status()
        ts.sort()
        print(f"| {name} | {cold:.0f} | {statistics.median(ts):.0f} | {ts[int(0.95 * (len(ts) - 1))]:.0f} | {N} |")
