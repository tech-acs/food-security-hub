"""ERA5-Land monthly 2 m temperature and top-layer soil moisture per admin-1 unit, processed by the Hub (A02).

Why: drought and heat context next to CHIRPS v3 rainfall (`chirps-v3-admin1`). Rainfall stays with CHIRPS; ERA5-Land
precipitation is not read.

Source: Copernicus Climate Data Store (CDS), dataset `reanalysis-era5-land-monthly-means`, product
`monthly_averaged_reanalysis`, variables `2m_temperature` and `volumetric_soil_water_layer_1` (0-7 cm), Africa
window only (`area` [38, -26, -47, 64]), GRIB. The CDS Retrieve API (OGC API Processes) takes the personal access
token as the `PRIVATE-TOKEN` header (FSH_CDS_API_KEY): a job is submitted to
`/retrieve/v1/processes/<dataset>/execution`, polled at `/retrieve/v1/jobs/<id>` and its file is linked from
`/retrieve/v1/jobs/<id>/results` (asset.value.href). The account must have accepted the dataset's licence (CC BY 4.0
since 2 July 2025) on the dataset page, or the API answers 403.

What is computed (no interpolation, no resampling):
- The zone grid is derived from the CHIRPS v3 0.05 degree zone grid (same OCHA COD-AB units clipped to the UN
  polygons). ERA5-Land values sit on multiples of 0.1 degrees, so each 0.1 degree cell covers exactly 2 x 2 CHIRPS
  cells; it goes to the unit holding most of the four (zone 0, no unit, wins only with 3 or 4 of them; ties go
  to the lower unit index). A unit too small to win a cell shares the cells it overlaps (weighted by its
  sub-cells) and its values carry the `shared_cells` flag.
- temperature_2m_monthly_c: mean of the unit's valid cells, K -> deg C.
- temperature_2m_anomaly_c: that mean minus the unit's 1991-2020 mean for the calendar month.
- soil_moisture_l1_m3m3: mean volumetric soil water, 0-7 cm.
- soil_moisture_l1_anomaly_pct: 100 x the unit's soil moisture / its 1991-2020 mean for the calendar month (100 =
  normal, the CHIRPS anomaly convention). The standardized anomaly (z-score against the 30 yearly values) is kept
  as an attribute of both anomalies. `low_baseline` flags a baseline under LOW_BASELINE_SM.
- ERA5-Land-T (preliminary, expver 0005, about 5 days after the month) is flagged `prelim`; the final data
  (expver 0001) replace it about two months later under the same record key, so the pipeline records a revision.

The baseline is built offline by scripts/build_era5_land_lta.py and committed as JSON, checked against the zone
checksum. Western Sahara and the undetermined areas belong to no unit (zone 0).
"""
import csv
import hashlib
import io
import json
import os
import tempfile
import time
from calendar import monthrange
from datetime import date
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError
from app.config import get_settings

OUT_DIR = Path(__file__).resolve().parents[1] / "registry" / "data" / "era5_land"
LTA_FILE = OUT_DIR / "lta_1991_2020.json"
CDS = "https://cds.climate.copernicus.eu"
API = CDS + "/api"
DATASET = "reanalysis-era5-land-monthly-means"
EXECUTE = API + "/retrieve/v1/processes/" + DATASET + "/execution"
JOB = API + "/retrieve/v1/jobs/{job}"
CATALOGUE = API + "/catalogue/v1/collections/" + DATASET
PAGE = CDS + "/datasets/" + DATASET
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0)"
CITATION = ("Muñoz Sabater, J. (2019): ERA5-Land monthly averaged data from 1950 to present. Copernicus Climate "
            "Change Service (C3S) Climate Data Store (CDS). https://doi.org/10.24381/cds.68d2bb30")
