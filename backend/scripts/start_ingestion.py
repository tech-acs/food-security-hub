"""Start an ingestion on a running API as an administrator, and wait for its result.

Used for a source's first load in production: the scheduler only refreshes scopes that have loaded before.

    python scripts/start_ingestion.py --email admin@example.org --dataset fsnwg-cadre-harmonise --scope AFRICA

The password is read without echo (or from FSH_REVIEW_PASSWORD). The token is never printed or saved.
"""
import argparse
import getpass
import os
import sys
import time

import httpx

FINISHED = ("succeeded", "no_change", "partial", "failed", "quarantined", "unavailable", "skipped")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", default="https://fsh-api-d889.onrender.com", help="API base URL, without /api/v1")
    ap.add_argument("--email", default=os.environ.get("FSH_REVIEW_EMAIL"), help="administrator sign-in email")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--scope", action="append", required=True, help="ISO3 code or AFRICA; repeat for several")
    ap.add_argument("--wait-minutes", type=float, default=15)
    a = ap.parse_args()
    if not a.email:
        ap.error("--email (or FSH_REVIEW_EMAIL) is required")
    password = os.environ.get("FSH_REVIEW_PASSWORD") or getpass.getpass("Password (not shown): ")

    with httpx.Client(base_url=a.api.rstrip("/") + "/api/v1", timeout=90) as c:
        r = c.post("/auth/login", json={"email": a.email, "password": password})
        del password
        if r.status_code != 200:
            print(f"Sign-in failed: HTTP {r.status_code} {r.text[:200]}")
            return 1
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        before = {x["id"] for x in c.get("/ingestion/runs", params={"dataset_id": a.dataset, "limit": 50}).json()}
        r = c.post("/ingestion/run", json={"dataset_id": a.dataset, "countries": a.scope})
        if r.status_code != 202:
            print(f"Not started: HTTP {r.status_code} {r.text[:300]}")
            return 1
        print(f"Started {a.dataset} for {', '.join(a.scope)}; waiting for the result...")
        deadline = time.monotonic() + a.wait_minutes * 60
        while time.monotonic() < deadline:
            time.sleep(10)
            runs = [x for x in c.get("/ingestion/runs", params={"dataset_id": a.dataset, "limit": 50}).json()
                    if x["id"] not in before]
            done = [x for x in runs if x["status"] in FINISHED]
            if len(done) >= len(a.scope):
                for x in done:
                    st = x.get("stats") or {}
                    print(f"{x['scope']}: {x['status']} - inserted {st.get('inserted')}, revised {st.get('revised')}, "
                          f"unchanged {st.get('unchanged')}, row errors {st.get('row_errors')}")
                    if x.get("error"):
                        print(f"  error: {x['error'][:300]}\n  next step: {x.get('next_step')}")
                return 0 if all(x["status"] in ("succeeded", "no_change") for x in done) else 2
        print("Still running after the wait; check Operations > Ingestion runs on the site.")
        return 3


if __name__ == "__main__":
    sys.exit(main())
