"""CHIRPS v3 rainfall per admin-1 unit, processed by the Hub from the published rasters (A02).

Why: WFP's HDX tables (`wfp-hdx-rainfall`) are CHIRPS v2, whose production ends after December 2026, and WFP has
not moved them to v3. WFP does publish the CHIRPS v3 dekadal rasters themselves (Cloud-Optimized GeoTIFFs on
Source Cooperative, CC BY 4.0), so the Hub reads those and computes the admin-1 statistics itself.

What is read, per dekad (scope 'AFRICA', one pass covers every member State):
- `chirps-dekad/v3.0` (final, about six weeks behind) or, for dekads with no final raster yet,
  `chirps-dekad-prelim/v3.0` (a few days behind; stored with the `prelim` flag). When the final raster appears,
  the record key is unchanged, so the pipeline records a revision and marks dependent products stale.
- Only the Africa window of each raster (HTTP range reads; the file is never downloaded whole).

What is computed (no interpolation, no resampling: the zone grid is the CHIRPS grid):
- rainfall_dekad_mm: mean of the valid 0.05 degree cells whose centre lies in the unit (pixel mean).
- rainfall_1m_anomaly_pct / rainfall_3m_anomaly_pct: rainfall over the 3 / 9 dekads ending in the dekad as a
  percentage of the 1991-2020 average for the same dekads (100 = normal). The unit's average is the mean of its
  30 yearly dekad means (scripts/build_chirps_lta.py), so the ratio is of unit totals, not a mean of cell ratios,
  and a dry cell with a near-zero average cannot dominate it. Windows with a baseline total under
  LOW_BASELINE_MM carry the `low_baseline` flag: a large percentage on a few millimetres means little.
- The baseline differs from the v2 series (1989-2018), so the two are separate series: never joined, compared
  or used together in one summary.

Admin-1 units: geoBoundaries gbOpen ADM1 clipped to the UN Geospatial country polygons (scripts/
build_chirps_admin1.py); Western Sahara and the undetermined areas belong to no unit. CHIRPS-GEFS forecasts are
not read.
"""
import csv
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.climate import dekad_end
from app.adapters.http import AcquisitionError

OUT_DIR = Path(__file__).resolve().parents[1] / "registry" / "data" / "chirps3"
SOURCE = "https://data.source.coop/wfp"
FINAL = SOURCE + "/chirps-dekad/v3.0/{y}/{m:02d}/{d:02d}/chirps-v3.0.{y}.{m:02d}.{k}.tif"
PRELIM = SOURCE + "/chirps-dekad-prelim/v3.0/{y}/{m:02d}/{d:02d}/chirps-v3.0.{y}.{m:02d}.{k}.tif"
# Africa window of the CHIRPS v3 global grid (0.05 degrees, 180W-180E, 60N-60S): 26W-64E, 47S-38N.
GRID = {"res": 0.05, "west": -26.0, "north": 38.0, "width": 1800, "height": 1700, "col_off": 3080, "row_off": 440,
        "global_width": 7200, "global_height": 2400}
FIRST_DEKAD = date(2021, 1, 1)  # history from here: five years, as the v2 tables held
REFRESH_DEKADS = 7  # once current, each load re-reads the last 7 dekads stored: final rasters replace the
#                     preliminary ones 4-5 dekads later (2026-12-15: final to Oct d3, preliminary to Dec d1)
MAX_NEW_DEKADS = 12  # a catch-up run adds 12 new dekads and re-reads none (~28,000 rows). On the 512 MB host a run
#                     of 30 target dekads (70,000 rows, 28,000 of them re-read) ran out of memory
BEHIND_DAYS = 45  # newest stored dekad older than this: another chunk is due
LOOKBACK = 8  # a 3-month anomaly needs the 8 dekads before the first dekad stored
LOW_BASELINE_MM = {"1m": 10.0, "3m": 30.0}
WINDOWS = {"rainfall_1m_anomaly_pct": ("1m", 3), "rainfall_3m_anomaly_pct": ("3m", 9)}
BASELINE = "1991-2020"
GDAL_ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
            "GDAL_HTTP_MAX_RETRY": "4", "GDAL_HTTP_RETRY_DELAY": "2", "GDAL_HTTP_TIMEOUT": "60",
            "VSI_CACHE": "FALSE",
            # GDAL's block cache defaults to 5% of the RAM it detects, which in a container can be the host's:
            # cap it, since each window is read once (the API host has 512 MB in all).
            "GDAL_CACHEMAX": 32 * 1024 * 1024}  # bytes (rasterio passes it to GDALSetCacheMax64)


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def dekad_start(d: date) -> date:
    return d.replace(day=1 if d.day < 11 else 11 if d.day < 21 else 21)


