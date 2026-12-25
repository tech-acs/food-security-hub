"""FEWS NET acute food insecurity: phase maps and population ranges (P02, CC BY through HDX, no key).

FEWS NET is an analyst's own assessment, IPC-compatible but not the Cadre Harmonisé or IPC consensus. Both datasets have
their own indicators, so no CH/IPC series, map, median or product can pick them up, and evidence types that are never
`consensus_classification`.

`fewsnet-hdx-classification`: HDX lists one package per country; its GeoJSON holds zones dissolved by phase for three
scenarios (CS current, ML1 near term, ML2 medium term). One observation per country, scenario and reporting month: the
highest phase mapped, with the shapes in attrs.
- Shapes are rounded to the page's map grid (0.2 px, 0.02 degree, the tolerance of the country fills). Neighbouring
  zones share their vertices, so rounding keeps their edges together. The page clips them to the UN country outline.
- Camps and settlements are points (or small areas) of their own; parks and unmapped zones carry no phase.
- `is_allowing_for_assistance` is FEWS NET's "!": the phase would likely be at least one worse without assistance.
- Packages whose analysis is over 24 months old are skipped (Liberia and Sierra Leone 2016-17, Rwanda 2023).

`fewsnet-population-estimates`: people in Phase 3 or above per month as a published range, current and most likely. The
value is the lower end, as in the file; the range is in `uncertainty`. An open range (">= 15 million", or 9,999,999,999)
has no upper end. FEWS NET's all-country download lags by two months, so the per-country files are read.
"""
import csv
import hashlib
import io
import json
import re
import zipfile
import zlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.registry.countries import COUNTRIES

ISO3 = {c[0] for c in COUNTRIES}
HDX_API = "https://data.humdata.org/api/3/action"
LICENSE = "CC BY 4.0 (FEWS NET, via HDX)"
MAX_AGE = timedelta(days=731)
MAX_FAILED = 3  # countries whose file could not be read, before the whole run is refused
SCENARIOS = {"CS": "current", "ML1": "near_term", "ML2": "medium_term"}
LON0, LAT1, PX = -26.0, 38.5, 10.0  # the projection of frontend/lib/geo/africa.json
GRID = 5  # grid steps per px: 0.2 px
OPEN_ENDED = 9_000_000_000


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _packages(query: str) -> list[dict]:
    r = fetch(f"{HDX_API}/package_search", params={"q": query, "fq": "organization:fewsnet", "rows": 500}, use_cache=False)
    return json.loads(r.content)["result"]["results"]


def _iso3(pkg: dict) -> str | None:
    g = pkg.get("groups") or []
    iso = g[0]["name"].upper() if len(g) == 1 else None
    return iso if iso in ISO3 else None


def _bundle(wanted: dict[str, str]) -> bytes:
    """The files {name: url} in one archive with fixed dates, and a manifest naming the ones that failed."""
    def get(item: tuple[str, str]) -> tuple[str, bytes | None]:
        try:
            return item[0], zlib.compress(fetch(item[1], use_cache=False).content)  # held until its turn
        except AcquisitionError:
            return item[0], None

    failed, buf = [], io.BytesIO()
    # the data warehouse builds each file on request (up to 80 s for Mozambique's map)
    with zipfile.ZipFile(buf, "w") as z, ThreadPoolExecutor(3) as pool:
        for name, body in pool.map(get, sorted(wanted.items())):
            if body is None:
                failed.append(name)
                continue
            z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), zlib.decompress(body), zipfile.ZIP_DEFLATED)
        if len(failed) > MAX_FAILED or len(failed) == len(wanted):
            raise AcquisitionError(f"FEWS NET: {len(failed)} of {len(wanted)} files failed: {sorted(failed)[:5]}",
                                   "FEWS NET's data warehouse (fdw.fews.net) may be down; the next run retries.")
        z.writestr(zipfile.ZipInfo("manifest.json", (2020, 1, 1, 0, 0, 0)),
                   json.dumps({"files": dict(sorted(wanted.items())), "failed": sorted(failed)}, sort_keys=True))
    return buf.getvalue()


def _acquired(content: bytes, label: str) -> Acquired:
    return Acquired(content=content, source_url="https://data.humdata.org/organization/fewsnet",
                    content_type="application/zip", release_label=label, provider_modified_at=None, license=LICENSE,
                    provider_metadata={"files_from": "https://fdw.fews.net/api/"}, suffix=".zip")


def _open(content: bytes) -> tuple[zipfile.ZipFile, list[Issue]]:
    z = zipfile.ZipFile(io.BytesIO(content))
    man = json.loads(z.read("manifest.json"))
    return z, [Issue("warning", "file_unavailable", f"{n} could not be downloaded; earlier figures are kept", n)
               for n in man["failed"]]