ATTRIBUTION = "Contains modified Copernicus Climate Change Service information {year}"
# Africa window on the ERA5-Land 0.1 degree grid (values on multiples of 0.1): points 38N..47S, 26W..64E. Point
# (j, k) sits at 38 - 0.1 j, -26 + 0.1 k and stands for the cell +-0.05 around it.
AREA = [38, -26, -47, 64]  # N, W, S, E
GRID = {"res": 0.1, "north": 38.0, "west": -26.0, "height": 851, "width": 901}
VARIABLES = {"t2m": "2m_temperature", "swvl1": "volumetric_soil_water_layer_1"}
GRIB1_PARAM = {167: "t2m", 39: "swvl1"}  # ECMWF table 128
FIRST_MONTH = date(2021, 1, 1)  # history from here, as CHIRPS v3
REFRESH_MONTHS = 4  # once current, each load re-reads the last 4 months stored: final data replace ERA5-Land-T
#                     about two months after the month (2-3 months by the dataset page), plus corrections
MAX_NEW_MONTHS = 6  # a catch-up run adds 6 months (about 19,000 rows: 777 units x 4 indicators) and re-reads none
BEHIND_DAYS = 100  # newest stored month starting more than this long ago: another chunk is due
PRELIM_MONTHS = 3  # if a file's expver cannot be read, months this close to the newest published one count as prelim
LOW_BASELINE_SM = 0.05  # m3/m3: a percentage of a near-dry desert soil means little
BASELINE = "1991-2020"
POLL_SECONDS = (5, 30)  # first and longest wait between status checks
MAX_WAIT_SECONDS = 1800  # a job still queued after this is abandoned (the CDS queue can be long)
MAX_FILE_MB = 150
GDAL_ENV = {"GRIB_NORMALIZE_UNITS": "NO",  # keep kelvin: the Hub converts (GDAL would otherwise give deg C)
            "GDAL_PAM_ENABLED": "NO",  # no .aux.xml left next to the temporary file
            "GDAL_CACHEMAX": 32 * 1024 * 1024}  # bytes; the API host has 512 MB in all


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def add_months(d: date, n: int) -> date:
    m = d.year * 12 + d.month - 1 + n
    return date(m // 12, m % 12 + 1, 1)


def months(start: date, end: date) -> list[date]:
    out, d = [], start.replace(day=1)
    while d <= end:
        out.append(d)
        d = add_months(d, 1)
    return out


def month_end(d: date) -> date:
    return date(d.year, d.month, monthrange(d.year, d.month)[1])


# ------------------------------------------------------------------ zone grid and baseline
def coarsen_zones(z05, height: int = GRID["height"], width: int = GRID["width"]):
    """0.1 degree zones from the 0.05 degree CHIRPS zones (window origin 26W, 38N on both grids).

    0.1 degree cell (j, k) spans CHIRPS rows 2j-1..2j and columns 2k-1..2k (its centre is a CHIRPS cell corner), so
    the CHIRPS grid is padded by one zone-0 row and column on each side first. Each cell goes to the majority of its
    four sub-cells; zone 0 (no unit) only with 3 or 4 of them; ties between units go to the lower index.

    A unit that holds sub-cells but wins no cell (an island, a city region) shares the cells it overlaps instead:
    `shared[u]` = (flat cell indices, sub-cells of u in each), used as weights. Those cells stay with their majority
    unit. Returns (zones, shared)."""
    import numpy as np
    h05, w05 = z05.shape
    if 2 * height < h05 + 1 or 2 * width < w05 + 1:
        raise ValueError(f"0.05 degree grid {z05.shape} does not fit the 0.1 degree grid ({height}, {width})")
    pad = np.zeros((2 * height, 2 * width), dtype=np.int32)
    pad[1:1 + h05, 1:1 + w05] = z05
    b = pad.reshape(height, 2, width, 2).transpose(0, 2, 1, 3).reshape(height, width, 4)
    zeros = (b == 0).sum(-1)
    count = (b[..., :, None] == b[..., None, :]).sum(-1)  # how many of the four share each sub-cell's zone
    score = np.where(b > 0, count * (1 << 20) - b, -1)  # most sub-cells first, then the lower index
    pick = np.take_along_axis(b, score.argmax(-1)[..., None], -1)[..., 0]
    out = np.where(zeros >= 3, 0, pick).astype(np.uint16)
    present = np.unique(z05[z05 > 0])
    held = np.bincount(out.ravel(), minlength=int(present.max(initial=0)) + 1)
    shared = {}
    for u in (int(u) for u in present if held[u] == 0):
        w = (b == u).sum(-1).ravel()
        idx = np.flatnonzero(w)
        shared[u] = (idx, w[idx].astype(np.float64))
    return out, shared


@lru_cache(maxsize=1)
def load_zones() -> dict:
    """Units of the CHIRPS v3 zone grid on the ERA5-Land 0.1 degree grid."""
    import numpy as np

    from app.adapters import chirps3
    if (chirps3.GRID["west"], chirps3.GRID["north"]) != (GRID["west"], GRID["north"]) \
            or abs(chirps3.GRID["res"] * 2 - GRID["res"]) > 1e-9:
        raise ValueError("CHIRPS and ERA5-Land windows are not aligned")
    base = chirps3.load_units()
    zones, shared = coarsen_zones(base["zones"])
    cells = np.bincount(zones.ravel(), minlength=len(base["units"]) + 1)
    for u, (idx, _) in shared.items():
        cells[u] = len(idx)
    h = hashlib.sha256(zones.tobytes())
    for u in sorted(shared):
        h.update(f"|{u}:".encode() + shared[u][0].astype("int64").tobytes() + shared[u][1].tobytes())
    return {"units": base["units"], "by_idx": base["by_idx"], "zones": zones, "shared": shared, "cells": cells,
            "source_checksum": base["checksum"], "checksum": h.hexdigest()[:16], "built": base["built"],
            "method": "majority of the 2 x 2 CHIRPS v3 0.05 degree zone cells per ERA5-Land 0.1 degree cell "
                      "(zone 0 only with 3 or 4 of them); a unit with no majority cell shares the cells it overlaps, "
                      "weighted by its sub-cells"}


@lru_cache(maxsize=1)
def load_lta() -> dict:
    if not LTA_FILE.exists():
        raise AcquisitionError("ERA5-Land 1991-2020 monthly means per unit are not built",
                               "With FSH_CDS_API_KEY set, run `python scripts/build_era5_land_lta.py` (CDS licence "
                               "accepted first) and commit backend/app/registry/data/era5_land/lta_1991_2020.json.")
    lta = json.loads(LTA_FILE.read_text(encoding="utf-8"))
    if lta["zones_checksum"] != load_zones()["checksum"]:
        raise AcquisitionError("The ERA5-Land 1991-2020 means were built for a different zone grid",
                               "Rebuild them with scripts/build_era5_land_lta.py after build_chirps_admin1.py.")
    return lta


def zonal_means(values, zones, n_units: int, shared: dict | None = None):
    """(mean, valid cells) per zone index 0..n_units over finite values; zone 0 is ignored. Shared units (see
    coarsen_zones) take the mean of their overlapped valid cells weighted by their sub-cells."""
    import numpy as np
    ok = (zones > 0) & np.isfinite(values)
    z = zones[ok]
    total = np.bincount(z, weights=values[ok], minlength=n_units + 1)
    cells = np.bincount(z, minlength=n_units + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(cells > 0, total / np.maximum(cells, 1), np.nan)
    flat = values.ravel()
    for u, (idx, w) in (shared or {}).items():
        v = flat[idx].astype(np.float64)
        good = np.isfinite(v)
        cells[u] = int(good.sum())
        mean[u] = float((v[good] * w[good]).sum() / w[good].sum()) if good.any() else np.nan
    return mean, cells


# ------------------------------------------------------------------ GRIB
def grib_fields(path: Path) -> list[dict]:
    """Per field, in file order (= GDAL band order): {'month', 'var', 'expver'} from the GRIB headers.

    GRIB 1: section 1 octets 9 (parameter), 13-15 (date), 25 (century), 41 local definition and 46-49 expver
    (ECMWF local definition 1). GRIB 2: section 1 octets 13-15 (date), section 2 octets 12-15 expver (ECMWF local
    definitions), one field per section 7."""
    out = []
    with open(path, "rb") as f:
        pos = 0
        while True:
            f.seek(pos)
            head = f.read(16)
            if len(head) < 8:
                break
            start = head.find(b"GRIB")
            if start != 0:
                rest = f.read(1 << 16)
                j = (head + rest).find(b"GRIB")
                if j < 0:
                    break
                pos += j
                continue
            edition = head[7]
            if edition == 1:
                total = int.from_bytes(head[4:7], "big")
                f.seek(pos + 8)
                plen = int.from_bytes(f.read(3), "big")
                f.seek(pos + 8)
                pds = f.read(plen)
                century, yy, mm = pds[24], pds[12], pds[13]
                year = (century - 1) * 100 + yy
                expver = None
                if len(pds) >= 49 and pds[4] == 98:  # ECMWF centre: local extension
                    expver = pds[45:49].decode("ascii", "replace").strip() or None
                out.append({"month": date(year, mm, 1), "var": GRIB1_PARAM.get(pds[8]), "expver": expver})
            elif edition == 2:
                total = int.from_bytes(head[8:16], "big")
                p, end, ident, expver = pos + 16, pos + total - 4, None, None
                while p < end:
                    f.seek(p)
                    sh = f.read(5)
                    slen, num = int.from_bytes(sh[:4], "big"), sh[4]
                    if slen <= 0:
                        break
                    if num == 1:
                        f.seek(p)
                        s1 = f.read(slen)
                        ident = date(int.from_bytes(s1[12:14], "big"), s1[14], 1)
                    elif num == 2:
                        f.seek(p)
                        s2 = f.read(min(slen, 32))
                        if len(s2) >= 15:
                            expver = s2[11:15].decode("ascii", "replace").strip() or None
                    elif num == 7:
                        out.append({"month": ident, "var": None, "expver": expver})
                    p += slen
            else:
                raise ValueError(f"unknown GRIB edition {edition} at byte {pos}")
            if total <= 0:
                break
            pos += total
    return out


def _band_var(tags: dict) -> str | None:
    element = str(tags.get("GRIB_ELEMENT", "")).upper()
    comment = str(tags.get("GRIB_COMMENT", "")).lower()
    if element == "2T" or "2 metre temperature" in comment:
        return "t2m"
    if element == "SWVL1" or "soil water layer 1" in comment:
        return "swvl1"
    return None


def read_fields(path: Path):
    """Yield (month, var, expver, array) per field: the Africa window as float32, NaN where ERA5-Land has no value."""
    import numpy as np
    import rasterio
    heads = grib_fields(path)
    with rasterio.Env(**GDAL_ENV), rasterio.open(path) as ds:
        if ds.count != len(heads):
            raise ValueError(f"GRIB file has {ds.count} bands but {len(heads)} fields")
        t = ds.transform
        west = t.c - 360 if t.c > 180 else t.c
        col0 = round((west + GRID["res"] / 2 - GRID["west"]) / GRID["res"])
        row0 = round((GRID["north"] - (t.f - GRID["res"] / 2)) / GRID["res"])
        if abs(t.a - GRID["res"]) > 1e-6 or abs(t.e + GRID["res"]) > 1e-6 \
                or abs(west - (GRID["west"] - GRID["res"] / 2 + col0 * GRID["res"])) > 1e-4 \
                or abs(t.f - (GRID["north"] + GRID["res"] / 2 - row0 * GRID["res"])) > 1e-4:
            raise ValueError(f"unexpected ERA5-Land grid: {ds.width}x{ds.height} {t}")
        for i, h in enumerate(heads, start=1):
            a = ds.read(i, out_dtype="float32", masked=True).filled(np.nan)
            var = h["var"] or _band_var(ds.tags(i))
            if var is None:
                raise ValueError(f"GRIB band {i}: unrecognised variable {ds.tags(i)}")
            out = np.full((GRID["height"], GRID["width"]), np.nan, dtype="float32")
            r0, c0 = max(row0, 0), max(col0, 0)
            r1, c1 = min(row0 + ds.height, GRID["height"]), min(col0 + ds.width, GRID["width"])
            if r1 > r0 and c1 > c0:
                out[r0:r1, c0:c1] = a[r0 - row0:r1 - row0, c0 - col0:c1 - col0]
            del a
            yield h["month"], var, h["expver"], out


# ------------------------------------------------------------------ CDS Retrieve API
def api_key() -> str:
    key = get_settings().cds_api_key
    if not key:
        raise AcquisitionError("The Copernicus CDS API needs a personal access token and FSH_CDS_API_KEY is not set",
                               "Set FSH_CDS_API_KEY on the API host (Render environment): the token is on the CDS "
                               "profile page, " + CDS + "/profile")
    return key


def _licence_step() -> str:
    return (f"Log in to the CDS with the account that owns FSH_CDS_API_KEY, open {PAGE}?tab=download and accept the "
            "licence (CC-BY) under 'Terms of use' at the bottom of the form, then run the load again.")


def _call(client: httpx.Client, method: str, url: str, **kw) -> httpx.Response:
    last = None
    for attempt in range(4):
        try:
            r = client.request(method, url, **kw)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(2 ** attempt)
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            last = f"HTTP {r.status_code}"
            time.sleep(min(float(r.headers.get("Retry-After") or 2 ** attempt), 60))
            continue
        if r.status_code == 401:
            raise AcquisitionError("The CDS refused FSH_CDS_API_KEY (HTTP 401)",
                                   "Check FSH_CDS_API_KEY against the token on " + CDS + "/profile", 401)
        if r.status_code == 403:
            raise AcquisitionError(f"The CDS refused the request (HTTP 403): {_detail(r)}", _licence_step(), 403)
        if r.status_code >= 400:
            raise AcquisitionError(f"CDS HTTP {r.status_code} for {url}: {_detail(r)}",
                                   "Check the request against " + PAGE + "; retry later.", r.status_code)
        return r
    raise AcquisitionError(f"The CDS did not answer ({last})", "Retry later; see " + CDS + "/live for the status.")


def _detail(r: httpx.Response) -> str:
    try:
        body = r.json()
        return str(body.get("detail") or body.get("title") or body)[:300]
    except ValueError:
        return r.text[:300]


def latest_month(client: httpx.Client) -> date:
    """Newest month the CDS publishes (catalogue temporal extent; no key needed)."""
    body = _call(client, "GET", CATALOGUE).json()
    try:
        end = body["extent"]["temporal"]["interval"][0][1]
        return date.fromisoformat(end[:10]).replace(day=1)
    except (KeyError, IndexError, TypeError, ValueError):
        raise AcquisitionError("The CDS catalogue entry has no temporal extent", "Inspect " + CATALOGUE) from None


def request_for(year: int, month_list: list[int]) -> dict:
    return {"product_type": ["monthly_averaged_reanalysis"], "variable": list(VARIABLES.values()),
            "year": [str(year)], "month": [f"{m:02d}" for m in month_list], "time": ["00:00"], "area": AREA,
            "data_format": "grib", "download_format": "unarchived"}


def retrieve(client: httpx.Client, inputs: dict, dest: Path, key: str, sleep=time.sleep, execute: str = EXECUTE) -> dict:
    """Submit one job, wait for it and download its file to `dest`. Returns the job record (id, status, href)."""
    auth = {"PRIVATE-TOKEN": key}
    job = _call(client, "POST", execute, json={"inputs": inputs}, headers=auth).json()
    job_id = job.get("jobID")
    if not job_id:
        raise AcquisitionError(f"The CDS did not return a job id: {str(job)[:200]}", "Retry later.")
    waited, wait = 0.0, POLL_SECONDS[0]
    status = job.get("status")
    while status in ("accepted", "queued", "running", None):
        if waited > MAX_WAIT_SECONDS:
            raise AcquisitionError(f"CDS job {job_id} still '{status}' after {MAX_WAIT_SECONDS // 60} minutes",
                                   "The CDS queue is long; the next scheduled run submits again.")
        sleep(wait)
        waited += wait
        wait = min(wait * 2, POLL_SECONDS[1])
        status = _call(client, "GET", JOB.format(job=job_id), headers=auth).json().get("status")
    res = _call(client, "GET", JOB.format(job=job_id) + "/results", headers=auth) if status == "successful" else None
    if res is None:
        detail = ""
        try:
            detail = _detail(client.get(JOB.format(job=job_id) + "/results", headers=auth))
        except httpx.HTTPError:
            pass
        raise AcquisitionError(f"CDS job {job_id} ended '{status}': {detail}",
                               "Check the request on " + PAGE + "; retry later.")
    try:
        asset = res.json()["asset"]["value"]
        href = str(httpx.URL(JOB.format(job=job_id)).join(asset["href"]))
    except (KeyError, TypeError, ValueError):
        raise AcquisitionError(f"CDS job {job_id}: no file in the results", "Inspect the job results.") from None
    size = 0
    with client.stream("GET", href) as r, open(dest, "wb") as f:  # no token: the file is on the object store
        if r.status_code >= 400:
            raise AcquisitionError(f"HTTP {r.status_code} downloading the CDS result", "Retry later.", r.status_code)
        for chunk in r.iter_bytes():
            size += len(chunk)
            if size > MAX_FILE_MB * 1024 * 1024:
                raise AcquisitionError(f"CDS file exceeds {MAX_FILE_MB} MB", "Narrow the request (fewer months).")
            f.write(chunk)
    return {"job": job_id, "status": status, "bytes": size, "type": asset.get("type")}


def unzip_if_needed(path: Path) -> None:
    """The request asks for an unarchived file; should the CDS send a zip anyway, keep its one GRIB member."""
    import zipfile
    with open(path, "rb") as f:
        if f.read(2) != b"PK":
            return
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        if len(names) != 1:
            raise AcquisitionError(f"CDS archive holds {len(names)} files, expected one", "Inspect the CDS result.")
        data = z.read(names[0])
    path.write_bytes(data)


def zonal_table(path: Path, zones: dict):
    """Yield (month, var, expver, mean, cells) per field of a downloaded file."""
    unzip_if_needed(path)
    for month, var, expver, a in read_fields(path):
        mean, cells = zonal_means(a, zones["zones"], len(zones["units"]), zones["shared"])
        del a
        yield month, var, expver, mean, cells


# ------------------------------------------------------------------ adapter
@register
class Era5LandAdmin1:
    dataset_id = "era5-land-admin1"
    method_version = "era5-land-admin1/1.0.0"
    scope_kind = "AFRICA"
    max_catch_up_runs = 15  # first load: 2021-01 to the latest month in runs of 6 months (~12 runs)

    def __init__(self, start: date | None = None, end: date | None = None, today: date | None = None):
        self.fixed_start, self.fixed_end, self.today = start, end, today  # tests pin these; production derives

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

    def _behind(self, newest: date) -> bool:
        return (((self.today or date.today()) - newest).days > BEHIND_DAYS)

    def more_to_load(self) -> bool:
        newest = self.newest_stored()
        return newest is None or self._behind(newest)

    def window(self, latest: date) -> list[date]:
        """Target months of this run, given the newest month the CDS publishes."""
        if self.fixed_start:
            return months(self.fixed_start, min(self.fixed_end or latest, latest))
        newest = self.newest_stored()
        if newest is None:
            return months(FIRST_MONTH, min(add_months(FIRST_MONTH, MAX_NEW_MONTHS - 1), latest))
        if self._behind(newest) and newest < latest:
            # catching up: carry on after the newest stored month and re-read none (memory on the 512 MB host)
            start = add_months(newest, 1)
            return months(start, min(add_months(start, MAX_NEW_MONTHS - 1), latest))
        # current: re-read the last months stored (ERA5-Land-T -> final, corrections) plus new ones
        return months(max(add_months(newest, 1 - REFRESH_MONTHS), FIRST_MONTH), latest)

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one request covers every member State)",
                                   "Use --country AFRICA")
        key = api_key()
        zones = load_zones()
        lta = load_lta()
        n = len(zones["units"])
        with httpx.Client(timeout=120, follow_redirects=True) as client:
            latest = latest_month(client)
            todo = self.window(latest)
            if not todo:
                raise AcquisitionError("No ERA5-Land month to load", "Retry after the CDS publishes the next month.")
            by_year: dict[int, list[int]] = {}
            for m in todo:
                by_year.setdefault(m.year, []).append(m.month)
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(["month", "variable", "expver", "version", "unit", "mean", "cells"])
            jobs, seen = [], set()
            for year, mlist in sorted(by_year.items()):
                fd, tmp = tempfile.mkstemp(suffix=".grib", prefix="era5land_")
                os.close(fd)
                try:
                    jobs.append(retrieve(client, request_for(year, mlist), Path(tmp), key) | {"year": year,
                                                                                            "months": mlist})
                    for month, var, expver, mean, cells in zonal_table(Path(tmp), zones):
                        if month not in todo:
                            continue  # never store a month that was not asked for
                        version = version_of(expver, month, latest)
                        seen.add((month, var))
                        for u in zones["units"]:
                            v = mean[u["idx"]]
                            w.writerow([month.isoformat(), var, expver or "", version, u["idx"],
                                        "" if v != v else f"{v:.5f}", int(cells[u["idx"]])])
                finally:
                    Path(tmp).unlink(missing_ok=True)
        missing = [f"{m:%Y-%m} {v}" for m in todo for v in VARIABLES if (m, v) not in seen]
        if missing:
            raise AcquisitionError(f"The CDS files lack {len(missing)} requested fields: {missing[:6]}",
                                   "Retry later; a partial month is never stored.")
        return Acquired(
            content=buf.getvalue().encode(), source_url=PAGE, content_type="text/csv",
            release_label=f"ERA5-Land monthly means {todo[0]:%Y-%m} to {todo[-1]:%Y-%m} (CDS, published to "
                          f"{latest:%Y-%m})",
            provider_modified_at=None, license=LICENCE,
            provider_metadata={
                "dataset_page": PAGE, "doi": "https://doi.org/10.24381/cds.68d2bb30", "citation": CITATION,
                "attribution": ATTRIBUTION.format(year=(self.today or date.today()).year),
                "request": {k: v for k, v in request_for(todo[0].year, [m.month for m in todo]).items()
                            if k not in ("year", "month")},
                "jobs": jobs, "latest_published": latest.isoformat(),
                "zones": {"checksum": zones["checksum"], "chirps_checksum": zones["source_checksum"], "units": n,
                          "method": zones["method"], "shared_cell_units": len(zones["shared"])},
                "baseline": {"period": BASELINE, "built": lta["built"], "years": lta["years"]},
                "processing": "zonal mean of the ERA5-Land 0.1 degree cells per unit (Hub, rasterio GRIB)"},
            suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            rows = list(csv.DictReader(io.StringIO(content.decode())))
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"zonal table unreadable: {e}")
        need = {"month", "variable", "expver", "version", "unit", "mean", "cells"}
        if rows and not need <= set(rows[0]):
            return ParseResult([], [], structural_error=f"Schema change: missing {sorted(need - set(rows[0]))}")
        zones, lta = load_zones(), load_lta()
        cells_of = zones["cells"]
        by: dict[tuple[int, date], dict] = {}
        issues = []
        for i, r in enumerate(rows, start=2):
            try:
                m, u = date.fromisoformat(r["month"]), int(r["unit"])
                v = float(r["mean"]) if r["mean"] != "" else None
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if u not in zones["by_idx"]:
                issues.append(Issue("error", "unknown_unit", f"zone {u} not in units.json", f"line {i}"))
                continue
            var = r["variable"]
            if var not in VARIABLES:
                issues.append(Issue("error", "unknown_variable", var, f"line {i}"))
                continue
            if v is not None and not (190 <= v <= 340 if var == "t2m" else 0 <= v <= 1):
                issues.append(Issue("error", "out_of_range", f"{var} {v}", f"line {i}"))
                continue
            row = by.setdefault((u, m), {"unit": u, "month": m, "unit_cells": int(cells_of[u]),
                                         "shared": u in zones["shared"]})
            row[var] = {"value": v, "cells": int(r["cells"]), "version": r["version"], "expver": r["expver"] or None}
        out = []
        for (u, m), row in sorted(by.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            base = lta["lta"].get(str(u)) or {}
            k = m.month - 1
            for var, mean_key, sd_key in (("t2m", "t2m_c", "t2m_sd"), ("swvl1", "swvl1", "swvl1_sd")):
                got = row.get(var)
                if got is None:
                    continue
                v = got["value"]
                if var == "t2m" and v is not None:
                    got["kelvin"] = v
                    got["value"] = v = v - 273.15
                normal = (base.get(mean_key) or [None] * 12)[k]
                sd = (base.get(sd_key) or [None] * 12)[k]
                if v is None or normal is None:
                    got["anomaly"] = None
                    continue
                z = round((v - normal) / sd, 2) if sd else None
                if var == "t2m":
                    got["anomaly"] = {"value": round(v - normal, 2), "baseline": normal, "sd": sd, "z": z}
                else:
                    got["anomaly"] = {"value": round(100 * v / normal, 1) if normal > 0 else None, "baseline": normal,
                                      "sd": sd, "z": z, "low_baseline": normal < LOW_BASELINE_SM}
            out.append(row)
        return ParseResult(out, issues, total_rows=len(rows))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units = load_zones()["by_idx"]
        out = []
        for r in rows:
            u, m = units[r["unit"]], r["month"]
            end = month_end(m)
            common = dict(original_provider="Copernicus Climate Change Service (C3S) / ECMWF, ERA5-Land; admin-1 "
                                            "means computed by the Hub",
                          evidence_type="modelled_estimate", iso3=u["iso3"], geography_level="admin1",
                          geography_label=u["name"], boundary_version=u["boundary"][:80],
                          period_start=m, period_end=end, validation_status="provisional",
                          method_version=self.method_version)
            no_cell = r["unit_cells"] == 0
            for var, specs in INDICATORS.items():
                got = r.get(var)
                if got is None:
                    continue
                base_attrs = {"n_pixels": got["cells"] or None, "unit_code": u["code"], "unit_cells": r["unit_cells"],
                              "grid": "ERA5-Land 0.1 degree", "version": got["version"], "expver": got["expver"],
                              "boundary_licence": u["license"],
                              "cell_rule": "shared (unit smaller than a 0.1 degree cell)" if r["shared"]
                              else "majority"}
                flags = (["prelim"] if got["version"] == "prelim" else []) + (["shared_cells"] if r["shared"] else [])
                v = got["value"]
                gone = ("The unit holds no cell of the zone grid" if no_cell else
                        "No valid ERA5-Land cell in this unit for the month (sea or inland water only)")
                (ind, unit, how, orig_unit), (aind, aunit, ahow) = specs
                ov = got.get("kelvin", v) if var == "t2m" else v
                out.append(common | dict(
                    record_key=_key(self.dataset_id, u["iso3"], u["code"], m, ind),
                    source_record_id=f"{u['code']}/{m:%Y-%m}/{ind}",
                    upstream_key=f"era5land:{u['iso3']}:{u['code']}:{m:%Y-%m}:{var}", indicator_id=ind,
                    original_value=None if ov is None else round(ov, 4), original_unit=orig_unit,
                    value=None if v is None else round(v, 4), unit=unit, transformation=how,
                    availability="available" if v is not None else "missing",
                    missing_reason=None if v is not None else gone, quality_flags=list(flags),
                    attrs=base_attrs | {"window": "calendar month"}))
                a = got["anomaly"]
                val = a["value"] if a else None
                aflags = flags + (["low_baseline"] if a and a.get("low_baseline") else [])
                out.append(common | dict(
                    record_key=_key(self.dataset_id, u["iso3"], u["code"], m, aind),
                    source_record_id=f"{u['code']}/{m:%Y-%m}/{aind}",
                    upstream_key=f"era5land:{u['iso3']}:{u['code']}:{m:%Y-%m}:{aind}", indicator_id=aind,
                    original_value=val, original_unit=aunit, value=val, unit=aunit, transformation=ahow,
                    availability="available" if val is not None else "missing",
                    missing_reason=None if val is not None else
                    (gone if v is None else f"No {BASELINE} baseline for this unit and calendar month" if not a else
                     "Baseline mean is zero"),
                    quality_flags=aflags,
                    attrs=base_attrs | {"baseline": BASELINE, "window": "calendar month",
                                        "baseline_mean": a["baseline"] if a else None,
                                        "baseline_sd": a["sd"] if a else None,
                                        "standardized_anomaly": a["z"] if a else None}))
        return out


def version_of(expver: str | None, month: date, latest: date) -> str:
    """'final' (expver 0001), 'prelim' (ERA5-Land-T, expver 0005); unreadable: by date, from the newest month."""
    if expver:
        return "prelim" if expver.lstrip("0") == "5" else "final"
    return "prelim" if month > add_months(latest, -PRELIM_MONTHS) else "final"


INDICATORS = {
    "t2m": (("temperature_2m_monthly_c", "°C", "mean of the unit's valid ERA5-Land 0.1 degree cells, K - 273.15", "K"),
            ("temperature_2m_anomaly_c", f"°C difference from {BASELINE} mean",
             f"unit monthly mean minus the unit's {BASELINE} mean for the calendar month")),
    "swvl1": (("soil_moisture_l1_m3m3", "m3/m3", "mean of the unit's valid ERA5-Land 0.1 degree cells (layer 1, "
                                                 "0-7 cm)", "m3/m3"),
              ("soil_moisture_l1_anomaly_pct", f"% of {BASELINE} average",
               f"100 x unit monthly soil moisture / the unit's {BASELINE} mean for the calendar month")),
}
