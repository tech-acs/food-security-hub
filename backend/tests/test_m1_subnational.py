"""M1 subnational view: CH admin 1 -> COD-AB crosswalk, special population groups kept apart, admin-1 sums, the
endpoint over a seeded CH load, and comparability between assessments in the timeline."""
from datetime import date

from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from app.analytics import food_security as F
from app.analytics import subnational as S
from app.pipeline.runner import run_ingestion
from app.services import subnational as sn
from tests.test_cadre_harmonise import NOV25, SEP_DEC_25, area, base_rows, workbook
from tests.test_m6_baseline_climate import fixture

API = "/api/v1"
NGA = {"NGA.007": "Benue", "NGA.008": "Borno", "NGA.036": "Yobe"}


# ------------------------------------------------------------------ crosswalk
def test_crosswalk_needs_the_pcode_candidate_and_the_name_to_agree():
    r = S.crosswalk("NGA", "Borno", {"NG0801", "NG0802"}, NGA)
    assert r["cod_pcode"] == "NGA.008" and r["method"] == "pcode_and_name" and r["ch_pcode"] == "NG08"
    # the P-code points at a unit with another name, and no unit has this name: unmatched, never guessed
    r = S.crosswalk("NGA", "Bornu State", {"NG0801"}, {"NGA.008": "Yobe"})
    assert r["cod_pcode"] is None and r["reason"] == "pcode_name_mismatch"
    assert S.crosswalk("NGA", "Borno", set(), {"NGA.036": "Yobe"})["reason"] == "no_boundary_unit"
    # numberings differ (Ghana): the exact normalized name identifies the unit; "Region" is not part of a name
    r = S.crosswalk("GHA", "Upper East Region", {"GH1201"}, {"GHA.005": "Upper East", "GHA.012": "Northern East"})
    assert r["cod_pcode"] == "GHA.005" and r["method"] == "name"
    # accents, hyphens and COD-AB's own name in another language
    assert S.crosswalk("CMR", "Extreme-Nord", {"CM0401"}, {"CMR.004": "Extrême-Nord"})["cod_pcode"] == "CMR.004"
    assert S.crosswalk("MLI", "Tombouctou", set(), {"MLI.006": ["Timbuktu", "Tombouctou"]})["cod_pcode"] is None
    assert S.crosswalk("MLI", "Tombouctou", set(), {"MLI.006": ["Timbuktu", "Tombouctou"]})["reason"] == \
        "boundary_changed"  # matched, then refused: the 2025 regions split it
    assert S.crosswalk("MLI", "Kidal", {"ML0801"}, {"MLI.008": "Kidal"})["cod_pcode"] == "MLI.008"
    assert S.crosswalk("XXX", "Nord", set(), {"X.1": "Nord", "X.2": "Nord"})["reason"] == "ambiguous_name"


def test_crosswalk_overrides_are_explicit_and_reported():
    cod = {"GMB.002": "Upper River", "GMB.003": "West Coast"}
    r = S.crosswalk("GMB", "Basse", {"GM0201"}, cod)
    assert r["cod_pcode"] == "GMB.002" and r["method"] == "override" and "Upper River" in r["override_reason"]
    rep = S.crosswalk_report("GMB", [[{"adm1": "Basse", "area": "Basse", "pcode": "GM0201", "level": "adm2"},
                                      {"adm1": "Somewhere", "area": "x", "pcode": "GM0901", "level": "adm2"}]], cod)
    assert rep["matched"] == 1 and rep["overrides"][0]["ch_adm1"] == "Basse"
    assert rep["unmatched"] == [{"ch_adm1": "Somewhere", "ch_pcode": "GM09", "reason": "no_boundary_unit"}]
    for (iso3, key), (pc, why) in S.NAME_OVERRIDES.items():
        assert pc.startswith(iso3 + ".") and why and key == S.norm(key)


