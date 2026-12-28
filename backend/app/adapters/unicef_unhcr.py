"""UNICEF/WHO/World Bank Joint Malnutrition Estimates (UNICEF SDMX) and UNHCR population statistics.

JME (scope 'AFRICA'): national totals (both sexes, all ages 0-59 months, no disaggregation) for
- survey estimates: stunting (NT_ANT_HAZ_NE2), wasting (NT_ANT_WHZ_NE2), overweight (NT_ANT_WHZ_PO2), each with
  its survey name, confidence bounds and reanalysis status; stored as `survey_estimate`;
- JME country-level modelled series: stunting and overweight (`*_MOD`; there is no modelled wasting series);
  stored as `modelled_estimate` under separate indicator ids so modelled and survey values are never mixed.
Prevalences are percentages of children under five; they are not food-insecurity prevalence.

Breakdowns (since unicef-jme/1.1.0), one request per dimension with every other dimension at its total, so no
cross-tabulation is ever read: survey estimates by sex, wealth quintile (Q1 poorest to Q5 richest), residence
and mother's education; and (since 1.2.0) by age in months, one partition of non-overlapping bands (0-5, 6-11,
12-23, 24-35, 36-47, 48-59) out of the overlapping bands JME publishes (6- and 12-month bands, 0-23 and 24-59),
so no child is counted in two rows; the modelled stunting and overweight series by sex. Stored under their own indicator
ids (`*_by_group`, `*_modelled_by_sex`) with `attrs.dimension` and `attrs.group`, so a breakdown row can never be
read as a national total. Each survey breakdown keeps the survey name of its row: compare groups within one
survey only.

Under-five population (UNICEF DM dataflow, DM_POP_U5, from UN World Population Prospects): the weight for a
population-weighted regional child-nutrition figure; `population_under5`, persons.

Number of stunted children (since 1.3.0; NT_ANT_HAZ_NE2_MOD_NUMTH, JME modelled, published in thousands with
95% bounds): national totals only, stored in persons as `stunted_children_modelled`. The WHA stunting target, and
so SDG target 2.2, is a number of children (half the 2012 number by 2030), so the SDG reading uses this series
rather than the prevalence.

UNHCR (scope 'AFRICA'): stocks hosted in each country of asylum (refugees, asylum-seekers, IDPs of concern to
UNHCR, stateless). Requests always use `cf_type=ISO`: UNHCR's own codes differ from ISO3 (e.g. Chad = CHD).
"""
import hashlib
import io
import json
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

if TYPE_CHECKING:
    import pandas as pd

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
# Breakdowns: dimension -> (SDMX key position after REF_AREA.INDICATOR, CSV column, groups and labels).
# Survey key order: REF_AREA.INDICATOR.SEX.AGE.WEALTH_QUINTILE.RESIDENCE.MATERNAL_EDU_LVL.HEAD_OF_HOUSE.
JME_DIMENSIONS = {
    "sex": (0, "SEX", {"M": "Male", "F": "Female"}),
    "wealth_quintile": (2, "WEALTH_QUINTILE", {"Q1": "Poorest quintile", "Q2": "Second quintile",
                                               "Q3": "Middle quintile", "Q4": "Fourth quintile",
                                               "Q5": "Richest quintile"}),
    "residence": (3, "RESIDENCE", {"U": "Urban", "R": "Rural"}),
    "maternal_education": (4, "MATERNAL_EDU_LVL", {"ISCED11A_01": "No education", "ISCED11_1": "Primary",
                                                   "AGG_2_3": "Secondary", "AGG_5T8": "Higher"}),
    # one partition of 0-59 months; the other bands JME publishes overlap it and are not requested or read
    "age": (1, "AGE", {"M0T5": "0-5 months", "M6T11": "6-11 months", "M12T23": "12-23 months",
                       "M24T35": "24-35 months", "M36T47": "36-47 months", "M48T59": "48-59 months"}),
}
SURVEY_CODES = ["NT_ANT_HAZ_NE2", "NT_ANT_WHZ_NE2", "NT_ANT_WHZ_PO2"]
MODELLED_CODES = ["NT_ANT_HAZ_NE2_MOD", "NT_ANT_WHZ_PO2_MOD"]
# numbers affected (JME modelled), national totals: SDMX code -> indicator id
NUMBER_CODES = {"NT_ANT_HAZ_NE2_MOD_NUMTH": "stunted_children_modelled"}
DIM_COLUMNS = {"SEX", "AGE", "WEALTH_QUINTILE", "RESIDENCE", "MATERNAL_EDU_LVL", "HEAD_OF_HOUSE"}
TOTAL_CODES = {"_T", "Y0T4", "M0T59", ""}  # the totals of each dimension as the SDMX CSV labels them
DM = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,DM,1.0/"
OBS_STATUS = {"RA": "reanalysed", "RP": "reported", "ER": "external_reanalysis", "AD": "adjusted", "U": "low_reliability"}
JME_REQUIRED = ["REF_AREA", "INDICATOR", "SEX", "TIME_PERIOD", "OBS_VALUE"]


