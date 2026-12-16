"""IOM Displacement Tracking Matrix (DTM): baseline IDP figures per member State and admin 1 (A07, modules M6/M7).

Source: DTM API v3 (displacement endpoints) behind IOM's Azure API Management gateway, with the subscription key
sent server-side as the `Ocp-Apim-Subscription-Key` header (FSH_DTM_API_KEY). Endpoints, parameters and response
fields follow IOM's own client (`dtmapi` 0.2.1 on PyPI, https://github.com/Displacement-Tracking-Matrix/dtmapi):
- GET https://dtmapi.iom.int/v3/displacement/country-list and /operation-list;
- GET .../admin0 and .../admin1 with Admin0Pcode (ISO3), FromReportingDate (YYYY-MM-DD) and optionally
  Operation / round numbers. Responses are a JSON envelope {isSuccess, result, errorMessages}; result is the full
  list (the displacement endpoints are not paginated);
- row fields: operation, admin0Name, admin0Pcode, admin1Name, admin1Pcode, numPresentIdpInd, reportingDate,
  yearReportingDate, monthReportingDate, roundNumber, displacementReason, numberMales, numberFemales,
  idpOriginAdmin1Name, idpOriginAdmin1Pcode, assessmentType.
The API publishes IDPs present (numPresentIdpInd) only: no returnee figure, so no returnee indicator is stored.

Restricted display. DTM materials may not be redistributed without IOM's written permission
(https://dtm.iom.int/terms-and-conditions). Until the data-sharing licence is recorded (FSH_DTM_PUBLIC_DISPLAY=true
AND FSH_DTM_LICENCE_REFERENCE set), every observation is stored `restricted=True`: the public evidence API,
profiles, coverage, landing page, exports, data requests, public API keys and AI evidence packs never show it.
The display decision is part of the stored bundle, so a re-run after the licence is recorded is a new release and
flips existing rows (the pipeline refreshes `restricted` in place, without a revision).

Method (see docs/METHODS.md, "IOM DTM baseline"):
- Only baseline assessments (assessmentType 'BA', or none given) are kept; other assessment types are dropped
  and counted in a warning.
- v3 rows are broken down by displacement reason and origin. Rows of the same operation, unit, round and
  reporting date are summed (the breakdown of one figure), never rows of different operations.
- For each country (and admin-1 unit) and operation, only the latest round (latest reporting date, then highest
  round number) is kept. Record keys are country / unit / operation / reporting date, so a later round of the
  same operation and reporting date revises the stored value instead of adding a duplicate.
- Operations in one country may overlap; each operation is a separate observation and they are never summed.
- Western Sahara is never Morocco (rows coded ESH, and Moroccan admin-1 rows for Laayoune-Sakia El Hamra or
  Dakhla-Oued Ed-Dahab); rows for non-members or for areas of undetermined status (Abyei, Halaib, Bir Tawil,
  Ilemi) are dropped and reported. Admin-1 rows keep DTM's own names and pcodes.
"""
import hashlib
import json
import re
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.config import get_settings
from app.registry.countries import COUNTRIES

BASE = "https://dtmapi.iom.int/v3/displacement"
ENDPOINTS = {"countries": f"{BASE}/country-list", "operations": f"{BASE}/operation-list",
             "admin0": f"{BASE}/admin0", "admin1": f"{BASE}/admin1"}
PORTAL = "https://dtm-apim-portal.iom.int/"
DOCS = "https://dtm.iom.int/data-and-analysis/dtm-api"
TERMS = "https://dtm.iom.int/terms-and-conditions"
PROVIDER = "International Organization for Migration (IOM), Displacement Tracking Matrix (DTM)"
LICENCE_PENDING = "IOM DTM data-sharing licence (to be recorded); restricted until then"
FIRST_DATE = "2015-01-01"  # reporting dates before this are not requested (bounded volume)
BASELINE_TYPES = {"BA", ""}  # assessmentType: baseline assessment, or not given
MEMBERS = {c[0] for c in COUNTRIES}
NAME_TO_ISO3 = {re.sub(r"[^a-z]", "", n.lower()): iso3 for iso3, _, _, n, *_ in COUNTRIES}
NAME_TO_ISO3.update({"cotedivoire": "CIV", "drc": "COD", "democraticrepublicofthecongo": "COD",
                     "republicofthecongo": "COG", "congo": "COG", "tanzania": "TZA", "swaziland": "SWZ",
                     "capeverde": "CPV", "thegambia": "GMB", "gambiathe": "GMB", "libyanarabjamahiriya": "LBY"})
