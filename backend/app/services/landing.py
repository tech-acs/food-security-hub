"""Public landing-page data: map layers, the price-change strip, the latest briefs and Atom feeds.

Map layers are national, unitless shares that can be compared across countries, each read from one source:
the latest value per country, with its period and evidence type, so the map never mixes a projection with a
current analysis or a modelled series with a survey estimate. Thresholds are fixed per layer (published reference
thresholds where they exist), never re-fitted to the data, so a colour means the same thing on every visit.
"""
from datetime import UTC, date, datetime, timedelta
from statistics import median
from xml.etree import ElementTree as ET

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.analytics import validity
from app.analytics.food_security import population_for
from app.models import Brief, BriefVersion, Country, Publication
from app.services import commodities
from app.services.acute_sources import one_distributor
from app.services.builds import BUILD_LOCK
from app.services.readiness import data_version

# id -> indicator, how to read the row, fixed class breaks (4 breaks = 5 classes), reading direction, source note
MAP_LAYERS: list[dict] = [
    dict(id="stunting", indicator_id="stunting_prevalence_modelled", unit="% of children under 5",
         breaks=[2.5, 10, 20, 30], direction="higher_worse",
         breaks_note="WHO/UNICEF prevalence thresholds (very low, low, medium, high, very high)",
         source="UNICEF/WHO/World Bank Joint Malnutrition Estimates, modelled national series"),
    dict(id="poverty", indicator_id="poverty_headcount", unit="% of population",
         breaks=[10, 25, 40, 60], direction="higher_worse",
         breaks_note="Fixed bands", source="World Bank PIP, national level, US$3.00/day (2021 PPP)"),
    dict(id="phase3", indicator_id="acute_fi_phase3plus", unit="% of analysed population",
         breaks=[5, 10, 20, 30], direction="higher_worse",
         breaks_note="Fixed bands",
         source="Cadre Harmonisé and IPC, latest current analysis; share of the population in analysed areas",
         selection="Analyses covering at least 80% of the national population that ended within the last 24 months"),
    dict(id="social_assistance", indicator_id="social_assistance_coverage", unit="% of population",
         breaks=[10, 25, 50, 75], direction="higher_better",
         breaks_note="Fixed bands", source="World Bank ASPIRE, survey year"),
]

# An acute analysis whose period ended longer ago than this is not coloured on the map (country pages still show it)
ACUTE_MAX_AGE_DAYS = 731

_CACHE: dict[str, tuple[str, object]] = {}


def _cached(s: Session, key: str, build):
    ver = data_version(s)
    hit = _CACHE.get(key)
    if hit and hit[0] == ver:
        return hit[1]
    with BUILD_LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == ver:
            return hit[1]
        val = build()
        _CACHE[key] = (ver, val)
        return val


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _pick(layer: dict, rows: list, coverage_pct: dict | None = None, today: date | None = None) -> dict | None:
    """The latest usable row for one country and layer, or None."""
    lid = layer["id"]
    if lid == "poverty":
        rows = [r for r in rows if (r.geography_label or "").endswith("(national)")]
    if lid == "phase3":
        rows = [r for r in rows if r.evidence_type == "consensus_classification"
                and (r.attrs or {}).get("share_phase3plus_pct") is not None]
        rows = one_distributor(rows)
        # the M1 map's coverage rule: an analysis of part of a country is not coloured like a national one
        oldest = (today or date.today()) - timedelta(days=ACUTE_MAX_AGE_DAYS)
        rows = [r for r in rows if r.period_end >= oldest
                and validity.acute_coverage(r.quality_flags, (coverage_pct or {}).get(_analysis_key(r))) != "partial"]
    if not rows:
        return None
    # newest period first; for PIP, a consumption survey before an income survey of the same year
    rows.sort(key=lambda r: (r.period_start, r.period_end, "welfare_consumption" in (r.quality_flags or [])),
              reverse=True)
    r = rows[0]
    value = (r.attrs or {}).get("share_phase3plus_pct") if lid == "phase3" else r.value
    out = {"value": round(float(value), 2), "period_start": _iso(r.period_start), "period_end": _iso(r.period_end),
           "evidence_type": r.evidence_type, "flags": list(r.quality_flags or []), "observation_id": r.id}
    if lid == "phase3":
        out["persons"] = r.value
    return out


