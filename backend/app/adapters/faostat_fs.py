"""FAOSTAT Suite of Food Security Indicators (FS) and Cost and Affordability of a Healthy Diet (CAHD), bulk files.

Both are public FAOSTAT bulk downloads (no token) and cover every member State (scope 'AFRICA').

FS (Africa file, wide format with a flag per value), loaded items:
- prevalence of undernourishment, SDG 2.1.1 (210041) and number undernourished (210011): FAO model estimates,
  3-year averages, stored over the 3-year window (period 2021-01-01..2023-12-31 for "2021-2023");
- prevalence (210091, 210401) and number (210081, 210071) of people in moderate or severe, and in severe, food
  insecurity, SDG 2.1.2 (FIES), 3-year averages, with FAO's confidence interval stored as uncertainty;
- the same four by sex, since 1.1.0 (item codes ending in M and F): the male and the female "adult population", as the file
  words it. They have their own indicator ids (`*_by_sex`, `attrs.group`), so a row for women or men is
  never read as the national figure; the two numbers do not add up to the national one, which counts children too;
- adult obesity, 18 years and older, prevalence (21042) and number (210420), since 1.1.0: WHO estimates that FAO
  republishes, one value per calendar year, without an interval in this file.
The FS copies of the JME child nutrition series are not loaded: the Hub takes child nutrition from the JME itself
(`unicef-jme-nutrition`) so the same figure never enters twice.

CAHD (all-areas normalized file, filtered to the 54 by M49): cost of a healthy diet in PPP dollars per person per
day (70040), and the share (7005) and number (7006) of people unable to afford it, annual, from the latest
release in the file (the release label is recorded).

FAO's "<2.5" (prevalence) and "<0.1" (millions) are stored as the threshold with the flag `below_threshold`:
read them as "below", never as the value. Flags: A official, X external organisation, E estimated; O and L are
missing, Q suppressed (stored as missing with the reason).
"""
import hashlib
import io
import json
import zipfile
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

INDEX = "https://bulks-faostat.fao.org/production/datasets_E.json"
FS_URL = "https://bulks-faostat.fao.org/production/Food_Security_Data_E_Africa.zip"
CAHD_URL = "https://bulks-faostat.fao.org/production/Cost_Affordability_Healthy_Diet_(CoAHD)_E_All_Data_(Normalized).zip"
M49_TO_ISO3 = {m49: iso3 for iso3, _, m49, *_ in COUNTRIES}
MISSING_FLAGS = {"O": "FAOSTAT flag O: missing value", "L": "FAOSTAT flag L: data exist but were not collected",
                 "Q": "FAOSTAT flag Q: value suppressed (not cleared for publication)"}
FLAG_NOTES = {"A": [], "X": ["external_organization_figure"], "E": ["fao_estimated"], "": ["no_flag"]}

# item code -> (indicator, standard unit, multiplier, evidence type)
FS_ITEMS = {
    "210041": ("undernourishment_prevalence", "% of population", 1, "modelled_estimate"),
    "210011": ("undernourished_people", "persons", 1e6, "modelled_estimate"),
    "210091": ("fies_moderate_severe_prevalence", "% of population", 1, "survey_estimate"),
    "210401": ("fies_severe_prevalence", "% of population", 1, "survey_estimate"),
    "210081": ("fies_moderate_severe_people", "persons", 1e6, "survey_estimate"),
    "210071": ("fies_severe_people", "persons", 1e6, "survey_estimate"),
    **{f"{code}{sex}": (f"{ind}_by_sex", unit, mult, "survey_estimate") for sex in ("M", "F") for code, ind, unit, mult in (
        ("210091", "fies_moderate_severe_prevalence", "% of adults of the sex", 1),
        ("210401", "fies_severe_prevalence", "% of adults of the sex", 1),
        ("210081", "fies_moderate_severe_people", "adults", 1e6),
        ("210071", "fies_severe_people", "adults", 1e6))},
    "21042": ("adult_obesity_prevalence", "% of adults 18 and older", 1, "modelled_estimate"),
    "210420": ("obese_adults", "adults 18 and older", 1e6, "modelled_estimate"),
}
FS_ANNUAL = {"21042", "210420"}  # one value per calendar year; every other item is a 3-year average
WHO_PROVIDER = "World Health Organization (WHO) estimates, republished by FAO"
FS_VALUE, FS_LOWER, FS_UPPER = {"6121", "6132"}, {"61211", "61321"}, {"61212", "61322"}
CAHD_ITEMS = {
    "70040": ("healthy_diet_cost_ppp", "PPP$ per person per day", 1),
    "7005": ("healthy_diet_unaffordable_pct", "% of population", 1),
    "7006": ("healthy_diet_unaffordable_people", "persons", 1e6),
}


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _dataset_update(code: str) -> str | None:
    try:
        idx = json.loads(fetch(INDEX, use_cache=False).content)
    except AcquisitionError:
        return None
    return next((d.get("DateUpdate") for d in idx["Datasets"]["Dataset"] if d["DatasetCode"] == code), None)