def features(raw: bytes) -> Iterator[dict]:
    """The features of a GeoJSON file, decoded one at a time: Mozambique's 11 MB as one object needs about ten times
    that, and the production API has little memory to spare."""
    text = raw.decode("utf-8-sig")
    start = re.search(r'"features"\s*:\s*\[', text)
    if not start:
        raise ValueError("no features")
    decoder, gap, i = json.JSONDecoder(), re.compile(r"[\s,]*"), start.end()
    while True:
        i = gap.match(text, i).end()
        if text[i:i + 1] == "]":
            return
        f, i = decoder.raw_decode(text, i)
        yield f


def ring_path(ring: list) -> str:
    """One ring on the map grid, without repeated or collinear points; "" when it vanishes."""
    pts: list[tuple[int, int]] = []
    for lon, lat, *_ in ring:
        p = (round((lon - LON0) * PX * GRID), round((LAT1 - lat) * PX * GRID))
        if pts and p == pts[-1]:
            continue
        while len(pts) > 1 and ((pts[-1][0] - pts[-2][0]) * (p[1] - pts[-1][1])
                                == (pts[-1][1] - pts[-2][1]) * (p[0] - pts[-1][0])):
            pts.pop()
        if not pts or p != pts[-1]:
            pts.append(p)
    if len(pts) < 4:
        return ""
    return "M" + "L".join(f"{x / GRID:g},{y / GRID:g}" for x, y in pts[:-1]) + "Z"


def shape_of(geometry: dict) -> tuple[str, list[list[float]]]:
    """(path of the polygons, points) of a GeoJSON geometry in map pixels."""
    kind, c = geometry["type"], geometry["coordinates"]
    if kind in ("Point", "MultiPoint"):
        return "", [[round((x - LON0) * PX, 2), round((LAT1 - y) * PX, 2)] for x, y, *_ in ([c] if kind == "Point" else c)]
    if kind not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"geometry {kind}")
    return "".join(ring_path(r) for poly in ([c] if kind == "Polygon" else c) for r in poly), []


@register
class FewsNetClassification:
    dataset_id = "fewsnet-hdx-classification"
    method_version = "fewsnet-classification/1.0.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one bundle covers every country)", "Use --country AFRICA")
        wanted, months = {}, set()
        for p in _packages("acute-food-insecurity-classification"):
            iso3 = _iso3(p)
            if iso3 is None or not p["name"].endswith("acute-food-insecurity-classification"):
                continue
            start = date.fromisoformat(p["dataset_date"][1:11])
            res = next((r for r in p["resources"] if r["format"].lower() == "geojson"), None)
            if res and start >= date.today() - MAX_AGE:
                wanted[f"{iso3}.geojson"] = res["url"]
                months.add(f"{start:%Y-%m}")
        if not wanted:
            raise AcquisitionError("HDX lists no current FEWS NET classification for a member State",
                                   "Check https://data.humdata.org/organization/fewsnet")
        return _acquired(_bundle(wanted), f"FEWS NET classification, {len(wanted)} countries, reports of {max(months)}")

    @staticmethod
    def _read(name: str, raw: bytes, by: dict, issues: list[Issue]) -> int:
        """Adds the file's shapes to `by`, per scenario, period and report. Returns the number of features."""
        k = -1
        for k, f in enumerate(features(raw)):
            p, ref = f["properties"], f"{name} feature {k}"
            try:
                start, end = date.fromisoformat(p["projection_start"]), date.fromisoformat(p["projection_end"])
                key = (SCENARIOS[p["scenario"]], start, end, date.fromisoformat(p["reporting_date"]))
                d, points = shape_of(f["geometry"])
                if end < start:
                    raise ValueError(f"period {start} to {end}")
            except (KeyError, ValueError, TypeError) as e:
                issues.append(Issue("error", "invalid_feature", f"{type(e).__name__}: {e}", ref))
                continue
            phase = p["value"] if p["value"] in (1, 2, 3, 4, 5) else None
            a = by.setdefault(key, {"zones": [], "settlements": [], "unmapped": "", "scale": p.get("classification_scale")})
            if phase is None:
                a["unmapped"] += d
            elif d or points:
                item = {"phase": int(phase), "assistance": bool(p.get("is_allowing_for_assistance"))}
                if points or p.get("unit_type") == "idp_camp":
                    a["settlements"].append(item | {"d": d, "points": points})
                else:
                    a["zones"].append(item | {"d": d})
        return k + 1

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows, total = [], 0
        try:
            z, issues = _open(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"FEWS NET bundle unreadable: {e}")
        for name in z.namelist():
            if not name.endswith(".geojson"):
                continue
            iso3, by = name[:3], {}
            try:
                total += self._read(name, z.read(name), by, issues)
            except ValueError as e:  # a file cut short: none of it is used
                issues.append(Issue("error", "unreadable_file", f"{name}: {type(e).__name__}", name))
                total += 1
                continue
            for (scenario, start, end, reported), a in by.items():
                if not a["zones"]:
                    issues.append(Issue("warning", "no_zones", f"{iso3} {scenario}: no zone with a phase", name))
                    continue
                rows.append({"iso3": iso3, "scenario": scenario, "start": start, "end": end, "reported": reported} | a)
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            sid = f"{r['iso3']}/{r['scenario']}/{r['reported']:%Y-%m}"
            top = max(x["phase"] for x in r["zones"] + r["settlements"])
            out.append(dict(
                record_key=_key(self.dataset_id, sid), source_record_id=sid, upstream_key=f"fewsnet_phase:{sid}",
                original_provider="FEWS NET", indicator_id="fewsnet_highest_phase",
                evidence_type="analytical_assessment" if r["scenario"] == "current" else "projection", iso3=r["iso3"],
                geography_level="country", geography_label=r["iso3"], period_start=r["start"], period_end=r["end"],
                original_value=top, original_unit="phase", value=top, unit="phase (1-5)", availability="available",
                validation_status="provisional", quality_flags=[], method_version=self.method_version,
                transformation="highest phase among the zones and settlements mapped",
                attrs={"scenario": r["scenario"], "reporting_date": r["reported"].isoformat(), "scale": r["scale"],
                       "zones": sorted(r["zones"], key=lambda x: (x["phase"], x["assistance"])),
                       "settlements": sorted(r["settlements"], key=lambda x: (x["phase"], x["assistance"])),
                       "unmapped": r["unmapped"]}))
        return out


