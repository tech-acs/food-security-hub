"""FAOSTAT Crops and livestock products (QCL), Africa bulk file (wide format with per-value flags).

Scope is 'AFRICA' (one file covers every member State). Only the configured staple items, elements
(production, area harvested, yield) and years >= FAO_FIRST_YEAR are loaded, which bounds the volume.
FAO flags determine evidence type: A/X official (X = external organization), E estimated, I imputed,
M missing (stored as null with a reason).
"""
import hashlib
import io
import zipfile
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.adapters.wfp_hdx import _upsert_many
from app.models import Commodity
from app.registry.commodities import FAO_ELEMENTS, FAO_FIRST_YEAR, FAO_FLAG_EVIDENCE, FAO_ITEMS
from app.registry.countries import COUNTRIES

URL = "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_Africa.zip"
INDEX = "https://bulks-faostat.fao.org/production/datasets_E.json"
M49_TO_ISO3 = {m49: iso3 for iso3, _, m49, *_ in COUNTRIES}
FORMER = {736: "Sudan (former), pre-2012 boundary", 230: "Ethiopia PDR (former)"}
REQUIRED = ["Area Code (M49)", "Area", "Item Code", "Item", "Element Code", "Element", "Unit"]


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


@register
class FaostatQcl:
    dataset_id = "faostat-bulk-qcl"
    scope_kind = "AFRICA"
    method_version = "faostat-qcl/1.0.0"
    row_error_ratio = 0.05
    harmonize_batch = 2000

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("FAOSTAT QCL adapter scope must be 'AFRICA'", "Use --country AFRICA")
        import json
        updated = None
        try:
            idx = json.loads(fetch(INDEX, use_cache=False).content)
            for d in idx["Datasets"]["Dataset"]:
                if d["DatasetCode"] == "QCL":
                    updated = d.get("DateUpdate")
        except AcquisitionError:
            pass
        got = fetch(URL)
        from datetime import datetime
        return Acquired(content=got.content, source_url=URL, content_type=got.headers.get("content-type"),
                        release_label=f"FAOSTAT QCL Africa bulk, dataset update {updated}",
                        provider_modified_at=datetime.fromisoformat(updated) if updated else None,
                        license="FAO statistical database terms (verify current licence)",
                        provider_metadata={"dataset_page": "https://www.fao.org/faostat/en/#data/QCL",
                                           "dataset_update": updated, "dataset_source": "FAO Statistics Division"},
                        suffix=".zip")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            z = zipfile.ZipFile(io.BytesIO(content))
            name = next(n for n in z.namelist() if n.endswith("_Africa.csv"))
            read = lambda **kw: pd.read_csv(z.open(name), encoding="latin-1", dtype=str, keep_default_na=False, **kw)  # noqa: E731
            columns = list(read(nrows=0).columns)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"Bulk file unreadable: {e}")
        missing = [c for c in REQUIRED if c not in columns]
        years = sorted(int(c[1:]) for c in columns if c.startswith("Y") and c[1:].isdigit())
        if missing or not years:
            return ParseResult([], [], structural_error=f"Schema change: missing {missing or 'year columns'}")
        years = [y for y in years if y >= FAO_FIRST_YEAR]
        wanted = {*REQUIRED, "Item Code (CPC)", *(f"Y{y}{x}" for y in years for x in ("", "F", "N"))}
        # In chunks and without the years left out: as Python strings the whole file (all items since 1961) needs more
        # memory than the API host has left beside the API.
        chunks = read(usecols=lambda c: c in wanted, chunksize=2000)
        issues, rows, unmapped = [], [], set()
        try:
            total = self._rows((r for df in chunks for r in df.to_dict("records")), years, rows, issues, unmapped)
        except (ValueError, zipfile.BadZipFile) as e:  # a file that breaks part-way through
            return ParseResult([], [], structural_error=f"Bulk file unreadable: {e}")
        return ParseResult(rows, issues, total_rows=total)

    @staticmethod
    def _rows(records, years: list[int], rows: list[dict], issues: list[Issue], unmapped: set) -> int:
        """Append the wanted rows and the problems found; returns the number of rows read."""
        i = 1
        for i, r in enumerate(records, start=2):
            try:
                item, elem, m49 = int(r["Item Code"]), int(r["Element Code"]), int(r["Area Code (M49)"].strip("'"))
            except ValueError:
                issues.append(Issue("error", "invalid_identifier", "Non-numeric item/element/area code", f"line {i}"))
                continue
            if item not in FAO_ITEMS or elem not in FAO_ELEMENTS:
                continue
            iso3 = M49_TO_ISO3.get(m49)
            if iso3 is None:
                if m49 in FORMER and m49 not in unmapped:
                    issues.append(Issue("warning", "boundary_change",
                                        f"{FORMER[m49]} series kept out of current-boundary country series", f"line {i}"))
                unmapped.add(m49)
                continue
            for y in years:
                raw, flag = r.get(f"Y{y}", ""), r.get(f"Y{y}F", "")
                if raw == "" and flag != "M":
                    continue
                try:
                    val = float(raw) if raw != "" else None
                except ValueError:
                    issues.append(Issue("error", "non_numeric_value", f"'{raw}' for {y}", f"line {i}"))
                    continue
                if val is not None and val < 0:
                    issues.append(Issue("error", "negative_value", f"{val} for {y}", f"line {i}"))
                    continue
                rows.append(dict(iso3=iso3, item=item, item_name=r["Item"], cpc=r.get("Item Code (CPC)", "").strip("'"),
                                 elem=elem, unit=r["Unit"], year=y, value=val, flag=flag, note=r.get(f"Y{y}N", ""),
                                 line=i))
        return i - 1

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        comms = {f"fao:{r['item']}": dict(id=f"fao:{r['item']}", name=r["item_name"], category="FAOSTAT crop item",
                                          source_system="faostat", source_code=str(r["item"])) for r in rows}
        _upsert_many(s, Commodity, comms)
        out = []
        for r in rows:
            ind = FAO_ELEMENTS[r["elem"]]
            unit, value, note = r["unit"], r["value"], "identity"
            if ind == "crop_yield" and unit == "100 g/ha" and value is not None:
                value, unit, note = value / 10, "kg/ha", "100 g/ha / 10 = kg/ha"
            ev, flags = FAO_FLAG_EVIDENCE.get(r["flag"], ("official_statistic", [f"fao_flag_{r['flag']}"]))
            missing = r["value"] is None
            out.append(dict(
                record_key=_key(self.dataset_id, r["iso3"], r["item"], r["elem"], r["year"]),
                source_record_id=f"{r['iso3']}/{r['item']}/{r['elem']}/{r['year']}",
                original_provider="FAO Statistics Division (national reporting and FAO estimates)",
                upstream_key=f"production:{r['iso3']}:{ind}:fao{r['item']}:{r['year']}",
                indicator_id=ind, evidence_type=ev, iso3=r["iso3"], geography_level="country",
                geography_label=r["iso3"], commodity_id=f"fao:{r['item']}",
                original_value=r["value"], original_unit=r["unit"], value=value,
                unit={"production_quantity": "t", "area_harvested": "ha"}.get(ind, unit),
                transformation=note, period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
                publication_date=release.provider_modified_at.date() if release.provider_modified_at else None,
                availability="missing" if missing else "available",
                missing_reason="FAOSTAT flag M: missing value; data cannot exist" if missing else None,
                validation_status="provisional", quality_flags=flags + ([] if r["flag"] else ["no_flag"]),
                method_version=self.method_version,
                attrs={"fao_flag": r["flag"], "fao_note": r["note"], "cpc": r["cpc"],
                       "reference_year_note": "FAOSTAT reference year; national crop-year practice varies"},
            ))
        return out
