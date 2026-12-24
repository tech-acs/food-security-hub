"""FAO Data in Emergencies (DIEM) household surveys, food security theme (P03), aggregated file on HDX (CC BY 4.0).

One CSV covers every monitored country (scope 'AFRICA'): one row per admin-1 or admin-2 unit and survey round, with
weighted shares of the households interviewed. The file has no national row and the Hub never computes one: the
surveys cover the units FAO monitors, mostly agricultural households, not a country.

Stored per unit and round, dated by the fieldwork:
- `food_consumption_poor_pct`, `food_consumption_borderline_pct`: households by food consumption group (`fcg_1`,
  `fcg_2`; `fcg_3`, acceptable, stays in attrs). A blank group next to published ones means no household in it.
- `rcsi_mean`: weighted mean reduced Coping Strategies Index, with FAO's interval. Recent rounds only.
The group codes are not explained in the file; they were checked against the score columns (2026-12-24: `fcg_1`
falls and `fcg_3` rises with the mean food consumption score).

FAO's modelled FIES columns are left out: they describe these households, and would be read as SDG 2.1.2.
"""
import hashlib
import json
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, CsvRecords, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
HDX_API = "https://data.humdata.org/api/3/action"
PACKAGE = "fao-diem-monitoring-system-household-surveys-aggregated-data"
THEME = "food_security_thematic_area"
ID_COLS = ("adm0_iso3", "adm1_name", "adm1_pcode", "adm_name", "adm_pcode", "adm_level", "round", "coll_start_date",
           "coll_end_date", "surveys")
VALUE_COLS = ("fcg_1", "fcg_2", "fcg_3", "rcsi_score_wmean", "rcsi_score_ci_low", "rcsi_score_ci_high", "fcs_wmean")
SMALL_SAMPLE = 30  # households: below this a share moves by several points with one answer
LICENSE = "CC BY 4.0 (FAO DIEM aggregated data; FAO Statistical Database Terms of Use)"
MEASURES = (("food_consumption_poor_pct", "poor", "% of households interviewed"),
            ("food_consumption_borderline_pct", "borderline", "% of households interviewed"),
            ("rcsi_mean", "rcsi", "rCSI score (0-56)"))


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _day(s: str) -> date:
    return datetime.strptime(s.split()[0], "%m/%d/%Y").date()


def _num(s: str) -> float | None:
    return float(s) if s.strip() else None


