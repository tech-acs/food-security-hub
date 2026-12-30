"""Yearly public rasters summed or averaged per admin-1 unit: WorldPop population (A05) and FAO WaPOR water use (P10).

WorldPop: "Global 2015-2030" R2025A, constrained, 30 arc-second (about 1 km) counts adjusted to the UN national totals. Counts
are added up per unit from the 54 country files (a few MB each; the world file cannot be read in parts), on the same units cut at 1 km
(scripts/build_admin1_1km.py). People counted in a cell outside the country's units (coast, borders drawn differently) go to the
nearest unit within 15 cells (about 15 km); the few beyond are left out, and their share is kept with the release. The figures are model estimates for the year, not a census; the release is an alpha
version that WorldPop may change.

WaPOR: version 3 "actual evapotranspiration and interception", yearly, about 300 m, in mm: the water that soil, plants and
wet leaves gave off. The mean per unit, and that mean as % of the unit's own average over the years held (from 2018). It says
how much water the land used, not how much was available or whether it was used well.
"""
import csv
import io
import tempfile
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.adapters import chirps3, raster_grid
from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError

WORLDPOP = ("https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/{y}/{iso}/v1/1km_ua/constrained/"
            "{low}_pop_{y}_CN_1km_R2025A_UA_v1.tif")
WAPOR = "https://storage.googleapis.com/fao-gismgr-wapor-3-data/DATA/WAPOR-3/MAPSET/L1-AETI-A/WAPOR-3.L1-AETI-A.{y}.tif"
WAPOR_FIRST_YEAR, WAPOR_MIN_YEARS = 2018, 5
MIN_CELL_SHARE = 0.5
FINE = Path(__file__).resolve().parents[1] / "registry" / "data" / "admin1" / "admin1_1km.npz"
REACH = 15  # cells of about 1 km
WINDOW = 2048  # cells read at a time, a multiple of the files' 512-cell blocks


@lru_cache(maxsize=1)
def _fine():
    import numpy as np
    return np.load(FINE)  # an open archive: each country's grid is read when asked for


def fine_grid(iso3: str):
    """(1 km grid of the country's units, (top, left) of it in 30 arc-second cells from 38 N 26 W, unit codes by grid value - 1)."""
    z = _fine()
    return z[iso3], tuple(int(v) for v in z[iso3 + "_at"]), [str(c) for c in z[iso3 + "_codes"]]


def _units_of(grid, r, c):
    """Grid value (0 = none) of each cell (r, c); a cell just outside every unit, on a coast for example, takes the nearest one."""
    import numpy as np
    inside = (r >= 0) & (c >= 0) & (r < grid.shape[0]) & (c < grid.shape[1])
    unit = np.zeros(len(r), dtype=np.int64)
    unit[inside] = grid[r[inside], c[inside]]
    for k in np.flatnonzero(unit == 0):
        r0, c0 = max(r[k] - REACH, 0), max(c[k] - REACH, 0)
        near = grid[r0:max(r[k] + REACH + 1, 0), c0:max(c[k] + REACH + 1, 0)]
        y, x = np.nonzero(near)
        if len(y):
            d = (y + r0 - r[k]) ** 2 + (x + c0 - c[k]) ** 2
            if d.min() <= REACH ** 2:
                unit[k] = near[y[d.argmin()], x[d.argmin()]]
    return unit


def country_sums(path: str, iso3: str) -> tuple[dict[str, float], float]:
    """({unit code: people}, people counted in no unit) of one country's 30 arc-second count raster."""
    import numpy as np
    import rasterio
    from rasterio.windows import Window
    grid, (top, left), codes = fine_grid(iso3)
    with rasterio.Env(GDAL_CACHEMAX=16 * 1024 * 1024), rasterio.open(path) as ds:
        t = ds.transform
        row, col = (38 - t.f) * 120 - top, (t.c + 26) * 120 - left  # position of the file in the grid
        if ds.crs is None or ds.crs.to_epsg() != 4326 or abs(t.a * 120 - 1) > 1e-6 or max(abs(row - round(row)), abs(col - round(col))) > 0.01:
            raise ValueError(f"unexpected grid {ds.crs} {ds.width}x{ds.height} {tuple(t)[:6]}")
        # Window by window: some files cover far more than their country (Eritrea's is 43,200 x 17,280 cells, 3 GB in one piece).
        total, seen = np.zeros(len(codes) + 1), False
        for y0 in range(0, ds.height, WINDOW):
            for x0 in range(0, ds.width, WINDOW):
                w = Window(x0, y0, min(WINDOW, ds.width - x0), min(WINDOW, ds.height - y0))
                a = ds.read(1, window=w, masked=True).filled(0)
                r, c = np.nonzero(np.isfinite(a) & (a > 0))
                if not len(r):
                    continue
                seen, people = True, a[r, c].astype("float64")
                unit = _units_of(grid, r + y0 + round(row), c + x0 + round(col))
                total += np.bincount(unit, weights=people, minlength=len(codes) + 1)
    if not seen:
        raise ValueError("no population in the file")
    return {code: float(total[k]) for k, code in enumerate(codes, start=1)}, float(total[0])


