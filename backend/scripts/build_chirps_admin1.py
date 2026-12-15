"""Build the admin-1 zone grid the CHIRPS v3 adapter averages rainfall over (backend/app/registry/data/chirps3/).

Run once, locally, whenever the admin-1 boundary set changes (needs rasterio, shapely >= 2 and pyogrio, none of
which the API image needs for this step):

    python scripts/build_chirps_admin1.py path/to/un_boundaries path/to/global_admin1.gdb.zip

Inputs
- OCHA COD-AB global admin 1 ("Global - Subnational Administrative Boundaries", HDX dataset cod-ab-global,
  global_admin1.gdb.zip; CC BY-IGO; edge-matched by OCHA ISS). Rows carry P-codes (adm1_pcode) and the date each
  country's boundaries are valid from, recorded per unit.
- UN Geospatial BNDA_simplified country polygons (`countries.geojson` from the `un-africa-boundaries` fetch).

Why COD-AB and not geoBoundaries gbOpen: on 2026-12-15 the gbOpen ADM1 file for Ethiopia held 6 mislabelled
polygons for 11 regions, and gbOpen licences vary by country (CC BY, CC BY-SA, ODbL). COD-AB is the humanitarian
common operational dataset: one licence, current units (Ethiopia: 15 including Sidama and the 2023 regions) and
P-codes shared with WFP, IPC and partners.

Method
- Every admin-1 polygon is clipped to its country's UN polygon. Western Sahara (ESH) and the undetermined areas
  (Halaib Triangle, Bir Tawil, Ilemi area) are therefore in no admin-1 unit and no country, and a provider
  polygon that strays across a UN border loses the part outside it.
- The clipped polygons are burnt onto the CHIRPS v3 0.05 degree grid over the Africa window, a cell going to the
  unit that contains its centre. Cells inside a UN country that no admin-1 polygon covers (slivers where the two
  boundary sets disagree) take the nearest unit of the same country, by repeated one-cell growth.
- A unit too small to contain any cell centre (a small island) gets the cell under a point inside it when that
  cell is otherwise unassigned; otherwise it has no cell and its rainfall is recorded as missing.

Outputs (committed; small): mask.npz (uint16 zone index per cell, 0 = no unit) and units.json (index -> ISO3,
P-code, name, cells). Rebuilding the grid changes the units, so the long-term averages
(scripts/build_chirps_lta.py) must be rebuilt after it.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pyogrio
from rasterio import features
from rasterio.transform import Affine
from shapely import from_wkb
from shapely.geometry import mapping, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters.chirps3 import GRID, OUT_DIR  # noqa: E402
from app.registry.countries import COUNTRIES  # noqa: E402

LICENCE = "OCHA COD-AB global admin 1, CC BY-IGO (HDX cod-ab-global)"


def grow(zones: np.ndarray, country: np.ndarray, unit_country: np.ndarray, steps: int = 60) -> np.ndarray:
    """Give unassigned cells inside a country the zone of a neighbouring cell of the same country."""
    z = zones.copy()
    for _ in range(steps):
        todo = (z == 0) & (country > 0)
        if not todo.any():
            break
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nb = np.zeros_like(z)
            src = z[max(dy, 0):z.shape[0] + min(dy, 0), max(dx, 0):z.shape[1] + min(dx, 0)]
            nb[max(-dy, 0):z.shape[0] + min(-dy, 0), max(-dx, 0):z.shape[1] + min(-dx, 0)] = src
            ok = todo & (nb > 0) & (unit_country[nb] == country)
            z[ok] = nb[ok]
            todo &= ~ok
    return z


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("un_dir", type=Path)
    ap.add_argument("cod_ab", type=Path, help="global_admin1.gdb.zip from HDX cod-ab-global")
    a = ap.parse_args()
    un = {f["properties"]["iso3"]: shape(f["geometry"])
          for f in json.loads((a.un_dir / "countries.geojson").read_text(encoding="utf-8"))["features"]}
    iso_list = [c[0] for c in COUNTRIES]
    names_en = {c[0]: c[3] for c in COUNTRIES}
    missing = [i for i in iso_list if i not in un]
    if missing:
        sys.exit(f"UN polygons missing for {missing}")
    meta, _, wkb, fields = pyogrio.raw.read(a.cod_ab, layer="global_admin1", encoding="utf-8",
                                            columns=["adm1_pcode", "adm1_name", "adm0_pcode", "valid_from", "version"])
    col = dict(zip(meta["fields"], fields))  # pyogrio returns the layer's field order, not the requested one
    cod: dict[str, list] = {}
    for g, pcode, name, iso, valid, version in zip(wkb, col["adm1_pcode"], col["adm1_name"], col["adm0_pcode"],
                                                   col["valid_from"], col["version"]):
        if iso in un and iso in names_en:
            cod.setdefault(iso, []).append((from_wkb(g), pcode, name, str(valid)[:10], int(version)))
    transform = Affine(GRID["res"], 0, GRID["west"], 0, -GRID["res"], GRID["north"])
    shape_hw = (GRID["height"], GRID["width"])
    country_no = {iso: n for n, iso in enumerate(iso_list, start=1)}
    country = features.rasterize(((mapping(un[i]), country_no[i]) for i in iso_list), out_shape=shape_hw,
                                 transform=transform, fill=0, dtype="uint16")
    units, shapes = [], []
    for iso in iso_list:
        rows = []
        for g, pcode, name, valid, version in sorted(cod.get(iso, []), key=lambda r: r[1]):
            g = g.buffer(0).intersection(un[iso])
            if not g.is_empty and g.area > 1e-9:
                rows.append((g, pcode, name, f"COD-AB {pcode} (valid from {valid}, v{version})"))
        if not rows:  # no COD-AB admin 1: the country is one unit
            rows = [(un[iso], f"{iso}-ADM0", names_en[iso], "UN Geospatial BNDA_simplified country polygon")]
        for g, pcode, name, boundary in rows:
            units.append({"idx": len(units) + 1, "iso3": iso, "code": pcode, "name": name, "boundary": boundary,
                          "license": LICENCE if pcode != f"{iso}-ADM0" else "UN Geospatial"})
            shapes.append(g)
        cov = sum(g.area for g, *_ in rows) / un[iso].area
        print(iso, len(rows), f"{cov:.1%} of the UN polygon", flush=True)
    if len(units) >= 65535:
        sys.exit("too many units for uint16")
    zones = features.rasterize(((mapping(g), u["idx"]) for g, u in zip(shapes, units)), out_shape=shape_hw,
                               transform=transform, fill=0, dtype="uint16")
    unit_country = np.zeros(len(units) + 1, dtype="uint16")
    for u in units:
        unit_country[u["idx"]] = country_no[u["iso3"]]
    zones[(zones > 0) & (unit_country[zones] != country)] = 0  # a cell belongs to the UN country it lies in
    zones = grow(zones, country, unit_country)
    counts = np.bincount(zones.ravel(), minlength=len(units) + 1)
    inv = ~transform
    for g, u in zip(shapes, units):  # units too small to hold a cell centre
        if counts[u["idx"]] == 0:
            p = g.representative_point()
            col, row = (int(v) for v in inv * (p.x, p.y))
            if 0 <= row < shape_hw[0] and 0 <= col < shape_hw[1] and zones[row, col] == 0:
                zones[row, col] = u["idx"]
    counts = np.bincount(zones.ravel(), minlength=len(units) + 1)
    for u in units:
        u["cells"] = int(counts[u["idx"]])
    out = Path(OUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "mask.npz", zones=zones)
    (out / "units.json").write_text(json.dumps({
        "built": date.today().isoformat(), "grid": GRID, "boundaries": LICENCE,
        "method": "OCHA COD-AB admin 1 clipped to UN BNDA_simplified country polygons; cell-centre assignment on "
                  "the CHIRPS v3 0.05 degree grid; slivers to the nearest unit of the same country",
        "units": units}, ensure_ascii=False, indent=1), encoding="utf-8")
    empty = [f"{u['iso3']} {u['name']}" for u in units if u["cells"] == 0]
    print(f"{len(units)} units, {int((zones > 0).sum())} cells; units without a cell: {empty}")


if __name__ == "__main__":
    main()
