"""Build the 1991-2020 CHIRPS v3 dekadal averages per admin-1 unit (backend/app/registry/data/chirps3/).

WFP's own v3 long-term-average rasters are not public (its bucket answered 403 on 2026-12-15), so the Hub builds
the baseline from the public final dekadal rasters: for each unit and each of the 36 dekads of the year, the mean
over 1991-2020 of the unit's dekad mean (valid cells only). Because a unit mean is linear in the cell values, the
anomaly the adapter computes (unit rainfall / unit average) equals the ratio of the unit's rainfall totals.

Run once after scripts/build_chirps_admin1.py (needs rasterio; about 1,080 range reads, 20-60 minutes):

    python scripts/build_chirps_lta.py [--cache path/to/dir] [--workers 8]

Each year's unit means are cached, so an interrupted run resumes. A dekad needs at least MIN_YEARS valid years,
otherwise the unit has no average for it and the adapter records the anomaly as missing.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters.chirps3 import BASELINE, OUT_DIR, dekads, load_units, raster_url, read_window, zonal_means  # noqa: E402

YEARS = range(1991, 2021)
MIN_YEARS = 25


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "cache" / "chirps3-lta")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    units = load_units()
    n = len(units["units"])
    zones = units["zones"]

    def one(d: date):
        f = a.cache / f"{units['checksum']}_{d:%Y%m%d}.npy"
        if f.exists():
            return d, np.load(f)
        mean, _ = zonal_means(read_window(raster_url(d)), zones, n)
        np.save(f, mean)
        return d, mean

    todo = [d for y in YEARS for d in dekads(date(y, 1, 1), date(y, 12, 31))]
    total = np.zeros((36, n + 1))
    count = np.zeros((36, n + 1))
    done = 0
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for d, mean in pool.map(one, todo):
            k = (d.month - 1) * 3 + (0 if d.day < 11 else 1 if d.day < 21 else 2)
            ok = np.isfinite(mean)
            total[k, ok] += mean[ok]
            count[k, ok] += 1
            done += 1
            if done % 36 == 0:
                print(f"{d.year} done ({done}/{len(todo)})", flush=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        avg = np.where(count >= MIN_YEARS, total / np.maximum(count, 1), np.nan)
    lta = {str(u["idx"]): [None if not np.isfinite(avg[k, u["idx"]]) else round(float(avg[k, u["idx"]]), 3)
                           for k in range(36)] for u in units["units"]}
    no_base = [f"{u['iso3']} {u['name']}" for u in units["units"] if all(v is None for v in lta[str(u["idx"])])]
    (OUT_DIR / "lta_1991_2020.json").write_text(json.dumps({
        "built": date.today().isoformat(), "baseline": BASELINE, "years": [YEARS[0], YEARS[-1]],
        "min_years": MIN_YEARS, "zones_checksum": units["checksum"],
        "source": "CHIRPS v3.0 final dekadal rasters, data.source.coop/wfp/chirps-dekad (CC BY 4.0)",
        "method": "per unit and dekad of the year: mean over the years of the unit's dekad mean (valid cells)",
        "lta": lta}, separators=(",", ":")), encoding="utf-8")
    print(f"{n} units; units with no baseline (no valid CHIRPS cell): {no_base}")


if __name__ == "__main__":
    main()
