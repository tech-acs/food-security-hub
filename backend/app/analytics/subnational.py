"""M1 subnational (admin-1) view of Cadre Harmonisé / IPC analyses. Pure functions: inputs in, result out.

The CH file publishes analysed areas (admin 1, 2 or 3, plus camps and other special areas) with their own names
and P-codes, and no boundaries. The Hub holds one admin-1 boundary set per country (OCHA COD-AB, clipped to the UN
country polygons; scripts/build_admin1_map.py), so an analysis can be drawn at admin 1 only: each CH area is
assigned to a COD-AB admin-1 unit through a crosswalk of verified identifiers, and the people by phase of the
areas assigned to a unit are added up. That sum is computed by the Hub from the areas' figures; it is not an
official admin-1 classification (CH classifies areas, not regions), and the highest area phase in a unit is
context only.

Crosswalk rule (CH admin 1 -> COD-AB admin 1), per country, never by similarity:
1. a unit whose boundaries changed after the CH areas were defined is not matched (BOUNDARY_CHANGES);
2. an explicit override, each with its reason, for a name variant verified by inspection (NAME_OVERRIDES);
3. the P-code candidate: CH codes are country 2 letters + 2-digit admin 1 (+ 2-digit admin 2...), so `NG08..`
   gives `NGA.008`; it is kept only if the normalized names agree;
4. where the two numberings differ (Ghana, Sierra Leone, Mauritania's older codes, Mali's Bamako, CAR), the exact
   normalized name, if it designates exactly one COD-AB unit of the country;
   (a COD-AB unit's names are its name and COD-AB's own names for it in other languages: Tombouctou, Adamawa)
5. otherwise unmatched, with the reason. Unmatched areas are counted, never placed.

Countries whose admin-1 units were redrawn after the CH areas were defined (Mali 2023, Burkina Faso 2025):
the CH still names the former regions, but its areas are the former cercles and provinces. Each such area is
placed in the new region that wholly contains it, from a table built offline from the boundary sets
(registry/data/admin1/reform_crosswalk.json, scripts/build_reform_crosswalk.py), before the admin-1 crosswalk.
An area the reform split between regions is not placed (never apportioned), and the regions it touches are
marked incomplete. Whole-region rows (level adm1) are never placed this way: a former region is not a new one.
Names are normalized by casefolding, removing accents, the words state, region, province, prefecture and
district, and every character that is not a letter or a digit (hyphens, apostrophes, spaces).

Special population groups (internally displaced people, refugees, returnees, camps and sites) are analysed by the
CH beside the areas that host them, so adding them to an admin-1 total would count people twice and draw a
population group as a territory. They are detected from the area's name and code (SPECIAL_PATTERN, plus the
explicit SPECIAL_NAMES), kept out of every admin-1 sum and polygon, and returned apart with their own figures.
They are CH figures only: never combined with IOM DTM displacement counts.
"""
import re
import unicodedata
from statistics import median

SHARE_DECIMALS = 4
METHOD_VERSION = "m1-subnational/1.1.0"
# Countries with CH / IPC areas in the FSNWG file (the admin-1 map is built for these).
CH_COUNTRIES = ("BEN", "BFA", "CAF", "CIV", "CMR", "CPV", "GHA", "GIN", "GMB", "GNB", "LBR", "MLI", "MRT", "NER",
                "NGA", "SEN", "SLE", "TCD", "TGO")
PARTIAL_ADMIN1_SHARE = 0.5  # an admin 1 whose analysed population is under half its usual (median) one is partial
PHASE_KEYS = ("1", "2", "3", "4", "5")

_WORDS = re.compile(r"\b(state|region|province|prefecture|district)\b")


def norm(name: str | None) -> str:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]", "", _WORDS.sub(" ", s))


