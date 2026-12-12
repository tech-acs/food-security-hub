"""UNICEF/WHO/World Bank Joint Malnutrition Estimates (UNICEF SDMX) and UNHCR population statistics.

JME (scope 'AFRICA'): national totals (both sexes, all ages 0-59 months, no disaggregation) for
- survey estimates: stunting (NT_ANT_HAZ_NE2), wasting (NT_ANT_WHZ_NE2), overweight (NT_ANT_WHZ_PO2), each with
  its survey name, confidence bounds and reanalysis status; stored as `survey_estimate`;
- JME country-level modelled series: stunting and overweight (`*_MOD`; there is no modelled wasting series);
  stored as `modelled_estimate` under separate indicator ids so modelled and survey values are never mixed.
Prevalences are percentages of children under five; they are not food-insecurity prevalence.

UNHCR (scope 'AFRICA'): stocks hosted in each country of asylum (refugees, asylum-seekers, IDPs of concern to
UNHCR, stateless). Requests always use `cf_type=ISO`: UNHCR's own codes differ from ISO3 (e.g. Chad = CHD).
"""
import hashlib
import io
import json
from datetime import date, datetime

import pandas as pd
from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

AFRICA = [c[0] for c in COUNTRIES]


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _require_africa(scope: str) -> None:
    if scope != "AFRICA":
        raise AcquisitionError("Scope must be 'AFRICA' (one bounded request covers all 54 member States)",
                               "Use --country AFRICA")


# ------------------------------------------------------------------ UNICEF JME
SDMX = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,NUTRITION,1.0/"
JME_INDICATORS = {
    "NT_ANT_HAZ_NE2": ("stunting_prevalence", "survey_estimate"),
    "NT_ANT_WHZ_NE2": ("wasting_prevalence", "survey_estimate"),
    "NT_ANT_WHZ_PO2": ("overweight_prevalence", "survey_estimate"),
    "NT_ANT_HAZ_NE2_MOD": ("stunting_prevalence_modelled", "modelled_estimate"),
    "NT_ANT_WHZ_PO2_MOD": ("overweight_prevalence_modelled", "modelled_estimate"),
}
OBS_STATUS = {"RA": "reanalysed", "RP": "reported", "ER": "external_reanalysis", "AD": "adjusted", "U": "low_reliability"}
JME_REQUIRED = ["REF_AREA", "INDICATOR", "SEX", "TIME_PERIOD", "OBS_VALUE"]


@register
class UnicefJme:
    dataset_id = "unicef-jme-nutrition"
    scope_kind = "AFRICA"
    method_version = "unicef-jme/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        parts = []
        for codes, tail in ((["NT_ANT_HAZ_NE2", "NT_ANT_WHZ_NE2", "NT_ANT_WHZ_PO2"], "._T._T._T._T._T._T"),
                            (["NT_ANT_HAZ_NE2_MOD", "NT_ANT_WHZ_PO2_MOD"], "._T")):
            url = f"{SDMX}{'+'.join(AFRICA)}.{'+'.join(codes)}{tail}"
            got = fetch(url, params={"format": "csv", "startPeriod": "2000"}, use_cache=False)
            parts.append({"url": url, "csv": got.content.decode("utf-8-sig")})
        body = json.dumps(parts, sort_keys=True).encode()
        return Acquired(content=body, source_url=SDMX, content_type="application/json",
                        release_label="UNICEF SDMX NUTRITION dataflow (JME), retrieved " + date.today().isoformat(),
                        provider_modified_at=None, license="CC BY 3.0 IGO (per HDX mirror; confirm on UNICEF site)",
                        provider_metadata={"dataset_page": "https://data.unicef.org/resources/jme/",
                                           "dataset_source": "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
                                           "requests": [p["url"] for p in parts]}, suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            parts = json.loads(content)
            frames = [pd.read_csv(io.StringIO(p["csv"]), dtype=str, keep_default_na=False) for p in parts]
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"SDMX CSV unreadable: {e}")
        rows, issues, total = [], [], 0
        for df in frames:
            total += len(df)
            missing = [c for c in JME_REQUIRED if c not in df.columns]
            if missing:
                return ParseResult([], [], structural_error=f"Schema change: missing {missing}", total_rows=total)
            for i, r in enumerate(df.to_dict("records"), start=2):
                ind = r["INDICATOR"].split(":")[0].strip()
                iso3 = r["REF_AREA"].split(":")[0].strip()
                if ind not in JME_INDICATORS or iso3 not in AFRICA or r["SEX"].split(":")[0].strip() != "_T":
                    continue
                try:
                    year = int(r["TIME_PERIOD"][:4])
                    v = float(r["OBS_VALUE"]) if r["OBS_VALUE"] else None
                    lo = float(r["LOWER_BOUND"]) if r.get("LOWER_BOUND") else None
                    hi = float(r["UPPER_BOUND"]) if r.get("UPPER_BOUND") else None
                except ValueError as e:
                    issues.append(Issue("error", "non_numeric_value", str(e), f"{iso3} {ind} line {i}"))
                    continue
                if v is not None and not 0 <= v <= 100:
                    issues.append(Issue("error", "out_of_range", f"prevalence {v}", f"{iso3} {ind} {year}"))
                    continue
                rows.append({"iso3": iso3, "code": ind, "year": year, "period": r["TIME_PERIOD"], "value": v,
                             "lower": lo, "upper": hi, "source": r.get("DATA_SOURCE", ""),
                             "status": r.get("OBS_STATUS", "").split(":")[0].strip(),
                             "footnote": r.get("SERIES_FOOTNOTE", ""), "n": r.get("WGTD_SAMPL_SIZE") or None})
        keys = [(r["iso3"], r["code"], r["period"]) for r in rows]
        if len(keys) != len(set(keys)):
            issues.append(Issue("warning", "duplicate_key", "Repeated country/indicator/period rows; last kept", None))
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = {}
        for r in rows:
            ind, ev = JME_INDICATORS[r["code"]]
            flags = [f"jme_{OBS_STATUS.get(r['status'], r['status'].lower())}"] if r["status"] else []
            k = _key(self.dataset_id, r["iso3"], r["code"], r["period"])
            out[k] = dict(
                record_key=k, source_record_id=f"{r['code']}/{r['iso3']}/{r['period']}",
                original_provider=r["source"] or "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
                upstream_key=f"jme:{r['iso3']}:{r['code']}:{r['period']}", indicator_id=ind, evidence_type=ev,
                iso3=r["iso3"], geography_level="country", geography_label=r["iso3"],
                original_value=r["value"], original_unit="% of children under 5", value=r["value"],
                unit="% of children under 5", transformation="identity",
                period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
                availability="available" if r["value"] is not None else "missing",
                missing_reason=None if r["value"] is not None else "No value in the JME release",
                validation_status="reviewed" if ev == "survey_estimate" and r["status"] in ("RA", "ER") else "provisional",
                quality_flags=flags, method_version=self.method_version,
                uncertainty={"lower_bound": r["lower"], "upper_bound": r["upper"], "type": "95% interval as published"}
                if r["lower"] is not None else None,
                attrs={"data_source": r["source"], "time_period": r["period"], "jme_edition": r["footnote"][:200],
                       "weighted_sample_size": r["n"], "population": "children aged 0-59 months",
                       "note": "Nutrition outcome; not a food-insecurity prevalence."})
        return list(out.values())


