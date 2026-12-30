"""How well NOAA's rainfall outlook did in the past, per country, season and lead (registry/data/nmme_skill.json).

The table is built offline (scripts/build_outlook_skill.py, rules fixed before scoring). Without it, every season reads
"not tested" and the forecast alert stays off.
"""
import json
from datetime import date
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "registry" / "data" / "nmme_skill.json"
SHOWN = ("status", "why", "rpss", "real_rpss", "roc", "real_roc", "years", "real_years", "area_pct")


@lru_cache(maxsize=1)
def table() -> dict | None:
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else None


def season_skill(iso3: str, lead: int, start: date) -> dict:
    """The score of the forecast issued `lead` months before a season starting in `start`'s month."""
    doc = table()
    r = ((doc or {}).get("countries", {}).get(iso3, {}).get(str(lead)) or {}).get(str(start.month))
    if r is None:
        return {"status": "not_tested", "why": "no_test"}
    return {k: r[k] for k in SHOWN if r.get(k) is not None}


def about() -> dict | None:
    """What the test covered, for the page and the rule."""
    doc = table()
    if doc is None:
        return None
    n = {s: sum(x[s] for x in doc["summary"].values()) for s in ("confirmed", "not_confirmed", "not_tested")}
    return {k: doc[k] for k in ("method", "built", "development", "real", "observations_to", "rules")} | {"seasons": n}


def any_confirmed() -> bool:
    a = about()
    return bool(a and a["seasons"]["confirmed"])
