"""NMME seasonal outlook per admin-1 unit: tercile probabilities for rainfall and temperature (A03).

Source: NOAA Climate Prediction Center (CPC), North American Multi-Model Ensemble. One netCDF file per variable and
issue month, open and without a key, published about the 7th or 8th of the month:
`https://ftp.cpc.ncep.noaa.gov/NMME/prob/netcdf/{prate|tmp2m}.{YYYYMM}.prob.adj.seas.nc`. The forecast is NOAA's: the
Hub averages it over admin-1 units and changes nothing else.

What the files hold (checked 2026-12-30 against the maps NOAA publishes for the December 2026 issue):
- `prob_below`, `prob_norm`, `prob_above`: probability (0 to 1, although the unit attribute says percent) that the
  season falls in the lower, middle or upper third of the models' own past forecasts. They sum to 1.
- `adj` files are the calibrated product NOAA maps under `NMME/prob/pac/` ("PAC calibrated"): season 1 of those maps
  agrees with this file, not with the uncalibrated one.
- `target` counts months since January 1960 and is the FIRST month of a three-month season. The first band is the season
  starting in the issue month. NOAA's "season 1" is the second band (December issue: January to March), and it maps five
  seasons. The Hub stores those five and no other band.
- The grid is 1 degree, cell centres on whole degrees. Cells with the fill value have no calibrated probability.

What is computed: each unit takes the mean of the 1 degree cells it lies in, weighted by the number of its 0.05
degree CHIRPS zone cells in each. The two grids nest exactly. A unit with a value on less than half of its area is
stored as missing. A 1 degree cell is about 110 km wide, so small neighbouring units share the same forecast.

Rainfall seasons that are normally dry in the unit (1991-2020 average under chirps3.LOW_BASELINE_MM["3m"] mm over the
three months) carry `dry_season`: "below normal" says little there, and summaries leave them out.
"""
import csv
import hashlib
import io
import os
import tempfile
from calendar import monthrange
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.adapters import chirps3
from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch

BASE = "https://ftp.cpc.ncep.noaa.gov/NMME/prob/netcdf/"
PAGE = "https://www.cpc.ncep.noaa.gov/products/NMME/"
LICENCE = "Public domain (US National Weather Service); cite Kirtman et al. 2014"
CITATION = ("Kirtman, B. P. et al. (2014): The North American Multimodel Ensemble: Phase-1 seasonal-to-interannual prediction; "
            "Phase-2 toward developing intraseasonal prediction. Bull. Amer. Meteor. Soc., 95, 585-601")