def test_boundary_rule_applies_to_analyses_that_list_the_previous_regions():
    cod = {"GHA.014": "Northern", "GHA.005": "Upper East"}
    old = [{"adm1": "Northern", "area": "Tamale", "pcode": None, "level": "adm2", "population": 10, "phases": [10, 0, 0, 0, 0]},
           {"adm1": "Brong Ahafo", "area": "Techiman", "pcode": None, "level": "adm2", "population": 5, "phases": [5, 0, 0, 0, 0]},
           {"adm1": "Upper East", "area": "Bolga", "pcode": None, "level": "adm2", "population": 7, "phases": [7, 0, 0, 0, 0]}]
    agg = S.aggregate("GHA", old, cod)
    assert set(agg["units"]) == {"GHA.005"} and agg["unmatched_areas"] == 2
    assert agg["boundary_changed_admin1"] == ["Northern"]
    new = [r for r in old if r["adm1"] != "Brong Ahafo"]
    assert set(S.aggregate("GHA", new, cod)["units"]) == {"GHA.005", "GHA.014"}


# ------------------------------------------------------------------ special population groups
def test_special_groups_are_detected_from_names_and_codes():
    g = lambda iso3, name, pcode=None: S.special_group(iso3, {"area": name, "pcode": pcode})  # noqa: E731
    assert g("NGA", "Bama_IDPs", "NG0803_IDPs") == "idp" and g("BFA", "Soum-Idps") == "idp"
    assert g("BFA", "Gourma", "BF5202_IDP") == "idp"  # the code alone says it
    assert g("TCD", "Ouara-Réfugies") == "refugee" and g("TCD", "Sila-Old Refugees") == "refugee"
    assert g("MRT", "Refugees Mbera Camp", "MR0709") == "refugee"
    assert g("TCD", "Mamdi-Returnees") == "returnee" and g("NER", "Camp Abala") == "camp_or_site"
    assert g("CAF", "Birao Camp") == "camp_or_site" and g("NER", "Sayam Forage") == "camp_or_site"
    assert g("XXX", "Déplacés internes de Kaya") == "idp" and g("XXX", "Communautés hôtes") == "host_community"
    for place in ("Western Area Urban", "Montserrado Rural", "Koro_accessible", "Kadiogo-urbain", "Campo",
                  "Diffa_limitedaccess", "Nouakchott Nord"):
        assert g("XXX", place) is None, place


def _a(adm1, name, pop, phases, level="adm2", pcode=None, cls=3):
    return {"adm1": adm1, "area": name, "pcode": pcode, "level": level, "phase_class": cls, "population": pop,
            "phases": phases}


def test_aggregate_sums_areas_per_unit_and_keeps_special_groups_apart():
    areas = [_a("Borno", "Maiduguri", 1000, [500, 300, 150, 50, 0], cls=3),
             _a("Borno", "Bama", 500, [100, 100, 200, 90, 10], cls=4),
             _a("Borno", "Bama_IDPs", 300, [0, 100, 150, 50, 0], level="adm2_5", pcode="NG0803_IDPs"),
             _a("Borno", "Gwoza", None, [None] * 5, cls=None),
             _a("Yobe", "Damaturu", 1000, [700, 200, 100, 0, 0], cls=2),
             _a("Lagos", "Ikeja", 10, [10, 0, 0, 0, 0], cls=1),  # no such unit in the set held
             _a(None, "Somewhere", 5, [5, 0, 0, 0, 0])]
    r = S.aggregate("NGA", areas, NGA)
    b = r["units"]["NGA.008"]
    assert b["population"] == 1500 and b["areas"] == 2 and b["areas_without_population"] == 1
    assert b["phases"] == {"1": 600, "2": 400, "3": 350, "4": 140, "5": 10, "3+": 500, "4+": 150}
    assert b["share_phase3plus_pct"] == round(100 * 500 / 1500, 4) == 33.3333
    assert b["phase_share_pct"]["5"] == 0.6667 and b["highest_area_phase"] == 4
    assert not b["whole_admin1_row"] and not b["possible_overlap"] and b["partial_admin1"] is False
    assert r["units"]["NGA.036"]["share_phase3plus_pct"] == 10.0
    assert r["unmatched_areas"] == 2 and r["unmatched_population"] == 15  # Lagos and the area without admin 1
    assert [g["name"] for g in r["special_groups"]] == ["Bama_IDPs"]
    sg = r["special_groups"][0]
    assert sg["group"] == "idp" and sg["population"] == 300 and sg["phases"]["3+"] == 200 and sg["adm1"] == "Borno"
    # a later analysis covering only Maiduguri is partial for Borno against Borno's usual population
    usual = S.usual_populations([r["units"], S.aggregate("NGA", areas[:2], NGA)["units"]])
    late = S.aggregate("NGA", [_a("Borno", "Maiduguri", 600, [600, 0, 0, 0, 0])], NGA, usual)
    assert usual["NGA.008"] == 1500 and late["units"]["NGA.008"]["partial_admin1"] is True
    # a whole-region row is never partial; next to rows inside the region it may count people twice
    both = S.aggregate("NGA", [_a("Borno", "Borno", 100, [100, 0, 0, 0, 0], level="adm1"),
                               _a("Borno", "Bama", 50, [50, 0, 0, 0, 0])], NGA, usual)["units"]["NGA.008"]
    assert both["whole_admin1_row"] and both["possible_overlap"] and both["partial_admin1"] is False


