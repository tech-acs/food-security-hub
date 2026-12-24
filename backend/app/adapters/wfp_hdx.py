"""WFP VAM market food prices, distributed per country on HDX (CC BY-IGO).

Resolution: HDX CKAN package_search (groups:<iso3>, organization:wfp) -> package 'wfp-food-prices-for-*'
-> the CSV resource named '* - Food Prices'. Release identity = resource id + last_modified + checksum.
"""
import calendar
import hashlib
import re
from array import array
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, CsvRecords, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.models import Commodity, Market
from app.pipeline.units import standardize_price

HDX_API = "https://data.humdata.org/api/3/action"
REQUIRED = ["date", "admin1", "admin2", "market", "market_id", "latitude", "longitude", "category", "commodity",
            "commodity_id", "unit", "priceflag", "pricetype", "currency", "price"]
ROW_ERROR_QUARANTINE_RATIO = 0.05


def _parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def record_key(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:40]


@register
class WfpHdxFoodPrices:
    dataset_id = "wfp-hdx-food-prices"
    method_version = "wfp-hdx/1.0.0"
    harmonize_batch = 2000
    _written: tuple[str | None, set[str]] = (None, set())  # (run, its markets and commodities); replaced per run

    def acquire(self, scope: str) -> Acquired:
        iso = scope.lower()
        search = fetch(f"{HDX_API}/package_search", use_cache=False,
                       params={"fq": f"groups:{iso} organization:wfp", "q": "food prices", "rows": 10})
        import json as _json
        results = _json.loads(search.content)["result"]["results"]
        pkg = next((p for p in results if p["name"].startswith("wfp-food-prices-for-")), None)
        if pkg is None:
            raise AcquisitionError(f"No WFP food-price dataset published on HDX for {scope}",
                                   "Record the country as 'missing' for market prices; check FPMA (P05) or national sources.",
                                   unavailable=True)
        res = next((r for r in pkg["resources"]
                    if r.get("format", "").upper() == "CSV" and "food prices" in r.get("name", "").lower()), None)
        if res is None:
            raise AcquisitionError(f"HDX package {pkg['name']} has no Food Prices CSV resource",
                                   "Inspect the HDX package; the provider may have restructured resources.")
        got = fetch(res["url"])
        return Acquired(
            content=got.content, source_url=res["url"], content_type=got.headers.get("content-type"),
            release_label=f"{pkg['name']} / resource {res['id']} / modified {res.get('last_modified')}",
            provider_modified_at=_parse_dt(res.get("last_modified")), license=pkg.get("license_title"),
            provider_metadata={"package": pkg["name"], "package_title": pkg.get("title"),
                               "dataset_source": pkg.get("dataset_source"), "resource_id": res["id"],
                               "dataset_page": f"https://data.humdata.org/dataset/{pkg['name']}",
                               "maintainer": pkg.get("maintainer"), "from_http_cache": got.from_cache},
            suffix=".csv",
        )

    def parse(self, content: bytes, scope: str) -> ParseResult:
        """Validates in one pass that keeps no rows; `rows` then reads the release again as it is harmonized. The
        largest country files (180,000 rows) do not fit the API host as Python objects."""
        issues: list[Issue] = []
        rejected: set[int] = set()
        seen: set[bytes] = set()
        series: dict[tuple, tuple[array, array]] = {}
        total = 0
        try:
            records = CsvRecords(content)
            missing = [c for c in REQUIRED if c not in records.columns]
            for i, r in records:
                total += 1
                if missing:
                    continue
                ref = f"line {i}"
                try:
                    d, price = _validate(r)
                    key = bytes.fromhex(_row_key(self.dataset_id, scope, r, d))
                    if key in seen:
                        raise RowError("duplicate_record", "Duplicate natural key within release")
                except RowError as e:
                    issues.append(Issue("error", e.rule, str(e), ref, r))
                    rejected.add(i)
                    continue
                seen.add(key)
                if _coordinates(r)[2]:
                    issues.append(Issue("warning", "geography_out_of_africa", "Coordinates outside Africa bbox", ref))
                if price == 0:
                    issues.append(Issue("warning", "zero_value", "Zero price retained as reported", ref))
                lines, prices = series.setdefault(
                    (r["market_id"], r["commodity_id"], r["unit"], r["pricetype"], r["currency"]),
                    (array("l"), array("d")))
                lines.append(i)
                prices.append(price)
        except ValueError as e:  # pandas parser, empty-file and decoding errors are all ValueErrors
            return ParseResult([], [], structural_error=f"CSV could not be parsed: {e}")
        if missing:
            return ParseResult([], [], structural_error=f"Schema change: missing columns {missing}", total_rows=total)
        outliers = _outlier_lines(series, issues)
        return ParseResult(PriceRows(records, self.dataset_id, scope, rejected, outliers, len(seen)), issues,
                           total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        markets: dict[str, dict] = {}
        commodities: dict[str, dict] = {}
        out = []
        for r in rows:
            mid, cid = f"wfp:{scope}:{r['market_id']}", f"wfp:{r['commodity_id']}"
            markets.setdefault(mid, dict(id=mid, iso3=scope, name=r["market"], admin1=r["admin1"] or None,
                                         admin2=r["admin2"] or None, latitude=r["_lat"], longitude=r["_lon"],
                                         source_system="wfp", source_code=r["market_id"]))
            commodities.setdefault(cid, dict(id=cid, name=r["commodity"], category=r["category"] or None,
                                             source_system="wfp", source_code=r["commodity_id"]))
            unit = r["unit"].strip()
            if unit.upper() == "DAY" or r["commodity"].lower().startswith("wage"):
                indicator = "wage_rate"
            elif unit.upper() in {"USD/LCU", "LCU/USD"}:
                indicator = "exchange_rate"
            else:
                indicator = "market_price"
            value, std_unit, note = standardize_price(r["_price"], unit, r["currency"])
            flags = list(r["_flags"])
            pflag = r["priceflag"]
            evidence_type = "forecast" if "forecast" in pflag else "observation"
            if "aggregate" in pflag:
                flags.append("wfp_aggregate")
            if indicator == "exchange_rate":
                std_unit = f"{r['currency']} per USD"
                note = f"reported as '{unit}'; interpreted as local currency units per USD (verify direction)"
                flags.append("direction_assumed")
            d = r["_date"]
            missing_reason = None if value is not None else note
            out.append(dict(
                record_key=r["_key"], source_record_id=f"{r['market_id']}/{r['commodity_id']}/{d.isoformat()}",
                original_provider=(release.provider_metadata or {}).get("dataset_source") or "WFP VAM",
                upstream_key=f"price:{scope}:{_norm(r['market'])}:{_norm(r['commodity'])}:{r['pricetype'].lower()}:"
                             f"{d:%Y-%m}",
                indicator_id=indicator, evidence_type=evidence_type, iso3=scope, geography_level="market",
                geography_label=" / ".join(x for x in (r["admin1"], r["admin2"], r["market"]) if x),
                market_id=mid, commodity_id=cid, price_type=r["pricetype"].lower() or None, currency=r["currency"],
                original_value=r["_price"], original_unit=unit, value=value, unit=std_unit, transformation=note,
                period_start=d.replace(day=1), period_end=d.replace(day=calendar.monthrange(d.year, d.month)[1]),
                publication_date=release.provider_modified_at.date() if release.provider_modified_at else None,
                availability="available" if value is not None else "missing", missing_reason=missing_reason,
                validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                attrs={"priceflag": pflag, "reported_date": d.isoformat(), "usdprice": _float(r.get("usdprice")),
                       "category": r["category"], "source_line": r["_line"]},
            ))
        # The first row of a release names its market and commodity, across batches too.
        if self._written[0] != run.id:
            self._written = (run.id, set())
        written = self._written[1]
        for model, items in ((Market, markets), (Commodity, commodities)):
            _upsert_many(s, model, {k: v for k, v in items.items() if k not in written})
            written.update(items)
        return out


def _float(v) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


class RowError(ValueError):
    def __init__(self, rule: str, message: str):
        super().__init__(message)
        self.rule = rule


def _validate(r: dict) -> tuple[date, float]:
    """The row's date and price, or a RowError naming the first rule it breaks."""
    try:
        d = date.fromisoformat(r["date"][:10])
    except ValueError:
        raise RowError("invalid_date", f"Unparseable date '{r['date']}'") from None
    try:
        price = float(r["price"])
    except ValueError:
        raise RowError("non_numeric_value", f"Non-numeric price '{r['price']}'") from None
    if price < 0:
        raise RowError("negative_value", f"Negative price {price}")
    if not r["market_id"] or not r["commodity_id"]:
        raise RowError("missing_identifier", "market_id or commodity_id missing")
    if not re.fullmatch(r"[A-Z]{3}", r["currency"] or ""):
        raise RowError("invalid_currency", f"Currency '{r['currency']}' is not ISO 4217")
    if not r["unit"]:
        raise RowError("missing_unit", "Unit missing")
    return d, price


def _row_key(dataset_id: str, scope: str, r: dict, d: date) -> str:
    return record_key(dataset_id, scope, r["market_id"], r["commodity_id"], r["unit"], r["pricetype"], r["currency"],
                      r["priceflag"], d.isoformat())


def _coordinates(r: dict) -> tuple[float | None, float | None, bool]:
    """(latitude, longitude, rejected): both are dropped when either falls outside Africa."""
    lat, lon = _float(r["latitude"]), _float(r["longitude"])
    if lat is not None and not (-40 <= lat <= 40) or lon is not None and not (-30 <= lon <= 60):
        return None, None, True
    return lat, lon, False


class PriceRows:
    """The accepted rows of a price release, read from the file again on each iteration."""

    def __init__(self, records: CsvRecords, dataset_id: str, scope: str, rejected: set[int], outliers: set[int],
                 size: int):
        self._records, self._dataset_id, self._scope = records, dataset_id, scope
        self._rejected, self._outliers, self._size = rejected, outliers, size

    def __len__(self) -> int:
        return self._size

    def __iter__(self):
        for i, r in self._records:
            if i in self._rejected:
                continue
            d, price = _validate(r)
            lat, lon, out_of_africa = _coordinates(r)
            flags = [f for f, on in (("coordinates_rejected", out_of_africa), ("zero_value_reported", price == 0),
                                     ("range_outlier", i in self._outliers)) if on]
            yield dict(r, _date=d, _price=price, _lat=lat, _lon=lon, _flags=flags,
                       _key=_row_key(self._dataset_id, self._scope, r, d), _line=i)


def _outlier_lines(series: dict[tuple, tuple[array, array]], issues: list[Issue], factor: float = 20.0) -> set[int]:
    """Expected-range check: flag (never drop) values >factor x or <1/factor x the series median."""
    out = set()
    for lines, prices in series.values():
        vals = sorted(p for p in prices if p > 0)
        if len(vals) < 6:
            continue
        med = vals[len(vals) // 2]
        for line, p in zip(lines, prices):
            if p > 0 and (p > med * factor or p < med / factor):
                out.add(line)
                issues.append(Issue("warning", "range_outlier",
                                    f"Value {p} is >{factor:g}x from series median {med}", f"line {line}"))
    return out


def _upsert_many(s: Session, model, items: dict[str, dict]) -> None:
    for oid, vals in items.items():
        obj = s.get(model, oid)
        if obj is None:
            s.add(model(**vals))
        else:
            for k, v in vals.items():
                if v is not None:
                    setattr(obj, k, v)
    s.flush()
