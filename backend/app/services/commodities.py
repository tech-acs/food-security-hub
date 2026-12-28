"""Commodity view (M8): where a commodity is priced, how recent the evidence is, and an indicative price change.

Coverage comes from the `commodity_coverage` materialized view. The indicative change is computed on request for
one commodity, per country, from the country's main price series (retail preferred, then most markets):

    year-on-year change = median, over markets reporting in both months, of (price in the latest month /
                          price in the same month a year earlier - 1) x 100

Only markets present in both months count, so a change in which markets report cannot masquerade as a price
change. It is a descriptive screen, not an accepted product run: analysts use the price-change product for any
brief. Prices in different currencies are never compared across countries; only the unitless change is mapped.
Countries without any accepted price for the commodity are listed as missing, never as zero.
"""
from datetime import date
from statistics import median

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Commodity, Country, Indicator
from app.services.builds import BUILD_LOCK
from app.services.status import freshness

_CACHE: dict[tuple, tuple[str, object]] = {}


def _version(s: Session) -> str:
    from app.services.readiness import data_version
    return data_version(s)  # runs finished and coverage views refreshed


def _cached(s: Session, key: tuple, build):
    ver = _version(s)
    hit = _CACHE.get(key)
    if hit and hit[0] == ver:
        return hit[1]
    with BUILD_LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == ver:
            return hit[1]
        val = build()
        if len(_CACHE) > 300:
            _CACHE.clear()
        _CACHE[key] = (ver, val)
        return val


def commodity_index(s: Session, restricted_ok: bool) -> list[dict]:
    def build():
        # markets: per country the largest series' market count (a market priced both retail and wholesale is
        # one market), summed over countries
        rows = s.execute(text("""
            SELECT commodity_id, count(*) AS countries, sum(markets) AS markets, sum(n) AS n, max(last) AS last
            FROM (SELECT commodity_id, iso3, max(markets) AS markets, sum(n_available) AS n,
                         max(last_period) AS last
                  FROM commodity_coverage WHERE (:r OR NOT restricted)
                  GROUP BY commodity_id, iso3) per_country
            GROUP BY commodity_id"""), {"r": restricted_ok}).all()
        names = {c.id: c for c in s.scalars(select(Commodity).where(Commodity.id.in_([r[0] for r in rows])))}
        return sorted(({"id": cid, "name": names[cid].name if cid in names else cid,
                        "category": names[cid].category if cid in names else None,
                        "countries": int(nc), "markets": int(nm), "observations": int(n),
                        "latest_period_end": last.isoformat() if last else None}
                       for cid, nc, nm, n, last in rows),
                      key=lambda r: (-r["countries"], r["name"]))
    return _cached(s, ("index", restricted_ok), build)


def _month_add(d: date, months: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return date(y, m + 1, 1)


def _market_means(s: Session, commodity_id: str, iso3: str, series: dict, month: date, restricted_ok: bool) -> dict:
    rows = s.execute(text("""
        SELECT market_id, avg(value) FROM observations
        WHERE indicator_id = 'market_price' AND iso3 = :iso3 AND commodity_id = :cid
          AND period_start >= :m0 AND period_start < :m1 AND availability = 'available' AND value IS NOT NULL
          AND coalesce(price_type, '') = :pt AND coalesce(currency, '') = :cur AND coalesce(unit, '') = :unit
          AND (:r OR NOT restricted) AND market_id IS NOT NULL
        GROUP BY market_id"""), {"iso3": iso3, "cid": commodity_id, "m0": month, "m1": _month_add(month, 1),
                                 "pt": series["price_type"], "cur": series["currency"], "unit": series["unit"],
                                 "r": restricted_ok}).all()
    return {m: float(v) for m, v in rows if v is not None and v > 0}


def commodity_overview(s: Session, commodity_id: str, restricted_ok: bool) -> dict | None:
    c = s.get(Commodity, commodity_id)
    if c is None:
        return None

    def build():
        ind = s.get(Indicator, "market_price")
        stale, expire = (ind.stale_after_days, ind.expire_after_days) if ind else (None, None)
        series_rows = s.execute(text("""
            SELECT iso3, price_type, currency, unit, sum(n_available) AS n, sum(markets) AS markets,
                   min(first_period) AS first, max(last_period) AS last
            FROM commodity_coverage WHERE commodity_id = :cid AND (:r OR NOT restricted)
            GROUP BY iso3, price_type, currency, unit"""),
                                {"cid": commodity_id, "r": restricted_ok}).all()
        by_country: dict[str, list] = {}
        for iso3, pt, cur, unit, n, nm, first, last in series_rows:
            by_country.setdefault(iso3, []).append({"price_type": pt, "currency": cur, "unit": unit, "n": int(n),
                                                    "markets": int(nm), "first": first, "last": last})
        out = []
        for country in s.scalars(select(Country).order_by(Country.name_en)):
            series = by_country.get(country.iso3)
            base = {"iso3": country.iso3, "name_en": country.name_en, "name_fr": country.name_fr,
                    "is_island": country.is_island}
            if not series:
                out.append(base | {"availability": "missing", "freshness": "unknown"})
                continue
            main = sorted(series, key=lambda x: (x["price_type"] != "retail", -x["markets"], -x["n"]))[0]
            latest = date(main["last"].year, main["last"].month, 1)
            row = base | {"availability": "available", "series_count": len(series),
                          "price_type": main["price_type"] or None, "currency": main["currency"] or None,
                          "unit": main["unit"] or None, "markets": main["markets"], "observations": main["n"],
                          "first_period": main["first"].isoformat(), "last_period": main["last"].isoformat(),
                          "freshness": freshness(main["last"], stale, expire), "latest_month": latest.isoformat()}
            now = _market_means(s, commodity_id, country.iso3, main, latest, restricted_ok)
            before = _market_means(s, commodity_id, country.iso3, main, _month_add(latest, -12), restricted_ok)
            both = sorted(set(now) & set(before))
            row["latest_median_price"] = round(median(now.values()), 4) if now else None
            row["latest_markets"] = len(now)
            if both:
                row["yoy_change_pct"] = round(median((now[m] / before[m] - 1) * 100 for m in both), 1)
                row["yoy_matched_markets"] = len(both)
            else:
                row["yoy_change_pct"] = None
                row["yoy_matched_markets"] = 0
                row["yoy_note"] = "No market reported in both the latest month and the same month a year earlier."
            out.append(row)
        return out

    rows = _cached(s, ("commodity", commodity_id, restricted_ok), build)
    return {"commodity": {"id": c.id, "name": c.name, "category": c.category, "hs_codes": c.hs_codes},
            "countries": rows,
            "method": "Year-on-year change: median over markets reporting in both the country's latest month and "
                      "the same month a year earlier of (latest / year-earlier - 1) x 100, using the country's main "
                      "series (retail preferred, then most markets). Descriptive screen only, not an accepted "
                      "product run; prices in different currencies are not compared across countries.",
            "summary": {"countries_with_data": sum(r["availability"] == "available" for r in rows),
                        "countries_missing": sum(r["availability"] == "missing" for r in rows),
                        "countries_with_change": sum(r.get("yoy_change_pct") is not None for r in rows)}}