class _Yearly:
    scope_kind = "AFRICA"
    provider = licence = page = label = url = ""

    def __init__(self, today: date | None = None):
        self.today = today

    def head(self, year: int) -> dict | None:
        for _ in range(3):
            try:
                r = httpx.head(self.url.format(y=year), timeout=60, follow_redirects=True)
            except httpx.HTTPError:
                continue
            if r.status_code == 200:
                return {"url": self.url.format(y=year), "modified": r.headers.get("last-modified")}
            if r.status_code in (403, 404):
                return None
        raise AcquisitionError(f"The server of {self.label} did not answer", "Retry later.")

    def pack(self, rows: list[list], files: list[dict], processing: str) -> Acquired:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["year", "unit", "value", "cells", "average", "years"])
        w.writerows(rows)
        stamps = [parsedate_to_datetime(f["modified"]) for f in files if f["modified"]]
        years = sorted({r[0] for r in rows})
        return Acquired(
            content=buf.getvalue().encode(), source_url=files[-1]["url"], content_type="text/csv",
            release_label=f"{self.label}, {years[0]}" + (f"-{years[-1]}" if len(years) > 1 else ""),
            provider_modified_at=max(stamps, default=None), license=self.licence,
            provider_metadata={"dataset_page": self.page, "files": files, "processing": processing,
                               "zones": {"checksum": chirps3.load_units()["checksum"]}}, suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows = list(csv.DictReader(io.StringIO(content.decode())))
        need = {"year", "unit", "value", "cells", "average", "years"}
        if not rows or not need <= set(rows[0]):
            return ParseResult([], [], structural_error=f"Schema change: missing {sorted(need - set(rows[0] if rows else ()))}")
        known, out, issues = chirps3.load_units()["by_idx"], [], []
        for i, r in enumerate(rows, start=2):
            try:
                row = {"year": int(r["year"]), "unit": int(r["unit"]), "cells": int(r["cells"]), "years": int(r["years"] or 0),
                       "value": float(r["value"]) if r["value"] else None, "average": float(r["average"]) if r["average"] else None}
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if row["unit"] not in known or (row["value"] is not None and row["value"] < 0):
                issues.append(Issue("error", "out_of_range", f"zone {r['unit']} value {r['value']}", f"line {i}"))
            else:
                out.append(row)
        return ParseResult(out, issues, total_rows=len(rows))

    def record(self, u: dict, r: dict, indicator: str, part: str, value, unit: str, evidence: str, how: str, why: str) -> dict:
        key = (u["code"], str(r["year"]), part)
        return dict(
            record_key=chirps3._key(self.dataset_id, u["iso3"], *key), source_record_id="/".join(key),
            upstream_key=f"{self.dataset_id}:{u['iso3']}:" + ":".join(key), indicator_id=indicator, original_provider=self.provider,
            evidence_type=evidence, iso3=u["iso3"], geography_level="admin1", geography_label=u["name"], boundary_version=u["boundary"][:80],
            period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31), original_value=value, original_unit=unit, value=value, unit=unit,
            transformation=how, availability="available" if value is not None else "missing", missing_reason=None if value is not None else why,
            validation_status="provisional", method_version=self.method_version, quality_flags=[],
            attrs={"n_pixels": u["cells"], "unit_code": u["code"], "boundary_licence": u["license"]})


