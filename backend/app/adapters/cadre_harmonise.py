"""Cadre Harmonisé results for West and Central Africa (P04), as consolidated by the FSNWG on HDX (CC BY).

One XLSX covers every CH country since 2014 (and the IPC analyses of the Central African Republic). Rows are
analysed areas (admin 1, 2 or 3, plus camps and other special areas) per analysis cycle ("exercise") and
situation: `current`, or `projected` for a later reference period. Each cycle re-projects periods analysed
before, and the file keeps the older figures.

What the Hub stores, per country x situation x reference period (scope 'AFRICA', one file):
- `acute_fi_population_analysed`: sum of the population of the areas analysed
- `acute_fi_phase3plus`: sum of the population in Phase 3 to 5 (the file's `phase35`), with phases 1-5 in attrs
taken from the most recent cycle that analysed that period. The record key leaves the cycle out, so when a later
cycle re-analyses a period the pipeline records a revision and keeps the earlier figure in its history.

These are totals computed by the Hub over the areas analysed, not a national population: the population analysed
is stored alongside, and an analysis covering much less population than the country's other analyses is flagged
`partial_area_coverage`. Area-level rows are not stored as observations: some areas carry neither a code nor a
unique name, so they have no stable identity across releases. Since method 1.1.0 each analysis keeps its areas as
published (names, P-codes, official area phase, population by phase) in the Phase 3+ record's attributes, for an
area table. The file publishes no area boundaries, so areas are never mapped.
"""
import hashlib
import io
import json
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime
from statistics import median

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
HDX_API = "https://data.humdata.org/api/3/action"
PACKAGE = "cadre-harmonise"
REQUIRED = ["adm0_pcod3", "adm1_name", "adm1_5_name", "adm2_name", "adm2_5_name", "adm3_name", "exercise_code",
            "exercise_label", "exercise_year", "chtype", "reference_code", "reference_label", "reference_year",
            "population", "phase_class", "phase1", "phase2", "phase3", "phase4", "phase5", "phase35",
            "usethisperiod"]
PHASES = ("phase1", "phase2", "phase3", "phase4", "phase5")
# Area identity, finest level first (the file's own names and P-codes; it publishes no boundaries).
AREA_LEVELS = (("adm3", "adm3_name", "adm3_pcod2"), ("adm2_5", "adm2_5_name", "adm2_5_pcod2"),
               ("adm2", "adm2_name", "adm2_pcod2"), ("adm1_5", "adm1_5_name", "adm1_5_pcod2"),
               ("adm1", "adm1_name", "adm1_pcod2"))
OPTIONAL = ["adm1_pcod2", "adm1_5_pcod2", "adm2_pcod2", "adm2_5_pcod2", "adm3_pcod2"]
# Countries whose rows in this file are IPC analyses rather than Cadre Harmonisé (the file is named for them).
IPC_COUNTRIES = {"CAF"}
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"), start=1)}
PARTIAL_SHARE = 0.5  # flag an analysis covering under half the median population analysed for that country


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def reference_period(label: str, year: int) -> tuple[date, date]:
    """'Jun-Aug' + 2026 -> 2026-06-01 .. 2026-08-31. Periods that cross a year end ('Oct-Feb') end the next year."""
    a, b = (x.strip()[:3].lower() for x in str(label).split("-", 1))
    m1, m2 = MONTHS[a], MONTHS[b]
    y2 = year + 1 if m2 < m1 else year
    return date(year, m1, 1), date(y2, m2, monthrange(y2, m2)[1])


def _num(v) -> float | None:
    if v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip()):
        return None
    return float(v)


