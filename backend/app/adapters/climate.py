"""Existing climate and agricultural-stress products (M5), acquired as published tabular summaries.

WFP subnational rainfall indicators (HDX, CC BY), derived by WFP from CHIRPS v2 (A02): per admin unit and dekad,
10-day rainfall (mm) and 1-/3-month anomalies (% of the 1989-2018 average, 100 = normal). The 5-year file is used
to bound volume, and admin-1 rows only by default (`ADMIN_LEVELS`). Rows marked `forecast` (CHIRPS-GEFS) are
excluded: no local skill evaluation exists. `prelim` rows are stored with a flag; when WFP replaces them with
`final` values the record key is unchanged, so the pipeline records a revision and marks dependants stale.
`n_pixels` is kept as the area weight and coverage basis for national summaries.

FAO ASIS Agricultural Stress Index (P09): % of cropland with mean VHI below 35 over the season to date, per
admin-1 unit and dekad (season 1, in-season dekads only). Stored as an attributed modelled estimate. It is an
environmental stress indicator: it does not establish crop loss, yield or a food-insecurity phase.
"""
import hashlib
import io
import json
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, CsvRecords, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
HDX_API = "https://data.humdata.org/api/3/action"
ADMIN_LEVELS = (1,)
RAIN_FIELDS = {"rfh": ("rainfall_dekad_mm", "mm"), "r1q": ("rainfall_1m_anomaly_pct", "% of 1989-2018 average"),
               "r3q": ("rainfall_3m_anomaly_pct", "% of 1989-2018 average")}
RAIN_REQUIRED = ["date", "adm_level", "adm_id", "PCODE", "n_pixels", "rfh", "rfh_avg", "r1q", "r3q", "version"]
ASIS_URL = "https://www.fao.org/giews/earthobservation/asis/data/country/{iso3}/MAP_ASI/DATA/ASI_Dekad_Season1_data.csv"
ASIS_REQUIRED = ["Indicator", "ADM1_CODE", "Province", "Land_Type", "Date", "Data", "Unit"]
ASIS_FIRST_YEAR = 2015


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def dekad_end(d: date) -> date:
    """Last day of the dekad starting at d (1-10, 11-20, 21-end of month); dekads have 8-11 days."""
    if d.day < 21:
        return d.replace(day=d.day + 9)
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def _country(scope: str) -> str:
    if scope not in ISO3:
        raise AcquisitionError(f"Scope must be an ECA member ISO3 code, got '{scope}'", "Use --country ETH")
    return scope