@register
class WorldPopAdmin1(_Yearly):
    dataset_id = "worldpop-admin1"
    method_version = "worldpop-admin1/1.0.0"
    label = "WorldPop Global 2015-2030 R2025A"
    page = "https://hub.worldpop.org/geodata/listing?id=137"
    url = WORLDPOP
    licence = "Creative Commons Attribution 4.0 (CC BY 4.0)"
    provider = "WorldPop, University of Southampton (R2025A); admin-1 sums computed by the Hub"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one raster covers every member State)", "Use --country AFRICA")
        year = (self.today or datetime.now(UTC).date()).year
        units, files, rows, left, every = chirps3.load_units()["units"], [], [], 0.0, 0.0
        with tempfile.TemporaryDirectory(prefix="worldpop_") as tmp:
            for iso in sorted({u["iso3"] for u in units}):
                url, path = self.url.format(y=year, iso=iso, low=iso.lower()), Path(tmp) / f"{iso}.tif"
                stamp = raster_grid.download(url, path)
                try:
                    got, out = country_sums(path.as_posix(), iso)
                except (ValueError, OSError) as e:
                    raise AcquisitionError(f"The WorldPop raster of {iso} is not as expected: {e}", f"Compare {url} with {self.page}.") from e
                path.unlink()
                files.append({"url": url, "modified": stamp})
                rows += [[year, u["idx"], round(got[u["code"]]), u["cells"], "", ""] for u in units if u["iso3"] == iso]
                left, every = left + out, every + out + sum(got.values())
        if left > 0.01 * every:
            raise AcquisitionError(f"{100 * left / every:.1f}% of the people fall in no unit", "Check the zone grid against the WorldPop files.")
        a = self.pack(rows, files, "sum of the 30 arc-second counts per unit (Hub, rasterio)")
        a.provider_metadata["people_in_no_unit_pct"] = round(100 * left / every, 3)
        return a

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units = chirps3.load_units()["by_idx"]
        return [self.record(units[r["unit"]], r, "population_gridded_admin1", "pop", r["value"], "persons", "modelled_estimate",
                            "sum of the gridded counts over the unit", "No population count in this unit") for r in rows]


@register
class WaporEvapotranspiration(_Yearly):
    dataset_id = "fao-wapor-aeti"
    method_version = "fao-wapor-aeti/1.0.0"
    label = "WaPOR v3 actual evapotranspiration, yearly"
    page = "https://data.apps.fao.org/wapor"
    url = WAPOR
    licence = "FAO terms (attribution, non-commercial): WaPOR v3 states no licence in its catalogue, so the stricter reading is applied"
    provider = "FAO WaPOR v3; admin-1 means computed by the Hub"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one raster covers every member State)", "Use --country AFRICA")
        last = (self.today or datetime.now(UTC).date()).year - 1  # only complete years
        files, means = [], {}
        for y in range(WAPOR_FIRST_YEAR, last + 1):
            f = self.head(y)
            if f is None:
                continue
            try:
                mean, cells, _ = raster_grid.zone_stats(raster_grid.read_on_zones(f["url"], nodata=-9999, scale=0.1))
            except (ValueError, OSError) as e:
                raise AcquisitionError(f"The WaPOR raster of {y} is not as expected: {e}", f"Compare {f['url']} with {self.page}.") from e
            files.append(f)
            means[y] = (mean, cells)
        if not files:
            raise AcquisitionError("No WaPOR yearly raster was found", f"See {self.page} for the current addresses.")
        rows = []
        for u in chirps3.load_units()["units"]:
            i = u["idx"]
            got = {y: float(m[i]) for y, (m, c) in means.items() if c[i] >= MIN_CELL_SHARE * u["cells"] and m[i] == m[i]}
            avg = sum(got.values()) / len(got) if len(got) >= WAPOR_MIN_YEARS else None
            rows += [[y, i, f"{got[y]:.1f}" if y in got else "", int(means[y][1][i]), f"{avg:.1f}" if avg else "", len(got)] for y in means]
        return self.pack(rows, files, "mean of the cells of the file's 1.3 km copy on the 0.05 degree zone grid, then per unit (Hub, rasterio)")

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units, out = chirps3.load_units()["by_idx"], []
        why = "WaPOR has no value over most of this unit"
        for r in rows:
            u = units[r["unit"]]
            out.append(self.record(u, r, "evapotranspiration_mm", "aeti", r["value"], "mm per year", "modelled_estimate", "mean of the valid cells", why))
            pct = round(100 * r["value"] / r["average"], 1) if r["value"] is not None and r["average"] else None
            out.append(self.record(u, r, "evapotranspiration_pct_of_average", "aeti_pct", pct, "% of the unit's average", "modelled_estimate",
                                   f"value / mean of the years held from {WAPOR_FIRST_YEAR}", f"{why}, or fewer than {WAPOR_MIN_YEARS} years"))
            out[-1]["attrs"]["average_years"] = r["years"]
        return out
