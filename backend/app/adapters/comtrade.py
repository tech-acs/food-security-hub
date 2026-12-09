"""UN Comtrade annual bilateral trade for the pilot HS codes (imports and exports, by partner).

Scope = reporter ISO3. One bounded request per year (the public preview allows one period per call and
caps responses at 500 records; a full response is treated as possibly truncated and quarantined).
Years with no World row for a code/flow are stored as explicit reporting gaps (null value + reason).
Redistribution of raw records is unconfirmed: the dataset is marked `redistribution=restricted`, so
exports carry derived shares/indices only.
"""
import hashlib
import json
from datetime import date

from sqlalchemy.orm import Session

from app.adapters.base import Acquired, Issue, ParseResult, register
from app.adapters.http import AcquisitionError, fetch
from app.adapters.wfp_hdx import _upsert_many
from app.config import get_settings
from app.models import Commodity
from app.registry.commodities import CROSSWALK
from app.registry.countries import COUNTRIES

PREVIEW = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
FULL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
PARTNERS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
ISO3_TO_M49 = {iso3: m49 for iso3, _, m49, *_ in COUNTRIES}
PREVIEW_CAP = 500
YEARS = list(range(2019, 2025))
FLOWS = {"M": ("import", "import_value", "import_quantity"), "X": ("export", "export_value", "export_quantity")}


def _key(*p) -> str:
    return hashlib.sha256("|".join(map(str, p)).encode()).hexdigest()[:40]


