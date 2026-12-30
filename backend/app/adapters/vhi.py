"""NOAA vegetation health per admin-1 unit, weekly, from the VIIRS satellites (P06 stand-in, M2/M5/M7).

Source: NOAA/NESDIS STAR, Blended Vegetation Health Product, 4 km, one GeoTIFF a week, open and without a key. The Vegetation
Health Index (VHI, 0-100) combines how green the vegetation is and how hot the surface is, each set against its own range of
past years for the same week: 50 is ordinary, and under 35 is vegetation stress in NOAA's and FAO's use. It is the VIIRS
successor of the MODIS and AVHRR series, so it does not end with MODIS.

What is computed: the mean VHI of the unit, and the share of its area under 35 (0.05 degree cells, each the mean of the
4 km cells in it). All land counts, not only cropland: FAO's ASI remains the cropland measure. Stress outside the growing
season means little, and deserts carry almost no signal.
"""
import csv
import io
import tempfile
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.adapters import chirps3, raster_grid
from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError

BASE = "https://www.star.nesdis.noaa.gov/data/pub0018/VHPdata4users/data/Blended_VH_4km/geo_TIFF/"
PAGE = "https://www.star.nesdis.noaa.gov/smcd/emb/vci/VH/index.php"
SIZE = (10000, 3616)
STRESS = 35
FIRST_WEEKS, WEEKS_PER_RUN = 26, 4  # a file is about 30 MB: the first load covers half a year, a few weeks at a time
MIN_CELL_SHARE = 0.5
INDICATORS = {"vegetation_health_index": "mean", "vegetation_stress_area_pct": "stress"}


