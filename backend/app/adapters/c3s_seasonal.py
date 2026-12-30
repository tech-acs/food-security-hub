"""Copernicus C3S seasonal outlook per admin-1 unit, from ECMWF's SEAS5: a second forecast beside NOAA's (A03).

Source: Climate Data Store, `seasonal-monthly-single-levels`, ECMWF system 51, monthly means of every ensemble member, 1 degree,
netCDF, Africa only. Two requests per issue month: the forecast (51 members) and ECMWF's own past forecasts for the same
issue month, 1993-2016 (25 members a year, 600 in all). The key is the one of the ERA5-Land load; the CDS account must have
accepted the dataset's licences.

What is computed, in each 1 degree cell and for rainfall (season total) and temperature (season mean):
- the two values that split the 600 past forecasts into thirds;
- the share of the forecast's members in each third. Comparing the model with itself removes its mean bias; nothing else is
  calibrated, so these chances are usually too confident (NOAA's are calibrated).
- the unit's chance is the mean of its cells, weighted by area, as for NOAA. A cell with a lower third of zero rainfall has no
  meaningful thirds and gets no value.
Six months are published, so three full seasons are given (NOAA: five): season 1 starts the month after the issue month.
"""
import csv
import io
import tempfile
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from app.adapters import chirps3, era5_land, nmme
from app.adapters.base import Acquired, register
from app.adapters.http import AcquisitionError

DATASET = "seasonal-monthly-single-levels"
EXECUTE = f"{era5_land.API}/retrieve/v1/processes/{DATASET}/execution"
PAGE = f"{era5_land.CDS}/datasets/{DATASET}"
CENTRE, SYSTEM = "ecmwf", "51"
PAST_YEARS = range(1993, 2017)
RELEASE_DAY = 6  # ECMWF's forecast of the month is released on the 6th
AREA = [39, -27, -36, 65]  # N, W, S, E
VARIABLES = {"prate": "total_precipitation", "tmp2m": "2m_temperature"}
BANDS = {"prate": ("tprate",), "tmp2m": ("t2m", "2t")}  # variable names in the netCDF files
SEASONS = range(1, 4)
LEADS = range(2, 7)  # C3S lead month 1 is the issue month itself
MIN_MEMBERS, MIN_PAST = 40, 500
TRACE = 0.001 / 86400  # 1 mm a season, in the file's unit (metres a second, times days)
INDICATORS = {"prate": "seasonal_rain_below_normal_prob_c3s", "tmp2m": "seasonal_temp_above_normal_prob_c3s"}
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0), Copernicus Climate Change Service"


def newest_issue(today: date) -> date:
    first = today.replace(day=1)
    return first if today.day > RELEASE_DAY else nmme.add_months(first, -1)


def request_for(var: str, years: list[int], month: int) -> dict:
    return {"originating_centre": CENTRE, "system": SYSTEM, "variable": [VARIABLES[var]], "product_type": ["monthly_mean"],
            "year": [str(y) for y in years], "month": [f"{month:02d}"], "leadtime_month": [str(n) for n in LEADS],
            "area": AREA, "data_format": "netcdf", "download_format": "unarchived"}


def read_seasons(path: Path, var: str, issue_month: int):
    """({season: (past or present member, lat, lon) season values}, transform). Each band says which forecast year, member and lead it is."""
    import numpy as np
    import rasterio
    from rasterio.errors import RasterioIOError
    with rasterio.Env(GDAL_CACHEMAX=16 * 1024 * 1024, GDAL_PAM_ENABLED="NO"):
        ds = None
        for name in BANDS[var]:
            try:
                ds = rasterio.open(f'NETCDF:"{path.as_posix()}":{name}')
                break
            except RasterioIOError:
                continue
        if ds is None:
            raise ValueError(f"no variable {' or '.join(BANDS[var])} in the file")
        with ds:
            t = ds.transform
            if abs(t.a - 1) > 1e-6 or abs(t.e + 1) > 1e-6:
                raise ValueError(f"unexpected grid {ds.width}x{ds.height} {tuple(t)[:6]}")
            total, months = {n: {} for n in SEASONS}, {n: {} for n in SEASONS}
            for b in range(1, ds.count + 1):
                tags = ds.tags(b)
                pick = {k.removeprefix("NETCDF_DIM_").lower(): v for k, v in tags.items() if k.startswith("NETCDF_DIM_")}
                lead = next((int(float(pick[k])) for k in ("forecastmonth", "leadtime_month") if k in pick), None)
                member = (pick.get("forecast_reference_time") or pick.get("indexing_time") or "one", pick.get("number", "0"))
                if lead is None or lead not in LEADS:
                    raise ValueError(f"band {b} does not say its lead month: {tags}")
                m = (issue_month + lead - 2) % 12 + 1
                days = 28.25 if m == 2 else monthrange(2025, m)[1]
                a = ds.read(b, masked=True).filled(np.nan).astype("float32") * np.float32(days)
                for n in SEASONS:
                    if n + 1 <= lead <= n + 3:
                        if member in total[n]:
                            total[n][member] += a
                            if lead in months[n][member]:
                                raise ValueError(f"member {member} has lead month {lead} twice")
                        else:
                            total[n][member] = a.copy()
                        months[n].setdefault(member, set()).add(lead)
    out = {}
    for n in SEASONS:
        if any(len(x) != 3 for x in months[n].values()):
            raise ValueError(f"season {n}: a member lacks one of its three months")
        out[n] = np.stack([total[n][k] for k in sorted(total[n])])
        total[n] = {}
    return out, t