VARIABLES = {"prate": "seasonal_rain_below_normal_prob", "tmp2m": "seasonal_temp_above_normal_prob"}
TERCILES = ("below", "norm", "above")
SEASONS = range(1, 6)  # NOAA's seasons 1 to 5 = bands 2 to 6 of the file
LOOK_BACK_MONTHS = 2  # the newest issue is this month's, or an earlier one until NOAA publishes
MIN_VALID_SHARE = 0.5
NLAT, NLON = 181, 360  # 90N to 90S, 0 to 359E, centres on whole degrees


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def add_months(d: date, n: int) -> date:
    k = d.year * 12 + d.month - 1 + n
    return date(k // 12, k % 12 + 1, 1)


def season(issue: date, n: int) -> tuple[date, date]:
    """First and last day of NOAA's season `n` (1-5) of an issue: season 1 starts the month after the issue month."""
    start, last = add_months(issue, n), add_months(issue, n + 2)
    return start, date(last.year, last.month, monthrange(last.year, last.month)[1])


def file_url(var: str, issue: date) -> str:
    return f"{BASE}{var}.{issue:%Y%m}.prob.adj.seas.nc"


@lru_cache(maxsize=1)
def load_weights() -> dict:
    """For each (unit, 1 degree cell) pair, the number of the unit's 0.05 degree cells that lie in the cell."""
    import numpy as np
    units = chirps3.load_units()
    g = chirps3.GRID
    row, col = np.nonzero(units["zones"])
    zone = units["zones"][row, col].astype(np.int64)
    # integer arithmetic in twentieths of a degree, so that cell edges cannot be missed by rounding
    j = (round((90.5 - g["north"]) / g["res"]) + row) // 20
    i = (round((g["west"] + 0.5) / g["res"]) + col) // 20 % NLON
    pair, n = np.unique(zone * NLAT * NLON + j * NLON + i, return_counts=True)
    return {"unit": pair // (NLAT * NLON), "cell": pair % (NLAT * NLON), "n": n.astype(np.float64),
            "size": int(zone.max(initial=0)) + 1}


def unit_means(fields, weights: dict):
    """(means per field and unit, share of each unit's area with a value). `fields`: (3, 181, 360), NaN = no value."""
    import numpy as np
    vals = np.asarray(fields, dtype=np.float64).reshape(len(fields), -1)[:, weights["cell"]]
    ok = np.isfinite(vals).all(0)
    size = weights["size"]
    total = np.bincount(weights["unit"], weights=weights["n"], minlength=size)
    held = np.bincount(weights["unit"][ok], weights=weights["n"][ok], minlength=size)
    with np.errstate(invalid="ignore", divide="ignore"):
        means = np.stack([np.bincount(weights["unit"][ok], weights=v[ok] * weights["n"][ok], minlength=size) / held
                          for v in vals])
        return means, held / total


def read_seasons(path: str, issue: date):
    """Yield (season number, (below, norm, above) fields as (3, 181, 360) with NaN) and check the file is what we expect."""
    import numpy as np
    import rasterio
    first = (issue.year - 1960) * 12 + issue.month - 1
    with rasterio.Env(GDAL_CACHEMAX=16 * 1024 * 1024, GDAL_PAM_ENABLED="NO"):
        ds = {}
        try:
            for k in TERCILES:
                ds[k] = rasterio.open(f'NETCDF:"{path}":prob_{k}')
                d = ds[k]
                if (d.height, d.width) != (NLAT, NLON) or abs(d.transform.c + 0.5) > 1e-6 or abs(d.transform.f - 90.5) > 1e-6:
                    raise ValueError(f"unexpected grid {d.height}x{d.width} {tuple(d.transform)[:6]}")
                targets = [round(float(d.tags(b).get("NETCDF_DIM_target", "nan"))) for b in range(1, d.count + 1)]
                if targets != list(range(first, first + d.count)) or d.count <= max(SEASONS):
                    raise ValueError(f"unexpected target months {targets} for the {issue:%Y-%m} issue")
            for n in SEASONS:
                a = np.stack([ds[k].read(n + 1, masked=True).filled(np.nan) for k in TERCILES]).astype("float64")
                ok = np.isfinite(a).all(0)
                if not ok.any() or a[:, ok].min() < -0.001 or a[:, ok].max() > 1.001 or np.abs(a[:, ok].sum(0) - 1).max() > 0.02:
                    raise ValueError(f"season {n}: the three probabilities do not add up to 1")
                a[:, ~ok] = np.nan
                yield n, a
        finally:
            for d in ds.values():
                d.close()


def published(url: str) -> bool:
    for _ in range(3):
        try:
            r = httpx.head(url, timeout=30, follow_redirects=True)
        except httpx.HTTPError:
            continue
        if r.status_code == 200:
            return True
        if r.status_code in (403, 404):
            return False
    raise AcquisitionError("NOAA's NMME server did not answer", "Retry later.")


def latest_issue(today: date) -> date:
    """The newest issue month for which both files are published."""
    for back in range(LOOK_BACK_MONTHS + 1):
        issue = add_months(today, -back)
        if all(published(file_url(v, issue)) for v in VARIABLES):
            return issue
    raise AcquisitionError(f"No NMME seasonal forecast issued in the last {LOOK_BACK_MONTHS + 1} months was found",
                           f"Check {BASE} for new file names.")


@register
class NmmeSeasonalOutlook:
    dataset_id = "noaa-nmme-seasonal"
    method_version = "noaa-nmme-seasonal/1.0.0"
    scope_kind = "AFRICA"
    # what a second seasonal forecast (c3s_seasonal) says differently
    indicators = VARIABLES
    provider = "NOAA Climate Prediction Center (NMME); admin-1 means computed by the Hub"
    system = {"system": "NMME", "centre": "NOAA CPC", "calibration": "NOAA calibrated (adj)"}
    transformation = "area-weighted mean of NOAA's 1 degree calibrated probabilities over the unit"
    no_value = "NOAA gives no calibrated probability over most of this unit for the season"

    def __init__(self, today: date | None = None):
        self.today = today  # tests pin it

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every member State)", "Use --country AFRICA")
        issue = latest_issue(self.today or datetime.now(UTC).date())
        units, weights = chirps3.load_units(), load_weights()
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["issue", "published", "variable", "season", "unit", "below", "normal", "above", "valid_share"])
        files = []
        for var in VARIABLES:
            url = file_url(var, issue)
            got = fetch(url, use_cache=False)
            head = {k.lower(): v for k, v in got.headers.items()}
            modified = parsedate_to_datetime(head["last-modified"]) if head.get("last-modified") else None
            files.append({"url": url, "sha256": hashlib.sha256(got.content).hexdigest(), "bytes": len(got.content),
                          "modified": modified.isoformat() if modified else None})
            fd, tmp = tempfile.mkstemp(suffix=".nc", prefix="nmme_")
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(got.content)
                del got
                for n, fields in read_seasons(Path(tmp).as_posix(), issue):
                    means, share = unit_means(fields, weights)
                    for u in units["units"]:
                        i = u["idx"]
                        held = float(share[i]) if i < weights["size"] and share[i] == share[i] else 0.0
                        p = [f"{100 * means[k][i]:.2f}" for k in range(3)] if held else ["", "", ""]
                        w.writerow([issue.isoformat(), modified.date().isoformat() if modified else "", var, n, i, *p,
                                    f"{held:.3f}"])
            except (ValueError, OSError) as e:  # rasterio's errors are OSErrors
                raise AcquisitionError(f"The NMME {var} file is not as expected: {e}",
                                       "The layout may have changed: compare it with NOAA's maps before loading.") from e
            finally:
                Path(tmp).unlink(missing_ok=True)
        return Acquired(
            content=buf.getvalue().encode(), source_url=BASE, content_type="text/csv",
            release_label=f"NMME calibrated seasonal probabilities, {issue:%B %Y} issue",
            provider_modified_at=max((datetime.fromisoformat(f["modified"]) for f in files if f["modified"]), default=None),
            license=LICENCE,
            provider_metadata={"dataset_page": PAGE, "citation": CITATION, "issue": issue.isoformat(), "files": files,
                               "zones": {"checksum": units["checksum"], "units": len(units["units"])},
                               "processing": "mean of the 1 degree cells per unit, weighted by the unit's 0.05 degree cells"},
            suffix=".csv")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows = list(csv.DictReader(io.StringIO(content.decode())))
        need = {"issue", "published", "variable", "season", "unit", "below", "normal", "above", "valid_share"}
        if not rows or not need <= set(rows[0]):
            return ParseResult([], [], structural_error=f"Schema change: missing {sorted(need - set(rows[0] if rows else ()))}")
        known, out, issues = chirps3.load_units()["by_idx"], [], []
        for i, r in enumerate(rows, start=2):
            try:
                p = {k: float(r[k]) for k in ("below", "normal", "above")} if r["below"] else None
                row = {"issue": date.fromisoformat(r["issue"]), "variable": r["variable"], "season": int(r["season"]),
                       "published": date.fromisoformat(r["published"]) if r["published"] else None,
                       "unit": int(r["unit"]), "p": p, "share": float(r["valid_share"])}
            except ValueError as e:
                issues.append(Issue("error", "invalid_value", str(e), f"line {i}"))
                continue
            if row["unit"] not in known or row["variable"] not in VARIABLES or row["season"] not in SEASONS:
                issues.append(Issue("error", "unknown_key", f"{r['variable']} season {r['season']} zone {r['unit']}", f"line {i}"))
            elif p and (min(p.values()) < 0 or abs(sum(p.values()) - 100) > 2):
                issues.append(Issue("error", "out_of_range", f"probabilities {p}", f"line {i}"))
            else:
                out.append(row)
        return ParseResult(out, issues, total_rows=len(rows))

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        units, lta = chirps3.load_units()["by_idx"], chirps3.load_lta()["lta"]
        dry_mm = chirps3.LOW_BASELINE_MM["3m"]
        out = []
        for r in rows:
            u, var = units[r["unit"]], r["variable"]
            start, end = season(r["issue"], r["season"])
            p = {k: round(v, 1) for k, v in r["p"].items()} if r["p"] and r["share"] >= MIN_VALID_SHARE else None
            v = None if p is None else p["below" if var == "prate" else "above"]
            normal = None
            if var == "prate" and (base := lta.get(str(u["idx"]))):
                mm = [base[(3 * (start.month - 1) + k) % 36] for k in range(9)]
                normal = None if None in mm else round(sum(mm), 1)
            key = (u["code"], f"{r['issue']:%Y-%m}", r["season"], var)
            out.append(dict(
                record_key=_key(self.dataset_id, u["iso3"], *key), source_record_id="/".join(map(str, key)),
                upstream_key=f"{'nmme' if self.dataset_id == 'noaa-nmme-seasonal' else self.dataset_id}:{u['iso3']}:" + ":".join(map(str, key)),
                indicator_id=self.indicators[var],
                original_provider=self.provider,
                evidence_type="forecast", iso3=u["iso3"], geography_level="admin1", geography_label=u["name"],
                boundary_version=u["boundary"][:80], period_start=start, period_end=end, publication_date=r["published"],
                original_value=v, original_unit="%", value=v, unit="% probability",
                transformation=self.transformation,
                availability="available" if v is not None else "missing",
                missing_reason=None if v is not None else self.no_value,
                validation_status="provisional", method_version=self.method_version,
                quality_flags=["dry_season"] if normal is not None and normal < dry_mm else [],
                forecast=self.system | {"issue": r["issue"].isoformat(), "season": r["season"], "probabilities_pct": p},
                attrs={"n_pixels": u["cells"], "unit_code": u["code"], "valid_share": r["share"],
                       "normal_mm": normal, "boundary_licence": u["license"]}))
        return out
