"""ILOSTAT (ILO SDMX API): statutory monthly minimum wage and average monthly earnings of employees.

Scope 'AFRICA': one bounded request per dataflow covers the 54 ECA member States.

- DF_EAR_INEE_CUR_NB, monthly minimum wage (labour legislation): one series per country, the type of minimum wage
  (single national, SMIG, occupational, ...) is kept from ILO's indicator note.
- DF_EAR_EMTA_SEX_CUR_NB, average monthly earnings of employees, both sexes (SEX_T): from labour force and other
  household or establishment surveys; ILO's break-in-series status and non-standard coverage notes are kept.

The stored value is nominal local currency per month (CUR_TYPE_LCU) with the currency code from ILO's note. ILO's
own USD and 2021-PPP conversions are kept as attributes, not as values. These are per-worker figures for wage
employees: never household income, and not matched to a market or a basket period.
"""
import hashlib
import io
import json
import re
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

AFRICA = [c[0] for c in COUNTRIES]
SDMX = "https://sdmx.ilo.org/rest/data/ILO,{flow}/{key}"
ACCEPT = {"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}
FIRST_YEAR = 2000
# flow -> (indicator id, number of key dimensions, fixed filters)
FLOWS = {
    "DF_EAR_INEE_CUR_NB": ("minimum_wage_monthly", 4, {}),
    "DF_EAR_EMTA_SEX_CUR_NB": ("earnings_monthly_mean", 5, {"SEX": "SEX_T"}),
}
REQUIRED = ["REF_AREA", "MEASURE", "CUR", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "SOURCE", "NOTE_INDICATOR"]
OBS_STATUS = {"B": "break_in_series", "U": "low_reliability", "P": "provisional", "E": "estimate"}
CURRENCY = re.compile(r"\b([A-Z]{3}): ")
SURVEY_SOURCES = ("LFS", "HIES", "HS", "LSMS", "PC", "OE")  # labour force, household and population surveys


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _num(v: str) -> float | None:
    try:
        return float(v) if v not in ("", "NA") else None
    except ValueError:
        return None


def _note(text: str, label: str) -> str | None:
    for part in (text or "").split(" | "):
        if part.startswith(label + ":"):
            return part[len(label) + 1:].strip()
    return None


@register
class IlostatWages:
    dataset_id = "ilostat-wages"
    scope_kind = "AFRICA"
    method_version = "ilostat-wages/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one bounded request covers all 54 member States)",
                                   "Use --country AFRICA")
        parts = []
        for flow, (_, ndim, _f) in FLOWS.items():
            url = SDMX.format(flow=flow, key="+".join(AFRICA) + "." * (ndim - 1))
            got = fetch(url, params={"startPeriod": str(FIRST_YEAR)}, headers=ACCEPT, use_cache=False)
            parts.append({"flow": flow, "url": url, "csv": got.content.decode("utf-8-sig")})
        return Acquired(content=json.dumps(parts, sort_keys=True).encode(), source_url="https://sdmx.ilo.org/rest",
                        content_type="application/json",
                        release_label="ILOSTAT SDMX earnings dataflows, retrieved " + date.today().isoformat(),
                        provider_modified_at=None, license="ILO terms of use (CC BY 4.0 expected; not verified)",
                        provider_metadata={"dataset_page": "https://ilostat.ilo.org/topics/wages/",
                                           "dataset_source": "ILOSTAT (International Labour Organization)",
                                           "requests": [p["url"] for p in parts]}, suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            parts = json.loads(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"ILOSTAT bundle unreadable: {e}")
        rows, issues, total = [], [], 0
        for p in parts:
            flow = p.get("flow")
            if flow not in FLOWS:
                return ParseResult([], [], structural_error=f"Unexpected dataflow {flow!r}")
            indicator, _, filters = FLOWS[flow]
            try:
                df = pd.read_csv(io.StringIO(p["csv"]), dtype=str, keep_default_na=False)
            except Exception as e:  # noqa: BLE001
                return ParseResult([], [], structural_error=f"{flow}: SDMX CSV unreadable: {e}")
            if df.empty:
                return ParseResult([], [], structural_error=f"{flow}: no rows returned")
            missing = [c for c in REQUIRED + list(filters) if c not in df.columns]
            if missing:
                return ParseResult([], [], structural_error=f"{flow}: schema change, missing {missing}",
                                   total_rows=len(df))
            total += len(df)
            for k, v in filters.items():
                df = df[df[k] == v]
            # one record per country-year; ILO's USD and PPP conversions travel with the local-currency row
            conv: dict[tuple, dict] = {}
            for r in df.to_dict("records"):
                if r["CUR"] in ("CUR_TYPE_USD", "CUR_TYPE_PPP"):
                    conv.setdefault((r["REF_AREA"], r["TIME_PERIOD"]), {})[r["CUR"][9:].lower()] = _num(r["OBS_VALUE"])
            for i, r in enumerate(df.to_dict("records"), start=2):
                if r["CUR"] != "CUR_TYPE_LCU" or r["REF_AREA"] not in AFRICA:
                    continue
                ref = f"{flow} {r['REF_AREA']} {r['TIME_PERIOD']}"
                try:
                    year = int(r["TIME_PERIOD"])
                except ValueError:
                    issues.append(Issue("error", "invalid_period", f"period '{r['TIME_PERIOD']}' is not a year", ref))
                    continue
                value = _num(r["OBS_VALUE"])
                if value is not None and value < 0:
                    issues.append(Issue("error", "negative_value", f"{value}", ref))
                    continue
                if str(r.get("UNIT_MULT") or "0") not in ("", "0"):
                    issues.append(Issue("error", "unit_multiplier", f"UNIT_MULT {r['UNIT_MULT']} not handled", ref))
                    continue
                cur = CURRENCY.findall(r["NOTE_INDICATOR"])
                rows.append({"flow": flow, "indicator": indicator, "iso3": r["REF_AREA"], "year": year,
                             "value": value, "currency": cur[-1] if cur else None, "status": r["OBS_STATUS"],
                             "source": r["SOURCE"], "note_source": r.get("NOTE_SOURCE") or "",
                             "note_indicator": r["NOTE_INDICATOR"], "note_classif": r.get("NOTE_CLASSIF") or "",
                             "conv": conv.get((r["REF_AREA"], r["TIME_PERIOD"]), {})})
                if not cur:
                    issues.append(Issue("warning", "currency_not_stated", "no currency code in ILO's note", ref))
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            source_code = r["source"].split(" - ")[0].strip()
            minimum = r["indicator"] == "minimum_wage_monthly"
            flags = [OBS_STATUS.get(r["status"], f"ilo_obs_status_{r['status']}")] if r["status"] else []
            coverage = _note(r["note_source"], "Geographical coverage")
            if coverage:
                flags.append("partial_geographic_coverage")
            if r["note_classif"]:
                flags.append("nonstandard_coverage")
            if not r["currency"]:
                flags.append("currency_not_stated")
            missing = r["value"] is None
            cur = r["currency"] or "LCU"
            out.append(dict(
                record_key=_key(self.dataset_id, r["flow"], r["iso3"], r["year"]),
                source_record_id=f"{r['flow']}/{r['iso3']}/{r['year']}",
                original_provider=("National labour legislation (compiled by the ILO)" if minimum else
                                   f"National statistical office: {r['source'].split(' - ', 1)[-1]} (processed by the ILO)"),
                upstream_key=f"ilo:{r['flow']}:{r['iso3']}:{r['year']}", indicator_id=r["indicator"],
                evidence_type=("official_statistic" if minimum or source_code not in SURVEY_SOURCES
                               else "survey_estimate"),
                iso3=r["iso3"], geography_level="country", geography_label=r["iso3"] if not coverage else
                f"{r['iso3']} ({coverage})", currency=r["currency"],
                original_value=r["value"], original_unit=f"{cur} per month", value=r["value"],
                unit=f"{cur}/month", transformation="identity (nominal local currency, as published by the ILO)",
                period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
                availability="missing" if missing else "available",
                missing_reason="ILOSTAT returned no value for this year" if missing else None,
                validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                attrs={"ilo_dataflow": r["flow"], "ilo_source": r["source"], "source_type": source_code,
                       "minimum_wage_type": _note(r["note_indicator"], "Type of minimum wage"),
                       "geographic_coverage": coverage, "classification_note": r["note_classif"] or None,
                       "ilo_usd_value": r["conv"].get("usd"), "ilo_ppp_value": r["conv"].get("ppp"),
                       "basis": "per worker per month" + ("" if minimum else ", wage employees, both sexes")},
            ))
        return out
