"""UCDP Georeferenced Event Dataset (GED) and UCDP Candidate: organized violence per country and month (A07).

Source: Uppsala Conflict Data Program API (https://ucdp.uu.se/apidocs/), resource `gedevents`, with the access token
sent server-side as the `x-ucdp-access-token` header (FSH_UCDP_TOKEN). Free of charge, CC BY 4.0, cite the
publications listed on https://ucdp.uu.se/downloads/. Quota: 5,000 requests a day, errors included.

What is read (scope 'AFRICA', one pass covers the 54 member States, filtered by Gleditsch-Ward country code):
- the latest yearly GED release (`<yy>.1`, events to the end of the previous year), from FIRST_YEAR, in runs of
  CHUNK_YEARS years (memory: the API host has 512 MB). A new yearly release reloads the history, chunk by chunk;
- after it, UCDP Candidate for the months the yearly release does not cover: the latest quarterly release
  (`<yy>.01.<yy>.<mm>`, cumulative from January) and then each later monthly release (`<yy>.0.<m>`). Candidate
  events are preliminary: some will not enter the final GED, others will be added, and their code_status and
  death counts can change. Rows built from them carry the `candidate` flag; when the yearly GED covers the same
  months, the record keys are unchanged, so the pipeline records the revision.

What is stored, per member State and calendar month (zero is a value: UCDP codes every event of lethal organized
violence with at least one death that it finds, so a month without events is a recorded zero, not a gap):
- conflict_events: number of events whose date_end falls in the month (UCDP's own date filters use date_end);
- conflict_fatalities: UCDP's best estimate of deaths in those events (low and high estimates, civilian deaths and
  the split by type of violence are kept as attributes, with every admin-1 unit that has an event).

Boundaries (UN practice, see docs/METHODS.md):
- Western Sahara is never part of Morocco. Events coded to Morocco (GW 600) south of 27 deg 40' N, and events in
  the Western Sahara area that fall in no member State's admin-1 unit, are excluded from every country's count.
- Events whose point falls in an undetermined area (Halaib triangle, Bir Tawil, Ilemi area) belong to no country
  and are excluded the same way. Each exclusion is reported as a warning with its count.
- Admin-1 attribution uses the CHIRPS v3 zone grid (OCHA COD-AB admin 1 clipped to the UN polygons), for events
  located to admin 1 or better (where_prec <= 4) whose cell lies in the coded country. Events located only to the
  country (where_prec >= 6) or at a point outside the coded country's units count at country level only.
"""
import hashlib
import json
from calendar import monthrange
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.config import get_settings
from app.registry.countries import COUNTRIES

API = "https://ucdpapi.pcr.uu.se/api/gedevents/{version}"
DOCS = "https://ucdp.uu.se/apidocs/"
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0); cite the publications listed on https://ucdp.uu.se/downloads/"
CITATION_GED = ("Davies, S., T. Pettersson and M. Oberg (2026). Organized violence 1989-2025, and violent political "
                "protests. Journal of Peace Research. Sundberg, R. and E. Melander (2013). Introducing the UCDP "
                "Georeferenced Event Dataset. Journal of Peace Research 50(4).")
CITATION_CANDIDATE = ("Hegre, H., M. Croicu, K. Eck and S. Hogbladh (2020). Introducing the UCDP Candidate Events "
                      "Dataset. Research & Politics.")
FIRST_YEAR = 2010
CHUNK_YEARS = 4  # about 15,000 African events a year; four years hold about 60,000 compact events in memory
PAGE_SIZE = 1000
FALLBACK_PAGE_SIZE = 100  # the documented examples use 100; used if the API refuses PAGE_SIZE
MAX_PAGES = 700  # a run never makes more requests than this (quota: 5,000 a day, errors included)
# A bundle with events in fewer member States than this is refused: real UCDP data for Africa has events in about
# 30 member States in any four-year window and in 15 or more in any month. The first load of 2026-12-16, during
# UCDP's API maintenance, returned events for 3 member States only, and was stored as zeros for the others.
MIN_COUNTRIES_WITH_EVENTS = {"ged": 15, "candidate": 8}