def test_an_unmatched_admin1_falls_back_to_its_first_subdivisions_when_they_are_units():
    cod = {"MRT.013": "Nouakchott Ouest", "MRT.014": "Nouakchott Nord", "MRT.010": "Guidimagha"}
    areas = [_a("Nouakchott", "Nouakchott Nord", 10, [10, 0, 0, 0, 0], level="adm1_5", pcode="MR14"),
             _a("Nouakchott", "Nouakchott Ouest", 20, [20, 0, 0, 0, 0], level="adm1_5", pcode=None),
             _a("Nouakchott", "Nouakchott", 30, [30, 0, 0, 0, 0], level="adm1", pcode="MR10")]
    r = S.aggregate("MRT", areas, cod)
    assert set(r["units"]) == {"MRT.013", "MRT.014"} and r["unmatched_areas"] == 1


# ------------------------------------------------------------------ redrawn admin-1 units (Mali, Burkina Faso)
MLI = {"MLI.002": "Koulikoro", "MLI.004": "Segou", "MLI.005": "Mopti", "MLI.006": "Timbuktu", "MLI.009": "Taoudenni",
       "MLI.015": "Bougouni", "MLI.017": "San", "MLI.019": "Bandiagara", "MLI.020": "Bamako"}


def test_reform_table_places_former_cercles_and_provinces_and_lists_the_splits():
    rf = sn.reform_crosswalk()["countries"]
    assert set(rf) == {"MLI", "BFA"}
    bfa, mli = rf["BFA"], rf["MLI"]
    assert bfa["boundary_version"] == "COD-AB BFA v1, valid from 2025-08-01" and len(bfa["regions"]) == 17
    assert len([k for k, v in bfa["areas"].items() if v["method"] == "nested"]) == 45 and bfa["split"] == {}
    assert {v["cod_pcode"] for v in bfa["areas"].values()} == set(bfa["regions"])  # every region is reached
    assert mli["boundary_version"] == "COD-AB MLI v1, valid from 2025-09-04" and len(mli["regions"]) == 20
    assert sorted(v["name"] for v in mli["split"].values()) == ["Bla", "Kati", "Tenenkou", "Tombouctou"]
    assert mli["areas"]["bandiagara"]["cod_pcode"] == "MLI.019" and mli["areas"]["taoudenit"]["cod_pcode"] == "MLI.009"
    assert mli["conditional"]["tombouctou"] == {"when_listed": "taoudenit", "cod_pcode": "MLI.006",
                                                "reason": mli["conditional"]["tombouctou"]["reason"]}
    # the table is reproducible from its inputs and carries its sources and licences
    assert "geoBoundaries" in mli["former_units"] and "CC BY-IGO" in sn.reform_crosswalk()["licence"]