def _value(raw: str) -> tuple[float | None, bool]:
    """(value, below_threshold) for FAOSTAT cell text such as '20.6', '<2.5' or ''."""
    raw = (raw or "").strip()
    if not raw:
        return None, False
    if raw.startswith("<"):
        return float(raw[1:]), True
    return float(raw), False


def _acquire(url: str, code: str, label: str, page: str) -> Acquired:
    updated = _dataset_update(code)
    got = fetch(url)
    return Acquired(content=got.content, source_url=url, content_type=got.headers.get("content-type"),
                    release_label=f"FAOSTAT {label}, dataset update {updated}",
                    provider_modified_at=datetime.fromisoformat(updated) if updated else None,
                    license="CC BY 4.0 (FAO statistical databases)",
                    provider_metadata={"dataset_page": page, "dataset_update": updated,
                                       "dataset_source": "FAO Statistics Division"}, suffix=".zip")


def _obs(dataset_id, method_version, r, ind, unit, ev, release, attrs) -> dict:
    missing = r["value"] is None
    flags = FLAG_NOTES.get(r["flag"], [f"fao_flag_{r['flag']}"]) if not missing else []
    if r.get("below"):
        flags = flags + ["below_threshold"]
    return dict(
        record_key=_key(dataset_id, r["iso3"], r["item"], r["period"]),
        source_record_id=f"{r['iso3']}/{r['item']}/{r['period']}",
        original_provider="FAO (SOFI estimates from national data and FAO models)",
        upstream_key=f"{ind}:{r['iso3']}:{r['period']}", indicator_id=ind, evidence_type=ev, iso3=r["iso3"],
        geography_level="country", geography_label=r["iso3"], original_value=r["raw_value"],
        original_unit=r["unit"], value=None if missing else r["value"], unit=unit,
        transformation=r["transformation"], period_start=r["start"], period_end=r["end"],
        publication_date=release.provider_modified_at.date() if release.provider_modified_at else None,
        uncertainty=r.get("uncertainty"),
        availability="missing" if missing else "available",
        missing_reason=MISSING_FLAGS.get(r["flag"], "No value published") if missing else None,
        validation_status="provisional", quality_flags=flags, method_version=method_version,
        attrs={"fao_flag": r["flag"], "fao_item": r["item"], **attrs})