# (ISO3, normalized CH admin-1 name) -> (COD-AB P-code, reason). Verified by inspection of both sets on
# 2026-12-17: same unit, same P-code number where the numbering agrees, a different spelling or name.
NAME_OVERRIDES: dict[tuple[str, str], tuple[str, str]] = {
    ("MRT", "guidimakha"): ("MRT.010", "spelling: CH 'Guidimakha', COD-AB 'Guidimagha' (CH code MR10 = MRT.010)"),
    ("MRT", "hodhechchargi"): ("MRT.001", "spelling: CH 'Hodh Ech Chargi', COD-AB 'Hodh Chargui' (CH code MR01 = "
                                          "MRT.001)"),
    ("SLE", "western"): ("SLE.005", "name: CH 'Western' (areas Western Area Rural and Urban), COD-AB 'Western Area'"),
    ("GMB", "banjul"): ("GMB.001", "name: CH names the LGA, COD-AB 'Banjul City Council' (same unit, GM01 = GMB.001)"),
    ("GMB", "basse"): ("GMB.002", "name: CH names the LGA by its seat, COD-AB 'Upper River' (same unit, GM02 = "
                                  "GMB.002)"),
    ("GMB", "brikama"): ("GMB.003", "name: CH names the LGA by its seat, COD-AB 'West Coast' (same unit, GM03 = "
                                    "GMB.003)"),
    ("GMB", "janjanbureh"): ("GMB.004", "name: CH names the LGA by its seat, COD-AB 'Central River South' (same "
                                        "unit, GM04 = GMB.004)"),
    ("GMB", "kanifing"): ("GMB.005", "name: CH names the LGA, COD-AB 'Kanifing Municipal Council' (same unit, GM05 = "
                                     "GMB.005)"),
    ("GMB", "kerewan"): ("GMB.006", "name: CH names the LGA by its seat, COD-AB 'North Bank' (same unit, GM06 = "
                                    "GMB.006)"),
    ("GMB", "kuntaur"): ("GMB.007", "name: CH names the LGA by its seat, COD-AB 'Central River North' (same unit, "
                                    "GM07 = GMB.007)"),
    ("GMB", "mansakonko"): ("GMB.008", "name: CH names the LGA by its seat, COD-AB 'Lower River' (same unit, GM08 = "
                                       "GMB.008)"),
}

# Admin-1 units whose extent differs between the CH areas and the COD-AB set held, so a CH total cannot be drawn
# on them. `cod`: COD-AB P-codes not to match ("*": the whole country); `when_listed`: if given, the block
# applies only to analyses that list one of these CH admin-1 names (they used the previous set).
BOUNDARY_CHANGES: dict[str, dict] = {
    "BFA": {"cod": "*", "reason": "COD-AB holds the 17 regions of the 2025 reform; the CH areas use the 13 former "
                                  "regions and their provinces"},
    "MLI": {"cod": {"MLI.001", "MLI.002", "MLI.003", "MLI.004", "MLI.005", "MLI.006", "MLI.007"},
            "reason": "COD-AB holds the 2025 regions; the CH areas use the former Kayes, Koulikoro, Sikasso, Segou, "
                      "Mopti, Tombouctou and Gao, from which Nioro, Kita, Dioila, Nara, Bougouni, Koutiala, San, "
                      "Douentza, Bandiagara, Taoudenni and Menaka were split"},
    "CAF": {"cod": {"CAF.003", "CAF.007", "CAF.008"},
            "reason": "COD-AB holds the 2024 prefectures; the CH areas use Mambere-Kadei, Ouham Pende and Ouham "
                      "before Mambere, Lim-Pende and Ouham-Fafa were split from them"},
    "GHA": {"cod": {"GHA.014", "GHA.016", "GHA.007"}, "when_listed": {"brongahafo"},
            "reason": "an analysis that still lists Brong Ahafo uses the regions before 2019, when Northern, Volta "
                      "and Western lost Savannah, North East, Oti and Western North"},
}

# Special population groups. Detected on the accent-folded, casefolded name and code of an area.
SPECIAL_PATTERN = re.compile(
    r"(?<![a-z])(idps?|pdi|deplace[es]*|refug\w*|returnees?|retourne[es]*|rapatrie[es]*|camps?|sites?|"
    r"host communit\w*|communautes? hotes?)(?![a-z])")
# Areas named for a camp without a group word, verified by inspection: (ISO3, normalized area name) -> reason.
SPECIAL_NAMES: dict[tuple[str, str], str] = {
    ("NER", "sayamforage"): "Sayam Forage refugee camp (Diffa)",
}


def _fold(s) -> str:
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().casefold().replace("_", " ")


def special_group(iso3: str, area: dict) -> str | None:
    """The kind of special population group an area is (idp, refugee, returnee, camp), or None for a place."""
    explicit = SPECIAL_NAMES.get((iso3, norm(area.get("area"))))
    text = f"{_fold(area.get('area'))} {_fold(area.get('pcode'))}"
    m = SPECIAL_PATTERN.search(text)
    if not m and not explicit:
        return None
    w = m.group(1) if m else "camp"
    if w.startswith(("idp", "pdi", "deplace")):
        return "idp"
    if w.startswith("refug"):
        return "refugee"
    if w.startswith(("return", "retourne", "rapatrie")):
        return "returnee"
    if w.startswith(("host", "communaute")):
        return "host_community"
    return "camp_or_site"