def test_former_cercles_go_to_the_new_region_that_contains_them_and_splits_mark_regions_incomplete():
    rf = sn.reform_crosswalk()["countries"]["MLI"]
    areas = [_a("Mopti", "Bandiagara", 100, [50, 30, 20, 0, 0], pcode="ML0501"),
             _a("Mopti", "Bankass", 50, [20, 20, 10, 0, 0], pcode="ML0502"),
             _a("Mopti", "Mopti", 80, [40, 20, 20, 0, 0], pcode="ML0505"),
             _a("Mopti", "Tenenkou", 40, [10, 10, 20, 0, 0], pcode="ML0506"),
             _a("Koulikoro", "Kati", 300, [200, 50, 50, 0, 0], pcode="ML0206"),
             _a("Tombouctou", "Tombouctou", 30, [10, 10, 10, 0, 0], pcode="ML0605"),
             _a("Mopti", "Mopti", 999, [999, 0, 0, 0, 0], level="adm1", pcode="ML05"),  # a former region row
             _a("Bamako", "Commune I", 60, [60, 0, 0, 0, 0], level="adm3", pcode="ML090101")]
    r = S.aggregate("MLI", areas, MLI, reform=rf)
    u = r["units"]
    assert u["MLI.019"]["population"] == 150 and u["MLI.019"]["phases"]["3+"] == 30  # Bandiagara + Bankass
    assert u["MLI.005"]["population"] == 80 and u["MLI.005"]["incomplete_areas"] == ["Tenenkou"]
    assert u["MLI.020"]["population"] == 60  # Bamako communes still go through the admin-1 crosswalk
    assert "MLI.002" not in u and "MLI.006" not in u  # Kati and Tombouctou (no Taoudenit listed) not placed
    assert [x["name"] for x in r["split_areas"]] == ["Tenenkou", "Kati", "Tombouctou"]
    assert r["unmatched_areas"] == 4 and r["unmatched_population"] == 40 + 300 + 30 + 999
    assert r["boundary_changed_admin1"] == ["Mopti"]  # the whole-region row is blocked, never placed as a cercle
    # once Taoudenit is analysed apart, the rest of Tombouctou is in Timbuktu
    later = S.aggregate("MLI", [_a("Tombouctou", "Tombouctou", 30, [10, 10, 10, 0, 0]),
                                _a("Tombouctou", "Taoudenit", 5, [5, 0, 0, 0, 0])], MLI, reform=rf)
    assert later["units"]["MLI.006"]["population"] == 30 and later["units"]["MLI.009"]["population"] == 5
    assert later["split_areas"] == []
    rep = S.crosswalk_report("MLI", [areas], MLI, rf)
    assert rep["unmatched"] == [{"ch_adm1": "Mopti", "ch_pcode": "ML05", "reason": "boundary_changed",
                                 "detail": S.BOUNDARY_CHANGES["MLI"]["reason"]}]
    assert rep["reform"]["placed_areas"] == 3 and {x["name"] for x in rep["reform"]["split"]} == {
        "Tenenkou", "Kati", "Tombouctou"}
    assert rep["matched_units"] == {"Bamako": "MLI.020"}


def test_burkina_faso_provinces_and_their_parts_fill_the_new_regions():
    rf = sn.reform_crosswalk()["countries"]["BFA"]
    cod = {p: n for p, n in rf["regions"].items()}
    areas = [_a("Centre", "Kadiogo", 100, [50, 30, 20, 0, 0], pcode="BF1300"),
             _a("Centre", "Kadiogo-urbain", 400, [300, 50, 50, 0, 0], level="adm2_5"),
             _a("Sahel", "Soum", 50, [10, 10, 20, 10, 0], pcode="BF5603"),
             _a("Sahel", "Soum-Idps", 20, [0, 10, 10, 0, 0], level="adm2_5")]
    r = S.aggregate("BFA", areas, cod, reform=rf)
    assert r["units"]["BFA.001"]["population"] == 500 and r["units"]["BFA.012"]["population"] == 50
    assert [g["name"] for g in r["special_groups"]] == ["Soum-Idps"] and r["unmatched_areas"] == 0
    assert all(u["incomplete_areas"] == [] for u in r["units"].values())


