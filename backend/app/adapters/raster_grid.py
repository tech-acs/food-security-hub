"""Reads a public raster on the Hub's admin-1 zone grid (0.05 degree, chirps3.GRID) without storing the raster.

Every source raster is averaged onto the same grid, so that one zone mask, built once from the OCHA boundaries, serves
all of them. Only the part of the file that covers Africa is requested, and only the detail the grid needs.
"""
from app.adapters import chirps3

GDAL_ENV = dict(chirps3.GDAL_ENV) | {"GDAL_HTTP_TIMEOUT": "120", "GDAL_CACHEMAX": 32 * 1024 * 1024}
MIN_ACROSS = 4


def read_on_zones(url: str, *, nodata: float | None = None, scale: float = 1.0, size: tuple[int, int] | None = None):
    """The raster as float32 on the zone grid: the mean of the valid source cells in each grid cell, NaN where there is
    none. `size` (width, height) is what the file must have: a changed grid is refused, not guessed at."""
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    g = chirps3.GRID
    path = url if not url.startswith("http") else "/vsicurl/" + url
    with rasterio.Env(**GDAL_ENV):
        with rasterio.open(path) as src:
            # The warper reads full detail unless told otherwise: take the coarsest stored copy that still has at least
            # MIN_ACROSS cells across a grid cell.
            fit = [k for k, f in enumerate(src.overviews(1)) if f * abs(src.transform.a) * MIN_ACROSS <= g["res"]]
            full = (src.width, src.height)
        src = rasterio.open(path, overview_level=fit[-1]) if fit else rasterio.open(path)
    with rasterio.Env(**GDAL_ENV), src:
        if src.crs is None or src.crs.to_epsg() != 4326 or (size and full != size):
            raise ValueError(f"unexpected grid in {url}: {src.crs} {full[0]}x{full[1]}")
        hole = src.nodata if nodata is None else nodata
        with WarpedVRT(src, src_nodata=hole, nodata=np.nan, dtype="float32", crs="EPSG:4326",
                       transform=from_origin(g["west"], g["north"], g["res"], g["res"]), width=g["width"], height=g["height"],
                       resampling=Resampling.average, warp_mem_limit=32) as grid:
            out = np.empty((g["height"], g["width"]), dtype="float32")
            step = 160  # in strips, so that the warper never holds the whole window
            for top in range(0, g["height"], step):
                n = min(step, g["height"] - top)
                out[top:top + n] = grid.read(1, window=((top, top + n), (0, g["width"])))
    return out * scale if scale != 1 else out


def zone_stats(values, below: float | None = None):
    """Per zone index: (mean of the valid cells, valid cells, share of the valid cells under `below` or None)."""
    import numpy as np
    units = chirps3.load_units()
    zones, n = units["zones"], len(units["units"])
    ok = (zones > 0) & np.isfinite(values)
    z, v = zones[ok], values[ok]
    cells = np.bincount(z, minlength=n + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(cells > 0, np.bincount(z, weights=v, minlength=n + 1) / np.maximum(cells, 1), np.nan)
        share = None if below is None else np.where(cells > 0, np.bincount(z[v < below], minlength=n + 1) / np.maximum(cells, 1), np.nan)
    return mean, cells, share


def download(url: str, path, tries: int = 12) -> str | None:
    """Fetch a whole file to `path`, resuming where the server cut it short. A file is complete only when it has the size
    the server first announced: some servers end a transfer early and still report success. Returns Last-Modified."""
    import httpx

    from app.adapters.http import AcquisitionError
    size, stamp, have = None, None, 0
    with httpx.Client(timeout=60, follow_redirects=True) as client, open(path, "wb") as out:
        for _ in range(tries):
            try:
                with client.stream("GET", url, headers={"Range": f"bytes={have}-", "Accept-Encoding": "identity"}) as r:
                    if r.status_code == 404:
                        raise AcquisitionError(f"Not published: {url}", status=404)
                    if r.status_code not in (200, 206):
                        continue
                    if r.status_code == 200 and have:  # the server ignored the range: start again
                        out.seek(0)
                        out.truncate()
                        have = 0
                    total = int(r.headers["content-range"].rpartition("/")[2]) if r.status_code == 206 else \
                        int(r.headers.get("content-length") or 0)
                    new = r.headers.get("last-modified")
                    if size is not None and (total, new) != (size, stamp):
                        raise AcquisitionError(f"{url} changed while it was being read", "Retry later.")
                    size, stamp = total, new
                    for chunk in r.iter_bytes(1 << 18):
                        out.write(chunk)
                        have += len(chunk)
            except httpx.HTTPError:
                pass
            if size and have == size:
                return stamp
    raise AcquisitionError(f"Only {have} of {size} bytes of {url} arrived", "Retry later.")