def _ch_codes(pcode: str | None) -> int | None:
    m = re.match(r"^[A-Z]{2}(\d{2})", str(pcode or "").upper())
    return int(m.group(1)) if m else None


def _names(v) -> set[str]:
    """The normalized names of a COD-AB unit: its name and COD-AB's own names in its other languages."""
    return {norm(n) for n in ([v] if isinstance(v, str) else v or []) if n}


def crosswalk(iso3: str, ch_adm1: str | None, ch_pcodes, cod_units: dict[str, str | list[str]],
              listed: set[str] | None = None) -> dict:
    """Match one CH admin-1 name to a COD-AB unit. `ch_pcodes`: the P-codes of its areas; `cod_units`: COD-AB
    P-code -> name, or [name, other-language names...], for the country; `listed`: the normalized CH admin-1
    names of the analysis (boundary rule)."""
    out = {"ch_adm1": ch_adm1, "ch_pcode": None, "cod_pcode": None, "method": None, "reason": None}
    if not ch_adm1:
        return out | {"reason": "no_admin1_name"}
    nums = sorted({n for n in (_ch_codes(p) for p in ch_pcodes or ()) if n is not None})
    cc = next((str(p)[:2].upper() for p in ch_pcodes or () if _ch_codes(p) is not None), None)
    out["ch_pcode"] = ",".join(f"{cc}{n:02d}" for n in nums) or None
    key = norm(ch_adm1)
    cand = None
    if (iso3, key) in NAME_OVERRIDES:
        pc, why = NAME_OVERRIDES[(iso3, key)]
        cand = {"cod_pcode": pc, "method": "override", "override_reason": why}
    else:
        by_code = [f"{iso3}.{n:03d}" for n in nums if key in _names(cod_units.get(f"{iso3}.{n:03d}"))]
        if by_code:
            cand = {"cod_pcode": by_code[0], "method": "pcode_and_name"}
        else:
            named = [p for p, n in cod_units.items() if key in _names(n)]
            if len(named) == 1:
                cand = {"cod_pcode": named[0], "method": "name"}
            elif len(named) > 1:
                return out | {"reason": "ambiguous_name"}
    if cand is None:
        had = any(f"{iso3}.{n:03d}" in cod_units for n in nums)
        return out | {"reason": "pcode_name_mismatch" if had else "no_boundary_unit"}
    rule = BOUNDARY_CHANGES.get(iso3)
    if rule and (rule["cod"] == "*" or cand["cod_pcode"] in rule["cod"]) and (
            "when_listed" not in rule or (listed is not None and listed & rule["when_listed"])):
        return out | {"reason": "boundary_changed", "detail": rule["reason"]}
    return out | cand


def _phases(area: dict) -> list[float | None]:
    ph = list(area.get("phases") or [])
    return (ph + [None] * 5)[:5]


def _people(vals: dict[str, float], pop: float | None) -> dict:
    people = {k: vals.get(k, 0.0) for k in PHASE_KEYS}
    people["3+"] = people["3"] + people["4"] + people["5"]
    people["4+"] = people["4"] + people["5"]
    share = {k: round(100 * v / pop, SHARE_DECIMALS) if pop else None for k, v in people.items()}
    return {"phases": people, "phase_share_pct": share, "share_phase3plus_pct": share["3+"]}


def assign(iso3: str, areas: list[dict], cod_units: dict[str, str]) -> dict[str, dict]:
    """Normalized CH admin-1 name -> crosswalk result, for the areas of one analysis."""
    listed = {norm(a.get("adm1")) for a in areas if a.get("adm1")}
    pcodes: dict[str, set] = {}
    names: dict[str, str] = {}
    for a in areas:
        k = norm(a.get("adm1"))
        names.setdefault(k, a.get("adm1"))
        if a.get("pcode"):
            pcodes.setdefault(k, set()).add(a["pcode"])
    return {k: crosswalk(iso3, names[k], pcodes.get(k, set()), cod_units, listed) for k in names}


