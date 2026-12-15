"""The 54 ECA member States, and the history of REC membership changes.

Subregions follow the five ECA subregional offices. REC membership used anywhere in the Hub comes from the ECA
country groupings (ECAStats classification, app/registry/country_groups.py) since 2026-12-15. The dated list below is
kept as history only (who joined or left, and when); it is seeded into `rec_memberships` but nothing reads it for
membership. `REC_NOTES` is likewise superseded by the groupings' notes.
"""
from datetime import date

# iso3, iso2, m49, name_en, name_fr, eca_subregion, is_island
COUNTRIES: list[tuple[str, str, int, str, str, str, bool]] = [
    ("DZA", "DZ", 12, "Algeria", "Algérie", "North Africa", False),
    ("AGO", "AO", 24, "Angola", "Angola", "Southern Africa", False),
    ("BEN", "BJ", 204, "Benin", "Bénin", "West Africa", False),
    ("BWA", "BW", 72, "Botswana", "Botswana", "Southern Africa", False),
    ("BFA", "BF", 854, "Burkina Faso", "Burkina Faso", "West Africa", False),
    ("BDI", "BI", 108, "Burundi", "Burundi", "East Africa", False),
    ("CPV", "CV", 132, "Cabo Verde", "Cabo Verde", "West Africa", True),
    ("CMR", "CM", 120, "Cameroon", "Cameroun", "Central Africa", False),
    ("CAF", "CF", 140, "Central African Republic", "République centrafricaine", "Central Africa", False),
    ("TCD", "TD", 148, "Chad", "Tchad", "Central Africa", False),
    ("COM", "KM", 174, "Comoros", "Comores", "East Africa", True),
    ("COG", "CG", 178, "Congo", "Congo", "Central Africa", False),
    ("CIV", "CI", 384, "Côte d'Ivoire", "Côte d'Ivoire", "West Africa", False),
    ("COD", "CD", 180, "Democratic Republic of the Congo", "République démocratique du Congo", "East Africa", False),
    ("DJI", "DJ", 262, "Djibouti", "Djibouti", "East Africa", False),
    ("EGY", "EG", 818, "Egypt", "Égypte", "North Africa", False),
    ("GNQ", "GQ", 226, "Equatorial Guinea", "Guinée équatoriale", "Central Africa", False),
    ("ERI", "ER", 232, "Eritrea", "Érythrée", "East Africa", False),
    ("SWZ", "SZ", 748, "Eswatini", "Eswatini", "Southern Africa", False),
    ("ETH", "ET", 231, "Ethiopia", "Éthiopie", "East Africa", False),
    ("GAB", "GA", 266, "Gabon", "Gabon", "Central Africa", False),
    ("GMB", "GM", 270, "Gambia", "Gambie", "West Africa", False),
    ("GHA", "GH", 288, "Ghana", "Ghana", "West Africa", False),
    ("GIN", "GN", 324, "Guinea", "Guinée", "West Africa", False),
    ("GNB", "GW", 624, "Guinea-Bissau", "Guinée-Bissau", "West Africa", False),
    ("KEN", "KE", 404, "Kenya", "Kenya", "East Africa", False),
    ("LSO", "LS", 426, "Lesotho", "Lesotho", "Southern Africa", False),
    ("LBR", "LR", 430, "Liberia", "Libéria", "West Africa", False),
    ("LBY", "LY", 434, "Libya", "Libye", "North Africa", False),
    ("MDG", "MG", 450, "Madagascar", "Madagascar", "East Africa", True),
    ("MWI", "MW", 454, "Malawi", "Malawi", "Southern Africa", False),
    ("MLI", "ML", 466, "Mali", "Mali", "West Africa", False),
    ("MRT", "MR", 478, "Mauritania", "Mauritanie", "North Africa", False),
    ("MUS", "MU", 480, "Mauritius", "Maurice", "Southern Africa", True),
    ("MAR", "MA", 504, "Morocco", "Maroc", "North Africa", False),
    ("MOZ", "MZ", 508, "Mozambique", "Mozambique", "Southern Africa", False),
    ("NAM", "NA", 516, "Namibia", "Namibie", "Southern Africa", False),
    ("NER", "NE", 562, "Niger", "Niger", "West Africa", False),
    ("NGA", "NG", 566, "Nigeria", "Nigéria", "West Africa", False),
    ("RWA", "RW", 646, "Rwanda", "Rwanda", "East Africa", False),
    ("STP", "ST", 678, "Sao Tome and Principe", "Sao Tomé-et-Principe", "Central Africa", True),
    ("SEN", "SN", 686, "Senegal", "Sénégal", "West Africa", False),
    ("SYC", "SC", 690, "Seychelles", "Seychelles", "East Africa", True),
    ("SLE", "SL", 694, "Sierra Leone", "Sierra Leone", "West Africa", False),
    ("SOM", "SO", 706, "Somalia", "Somalie", "East Africa", False),
    ("ZAF", "ZA", 710, "South Africa", "Afrique du Sud", "Southern Africa", False),
    ("SSD", "SS", 728, "South Sudan", "Soudan du Sud", "East Africa", False),
    ("SDN", "SD", 729, "Sudan", "Soudan", "North Africa", False),
    ("TZA", "TZ", 834, "United Republic of Tanzania", "République-Unie de Tanzanie", "East Africa", False),
    ("TGO", "TG", 768, "Togo", "Togo", "West Africa", False),
    ("TUN", "TN", 788, "Tunisia", "Tunisie", "North Africa", False),
    ("UGA", "UG", 800, "Uganda", "Ouganda", "East Africa", False),
    ("ZMB", "ZM", 894, "Zambia", "Zambie", "Southern Africa", False),
    ("ZWE", "ZW", 716, "Zimbabwe", "Zimbabwe", "Southern Africa", False),
]
assert len(COUNTRIES) == 54, len(COUNTRIES)
ISO3 = {c[0] for c in COUNTRIES}

