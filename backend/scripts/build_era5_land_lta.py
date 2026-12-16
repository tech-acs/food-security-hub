"""Build the 1991-2020 ERA5-Land monthly means per admin-1 unit (backend/app/registry/data/era5_land/).

For each unit and calendar month: the mean and the standard deviation (ddof 1) over 1991-2020 of the unit's monthly
mean 2 m temperature (deg C) and top-layer volumetric soil water (m3/m3), on the zone grid the adapter uses
(app.adapters.era5_land.load_zones, derived from the CHIRPS v3 zones). A calendar month needs at least MIN_YEARS
valid years, otherwise the unit has no baseline for it and the adapter records the anomaly as missing.

Needs FSH_CDS_API_KEY (a CDS personal access token) and the dataset licence accepted on
https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means?tab=download by the same account.
One CDS job per year (12 months, 2 variables, Africa window, GRIB, about 30 MB): 30 jobs, usually 30-90 minutes
depending on the CDS queue. Run after scripts/build_chirps_admin1.py, from backend/:

    python scripts/build_era5_land_lta.py [--cache path/to/dir]

Each year's unit means are cached, so an interrupted run resumes. Commit the JSON it writes.
"""
import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters.era5_land import (BASELINE, LTA_FILE, OUT_DIR, api_key, load_zones, request_for,  # noqa: E402
                                    retrieve, zonal_table)

YEARS = range(1991, 2021)
MIN_YEARS = 25
VARS = ("t2m", "swvl1")


def year_means(year: int, zones: dict, key: str, client: httpx.Client) -> np.ndarray:
    """(2, 12, n+1) unit means for one year: t2m in K, swvl1 in m3/m3; NaN where no valid cell."""
    n = len(zones["units"])
    out = np.full((2, 12, n + 1), np.nan)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"era5land_{year}.grib"
        retrieve(client, request_for(year, list(range(1, 13))), path, key)
        for month, var, _expver, mean, _cells in zonal_table(path, zones):
            if month.year == year:
                out[VARS.index(var), month.month - 1] = mean
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path,
                    default=Path(__file__).resolve().parents[2] / "data" / "cache" / "era5-land-lta")
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    key = api_key()
    zones = load_zones()
    n = len(zones["units"])
    stack = []
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        for y in YEARS:
            f = a.cache / f"{zones['checksum']}_{y}.npy"
            if f.exists():
                m = np.load(f)
            else:
                m = year_means(y, zones, key, client)
                np.save(f, m)
            if np.isnan(m).all():
                raise SystemExit(f"{y}: no value at all; check the CDS file")
            stack.append(m)
            print(f"{y} done", flush=True)
    s = np.stack(stack)  # (years, 2, 12, n+1)
    count = np.isfinite(s).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count >= MIN_YEARS, np.nanmean(s, 0), np.nan)
        sd = np.where(count >= MIN_YEARS, np.nanstd(s, 0, ddof=1), np.nan)

    def col(arr, v, u, offset=0.0, nd=3):
        return [None if not np.isfinite(arr[v, k, u]) else round(float(arr[v, k, u]) + offset, nd) for k in range(12)]

    lta = {str(u["idx"]): {"t2m_c": col(mean, 0, u["idx"], -273.15, 3), "t2m_sd": col(sd, 0, u["idx"], 0, 3),
                           "swvl1": col(mean, 1, u["idx"], 0, 4), "swvl1_sd": col(sd, 1, u["idx"], 0, 4)}
           for u in zones["units"]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LTA_FILE.write_text(json.dumps({
        "built": date.today().isoformat(), "baseline": BASELINE, "years": [YEARS[0], YEARS[-1]],
        "min_years": MIN_YEARS, "zones_checksum": zones["checksum"], "chirps_zones_checksum": zones["source_checksum"],
        "source": "ERA5-Land monthly averaged reanalysis (reanalysis-era5-land-monthly-means), Copernicus Climate "
                  "Change Service, CC BY 4.0, https://doi.org/10.24381/cds.68d2bb30",
        "method": "per unit and calendar month: mean and standard deviation (ddof 1) over the years of the unit's "
                  "monthly mean (valid cells); t2m in deg C, swvl1 in m3/m3",
        "lta": lta}, separators=(",", ":")), encoding="utf-8")
    none = [f"{u['iso3']} {u['name']}" for u in zones["units"] if all(v is None for v in lta[str(u["idx"])]["t2m_c"])]
    print(f"{n} units written to {LTA_FILE}; units with no baseline (no valid cell): {none}")


if __name__ == "__main__":
    main()
