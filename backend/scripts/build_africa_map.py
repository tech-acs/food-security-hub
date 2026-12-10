"""Build the static Africa map used by the frontend (frontend/lib/geo/africa.json).

Source: Natural Earth admin-0 countries, 1:50m (public domain), which keeps the small island States that the
1:110m file drops. Download it once, then run:

    python scripts/build_africa_map.py path/to/ne_50m_admin_0_countries.geojson

The output holds pre-projected SVG path strings (equirectangular, 10 px per degree), so pages render the map
as plain SVG on the server with no mapping library and no runtime download.

Boundary handling (mirrors United Nations map practice; the map carries a disclaimer):
- Somaliland (Natural Earth "SOL") is merged into Somalia.
- Western Sahara is a separate non-member territory without data. Recent Natural Earth releases draw Morocco down
  to the berm and keep only the eastern strip as "W. Sahara"; this script cuts Morocco's polygon at 27°40'N (the
  Morocco - Western Sahara line) and assigns the southern part to Western Sahara, together with the strip.
- Remote sub-Antarctic islands south of 40°S (South Africa's Prince Edward Islands) are omitted.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.registry.countries import ISO3  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "geo" / "africa.json"
PX_PER_DEG = 10.0
LON0, LAT1 = -26.0, 38.5  # top-left corner of the frame
TOLERANCE_DEG = 0.06  # Douglas-Peucker tolerance
MIN_RING_AREA_DEG2 = 0.02  # drop slivers on mainland States (island States keep every ring)
ISLAND_STATES = {"CPV", "COM", "MUS", "SYC", "STP", "MDG"}
MERGE = {"SOL": "SOM"}
OTHER = {"ESH": "Western Sahara", "SAH": "Western Sahara"}
MAR_ESH_LAT = 27 + 40 / 60  # 27°40'N


def clip_ring(ring: list, lat: float, keep_north: bool) -> list:
    """Sutherland-Hodgman clip of one ring against the half-plane north (or south) of a parallel."""
    inside = (lambda p: p[1] >= lat) if keep_north else (lambda p: p[1] <= lat)
    out = []
    for i, cur in enumerate(ring):
        prev = ring[i - 1]
        if inside(cur):
            if not inside(prev):
                out.append(_cross(prev, cur, lat))
            out.append(cur)
        elif inside(prev):
            out.append(_cross(prev, cur, lat))
    return out


def _cross(a, b, lat):
    (x1, y1), (x2, y2) = a[:2], b[:2]
    f = (lat - y1) / (y2 - y1)
    return (x1 + f * (x2 - x1), lat)


def split_morocco(polys: list) -> tuple[list, list]:
    north, south = [], []
    for poly in polys:
        outer = [tuple(pt[:2]) for pt in poly[0]]
        n, s = clip_ring(outer, MAR_ESH_LAT, True), clip_ring(outer, MAR_ESH_LAT, False)
        if len(n) >= 3:
            north.append([n])
        if len(s) >= 3:
            south.append([s])
    return north, south


def code(props: dict) -> str:
    for key in ("ISO_A3", "ISO_A3_EH", "ADM0_A3"):
        v = props.get(key)
        if v and v != "-99":
            return MERGE.get(v, v)
    return ""


def _perp(p, a, b) -> float:
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == dy == 0:
        return math.hypot(x - x1, y - y1)
    return abs(dy * x - dx * y + x2 * y1 - y2 * x1) / math.hypot(dx, dy)


def simplify(pts: list, tol: float) -> list:
    """Iterative Douglas-Peucker."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        best, idx = 0.0, None
        for k in range(i + 1, j):
            d = _perp(pts[k], pts[i], pts[j])
            if d > best:
                best, idx = d, k
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(pts, keep) if k]


def area(ring: list) -> float:
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))


def centroid(ring: list) -> tuple[float, float]:
    a = area(ring)
    if abs(a) < 1e-12:
        xs, ys = zip(*ring)
        return sum(xs) / len(xs), sum(ys) / len(ys)
    cx = sum((x1 + x2) * (x1 * y2 - x2 * y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))
    cy = sum((y1 + y2) * (x1 * y2 - x2 * y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))
    return cx / (6 * a), cy / (6 * a)


def project(lon: float, lat: float) -> tuple[float, float]:
    return round((lon - LON0) * PX_PER_DEG, 1), round((LAT1 - lat) * PX_PER_DEG, 1)


def polygons(geom: dict) -> list:
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def path_for(polys: list, island: bool) -> tuple[str, tuple[float, float], float]:
    parts, best = [], (0.0, (0.0, 0.0))
    for poly in polys:
        for n, ring in enumerate(poly):
            ring = [(lon, lat) for lon, lat, *_ in ring]
            if max(lat for _, lat in ring) < -40:
                continue
            a = abs(area(ring))
            if n == 0 and a > best[0]:
                best = (a, centroid(ring))
            if not island and a < MIN_RING_AREA_DEG2:
                continue
            simple = simplify(ring, TOLERANCE_DEG if a > 1 else TOLERANCE_DEG / 3)
            if len(simple) < 3:
                simple = ring
            pts = [project(x, y) for x, y in simple]
            parts.append("M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z")
    return "".join(parts), project(*best[1]), best[0]


def main(src: str) -> None:
    feats = json.loads(Path(src).read_text(encoding="utf-8"))["features"]
    grouped: dict[str, list] = {}
    for f in feats:
        c = code(f["properties"])
        if c in ISO3 or c in OTHER:
            grouped.setdefault("ESH" if c in OTHER else c, []).extend(polygons(f["geometry"]))
    if "MAR" in grouped:
        grouped["MAR"], south = split_morocco(grouped["MAR"])
        grouped.setdefault("ESH", []).extend(south)
    missing = sorted(ISO3 - set(grouped))
    if missing:
        raise SystemExit(f"Boundaries missing for: {missing}")
    countries, others = {}, []
    for c, polys in sorted(grouped.items()):
        d, (cx, cy), a = path_for(polys, c in ISLAND_STATES)
        if c in OTHER:
            others.append({"id": c, "name": OTHER[c], "d": d})
        else:
            countries[c] = {"d": d, "cx": cx, "cy": cy, "small": a < 1.5}
    width, height = round((64.5 - LON0) * PX_PER_DEG), round((LAT1 + 35.5) * PX_PER_DEG)
    out = {"source": "Natural Earth admin-0 countries 1:50m (public domain), simplified",
           "projection": f"equirectangular, {PX_PER_DEG:g} px per degree, origin {LON0}E {LAT1}N",
           "viewBox": f"0 0 {width} {height}", "countries": countries, "others": others}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, {len(countries)} countries)")


if __name__ == "__main__":
    main(sys.argv[1])