RECS: dict[str, tuple[str, str]] = {
    "AMU": ("Arab Maghreb Union", "Union du Maghreb arabe"),
    "CEN-SAD": ("Community of Sahel-Saharan States", "Communauté des États sahélo-sahariens"),
    "COMESA": ("Common Market for Eastern and Southern Africa", "Marché commun de l'Afrique orientale et australe"),
    "EAC": ("East African Community", "Communauté d'Afrique de l'Est"),
    "ECCAS": ("Economic Community of Central African States", "Communauté économique des États de l'Afrique centrale"),
    "ECOWAS": ("Economic Community of West African States", "Communauté économique des États de l'Afrique de l'Ouest"),
    "IGAD": ("Intergovernmental Authority on Development", "Autorité intergouvernementale pour le développement"),
    "SADC": ("Southern African Development Community", "Communauté de développement de l'Afrique australe"),
}

REC_NOTES: dict[str, str] = {
    "CEN-SAD": "Membership list varies between secretariat sources; verify before computing published totals.",
    "IGAD": "Eritrea's participation status has changed several times; verify current status with the IGAD secretariat.",
    "ECOWAS": "Burkina Faso, Mali and Niger withdrew effective 29 January 2025 (membership kept with end date for history).",
    "EAC": "DRC joined 2022 and Somalia 2024; membership dates are approximate to the year of accession.",
}

# (rec, iso3, valid_from, valid_to)
_M = list[tuple[str, str, date | None, date | None]]
REC_MEMBERSHIPS: _M = []


def _add(rec: str, members: str, valid_from: date | None = None, valid_to: date | None = None) -> None:
    for iso3 in members.split():
        assert iso3 in ISO3, iso3
        REC_MEMBERSHIPS.append((rec, iso3, valid_from, valid_to))


_add("AMU", "DZA LBY MRT MAR TUN")
_add("CEN-SAD", "BEN BFA CAF TCD COM CIV DJI EGY ERI GMB GHA GIN GNB KEN LBR LBY MLI MRT MAR NER NGA STP SEN SLE SOM SDN TGO TUN")
_add("COMESA", "BDI COM COD DJI EGY ERI SWZ ETH KEN LBY MDG MWI MUS RWA SYC SOM SDN TUN UGA ZMB ZWE")
_add("EAC", "BDI KEN RWA SSD TZA UGA")
_add("EAC", "COD", date(2022, 7, 11))
_add("EAC", "SOM", date(2024, 3, 4))
_add("ECCAS", "AGO BDI CMR CAF TCD COG COD GNQ GAB RWA STP")
_add("ECOWAS", "BEN CPV CIV GMB GHA GIN GNB LBR NGA SEN SLE TGO")
_add("ECOWAS", "BFA MLI NER", None, date(2025, 1, 29))
_add("IGAD", "DJI ERI ETH KEN SOM SSD SDN UGA")
_add("SADC", "AGO BWA COM COD SWZ LSO MDG MWI MUS MOZ NAM SYC ZAF TZA ZMB ZWE")


def members_on(rec: str, on: date) -> set[str]:
    return {
        iso3
        for r, iso3, vf, vt in REC_MEMBERSHIPS
        if r == rec and (vf is None or vf <= on) and (vt is None or on < vt)
    }
