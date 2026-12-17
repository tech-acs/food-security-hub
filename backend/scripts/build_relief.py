"""Build the optional relief basemap for the Africa maps (frontend/public/relief/africa-relief.webp).

Input: Natural Earth GRAY_50M_SR (grey shaded relief, 1:50m, public domain; https://www.naturalearthdata.com/),
unzipped, and the UN country polygons (data/un_boundaries/countries.geojson, from the un-africa-boundaries fetch).

The relief carries no borders and no names, so the UN boundary lines stay the only borders drawn. It is cropped to
the map frame (equirectangular, the same origin as frontend/lib/geo/africa.json), resampled to RELIEF_PX_PER_DEG
pixels per degree, masked to land with the UN polygons (the sea is transparent), and stretched so flat land is
white: the map draws it with a multiply blend over the data fills, so it shades the terrain without changing a
fill's class colour on flat ground.

    python scripts/build_relief.py path/to/GRAY_50M_SR.tif
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject

ROOT = Path(__file__).resolve().parents[2]
UN = ROOT / "data" / "un_boundaries" / "countries.geojson"
OUT = ROOT / "frontend" / "public" / "relief" / "africa-relief.webp"
# the frame of frontend/lib/geo/africa.json (scripts/build_africa_map.py): origin -26.0E 38.5N, 905 x 740 at 10 px/deg
LON0, LAT1, LON1, LAT0 = -26.0, 38.5, 64.5, -35.5
RELIEF_PX_PER_DEG = 20


def main(src: str) -> None:
    w = round((LON1 - LON0) * RELIEF_PX_PER_DEG)
    h = round((LAT1 - LAT0) * RELIEF_PX_PER_DEG)
    dst_t = from_origin(LON0, LAT1, 1 / RELIEF_PX_PER_DEG, 1 / RELIEF_PX_PER_DEG)
    grey = np.zeros((h, w), dtype=np.float32)
    with rasterio.open(src) as ds:
        reproject(rasterio.band(ds, 1), grey, src_transform=ds.transform, src_crs=ds.crs or "EPSG:4326",
                  dst_transform=dst_t, dst_crs="EPSG:4326", resampling=Resampling.average)
    feats = json.loads(UN.read_text(encoding="utf-8"))["features"]
    land = rasterize(((f["geometry"], 1) for f in feats), out_shape=(h, w), transform=dst_t, fill=0,
                     all_touched=True, dtype="uint8").astype(bool)
    vals = grey[land]
    lo, flat = float(np.percentile(vals, 1)), float(np.percentile(vals, 60))
    shade = np.clip((grey - lo) / max(1.0, flat - lo), 0, 1) * 255
    alpha = np.where(land, 255, 0).astype(np.uint8)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.dstack([shade.astype(np.uint8), alpha]), "LA").convert("RGBA").save(OUT, "WEBP", quality=72, method=6)
    meta = {"source": "Natural Earth GRAY_50M_SR (grey shaded relief, 1:50m), public domain",
            "frame": {"lon0": LON0, "lat1": LAT1, "lon1": LON1, "lat0": LAT0}, "px_per_deg": RELIEF_PX_PER_DEG,
            "size": [w, h], "masked_to": "UN BNDA_simplified country polygons", "stretch": {"low": lo, "flat": flat}}
    OUT.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(OUT, OUT.stat().st_size, "bytes", w, "x", h)


if __name__ == "__main__":
    main(sys.argv[1])
