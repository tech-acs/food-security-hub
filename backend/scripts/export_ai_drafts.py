"""Export AI-assisted brief requests for review (read-only).

Signs in as an analyst, lists the briefs, and saves every brief's AI requests (proposal, claim check, usage) with
the brief version the request was made from. Nothing is changed: apart from the sign-in, all calls are GETs.

    python scripts/export_ai_drafts.py --email analyst@example.org
    python scripts/export_ai_drafts.py --email analyst@example.org --api http://localhost:8000

The password is read without echo (or from FSH_REVIEW_PASSWORD). The token is never printed or saved.
Output goes to data/ai-review/ at the repository root, which git ignores.
"""
import argparse
import getpass
import json
import os
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", default="https://fsh-api-d889.onrender.com", help="API base URL, without /api/v1")
    ap.add_argument("--email", default=os.environ.get("FSH_REVIEW_EMAIL"), help="analyst sign-in email")
    ap.add_argument("--out", default=None, help="output file (default data/ai-review/ai-requests_<time>.json)")
    a = ap.parse_args()
    if not a.email:
        ap.error("--email (or FSH_REVIEW_EMAIL) is required")
    password = os.environ.get("FSH_REVIEW_PASSWORD") or getpass.getpass("Password (not shown): ")

    with httpx.Client(base_url=a.api.rstrip("/") + "/api/v1", timeout=90) as c:
        r = c.post("/auth/login", json={"email": a.email, "password": password})
        if r.status_code != 200:
            print(f"Sign-in failed: HTTP {r.status_code} {r.text[:200]}")
            return 1
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        del password

        status = c.get("/ai/status").json()
        briefs, offset = [], 0
        while True:
            page = c.get("/briefs", params={"offset": offset, "limit": 200}).raise_for_status().json()
            briefs += page
            if len(page) < 200:
                break
            offset += 200

        out, versions = [], {}
        for b in briefs:
            reqs = c.get(f"/briefs/{b['id']}/ai", params={"limit": 100})
            if reqs.status_code != 200 or not reqs.json():
                continue
            for q in reqs.json():
                key = (b["id"], q["brief_version"])
                if key not in versions:
                    v = c.get(f"/briefs/{b['id']}", params={"version": q["brief_version"]})
                    versions[key] = v.json() if v.status_code == 200 else {"error": v.status_code}
                q["brief"] = {"id": b["id"], "title": b["title"], "workflow": b["workflow"], "state": b["state"]}
                out.append(q)

    dest = Path(a.out) if a.out else ROOT / "data" / "ai-review" / f"ai-requests_{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"exported_at": datetime.now(UTC).isoformat(), "api": a.api, "ai_status": status,
                                "requests": out,
                                "brief_versions": {f"{k[0]}@{k[1]}": v for k, v in versions.items()}},
                               ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    print(f"Briefs: {len(briefs)}; AI requests: {len(out)}")
    print("By task and status:", dict(Counter((q["task"], q["status"]) for q in out)))
    checked = [q for q in out if q.get("claim_check")]
    print(f"Claim check passed: {sum(bool(q['claim_check'].get('passed')) for q in checked)} of {len(checked)}")
    print(f"Applied as a brief version: {sum(bool(q.get('applied_version')) for q in out)}")
    print(f"Saved to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