def _analysis_key(row) -> tuple:
    return row.dataset_id, row.iso3, row.period_start, row.period_end, (row.attrs or {}).get("situation")


def map_layers(s: Session) -> dict:
    def build():
        ids = [layer["indicator_id"] for layer in MAP_LAYERS] + ["acute_fi_population_analysed"]
        rows = s.execute(text("""
            SELECT id, indicator_id, iso3, value, period_start, period_end, evidence_type, quality_flags, attrs,
                   geography_label, dataset_id
            FROM observations
            WHERE indicator_id = ANY(:ids) AND geography_level = 'country' AND availability = 'available'
              AND value IS NOT NULL AND NOT restricted"""), {"ids": ids}).all()
        grouped: dict[tuple[str, str], list] = {}
        for r in rows:
            grouped.setdefault((r.indicator_id, r.iso3), []).append(r)
        population: dict[str, dict[int, float]] = {}
        for p in s.execute(text("""
            SELECT iso3, period_start, value FROM observations
            WHERE indicator_id = 'population_total' AND geography_level = 'country' AND availability = 'available'
              AND value > 0 AND NOT restricted
            ORDER BY period_start, period_end""")):
            population.setdefault(p.iso3, {})[p.period_start.year] = p.value
        # as in M1, each analysis is compared with the national population of its own year
        coverage_pct = {_analysis_key(r): round(100 * r.value / population_for(
                            population[r.iso3], r.period_start, r.period_end)[0], 1) for r in rows
                        if r.indicator_id == "acute_fi_population_analysed" and r.iso3 in population}
        layers = []
        for layer in MAP_LAYERS:
            countries = {}
            for (ind, iso3), rs in grouped.items():
                if ind == layer["indicator_id"]:
                    picked = _pick(layer, list(rs), coverage_pct)
                    if picked:
                        countries[iso3] = picked
            layers.append({k: v for k, v in layer.items()} | {"countries": countries})
        return {"layers": layers,
                "note": "Latest value per country from one source per layer; periods differ between countries and "
                        "are shown with every value. Thresholds are fixed, not fitted to the data."}
    return _cached(s, "map", build)


def price_strip(s: Session, commodities_n: int = 4, limit: int = 40) -> dict:
    """Year-on-year changes for the most widely priced commodities, current series only."""
    def build():
        idx = commodities.commodity_index(s, restricted_ok=False)[:commodities_n]
        items = []
        for c in idx:
            ov = commodities.commodity_overview(s, c["id"], restricted_ok=False)
            for r in ov["countries"] if ov else []:
                if r.get("yoy_change_pct") is None or r.get("freshness") != "current":
                    continue
                items.append({"commodity_id": c["id"], "commodity": c["name"], "iso3": r["iso3"],
                              "name_en": r["name_en"], "name_fr": r["name_fr"], "month": r["latest_month"],
                              "change_pct": r["yoy_change_pct"], "markets": r["yoy_matched_markets"],
                              "price_type": r.get("price_type")})
        items.sort(key=lambda x: (x["month"], x["name_en"], x["commodity"]), reverse=True)
        items = items[:limit]
        changes = [x["change_pct"] for x in items]
        return {"items": items,
                "summary": {"items": len(items), "median_change_pct": round(median(changes), 1) if changes else None,
                            "latest_month": items[0]["month"] if items else None},
                "method": "Year-on-year change of the country's main price series: median over markets reporting in "
                          "both the latest month and the same month a year earlier. Descriptive screen, not an "
                          "accepted product run; only series whose latest month is current are listed."}
    return _cached(s, "prices", build)


