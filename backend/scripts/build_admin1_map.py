"""Build the admin-1 map of the Cadre Harmonisé countries (backend/app/registry/data/admin1/admin1_ch.json), drawn
over the country map of frontend/lib/geo/africa.json for the M1 subnational view.

Run once, locally, whenever the admin-1 boundary set changes (needs shapely >= 2.1 and pyogrio, which the API
image does not need):

    python scripts/build_admin1_map.py path/to/un_boundaries path/to/global_admin1.gdb.zip [--others]

`--others` draws the other member States instead (admin1_others.json), for the vegetation, water and population maps.

Inputs (as for scripts/build_chirps_admin1.py)
- OCHA COD-AB global admin 1 (HDX cod-ab-global, global_admin1.gdb.zip; CC BY-IGO). Units carry the global
  P-code (`NGA.008`), name and the date the country's boundaries are valid from.
- UN Geospatial BNDA_simplified country polygons (`countries.geojson` from the `un-africa-boundaries` fetch).

Method
- Every admin-1 polygon is clipped to its country's UN polygon, so no unit crosses a UN border, Western Sahara
  (ESH) and the undetermined areas belong to no unit, and the country outline stays the UN one. Country borders
  are never drawn from this file: the page draws the UN lines of africa.json on top.
- The clipped units of a country are simplified together (shapely coverage_simplify, 0.02 degree, the tolerance
  of the country fills in build_africa_map.py), so neighbouring units keep one shared edge with no gap or overlap.
- Paths use the projection of africa.json exactly (scripts/build_africa_map.project: equirectangular, 10 px per
  degree, origin 26W 38.5N, rounded to 0.1 px), so they overlay the country map without any transform.
- cx, cy: a point inside the unit's largest part (its centroid when inside, else a representative point), for a
  label or a pointer target.
Output (committed; small): per ISO3 the COD-AB version and date of validity and its units {pcode, name, alt_names
(COD-AB's names in its other languages, when given), d, cx, cy}.
"""
import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pyogrio
import shapely
from shapely import from_wkb
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.analytics.subnational import CH_COUNTRIES  # noqa: E402
from app.registry.countries import COUNTRIES  # noqa: E402
from build_africa_map import DISCLAIMER, FILL_TOLERANCE_DEG, LON0, LAT1, PX_PER_DEG, d_of, polys_of, project  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "registry" / "data" / "admin1" / "admin1_ch.json"
SOURCE = "OCHA COD-AB global admin 1 (HDX dataset cod-ab-global, global_admin1.gdb.zip), edge-matched by OCHA ISS"
LICENCE = "CC BY-IGO (COD-AB, OCHA)"
MIN_PART_DEG2 = 0.0004  # parts under about 2 x 2 km after clipping (slivers along the UN border) are not drawn


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("un_dir", type=Path)
    ap.add_argument("cod_ab", type=Path, help="global_admin1.gdb.zip from HDX cod-ab-global")
    ap.add_argument("--others", action="store_true", help="the member States outside the Cadre Harmonise set")
    a = ap.parse_args()
    wanted = sorted({c[0] for c in COUNTRIES} - set(CH_COUNTRIES)) if a.others else CH_COUNTRIES
    target = OUT.with_name("admin1_others.json") if a.others else OUT
    un = {f["properties"]["iso3"]: shape(f["geometry"])
          for f in json.loads((a.un_dir / "countries.geojson").read_text(encoding="utf-8"))["features"]}
    missing = [i for i in wanted if i not in un]
    if missing:
        sys.exit(f"UN polygons missing for {missing}")
    meta, _, wkb, fields = pyogrio.raw.read(a.cod_ab, layer="global_admin1", encoding="utf-8",
                                            columns=["adm1_pcode", "adm1_name", "adm1_name1", "adm1_name2",
                                                     "adm1_name3", "adm0_pcode", "valid_from", "version"])
    col = dict(zip(meta["fields"], fields))  # pyogrio returns the layer's field order, not the requested one
    cod: dict[str, list] = {}
    for g, pcode, name, n1, n2, n3, iso, valid, version in zip(
            wkb, col["adm1_pcode"], col["adm1_name"], col["adm1_name1"], col["adm1_name2"], col["adm1_name3"],
            col["adm0_pcode"], col["valid_from"], col["version"]):
        if iso in wanted:
            alt = sorted({str(n) for n in (n1, n2, n3) if n and str(n) != str(name)})  # COD-AB's other languages
            cod.setdefault(iso, []).append((from_wkb(g), str(pcode), str(name), str(valid)[:10], int(version), alt))
    countries = {}
    for iso in wanted:
        rows = sorted(cod.get(iso, []), key=lambda r: r[1])
        if not rows:
            print(iso, "no COD-AB admin 1: not drawn", flush=True)
            continue
        clipped = [(g.buffer(0).intersection(un[iso]), pcode, name, alt) for g, pcode, name, _, _, alt in rows]
        clipped = [r for r in clipped if not r[0].is_empty and r[0].area > 1e-9]
        # keep the polygonal parts only (a clip can leave line or point slivers along the border)
        geoms = [shapely.multipolygons(polys_of(g)) for g, *_ in clipped]
        simple = shapely.coverage_simplify(geoms, FILL_TOLERANCE_DEG)
        units = []
        for g, (orig, pcode, name, alt) in zip(simple, clipped):
            parts = [p for p in polys_of(g) if not p.is_empty and p.area >= MIN_PART_DEG2] or \
                [max(polys_of(g) or polys_of(orig), key=lambda p: p.area)]
            biggest = max(polys_of(orig), key=lambda p: p.area)
            anchor = biggest.centroid if biggest.contains(biggest.centroid) else biggest.representative_point()
            cx, cy = project(anchor.x, anchor.y)
            units.append({"pcode": pcode, "name": name, **({"alt_names": alt} if alt else {}), "d": d_of(parts),
                          "cx": cx, "cy": cy})
        valid = sorted({r[3] for r in rows})
        versions = sorted({r[4] for r in rows})
        countries[iso] = {"boundary_version": f"COD-AB {iso} v{versions[-1]}, valid from {valid[-1]}"
                          if valid[-1] != "NaT" else f"COD-AB {iso} v{versions[-1]} (no validity date given)",
                          "units": units}
        cov = sum(g.area for g, *_ in clipped) / un[iso].area
        print(iso, len(units), f"units, {cov:.1%} of the UN polygon", flush=True)
    out = {
        "source": SOURCE,
        "licence": LICENCE,
        "boundary_version": "COD-AB global admin 1 as cached on the build date; per-country versions below",
        "projection": f"equirectangular, {PX_PER_DEG:g} px per degree, origin {LON0}E {LAT1}N",
        "clipped_to": "UN BNDA_simplified",
        "simplified": f"coverage_simplify, {FILL_TOLERANCE_DEG} degree",
        "disclaimer": DISCLAIMER,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "countries": countries,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {target} ({target.stat().st_size / 1024:.0f} KB): {len(countries)} countries, "
          f"{sum(len(c['units']) for c in countries.values())} units")


if __name__ == "__main__":
    main()
