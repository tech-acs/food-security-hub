"""Build the admin-2 crosswalk for countries whose admin-1 units were redrawn after the CH areas were defined
(backend/app/registry/data/admin1/reform_crosswalk.json), so the M1 admin-1 view can place their CH areas.

Mali (2023 regions, COD-AB MLI v1 valid from 2025-09-04) and Burkina Faso (2025 regions, COD-AB BFA v1 valid
from 2025-08-01): the CH still names the former regions, but its areas are the former cercles (Mali) and
provinces (Burkina Faso). A former unit that lies wholly inside one new region is placed there; one that the
reform split between regions is not placed, and the regions it touches are marked incomplete.

Run once, locally, when either boundary set changes (needs shapely >= 2.1 and pyogrio):

    python scripts/build_reform_crosswalk.py path/to/cod_ab_dir path/to/geoboundaries_dir

Inputs
- OCHA COD-AB per country (HDX cod-ab-mli, cod-ab-bfa: {iso}_admin_boundaries.gdb.zip; CC BY-IGO): the new
  admin-1 units, and the small units the test uses (Mali admin 2, 160 cercles; Burkina Faso admin 3, 351
  communes), each with its admin-1 P-code.
- geoBoundaries gbOpen ADM2 (gb_{ISO}_ADM2.geojson; 2017; Mali from DNCT, DNP and OCHA, Burkina Faso from the
  World Bank; CC BY 4.0): the former cercles and provinces, the units the CH areas use.

Method (robust to the two sets' boundary lines being drawn from different sources)
- Point test: every new small unit is placed in the former unit that contains a point inside it
  (point_on_surface). A former unit is nested in a region when all of its new small units carry that region.
- Area check: the share of the former unit's area in each new region (sinusoidal equal-area approximation). A
  nested unit must also have at least NESTED_MIN_AREA of its area in that region; a former unit that holds no
  new small unit is placed only if at least AREA_ONLY_MIN of its area lies in one region.
- Split: the new small units of a former unit carry more than one region. Never apportioned (no population
  grid); listed with the regions and small units on each side.
- Explicit entries (EXTRA, CONDITIONAL, SUBAREAS), each with its reason, for CH areas that are not former
  units: verified by inspection of the CH areas and both boundary sets.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import pyogrio
import shapely
from shapely import from_wkb
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.analytics.subnational import norm  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "registry" / "data" / "admin1" / "reform_crosswalk.json"
COUNTRIES = {"MLI": 2, "BFA": 3}  # ISO3 -> COD-AB level of the small units used by the point test
NESTED_MIN_AREA = 0.9
AREA_ONLY_MIN = 0.98
FORMER = {
    "MLI": "geoBoundaries gbOpen MLI ADM2 (2017; DNCT, DNP, OCHA Mali; CC BY 4.0): the 50 former cercles",
    "BFA": "geoBoundaries gbOpen BFA ADM2 (2017; World Bank; CC BY 4.0): the 45 former provinces",
}
REFORM = {
    "MLI": "Mali's 2023 regions: Nioro, Kita, Dioila, Nara, Bougouni, Koutiala, San, Douentza and Bandiagara split "
           "from the former Kayes, Koulikoro, Sikasso, Segou and Mopti (Taoudenni and Menaka in 2016)",
    "BFA": "Burkina Faso's 2025 regions: the 13 regions replaced by 17, made of whole provinces",
}
# CH areas that are not former units, placed by name: (ISO3, normalized area) -> (COD-AB P-code, reason).
EXTRA = {
    ("MLI", "taoudenit"): ("MLI.009", "CH lists the Taoudenni region (created 2016) as one area; COD-AB 'Taoudenni'"),
}
# Former units split by the reform whose remaining part is placeable when the analysis lists the part taken
# out as its own area: (ISO3, normalized area) -> (normalized area that must be listed, COD-AB P-code, reason).
CONDITIONAL = {
    ("MLI", "tombouctou"): ("taoudenit", "MLI.006",
                            "the former cercle held the north that became Taoudenni; an analysis that lists "
                            "Taoudenit apart leaves Tombouctou the new cercles Timbuktu and Ber, in Timbuktu"),
}
# Parts of a former unit analysed as their own area: (ISO3, normalized area) -> (normalized former unit, reason).
SUBAREAS = {
    ("BFA", "kadiogourbain"): ("kadiogo", "the urban part of Kadiogo province"),
    ("BFA", "houeturbain"): ("houet", "the urban part of Houet province"),
    ("BFA", "deyagha"): ("yagha", "Yagha province without the town of Sebba, analysed apart in 2023"),
    ("BFA", "villedesebba"): ("yagha", "the town of Sebba, in Yagha province"),
    ("MLI", "koroaccessible"): ("koro", "the accessible part of Koro cercle (2021)"),
    ("MLI", "korolimitedaccess"): ("koro", "the part of Koro cercle with limited access (2021)"),
}


def eq_area(g) -> float:
    return shapely.transform(g, lambda c: [[x * math.cos(math.radians(y)), y] for x, y in c]).area


def build(iso: str, cod_dir: Path, gb_dir: Path) -> dict:
    lvl = COUNTRIES[iso]
    gdb = cod_dir / f"{iso.lower()}_admin_boundaries.gdb.zip"
    meta, _, wkb1, f1 = pyogrio.raw.read(gdb, layer=f"{iso.lower()}_admin1",
                                        columns=["adm1_pcode", "adm1_name", "version", "valid_from"])
    regions = {f1[0][i]: (f1[1][i], shapely.make_valid(from_wkb(wkb1[i]))) for i in range(len(wkb1))}
    version, valid_from = f1[2][0], str(f1[3][0])[:10]
    _, _, wkb, f = pyogrio.raw.read(gdb, layer=f"{iso.lower()}_admin{lvl}",
                                    columns=[f"adm{lvl}_name", "adm1_pcode"])
    small = [(f[0][i], f[1][i], shapely.make_valid(from_wkb(wkb[i]))) for i in range(len(wkb))]
    former = [(ft["properties"]["shapeName"], shapely.make_valid(shape(ft["geometry"])))
              for ft in json.loads((gb_dir / f"gb_{iso}_ADM2.geojson").read_text(encoding="utf-8"))["features"]]
    keys = [norm(n) for n, _ in former]
    if len(set(keys)) != len(keys):
        sys.exit(f"{iso}: former unit names are not unique once normalized")
    inside: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for nm, p1, g in small:
        pt = g.point_on_surface()
        hit = [n for n, fg in former if fg.contains(pt)]
        if len(hit) != 1:
            sys.exit(f"{iso}: small unit {nm} is inside {len(hit)} former units")
        inside[hit[0]][p1].append(nm)
    areas, split = {}, {}
    for nm, fg in former:
        tot = eq_area(fg)
        share = {p: eq_area(rg.intersection(fg)) / tot for p, (_, rg) in regions.items()}
        top = max(share, key=share.get)
        by_region = inside.get(nm, {})
        sides = [{"cod_pcode": p, "region": regions[p][0], "area_share": round(share[p], 4), "small_units": sorted(v)}
                 for p, v in sorted(by_region.items(), key=lambda kv: -share[kv[0]])]
        if len(by_region) == 1:
            p = next(iter(by_region))
            if share[p] < NESTED_MIN_AREA:
                sys.exit(f"{iso}: {nm} nested in {p} by the point test but only {share[p]:.1%} of its area")
            areas[norm(nm)] = {"name": nm, "cod_pcode": p, "method": "nested",
                               "evidence": f"all {len(by_region[p])} new admin-{lvl} units inside it are in "
                                           f"{regions[p][0]}; {share[p]:.1%} of its area"}
        elif not by_region:
            if share[top] < AREA_ONLY_MIN:
                sys.exit(f"{iso}: {nm} holds no new admin-{lvl} unit and only {share[top]:.1%} of it is in one region")
            areas[norm(nm)] = {"name": nm, "cod_pcode": top, "method": "area",
                               "evidence": f"holds no new admin-{lvl} unit's inner point; {share[top]:.1%} of its "
                                           f"area is in {regions[top][0]}"}
        else:
            split[norm(nm)] = {"name": nm, "regions": sides,
                               "reason": "split between new regions by the reform; not apportioned"}
    for (c, k), (pc, why) in EXTRA.items():
        if c == iso:
            areas[k] = {"name": k, "cod_pcode": pc, "method": "name", "evidence": why}
    conditional = {k: {"when_listed": w, "cod_pcode": pc, "reason": why}
                   for (c, k), (w, pc, why) in CONDITIONAL.items() if c == iso}
    for k in conditional:
        if k not in split:
            sys.exit(f"{iso}: conditional entry {k} is not a split unit")
    subareas = {}
    for (c, k), (parent, why) in SUBAREAS.items():
        if c != iso:
            continue
        if parent not in areas:
            sys.exit(f"{iso}: sub-area {k} belongs to {parent}, which is not placed")
        subareas[k] = {"parent": parent, "cod_pcode": areas[parent]["cod_pcode"], "reason": why}
    return {"boundary_version": f"COD-AB {iso} v{version}, valid from {valid_from}", "reform": REFORM[iso],
            "former_units": FORMER[iso], "small_units": f"COD-AB {iso} admin {lvl} ({len(small)} units)",
            "regions": {p: n for p, (n, _) in sorted(regions.items())},
            "areas": dict(sorted(areas.items())), "split": split, "conditional": conditional,
            "subareas": dict(sorted(subareas.items()))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cod_dir", type=Path, help="folder with {iso}_admin_boundaries.gdb.zip from HDX cod-ab-{iso}")
    ap.add_argument("gb_dir", type=Path, help="folder with gb_{ISO}_ADM2.geojson from geoBoundaries gbOpen")
    a = ap.parse_args()
    out = {"generated": datetime.now(UTC).strftime("%Y-%m-%d"), "script": "backend/scripts/build_reform_crosswalk.py",
           "licence": "COD-AB CC BY-IGO (OCHA); geoBoundaries gbOpen CC BY 4.0 (Runfola et al. 2020)",
           "rules": {"nested_min_area": NESTED_MIN_AREA, "area_only_min": AREA_ONLY_MIN},
           "countries": {iso: build(iso, a.cod_dir, a.gb_dir) for iso in COUNTRIES}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for iso, c in out["countries"].items():
        print(f"{iso}: {len(c['areas'])} placed, {len(c['split'])} split ({', '.join(v['name'] for v in c['split'].values())}), "
              f"{len(c['conditional'])} conditional, {len(c['subareas'])} sub-areas")


if __name__ == "__main__":
    main()