def chances(past, now, positive: bool):
    """(3, lat, lon): share of the members of `now` in the lower, middle and upper third of `past`; NaN without usable thirds."""
    import numpy as np
    lo, hi = np.quantile(past, [1 / 3, 2 / 3], axis=0)
    p = np.stack([(now < lo).mean(0), ((now >= lo) & (now <= hi)).mean(0), (now > hi).mean(0)]).astype("float64")
    bad = ~np.isfinite(past).all(0) | ~np.isfinite(now).all(0) | (hi <= lo) | ((lo <= TRACE) if positive else False)
    p[:, bad] = np.nan
    return p


def unit_weights(transform, height: int, width: int) -> dict:
    """As nmme.load_weights, for any 1 degree grid: how many of each unit's 0.05 degree cells lie in each cell."""
    import numpy as np
    zones, g = chirps3.load_units()["zones"], chirps3.GRID
    row, col = np.nonzero(zones)
    j = np.floor(transform.f - (g["north"] - (row + 0.5) * g["res"])).astype(int)
    i = np.floor(g["west"] + (col + 0.5) * g["res"] - transform.c).astype(int)
    if j.min() < 0 or i.min() < 0 or j.max() >= height or i.max() >= width:
        raise ValueError("the file does not cover Africa")
    zone = zones[row, col].astype(np.int64)
    pair, n = np.unique(zone * height * width + j * width + i, return_counts=True)
    return {"unit": pair // (height * width), "cell": pair % (height * width), "n": n.astype(np.float64), "size": int(zone.max()) + 1}


@register
class C3sSeasonalOutlook(nmme.NmmeSeasonalOutlook):
    dataset_id = "c3s-seas5-seasonal"
    method_version = "c3s-seas5-seasonal/1.0.0"
    scope_kind = "AFRICA"
    indicators = INDICATORS
    provider = "ECMWF SEAS5 via the Copernicus Climate Change Service; chances per admin 1 computed by the Hub"
    system = {"system": "SEAS5", "centre": "ECMWF", "calibration": "none beyond the model's own past forecasts (1993-2016)"}
    transformation = "share of ensemble members per third of the model's past forecasts, area-weighted mean of the 1 degree cells"
    no_value = "No usable thirds over most of this unit for the season (almost no rain in the model)"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one request covers every member State)", "Use --country AFRICA")
        key, issue = era5_land.api_key(), newest_issue(self.today or datetime.now(UTC).date())
        buf, jobs = io.StringIO(), []
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["issue", "published", "variable", "season", "unit", "below", "normal", "above", "valid_share"])
        with tempfile.TemporaryDirectory(prefix="c3s_") as tmp, httpx.Client(timeout=120, follow_redirects=True) as client:
            for var in VARIABLES:
                got = {}
                for part, years in (("past", list(PAST_YEARS)), ("now", [issue.year])):
                    path = Path(tmp) / f"{var}_{part}.nc"
                    try:
                        job = era5_land.retrieve(client, request_for(var, years, issue.month), path, key, execute=EXECUTE)
                    except AcquisitionError as e:
                        if e.status == 403:
                            raise AcquisitionError(str(e), f"Log in to the CDS with the account that owns FSH_CDS_API_KEY, open {PAGE}?tab=download, "
                                                   "accept the licences at the bottom of the form, and run the load again.", 403) from e
                        raise
                    era5_land.unzip_if_needed(path)
                    jobs.append({"variable": var, "part": part, **job})
                    try:
                        got[part], transform = read_seasons(path, var, issue.month)
                    except (ValueError, OSError) as e:
                        raise AcquisitionError(f"The C3S {var} file is not as expected: {e}", f"Inspect the request on {PAGE}.") from e
                    path.unlink()
                for n in SEASONS:
                    past, now = got["past"].pop(n), got["now"].pop(n)
                    if len(past) < MIN_PAST or len(now) < MIN_MEMBERS:
                        raise AcquisitionError(f"C3S gave {len(past)} past and {len(now)} present members for {var}", f"Check the system on {PAGE}.")
                    weights = unit_weights(transform, *past.shape[1:])
                    means, share = nmme.unit_means(chances(past, now, var == "prate"), weights)
                    for u in chirps3.load_units()["units"]:
                        i = u["idx"]
                        held = float(share[i]) if i < weights["size"] and share[i] == share[i] else 0.0
                        w.writerow([issue.isoformat(), (issue + timedelta(days=RELEASE_DAY - 1)).isoformat(), var, n, i,
                                    *([f"{100 * means[k][i]:.2f}" for k in range(3)] if held else ["", "", ""]), f"{held:.3f}"])
        return Acquired(
            content=buf.getvalue().encode(), source_url=PAGE, content_type="text/csv",
            release_label=f"ECMWF SEAS5 (system {SYSTEM}) seasonal chances, {issue:%B %Y} issue", provider_modified_at=None, license=LICENCE,
            provider_metadata={"dataset_page": PAGE, "issue": issue.isoformat(), "past_years": [PAST_YEARS[0], PAST_YEARS[-1]],
                               "request": request_for("prate", [issue.year], issue.month),
                               "files": [{k: j[k] for k in ("variable", "part", "bytes")} for j in jobs],
                               "attribution": era5_land.ATTRIBUTION.format(year=issue.year),
                               "zones": {"checksum": chirps3.load_units()["checksum"]}}, suffix=".csv")