# ------------------------------------------------------------------ the endpoint
def test_subnational_endpoint_over_a_seeded_load(client, db):
    rows = base_rows() + [
        area("NGA", "Borno", "Maiduguri-Idps", NOV25, "current", SEP_DEC_25, 200, (0, 50, 100, 50, 0)),
        area("NGA", "Lagos", "Ikeja", NOV25, "current", SEP_DEC_25, 100, (100, 0, 0, 0, 0)),
    ]
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(rows), ".xlsx"))["status"] == "succeeded"
    body = client.get(f"{API}/food-security/NGA/subnational").json()
    assert body["iso3"] == "NGA" and body["method_version"] == "m1-subnational/1.1.0"
    assert body["validity_policy"].startswith("m1-validity/")
    b = body["boundary"]
    assert b["licence"] == "CC BY-IGO (COD-AB, OCHA)" and b["projection"].startswith("equirectangular, 10 px")
    assert b["disclaimer"].startswith("The boundaries and names shown") and b["boundary_version"].startswith("COD-AB NGA")
    units = {u["pcode"]: u for u in body["units"]}
    assert len(units) == 37 and units["NGA.008"]["name"] == "Borno" and units["NGA.008"]["d"].startswith("M")
    assert set(units["NGA.008"]) == {"pcode", "name", "d", "cx", "cy"}
    assert body["crosswalk"]["matched_units"] == {"Borno": "NGA.008", "Lagos": "NGA.025", "Yobe": "NGA.036"}
    assert body["crosswalk"]["unmatched"] == [] and body["crosswalk"]["overrides"] == []
    cur = next(a for a in body["analyses"] if a["situation"] == "current" and a["period_start"] == "2025-09-01")
    assert {"validity", "coverage", "in_force", "assessment_type", "period_end", "analysis_cycle",
            "classification_system", "special_groups", "unmatched_areas"} <= set(cur)
    borno = cur["units"]["NGA.008"]
    assert borno["population"] == 1000 and borno["phases"]["3+"] == 200 and borno["share_phase3plus_pct"] == 20.0
    assert set(borno["phases"]) == {"1", "2", "3", "4", "5", "3+", "4+"} and borno["highest_area_phase"] == 3
    assert cur["units"]["NGA.025"]["population"] == 100
    assert [g["name"] for g in cur["special_groups"]] == ["Maiduguri-Idps"]
    assert cur["special_groups"][0]["population"] == 200 and cur["unmatched_areas"] == 0
    assert "not an official" in cur["basis"] and "DTM" in body["note"]
    proj = next(a for a in body["analyses"] if a["situation"] == "projected" and a["period_start"] == "2026-06-01")
    assert proj["validity"] in ("active", "upcoming", "expired_projection")
    # no areas, no boundaries, not a member State
    ken = client.get(f"{API}/food-security/KEN/subnational")
    assert ken.status_code == 200 and ken.json()["units"] == [] and ken.json()["analyses"] == []
    assert ken.json()["reason"].startswith("no_areas")
    assert client.get(f"{API}/food-security/GBR/subnational").status_code == 404


def test_every_ch_country_has_boundaries_in_the_country_map_projection():
    meta = sn.boundaries()
    assert meta["projection"] == "equirectangular, 10 px per degree, origin -26.0E 38.5N"
    assert meta["clipped_to"] == "UN BNDA_simplified" and meta["licence"] == "CC BY-IGO (COD-AB, OCHA)"
    assert set(meta["countries"]) == set(S.CH_COUNTRIES) and "ESH" not in meta["countries"]
    assert all(u["d"] and u["pcode"].startswith(iso3 + ".") for iso3, c in meta["countries"].items()
               for u in c["units"])


# ------------------------------------------------------------------ comparability between assessments
def _an(situation, start, end, pop, keys, flags=()):
    return F.Analysis(situation, start, end, pop / 10, pop, "Cadre Harmonisé", "c", list(flags), [f"{start}"],
                      area_keys=frozenset(keys) if keys is not None else None)