# Gleditsch-Ward country codes of the 54 ECA member States (UCDP's country_id).
GW = {
    "CPV": 402, "STP": 403, "GNB": 404, "GNQ": 411, "GMB": 420, "MLI": 432, "SEN": 433, "BEN": 434, "MRT": 435,
    "NER": 436, "CIV": 437, "GIN": 438, "BFA": 439, "LBR": 450, "SLE": 451, "GHA": 452, "TGO": 461, "CMR": 471,
    "NGA": 475, "GAB": 481, "CAF": 482, "TCD": 483, "COG": 484, "COD": 490, "UGA": 500, "KEN": 501, "TZA": 510,
    "BDI": 516, "RWA": 517, "SOM": 520, "DJI": 522, "ETH": 530, "ERI": 531, "AGO": 540, "MOZ": 541, "ZMB": 551,
    "ZWE": 552, "MWI": 553, "ZAF": 560, "NAM": 565, "LSO": 570, "BWA": 571, "SWZ": 572, "MDG": 580, "COM": 581,
    "MUS": 590, "SYC": 591, "MAR": 600, "DZA": 615, "TUN": 616, "LBY": 620, "SDN": 625, "SSD": 626, "EGY": 651,
}
ISO3_OF = {v: k for k, v in GW.items()}
MOROCCO_SOUTH_LIMIT = 27 + 40 / 60  # 27 deg 40' N: the Morocco - Western Sahara line
# Areas outside every member State's admin-1 units (zone 0 on the UN-clipped grid), by bounding box:
# (name, south, north, west, east). Inside a box, only zone-0 cells are excluded.
NO_COUNTRY_AREAS = [
    ("Western Sahara", 20.7, MOROCCO_SOUTH_LIMIT, -17.2, -8.6),
    ("Halaib triangle (undetermined)", 21.9, 23.2, 34.9, 36.9),
    ("Bir Tawil (undetermined)", 21.7, 22.25, 33.15, 34.2),
    ("Ilemi area (undetermined)", 4.55, 5.05, 34.35, 35.55),
]
TYPES = {1: "state_based", 2: "non_state", 3: "one_sided"}
FIELDS = ["id", "date_start", "date_end", "date_prec", "where_prec", "latitude", "longitude", "country_id",
          "type_of_violence", "best", "low", "high", "deaths_civilians", "code_status"]
INDICATORS = {"conflict_events": ("events", "number of events with date_end in the month"),
              "conflict_fatalities": ("deaths", "sum of UCDP best estimates of deaths over those events")}

assert len(GW) == 54 and set(GW) == {c[0] for c in COUNTRIES}, "GW codes must cover exactly the 54 member States"


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def month_end(y: int, m: int) -> date:
    return date(y, m, monthrange(y, m)[1])


def _int(v):
    if v is None or v == "":
        return None
    return int(float(v))