@register
class ComtradeAnnual:
    dataset_id = "comtrade-annual-bilateral"
    method_version = "comtrade-annual/1.0.0"
    row_error_ratio = 0.05

    def __init__(self, years: list[int] | None = None):
        self.years = years or YEARS

    def acquire(self, scope: str) -> Acquired:
        m49 = ISO3_TO_M49.get(scope)
        if m49 is None:
            raise AcquisitionError(f"{scope} is not an ECA member State")
        cfg = get_settings()
        url, headers = (FULL, {"Ocp-Apim-Subscription-Key": cfg.comtrade_api_key}) if cfg.comtrade_api_key \
            else (PREVIEW, {})
        hs = ",".join(c["hs"] for c in CROSSWALK.values())
        responses = []
        for y in self.years:
            params = {"reporterCode": str(m49), "period": str(y), "cmdCode": hs, "flowCode": "M,X"}
            got = fetch(url, params=params, headers=headers, use_cache=False)
            body = json.loads(got.content)
            if body.get("error"):
                raise AcquisitionError(f"Comtrade error for {scope} {y}: {body['error']}",
                                       "Check request limits; a subscription key lifts preview caps.")
            responses.append({"params": params, "count": body.get("count"), "data": body.get("data") or []})
        partners = json.loads(fetch(PARTNERS, max_age_seconds=86400).content)["results"]
        used = {r["partnerCode"] for resp in responses for r in resp["data"]}
        ref = {str(p["PartnerCode"]): {"iso3": p.get("PartnerCodeIsoAlpha3"), "name": p.get("PartnerDesc"),
                                       "is_group": p.get("isGroup")} for p in partners if p["PartnerCode"] in used}
        # No retrieval timestamp inside the snapshot: release identity (checksum) must depend on data only.
        doc = {"endpoint": url, "reporter": scope, "reporter_m49": m49, "years": self.years, "hs_codes": hs,
               "responses": responses, "partner_reference": ref}
        content = json.dumps(doc, sort_keys=True, default=str).encode()
        return Acquired(content=content, source_url=url, content_type="application/json",
                        release_label=f"UN Comtrade annual HS {hs} reporter {scope} {self.years[0]}-{self.years[-1]}"
                                      f" ({'full API' if cfg.comtrade_api_key else 'public preview'})",
                        provider_modified_at=None, license="UN Comtrade terms of use",
                        provider_metadata={"dataset_page": "https://comtradeplus.un.org/",
                                           "dataset_source": "National customs via UN Statistics Division",
                                           "access": "full" if cfg.comtrade_api_key else "public_preview"},
                        suffix=".json")

    def parse(self, content: bytes, scope: str) -> ParseResult:
        try:
            doc = json.loads(content)
        except ValueError as e:
            return ParseResult([], [], structural_error=f"Invalid JSON snapshot: {e}")
        issues, rows = [], []
        hs_codes = doc["hs_codes"].split(",")
        total = 0
        for resp in doc["responses"]:
            year = int(resp["params"]["period"])
            data = resp["data"]
            total += len(data)
            if resp.get("count", 0) >= PREVIEW_CAP or len(data) >= PREVIEW_CAP:
                return ParseResult([], [], structural_error=f"{year}: response reached the {PREVIEW_CAP}-record cap; "
                                                            "possibly truncated", total_rows=total)
            seen_world = set()
            for x in data:
                if (x.get("customsCode"), x.get("motCode"), str(x.get("mosCode")), x.get("partner2Code")) != \
                        ("C00", 0, "0", 0):
                    continue  # keep only total customs / transport / partner2 aggregates
                if x.get("primaryValue") is not None and x["primaryValue"] < 0:
                    issues.append(Issue("error", "negative_value", f"{year} {x['cmdCode']} {x['partnerCode']}"))
                    continue
                pc = x["partnerCode"]
                p = doc["partner_reference"].get(str(pc), {})
                if pc == 0:
                    seen_world.add((x["cmdCode"], x["flowCode"]))
                rows.append(dict(year=year, hs=x["cmdCode"], flow=x["flowCode"], partner_m49=pc,
                                 partner_iso3="WLD" if pc == 0 else (p.get("iso3") or f"M49:{pc}"),
                                 partner_name="World" if pc == 0 else p.get("name"),
                                 partner_is_group=bool(p.get("is_group")), value=x.get("primaryValue"),
                                 cif=x.get("cifvalue"), fob=x.get("fobvalue"), net_kg=x.get("netWgt"),
                                 qty_unit=x.get("qtyUnitCode"), qty_est=x.get("isQtyEstimated"),
                                 net_est=x.get("isNetWgtEstimated"), classification=x.get("classificationCode"),
                                 is_reported=x.get("isReported"), gap=False))
            for hs in hs_codes:
                for flow in FLOWS:
                    if (hs, flow) not in seen_world:
                        rows.append(dict(year=year, hs=hs, flow=flow, partner_m49=0, partner_iso3="WLD",
                                         partner_name="World", gap=True))
        return ParseResult(rows, issues, total_rows=total)

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        names = {c["hs"]: c["name"] for c in CROSSWALK.values()}
        _upsert_many(s, Commodity, {f"hs:{h}": dict(id=f"hs:{h}", name=f"{n} (HS {h})", category="HS commodity",
                                                    hs_codes=[h], source_system="hs", source_code=h)
                                    for h, n in names.items()})
        out = []
        for r in rows:
            flow_name, ind_v, ind_q = FLOWS[r["flow"]]
            common = dict(original_provider="National customs authority via UN Statistics Division",
                          evidence_type="official_statistic", iso3=scope, geography_level="country",
                          geography_label=scope, commodity_id=f"hs:{r['hs']}", flow=flow_name,
                          partner_iso3=r["partner_iso3"], partner_m49=r["partner_m49"],
                          period_start=date(r["year"], 1, 1), period_end=date(r["year"], 12, 31),
                          validation_status="provisional", method_version=self.method_version)
            base_key = (self.dataset_id, scope, r["year"], r["hs"], r["flow"], r["partner_m49"])
            if r["gap"]:
                reason = (f"No {flow_name} record returned by UN Comtrade for {scope} {r['year']} HS {r['hs']} at "
                          "retrieval (not reported, not yet released, or zero trade not reported)")
                for ind, unit in ((ind_v, "USD"), (ind_q, "kg")):
                    out.append(dict(common, record_key=_key(*base_key, ind), source_record_id=None,
                                    upstream_key=None, indicator_id=ind, value=None, unit=unit, original_value=None,
                                    original_unit=None, availability="missing", missing_reason=reason,
                                    transformation=None, quality_flags=["reporting_gap"], attrs={"gap": True}))
                continue
            attrs = {"partner_name": r["partner_name"], "partner_is_group": r["partner_is_group"], "cif": r["cif"], "fob": r["fob"],
                     "classification": r["classification"], "is_reported": r["is_reported"]}
            src = f"{r['year']}/{r['hs']}/{r['flow']}/{r['partner_m49']}"
            out.append(dict(common, record_key=_key(*base_key, ind_v), source_record_id=src,
                            upstream_key=f"trade:{scope}:{r['flow']}:{r['partner_iso3']}:{r['hs']}:{r['year']}:value",
                            indicator_id=ind_v, original_value=r["value"], original_unit="USD", value=r["value"],
                            unit="USD", transformation=f"primaryValue ({'CIF' if r['flow'] == 'M' else 'FOB'})",
                            availability="available", quality_flags=[], attrs=attrs))
            qty_ok = r["net_kg"] is not None and r["net_kg"] > 0
            qflags = ["quantity_estimated"] if (r["net_est"] or r["qty_est"]) else []
            out.append(dict(common, record_key=_key(*base_key, ind_q), source_record_id=src,
                            upstream_key=f"trade:{scope}:{r['flow']}:{r['partner_iso3']}:{r['hs']}:{r['year']}:qty",
                            indicator_id=ind_q, original_value=r["net_kg"], original_unit="kg",
                            value=r["net_kg"] if qty_ok else None, unit="kg", transformation="netWgt (kg)",
                            availability="available" if qty_ok else "missing",
                            missing_reason=None if qty_ok else "Net weight not reported for this flow",
                            quality_flags=qflags, attrs=attrs | {"qty_unit_code": r["qty_unit"]}))
        return out