@register
class UnicefJme:
    dataset_id = "unicef-jme-nutrition"
    scope_kind = "AFRICA"
    method_version = "unicef-jme/1.3.0"
    harmonize_batch = 2000

    @staticmethod
    def requests() -> list[tuple[str | None, str]]:
        """(dimension or None for national totals, SDMX URL). Every breakdown fixes the other dimensions at _T."""
        area = "+".join(AFRICA)
        out = [(None, f"{SDMX}{area}.{'+'.join(SURVEY_CODES)}._T._T._T._T._T._T"),
               (None, f"{SDMX}{area}.{'+'.join(MODELLED_CODES)}._T")]
        for dim, (pos, _, groups) in JME_DIMENSIONS.items():
            key = ["_T"] * 6
            key[pos] = "+".join(groups)
            out.append((dim, f"{SDMX}{area}.{'+'.join(SURVEY_CODES)}.{'.'.join(key)}"))
        out.append(("sex", f"{SDMX}{area}.{'+'.join(MODELLED_CODES)}.{'+'.join(JME_DIMENSIONS['sex'][2])}"))
        out.append(("numbers", f"{SDMX}{area}.{'+'.join(NUMBER_CODES)}._T"))
        out.append(("population_under5", f"{DM}{area}.DM_POP_U5._T._T._T"))
        return out

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        parts = []
        for dim, url in self.requests():
            got = fetch(url, params={"format": "csv", "startPeriod": "2000"}, use_cache=False)
            parts.append({"url": url, "dimension": dim, "csv": got.content.decode("utf-8-sig")})
        body = json.dumps(parts, sort_keys=True).encode()
        return Acquired(content=body, source_url=SDMX, content_type="application/json",
                        release_label="UNICEF SDMX NUTRITION dataflow (JME), retrieved " + date.today().isoformat(),
                        provider_modified_at=None, license="CC BY 3.0 IGO (per HDX mirror; confirm on UNICEF site)",
                        provider_metadata={"dataset_page": "https://data.unicef.org/resources/jme/",
                                           "dataset_source": "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
                                           "requests": [p["url"] for p in parts]}, suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            parts = json.loads(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"SDMX CSV unreadable: {e}")
        rows, issues, total = [], [], 0
        for part in parts:  # one table in memory at a time
            try:
                df = pd.read_csv(io.BytesIO(part.pop("csv").encode()), dtype=str, keep_default_na=False)
            except Exception as e:  # noqa: BLE001
                return ParseResult([], [], structural_error=f"SDMX CSV unreadable: {e}")
            total += len(df)
            dim = part.get("dimension")
            if dim == "population_under5":
                rows += self._population(df, issues)
                continue
            if dim == "numbers":
                rows += self._numbers(df, issues)
                continue
            missing = [c for c in JME_REQUIRED if c not in df.columns]
            if missing:
                return ParseResult([], [], structural_error=f"Schema change: missing {missing}", total_rows=total)
            col = JME_DIMENSIONS[dim][1] if dim else None
            for i, r in enumerate(df.to_dict("records"), start=2):
                ind = r["INDICATOR"].split(":")[0].strip()
                iso3 = r["REF_AREA"].split(":")[0].strip()
                if ind not in JME_INDICATORS or iso3 not in AFRICA:
                    continue
                codes = {c: str(r.get(c, "")).split(":")[0].strip() for c in DIM_COLUMNS if c in r}
                group = codes.get(col) if col else None
                if dim and group not in JME_DIMENSIONS[dim][2]:
                    continue
                # every other dimension must be at its total: never read a cross-tabulation as a group
                if any(v not in TOTAL_CODES for c, v in codes.items() if c != col):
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
                             "footnote": r.get("SERIES_FOOTNOTE", ""), "n": r.get("WGTD_SAMPL_SIZE") or None,
                             "dimension": dim, "group": group})
        unique = {(r["iso3"], r["code"], r["period"], r.get("dimension"), r.get("group")): r for r in rows}
        if len(unique) != len(rows):
            issues.append(Issue("warning", "duplicate_key", "Repeated country/indicator/period rows; last kept", None))
        return ParseResult(list(unique.values()), issues, total_rows=total)

    @staticmethod
    def _population(df: "pd.DataFrame", issues: list) -> list[dict]:
        """Under-five population rows (DM_POP_U5, both sexes, all residence), in persons."""
        out = []
        for c in ("REF_AREA", "INDICATOR", "TIME_PERIOD", "OBS_VALUE"):
            if c not in df.columns:
                issues.append(Issue("error", "schema_change", f"DM_POP_U5: missing {c}", None))
                return out
        for r in df.to_dict("records"):
            iso3 = r["REF_AREA"].split(":")[0].strip()
            if iso3 not in AFRICA or r["INDICATOR"].split(":")[0].strip() != "DM_POP_U5":
                continue
            if any(str(r.get(c, "_T")).split(":")[0].strip() not in TOTAL_CODES for c in ("SEX", "RESIDENCE", "AGE")):
                continue
            try:
                mult = int(str(r.get("UNIT_MULTIPLIER") or "0").split(":")[0].strip() or 0)
                v = round(float(r["OBS_VALUE"]) * 10 ** mult) if r["OBS_VALUE"] else None
                year = int(r["TIME_PERIOD"][:4])
            except ValueError as e:
                issues.append(Issue("error", "non_numeric_value", str(e), f"{iso3} DM_POP_U5"))
                continue
            out.append({"iso3": iso3, "code": "DM_POP_U5", "year": year, "period": r["TIME_PERIOD"], "value": v,
                        "status": str(r.get("OBS_STATUS", "")).split(":")[0].strip(),
                        "source": r.get("DATA_SOURCE", "") or "UN World Population Prospects",
                        "dimension": "population_under5", "group": None})
        return out

    @staticmethod
    def _numbers(df: "pd.DataFrame", issues: list) -> list[dict]:
        """Numbers of children affected (JME modelled, national totals), in persons with the bounds."""
        out = []
        for c in JME_REQUIRED:
            if c not in df.columns:
                issues.append(Issue("error", "schema_change", f"JME numbers: missing {c}", None))
                return out
        for r in df.to_dict("records"):
            iso3 = r["REF_AREA"].split(":")[0].strip()
            code = r["INDICATOR"].split(":")[0].strip()
            if iso3 not in AFRICA or code not in NUMBER_CODES:
                continue
            if any(str(r.get(c, "_T")).split(":")[0].strip() not in TOTAL_CODES for c in DIM_COLUMNS):
                continue
            try:
                mult = 10 ** int(str(r.get("UNIT_MULTIPLIER") or "0").split(":")[0].strip() or 0)
                num = lambda x: round(float(x) * mult) if x not in (None, "") else None  # noqa: E731
                v, lo, hi = num(r["OBS_VALUE"]), num(r.get("LOWER_BOUND")), num(r.get("UPPER_BOUND"))
                year = int(r["TIME_PERIOD"][:4])
            except ValueError as e:
                issues.append(Issue("error", "non_numeric_value", str(e), f"{iso3} {code}"))
                continue
            if v is not None and v < 0:
                issues.append(Issue("error", "out_of_range", f"number {v}", f"{iso3} {code} {year}"))
                continue
            out.append({"iso3": iso3, "code": code, "year": year, "period": r["TIME_PERIOD"], "value": v,
                        "lower": lo, "upper": hi, "source": r.get("DATA_SOURCE", ""),
                        "footnote": r.get("SERIES_FOOTNOTE", ""), "dimension": "numbers", "group": None})
        return out

    def _number_obs(self, r: dict) -> tuple[str, dict]:
        k = _key(self.dataset_id, r["iso3"], r["code"], r["period"])
        return k, dict(
            record_key=k, source_record_id=f"{r['code']}/{r['iso3']}/{r['period']}",
            original_provider=r["source"] or "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
            upstream_key=f"jme:{r['iso3']}:{r['code']}:{r['period']}", indicator_id=NUMBER_CODES[r["code"]],
            evidence_type="modelled_estimate", iso3=r["iso3"], geography_level="country", geography_label=r["iso3"],
            original_value=r["value"], original_unit="children under 5", value=r["value"], unit="children under 5",
            transformation="thousands to persons (UNIT_MULTIPLIER applied)",
            period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
            availability="available" if r["value"] is not None else "missing",
            missing_reason=None if r["value"] is not None else "No value in the JME release",
            validation_status="provisional", quality_flags=[], method_version=self.method_version,
            uncertainty={"lower_bound": r["lower"], "upper_bound": r["upper"], "type": "95% interval as published"}
            if r["lower"] is not None else None,
            attrs={"data_source": r["source"], "time_period": r["period"], "jme_edition": r["footnote"][:200],
                   "population": "children aged 0-59 months",
                   "note": "JME modelled number of stunted children; the WHA and SDG 2.2 stunting target is set in "
                           "these numbers (half the 2012 number by 2030)."})

    def _population_obs(self, r: dict) -> tuple[str, dict]:
        k = _key(self.dataset_id, r["iso3"], "DM_POP_U5", r["period"])
        return k, dict(
            record_key=k, source_record_id=f"DM_POP_U5/{r['iso3']}/{r['period']}",
            original_provider=r["source"] or "UN World Population Prospects",
            upstream_key=f"unicef-dm:{r['iso3']}:DM_POP_U5:{r['period']}", indicator_id="population_under5",
            evidence_type="modelled_estimate", iso3=r["iso3"], geography_level="country", geography_label=r["iso3"],
            original_value=r["value"], original_unit="persons", value=r["value"], unit="persons",
            transformation="identity (UNIT_MULTIPLIER applied)",
            period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
            availability="available" if r["value"] is not None else "missing",
            missing_reason=None if r["value"] is not None else "No value in the UNICEF DM release",
            validation_status="provisional", quality_flags=[f"dm_{r['status'].lower()}"] if r["status"] else [],
            method_version=self.method_version, uncertainty=None,
            attrs={"population": "children aged 0-59 months, both sexes", "data_source": r["source"],
                   "note": "UN WPP estimate or projection (OBS_STATUS PRED: projected); a weight, not a survey count."})

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = {}
        for r in rows:
            if r.get("dimension") == "population_under5":
                k, o = self._population_obs(r)
                out[k] = o
                continue
            if r.get("dimension") == "numbers":
                k, o = self._number_obs(r)
                out[k] = o
                continue
            ind, ev = JME_INDICATORS[r["code"]]
            dim, group = r.get("dimension"), r.get("group")
            if dim:
                ind = f"{ind}_by_sex" if ev == "modelled_estimate" else f"{ind}_by_group"
            flags = [f"jme_{OBS_STATUS.get(r['status'], r['status'].lower())}"] if r["status"] else []
            k = _key(self.dataset_id, r["iso3"], r["code"], r["period"], *((dim, group) if dim else ()))
            suffix = f"/{dim}={group}" if dim else ""
            breakdown = {"dimension": dim, "group": group, "group_label": JME_DIMENSIONS[dim][2][group]} if dim else {}
            out[k] = dict(
                record_key=k, source_record_id=f"{r['code']}/{r['iso3']}/{r['period']}{suffix}",
                original_provider=r["source"] or "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
                upstream_key=f"jme:{r['iso3']}:{r['code']}:{r['period']}{suffix}", indicator_id=ind, evidence_type=ev,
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
                       "weighted_sample_size": r["n"],
                       "population": "children aged 0-59 months" + (f", {breakdown['group_label'].lower()}"
                                                                    if dim else ""),
                       "note": "Nutrition outcome; not a food-insecurity prevalence.", **breakdown})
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
