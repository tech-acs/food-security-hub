"""ECA country groupings (ECAStats snapshot): declared counts, members, the documented identities, caveat notes, and
the API that serves them."""
import json

import pytest

from app.registry import country_groups as G
from app.registry.countries import ISO3

RAW = json.loads(G.PATH.read_text(encoding="utf-8"))
GROUPS = {g["id"]: g for c in RAW["categories"] for g in c["groups"]}
S = {gid: set(g["members"]) for gid, g in GROUPS.items()}


def test_declared_counts_match_member_lists():
    for gid, g in GROUPS.items():
        assert len(g["members"]) == len(S[gid]), f"{gid}: duplicate members"
        assert g["count"] == len(S[gid]), f"{gid}: declared {g['count']}, has {len(S[gid])}"


def test_every_member_is_an_eca_member_state_and_western_sahara_is_in_no_group():
    for gid, m in S.items():
        assert m <= ISO3, f"{gid}: {sorted(m - ISO3)}"
        assert "ESH" not in m


def test_documented_identities_hold():
    assert S["africa"] == ISO3 and len(S["africa"]) == 54
    assert S["ldc"] == S["oil_ldc"] | S["non_oil_ldc"] and not S["oil_ldc"] & S["non_oil_ldc"]  # 33 = 6 + 27
    assert S["africa"] == S["oil_producing"] | S["non_oil_producing"] and not S["oil_producing"] & S["non_oil_producing"]
    assert S["ssa"] == S["africa"] - S["sro_north"]  # 47 = 54 - 7
    assert S["sids"] == S["small_island"] | {"GNB"}  # 6 = 5 + 1
    sros = [S[k] for k in ("sro_central", "sro_eastern", "sro_north", "sro_southern", "sro_west")]
    assert set().union(*sros) == S["africa"] and sum(map(len, sros)) == 54


def test_near_synonyms_stay_separate_groups():
    assert S["sids"] != S["small_island"] != S["island_economies"]
    assert "MDG" in S["island_economies"] and "MDG" not in S["sids"] and "GNB" not in S["island_economies"]
    assert S["eccas"] > S["sro_central"]
    assert S["ecowas"] == S["sro_west"]  # same set today, different institutions: both kept


def test_snapshot_caveats_are_carried_as_notes_in_both_languages():
    for gid in ("eac", "ecowas", "ldc", "cen_sad"):
        assert GROUPS[gid].get("note") and GROUPS[gid].get("note_fr"), gid
    assert GROUPS["eac"]["count"] == 7 and GROUPS["ecowas"]["count"] == 15 and GROUPS["ldc"]["count"] == 33


def test_hub_subregions_match_the_eca_subregional_offices():
    from app.registry.countries import COUNTRIES
    sub = {"Central Africa": "sro_central", "East Africa": "sro_eastern", "North Africa": "sro_north",
           "Southern Africa": "sro_southern", "West Africa": "sro_west"}
    for iso3, *_, region, _island in COUNTRIES:
        assert iso3 in S[sub[region]], iso3


def test_a_broken_registry_is_refused():
    bad = json.loads(json.dumps(RAW))
    G.raw_group(bad, "eac")["count"] = 8
    with pytest.raises(G.GroupingError, match="eac: declared 8"):
        G._check(bad)
    bad = json.loads(json.dumps(RAW))
    G.raw_group(bad, "sro_north")["members"] = G.raw_group(bad, "sro_north")["members"] + ["ESH"]
    G.raw_group(bad, "sro_north")["count"] += 1
    with pytest.raises(G.GroupingError, match="not ECA member States"):
        G._check(bad)
    bad = json.loads(json.dumps(RAW))
    del G.raw_group(bad, "ecowas")["note"], G.raw_group(bad, "ecowas")["note_fr"]
    with pytest.raises(G.GroupingError, match="ecowas: snapshot"):
        G._check(bad)


def test_ethiopia_is_in_twelve_groupings():
    ids = [g["id"] for g in G.groups_of("ETH")]
    assert len(ids) == 12 and {"sro_eastern", "comesa", "igad", "b5", "ldc", "landlocked"} <= set(ids)


def test_country_groups_endpoint(client):
    r = client.get("/api/v1/country-groups")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
    d = r.json()
    assert [c["id"] for c in d["categories"]] == ["sro", "rec", "ecastats"]
    eac = next(g for c in d["categories"] for g in c["groups"] if g["id"] == "eac")
    assert eac["count"] == len(eac["members"]) == 7 and eac["note"] and eac["note_fr"]
    assert {"iso3": "KEN", "name_en": "Kenya", "name_fr": "Kenya"} in eac["members"]
    assert d["note"] and d["source"].startswith("ECAStats")


def test_country_profile_lists_its_groupings(client):
    p = client.get("/api/v1/countries/ETH/profile").json()["country"]
    assert len(p["groups"]) == 12 and p["groups"][0]["id"] == "sro_eastern"


def test_recs_use_the_ecastats_classification_everywhere(client):
    recs = {r["code"]: r for r in client.get("/api/v1/recs").json()}
    assert {c: recs[c]["count"] for c in ("EAC", "ECOWAS", "CEN-SAD", "IGAD")} == {"EAC": 7, "ECOWAS": 15, "CEN-SAD": 24, "IGAD": 8}
    assert all(len(r["members"]) == r["count"] for r in recs.values())
    assert recs["ECOWAS"]["verification_note"] and recs["ECOWAS"]["note_fr"] and recs["IGAD"]["verification_note"]
    assert "SOM" not in recs["EAC"]["members"] and "BFA" in recs["ECOWAS"]["members"]
    prof = client.get("/api/v1/recs/CEN-SAD/profile").json()["rec"]
    assert prof["count"] == len(prof["members"]) == 24 and prof["membership"].startswith("ECAStats")
    countries = {c["iso3"]: c for c in client.get("/api/v1/countries").json()}
    assert "EAC" not in countries["SOM"]["recs"] and "ECOWAS" in countries["MLI"]["recs"]
    assert client.get("/api/v1/countries/MLI/profile").json()["country"]["recs"] == ["CEN-SAD", "ECOWAS"]


def test_rec_codes_map_onto_the_groupings():
    assert G.rec_members("CEN-SAD") == S["cen_sad"] and G.rec_members("ecowas") == S["ecowas"]
    union = set().union(*(G.rec_members(c) for c in G.REC_GROUPS))
    assert union <= ISO3
