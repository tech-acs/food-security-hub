"""IPC acute food insecurity, national totals and areas, as the IPC publishes them on HDX (P04, CC0, no key).

Two CSV files cover every IPC country since 2021 (scope 'AFRICA'): national totals per analysis, situation and phase,
and the analysed areas. They are stored together as one release. The indicators are those of the Cadre Harmonisé
adapter: population analysed and people in Phase 3 or above, per country, situation and reference period.

- The Cadre Harmonisé countries are skipped: they come from `fsnwg-cadre-harmonise`, and IPC's copy gives other totals
  for some of their periods. The Central African Republic (IPC) is loaded; `app.services.acute_sources` decides which
  file is read for it.
- National totals are kept as published, with one exception: where phases 1 to 5 add up to clearly less than the
  population published as analysed (Sudan, June-September 2026: 8.3 of 47.5 million), their sum is the population
  analysed. The published number stays in `original_value`, with a warning. The area sums differ from them by a few percent in some
  analyses (attrs `areas_population`).
- First and second projections are both `projected`; attrs `projection` says which.
- A period analysed more than once keeps its latest analysis, unless that one covers under half the population of
  another analysis of the same period. An analysis posted twice keeps the version with the larger population.
- Countries also publish analyses of a small part of their area (Uganda: refugee-hosting areas beside the national
  analysis). One covering under half the largest population analysed in the country within a year of it is flagged
  `partial_area_coverage`.
- The files give no phase per area, only people by phase: areas carry no classification, and none is inferred.
  An area with a population and zeros in every phase was not analysed and is left out: it is not "0 people".
"""
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, CsvRecords, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
# in the Cadre Harmonisé file: never taken from the IPC copy
CH_COUNTRIES = frozenset("BEN BFA CIV CMR CPV GHA GIN GMB GNB LBR MLI MRT NER NGA SEN SLE TCD TGO".split())
HDX_API = "https://data.humdata.org/api/3/action"
PACKAGE = "global-acute-food-insecurity-country-data"
NATIONAL, AREAS = "ipc_global_national_long.csv", "ipc_global_area_wide.csv"
SITUATIONS = {"current": ("current", None), "first projection": ("projected", "first"),
              "second projection": ("projected", "second")}
PHASES = ("1", "2", "3", "4", "5")
NATIONAL_COLS = ("Date of analysis", "Country", "Validity period", "From", "To", "Phase", "Number")
AREA_COLS = ("Date of analysis", "Country", "Level 1", "Area") + tuple(
    c for s in SITUATIONS for c in (f"{s.capitalize()} from", f"{s.capitalize()} to", f"Population analyzed {s}",
                                    *(f"Phase {p} number {s}" for p in PHASES)))
PARTIAL_SHARE = 0.5
PHASES_TOLERANCE = 0.02  # phases 1 to 5 may differ from the population analysed by rounding
PARTIAL_WINDOW_DAYS = 365


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _num(v: str) -> float | None:
    return float(v) if v.strip() else None