def _brief_rows(s: Session, iso3: str | None = None, limit: int = 20) -> list[dict]:
    q = (select(Publication, Brief, BriefVersion)
         .join(Brief, Brief.id == Publication.brief_id)
         .join(BriefVersion, (BriefVersion.brief_id == Publication.brief_id)
               & (BriefVersion.version == Publication.brief_version))
         .where(Publication.status == "current").order_by(Publication.published_at.desc()))
    out = []
    members: dict[str, set[str]] = {}
    for pub, b, v in s.execute(q):
        geo = b.geography or {}
        countries = list(geo.get("iso3") or [])
        if geo.get("rec") and not countries:
            if not members:
                from app.api.reference import _rec_map  # REC membership on the publication date
                for c, recs in _rec_map(s, date.today()).items():
                    for rec in recs:
                        members.setdefault(rec, set()).add(c)
            countries = sorted(members.get(str(geo["rec"]).upper(), set()))
        if iso3 and iso3 not in countries:
            continue
        body = next((sec.get("body") for sec in (v.sections or []) if sec.get("body")), "") or ""
        out.append({"publication_id": pub.id, "brief_id": b.id, "version": pub.brief_version, "title": b.title,
                    "workflow": b.workflow, "kind": pub.kind, "published_at": pub.published_at,
                    "countries": countries, "rec": geo.get("rec"), "period": b.period,
                    "summary": body if len(body) <= 260 else body[:257].rsplit(" ", 1)[0] + "…"})
        if len(out) >= limit:
            break
    return out


def latest_briefs(s: Session, limit: int = 8) -> list[dict]:
    return _brief_rows(s, limit=limit)


def briefs_feed(s: Session, web_base: str, api_base: str, iso3: str | None = None) -> bytes:
    """Atom feed of current publications, optionally for one country."""
    rows = _brief_rows(s, iso3=iso3, limit=50)
    country = s.get(Country, iso3) if iso3 else None
    ns = "http://www.w3.org/2005/Atom"
    ET.register_namespace("", ns)
    feed = ET.Element(f"{{{ns}}}feed")
    title = "ECA Food Security Hub: published briefs" + (f" ({country.name_en})" if country else "")
    ET.SubElement(feed, f"{{{ns}}}title").text = title
    self_url = f"{api_base}/api/v1/feeds/briefs.xml" + (f"?iso3={iso3}" if iso3 else "")
    ET.SubElement(feed, f"{{{ns}}}id").text = self_url
    ET.SubElement(feed, f"{{{ns}}}link", rel="self", href=self_url)
    ET.SubElement(feed, f"{{{ns}}}link", rel="alternate", href=f"{web_base}/library")
    updated = rows[0]["published_at"] if rows else datetime(2026, 1, 1, tzinfo=UTC)
    ET.SubElement(feed, f"{{{ns}}}updated").text = updated.isoformat()
    author = ET.SubElement(feed, f"{{{ns}}}author")
    ET.SubElement(author, f"{{{ns}}}name").text = "UN Economic Commission for Africa, Food Security Hub"
    for r in rows:
        e = ET.SubElement(feed, f"{{{ns}}}entry")
        link = f"{web_base}/briefs/{r['brief_id']}?version={r['version']}"
        ET.SubElement(e, f"{{{ns}}}title").text = r["title"]
        ET.SubElement(e, f"{{{ns}}}id").text = f"urn:fsh:publication:{r['publication_id']}"
        ET.SubElement(e, f"{{{ns}}}link", rel="alternate", href=link)
        ET.SubElement(e, f"{{{ns}}}updated").text = r["published_at"].isoformat()
        ET.SubElement(e, f"{{{ns}}}published").text = r["published_at"].isoformat()
        if r["summary"]:
            ET.SubElement(e, f"{{{ns}}}summary").text = r["summary"]
        for c in r["countries"]:
            ET.SubElement(e, f"{{{ns}}}category", term=c)
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(feed, encoding="utf-8")