def next_dekad(d: date) -> date:
    return dekad_end(d) + timedelta(days=1)


def prev_dekad(d: date) -> date:
    return dekad_start(d - timedelta(days=1))


def dekad_index(d: date) -> int:
    """0-35: position of the dekad in the year."""
    return (d.month - 1) * 3 + (0 if d.day < 11 else 1 if d.day < 21 else 2)


def dekads(start: date, end: date) -> list[date]:
    out, d = [], dekad_start(start)
    while d <= end:
        out.append(d)
        d = next_dekad(d)
    return out


def raster_url(d: date, prelim: bool = False) -> str:
    return (PRELIM if prelim else FINAL).format(y=d.year, m=d.month, d=d.day, k=dekad_index(d) % 3 + 1)


# ------------------------------------------------------------------ zone grid and baseline
@lru_cache(maxsize=1)
def load_units() -> dict:
    meta = json.loads((OUT_DIR / "units.json").read_text(encoding="utf-8"))
    import numpy as np
    zones = np.load(OUT_DIR / "mask.npz")["zones"]
    if zones.shape != (GRID["height"], GRID["width"]):
        raise ValueError(f"zone grid shape {zones.shape} does not match the CHIRPS window")
    meta["zones"] = zones
    meta["by_idx"] = {u["idx"]: u for u in meta["units"]}
    meta["checksum"] = hashlib.sha256(zones.tobytes()).hexdigest()[:16]
    return meta


@lru_cache(maxsize=1)
def load_lta() -> dict:
    path = OUT_DIR / "lta_1991_2020.json"
    if not path.exists():
        raise AcquisitionError("CHIRPS v3 1991-2020 averages per unit are not built",
                               "Run `python scripts/build_chirps_lta.py` and commit lta_1991_2020.json.")
    lta = json.loads(path.read_text(encoding="utf-8"))
    if lta["zones_checksum"] != load_units()["checksum"]:
        raise AcquisitionError("The 1991-2020 averages were built for a different zone grid",
                               "Rebuild them with scripts/build_chirps_lta.py after build_chirps_admin1.py.")
    return lta