def bundle(national: bytes, areas: bytes) -> bytes:
    """Both files in one archive with fixed dates: unchanged files give an identical release."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in ((NATIONAL, national), (AREAS, areas)):
            z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)
    return buf.getvalue()


@register
class IpcHdxAcute:
    dataset_id = "ipc-hdx-afi"
    method_version = "ipc-hdx-afi/1.0.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every IPC country)", "Use --country AFRICA")
        pkg = json.loads(fetch(f"{HDX_API}/package_show", params={"id": PACKAGE}, use_cache=False).content)["result"]
        res = {r["name"]: r for r in pkg["resources"]}
        if NATIONAL not in res or AREAS not in res:
            raise AcquisitionError(f"HDX package {PACKAGE} lacks {NATIONAL} or {AREAS}",
                                   "Inspect the package; the IPC may have renamed its files.")
        modified = max(res[n].get("last_modified") or "" for n in (NATIONAL, AREAS))
        return Acquired(content=bundle(fetch(res[NATIONAL]["url"]).content, fetch(res[AREAS]["url"]).content),
                        source_url=res[NATIONAL]["url"], content_type="application/zip",
                        release_label=f"{pkg['name']} / modified {modified}",
                        provider_modified_at=datetime.fromisoformat(modified) if modified else None,
                        license=pkg.get("license_title"),
                        provider_metadata={"package": pkg["name"], "files": {n: res[n]["url"] for n in (NATIONAL, AREAS)},
                                           "dataset_page": f"https://data.humdata.org/dataset/{pkg['name']}",
                                           "dataset_source": pkg.get("dataset_source")}, suffix=".zip")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                nat = CsvRecords(z.read(NATIONAL))
                areas = CsvRecords(z.read(AREAS), usecols=lambda c: c.lstrip("\ufeff") in AREA_COLS)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"IPC bundle unreadable: {e}")
        for name, rec, want in ((NATIONAL, nat, NATIONAL_COLS), (AREAS, areas, AREA_COLS)):
            missing = [c for c in want if c not in {x.lstrip("\ufeff") for x in rec.columns}]
            if missing:
                return ParseResult([], [], structural_error=f"Schema change in {name}: missing {missing}")
        issues: list[Issue] = []
        # analysis key -> versions; the rows of an analysis are its phases in sequence, and a phase seen again under
        # the same key starts another version (an analysis posted twice)
        versions: dict[tuple, list[dict]] = defaultdict(list)
        total = 0
        for line, r in nat:
            total += 1
            iso3 = r[next(c for c in r if c.lstrip("\ufeff") == "Country")].strip()
            if iso3 not in ISO3 or iso3 in CH_COUNTRIES:
                continue
            doa = next(v for c, v in r.items() if c.lstrip("\ufeff") == "Date of analysis").strip()
            try:
                situation = SITUATIONS[r["Validity period"].strip()]
                start, end = date.fromisoformat(r["From"]), date.fromisoformat(r["To"])
                analysed_on = datetime.strptime(doa, "%b %Y").date()
                n = _num(r["Number"])
                if end < start or (n is not None and n < 0):
                    raise ValueError(f"period {start} to {end}, number {n}")
            except (KeyError, ValueError) as e:
                issues.append(Issue("error", "invalid_value", f"{type(e).__name__}: {e}", f"{NATIONAL} line {line}"))
                continue
            vs = versions[(iso3, doa, r["Validity period"].strip(), start, end)]
            if not vs or r["Phase"] in vs[-1]["n"]:
                vs.append({"n": {}, "situation": situation, "analysed_on": analysed_on, "line": line})
            vs[-1]["n"][r["Phase"]] = n
        by_analysis = self._areas(areas, set(versions))
        rows = []
        for k, vs in versions.items():
            iso3, doa, _, start, end = k
            best = max(vs, key=lambda v: v["n"].get("all") or 0)
            n, ref = best["n"], f"{NATIONAL} line {best['line']}"
            if not n.get("all") or n.get("3+") is None:
                issues.append(Issue("error", "no_totals", f"{iso3} {doa} {start}: no population analysed or Phase 3+", ref))
                continue
            if n["3+"] > n["all"]:
                issues.append(Issue("error", "phase3plus_above_analysed", f"{iso3} {doa} {start}: {n['3+']:.0f} of "
                                                                          f"{n['all']:.0f}", ref))
                continue
            if all(n.get(p) is not None for p in PHASES) and abs(n["3"] + n["4"] + n["5"] - n["3+"]) > 0.01 * n["all"]:
                issues.append(Issue("warning", "phase_sum_differs",
                                    f"{iso3} {doa} {start}: phases 3 to 5 do not add up to Phase 3+ (kept as published)", ref))
            analysed, by_phase = n["all"], sum(n.get(p) or 0 for p in PHASES)
            if all(n.get(p) is not None for p in PHASES) and by_phase < (1 - PHASES_TOLERANCE) * n["all"]:
                # the country's total posted beside phases for a few areas: the people classified are those analysed
                analysed = by_phase
                issues.append(Issue("warning", "phases_below_analysed",
                                    f"{iso3} {doa} {start}: phases 1 to 5 add up to {by_phase:.0f} of the {n['all']:.0f} "
                                    "published as analysed; their sum is used as the population analysed", ref))
            smallest = min(v["n"].get("all") or 0 for v in vs)
            # versions of clearly different size: the area rows cannot be told apart
            found = by_analysis.get(k, []) if smallest >= 0.99 * n["all"] else []
            rows.append({"iso3": iso3, "cycle": doa, "analysed_on": best["analysed_on"], "start": start, "end": end,
                         "situation": best["situation"][0], "projection": best["situation"][1], "population": analysed, "population_published": n["all"],
                         "phase3plus": n["3+"], "phases": {p: n.get(p) for p in PHASES}, "areas": found})
        return ParseResult(rows, issues, total_rows=total)

    @staticmethod
    def _areas(records: CsvRecords, wanted: set[tuple]) -> dict[tuple, list[dict]]:
        out: dict[tuple, dict[tuple, dict]] = defaultdict(dict)  # one entry per area name: reposts repeat them
        for _, raw in records:
            r = {c.lstrip("\ufeff"): v for c, v in raw.items()}
            for s in SITUATIONS:
                a, b = r[f"{s.capitalize()} from"], r[f"{s.capitalize()} to"]
                if not a or not b:
                    continue
                k = (r["Country"].strip(), r["Date of analysis"].strip(), s, date.fromisoformat(a), date.fromisoformat(b))
                phases = [_num(r[f"Phase {p} number {s}"]) for p in PHASES]
                if k not in wanted or not any(phases):  # blank or all zero: a population, but nobody classified
                    continue
                adm1 = r["Level 1"].strip() or None
                name = r["Area"].strip() or adm1
                out[k][(adm1, name)] = {"adm1": adm1, "area": name, "pcode": None, "level": "area", "phase_class": None,
                                        "population": _num(r[f"Population analyzed {s}"]), "phases": phases}
        return {k: list(v.values()) for k, v in out.items()}

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        by_period, by_country = defaultdict(list), defaultdict(list)
        for r in rows:
            by_period[(r["iso3"], r["situation"], r["start"], r["end"])].append(r)
            by_country[r["iso3"]].append(r)
        out = []
        for (iso3, situation, start, end), rs in sorted(by_period.items()):
            largest = max(r["population"] for r in rs)
            r = max((x for x in rs if x["population"] >= PARTIAL_SHARE * largest),
                    key=lambda x: (x["analysed_on"], x["population"]))
            pop, p35 = r["population"], r["phase3plus"]
            near = max(x["population"] for x in by_country[iso3]
                       if abs((x["start"] - start).days) <= PARTIAL_WINDOW_DAYS)
            flags = ["partial_area_coverage"] if pop < PARTIAL_SHARE * near else []
            pkey, sid = f"{start:%Y-%m}..{end:%Y-%m}", f"{iso3}/{situation}/{start:%Y-%m}..{end:%Y-%m}/{r['cycle']}"
            attrs = {"classification_system": "IPC", "situation": situation, "projection": r["projection"],
                     "analysis_cycle": r["cycle"], "areas_analysed": len(r["areas"]) or None,
                     "areas_population": sum(a["population"] or 0 for a in r["areas"]) or None,
                     "earlier_cycles_for_period": len(rs) - 1, "aggregation": "national total as published by the IPC"}
            if pop != r["population_published"]:
                attrs |= {"population_published": r["population_published"],
                          "aggregation": "national total as published by the IPC; population analysed summed from phases 1 "
                                         "to 5, which cover fewer people than the total published beside them"}
            base = dict(original_provider=f"{iso3} IPC Technical Working Group (IPC Global Support Unit)",
                        evidence_type="consensus_classification" if situation == "current" else "projection", iso3=iso3,
                        geography_level="country", geography_label=iso3, period_start=start, period_end=end,
                        original_unit="persons", unit="persons", availability="available", validation_status="provisional",
                        quality_flags=flags, method_version=self.method_version, transformation="identity")
            out.append(dict(base, record_key=_key(self.dataset_id, iso3, situation, pkey, "analysed"),
                            source_record_id=f"{sid}/population", indicator_id="acute_fi_population_analysed",
                            upstream_key=f"acute_fi:{iso3}:{situation}:{pkey}:analysed", original_value=r["population_published"], value=pop,
                            attrs=attrs))
            out.append(dict(base, record_key=_key(self.dataset_id, iso3, situation, pkey, "phase3plus"),
                            source_record_id=f"{sid}/phase3plus", indicator_id="acute_fi_phase3plus",
                            upstream_key=f"acute_fi:{iso3}:{situation}:{pkey}:phase3plus", original_value=p35, value=p35,
                            represented_population=pop,
                            denominator={"population_analysed": pop, "basis": "population of the areas analysed"},
                            attrs=attrs | {"phases": {f"phase{p}": v for p, v in r["phases"].items()},
                                           "share_phase3plus_pct": round(100 * p35 / pop, 1), "areas": r["areas"]}))
        return out
