"""Build the static Africa map used by the frontend (frontend/lib/geo/africa.json) from UN Geospatial boundaries.

Inputs are the outputs of the `un-africa-boundaries` fetch scripts (UN Geospatial BNDA_simplified polygons from
Google Earth Engine, BNDL_simplified lines from the public UN ArcGIS service), validated with its
validate_boundaries.py. Put the three files in one folder, then run (needs shapely >= 2):

    python scripts/build_africa_map.py path/to/un_boundaries

    countries.geojson       one MultiPolygon per ISO3: the 54 member States and Western Sahara (ESH)
    undetermined.geojson    areas attributed to no country (Halaib Triangle, Bir Tawil, Ilemi area)
    boundary_lines.geojson  border segments typed international / undetermined / special

The output holds pre-projected SVG path strings (equirectangular, 10 px per degree), so pages render the map as
plain SVG on the server with no mapping library and no runtime download.

UN map practice, kept as the UN data has it (never redrawn here):
- Borders are drawn from BNDL lines with their own type, not from polygon edges, so a shared segment keeps its
  status (Sudan - South Sudan, Ethiopia - Somalia and the undetermined areas are "undetermined"). On 2026-12-14
  BNDL typed every African segment international or undetermined, Western Sahara's included; the one "special"
  segment in the frame (Israel - Syria) is outside Africa and dropped. A segment shorter than 0.1 px after
  rounding (the 160 m Namibia - Zimbabwe quadripoint stub) cannot be drawn.
  Lines are only projected and rounded to 0.1 px; no vertex is removed except exact repeats after rounding.
- Country polygons are used as fills and pointer targets only (drawn without an outline). They are lightened with
  a 0.02 degree tolerance (0.2 px), which the border line drawn on top covers.
- Western Sahara is its own unit, never part of Morocco; undetermined areas are separate units attributed to no
  country. Dependent territories (Mayotte, Reunion, Saint Helena, ...) are not drawn, as before.
- The coastline is the outline of all drawn units together, so it never draws a line inside the continent.
- Remote sub-Antarctic islands south of 40°S (South Africa's Prince Edward Islands) fall outside the frame.
Licence: UN Geospatial, non-commercial use with credit to the United Nations, for depiction in line with UN policy.
"""
import json
import sys
from pathlib import Path

from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.registry.countries import ISO3  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "geo" / "africa.json"
PX_PER_DEG = 10.0
LON0, LAT1 = -26.0, 38.5  # top-left corner of the frame
FILL_TOLERANCE_DEG = 0.02  # fills only; lines keep every UN vertex
MIN_RING_AREA_DEG2 = 0.02  # drop sub-pixel islets of mainland States (island States keep every ring)
ISLAND_STATES = {"CPV", "COM", "MUS", "SYC", "STP", "MDG"}
OTHER = {"ESH": "Western Sahara"}
LINE_TYPES = ("international", "undetermined", "special")
DISCLAIMER = ("The boundaries and names shown and the designations used on this map do not imply official "
              "endorsement or acceptance by the United Nations.")


def project(lon: float, lat: float) -> tuple[float, float]:
    return round((lon - LON0) * PX_PER_DEG, 1), round((LAT1 - lat) * PX_PER_DEG, 1)


def path_of(coords, close: bool) -> str:
    pts = []
    for lon, lat, *_ in coords:
        p = project(lon, lat)
        if not pts or p != pts[-1]:
            pts.append(p)
    if close and len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < (3 if close else 2):
        return ""
    return "M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + ("Z" if close else "")


def polys_of(geom) -> list[Polygon]:
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for part in getattr(geom, "geoms", []) for g in polys_of(part)]


def fill_parts(geom, island: bool) -> list[Polygon]:
    """The polygons drawn for one unit: inside the frame, lightened, sub-pixel islets of mainland States dropped."""
    out = []
    for p in polys_of(geom):
        if p.bounds[3] < -40:
            continue
        if not island and p.area < MIN_RING_AREA_DEG2:
            continue
        s = p.simplify(FILL_TOLERANCE_DEG if p.area > 1 else FILL_TOLERANCE_DEG / 3, preserve_topology=True)
        out.extend(q for q in polys_of(s) if not q.is_empty)
    return out


