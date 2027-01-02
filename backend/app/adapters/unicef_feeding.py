"""Women's anaemia, infant and young child feeding, and low birthweight (UNICEF SDMX), with a WHO check on anaemia.

Scope 'AFRICA', national totals only, percentages:
- NT_ANE_WOM_15_49_MOD: anaemia in women 15-49, WHO modelled estimate that UNICEF republishes, yearly;
- NT_BF_EXBF (exclusive breastfeeding, infants 0-5 months), NT_CF_MDD (minimum dietary diversity, children 6-23
  months) and NT_CF_MAD (minimum acceptable diet, 6-23 months): survey estimates, each with its survey name;
- NT_BW_LBW: low birthweight (below 2,500 g), UNICEF-WHO modelled estimate, yearly, ends in 2020.

Where two surveys share a year UNICEF marks the one it prefers (DATA_SOURCE_PRIORITY 1). Only that one is stored; the
number left out is reported as a warning.

Anaemia: UNICEF is the source shown. The WHO Global Health Observatory value of the same country and year is a
cross-check, kept in `attrs.who_value`; a difference of at least WHO_DIFFERENCE points gets the flag `who_differs`. A country and year
that only WHO has is stored from WHO with the flag `who_fallback`. If WHO cannot be reached the load goes on, with a warning
and `attrs.who_check` = "unavailable": the page must not then claim agreement.

Number of women with anaemia (`anaemic_women`): WHO GHO, published in thousands with its interval; UNICEF has none.

Nothing is filled, averaged or computed here. Breakdowns by group are not read.
"""
import io
import json
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.adapters.unicef_unhcr import AFRICA, OBS_STATUS, SDMX, _key, _require_africa

ANAEMIA = "NT_ANE_WOM_15_49_MOD"
# SDMX code -> (indicator id, unit, evidence type, population)
CODES = {
    ANAEMIA: ("anaemia_women_prevalence", "% of women 15-49", "modelled_estimate", "women aged 15-49 years"),
    "NT_BF_EXBF": ("exclusive_breastfeeding_rate", "% of infants 0-5 months", "survey_estimate",
                   "infants aged 0-5 months"),
    "NT_CF_MDD": ("minimum_dietary_diversity_children", "% of children 6-23 months", "survey_estimate",
                  "children aged 6-23 months"),
    "NT_CF_MAD": ("minimum_acceptable_diet_children", "% of children 6-23 months", "survey_estimate",
                  "children aged 6-23 months"),
    "NT_BW_LBW": ("low_birthweight_prevalence", "% of live births", "modelled_estimate", "live births"),
}
WHO_URL = "https://ghoapi.azureedge.net/api/NUTRITION_ANAEMIA_REPRODUCTIVEAGE_PREV"
WHO_NUMBER_URL = "https://ghoapi.azureedge.net/api/NUTRITION_ANAEMIA_REPRODUCTIVEAGE_NUM"
WHO_NUMBER = "WHO_ANAEMIA_NUM"
WHO_TOTAL = "PREGNANCYSTATUS_TOTAL"
WHO_DIFFERENCE = 0.1  # points; both publish one decimal
REQUIRED = ["REF_AREA", "INDICATOR", "TIME_PERIOD", "OBS_VALUE", "DATA_SOURCE", "DATA_SOURCE_PRIORITY"]
DIMENSIONS = ("SEX", "AGE", "WEALTH_QUINTILE", "RESIDENCE", "MATERNAL_EDU_LVL", "HEAD_OF_HOUSE")


def _num(v) -> float | None:
    return float(v) if v not in (None, "") else None