@register
class UcdpGed:
    dataset_id = "ucdp-ged"
    scope_kind = "AFRICA"
    # 1.1.0: one request per country, and a plausibility check per bundle
    # 1.2.0: every admin-1 unit with an event (admin1_units), not each month's ten with most deaths (admin1_top)
    method_version = "ucdp-ged/1.2.0"
    max_catch_up_runs = 6  # first load: 2010-2025 in four runs, then the Candidate months

    def __init__(self, today: date | None = None, stored: dict[int, str] | None = None):
        self.today = today  # tests pin the date and the stored state; production reads both
        self._stored = stored
        self._stable: tuple[str, int] | None = None

    # ------------------------------------------------------------------ state
    def stored_years(self) -> dict[int, str]:
        """{year: GED version} for years stored from a yearly release by this method version (Candidate years
        excluded). Years stored by an earlier method version count as missing, so they are reloaded."""
        if self._stored is not None:
            return self._stored
        try:
            from sqlalchemy import select

            from app.db import session_scope
            from app.models import Observation
            with session_scope() as s:  # one country stands for all: every run writes all 54
                rows = s.execute(select(Observation.period_start, Observation.attrs).where(
                    Observation.dataset_id == self.dataset_id, Observation.indicator_id == "conflict_events",
                    Observation.iso3 == "NGA", Observation.method_version == self.method_version)).all()
        except Exception:  # noqa: BLE001  (no database: behave as a first load)
            return {}
        out: dict[int, str] = {}
        for start, attrs in rows:
            a = attrs or {}
            if a.get("release_kind") == "ged" and a.get("ucdp_version"):
                out.setdefault(start.year, a["ucdp_version"])
        return out

    def missing_years(self, version: str, last_year: int) -> list[int]:
        stored = self.stored_years()
        return [y for y in range(FIRST_YEAR, last_year + 1) if stored.get(y) != version]

    def more_to_load(self) -> bool:
        try:
            version, last = self.stable_release()
        except AcquisitionError:
            return False
        return bool(self.missing_years(version, last))

    # ------------------------------------------------------------------ API
    def _token(self) -> str:
        token = get_settings().ucdp_token
        if not token:
            raise AcquisitionError("The UCDP API needs an access token and FSH_UCDP_TOKEN is not set",
                                   "Set FSH_UCDP_TOKEN on the API host (Render environment). Tokens are issued by "
                                   "UCDP on request: see " + DOCS)
        return token

    def _get(self, version: str, params: dict) -> dict | None:
        """One page, or None when the API does not know this version (any 4xx/5xx other than auth or quota)."""
        try:
            got = fetch(API.format(version=version), params=params, use_cache=False,
                        headers={"x-ucdp-access-token": self._token(), "Accept": "application/json"})
        except AcquisitionError as e:
            if e.quota or e.status in (401, 403) or e.status is None:
                if e.status in (401, 403) and not e.quota:
                    e.next_step = "Check FSH_UCDP_TOKEN on the API host; UCDP may have revoked or replaced it."
                raise
            return None
        try:
            body = json.loads(got.content)
        except ValueError:
            raise AcquisitionError("The UCDP API did not answer with data (maintenance page?)",
                                   "Retry later; the status is shown on " + DOCS) from None
        if not isinstance(body, dict) or "Result" not in body:
            raise AcquisitionError("Unexpected UCDP API response (no 'Result')", "Inspect the API response; see " + DOCS)
        return body

    def _events(self, version: str, start: date, end: date, budget: list[int],
                known: bool = False) -> tuple[list[list], int] | None:
        """Every event of a release with date_end in [start, end] in the 54 member States, as compact rows, asked
        one country at a time (the first load, which listed the 54 codes in one request during UCDP's API
        maintenance, came back with three countries' events and was stored as zeros for the others).
        None when the release does not exist; a country refused after the first is an error (partial release)."""
        rows: list[list] = []
        total = 0
        for i, code in enumerate(sorted(ISO3_OF)):
            got = self._events_country(version, code, start, end, budget, known or i > 0)
            if got is None:
                if i == 0:
                    return None
                raise AcquisitionError(f"UCDP {version} refused country {code} after answering for others",
                                       "Retry later; a partial release is never stored.")
            rows += got[0]
            total += got[1]
        return rows, total

    def _events_country(self, version: str, code: int, start: date, end: date, budget: list[int],
                        known: bool) -> tuple[list[list], int] | None:
        """One country's events of a release, every page. For a release known to exist (`known`), a refused first
        page is retried once with the documented page size."""
        base = {"Country": str(code), "StartDate": start.isoformat(), "EndDate": end.isoformat()}
        size = PAGE_SIZE
        if budget[0] <= 0:
            raise AcquisitionError(f"UCDP run would exceed {MAX_PAGES} requests",
                                   "Lower CHUNK_YEARS or raise MAX_PAGES deliberately (quota 5,000 a day).")
        budget[0] -= 1
        first = self._get(version, base | {"pagesize": size, "page": 0})
        if first is None and known:
            size = FALLBACK_PAGE_SIZE
            budget[0] -= 1
            first = self._get(version, base | {"pagesize": size, "page": 0})
        if first is None:
            return None
        pages = int(first.get("TotalPages") or 0)
        total = int(first.get("TotalCount") or 0)
        rows = [[e.get(f) for f in FIELDS] for e in first["Result"] or []]
        for page in range(1, pages):
            if budget[0] <= 0:
                raise AcquisitionError(f"UCDP run would exceed {MAX_PAGES} requests",
                                       "Lower CHUNK_YEARS or raise MAX_PAGES deliberately (quota 5,000 a day).")
            budget[0] -= 1
            body = self._get(version, base | {"pagesize": size, "page": page})
            if body is None:
                raise AcquisitionError(f"UCDP page {page} of {pages} for version {version} failed",
                                       "Retry later; the earlier pages are not stored.")
            rows += [[e.get(f) for f in FIELDS] for e in body["Result"] or []]
        if len(rows) < total:
            raise AcquisitionError(f"UCDP returned {len(rows)} of {total} events for version {version}, "
                                   f"country {code}", "Retry later; a partial release is never stored.")
        return rows, total

    @staticmethod
    def _plausible(rows: list[list], kind: str, version: str) -> None:
        """Refuse a bundle with events in too few member States (see MIN_COUNTRIES_WITH_EVENTS)."""
        ci = FIELDS.index("country_id")
        n = len({_int(r[ci]) for r in rows} & set(ISO3_OF))
        if n < MIN_COUNTRIES_WITH_EVENTS[kind]:
            raise AcquisitionError(
                f"UCDP {version} returned events for {n} of the 54 member States (at least "
                f"{MIN_COUNTRIES_WITH_EVENTS[kind]} expected): implausible, nothing stored",
                "The API may be degraded (see its status on " + DOCS + "); retry later.")

    def stable_release(self) -> tuple[str, int]:
        """(latest yearly GED version, last year it covers), found by asking for one event."""
        if self._stable:
            return self._stable
        today = self.today or date.today()
        for y in (today.year, today.year - 1, today.year - 2):
            version = f"{y % 100}.1"
            if self._get(version, {"pagesize": 1, "page": 0}) is not None:
                self._stable = (version, y - 1)
                return self._stable
        raise AcquisitionError("No yearly UCDP GED release answered (tried the last three)",
                               "Retry later; the API status is shown on " + DOCS)

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one filtered request covers all 54 member States)",
                                   "Use --country AFRICA")
        self._token()
        today = self.today or date.today()
        version, last = self.stable_release()
        missing = self.missing_years(version, last)
        budget = [MAX_PAGES]
        releases, events = [], []
        if missing:
            years = [missing[0]]  # consecutive missing years only: a bundle's months all get rows
            while len(years) < CHUNK_YEARS and years[-1] + 1 in missing:
                years.append(years[-1] + 1)
            got = self._events(version, date(years[0], 1, 1), date(years[-1], 12, 31), budget, known=True)
            if got is None:
                raise AcquisitionError(f"UCDP GED {version} stopped answering (or refused page size "
                                       f"{FALLBACK_PAGE_SIZE})", "Retry later; see " + DOCS)
            rows, total = got
            self._plausible(rows, "ged", version)
            releases.append({"version": version, "kind": "ged", "first": f"{years[0]}-01", "last": f"{years[-1]}-12",
                             "events": len(rows), "total_count": total})
            events += [r + [version] for r in rows]
            label = f"UCDP GED {version}, {years[0]}-{years[-1]}"
        else:
            for y in range(last + 1, today.year + 1):
                yy = y % 100
                covered = 0
                for mm in (12, 9, 6, 3):  # latest quarterly release of the year (cumulative from January)
                    if y == today.year and mm >= today.month:
                        continue
                    v = f"{yy}.01.{yy}.{mm:02d}"
                    got = self._events(v, date(y, 1, 1), month_end(y, mm), budget)
                    if got is not None:
                        self._plausible(got[0], "candidate", v)
                        releases.append({"version": v, "kind": "candidate", "first": f"{y}-01",
                                         "last": f"{y}-{mm:02d}", "events": len(got[0]), "total_count": got[1]})
                        events += [r + [v] for r in got[0]]
                        covered = mm
                        break
                for m in range(covered + 1, 13):  # then each later monthly release, until one is missing
                    if y == today.year and m >= today.month:
                        break
                    v = f"{yy}.0.{m}"
                    got = self._events(v, date(y, m, 1), month_end(y, m), budget)
                    if got is None:
                        break
                    self._plausible(got[0], "candidate", v)
                    releases.append({"version": v, "kind": "candidate", "first": f"{y}-{m:02d}",
                                     "last": f"{y}-{m:02d}", "events": len(got[0]), "total_count": got[1]})
                    events += [r + [v] for r in got[0]]
            if not releases:
                raise AcquisitionError(f"No UCDP Candidate release found after GED {version}",
                                       "Nothing new to load; retry after UCDP's next monthly release.",
                                       unavailable=True)
            label = "UCDP Candidate " + ", ".join(r["version"] for r in releases) + f" (after GED {version})"
        payload = {"fields": FIELDS + ["release"], "releases": releases, "events": events}
        return Acquired(
            content=json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(),
            source_url=API.format(version=releases[0]["version"]), content_type="application/json",
            release_label=label, provider_modified_at=None, license=LICENCE,
            provider_metadata={"dataset_page": "https://ucdp.uu.se/downloads/", "api_docs": DOCS,
                               "dataset_source": "Uppsala Conflict Data Program (UCDP), Uppsala University",
                               "citation": CITATION_GED + (" " + CITATION_CANDIDATE if not missing else ""),
                               "releases": releases, "requests": MAX_PAGES - budget[0],
                               "country_filter": "Gleditsch-Ward codes of the 54 member States"},
            suffix=".json")

    # ------------------------------------------------------------------ parse
    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            payload = json.loads(content)
            fields, releases, events = payload["fields"], payload["releases"], payload["events"]
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"UCDP bundle unreadable: {e}")
        missing = [f for f in FIELDS if f not in fields]
        if missing:
            return ParseResult([], [], structural_error=f"UCDP schema change, missing {missing}")
        idx = {f: i for i, f in enumerate(fields)}
        from app.adapters.chirps3 import GRID, load_units
        units = load_units()
        zones, by_idx = units["zones"], units["by_idx"]

        def zone(lat, lon) -> int | None:
            r = int((GRID["north"] - lat) / GRID["res"])
            c = int((lon - GRID["west"]) / GRID["res"])
            if 0 <= r < zones.shape[0] and 0 <= c < zones.shape[1]:
                return int(zones[r, c])
            return None

        # months covered by this bundle: every member State gets a row for each (zero if no event)
        months: dict[tuple[int, int], dict] = {}
        for rel in releases:
            (y0, m0), (y1, m1) = (tuple(map(int, rel[k].split("-"))) for k in ("first", "last"))
            y, m = y0, m0
            while (y, m) <= (y1, m1):
                months[(y, m)] = rel  # a later release for the same month replaces an earlier one
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        order = {r["version"]: i for i, r in enumerate(releases)}

        issues: list[Issue] = []
        latest: dict = {}  # event id -> row from the latest release that has it (monthly releases overlap)
        for row in events:
            eid = row[idx["id"]]
            prev = latest.get(eid)
            if prev is None or order.get(row[idx["release"]], -1) >= order.get(prev[idx["release"]], -1):
                latest[eid] = row

        agg: dict[tuple, dict] = {}
        excluded: dict[str, dict] = defaultdict(lambda: {"events": 0, "deaths": 0, "by_country": defaultdict(int)})
        for row in latest.values():
            ref = f"UCDP event {row[idx['id']]} ({row[idx['release']]})"
            try:
                end = date.fromisoformat(str(row[idx["date_end"]])[:10])
                cid = _int(row[idx["country_id"]])
                best = _int(row[idx["best"]]) or 0
                low, high = _int(row[idx["low"]]), _int(row[idx["high"]])
                civ = _int(row[idx["deaths_civilians"]]) or 0
                kind = _int(row[idx["type_of_violence"]])
                lat, lon = float(row[idx["latitude"]]), float(row[idx["longitude"]])
                where_prec, date_prec = _int(row[idx["where_prec"]]), _int(row[idx["date_prec"]])
            except (TypeError, ValueError) as e:
                issues.append(Issue("error", "invalid_event", f"unreadable field: {e}", ref))
                continue
            if best < 0 or (low is not None and low < 0) or (high is not None and high < 0):
                issues.append(Issue("error", "negative_deaths", f"best={best} low={low} high={high}", ref))
                continue
            iso3 = ISO3_OF.get(cid)
            if iso3 is None:
                issues.append(Issue("warning", "country_not_member", f"country_id {cid} is not a member State", ref))
                continue
            month = months.get((end.year, end.month))
            if month is None:
                continue  # date_end outside the months this bundle covers (cannot happen with UCDP's filters)
            z = zone(lat, lon)
            area = None
            if iso3 == "MAR" and lat < MOROCCO_SOUTH_LIMIT:
                area = "Western Sahara"
            elif z == 0 and (where_prec or 1) <= 3:  # a located point outside every member State's units
                area = next((n for n, s_, n_, w, e in NO_COUNTRY_AREAS if s_ <= lat <= n_ and w <= lon <= e), None)
            if area:
                x = excluded[area]
                x["events"] += 1
                x["deaths"] += best
                x["by_country"][iso3] += 1
                continue
            a = agg.setdefault((iso3, end.year, end.month), {
                "events": 0, "best": 0, "low": 0, "high": 0, "civilians": 0, "release": month["version"],
                "kind": month["kind"], "by_type": {t: {"events": 0, "deaths": 0} for t in TYPES.values()},
                "not_clear": 0, "wide_date": 0, "country_level": 0, "admin1": defaultdict(lambda: [0, 0])})
            a["events"] += 1
            a["best"] += best
            a["low"] += low if low is not None else best
            a["high"] += high if high is not None else best
            a["civilians"] += civ
            t = TYPES.get(kind)
            if t:
                a["by_type"][t]["events"] += 1
                a["by_type"][t]["deaths"] += best
            if str(row[idx["code_status"]] or "Clear") != "Clear":
                a["not_clear"] += 1
            if (date_prec or 1) >= 4:
                a["wide_date"] += 1
            if (where_prec or 1) >= 6:
                a["country_level"] += 1
            elif (where_prec or 1) <= 4 and z and by_idx[z]["iso3"] == iso3:
                u = a["admin1"][z]
                u[0] += 1
                u[1] += best

        for area, x in excluded.items():
            issues.append(Issue("warning", "excluded_no_country_area",
                                f"{x['events']} events ({x['deaths']} deaths) in {area} excluded from every "
                                f"member State's count (UN practice)", area,
                                {"events": x["events"], "deaths": x["deaths"], "coded_to": dict(x["by_country"])}))

        rows = []
        for (y, m), rel in sorted(months.items()):
            for iso3 in sorted(GW):
                a = agg.get((iso3, y, m))
                units_ = []
                if a:
                    ranked = sorted(a["admin1"].items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
                    units_ = [{"code": by_idx[z]["code"], "name": by_idx[z]["name"], "events": ev, "deaths": d}
                           for z, (ev, d) in ranked]
                excl = {area: x["by_country"][iso3] for area, x in excluded.items() if x["by_country"].get(iso3)}
                rows.append({"iso3": iso3, "year": y, "month": m, "release": rel["version"], "kind": rel["kind"],
                             "events": a["events"] if a else 0, "deaths": a["best"] if a else 0,
                             "low": a["low"] if a else 0, "high": a["high"] if a else 0,
                             "civilians": a["civilians"] if a else 0,
                             "by_type": a["by_type"] if a else {t: {"events": 0, "deaths": 0} for t in TYPES.values()},
                             "not_clear": a["not_clear"] if a else 0, "wide_date": a["wide_date"] if a else 0,
                             "country_level": a["country_level"] if a else 0, "admin1": units_,
                             "excluded": excl})
        return ParseResult(rows, issues, total_rows=len(events))

    # ------------------------------------------------------------------ harmonize
    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            start, end = date(r["year"], r["month"], 1), month_end(r["year"], r["month"])
            candidate = r["kind"] == "candidate"
            flags = ["candidate"] if candidate else []
            attrs = {"ucdp_version": r["release"], "release_kind": r["kind"], "deaths_low": r["low"],
                     "deaths_high": r["high"], "deaths_civilians": r["civilians"], "by_type": r["by_type"],
                     "events_not_clear": r["not_clear"], "events_month_or_wider_date": r["wide_date"],
                     "events_country_level_location": r["country_level"], "admin1_units": r["admin1"],
                     "excluded_no_country_area": r["excluded"] or None,
                     "admin1_boundaries": "OCHA COD-AB admin 1 clipped to UN polygons (CHIRPS v3 zone grid)"}
            for ind, (unit, how) in INDICATORS.items():
                v = r["events"] if ind == "conflict_events" else r["deaths"]
                out.append(dict(
                    record_key=_key(self.dataset_id, r["iso3"], start, ind),
                    source_record_id=f"{r['iso3']}/{start:%Y-%m}/{ind}",
                    original_provider="Uppsala Conflict Data Program (UCDP), Uppsala University",
                    upstream_key=f"ucdp:{r['iso3']}:{start:%Y-%m}:{ind}", indicator_id=ind,
                    evidence_type="observation", iso3=r["iso3"], geography_level="country",
                    geography_label=r["iso3"], original_value=v, original_unit=unit, value=v, unit=unit,
                    transformation=how + (" (UCDP Candidate, preliminary)" if candidate else ""),
                    period_start=start, period_end=end, availability="available", missing_reason=None,
                    validation_status="provisional", quality_flags=list(flags), method_version=self.method_version,
                    attrs=attrs))
        return out