def week_of(d: date) -> tuple[int, int]:
    """NOAA's week: 1 to 52, seven days each from 1 January; the last one takes the remaining days."""
    return d.year, min((d.timetuple().tm_yday - 1) // 7 + 1, 52)


def week_dates(year: int, week: int) -> tuple[date, date]:
    start = date(year, 1, 1) + timedelta(days=7 * (week - 1))
    return start, date(year, 12, 31) if week == 52 else start + timedelta(days=6)


def shift(year: int, week: int, n: int) -> tuple[int, int]:
    k = year * 52 + week - 1 + n
    return k // 52, k % 52 + 1


def file_url(year: int, week: int) -> str:
    return f"{BASE}VHP.G04.C07.j01.P{year}{week:03d}.VH.VHI.tif"


@register
class NoaaVegetationHealth:
    dataset_id = "noaa-star-vhi"
    method_version = "noaa-star-vhi/1.0.0"
    scope_kind = "AFRICA"
    max_catch_up_runs = 8

    def __init__(self, today: date | None = None):
        self.today = today

    def newest_stored(self) -> date | None:
        from sqlalchemy import func, select

        from app.db import session_scope
        from app.models import Observation
        with session_scope() as s:
            return s.scalar(select(func.max(Observation.period_start)).where(Observation.dataset_id == self.dataset_id))

    def due(self) -> list[tuple[int, int]]:
        """The finished weeks not yet stored, oldest first (the newest stored week is read again: NOAA may correct it)."""
        now = week_of((self.today or datetime.now(UTC).date()) - timedelta(days=7))
        newest = self.newest_stored()
        w = week_of(newest) if newest else shift(*now, 1 - FIRST_WEEKS)
        w = max(w, shift(*now, 1 - FIRST_WEEKS))
        out = []
        while w <= now:
            out.append(w)
            w = shift(*w, 1)
        return out

    def more_to_load(self) -> bool:
        return len(self.due()) > 2

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every member State)", "Use --country AFRICA")
        units = chirps3.load_units()
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["year", "week", "published", "unit", "vhi", "stress_pct", "cells"])
        files = []
        for year, week in self.due()[:WEEKS_PER_RUN + 1]:
            url = file_url(year, week)
            with tempfile.TemporaryDirectory(prefix="vhi_") as tmp:
                path = Path(tmp) / "vhi.tif"
                try:
                    stamp = raster_grid.download(url, path)
                    values = raster_grid.read_on_zones(str(path), nodata=-9999.0, size=SIZE)
                except AcquisitionError as e:
                    if e.status == 404 and files:
                        break  # the end of what is published
                    if e.status == 404:
                        continue
                    raise
                except (ValueError, OSError) as e:
                    raise AcquisitionError(f"The vegetation file is not as expected: {e}", f"Compare {url} with {PAGE}.") from e
            mean, cells, share = raster_grid.zone_stats(values, STRESS)
            published = parsedate_to_datetime(stamp).date().isoformat() if stamp else ""
            files.append({"url": url, "modified": stamp})
            for u in units["units"]:
                i = u["idx"]
                ok = cells[i] > 0
                w.writerow([year, week, published, i, f"{mean[i]:.2f}" if ok else "", f"{100 * share[i]:.2f}" if ok else "", int(cells[i])])
        if not files:
            raise AcquisitionError("No new weekly vegetation file is published yet", "Retry later.")
        stamps = [parsedate_to_datetime(f["modified"]) for f in files if f["modified"]]
        return Acquired(
            content=buf.getvalue().encode(), source_url=BASE, content_type="text/csv",
            release_label=f"Vegetation health, week files {files[0]['url'][-18:-11]} to {files[-1]['url'][-18:-11]}",
            provider_modified_at=max(stamps, default=None), license="Public domain (US NOAA); credit NOAA/NESDIS STAR",
            provider_metadata={"dataset_page": PAGE, "files": files, "zones": {"checksum": units["checksum"], "units": len(units["units"])},
                               "processing": "mean of the 4 km cells on the 0.05 degree zone grid, then per unit (Hub, rasterio)"},
            suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows = list(csv.DictReader(io.StringIO(content.decode())))
        need = {"year", "week", "published", "unit", "vhi", "stress_pct", "cells"}
        if not rows or not need <= set(rows[0]):
            return ParseResult([], [], structural_error=f"Schema change: missing {sorted(need - set(rows[0] if rows else ()))}")
        known, out, issues = chirps3.load_units()["by_idx"], [], []
        for i, r in enumerate(rows, start=2):
            try:
                row = {"year": int(r["year"]), "week": int(r["week"]), "unit": int(r["unit"]), "cells": int(r["cells"]),
                       "published": date.fromisoformat(r["published"]) if r["published"] else None,
                       "mean": float(r["vhi"]) if r["vhi"] else None, "stress": float(r["stress_pct"]) if r["stress_pct"] else None}
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if row["unit"] not in known or not 1 <= row["week"] <= 52:
                issues.append(Issue("error", "unknown_key", f"week {r['week']} zone {r['unit']}", f"line {i}"))
            elif any(v is not None and not 0 <= v <= 100 for v in (row["mean"], row["stress"])):
                issues.append(Issue("error", "out_of_range", f"index {r['vhi']}, share {r['stress_pct']}", f"line {i}"))
            else:
                out.append(row)
        return ParseResult(out, issues, total_rows=len(rows))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units, out = chirps3.load_units()["by_idx"], []
        for r in rows:
            u = units[r["unit"]]
            start, end = week_dates(r["year"], r["week"])
            enough = r["cells"] >= MIN_CELL_SHARE * u["cells"]
            for ind, part in INDICATORS.items():
                v = round(r[part], 1) if enough and r[part] is not None else None
                unit = "index (0-100)" if part == "mean" else "% of area"
                key = (u["code"], r["year"], f"w{r['week']:02d}", part)
                out.append(dict(
                    record_key=chirps3._key(self.dataset_id, u["iso3"], *key), source_record_id="/".join(map(str, key)),
                    upstream_key=f"vhi:{u['iso3']}:" + ":".join(map(str, key)), indicator_id=ind,
                    original_provider="NOAA/NESDIS STAR (VIIRS); admin-1 values computed by the Hub", evidence_type="modelled_estimate",
                    iso3=u["iso3"], geography_level="admin1", geography_label=u["name"], boundary_version=u["boundary"][:80],
                    period_start=start, period_end=end, publication_date=r["published"], original_value=v, original_unit=unit,
                    value=v, unit=unit,
                    transformation="mean of the valid cells" if part == "mean" else f"share of the valid cells with an index under {STRESS}",
                    availability="available" if v is not None else "missing",
                    missing_reason=None if v is not None else "NOAA gives no vegetation index over most of this unit (desert, water or cloud)",
                    validation_status="provisional", method_version=self.method_version, quality_flags=[],
                    attrs={"n_pixels": u["cells"], "valid_cells": r["cells"], "unit_code": u["code"], "year": r["year"], "week": r["week"],
                           "stress_below": STRESS, "boundary_licence": u["license"]}))
        return out