# ------------------------------------------------------------------ UNHCR
UNHCR_URL = "https://api.unhcr.org/population/v1/population/"
UNHCR_FIELDS = {"refugees": "refugees_hosted", "asylum_seekers": "asylum_seekers_hosted", "idps": "idps_unhcr",
                "stateless": "stateless_persons"}
FIRST_YEAR = 2015


def _num(v):
    if v in (None, "", "-"):
        return None
    return float(v)


@register
class UnhcrPopulation:
    dataset_id = "unhcr-population"
    scope_kind = "AFRICA"
    method_version = "unhcr-pop/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        params = {"limit": "1000", "page": "1", "yearFrom": str(FIRST_YEAR), "yearTo": str(date.today().year),
                  "coa": ",".join(AFRICA), "cf_type": "ISO"}
        pages, page = [], 1
        while True:
            params["page"] = str(page)
            doc = json.loads(fetch(UNHCR_URL, params=params, use_cache=False).content)
            pages.append(doc)
            if page >= int(doc.get("maxPages") or 1) or page >= 20:
                break
            page += 1
        return Acquired(content=json.dumps(pages, sort_keys=True).encode(), source_url=UNHCR_URL,
                        content_type="application/json", release_label=f"UNHCR population API, retrieved {date.today()}",
                        provider_modified_at=None, license="UNHCR terms (licence not verified)",
                        provider_metadata={"dataset_page": "https://www.unhcr.org/refugee-statistics/",
                                           "dataset_source": "UNHCR Refugee Population Statistics Database",
                                           "query": {k: v for k, v in params.items() if k != "page"}}, suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            pages = json.loads(content)
            items = [it for p in pages for it in p["items"]]
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"Unexpected UNHCR response: {e}")
        rows, issues = [], []
        for it in items:
            iso3 = it.get("coa_iso")
            if iso3 not in AFRICA:
                continue
            try:
                vals = {f: _num(it.get(f)) for f in UNHCR_FIELDS}
                year = int(it["year"])
            except (TypeError, ValueError) as e:
                issues.append(Issue("error", "non_numeric_value", str(e), f"{iso3} {it.get('year')}"))
                continue
            if any(v is not None and v < 0 for v in vals.values()):
                issues.append(Issue("error", "negative_value", str(vals), f"{iso3} {year}"))
                continue
            rows.append({"iso3": iso3, "year": year, **vals})
        return ParseResult(rows, issues, total_rows=len(items))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        this_year = date.today().year
        for r in rows:
            for field, ind in UNHCR_FIELDS.items():
                v = r[field]
                flags = ["period_basis_unconfirmed"] if r["year"] >= this_year else []
                out.append(dict(
                    record_key=_key(self.dataset_id, r["iso3"], r["year"], field),
                    source_record_id=f"coa={r['iso3']}/{r['year']}/{field}",
                    original_provider="UNHCR (with governments and partners)",
                    upstream_key=f"unhcr:{r['iso3']}:{r['year']}:{field}", indicator_id=ind,
                    evidence_type="official_statistic", iso3=r["iso3"], geography_level="country",
                    geography_label=r["iso3"], original_value=v, original_unit="persons", value=v, unit="persons",
                    transformation="identity", period_start=date(r["year"], 12, 31), period_end=date(r["year"], 12, 31),
                    availability="available" if v is not None else "missing",
                    missing_reason=None if v is not None else "UNHCR reported no figure ('-' or empty)",
                    validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                    attrs={"basis": "stock in the country of asylum at end of year (current year may be mid-year)",
                           "scope_note": "IDPs are those of concern to UNHCR; not a complete IDP count."}))
        return out