@register
class FaoDiemFoodSecurity:
    dataset_id = "fao-diem-food-security"
    method_version = "fao-diem-fs/1.0.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every country)", "Use --country AFRICA")
        pkg = json.loads(fetch(f"{HDX_API}/package_show", params={"id": PACKAGE}, use_cache=False).content)["result"]
        res = next((r for r in pkg["resources"] if THEME in r["name"] and (r.get("format") or "").upper() == "CSV"), None)
        if res is None:
            raise AcquisitionError(f"HDX package {PACKAGE} has no CSV for the food security theme",
                                   "Inspect the package; FAO may have renamed the files.")
        got = fetch(res["url"])
        modified = res.get("last_modified")
        return Acquired(content=got.content, source_url=res["url"], content_type=got.headers.get("content-type"),
                        release_label=f"{res['name']} / modified {modified}",
                        provider_modified_at=datetime.fromisoformat(modified) if modified else None, license=LICENSE,
                        provider_metadata={"package": pkg["name"], "resource_id": res["id"],
                                           "dataset_page": f"https://data.humdata.org/dataset/{pkg['name']}",
                                           "licence_note": (pkg.get("license_other") or "")[:500]}, suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        wanted = set(ID_COLS + VALUE_COLS)
        try:
            records = CsvRecords(content, usecols=lambda c: c.lstrip("\ufeff") in wanted)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"CSV unreadable: {e}")
        missing = sorted(wanted - {c.lstrip("\ufeff") for c in records.columns})
        if missing:
            return ParseResult([], [], structural_error=f"Schema change: missing {missing}")
        issues, by_unit, total = [], {}, 0
        for line, r in records:
            total += 1
            iso3 = r["adm0_iso3"].strip().upper()
            if iso3 not in ISO3:
                continue
            ref = f"line {line}"
            try:
                level, rnd = int(r["adm_level"]), int(r["round"])
                start, end = _day(r["coll_start_date"]), _day(r["coll_end_date"])
                n = int(float(r["surveys"]))
                v = {c: _num(r[c]) for c in VALUE_COLS}
            except (ValueError, IndexError) as e:
                issues.append(Issue("error", "invalid_value", str(e), ref))
                continue
            groups = [v["fcg_1"], v["fcg_2"], v["fcg_3"]]
            if any(g is not None for g in groups):
                groups = [g or 0.0 for g in groups]
                if abs(sum(groups) - 100) > 1:
                    issues.append(Issue("error", "groups_not_100", f"food consumption groups sum to {sum(groups):.1f}", ref))
                    continue
            rcsi = v["rcsi_score_wmean"]
            if level not in (1, 2) or end < start or (rcsi is not None and not 0 <= rcsi <= 56):
                issues.append(Issue("error", "invalid_value", f"level {level}, {start} to {end}, rCSI {rcsi}", ref))
                continue
            row = {"iso3": iso3, "level": level, "round": rnd, "start": start, "end": end, "households": n,
                   "adm1": r["adm1_name"].strip(), "adm1_pcode": r["adm1_pcode"].strip(),
                   "unit": r["adm_name"].strip(), "pcode": r["adm_pcode"].strip(), "poor": groups[0],
                   "borderline": groups[1], "acceptable": groups[2], "rcsi": rcsi,
                   "rcsi_ci": (v["rcsi_score_ci_low"], v["rcsi_score_ci_high"]), "fcs": v["fcs_wmean"], "ref": ref}
            by_unit.setdefault((iso3, level, row["pcode"], rnd), []).append(row)
        rows = []
        for (iso3, _, pcode, rnd), rs in by_unit.items():
            if len(rs) > 1:  # two published rows for one unit and round: neither can be preferred
                issues.append(Issue("error", "duplicate_unit", f"{iso3} {pcode} round {rnd} published {len(rs)} times",
                                    ", ".join(r["ref"] for r in rs)))
                continue
            rows += rs
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            level = f"admin{r['level']}"
            for indicator, field, unit in MEASURES:
                value = r[field]
                if value is None:
                    continue  # the round did not publish this measure
                sid = f"{r['iso3']}/{r['pcode']}/round {r['round']}/{field}"
                lo, hi = r["rcsi_ci"] if field == "rcsi" else (None, None)
                out.append(dict(
                    record_key=_key(self.dataset_id, r["iso3"], level, r["pcode"], r["round"], field),
                    source_record_id=sid, upstream_key=f"diem:{sid}"[:200], original_provider="FAO Data in Emergencies (DIEM)",
                    indicator_id=indicator, evidence_type="survey_estimate", iso3=r["iso3"], geography_level=level,
                    geography_label=f"{r['unit']}, {r['adm1']}" if r["level"] == 2 else r["unit"],
                    boundary_version="names and P-codes as published by DIEM", original_value=value, original_unit=unit,
                    value=round(value, 4), unit=unit, transformation="identity", period_start=r["start"],
                    period_end=r["end"], availability="available", validation_status="provisional",
                    quality_flags=["small_sample"] if r["households"] < SMALL_SAMPLE else [],
                    uncertainty={"lower_bound": lo, "upper_bound": hi, "basis": "interval published by FAO DIEM"}
                    if lo is not None and hi is not None else None,
                    denominator={"households_interviewed": r["households"], "basis": "households interviewed in the unit"},
                    method_version=self.method_version,
                    attrs={"round": r["round"], "households": r["households"], "unit": r["unit"], "pcode": r["pcode"],
                           "admin1_name": r["adm1"], "admin1_pcode": r["adm1_pcode"]}
                    | ({"acceptable_pct": r["acceptable"], "mean_fcs": r["fcs"]} if field == "poor" else {})))
        return out