@register
class WfpHdxRainfall:
    dataset_id = "wfp-hdx-rainfall"
    method_version = "wfp-hdx-rainfall/1.0.0"
    harmonize_batch = 1000  # three observations per row

    def acquire(self, scope: str) -> Acquired:
        iso = _country(scope).lower()
        try:
            pkg = json.loads(fetch(f"{HDX_API}/package_show", params={"id": f"{iso}-rainfall-subnational"},
                                   use_cache=False).content)["result"]
        except AcquisitionError as e:
            if e.status == 404:
                raise AcquisitionError(f"No WFP subnational rainfall dataset on HDX for {scope}",
                                       "Record rainfall as missing; consider direct CHIRPS processing (needs a raster stack).",
                                       unavailable=True) from e
            raise
        res = next((r for r in pkg["resources"] if r.get("name", "").endswith("-5ytd.csv")), None)
        if res is None:
            raise AcquisitionError(f"HDX package {pkg['name']} has no 5-year rainfall CSV",
                                   "Inspect the package; WFP may have renamed resources.")
        got = fetch(res["url"])
        return Acquired(content=got.content, source_url=res["url"], content_type=got.headers.get("content-type"),
                        release_label=f"{pkg['name']} / {res['name']} / modified {res.get('last_modified')}",
                        provider_modified_at=datetime.fromisoformat(res["last_modified"]) if res.get("last_modified") else None,
                        license=pkg.get("license_title"),
                        provider_metadata={"package": pkg["name"], "resource_id": res["id"],
                                           "dataset_page": f"https://data.humdata.org/dataset/{pkg['name']}",
                                           "dataset_source": pkg.get("dataset_source"),
                                           "upstream": "CHIRPS v2 (Climate Hazards Center, UCSB), processed by WFP"},
                        suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            return self._parse(CsvRecords(content, usecols=lambda c: c in RAIN_REQUIRED))
        except ValueError as e:  # pandas parser, empty-file and decoding errors are all ValueErrors
            return ParseResult([], [], structural_error=f"CSV unreadable: {e}")

    @staticmethod
    def _parse(records: CsvRecords) -> ParseResult:
        """Most rows are finer admin levels: read in chunks, only the levels kept become Python rows."""
        missing = [c for c in RAIN_REQUIRED if c not in records.columns]
        if missing:
            return ParseResult([], [], structural_error=f"Schema change: missing {missing}",
                               total_rows=sum(1 for _ in records))
        rows, issues, forecasts, total = [], [], 0, 0
        for i, r in records:
            total += 1
            if r["version"] == "forecast":
                forecasts += 1
                continue
            try:
                level = int(float(r["adm_level"]))
                if level not in ADMIN_LEVELS:
                    continue
                d = date.fromisoformat(r["date"][:10])
                vals = {f: (float(r[f]) if r[f] != "" else None) for f in RAIN_FIELDS}
                px = float(r["n_pixels"]) if r["n_pixels"] else None
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if d.day not in (1, 11, 21):
                issues.append(Issue("error", "invalid_dekad", f"date {d} is not a dekad start", f"line {i}"))
                continue
            if vals["rfh"] is not None and vals["rfh"] < 0:
                issues.append(Issue("error", "negative_value", f"rainfall {vals['rfh']}", f"line {i}"))
                continue
            rows.append({"date": d, "level": level, "adm_id": r["adm_id"], "pcode": r["PCODE"], "n_pixels": px,
                         "version": r["version"], "rfh_avg": float(r["rfh_avg"]) if r["rfh_avg"] else None, **vals})
        if forecasts:
            issues.append(Issue("warning", "forecast_excluded",
                                f"{forecasts} CHIRPS-GEFS forecast rows excluded (no evaluated local skill)", None))
        # Unit identity: the PCODE, unless WFP publishes several units under one PCODE (e.g. CPV 'CV20'); then the
        # WFP adm_id qualifies it so each unit keeps its own series and pixel weight.
        ids_per_pcode: dict[tuple, set] = {}
        for r in rows:
            ids_per_pcode.setdefault((r["level"], r["pcode"]), set()).add(r["adm_id"])
        shared = sorted(p for (_, p), ids in ids_per_pcode.items() if len(ids) > 1 or not p)
        for r in rows:
            r["unit"] = f"{r['pcode'] or 'adm'}:{r['adm_id']}" if (r["pcode"] in shared or not r["pcode"]) else r["pcode"]
        if shared:
            issues.append(Issue("warning", "shared_pcode", f"PCODE(s) {shared[:10]} cover several WFP units; "
                                                           "labelled PCODE:adm_id", None))
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            end = dekad_end(r["date"])
            for f, (ind, unit) in RAIN_FIELDS.items():
                v = r[f]
                transformation = "identity (dekad total over its actual length)" if f == "rfh" else "identity"
                out.append(dict(
                    record_key=_key(self.dataset_id, scope, r["level"], r["unit"], r["date"], f),
                    source_record_id=f"{r['pcode']}/{r['date']}/{f}",
                    original_provider="Climate Hazards Center (CHIRPS v2), processed by WFP",
                    upstream_key=f"chirps2:{scope}:{r['unit']}:{r['date']}:{f}", indicator_id=ind,
                    evidence_type="modelled_estimate", iso3=scope,  # satellite-station blended estimate
                    geography_level=f"admin{r['level']}", geography_label=r["unit"],
                    boundary_version=f"WFP adm_id {r['adm_id']}", original_value=v, original_unit=unit, value=v,
                    unit=unit, transformation=transformation,
                    period_start=r["date"], period_end=end,  # the dekad the value is stamped at; see attrs.window
                    availability="available" if v is not None else "missing",
                    missing_reason=None if v is not None else "No value for this unit and dekad",
                    validation_status="provisional",
                    quality_flags=["prelim"] if r["version"] == "prelim" else [],
                    method_version=self.method_version,
                    attrs={"n_pixels": r["n_pixels"], "adm_id": r["adm_id"], "version": r["version"],
                           "dekad_days": (end - r["date"]).days + 1, "baseline": "1989-2018",
                           "window": {"rfh": "dekad", "r1q": "1 month ending this dekad",
                                      "r3q": "3 months ending this dekad"}[f],
                           "rfh_avg_mm": r["rfh_avg"] if f == "rfh" else None}))
        return out


@register
class FaoAsisAsi:
    dataset_id = "fao-asis-asi"
    method_version = "fao-asis-asi/1.0.0"
    harmonize_batch = 2000

    def acquire(self, scope: str) -> Acquired:
        iso3 = _country(scope)
        url = ASIS_URL.format(iso3=iso3)
        got = fetch(url)
        if got.content.count(b"\n") <= 1:
            raise AcquisitionError(f"FAO ASIS publishes no ASI rows for {iso3} (header-only file)",
                                   "Record agricultural stress as missing for this country.", unavailable=True)
        return Acquired(content=got.content, source_url=url, content_type=got.headers.get("content-type"),
                        release_label=f"FAO ASIS ASI dekadal season 1, {iso3}, last-modified "
                                      f"{got.headers.get('last-modified', 'unknown')}",
                        provider_modified_at=None,
                        license="FAO terms of use: non-commercial use with attribution",
                        provider_metadata={"dataset_page": f"https://www.fao.org/giews/earthobservation/country/index.jsp?code={iso3}",
                                           "dataset_source": "FAO GIEWS Agricultural Stress Index System",
                                           "http_last_modified": got.headers.get("last-modified")}, suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        import pandas as pd
        try:
            content.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "cp1252"  # some ASIS country files (e.g. CMR, CIV, MAR) are Windows-1252
        try:
            read = lambda **kw: pd.read_csv(io.BytesIO(content), encoding=encoding, dtype=str, keep_default_na=False,  # noqa: E731
                                            skipinitialspace=True, **kw)
            columns = [c.strip() for c in read(nrows=0).columns]
            missing = [c for c in ASIS_REQUIRED if c not in columns]
            if missing:
                return ParseResult([], [], structural_error=f"Schema change: missing {missing}",
                                   total_rows=max(content.count(b"\n") - 1, 0))
            # in chunks, and only the columns used: a whole country file as Python strings needs about 350 MB
            with read(usecols=lambda c: c.strip() in ASIS_REQUIRED, chunksize=10_000) as chunks:
                return self._rows(r for df in chunks for r in df.rename(columns=str.strip).to_dict("records"))
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"CSV unreadable: {e}")

    @staticmethod
    def _rows(records) -> ParseResult:
        rows, issues, i = [], [], 1
        for i, r in enumerate(records, start=2):
            try:
                d = date.fromisoformat(r["Date"].strip()[:10])
                if d.year < ASIS_FIRST_YEAR:
                    continue
                v = float(r["Data"]) if r["Data"].strip() else None
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if v is not None and not 0 <= v <= 100:
                issues.append(Issue("error", "out_of_range", f"ASI {v} outside 0-100", f"line {i}"))
                continue
            if "VHI below 35" not in r["Unit"]:
                issues.append(Issue("error", "unit_change", f"unexpected unit '{r['Unit'].strip()}'", f"line {i}"))
                continue
            rows.append({"date": d, "adm1": r["ADM1_CODE"].strip(), "province": r["Province"].strip(),
                         "land": r["Land_Type"].strip(), "value": v})
        return ParseResult(rows, issues, total_rows=i - 1)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            out.append(dict(
                record_key=_key(self.dataset_id, scope, r["adm1"], r["land"], r["date"]),
                source_record_id=f"{scope}/{r['adm1']}/{r['date']}", original_provider="FAO GIEWS (ASIS)",
                upstream_key=f"asis:{r['adm1']}:{r['land']}:{r['date']}", indicator_id="agricultural_stress_index",
                evidence_type="modelled_estimate", iso3=scope, geography_level="admin1",
                geography_label=r["province"], boundary_version=f"GAUL ADM1 {r['adm1']}",
                original_value=r["value"], original_unit="% of area with mean VHI below 35",
                value=r["value"], unit="% of cropland area", transformation="identity",
                period_start=r["date"], period_end=dekad_end(r["date"]),
                availability="available" if r["value"] is not None else "missing",
                missing_reason=None if r["value"] is not None else "No ASI value for this dekad",
                validation_status="provisional", quality_flags=[], method_version=self.method_version,
                attrs={"land_type": r["land"], "season": "season 1", "threshold": "mean VHI < 35",
                       "mask": "FAO ASIS crop area mask", "adm1_code": r["adm1"],
                       "interpretation": "Environmental stress indicator; not crop loss, yield or a food-insecurity phase."}))
        return out