@register
class UnicefFeeding:
    dataset_id = "unicef-women-infant-nutrition"
    scope_kind = "AFRICA"
    method_version = "unicef-feeding/1.0.0"

    def acquire(self, scope: str) -> Acquired:
        _require_africa(scope)
        area, parts = "+".join(AFRICA), []
        for code in CODES:
            url = f"{SDMX}{area}.{code}._T._T._T._T._T._T"
            got = fetch(url, params={"format": "csv", "startPeriod": "2000"}, use_cache=False)
            parts.append({"code": code, "url": url, "csv": got.content.decode("utf-8-sig", errors="replace")})
        who = self._fetch_who(WHO_URL)
        numbers = self._fetch_who(WHO_NUMBER_URL)
        return Acquired(
            content=json.dumps({"unicef": parts, "who": who, "who_numbers": numbers}, sort_keys=True).encode(), source_url=SDMX,
            content_type="application/json",
            release_label="UNICEF SDMX NUTRITION dataflow (women, feeding, birthweight), retrieved "
                          + date.today().isoformat(),
            provider_modified_at=None, license="UNICEF data terms (to confirm); WHO dataset terms for anaemia",
            provider_metadata={"dataset_page": "https://data.unicef.org/topic/nutrition/",
                               "dataset_source": "UNICEF global databases; WHO Global Anaemia estimates",
                               "requests": [p["url"] for p in parts] + [WHO_URL, WHO_NUMBER_URL]}, suffix=".json")

    @staticmethod
    def _fetch_who(url: str) -> dict:
        """The national rows of a WHO indicator, or the error: WHO being out of reach never stops the UNICEF load."""
        try:
            got = fetch(url, params={"$filter": f"Dim2 eq '{WHO_TOTAL}' and SpatialDimType eq 'COUNTRY'"},
                        use_cache=False)
            return {"url": url, "rows": [
                {k: r.get(k) for k in ("SpatialDim", "TimeDim", "Dim2", "NumericValue", "Low", "High")}
                for r in json.loads(got.content)["value"] if r.get("SpatialDim") in AFRICA]}
        except (AcquisitionError, ValueError, KeyError) as e:
            return {"url": url, "error": f"{type(e).__name__}: {e}"[:200]}

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            doc = json.loads(content)
            parts, who = doc["unicef"], doc["who"]
        except (ValueError, KeyError, TypeError) as e:
            return ParseResult([], [], structural_error=f"Snapshot unreadable: {e}")
        rows: dict[tuple, dict] = {}
        issues: list[Issue] = []
        total = 0
        for part in parts:
            code = part["code"]
            try:
                df = pd.read_csv(io.StringIO(part["csv"]), dtype=str, keep_default_na=False)
            except Exception as e:  # noqa: BLE001
                return ParseResult([], [], structural_error=f"{code}: SDMX CSV unreadable: {e}", total_rows=total)
            missing = [c for c in REQUIRED if c not in df.columns]
            if missing:
                return ParseResult([], [], structural_error=f"{code}: schema change, missing {missing}", total_rows=total)
            total += len(df)
            secondary = 0
            for i, r in enumerate(df.to_dict("records"), start=2):
                iso3 = r["REF_AREA"].split(":")[0].strip()
                if iso3 not in AFRICA or r["INDICATOR"].split(":")[0].strip() != code:
                    continue
                if any(str(r.get(c, "_T")).split(":")[0].strip() not in ("_T", "") for c in DIMENSIONS):
                    continue  # a group is never read as the national figure
                if r["DATA_SOURCE_PRIORITY"].strip() == "0":
                    secondary += 1
                    continue
                ref = f"{iso3} {code} line {i}"
                try:
                    year = int(r["TIME_PERIOD"][:4])
                    v, lo, hi = _num(r["OBS_VALUE"]), _num(r.get("LOWER_BOUND")), _num(r.get("UPPER_BOUND"))
                except ValueError as e:
                    issues.append(Issue("error", "non_numeric_value", str(e), ref))
                    continue
                if v is not None and not 0 <= v <= 100:
                    issues.append(Issue("error", "out_of_range", f"percentage {v}", ref))
                    continue
                key = (iso3, code, r["TIME_PERIOD"])
                if key in rows:
                    issues.append(Issue("warning", "duplicate_key", "Repeated country/indicator/period; last kept", ref))
                rows[key] = {"iso3": iso3, "code": code, "year": year, "period": r["TIME_PERIOD"], "value": v,
                             "lower": lo, "upper": hi, "source": r["DATA_SOURCE"],
                             "status": r.get("OBS_STATUS", "").split(":")[0].strip(),
                             "edition": r.get("SERIES_FOOTNOTE", ""), "footnote": r.get("OBS_FOOTNOTE", ""),
                             "n": r.get("WGTD_SAMPL_SIZE") or None}
            if secondary:
                issues.append(Issue("warning", "secondary_source_skipped",
                                    f"{code}: {secondary} surveys UNICEF marks as not preferred for their year", None))
        self._check_who(rows, who, issues)
        self._numbers(rows, doc.get("who_numbers") or {}, issues)
        return ParseResult(list(rows.values()), issues, total_rows=total)

    @staticmethod
    def _check_who(rows: dict[tuple, dict], who: dict, issues: list[Issue]) -> None:
        """Put WHO's value beside each UNICEF anaemia row, and add the country-years only WHO has."""
        mine = [r for r in rows.values() if r["code"] == ANAEMIA]
        if "rows" not in who:
            issues.append(Issue("warning", "who_check_unavailable", who.get("error") or "WHO values missing", None))
            for r in mine:
                r["who_check"] = "unavailable"
            return
        theirs = {(w["SpatialDim"], int(w["TimeDim"])): w for w in who["rows"]
                  if w.get("Dim2") == WHO_TOTAL and w.get("NumericValue") is not None and w.get("SpatialDim") in AFRICA
                  and int(w["TimeDim"]) >= 2000}
        differ = 0
        for r in mine:
            w = theirs.pop((r["iso3"], r["year"]), None)
            if w is None or r["value"] is None:
                r["who_check"] = "no_who_value" if w is None else "no_unicef_value"
                if w is not None:  # UNICEF has the row without a value: WHO's is not lost
                    theirs[(r["iso3"], r["year"])] = w
                continue
            r["who_value"] = float(w["NumericValue"])
            r["who_check"] = "differs" if round(abs(r["who_value"] - r["value"]), 3) >= WHO_DIFFERENCE else "agrees"
            differ += r["who_check"] == "differs"
        if differ:
            issues.append(Issue("warning", "who_differs", f"{differ} anaemia values differ from WHO's", None))
        for (iso3, year), w in theirs.items():
            rows[(iso3, ANAEMIA, str(year))] = {
                "iso3": iso3, "code": ANAEMIA, "year": year, "period": str(year), "value": float(w["NumericValue"]),
                "lower": _num(w.get("Low")), "upper": _num(w.get("High")), "status": "", "n": None, "footnote": "",
                "source": "WHO Global Health Observatory", "edition": "", "who_check": "fallback"}

    @staticmethod
    def _numbers(rows: dict[tuple, dict], numbers: dict, issues: list[Issue]) -> None:
        """WHO's number of women with anaemia, from thousands to women."""
        if "rows" not in numbers:
            issues.append(Issue("warning", "who_numbers_unavailable", numbers.get("error") or "WHO numbers missing", None))
            return
        n = lambda v: None if v is None else round(float(v) * 1000)  # noqa: E731
        for w in numbers["rows"]:
            if w.get("Dim2") != WHO_TOTAL or w.get("NumericValue") is None or w.get("SpatialDim") not in AFRICA \
                    or int(w["TimeDim"]) < 2000:
                continue
            iso3, year = w["SpatialDim"], int(w["TimeDim"])
            if float(w["NumericValue"]) < 0:
                issues.append(Issue("error", "out_of_range", f"number {w['NumericValue']}", f"{iso3} {year}"))
                continue
            rows[(iso3, WHO_NUMBER, str(year))] = {
                "iso3": iso3, "code": WHO_NUMBER, "year": year, "period": str(year), "value": n(w["NumericValue"]),
                "lower": n(w.get("Low")), "upper": n(w.get("High")), "status": "", "n": None, "footnote": "",
                "source": "WHO Global Health Observatory", "edition": ""}

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            number = r["code"] == WHO_NUMBER
            ind, unit, ev, population = (
                ("anaemic_women", "women 15-49", "modelled_estimate", "women aged 15-49 years") if number
                else CODES[r["code"]])
            flags = [f"unicef_{OBS_STATUS.get(r['status'], r['status'].lower())}"] if r["status"] else []
            check = r.get("who_check")
            if check in ("differs", "fallback"):
                flags.append(f"who_{check}")
            has = r["value"] is not None
            who = {k: r[k] for k in ("who_check", "who_value") if k in r}
            out.append(dict(
                record_key=_key(self.dataset_id, r["iso3"], r["code"], r["period"]),
                source_record_id=f"{r['code']}/{r['iso3']}/{r['period']}",
                original_provider=r["source"] or "UNICEF global databases",
                upstream_key=f"unicef:{r['iso3']}:{r['code']}:{r['period']}", indicator_id=ind, evidence_type=ev,
                iso3=r["iso3"], geography_level="country", geography_label=r["iso3"], original_value=r["value"],
                original_unit=unit, value=r["value"], unit=unit,
                transformation="thousands to women" if number else "identity",
                period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
                availability="available" if has else "missing",
                missing_reason=None if has else "No value in the UNICEF release",
                validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                uncertainty={"lower_bound": r["lower"], "upper_bound": r["upper"], "type": "interval as published"}
                if r["lower"] is not None and r["upper"] is not None else None,
                attrs={"data_source": r["source"], "time_period": r["period"], "edition": r["edition"][:200],
                       "footnote": r["footnote"][:200], "weighted_sample_size": r["n"], "population": population, **who}))
        return out
