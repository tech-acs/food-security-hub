"""World Bank Real Time Food Prices: a monthly national food price index and its yearly change (P11, CC BY 4.0, no key).

Source: World Bank Development Economics Data Group, on HDX: one CSV a year for every country in the programme. The World
Bank combines prices collected at markets (WFP, FAO, statistical offices) with machine-learning estimates where a price is
missing, so these are estimates, not observed prices, and past months are revised.

What is kept: only the "Market Average" row of each country and month (the World Bank's national average over its markets),
and of it only the closing value of the food price index and its change over 12 months. Prices of single foods are not
taken: observed ones come from WFP. DR Congo has two such rows a month (September 2026 file): the one with more recent price
coverage is kept and flagged `two_national_rows`. The files are 40 to 60 MB: they are read line by line from disk.
"""
import csv
import io
import json
import tempfile
from calendar import monthrange
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.adapters import chirps3, raster_grid
from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
PACKAGE = "global-real-time-food-prices"
PAGE = f"https://data.humdata.org/dataset/{PACKAGE}"
NATIONAL = "Market Average"
FIELDS = {"ISO3": "iso3", "DATES": "month", "currency": "currency", "last_survey_point": "last_survey", "data_coverage_recent": "coverage_recent",
          "index_confidence_score": "confidence", "c_food_price_index": "index", "inflation_food_price_index": "inflation"}
YEARS_FIRST, YEARS_AFTER = 4, 2  # files read at the first load, and afterwards (recent months are revised)
INDICATORS = {"food_price_index_estimated": ("index", "index"), "food_price_inflation_estimated": ("inflation", "% change on a year earlier")}


def national_rows(lines, name: str):
    """The national rows of one yearly file, as dictionaries with the columns the Hub keeps."""
    r = csv.reader(lines)
    head = [h.lstrip("\ufeff") for h in next(r, [])]
    missing = [c for c in (*FIELDS, "mkt_name") if c not in head]
    if missing:
        raise AcquisitionError(f"{name} lacks the columns {missing}", f"The World Bank may have changed the layout: see {PAGE}.")
    at, market, iso = {FIELDS[c]: head.index(c) for c in FIELDS}, head.index("mkt_name"), head.index("ISO3")
    for row in r:
        if len(row) == len(head) and row[market] == NATIONAL and row[iso] in ISO3:
            yield {k: row[i].strip() for k, i in at.items()}


def read_year(url: str, name: str) -> list[dict]:
    """The national rows of one yearly file. It is fetched to disk first, so that a dropped connection resumes."""
    with tempfile.TemporaryDirectory(prefix="rtfp_") as tmp:
        path = Path(tmp) / "year.csv"
        raster_grid.download(url, path)
        with path.open(encoding="utf-8", newline="") as f:
            return list(national_rows(f, name))


@register
class RealTimeFoodPrices:
    dataset_id = "wb-rtfp-national"
    method_version = "wb-rtfp-national/1.0.0"
    scope_kind = "AFRICA"

    def years(self) -> int:
        from sqlalchemy import select

        from app.db import session_scope
        from app.models import Observation
        with session_scope() as s:
            return YEARS_AFTER if s.scalar(select(Observation.id).where(Observation.dataset_id == self.dataset_id).limit(1)) else YEARS_FIRST

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (each file covers every country)", "Use --country AFRICA")
        pkg = json.loads(fetch("https://data.humdata.org/api/3/action/package_show", params={"id": PACKAGE}, use_cache=False).content)["result"]
        files = {}
        for r in pkg["resources"]:
            stem = r["url"].rsplit("/", 1)[-1].removesuffix(".csv")
            if stem.startswith("global_food_") and stem[-4:].isdigit():
                files[int(stem[-4:])] = r
        if not files:
            raise AcquisitionError("The package holds no yearly food price file", f"See {PAGE}.")
        chosen = sorted(files)[-self.years():]
        buf = io.StringIO()
        w = csv.DictWriter(buf, list(FIELDS.values()), lineterminator="\n")
        w.writeheader()
        for y in chosen:
            w.writerows(read_year(files[y]["url"], files[y]["name"]))
        modified = max(files[y].get("last_modified") or "" for y in chosen)
        return Acquired(
            content=buf.getvalue().encode(), source_url=PAGE, content_type="text/csv",
            release_label=f"Real Time Food Prices {chosen[0]}-{chosen[-1]} / modified {modified[:10]}",
            provider_modified_at=datetime.fromisoformat(modified).replace(tzinfo=UTC) if modified else None, license=pkg.get("license_title"),
            provider_metadata={"dataset_page": PAGE, "files": [files[y]["url"] for y in chosen],
                               "kept": f"rows named '{NATIONAL}' of the 54 member States"}, suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows = list(csv.DictReader(io.StringIO(content.decode())))
        if not rows or not set(FIELDS.values()) <= set(rows[0]):
            return ParseResult([], [], structural_error="No national rows, or a column is missing")
        best, issues = {}, []
        for i, r in enumerate(rows, start=2):
            try:
                row = r | {"month": date.fromisoformat(r["month"])} | {k: float(r[k]) if r[k] else None
                                                                     for k in ("index", "inflation", "coverage_recent", "confidence")}
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if row["index"] is None:
                continue  # a month without an estimate
            if row["index"] <= 0 or (row["inflation"] is not None and row["inflation"] < -100):
                issues.append(Issue("error", "out_of_range", f"index {r['index']}, change {r['inflation']}", f"line {i}"))
            else:
                seen = best.get((row["iso3"], row["month"]))
                if seen:
                    row, other = (row, seen) if (row["coverage_recent"] or 0) > (seen["coverage_recent"] or 0) else (seen, row)
                    row["other_index"] = other["index"]
                best[row["iso3"], row["month"]] = row
        out = list(best.values())
        return ParseResult(out, issues, total_rows=len(rows))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            start = r["month"].replace(day=1)
            end = date(start.year, start.month, monthrange(start.year, start.month)[1])
            for ind, (col, unit) in INDICATORS.items():
                if r[col] is None:
                    continue
                key = (f"{start:%Y-%m}", col)
                out.append(dict(
                    record_key=chirps3._key(self.dataset_id, r["iso3"], *key), source_record_id=f"{r['iso3']}/" + "/".join(key),
                    upstream_key=f"rtfp:{r['iso3']}:" + ":".join(key), indicator_id=ind,
                    original_provider="World Bank, Real Time Food Prices (WFP, FAO and national market prices)", evidence_type="modelled_estimate",
                    iso3=r["iso3"], geography_level="national", period_start=start, period_end=end, original_value=r[col], original_unit=unit,
                    value=round(r[col], 4), unit=unit, transformation="none", availability="available", validation_status="provisional",
                    method_version=self.method_version, quality_flags=["two_national_rows"] if "other_index" in r else [],
                    attrs={"currency": r["currency"], "last_survey": r["last_survey"], "coverage_recent_pct": r["coverage_recent"],
                           "confidence": r["confidence"], "series": NATIONAL} | ({"other_index": r["other_index"]} if "other_index" in r else {})))
        return out