def d_of(parts: list[Polygon]) -> str:
    return "".join(path_of(r.coords, True) for p in parts for r in (p.exterior, *p.interiors))


def main(src: str) -> None:
    root = Path(src)
    countries = json.loads((root / "countries.geojson").read_text(encoding="utf-8"))["features"]
    undetermined = json.loads((root / "undetermined.geojson").read_text(encoding="utf-8"))["features"]
    lines = json.loads((root / "boundary_lines.geojson").read_text(encoding="utf-8"))

    units = {f["properties"]["iso3"]: shape(f["geometry"]) for f in countries}
    missing = sorted((ISO3 | set(OTHER)) - set(units))
    if missing:
        raise SystemExit(f"Boundaries missing for: {missing}")
    if not undetermined:
        raise SystemExit("No undetermined areas: re-run the fetch and validation scripts")

    drawn: list[Polygon] = []
    out_countries, others = {}, []
    for iso in sorted(units):
        if iso not in ISO3 and iso not in OTHER:
            continue
        parts = fill_parts(units[iso], iso in ISLAND_STATES)
        drawn += parts
        if iso in OTHER:
            others.append({"id": iso, "name": OTHER[iso], "d": d_of(parts)})
            continue
        biggest = max(polys_of(units[iso]), key=lambda p: p.area if p.bounds[3] >= -40 else 0)
        anchor = biggest.centroid if biggest.contains(biggest.centroid) else biggest.representative_point()
        cx, cy = project(anchor.x, anchor.y)
        out_countries[iso] = {"d": d_of(parts), "cx": cx, "cy": cy, "small": biggest.area < 1.5}

    undet = []
    for f in undetermined:
        parts = fill_parts(shape(f["geometry"]), True)
        drawn += parts
        name = f["properties"]["name"]
        undet.append({"id": name.lower().replace(" ", "-"), "name": name, "d": d_of(parts)})

    # Coastline: the outline of everything drawn, with hairline gaps between neighbours closed first
    land = unary_union(drawn).buffer(0.002, join_style="mitre").buffer(-0.002, join_style="mitre")
    coast = d_of(polys_of(land))

    # BNDL is queried by bounding box, which also returns borders in the Middle East and Iberia; keep the segments
    # with at least one African side (Egypt - Israel and Egypt - Gaza close Egypt's outline)
    african = ISO3 | set(OTHER)
    by_type: dict[str, list[str]] = {t: [] for t in LINE_TYPES}
    for f in lines["features"]:
        if not african & set((f["properties"].get("iso3cd") or "").split("_")):
            continue
        t = f["properties"]["boundary_type"]
        if t not in by_type:
            raise SystemExit(f"Unknown boundary type {t!r}")
        g = f["geometry"]
        segs = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        by_type[t] += [p for p in (path_of(s, False) for s in segs) if p]
    counts = {t: len(v) for t, v in by_type.items()}
    if not (counts["international"] and counts["undetermined"]):
        raise SystemExit(f"International or undetermined lines missing: {counts}")

    width, height = round((64.5 - LON0) * PX_PER_DEG), round((LAT1 + 35.5) * PX_PER_DEG)
    out = {
        "source": "UN Geospatial: BNDA_simplified (current) country areas, BNDL_simplified typed boundary lines",
        "licence": "UN Geospatial: non-commercial use with credit to the United Nations, depiction in line with UN policy",
        "disclaimer": DISCLAIMER,
        "projection": f"equirectangular, {PX_PER_DEG:g} px per degree, origin {LON0}E {LAT1}N",
        "viewBox": f"0 0 {width} {height}",
        "countries": out_countries,
        "others": others,
        "undetermined": undet,
        "coast": coast,
        "lines": {t: "".join(v) for t, v in by_type.items()},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB): {len(out_countries)} States, "
          f"{len(others)} other unit, {len(undet)} undetermined areas, line segments {counts}")


if __name__ == "__main__":
    main(sys.argv[1])
