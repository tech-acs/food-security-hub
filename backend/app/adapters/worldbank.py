"""World Bank Indicators API (WDI total population) and Poverty and Inequality Platform (PIP).

Both use scope 'AFRICA': one bounded request covers the 54 ECA member States.

- WDI SP.POP.TOTL: mid-year total population (persons). For most African countries WDI is derived from UN WPP;
  the shared upstream key `population:<iso3>:<year>` links it to any other copy of the same estimate.
- PIP: survey-based poverty headcount at the international poverty line returned by the API's default
  (currently US$3.00/day, 2021 PPP), plus the Gini index. Interpolated/extrapolated rows are stored as modelled
  estimates; survey-year rows as survey estimates. PIP reports `headcount` as a fraction; it is stored as %.
"""
import hashlib
import io
import json
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

AFRICA = [c[0] for c in COUNTRIES]
WDI_URL = "https://api.worldbank.org/v2/country/{codes}/indicator/SP.POP.TOTL"
PIP_URL = "https://api.worldbank.org/pip/v1/pip"
PIP_VERSIONS = "https://api.worldbank.org/pip/v1/versions"
FIRST_YEAR = 2000


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _require_africa(scope: str) -> None:
    if scope != "AFRICA":
        raise AcquisitionError("Scope must be 'AFRICA' (one bounded request covers all 54 member States)",
                               "Use --country AFRICA")


