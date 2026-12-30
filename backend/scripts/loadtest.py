"""Many visitors at once: how the public pages' API calls hold up as the number of simultaneous users grows.

    python scripts/loadtest.py [base URL] [--users 5 20 50] [--seconds 15]

Each simulated visitor opens pages the way the website does (the calls of one page together, then a pause of one to three seconds
to read) and picks countries at random. Only public GET requests are made. Do not point it at production without agreeing a time:
it is a real load.
"""
import argparse
import asyncio
import random
import statistics
import time
from collections import Counter, defaultdict

import httpx

COUNTRIES = "ETH KEN NGA MLI SOM SDN TCD NER BFA MOZ MWI ZMB ZWE MDG COD CMR SEN GHA UGA TZA RWA".split()
PAGES = {
    "overview": ["/api/v1/overview", "/api/v1/countries"],
    "country": ["/api/v1/countries/{c}/profile", "/api/v1/climate/{c}/summary"],
    "food security": ["/api/v1/food-security/{c}/summary", "/api/v1/food-security/{c}/subnational"],
    "maps": ["/api/v1/climate/{c}/admin1-map"],
    "sources": ["/api/v1/sources", "/api/v1/availability-matrix"],
    "watch rules": ["/api/v1/watch/rules"],
    "prices": ["/api/v1/markets?iso3={c}"],
}


async def visitor(client: httpx.AsyncClient, stop: float, times: dict, bad: Counter, rng: random.Random) -> None:
    await asyncio.sleep(rng.random() * 2)
    while time.monotonic() < stop:
        page = rng.choice(list(PAGES))
        c = rng.choice(COUNTRIES)

        async def get(path):
            t0 = time.perf_counter()
            try:
                r = await client.get(path.format(c=c))
                if r.status_code >= 400:
                    bad[f"{r.status_code} {path}"] += 1
            except httpx.HTTPError as e:
                bad[f"{type(e).__name__} {path}"] += 1
            return time.perf_counter() - t0
        times[page].append(max(await asyncio.gather(*(get(p) for p in PAGES[page]))))
        await asyncio.sleep(1 + 2 * rng.random())


async def level(base: str, users: int, seconds: float) -> None:
    times, bad = defaultdict(list), Counter()
    limits = httpx.Limits(max_connections=users * 2)
    async with httpx.AsyncClient(base_url=base, timeout=60, limits=limits) as client:
        t0 = time.monotonic()
        await asyncio.gather(*(visitor(client, t0 + seconds, times, bad, random.Random(n)) for n in range(users)))
        took = time.monotonic() - t0
    every = sorted(t for v in times.values() for t in v)
    p95 = every[int(0.95 * (len(every) - 1))]
    worst = max(times, key=lambda k: statistics.median(times[k]))
    print(f"| {users} | {len(every)} | {len(every) / took:.1f} | {statistics.median(every):.2f} | {p95:.2f} | {every[-1]:.2f} | "
          f"{worst} ({statistics.median(times[worst]):.2f}) | {sum(bad.values())} |", flush=True)
    for k, n in bad.most_common(5):
        print("   ", n, k)


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", nargs="?", default="http://localhost:8000")
    ap.add_argument("--users", type=int, nargs="+", default=[5, 20, 50])
    ap.add_argument("--seconds", type=float, default=15)
    a = ap.parse_args()
    print("| Users | Pages | Pages/s | Median s | 95% under s | Slowest s | Slowest page (median s) | Errors |\n|---|---|---|---|---|---|---|---|")
    for n in a.users:
        await level(a.base, n, a.seconds)


if __name__ == "__main__":
    asyncio.run(main())
