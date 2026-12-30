"""Build the 1 km (30 arc-second) admin-1 grids used to add up WorldPop counts (registry/data/admin1/admin1_1km.npz).

    python scripts/build_admin1_1km.py path/to/un_boundaries path/to/global_admin1.gdb.zip

Same units as the CHIRPS zone grid: OCHA COD-AB admin 1 clipped to the UN country polygon. The 0.05 degree grid is too coarse for
towns that are units of their own. A cell belongs to the unit that holds its centre; a unit without any centre takes the cells
it touches. One small array per country: cell (r, c) covers 38 - (top + r) / 120 N and -26 + (left + c) / 120 E, downwards and eastwards;
the value is the position of the unit in the country's sorted code list, plus one.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pyogrio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely import from_wkb
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters import chirps3  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "registry" / "data" / "admin1" / "admin1_1km.npz"


def main() -> None:
    un_dir, gdb = Path(sys.argv[1]), Path(sys.argv[2])
    un = {f["properties"]["iso3"]: shape(f["geometry"])
          for f in json.loads((un_dir / "countries.geojson").read_text(encoding="utf-8"))["features"]}
    codes: dict[str, list[str]] = {}
    for u in chirps3.load_units()["units"]:
        codes.setdefault(u["iso3"], []).append(u["code"])
    meta, _, wkb, fields = pyogrio.raw.read(gdb, layer="global_admin1", encoding="utf-8", columns=["adm1_pcode"])
    pcodes = dict(zip(meta["fields"], fields))["adm1_pcode"]
    geom = {str(p): g for p, g in zip(pcodes, wkb)}
    out = {}
    for iso, own in sorted(codes.items()):
        own = sorted(own)
        shapes = [from_wkb(geom[c]).buffer(0).intersection(un[iso]) for c in own]
        w, s, e, n = un[iso].bounds
        left, top = int(np.floor((w + 26) * 120)) - 1, int(np.floor((38 - n) * 120)) - 1
        width, height = int(np.ceil((e + 26) * 120)) + 1 - left, int(np.ceil((38 - s) * 120)) + 1 - top
        t = from_origin(-26 + left / 120, 38 - top / 120, 1 / 120, 1 / 120)
        a = rasterize([(g, k) for k, g in enumerate(shapes, 1) if not g.is_empty], out_shape=(height, width), transform=t, fill=0, dtype="uint8")
        for k, g in enumerate(shapes, 1):
            if not (a == k).any() and not g.is_empty:
                a[rasterize([(g, 1)], out_shape=(height, width), transform=t, fill=0, dtype="uint8", all_touched=True) == 1] = k
        small = [own[k - 1] for k in range(1, len(own) + 1) if (a == k).sum() == 0]
        out[iso], out[iso + "_at"], out[iso + "_codes"] = a, np.array([top, left]), np.array(own)
        print(iso, a.shape, len(own), "no cell:", small, flush=True)
    np.savez_compressed(OUT, **out)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