@register
class FaostatFoodSecurity:
    dataset_id = "faostat-bulk-fs"
    method_version = "faostat-fs/1.1.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every member State)", "Use --country AFRICA")
        return _acquire(FS_URL, "FS", "Suite of Food Security Indicators, Africa bulk",
                        "https://www.fao.org/faostat/en/#data/FS")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            z = zipfile.ZipFile(io.BytesIO(content))
            name = next(n for n in z.namelist() if n.endswith("_Africa.csv"))
            df = pd.read_csv(z.open(name), encoding="latin-1", dtype=str, keep_default_na=False)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"Bulk file unreadable: {e}")
        need = ["Area Code (M49)", "Item Code", "Item", "Element Code", "Unit"]
        periods = [c[1:] for c in df.columns if c.startswith("Y") and c[1:].isdigit() and len(c) == 9]
        years = [c[1:] for c in df.columns if c.startswith("Y") and c[1:].isdigit() and len(c) == 5]
        if [c for c in need if c not in df.columns] or not periods:
            return ParseResult([], [], structural_error="Schema change: expected columns or 3-year columns missing")
        cells: dict[tuple, dict] = {}
        issues = []
        for i, r in enumerate(df.to_dict("records"), start=2):
            item, elem = r["Item Code"].strip("'"), r["Element Code"].strip("'")
            if item not in FS_ITEMS:
                continue
            try:
                iso3 = M49_TO_ISO3.get(int(r["Area Code (M49)"].strip("'")))
            except ValueError:
                issues.append(Issue("error", "invalid_identifier", "non-numeric M49 code", f"line {i}"))
                continue
            if iso3 is None:
                continue
            role = "value" if elem in FS_VALUE else "lower" if elem in FS_LOWER else "upper" if elem in FS_UPPER else None
            if role is None:
                continue
            for p in years if item in FS_ANNUAL else periods:
                raw, flag = r.get(f"Y{p}", ""), r.get(f"Y{p}F", "")
                if raw == "" and flag == "":
                    continue
                try:
                    v, below = _value(raw)
                except ValueError:
                    issues.append(Issue("error", "non_numeric_value", f"'{raw}' for {p}", f"line {i}"))
                    continue
                if v is not None and v < 0:
                    issues.append(Issue("error", "negative_value", f"{v} for {p}", f"line {i}"))
                    continue
                c = cells.setdefault((iso3, item, p), {"iso3": iso3, "item": item, "period": p, "unit": r["Unit"],
                                                       "item_name": r["Item"]})
                c[role] = (v, below, flag, raw)
        rows = []
        for (iso3, item, p), c in sorted(cells.items()):
            if "value" not in c:
                continue
            v, below, flag, _raw = c["value"]
            ind, unit, mult, ev = FS_ITEMS[item]
            y0, y1 = int(p[:4]), int(p[-4:])
            unc = None
            if "lower" in c and "upper" in c and c["lower"][0] is not None and c["upper"][0] is not None:
                unc = {"lower_bound": c["lower"][0] * mult, "upper_bound": c["upper"][0] * mult,
                       "type": "confidence interval as published (FAOSTAT)"}
            rows.append({"iso3": iso3, "item": item, "period": p if item in FS_ANNUAL else f"{y0}-{y1}", "start": date(y0, 1, 1),
                         "end": date(y1, 12, 31), "value": None if v is None else v * mult, "below": below,
                         "flag": flag, "raw_value": v, "unit": c["unit"], "uncertainty": unc,
                         "transformation": ("x 1,000,000 (millions to persons)" if mult != 1 else "identity")
                         + ("; FAO '<' value stored as its threshold" if below else "")})
        return ParseResult(rows, issues, total_rows=len(df))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            ind, unit, _, ev = FS_ITEMS[r["item"]]
            if r["item"] in FS_ANNUAL:
                o = _obs(self.dataset_id, self.method_version, r, ind, unit, ev, release, {
                    "window": "calendar year", "age": "18 years and older"})
                out.append(o | {"original_provider": WHO_PROVIDER})
                continue
            sex = r["item"][-1] if r["item"][-1] in "MF" else None
            o = _obs(self.dataset_id, self.method_version, r, ind, unit, ev, release, {
                "window": f"3-year average {r['period']}",
                "sdg": "2.1.1" if r["item"] in ("210041", "210011") else "2.1.2 (FIES)",
                "interpretation": "Annual-scale structural indicator; not an acute food-insecurity phase.",
                **({"dimension": "sex", "group": sex} if sex else {})})
            # women and men are two figures: one lineage key for both would read as two sources of one figure
            out.append(o | {"upstream_key": f"{o['upstream_key']}:{sex}"} if sex else o)
        return out


@register
class FaostatHealthyDiet:
    dataset_id = "faostat-bulk-cahd"
    method_version = "faostat-cahd/1.0.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every member State)", "Use --country AFRICA")
        return _acquire(CAHD_URL, "CAHD", "Cost and Affordability of a Healthy Diet, all areas (normalized)",
                        "https://www.fao.org/faostat/en/#data/CAHD")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            z = zipfile.ZipFile(io.BytesIO(content))
            name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
            df = pd.read_csv(z.open(name), encoding="latin-1", dtype=str, keep_default_na=False)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"Bulk file unreadable: {e}")
        need = ["Area Code (M49)", "Item Code", "Year", "Release Code", "Release", "Unit", "Value", "Flag"]
        if [c for c in need if c not in df.columns]:
            return ParseResult([], [], structural_error=f"Schema change: missing {[c for c in need if c not in df.columns]}")
        df = df[df["Item Code"].isin(CAHD_ITEMS.keys())]
        latest = max(df["Release Code"], key=lambda c: (c[-4:], c)) if len(df) else None
        issues, rows = [], []
        for i, r in enumerate(df.to_dict("records"), start=2):
            if r["Release Code"] != latest:
                continue
            try:
                iso3 = M49_TO_ISO3.get(int(r["Area Code (M49)"].strip("'")))
                y = int(r["Year"])
                v, below = _value(r["Value"])
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if iso3 is None:
                continue
            ind, unit, mult = CAHD_ITEMS[r["Item Code"]]
            rows.append({"iso3": iso3, "item": r["Item Code"], "period": str(y), "start": date(y, 1, 1),
                         "end": date(y, 12, 31), "value": None if v is None else v * mult, "below": below,
                         "flag": r["Flag"], "raw_value": v, "unit": r["Unit"], "release": r["Release"],
                         "transformation": ("x 1,000,000 (millions to persons)" if mult != 1 else "identity")
                         + ("; FAO '<' value stored as its threshold" if below else "")})
        return ParseResult(rows, issues, total_rows=len(df))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            ind, unit, _ = CAHD_ITEMS[r["item"]]
            out.append(_obs(self.dataset_id, self.method_version, r, ind, unit, "modelled_estimate", release, {
                "fao_release": r["release"], "basket": "Healthy Diet Basket (FAO/World Bank)",
                "interpretation": "Cost of the least expensive locally available foods meeting the Healthy Diet "
                                  "Basket; affordability compares it with 52% of income (SOFI method)."}))
        return out