NEEDED = ("country_code", "phase", "scenario", "projection_start", "projection_end", "low_value", "high_value",
          "description", "reporting_date", "data_usage_policy")


@register
class FewsNetPopulation:
    dataset_id = "fewsnet-population-estimates"
    method_version = "fewsnet-population/1.0.0"
    scope_kind = "AFRICA"

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one bundle covers every country)", "Use --country AFRICA")
        wanted = {}
        for p in _packages("fewsnet_fipe"):
            iso3, m = _iso3(p), re.search(r"_(current_situation|most_likely)_fewsnet_fipe$", p["name"])
            res = next((r for r in p["resources"] if r["format"].lower() == "csv"), None)
            if iso3 and m and res:
                wanted[f"{iso3}_{m[1]}.csv"] = res["url"]
        if not wanted:
            raise AcquisitionError("HDX lists no FEWS NET population estimates for a member State",
                                   "Check https://data.humdata.org/organization/fewsnet")
        return _acquired(_bundle(wanted), f"FEWS NET population estimates, {len({w[:3] for w in wanted})} countries")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        rows, total = [], 0
        try:
            z, issues = _open(content)
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"FEWS NET bundle unreadable: {e}")
        for name in z.namelist():
            if not name.endswith(".csv"):
                continue
            reader = csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig")))
            missing = [c for c in NEEDED if c not in (reader.fieldnames or [])]
            if missing:
                return ParseResult([], [], structural_error=f"Schema change in {name}: missing {missing}")
            best: dict[tuple, dict] = {}
            for line, r in enumerate(reader, start=2):
                total += 1
                if r["phase"] != "3+" or r["scenario"] not in ("CS", "ML") or r["data_usage_policy"] != "Public":
                    continue
                ref = f"{name} line {line}"
                try:
                    start, end = date.fromisoformat(r["projection_start"]), date.fromisoformat(r["projection_end"])
                    reported = date.fromisoformat(r["reporting_date"])
                    low, high = float(r["low_value"]), float(r["high_value"])
                    if r["description"].startswith(("≥", ">")) or high >= OPEN_ENDED:
                        high = None
                    if end < start or low < 0 or (high is not None and high < low):
                        raise ValueError(f"{start} to {end}, {low} to {high}")
                except ValueError as e:
                    issues.append(Issue("error", "invalid_value", str(e), ref))
                    continue
                k = (r["scenario"], start)
                if k not in best or reported >= best[k]["reported"]:  # a month estimated twice: the newer report
                    best[k] = {"iso3": name[:3], "scenario": "current" if r["scenario"] == "CS" else "most_likely",
                               "start": start, "end": end, "low": low, "high": high, "reported": reported}
            rows += best.values()
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            sid = f"{r['iso3']}/{r['scenario']}/{r['start']:%Y-%m}"
            out.append(dict(
                record_key=_key(self.dataset_id, sid), source_record_id=sid, upstream_key=f"fewsnet_people:{sid}",
                original_provider="FEWS NET", indicator_id="fewsnet_phase3plus_range",
                evidence_type="analytical_assessment" if r["scenario"] == "current" else "projection", iso3=r["iso3"],
                geography_level="country", geography_label=r["iso3"], period_start=r["start"], period_end=r["end"],
                original_value=r["low"], original_unit="persons", value=r["low"], unit="persons (lower end of a range)",
                availability="available", validation_status="provisional", quality_flags=[], transformation="identity",
                method_version=self.method_version,
                uncertainty={"lower_bound": r["low"], "upper_bound": r["high"], "basis": "range published by FEWS NET"},
                attrs={"scenario": r["scenario"], "reporting_date": r["reported"].isoformat()}))
        return out