def reform_place(a: dict, reform: dict | None, listed_areas: set[str]) -> dict | None:
    """The placement of one CH area of a country whose admin-1 units were redrawn (`reform`: its entry of
    reform_crosswalk.json): the new region of the former cercle or province, or unplaced when the reform split
    it. None when the table does not cover the area (the admin-1 crosswalk then applies). `listed_areas`: the
    normalized area names of the analysis (conditional entries)."""
    if not reform or a.get("level") == "adm1":
        return None
    k = norm(a.get("area"))
    if k in reform["subareas"]:
        return {"cod_pcode": reform["subareas"][k]["cod_pcode"], "method": "reform_subarea"}
    if k in reform["areas"]:
        return {"cod_pcode": reform["areas"][k]["cod_pcode"], "method": f"reform_{reform['areas'][k]['method']}"}
    cond = reform["conditional"].get(k)
    if cond and cond["when_listed"] in listed_areas:
        return {"cod_pcode": cond["cod_pcode"], "method": "reform_conditional"}
    if k in reform["split"]:
        return {"cod_pcode": None, "reason": "split_by_reform",
                "touches": [r["cod_pcode"] for r in reform["split"][k]["regions"]]}
    return None


def _unit_of(iso3: str, a: dict, cw: dict, cod_units: dict[str, str], listed: set[str]) -> dict:
    """The crosswalk result for one area: its admin 1's; or, when that is unmatched, the area itself if it is a
    first subdivision of the admin 1 (level adm1_5) that is an admin-1 unit of the COD-AB set (Nouakchott's
    three wilayas, analysed under one CH 'Nouakchott'), by the same rule."""
    m = cw.get(norm(a.get("adm1"))) or {}
    if m.get("cod_pcode") or a.get("level") != "adm1_5" or m.get("reason") == "boundary_changed":
        return m
    own = crosswalk(iso3, a.get("area"), {a["pcode"]} if a.get("pcode") else set(), cod_units, listed)
    return own | {"method": f"area_{own['method']}"} if own.get("cod_pcode") else m


def aggregate(iso3: str, areas: list[dict], cod_units: dict[str, str],
              usual_population: dict[str, float] | None = None, reform: dict | None = None) -> dict:
    """Admin-1 sums of one analysis: people by phase and population over the geographic areas assigned to each
    COD-AB unit, the areas not assigned, and the special population groups (kept apart). `reform`: the
    country's entry of reform_crosswalk.json, when its admin-1 units were redrawn."""
    cw = assign(iso3, areas, cod_units)
    listed = {norm(a.get("adm1")) for a in areas if a.get("adm1")}
    listed_areas = {norm(a.get("area")) for a in areas if a.get("area")}
    units: dict[str, dict] = {}
    special, unmatched, unmatched_pop, blocked = [], 0, 0.0, set()
    split, touched = [], {}
    for a in areas:
        kind = special_group(iso3, a)
        ph = _phases(a)
        if kind:
            pop = a.get("population")
            vals = {k: float(v or 0) for k, v in zip(PHASE_KEYS, ph)}
            special.append({"name": a.get("area"), "adm1": a.get("adm1"), "pcode": a.get("pcode"), "group": kind,
                            "level": a.get("level"), "population": pop, "phase_class": a.get("phase_class"),
                            **(_people(vals, pop) if pop else {"phases": None, "phase_share_pct": None,
                                                                "share_phase3plus_pct": None})})
            continue
        m = reform_place(a, reform, listed_areas) or _unit_of(iso3, a, cw, cod_units, listed)
        pc = m.get("cod_pcode")
        if not pc:
            unmatched += 1
            unmatched_pop += a.get("population") or 0
            if m.get("reason") == "boundary_changed":
                blocked.add(a.get("adm1"))
            if m.get("reason") == "split_by_reform":
                split.append({"name": a.get("area"), "population": a.get("population")})
                for t in m["touches"]:
                    touched.setdefault(t, []).append(a.get("area"))
            continue
        u = units.setdefault(pc, {"population": 0.0, "_vals": {k: 0.0 for k in PHASE_KEYS}, "areas": 0,
                                  "areas_without_population": 0, "_classes": [], "_levels": set(),
                                  "phases_complete": True})
        u["_levels"].add("whole" if a.get("level") == "adm1" else "part")
        if a.get("phase_class") is not None:
            u["_classes"].append(int(a["phase_class"]))
        if a.get("population") is None:
            u["areas_without_population"] += 1
            continue
        u["areas"] += 1
        u["population"] += a["population"]
        if any(v is None for v in ph):
            u["phases_complete"] = False
        for k, v in zip(PHASE_KEYS, ph):
            u["_vals"][k] += v or 0
    out = {}
    for pc, u in sorted(units.items()):
        pop = u["population"] or None
        usual = (usual_population or {}).get(pc)
        whole = "whole" in u["_levels"]
        out[pc] = {"population": u["population"], **_people(u["_vals"], pop),
                   "areas": u["areas"], "areas_without_population": u["areas_without_population"],
                   "phases_complete": u["phases_complete"],
                   "highest_area_phase": max(u["_classes"]) if u["_classes"] else None,
                   "whole_admin1_row": whole, "possible_overlap": len(u["_levels"]) > 1,
                   "usual_population": usual,
                   "partial_admin1": (not whole and bool(usual) and u["population"] < PARTIAL_ADMIN1_SHARE * usual),
                   "incomplete_areas": sorted(touched.get(pc, []))}
    return {"units": out, "unmatched_areas": unmatched, "unmatched_population": unmatched_pop,
            "boundary_changed_admin1": sorted(x for x in blocked if x), "split_areas": split,
            "special_groups": special, "crosswalk": cw}