def zonal_means(values, zones, n_units: int, nodata: float | None = None):
    """(mean, valid cells) per zone index 0..n_units; zone 0 is outside every unit and ignored."""
    import numpy as np
    ok = zones > 0
    ok &= np.isfinite(values)
    ok &= values >= 0
    if nodata is not None:
        ok &= values != nodata
    z = zones[ok]  # bincount takes the zone dtype as is; no int64/float64 copies of the whole window
    total = np.bincount(z, weights=values[ok], minlength=n_units + 1)
    cells = np.bincount(z, minlength=n_units + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(cells > 0, total / np.maximum(cells, 1), np.nan)
    return mean, cells


def read_window(url: str):
    """The Africa window of one CHIRPS v3 raster, as float32 with NaN for no data."""
    import numpy as np
    import rasterio
    from rasterio.windows import Window
    path = url if not url.startswith("http") else "/vsicurl/" + url
    with rasterio.Env(**GDAL_ENV), rasterio.open(path) as ds:
        t = ds.transform
        if (ds.width, ds.height) != (GRID["global_width"], GRID["global_height"]) or abs(t.a - GRID["res"]) > 1e-6 \
                or abs(t.c + 180) > 1e-6 or abs(t.f - 60) > 1e-6:
            raise ValueError(f"unexpected CHIRPS grid in {url}: {ds.width}x{ds.height} {t}")
        a = ds.read(1, window=Window(GRID["col_off"], GRID["row_off"], GRID["width"], GRID["height"]),
                    out_dtype="float32")
        if ds.nodata is not None:
            a[a == ds.nodata] = np.nan  # in place: one 12 MB array per raster, no copies
    return a


def head_ok(client: httpx.Client, url: str) -> bool:
    for _ in range(3):
        try:
            r = client.head(url)
        except httpx.HTTPError:
            continue
        if r.status_code in (200, 206):
            return True
        if r.status_code in (403, 404):
            return False
    raise AcquisitionError(f"Source Cooperative did not answer for {url}", "Retry later.")


# ------------------------------------------------------------------ adapter
@register
class Chirps3Admin1:
    dataset_id = "chirps-v3-admin1"
    method_version = "chirps-v3-admin1/1.0.0"
    scope_kind = "AFRICA"
    workers = 2  # parallel raster reads; each holds about 25 MB at its peak (512 MB host, API included)
    max_catch_up_runs = 20  # the scheduled refresh repeats the run while more_to_load() (first load: ~12 chunks)

    def __init__(self, start: date | None = None, today: date | None = None):
        self.fixed_start, self.today = start, today  # tests pin both; production derives them

    def newest_stored(self) -> date | None:
        try:
            from sqlalchemy import func, select

            from app.db import session_scope
            from app.models import Observation
            with session_scope() as s:
                return s.scalar(select(func.max(Observation.period_start)).where(
                    Observation.dataset_id == self.dataset_id))
        except Exception:  # noqa: BLE001  (no database: behave as a first load)
            return None

    def more_to_load(self) -> bool:
        newest = self.newest_stored()
        return newest is None or newest < (self.today or date.today()) - timedelta(days=BEHIND_DAYS)

    def window(self) -> tuple[date, int]:
        """(first target dekad, number of target dekads at most) for this run."""
        if self.fixed_start:
            return self.fixed_start, 10 ** 6
        newest = self.newest_stored()
        if newest is None:
            return FIRST_DEKAD, MAX_NEW_DEKADS
        if newest < (self.today or date.today()) - timedelta(days=BEHIND_DAYS):
            # catching up: carry on after the newest stored dekad. Its neighbours are final values stored a run
            # ago, and re-reading them would double what one run holds in memory.
            return next_dekad(newest), MAX_NEW_DEKADS
        d = newest  # current: re-read the last dekads stored (preliminary -> final, corrections) plus new ones
        for _ in range(REFRESH_DEKADS - 1):
            d = prev_dekad(d)
        return max(d, FIRST_DEKAD), REFRESH_DEKADS + MAX_NEW_DEKADS

    def plan(self, start: date, today: date, client: httpx.Client,
             max_targets: int = 10 ** 6) -> list[tuple[date, str, str]]:
        """(dekad, version, url) from the first target dekad's lookback to the newest raster published, with at
        most `max_targets` target dekads."""
        first = start
        for _ in range(LOOKBACK):
            first = prev_dekad(first)
        out = []
        for d in dekads(first, today):
            if dekad_end(d) >= today or sum(1 for x in out if x[0] >= start) >= max_targets:
                break
            if head_ok(client, raster_url(d)):
                out.append((d, "final", raster_url(d)))
            elif head_ok(client, raster_url(d, prelim=True)):
                out.append((d, "prelim", raster_url(d, prelim=True)))
            else:
                break  # the end of what is published (later dekads could not have complete windows anyway)
        return out

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one pass over the rasters covers every member State)",
                                   "Use --country AFRICA")
        units = load_units()
        lta = load_lta()
        start, max_targets = self.window()
        with httpx.Client(timeout=60, follow_redirects=True) as client:
            todo = self.plan(start, self.today or date.today(), client, max_targets)
        if not any(d >= start for d, _, _ in todo):
            raise AcquisitionError("No CHIRPS v3 raster found for the requested dekads",
                                   "Check https://source.coop/wfp/chirps-dekad; retry later.")
        n = len(units["units"])

        def one(item):
            d, version, url = item
            mean, cells = zonal_means(read_window(url), units["zones"], n)
            return d, version, url, mean, cells

        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["dekad", "version", "role", "unit", "rain_mm", "cells"])
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for d, version, url, mean, cells in pool.map(one, todo):
                role = "target" if d >= start else "lookback"
                for u in units["units"]:
                    v = mean[u["idx"]]
                    w.writerow([d.isoformat(), version, role, u["idx"], "" if v != v else f"{v:.3f}",
                                int(cells[u["idx"]])])
        finals = [d for d, v, _ in todo if v == "final"]
        prelims = [d for d, v, _ in todo if v == "prelim"]
        label = (f"CHIRPS v3.0 dekads {todo[0][0]:%Y-%m-%d} to {todo[-1][0]:%Y-%m-%d}; final to "
                 f"{max(finals):%Y-%m-%d}" if finals else "CHIRPS v3.0 preliminary only") + \
                (f", preliminary to {max(prelims):%Y-%m-%d}" if prelims else "")
        return Acquired(
            content=buf.getvalue().encode(), source_url=SOURCE + "/chirps-dekad", content_type="text/csv",
            release_label=label, provider_modified_at=None, license="Creative Commons Attribution 4.0 (CC BY 4.0)",
            provider_metadata={
                "dataset_page": "https://source.coop/wfp/chirps-dekad",
                "dataset_source": "Climate Hazards Center (UCSB) CHIRPS v3.0, rasters published by WFP",
                "citation": "Funk, C. et al. CHIRPS v3. Climate Hazards Center, UC Santa Barbara. "
                            "https://doi.org/10.15780/G2JQ0P",
                "zones": {"checksum": units["checksum"], "built": units["built"], "units": n,
                          "method": units["method"]},
                "baseline": {"period": BASELINE, "built": lta["built"], "years": lta["years"]},
                "rasters": [url for _, _, url in todo], "first_target_dekad": start.isoformat(),
                "processing": "zonal pixel mean on the native 0.05 degree grid (Hub, rasterio)"},
            suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            rows = list(csv.DictReader(io.StringIO(content.decode())))
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"zonal table unreadable: {e}")
        need = {"dekad", "version", "role", "unit", "rain_mm", "cells"}
        if rows and not need <= set(rows[0]):
            return ParseResult([], [], structural_error=f"Schema change: missing {sorted(need - set(rows[0]))}")
        units, lta = load_units(), load_lta()
        series: dict[int, dict[date, tuple[float | None, str, int]]] = {}
        roles: dict[date, str] = {}
        issues, out = [], []
        for i, r in enumerate(rows, start=2):
            try:
                d, u = date.fromisoformat(r["dekad"]), int(r["unit"])
                v = float(r["rain_mm"]) if r["rain_mm"] != "" else None
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if u not in units["by_idx"]:
                issues.append(Issue("error", "unknown_unit", f"zone {u} not in units.json", f"line {i}"))
                continue
            if v is not None and not 0 <= v <= 2000:
                issues.append(Issue("error", "out_of_range", f"dekad rainfall {v} mm", f"line {i}"))
                continue
            series.setdefault(u, {})[d] = (v, r["version"], int(r["cells"]))
            roles[d] = r["role"]
        for u, by_d in series.items():
            base = lta["lta"].get(str(u))
            for d in sorted(by_d):
                if roles[d] != "target":
                    continue
                v, version, cells = by_d[d]
                row = {"date": d, "unit": u, "rain": v, "version": version, "cells": cells}
                for ind, (name, k) in WINDOWS.items():
                    win, cur = [], d
                    for _ in range(k):
                        win.append(cur)
                        cur = prev_dekad(cur)
                    got = [by_d.get(x) for x in win]
                    if base is None or any(g is None or g[0] is None for g in got) \
                            or any(base[dekad_index(x)] is None for x in win):
                        row[ind] = None
                        continue
                    total = sum(g[0] for g in got)
                    normal = sum(base[dekad_index(x)] for x in win)
                    row[ind] = {"value": round(100 * total / normal, 1) if normal > 0 else None,
                                "total_mm": round(total, 1), "baseline_mm": round(normal, 1),
                                "prelim": any(g[1] == "prelim" for g in got),
                                "low_baseline": normal < LOW_BASELINE_MM[name]}
                out.append(row)
        return ParseResult(out, issues, total_rows=len(rows))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units = load_units()["by_idx"]
        out = []
        for r in rows:
            u = units[r["unit"]]
            end = dekad_end(r["date"])
            common = dict(original_provider="Climate Hazards Center (CHIRPS v3), rasters published by WFP; "
                                            "admin-1 means computed by the Hub",
                          evidence_type="modelled_estimate", iso3=u["iso3"], geography_level="admin1",
                          geography_label=u["name"], boundary_version=u["boundary"][:80],
                          period_start=r["date"], period_end=end, validation_status="provisional",
                          method_version=self.method_version)
            base_attrs = {"n_pixels": r["cells"] or None, "unit_code": u["code"], "unit_cells": u["cells"],
                          "version": r["version"], "dekad_days": (end - r["date"]).days + 1,
                          "boundary_licence": u["license"]}
            v = r["rain"]
            out.append(common | dict(
                record_key=_key(self.dataset_id, u["iso3"], u["code"], r["date"], "rain"),
                source_record_id=f"{u['code']}/{r['date']}/rain",
                upstream_key=f"chirps3:{u['iso3']}:{u['code']}:{r['date']}:rain", indicator_id="rainfall_dekad_mm",
                original_value=v, original_unit="mm", value=v, unit="mm",
                transformation="mean of valid 0.05 degree cells in the unit (dekad total over its actual length)",
                availability="available" if v is not None else "missing",
                missing_reason=None if v is not None else "No valid CHIRPS cell in this unit for the dekad",
                quality_flags=["prelim"] if r["version"] == "prelim" else [],
                attrs=base_attrs | {"window": "dekad"}))
            for ind, (name, k) in WINDOWS.items():
                a = r[ind]
                val = a["value"] if a else None
                flags = (["prelim"] if a and a["prelim"] else []) + (["low_baseline"] if a and a["low_baseline"] else [])
                out.append(common | dict(
                    record_key=_key(self.dataset_id, u["iso3"], u["code"], r["date"], name),
                    source_record_id=f"{u['code']}/{r['date']}/{name}",
                    upstream_key=f"chirps3:{u['iso3']}:{u['code']}:{r['date']}:{name}", indicator_id=ind,
                    original_value=val, original_unit=f"% of {BASELINE} average", value=val,
                    unit=f"% of {BASELINE} average",
                    transformation=f"100 x unit rainfall over the {k} dekads ending in this dekad / unit {BASELINE} "
                                   f"average for the same dekads",
                    availability="available" if val is not None else "missing",
                    missing_reason=None if val is not None else
                    ("Long-term average is zero for this window" if a else
                     "Incomplete rainfall record or baseline for the window"),
                    quality_flags=flags,
                    attrs=base_attrs | {"baseline": BASELINE, "window": f"{k} dekads ending this dekad",
                                        "window_total_mm": a["total_mm"] if a else None,
                                        "baseline_total_mm": a["baseline_mm"] if a else None}))
        return out