@register
class WdiPopulation:
    dataset_id = "wb-wdi-population"
    scope_kind = "AFRICA"
    method_version = "wb-wdi-pop/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        url = WDI_URL.format(codes=";".join(AFRICA))
        params = {"format": "json", "per_page": "5000", "date": f"{FIRST_YEAR}:{date.today().year}"}
        got = fetch(url, params=params, use_cache=False)
        meta = json.loads(got.content)[0]
        return Acquired(content=got.content, source_url=f"{url}?format=json", content_type="application/json",
                        release_label=f"WDI SP.POP.TOTL, last updated {meta.get('lastupdated')}",
                        provider_modified_at=datetime.fromisoformat(meta["lastupdated"]) if meta.get("lastupdated") else None,
                        license="CC BY 4.0",
                        provider_metadata={"dataset_page": "https://data.worldbank.org/indicator/SP.POP.TOTL",
                                           "dataset_source": "World Bank WDI (UN WPP and national sources)",
                                           "lastupdated": meta.get("lastupdated")}, suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            meta, data = json.loads(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"Unexpected WDI response: {e}")
        if meta.get("pages", 1) > 1:
            return ParseResult([], [], structural_error="WDI response is paginated beyond one page; raise per_page")
        rows, issues = [], []
        for d in data or []:
            iso3 = d.get("countryiso3code")
            if iso3 not in AFRICA:
                continue
            try:
                year = int(d["date"])
            except (TypeError, ValueError):
                issues.append(Issue("error", "invalid_date", f"year '{d.get('date')}'", iso3))
                continue
            v = d.get("value")
            if v is not None and v < 0:
                issues.append(Issue("error", "negative_value", f"{v}", f"{iso3} {year}"))
                continue
            rows.append({"iso3": iso3, "year": year, "value": v, "obs_status": d.get("obs_status") or ""})
        return ParseResult(rows, issues, total_rows=len(data or []))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            missing = r["value"] is None
            out.append(dict(
                record_key=_key(self.dataset_id, r["iso3"], r["year"]), source_record_id=f"SP.POP.TOTL/{r['iso3']}/{r['year']}",
                original_provider="UN DESA Population Division / national statistical offices (via World Bank WDI)",
                upstream_key=f"population:{r['iso3']}:{r['year']}", indicator_id="population_total",
                evidence_type="official_statistic", iso3=r["iso3"], geography_level="country", geography_label=r["iso3"],
                original_value=r["value"], original_unit="persons", value=r["value"], unit="persons",
                transformation="identity", period_start=date(r["year"], 7, 1), period_end=date(r["year"], 7, 1),
                availability="missing" if missing else "available",
                missing_reason="WDI returned no value for this year" if missing else None,
                validation_status="provisional", quality_flags=[f"wdi_obs_status_{r['obs_status']}"] if r["obs_status"] else [],
                method_version=self.method_version,
                attrs={"reference": "mid-year (1 July) estimate", "wdi_indicator": "SP.POP.TOTL"},
            ))
        return out


@register
class PipPoverty:
    dataset_id = "wb-pip-poverty"
    scope_kind = "AFRICA"
    method_version = "wb-pip/1.0.0"
    REQUIRED = ["country_code", "reporting_year", "reporting_level", "welfare_type", "poverty_line", "headcount",
                "gini", "estimation_type", "survey_acronym", "survey_year", "survey_comparability"]

    def acquire(self, scope: str) -> Acquired:
        import pandas as pd
        _require_africa(scope)
        version = None
        try:
            v = pd.read_csv(io.BytesIO(fetch(PIP_VERSIONS, params={"format": "csv"}, use_cache=False).content))
            version = str(v.iloc[0].get("version")) if len(v) else None
        except (AcquisitionError, Exception):  # noqa: BLE001 - version label is informative only
            pass
        got = fetch(PIP_URL, params={"country": "all", "year": "all", "format": "csv"}, use_cache=False)
        return Acquired(content=got.content, source_url=f"{PIP_URL}?country=all&year=all&format=csv",
                        content_type=got.headers.get("content-type"),
                        release_label=f"PIP {version or 'current release'}", provider_modified_at=None,
                        license="World Bank PIP terms (CC BY 4.0 for World Bank data; confirm)",
                        provider_metadata={"dataset_page": "https://pip.worldbank.org/", "pip_version": version,
                                           "dataset_source": "World Bank Poverty and Inequality Platform"}, suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"PIP CSV unreadable: {e}")
        missing = [c for c in self.REQUIRED if c not in df.columns]
        if missing:
            return ParseResult([], [], structural_error=f"Schema change: missing {missing}", total_rows=len(df))
        rows, issues = [], []
        for i, r in enumerate(df.to_dict("records"), start=2):
            if r["country_code"] not in AFRICA:
                continue
            try:
                year = int(float(r["reporting_year"]))
                hc = float(r["headcount"]) if r["headcount"] not in ("", "NA") else None
                gini = float(r["gini"]) if r["gini"] not in ("", "NA") else None
                line = float(r["poverty_line"])
            except ValueError as e:
                issues.append(Issue("error", "non_numeric_value", str(e), f"line {i}"))
                continue
            if hc is not None and not 0 <= hc <= 1:
                issues.append(Issue("error", "out_of_range", f"headcount {hc} outside 0-1", f"line {i}"))
                continue
            rows.append({"iso3": r["country_code"], "year": year, "level": r["reporting_level"], "welfare": r["welfare_type"],
                         "line": line, "headcount": hc, "gini": gini, "estimation": r["estimation_type"],
                         "survey": r["survey_acronym"], "survey_year": r["survey_year"],
                         "comparability": r["survey_comparability"], "pop": r.get("reporting_pop") or None})
        return ParseResult(rows, issues, total_rows=len(df))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            survey = r["estimation"] in ("survey", "")
            ev = "survey_estimate" if survey else "modelled_estimate"
            base = dict(evidence_type=ev, iso3=r["iso3"], geography_level="country",
                        geography_label=f"{r['iso3']} ({r['level']})", period_start=date(r["year"], 1, 1),
                        period_end=date(r["year"], 12, 31), validation_status="provisional",
                        method_version=self.method_version,
                        original_provider="National household surveys harmonized by the World Bank (PIP)",
                        quality_flags=([] if survey else [f"pip_{r['estimation']}"]) + [f"welfare_{r['welfare']}"],
                        attrs={"reporting_level": r["level"], "welfare_type": r["welfare"], "survey": r["survey"],
                               "survey_year": r["survey_year"], "survey_comparability": r["comparability"],
                               "estimation_type": r["estimation"], "poverty_line_usd_2021ppp": r["line"]},
                        denominator={"population": "reporting population", "reporting_pop": r["pop"]})
            ident = (r["iso3"], r["year"], r["level"], r["welfare"])
            out.append(base | dict(
                record_key=_key(self.dataset_id, "headcount", r["line"], *ident),
                source_record_id=f"PIP/{'/'.join(map(str, ident))}/line{r['line']}", indicator_id="poverty_headcount",
                original_value=r["headcount"], original_unit="fraction of population", unit="% of population",
                value=None if r["headcount"] is None else round(100 * r["headcount"], 4),
                transformation="headcount fraction x 100", upstream_key=f"pip:{r['iso3']}:{r['year']}:{r['level']}",
                availability="available" if r["headcount"] is not None else "missing",
                missing_reason=None if r["headcount"] is not None else "PIP returned no headcount"))
            if r["gini"] is not None:
                out.append(base | dict(
                    record_key=_key(self.dataset_id, "gini", *ident), source_record_id=f"PIP/{'/'.join(map(str, ident))}/gini",
                    indicator_id="gini_index", original_value=r["gini"], original_unit="Gini (0-1)",
                    value=round(100 * r["gini"], 3), unit="Gini index (0-100)", transformation="gini x 100",
                    upstream_key=f"pip:{r['iso3']}:{r['year']}:{r['level']}", availability="available",
                    missing_reason=None))
        return out


# ASPIRE indicator code -> (Hub indicator, description of the population the share is of)
ASPIRE_INDICATORS = {
    "per_allsp.cov_pop_tot": ("social_protection_coverage", "% of population in households receiving any social "
                              "protection or labour programme"),
    "per_sa_allsa.cov_pop_tot": ("social_assistance_coverage", "% of population in households receiving social "
                                 "assistance (safety nets)"),
    "per_sa_allsa.cov_q1_tot": ("social_assistance_coverage_q1", "% of the poorest quintile in households receiving "
                                "social assistance"),
    "per_allsp.adq_pop_tot": ("social_protection_adequacy", "benefits as % of the total welfare of beneficiary "
                              "households"),
    "per_sa_allsa.adq_pop_tot": ("social_assistance_adequacy", "social assistance benefits as % of the total welfare "
                                 "of beneficiary households"),
}
ASPIRE_URL = "https://api.worldbank.org/v2/country/{codes}/indicator/{code}"


@register
class AspireSocialProtection:
    """World Bank ASPIRE performance indicators (World Bank API source 29), computed by the World Bank from national
    household surveys. Values exist only for survey years; years without a survey are not stored. Quintiles are of
    post-transfer welfare. These are structural benchmarks from a survey year, not current programme records."""
    dataset_id = "wb-aspire"
    scope_kind = "AFRICA"
    method_version = "wb-aspire/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        parts, updated = [], None
        for code in ASPIRE_INDICATORS:
            url = ASPIRE_URL.format(codes=";".join(AFRICA), code=code)
            got = fetch(url, params={"source": "29", "format": "json", "per_page": "5000",
                                     "date": f"{FIRST_YEAR}:{date.today().year}"}, use_cache=False)
            parts.append({"code": code, "url": url, "json": got.content.decode("utf-8-sig")})
            try:
                updated = updated or json.loads(got.content)[0].get("lastupdated")
            except Exception:  # noqa: BLE001 - parse() reports the structural problem
                pass
        return Acquired(content=json.dumps(parts, sort_keys=True).encode(),
                        source_url="https://api.worldbank.org/v2/sources/29", content_type="application/json",
                        release_label=f"ASPIRE (World Bank API source 29), last updated {updated}",
                        provider_modified_at=datetime.fromisoformat(updated) if updated else None,
                        license="World Bank terms of use (CC BY 4.0 expected; not verified)",
                        provider_metadata={"dataset_page": "https://www.worldbank.org/en/data/datatopics/aspire",
                                           "dataset_source": "World Bank ASPIRE (national household surveys)",
                                           "lastupdated": updated, "requests": [p["url"] for p in parts]},
                        suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            parts = json.loads(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"ASPIRE bundle unreadable: {e}")
        rows, issues, total = [], [], 0
        for p in parts:
            if p.get("code") not in ASPIRE_INDICATORS:
                return ParseResult([], [], structural_error=f"Unexpected ASPIRE indicator {p.get('code')!r}")
            try:
                meta, data = json.loads(p["json"])
            except Exception as e:  # noqa: BLE001
                return ParseResult([], [], structural_error=f"{p['code']}: unexpected API response: {e}")
            if meta.get("pages", 1) > 1:
                return ParseResult([], [], structural_error=f"{p['code']}: paginated beyond one page; raise per_page")
            total += len(data or [])
            for d in data or []:
                iso3 = d.get("countryiso3code") or (d.get("country") or {}).get("id")
                if iso3 not in AFRICA or d.get("value") is None:
                    continue
                ref = f"{p['code']} {iso3} {d.get('date')}"
                try:
                    year, value = int(d["date"]), float(d["value"])
                except (TypeError, ValueError):
                    issues.append(Issue("error", "invalid_value", f"year '{d.get('date')}', value '{d.get('value')}'", ref))
                    continue
                if not 0 <= value <= 100.0001:
                    issues.append(Issue("error", "out_of_range", f"{value} outside 0-100", ref))
                    continue
                rows.append({"code": p["code"], "iso3": iso3, "year": year, "value": value})
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            indicator, meaning = ASPIRE_INDICATORS[r["code"]]
            out.append(dict(
                record_key=_key(self.dataset_id, r["code"], r["iso3"], r["year"]),
                source_record_id=f"ASPIRE/{r['code']}/{r['iso3']}/{r['year']}",
                original_provider="National household surveys analysed by the World Bank (ASPIRE)",
                upstream_key=f"aspire:{r['iso3']}:{r['year']}", indicator_id=indicator,
                evidence_type="survey_estimate", iso3=r["iso3"], geography_level="country",
                geography_label=r["iso3"], original_value=r["value"], original_unit="%", value=round(r["value"], 4),
                unit="% of beneficiary welfare" if ".adq_" in r["code"] else "% of population",
                transformation="identity", period_start=date(r["year"], 1, 1),
                period_end=date(r["year"], 12, 31), availability="available", missing_reason=None,
                validation_status="provisional", quality_flags=[], method_version=self.method_version,
                attrs={"aspire_indicator": r["code"], "meaning": meaning, "survey_year": r["year"],
                       "welfare_quintiles": "post-transfer welfare"}))
        return out