def usual_populations(per_analysis: list[dict[str, dict]]) -> dict[str, float]:
    """The median population analysed per admin-1 unit over a country's analyses that cover it."""
    pops: dict[str, list[float]] = {}
    for units in per_analysis:
        for pc, u in units.items():
            if u["population"]:
                pops.setdefault(pc, []).append(u["population"])
    return {pc: median(v) for pc, v in pops.items()}


def crosswalk_report(iso3: str, analyses_areas: list[list[dict]], cod_units: dict[str, str],
                     reform: dict | None = None) -> dict:
    """Every CH admin-1 name of a country's analyses against the COD-AB set held, without the per-analysis
    boundary rule: what is matched, how, and what is not and why. With `reform`, the areas the reform table
    places or marks split are reported apart (`reform`), and only the admin-1 names left to the admin-1
    crosswalk are listed."""
    pcodes: dict[str, set] = {}
    names: dict[str, set] = {}
    placed: dict[str, str] = {}
    split: dict[str, dict] = {}
    for areas in analyses_areas:
        listed_areas = {norm(a.get("area")) for a in areas if a.get("area")}
        for a in areas:
            if special_group(iso3, a) or not a.get("adm1"):
                continue
            r = reform_place(a, reform, listed_areas)
            if r is not None:
                if r.get("cod_pcode"):
                    placed[a.get("area")] = r["cod_pcode"]
                else:
                    split[norm(a.get("area"))] = reform["split"][norm(a.get("area"))]
                continue
            k = norm(a["adm1"])
            names.setdefault(k, set()).add(a["adm1"])
            if a.get("pcode"):
                pcodes.setdefault(k, set()).add(a["pcode"])
    matched, unmatched, overrides, methods = {}, [], [], {}
    for k in sorted(names):
        label = sorted(names[k])[0]
        r = crosswalk(iso3, label, pcodes.get(k, set()), cod_units)
        if r["cod_pcode"]:
            matched[label] = r["cod_pcode"]
            methods[r["method"]] = methods.get(r["method"], 0) + 1
            if r["method"] == "override":
                overrides.append({"ch_adm1": label, "cod_pcode": r["cod_pcode"], "reason": r["override_reason"]})
        else:
            unmatched.append({"ch_adm1": label, "ch_pcode": r["ch_pcode"], "reason": r["reason"],
                              **({"detail": r["detail"]} if r.get("detail") else {})})
    rule = BOUNDARY_CHANGES.get(iso3)
    rf = None
    if reform:
        reg = reform["regions"]
        rf = {"boundary_version": reform["boundary_version"], "reform": reform["reform"],
              "former_units": reform["former_units"], "placed_areas": len(placed),
              "regions_reached": sorted({reg.get(p, p) for p in placed.values()}),
              "split": [{"name": v["name"], "regions": [r["region"] for r in v["regions"]], "reason": v["reason"]}
                        for _, v in sorted(split.items())],
              "conditional": [{"name": k, **v} for k, v in sorted(reform["conditional"].items())]}
    return {"matched": len(matched), "matched_units": matched, "methods": methods, "unmatched": unmatched,
            "overrides": overrides, "reform": rf,
            "boundary_rule": {"cod": sorted(rule["cod"]) if rule["cod"] != "*" else "*", "reason": rule["reason"],
                              **({"when_listed": sorted(rule["when_listed"])} if "when_listed" in rule else {})}
            if rule else None}
