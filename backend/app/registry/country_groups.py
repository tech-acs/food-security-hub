"""ECA country groupings (ECAStats country classifications, snapshot): which countries are in a group, and which
groups a country is in.

Membership is many-to-many and stored as ISO3 lists per group (data/country_groups.json), never as one flag per
group on the country. `load()` checks the file once and refuses to start on any error: a declared count that does
not match its members, an unknown or duplicate ISO3, Western Sahara in a group, a missing snapshot caveat, or a
broken documented identity. A region silently missing a member is a different region.

These are snapshot classifications, kept as published by ECAStats, and since 2026-12-15 the Hub's only REC
membership: REC pages, country tables and profiles, the briefs feed and the regional supply briefing all read
`rec_map()` / `rec_members()`. app/registry/countries.py keeps the dated membership changes as history only; where
today's membership differs (EAC, ECOWAS, CEN-SAD), the group's note says so.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.registry.countries import COUNTRIES, ISO3

PATH = Path(__file__).parent / "data" / "country_groups.json"
NAMES = {c[0]: (c[3], c[4]) for c in COUNTRIES}
# Groups whose count is a snapshot that differs from today's membership: the caveat must travel with them.
SNAPSHOT_CAVEATS = ("eac", "ecowas", "cen_sad", "ldc")
NOTE = ("ECAStats country classifications (snapshot). Caveats travel with each group and the snapshot is never updated "
        "one group at a time. Western Sahara belongs to no ECA grouping.")
NOTE_FR = ("Classifications de pays ECAStats (instantané). Les réserves accompagnent chaque regroupement et "
           "l'instantané n'est jamais mis à jour un regroupement à la fois. Le Sahara occidental n'appartient à aucun "
           "regroupement de la CEA.")


MEMBERSHIP = "ECAStats country classification (snapshot)"


class GroupingError(ValueError):
    pass


def _check(raw: dict) -> dict[str, set[str]]:
    sets: dict[str, set[str]] = {}
    for cat in raw["categories"]:
        for g in cat["groups"]:
            gid, members = g["id"], g["members"]
            if gid in sets:
                raise GroupingError(f"duplicate group id {gid!r}")
            if len(set(members)) != len(members):
                raise GroupingError(f"{gid}: duplicate members")
            if g["count"] != len(members):
                raise GroupingError(f"{gid}: declared {g['count']}, has {len(members)}")
            unknown = sorted(set(members) - ISO3)
            if unknown:
                raise GroupingError(f"{gid}: not ECA member States {unknown}")
            if not g.get("name_fr"):
                raise GroupingError(f"{gid}: no French name")
            if bool(g.get("note")) != bool(g.get("note_fr")):
                raise GroupingError(f"{gid}: note needs both languages")
            sets[gid] = set(members)
    for gid in SNAPSHOT_CAVEATS:
        if not raw_group(raw, gid).get("note"):
            raise GroupingError(f"{gid}: snapshot classification without its caveat note")
    s = sets
    sros = [s[k] for k in ("sro_central", "sro_eastern", "sro_north", "sro_southern", "sro_west")]
    checks = {
        "Africa = the 54 ECA member States": s["africa"] == ISO3,
        "the five SROs partition Africa": set().union(*sros) == s["africa"] and sum(map(len, sros)) == len(s["africa"]),
        "LDC = Oil LDC + Non-Oil LDC, disjoint": s["ldc"] == s["oil_ldc"] | s["non_oil_ldc"] and not s["oil_ldc"] & s["non_oil_ldc"],
        "Africa = oil + non-oil producing, disjoint": s["africa"] == s["oil_producing"] | s["non_oil_producing"]
        and not s["oil_producing"] & s["non_oil_producing"],
        "SSA = Africa minus the North Africa SRO": s["ssa"] == s["africa"] - s["sro_north"],
        "SIDS = small island states + Guinea-Bissau": s["sids"] == s["small_island"] | {"GNB"},
        "land-locked LDCs = land-locked and LDC": s["landlocked_ldc"] == s["landlocked"] & s["ldc"],
    }
    broken = [k for k, ok in checks.items() if not ok]
    if broken:
        raise GroupingError(f"identities broken: {broken}")
    return sets


def raw_group(raw: dict, gid: str) -> dict:
    for cat in raw["categories"]:
        for g in cat["groups"]:
            if g["id"] == gid:
                return g
    raise GroupingError(f"no group {gid!r}")


@lru_cache(maxsize=1)
def load() -> dict:
    """The registry as served by the API: each member carries its English and French name. Checked once, cached."""
    raw = json.loads(PATH.read_text(encoding="utf-8"))
    _check(raw)
    cats = []
    for cat in raw["categories"]:
        groups = []
        for g in cat["groups"]:
            groups.append({
                "id": g["id"], "name": g["name"], "name_fr": g["name_fr"], "count": g["count"],
                "note": g.get("note"), "note_fr": g.get("note_fr"),
                "members": [{"iso3": m, "name_en": NAMES[m][0], "name_fr": NAMES[m][1]}
                            for m in sorted(g["members"], key=lambda x: NAMES[x][0])],
            })
        cats.append({"id": cat["id"], "name": cat["name"], "name_fr": cat["name_fr"], "groups": groups})
    return {"source": raw["source"], "note": NOTE, "note_fr": NOTE_FR, "categories": cats}


def members(gid: str) -> set[str]:
    for cat in load()["categories"]:
        for g in cat["groups"]:
            if g["id"] == gid:
                return {m["iso3"] for m in g["members"]}
    raise GroupingError(f"no group {gid!r}")


# REC codes used in URLs and the recs table -> registry group ids
REC_GROUPS = {"AMU": "amu", "CEN-SAD": "cen_sad", "COMESA": "comesa", "EAC": "eac", "ECCAS": "eccas",
              "ECOWAS": "ecowas", "IGAD": "igad", "SADC": "sadc"}


def group(gid: str) -> dict:
    for cat in load()["categories"]:
        for g in cat["groups"]:
            if g["id"] == gid:
                return g
    raise GroupingError(f"no group {gid!r}")


def rec_members(code: str) -> set[str]:
    """Members of a REC by its code (ECAStats classification)."""
    return members(REC_GROUPS[code.upper()])


def rec_map() -> dict[str, list[str]]:
    """ISO3 -> the REC codes it belongs to (ECAStats classification)."""
    out: dict[str, list[str]] = {}
    for code, gid in REC_GROUPS.items():
        for iso3 in members(gid):
            out.setdefault(iso3, []).append(code)
    return out


def groups_of(iso3: str) -> list[dict]:
    """Every grouping a country belongs to, in registry order, with its category and caveat."""
    out = []
    for cat in load()["categories"]:
        for g in cat["groups"]:
            if any(m["iso3"] == iso3 for m in g["members"]):
                out.append({"id": g["id"], "category": cat["id"], "name": g["name"], "name_fr": g["name_fr"],
                            "count": g["count"], "note": g["note"], "note_fr": g["note_fr"]})
    return out