def test_timeline_compares_each_period_with_the_previous_one_of_its_situation():
    an = [_an("current", date(2024, 9, 1), date(2024, 12, 31), 1000, {"A", "B"}),
          _an("projected", date(2025, 6, 1), date(2025, 8, 31), 1000, {"A", "B"}),
          _an("current", date(2025, 9, 1), date(2025, 12, 31), 1080, {"A", "B"}),
          _an("current", date(2026, 1, 1), date(2026, 5, 31), 1300, {"A", "C"}),
          _an("current", date(2026, 9, 1), date(2026, 12, 31), 400, {"A"}, ["partial_area_coverage"]),
          _an("current", date(2027, 1, 1), date(2027, 5, 31), 400, None, ["partial_area_coverage"])]
    p = F.assessment_timeline(an, date(2026, 12, 17))["outputs"]["periods"]
    c = [x["comparability"] for x in p]
    assert c[0]["reasons"] == ["first_period"] and c[0]["comparable"] is False and c[0]["previous"] is None
    assert c[1]["reasons"] == ["first_period"]  # the first projection: compared with projections only
    assert c[2] == {"previous": "2024-09-01/2024-12-31", "areas_common": 2, "areas_added": 0, "areas_dropped": 0,
                    "areas_overlap_pct": 100.0, "same_areas": True, "population_change_pct": 8.0, "comparable": True,
                    "reasons": []}
    assert c[3]["reasons"] == ["areas_added", "areas_dropped", "population_changed"]
    assert c[3]["areas_common"] == 1 and c[3]["population_change_pct"] == 20.4 and not c[3]["same_areas"]
    assert c[4]["reasons"] == ["areas_dropped", "population_changed", "coverage_changed"]
    assert c[5]["reasons"] == ["areas_unknown"] and c[5]["areas_common"] is None
    assert F.COMPARABLE_POPULATION_CHANGE_PCT == 10.0
    assert p[2]["share_phase3plus_pct"] == 10.0 and "comparability" not in an[2].out()  # other outputs unchanged


def test_timeline_product_version():
    from app.analytics.registry import PRODUCTS
    assert PRODUCTS["assessment_timeline"]["version"] == "1.2.0" and "10%" in PRODUCTS["assessment_timeline"]["method"]


def test_area_keys_come_from_the_stored_areas(db):
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    from app.db import session_scope
    from app.services import food_security as fs
    with session_scope() as s:
        an, _ = fs.analyses(s, "NGA")
        sep = next(a for a in an if a.situation == "current" and a.period_start == date(2025, 9, 1))
        assert sep.area_keys == frozenset({"Maiduguri", "Damaturu"})
        _, res, _ = fs.compute(s, "assessment_timeline", "NGA", date(2026, 12, 17))
        cur = [p for p in res["outputs"]["periods"] if p["situation"] == "current"]
        # Jan-May 2026 re-analysed Damaturu only (500 people, flagged partial) after Sep-Dec 2025 (2,000 people)
        c = cur[1]["comparability"]
        assert c["previous"] == "2025-09-01/2025-12-31" and c["areas_dropped"] == 1 and c["areas_common"] == 1
        assert c["population_change_pct"] == -75.0 and not c["comparable"]
        assert c["reasons"] == ["areas_dropped", "population_changed", "coverage_changed"]
        assert res["outputs"]["comparability_rule"].startswith("comparable with the previous period")


def test_a_few_areas_changing_among_hundreds_keeps_two_periods_comparable():
    big = {f"A{i:03d}" for i in range(200)}
    an = [_an("current", date(2025, 1, 1), date(2025, 5, 31), 1000, big),
          _an("current", date(2025, 9, 1), date(2025, 12, 31), 1040, (big - {"A000"}) | {"B001", "B002"}),
          _an("current", date(2026, 1, 1), date(2026, 5, 31), 1050, set(list(sorted(big))[:150]))]
    c = [x["comparability"] for x in F.assessment_timeline(an, date(2026, 12, 17))["outputs"]["periods"]]
    # 199 of 202 areas in common (98.5%): comparable, the changes still counted
    assert c[1]["comparable"] and c[1]["areas_added"] == 2 and c[1]["areas_dropped"] == 1 and c[1]["areas_overlap_pct"] == 98.5
    assert c[1]["reasons"] == []
    # 150 of 201: not comparable
    assert not c[2]["comparable"] and "areas_dropped" in c[2]["reasons"] and F.COMPARABLE_AREA_OVERLAP_PCT == 95.0