@register
class FsnwgCadreHarmonise:
    dataset_id = "fsnwg-cadre-harmonise"
    method_version = "fsnwg-ch/1.1.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one file covers every CH country)", "Use --country AFRICA")
        pkg = json.loads(fetch(f"{HDX_API}/package_show", params={"id": PACKAGE}, use_cache=False).content)["result"]
        xlsx = [r for r in pkg["resources"] if (r.get("format") or "").upper() == "XLSX"]
        if not xlsx:
            raise AcquisitionError(f"HDX package {PACKAGE} has no XLSX resource",
                                   "Inspect the package; the FSNWG may have changed the file format.")
        res = max(xlsx, key=lambda r: r.get("last_modified") or "")
        got = fetch(res["url"])
        return Acquired(content=got.content, source_url=res["url"], content_type=got.headers.get("content-type"),
                        release_label=f"{pkg['name']} / {res['name']} / modified {res.get('last_modified')}",
                        provider_modified_at=datetime.fromisoformat(res["last_modified"]) if res.get("last_modified") else None,
                        license=pkg.get("license_title"),
                        provider_metadata={"package": pkg["name"], "resource_id": res["id"],
                                           "dataset_page": f"https://data.humdata.org/dataset/{pkg['name']}",
                                           "dataset_source": pkg.get("dataset_source"),
                                           "publisher": (pkg.get("organization") or {}).get("title")},
                        suffix=".xlsx")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        from openpyxl import load_workbook
        # Streamed row by row (openpyxl read-only) and reduced to the fields the totals need: a DataFrame of the
        # whole 61-column sheet needs several hundred MB, more than the API instance has to spare.
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            it = wb.worksheets[0].iter_rows(values_only=True)
            header = [str(h).strip() if h is not None else "" for h in next(it)]
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"XLSX unreadable: {e}")
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            wb.close()
            return ParseResult([], [], structural_error=f"Schema change: missing {missing}")
        col = {c: header.index(c) for c in REQUIRED + [c for c in OPTIONAL if c in header]}
        rows, issues, total = [], [], 0
        outside, phase35_fixed, phase_sum_off = set(), 0, 0
        shared: dict = {}  # one object per distinct label or period, so 40,000 rows do not each hold copies

        def one(v):
            return shared.setdefault(v, v)

        for i, values in enumerate(it, start=2):
            if not any(v is not None for v in values):
                continue
            total += 1
            r = {c: values[j] if j < len(values) else None for c, j in col.items()}
            iso3 = str(r["adm0_pcod3"] or "").strip().upper()
            if iso3 not in ISO3:
                outside.add(iso3)
                continue
            situation = str(r["chtype"] or "").strip().lower()
            if situation not in ("current", "projected"):
                issues.append(Issue("error", "invalid_situation", f"chtype '{r['chtype']}'", f"line {i}"))
                continue
            try:
                ex_year, ex_code = int(r["exercise_year"]), int(r["exercise_code"])
                ref_year = int(r["reference_year"])
                start, end = reference_period(r["reference_label"], ref_year)
                pop = _num(r["population"])
                phases = [_num(r[p]) for p in PHASES]
                p35 = _num(r["phase35"])
                pclass = _num(r["phase_class"])
            except (TypeError, ValueError, KeyError) as e:
                issues.append(Issue("error", "invalid_value", f"{type(e).__name__}: {e}", f"line {i}"))
                continue
            if any(v is not None and v < 0 for v in [pop, p35, *phases]):
                issues.append(Issue("error", "negative_value", "negative population", f"line {i}"))
                continue
            parts = phases[2:]
            if all(v is not None for v in parts) and (p35 is None or abs(p35 - sum(parts)) > 1):
                phase35_fixed += p35 is not None
                p35 = sum(parts)
            if pop is not None and all(v is not None for v in phases) and abs(sum(phases) - pop) > max(1.0, 0.01 * pop):
                phase_sum_off += 1
            adm1 = str(r["adm1_name"]).strip() if _present(r["adm1_name"]) else None
            level, name, pcode = next(((lv, str(r[n]).strip(), str(r.get(pc) or "").strip() or None)
                                       for lv, n, pc in AREA_LEVELS if _present(r.get(n))), (None, None, None))
            rows.append({"iso3": one(iso3), "situation": one(situation), "ex_year": ex_year, "ex_code": ex_code,
                         "ex_label": one(str(r["exercise_label"]).strip()), "ref_year": ref_year,
                         "ref_label": one(str(r["reference_label"]).strip()), "start": one(start), "end": one(end),
                         "population": pop, "phase35": p35, "phase_class": pclass, "phases": phases,
                         # a whole-region row: admin 1 named and nothing below it
                         "whole_adm1": adm1 is not None and not any(
                             _present(r[c]) for c in ("adm1_5_name", "adm2_name", "adm2_5_name", "adm3_name")),
                         "adm1": one(adm1), "area": name, "pcode": pcode, "level": one(level)})
        wb.close()
        if outside:
            issues.append(Issue("warning", "outside_scope", f"rows for {sorted(outside)} skipped (not ECA members "
                                                            "or no country code)", None))
        if phase35_fixed:
            issues.append(Issue("warning", "phase35_recomputed",
                                f"{phase35_fixed} rows: phase35 differed from phase3+phase4+phase5; the sum is used",
                                None))
        if phase_sum_off:
            issues.append(Issue("warning", "phase_sum_differs",
                                f"{phase_sum_off} rows: phases 1-5 do not add up to the population (kept as published)",
                                None))
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        # One analysis per country x situation x reference period: the most recent cycle that analysed it. The
        # period comes from its label and year, not `reference_code`, which the file sometimes gets wrong.
        by_period: dict[tuple, dict[tuple, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for r in rows:
            by_period[(r["iso3"], r["situation"], r["start"], r["end"])][(r["ex_year"], r["ex_code"])].append(r)
        chosen = {k: max(v.items()) for k, v in by_period.items()}  # (exercise, rows) of the latest cycle
        # Typical population analysed per country, to flag analyses that cover only part of it.
        pops = defaultdict(list)
        for (iso3, *_), (_, rs) in chosen.items():
            pops[iso3].append(sum(r["population"] or 0 for r in rs))
        typical = {iso3: median(v) for iso3, v in pops.items()}

        out = []
        for (iso3, situation, start, end), ((ex_year, ex_code), rs) in sorted(chosen.items()):
            first = rs[0]
            n_missing = sum(r["population"] is None for r in rs)
            pop = sum(r["population"] or 0 for r in rs)
            phases = {p: sum(r["phases"][k] or 0 for r in rs) for k, p in enumerate(PHASES)}
            p35 = sum(r["phase35"] or 0 for r in rs)
            areas_by_phase = defaultdict(int)
            for r in rs:
                if r["phase_class"] is not None:
                    areas_by_phase[str(int(r["phase_class"]))] += 1
            # a whole-region row next to rows inside the same region may count people twice
            levels = defaultdict(set)
            for r in rs:
                levels[r["adm1"]].add("whole" if r["whole_adm1"] else "part")
            flags = []
            if any(len(v) > 1 for v in levels.values()):
                flags.append("possible_area_overlap")
            if typical.get(iso3) and pop < PARTIAL_SHARE * typical[iso3]:
                flags.append("partial_area_coverage")
            if n_missing:
                flags.append("areas_without_population")
            older = len(by_period[(iso3, situation, start, end)]) - 1
            system = "IPC" if iso3 in IPC_COUNTRIES else "Cadre Harmonisé"
            cycle = f"{first['ex_label']} {ex_year}"
            period = f"{first['ref_label']} {first['ref_year']}"
            pkey = f"{start:%Y-%m}..{end:%Y-%m}"
            attrs = {"classification_system": system, "situation": situation, "analysis_cycle": cycle,
                     "exercise_year": ex_year, "exercise_code": ex_code, "reference_label": first["ref_label"],
                     "areas_analysed": len(rs), "areas_without_population": n_missing,
                     "areas_by_phase": dict(sorted(areas_by_phase.items())),
                     "earlier_cycles_for_period": older,
                     "aggregation": "sum over the areas analysed in this cycle (computed by the Hub)"}
            ev = "consensus_classification" if situation == "current" else "projection"
            provider = (f"Central African Republic IPC Technical Working Group (via FSNWG West and Central Africa)"
                        if system == "IPC" else
                        f"{iso3} Cadre Harmonisé national analysis cell, CILSS (consolidated by FSNWG West and Central "
                        f"Africa)")
            base = dict(original_provider=provider, evidence_type=ev, iso3=iso3, geography_level="country",
                        geography_label=iso3, period_start=start, period_end=end,
                        validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                        transformation=f"sum over {len(rs)} analysed areas of the {cycle} cycle ({situation})")
            empty = pop == 0
            sid = f"{iso3}/{situation}/{period}/{cycle}"
            out.append(dict(base, record_key=_key(self.dataset_id, iso3, situation, pkey, "analysed"),
                            source_record_id=f"{sid}/population", indicator_id="acute_fi_population_analysed",
                            upstream_key=f"acute_fi:{iso3}:{situation}:{pkey}:analysed",
                            original_value=None if empty else pop, original_unit="persons",
                            value=None if empty else pop, unit="persons",
                            availability="missing" if empty else "available",
                            missing_reason="No population reported for the areas analysed" if empty else None,
                            attrs=attrs))
            out.append(dict(base, record_key=_key(self.dataset_id, iso3, situation, pkey, "phase3plus"),
                            source_record_id=f"{sid}/phase35", indicator_id="acute_fi_phase3plus",
                            upstream_key=f"acute_fi:{iso3}:{situation}:{pkey}:phase3plus",
                            original_value=None if empty else p35, original_unit="persons",
                            value=None if empty else p35, unit="persons",
                            represented_population=None if empty else pop,
                            denominator=None if empty else {"population_analysed": pop,
                                                            "basis": "population of the areas analysed"},
                            availability="missing" if empty else "available",
                            missing_reason="No population reported for the areas analysed" if empty else None,
                            attrs=attrs | {"phases": phases,
                                           "share_phase3plus_pct": round(100 * p35 / pop, 1) if pop else None,
                                           "areas": [_area(r) for r in rs]}))
        return out


def _area(r: dict) -> dict:
    """One analysed area as published: its official phase classification and population by phase."""
    return {"adm1": r["adm1"], "area": r["area"], "pcode": r["pcode"], "level": r["level"],
            "phase_class": int(r["phase_class"]) if r["phase_class"] is not None else None,
            "population": r["population"], "phases": r["phases"]}


def _present(v) -> bool:
    return v is not None and not (isinstance(v, float) and v != v) and str(v).strip() != ""