WESTERN_SAHARA = ("ESH", "westernsahara")
# Areas whose final status is undetermined (UN practice): never attributed to a member State's admin 1.
UNDETERMINED = re.compile(r"abyei|hala.?ib|bir\s*tawil|ilemi", re.I)
# Admin-1 regions Morocco's boundary sets place in Western Sahara: never counted in Morocco.
WESTERN_SAHARA_ADMIN1 = re.compile(r"la.?youne|sakia|dakhla|oued.?ed.?dahab|western\s*sahara", re.I)
REQUIRED = ("operation", "numPresentIdpInd", "reportingDate", "roundNumber")
KEEP = REQUIRED + ("admin0Name", "admin0Pcode", "admin1Name", "admin1Pcode", "displacementReason",
                   "numberMales", "numberFemales", "assessmentType")


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


def _norm(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _num(v):
    """A count, None when DTM gives none. Raises ValueError for text that is not a number."""
    if v is None or (isinstance(v, str) and v.strip() in ("", "Not available", "N/A", "-")):
        return None
    return float(v)


def display_state() -> dict:
    """Whether DTM values may be shown publicly: only once the licence is recorded (flag AND reference)."""
    cfg = get_settings()
    ref = (cfg.dtm_licence_reference or "").strip()
    public = bool(cfg.dtm_public_display and ref)
    return {"public": public, "licence_reference": ref if public else None,
            "flag_without_reference": bool(cfg.dtm_public_display and not ref)}


def iso3_of(row: dict) -> tuple[str | None, str]:
    """(member ISO3 or None, what the row names) from admin0Pcode, else admin0Name."""
    code = str(row.get("admin0Pcode") or "").strip().upper()
    name = str(row.get("admin0Name") or "").strip()
    if code in MEMBERS:
        return code, code
    if code == WESTERN_SAHARA[0] or _norm(name) == WESTERN_SAHARA[1]:
        return None, "Western Sahara"
    if not code and _norm(name) in NAME_TO_ISO3:
        return NAME_TO_ISO3[_norm(name)], name
    return None, code or name or "unknown"


@register
class IomDtmBaseline:
    dataset_id = "iom-dtm-baseline"
    scope_kind = "AFRICA"
    method_version = "iom-dtm-baseline/1.0.0"

    def __init__(self, today: date | None = None):
        self.today = today

    # ------------------------------------------------------------------ API
    def _key(self) -> str:
        k = get_settings().dtm_api_key
        if not k:
            raise AcquisitionError("The DTM API needs a subscription key and FSH_DTM_API_KEY is not set",
                                   "Set FSH_DTM_API_KEY on the API host (Render environment). Keys are issued on the "
                                   "DTM API portal (" + PORTAL + "), product 'API v3'.")
        return k

    def _get(self, endpoint: str, params: dict | None = None) -> tuple[list, str | None]:
        """(rows, API message). A 404 or an unsuccessful envelope is 'no data' with its message."""
        try:
            got = fetch(ENDPOINTS[endpoint], params=params, use_cache=False,
                        headers={"Ocp-Apim-Subscription-Key": self._key(), "Accept": "application/json"})
        except AcquisitionError as e:
            if e.status == 404:
                return [], "HTTP 404"
            if e.status in (401, 403) and not e.quota:
                e.next_step = ("Check FSH_DTM_API_KEY on the API host: the key must belong to the DTM API v3 "
                               "subscription (" + PORTAL + "); IOM may have revoked or replaced it.")
            raise
        try:
            body = json.loads(got.content)
        except ValueError:
            raise AcquisitionError("The DTM API did not answer with JSON (maintenance page?)",
                                   "Retry later; see " + DOCS) from None
        if not isinstance(body, dict) or "isSuccess" not in body:
            raise AcquisitionError("Unexpected DTM API response (no 'isSuccess' envelope)",
                                   "Inspect the response; compare with IOM's dtmapi client and " + DOCS)
        if not body.get("isSuccess"):
            msgs = body.get("errorMessages") or []
            return [], "; ".join(map(str, msgs))[:300] or "isSuccess=false"
        return body.get("result") or [], None

    def acquire(self, scope: str) -> Acquired:
        if scope != "AFRICA":
            raise AcquisitionError("Scope must be 'AFRICA' (one run covers all 54 member States)",
                                   "Use --country AFRICA")
        self._key()
        countries, _ = self._get("countries")
        listed = {}
        for c in countries:
            iso3, named = iso3_of(c if isinstance(c, dict) else {})
            listed[iso3 or f"excluded:{named}"] = named
        wanted = sorted(k for k in listed if k in MEMBERS)
        list_note = None
        if not wanted:  # list empty or its fields renamed: ask for every member State (no-data answers are fine)
            wanted, list_note = sorted(MEMBERS), "country list named no member State; all 54 requested"
        operations, _ = self._get("operations")
        op_status = {str(o.get("operation")): o.get("operationStatus") for o in operations if isinstance(o, dict)}
        out: dict[str, dict] = {}
        for iso3 in wanted:
            entry = {}
            for level in ("admin0", "admin1"):
                rows, msg = self._get(level, {"Admin0Pcode": iso3, "FromReportingDate": FIRST_DATE})
                entry[level] = [{k: r.get(k) for k in KEEP} for r in rows if isinstance(r, dict)]
                if msg:
                    entry[f"{level}_message"] = msg
            out[iso3] = entry
        display = display_state()
        payload = {"api": "DTM API v3 displacement", "from_reporting_date": FIRST_DATE, "countries": out,
                   "listed_not_member": sorted(v for k, v in listed.items() if k.startswith("excluded:")),
                   "operation_status": op_status,
                   # part of the bundle on purpose: recording the licence changes the release, so a re-run flips
                   # existing rows to public (and back, if the setting is withdrawn)
                   "display": display}
        return Acquired(
            content=json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(),
            source_url=ENDPOINTS["admin0"], content_type="application/json",
            release_label=f"DTM API v3 baseline IDP figures, {len(wanted)} member States, retrieved "
                          f"{(self.today or date.today()).isoformat()}",
            provider_modified_at=None,
            license=(f"IOM DTM data-sharing licence: {display['licence_reference']}"[:200] if display["public"]
                     else LICENCE_PENDING),
            provider_metadata={"dataset_page": DOCS, "api_portal": PORTAL, "terms": TERMS,
                               "dataset_source": PROVIDER, "countries_requested": wanted,
                               "requests": 2 + 2 * len(wanted), "country_list_note": list_note,
                               "display": "public" if display["public"] else "restricted"},
            suffix=".json")

    # ------------------------------------------------------------------ parse
    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            payload = json.loads(content)
            countries = payload["countries"]
        except Exception as e:  # noqa: BLE001
            return ParseResult([], [], structural_error=f"DTM bundle unreadable: {e}")
        all_rows = [r for c in countries.values() for lvl in ("admin0", "admin1") for r in c.get(lvl, [])]
        if all_rows:
            absent = [f for f in REQUIRED if not any(r.get(f) is not None for r in all_rows)]
            if absent or not any(r.get("admin0Pcode") or r.get("admin0Name") for r in all_rows):
                return ParseResult([], [], structural_error=f"DTM schema change, missing {absent or ['admin0']}",
                                   total_rows=len(all_rows))
        issues: list[Issue] = []
        for named in payload.get("listed_not_member") or []:
            issues.append(Issue("warning", "country_not_member",
                                f"DTM lists {named}, which is not an ECA member State: not requested", named))
        dropped_types: dict[str, int] = defaultdict(int)
        excluded: dict[tuple, dict] = {}  # (iso3, operation, date, round) -> {area: persons}
        groups: dict[tuple, dict] = {}
        for requested, c in sorted(countries.items()):
            for level in ("admin0", "admin1"):
                if c.get(f"{level}_message") and not c.get(level):
                    issues.append(Issue("warning", "no_rows", f"DTM {level} for {requested}: "
                                                              f"{c[f'{level}_message']}", f"{requested}/{level}"))
                for r in c.get(level, []):
                    ref = f"{requested}/{level}/{r.get('operation')}/round {r.get('roundNumber')}"
                    iso3, named = iso3_of(r)
                    if iso3 is None:
                        rule = "excluded_western_sahara" if named == "Western Sahara" else "country_not_member"
                        issues.append(Issue("warning", rule, f"row for {named} dropped (not a member State; "
                                                             f"Western Sahara is never Morocco)", ref))
                        continue
                    if iso3 != requested:
                        issues.append(Issue("warning", "country_mismatch",
                                            f"row for {iso3} in the response for {requested}: dropped", ref))
                        continue
                    atype = str(r.get("assessmentType") or "").strip().upper()
                    if atype not in BASELINE_TYPES:
                        dropped_types[atype] += 1
                        continue
                    try:
                        v = _num(r.get("numPresentIdpInd"))
                        rnd = int(float(r["roundNumber"])) if r.get("roundNumber") not in (None, "") else None
                        rdate = date.fromisoformat(str(r["reportingDate"])[:10])
                        males, females = _num(r.get("numberMales")), _num(r.get("numberFemales"))
                    except (TypeError, ValueError, KeyError) as e:
                        issues.append(Issue("error", "invalid_row", f"unreadable field: {e}", ref))
                        continue
                    if v is not None and v < 0:
                        issues.append(Issue("error", "negative_value", f"numPresentIdpInd={v}", ref))
                        continue
                    op = str(r.get("operation") or "").strip()
                    if not op:
                        issues.append(Issue("error", "no_operation", "row without an operation name", ref))
                        continue
                    unit_code = unit_name = None
                    if level == "admin1":
                        unit_code = str(r.get("admin1Pcode") or "").strip() or None
                        unit_name = str(r.get("admin1Name") or "").strip() or None
                        if not (unit_code or unit_name):
                            issues.append(Issue("error", "no_admin1", "admin-1 row without name or pcode", ref))
                            continue
                        named_unit = f"{unit_name or ''} {unit_code or ''}"
                        if UNDETERMINED.search(named_unit) or \
                                (iso3 == "MAR" and WESTERN_SAHARA_ADMIN1.search(named_unit)):
                            x = excluded.setdefault((iso3, op, rdate, rnd), {})
                            x[unit_name or unit_code] = x.get(unit_name or unit_code, 0) + (v or 0)
                            continue
                    g = groups.setdefault((level, iso3, unit_code or unit_name, op, rdate, rnd), {
                        "level": level, "iso3": iso3, "unit_code": unit_code, "unit_name": unit_name,
                        "operation": op, "date": rdate, "round": rnd, "values": [], "males": [], "females": [],
                        "by_reason": defaultdict(float), "admin0_name": r.get("admin0Name")})
                    g["values"].append(v)
                    g["males"].append(males)
                    g["females"].append(females)
                    if v is not None:
                        g["by_reason"][str(r.get("displacementReason") or "not given")] += v
        for atype, n in sorted(dropped_types.items()):
            issues.append(Issue("warning", "not_baseline_assessment",
                                f"{n} rows with assessmentType '{atype}' dropped (baseline assessments only)", atype))
        for (iso3, op, rdate, rnd), areas in sorted(excluded.items(), key=str):
            issues.append(Issue("warning", "excluded_undetermined_area",
                                f"admin-1 rows for {', '.join(sorted(areas))} ({iso3}, {op}, {rdate}) dropped: "
                                f"Western Sahara or an area of undetermined status (UN practice)",
                                f"{iso3}/{op}/{rdate}",
                                {"areas": sorted(areas)}))  # names only: values stay restricted

        latest: dict[tuple, dict] = {}  # (level, iso3, unit, operation) -> latest round
        for g in groups.values():
            k = (g["level"], g["iso3"], g["unit_code"] or g["unit_name"], g["operation"])
            cur = latest.get(k)
            if cur is None or (g["date"], g["round"] or 0) > (cur["date"], cur["round"] or 0):
                latest[k] = g
        status = payload.get("operation_status") or {}
        shown = payload.get("display") or {}
        public, licence_ref = bool(shown.get("public")), shown.get("licence_reference")
        if shown.get("flag_without_reference"):
            issues.append(Issue("warning", "licence_reference_missing",
                                "FSH_DTM_PUBLIC_DISPLAY is set but FSH_DTM_LICENCE_REFERENCE is empty: DTM values "
                                "stay restricted until the licence reference is recorded", None))
        rows = []
        for g in sorted(latest.values(), key=lambda g: (g["iso3"], g["level"], str(g["unit_code"]), g["operation"])):
            known = [x for x in g["values"] if x is not None]
            males_ok = all(x is not None for x in g["males"])
            females_ok = all(x is not None for x in g["females"])
            areas = excluded.get((g["iso3"], g["operation"], g["date"], g["round"])) if g["level"] == "admin0" else None
            rows.append({
                "level": g["level"], "iso3": g["iso3"], "unit_code": g["unit_code"], "unit_name": g["unit_name"],
                "operation": g["operation"], "operation_status": status.get(g["operation"]),
                "date": g["date"].isoformat(), "round": g["round"],
                "value": sum(known) if known else None, "parts": len(g["values"]),
                "parts_missing": len(g["values"]) - len(known),
                "males": sum(g["males"]) if males_ok and g["males"] else None,
                "females": sum(g["females"]) if females_ok and g["females"] else None,
                "by_reason": dict(g["by_reason"]), "admin0_name": g["admin0_name"],
                "includes_undetermined_area": sorted(areas) if areas else None,
                "public": public, "licence_reference": licence_ref if public else None})
        return ParseResult(rows, issues, total_rows=len(all_rows))

    # ------------------------------------------------------------------ harmonize
    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        out = []
        for r in rows:
            public = bool(r.get("public"))
            licence = f"IOM DTM data-sharing licence: {r['licence_reference']}" if public else LICENCE_PENDING
            d = date.fromisoformat(r["date"])
            unit = r["unit_code"] or r["unit_name"] or ""
            flags = []
            if r["parts_missing"]:
                flags.append("incomplete_breakdown")
            if not public:
                flags.append("restricted_licence_pending")
            v = r["value"]
            label = r["iso3"] if r["level"] == "admin0" else (r["unit_name"] or r["unit_code"])
            attrs = {"operation": r["operation"], "operation_status": r["operation_status"],
                     "round_number": r["round"], "reporting_date": r["date"], "assessment_type": "baseline (BA)",
                     "breakdown_rows": r["parts"], "breakdown_rows_without_figure": r["parts_missing"] or None,
                     "by_displacement_reason": r["by_reason"] or None,
                     "number_males": r["males"], "number_females": r["females"],
                     "dtm_admin0_name": r["admin0_name"],
                     "attribution": f"{PROVIDER}, {d:%B %Y}; {ENDPOINTS[r['level']]}",
                     "licence": licence, "display": "public" if public else "restricted",
                     "note": "Per DTM operation and latest round; operations in one country may overlap and are "
                             "not summed. Not comparable with UNHCR's IDPs of concern."}
            if r["level"] == "admin1":
                attrs |= {"admin1_name": r["unit_name"], "admin1_pcode": r["unit_code"],
                          "admin1_boundaries": "as published by DTM (names and pcodes not matched to other "
                                               "boundary sets)"}
            if r["includes_undetermined_area"]:
                attrs["includes_area_of_undetermined_status"] = r["includes_undetermined_area"]
                flags.append("includes_undetermined_area")
            key_parts = (self.dataset_id, r["level"], r["iso3"], unit, r["operation"], r["date"])
            out.append(dict(
                record_key=_key(*key_parts),
                source_record_id=f"{r['iso3']}/{r['level']}/{unit}/{r['operation']}/{r['date']}"[:200],
                original_provider=PROVIDER,
                upstream_key=f"dtm:{r['iso3']}:{r['level']}:{unit}:{r['operation']}:{r['date']}"[:200],
                indicator_id="idps_dtm", evidence_type="survey_estimate", iso3=r["iso3"],
                geography_level="country" if r["level"] == "admin0" else "admin1", geography_label=label,
                boundary_version="DTM admin 1 as published" if r["level"] == "admin1" else None,
                original_value=v, original_unit="persons", value=v, unit="persons",
                transformation="sum of the DTM v3 breakdown rows (displacement reason, origin) of one operation, "
                               "round and reporting date" if r["parts"] > 1 else "identity",
                period_start=d, period_end=d, availability="available" if v is not None else "missing",
                missing_reason=None if v is not None else "DTM published no IDP figure for this unit and round",
                validation_status="provisional", quality_flags=flags, method_version=self.method_version,
                attrs=attrs, restricted=not public))
        return out
