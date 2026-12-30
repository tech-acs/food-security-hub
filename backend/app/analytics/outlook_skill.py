"""Scores NOAA's NMME rainfall outlook against CHIRPS v3. The rules are in scripts/build_outlook_skill.py, fixed before scoring.

Runs only when the table is rebuilt; the API reads the stored result (services/outlook_skill.py).
"""
from datetime import UTC, date, datetime

import numpy as np

METHOD = "nmme-skill/1.0.0"
MIN_DEV_YEARS, MIN_CONF_YEARS, MIN_AREA = 20, 5, 0.5
MIN_RPSS, MIN_ROC, ALPHA = 0.02, 0.60, 0.05
FLIPS = 100_000
BINS = (0, 20, 30, 37, 45, 50, 60, 100)


def categories(totals: np.ndarray, base: np.ndarray) -> np.ndarray:
    """0 below, 1 near, 2 above normal (NaN where unknown) of (year, unit) totals, by each unit's terciles over `base` years."""
    lo, hi = np.nanquantile(totals[base], [1 / 3, 2 / 3], axis=0)
    out = np.where(totals < lo, 0.0, np.where(totals > hi, 2.0, 1.0))
    out[~np.isfinite(totals)] = np.nan
    return out


def rps(p: np.ndarray, cat: np.ndarray) -> np.ndarray:
    """RPS of (year, 3, unit) probabilities against (year, unit) categories."""
    return (p[:, 0] - (cat == 0)) ** 2 + (p[:, 0] + p[:, 1] - (cat <= 1)) ** 2 + 0 * cat


def roc_area(p: np.ndarray, event: np.ndarray, w: np.ndarray) -> float | None:
    """Weighted chance that an event had a higher forecast than a non-event (ties count half)."""
    order = np.argsort(p, kind="stable")
    p, event, w = p[order], event[order], w[order]
    _, group = np.unique(p, return_inverse=True)
    yes, no = np.bincount(group, w * event), np.bincount(group, w * ~event)
    if yes.sum() == 0 or no.sum() == 0:
        return None
    return float((yes * (np.cumsum(no) - no / 2)).sum() / (yes.sum() * no.sum()))


def sign_flip_p(d: np.ndarray, signs: np.ndarray) -> float:
    """One-sided p-value that the mean yearly gain `d` is above zero. `signs`: (flips, at least len(d)) of -1 and 1."""
    return float((1 + np.count_nonzero(signs[:, :len(d)] @ d >= d.sum() - 1e-12)) / (len(signs) + 1))


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    order = np.argsort(p)
    adj = np.minimum.accumulate((p[order] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    out = np.empty(len(p))
    out[order] = np.minimum(adj, 1)
    return out


def yearly(p, cat, area):
    """(score, reference score, share of the area scored) per year, weighted by area."""
    s, ref = rps(p, cat), rps(np.full_like(p, 1 / 3), cat)
    ok = np.isfinite(s)
    w = np.where(ok, area, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(ok, s, 0) @ area / w.sum(1), np.where(ok, ref, 0) @ area / w.sum(1), w.sum(1) / area.sum()


def score(p, cat, area, years, wet, *, dev, conf, signs) -> dict:
    """One country, season and lead. p: (year, 3, unit), cat: (year, unit), wet: units outside their dry season."""
    share = float(area[wet].sum() / area.sum())
    if share < MIN_AREA:
        return {"status": "not_tested", "why": "dry_season", "area_pct": round(100 * share)}
    p, cat, area = p[:, :, wet], cat[:, wet], area[wet]
    s, ref, held = yearly(p, cat, area)
    use = held >= MIN_AREA
    d, c = use & np.isin(years, dev), use & np.isin(years, conf)
    out = {"area_pct": round(100 * share), "years": int(d.sum()), "real_years": int(c.sum())}
    if d.sum() < MIN_DEV_YEARS or c.sum() < MIN_CONF_YEARS:
        return out | {"status": "not_tested", "why": "too_few_years"}

    def pooled(k):
        q, e = p[k, 0].ravel(), cat[k].ravel()
        ok = np.isfinite(q) & np.isfinite(e)
        return roc_area(q[ok], e[ok] == 0, np.tile(area, k.sum())[ok])
    roc, real_roc = pooled(d), pooled(c)
    return out | {"rpss": round(float(1 - s[d].sum() / ref[d].sum()), 4), "p": sign_flip_p((ref - s)[d], signs),
                  "roc": None if roc is None else round(roc, 3), "real_roc": None if real_roc is None else round(real_roc, 3),
                  "real_rpss": round(float(1 - s[c].sum() / ref[c].sum()), 4)}


def decide(rows: list[dict]) -> None:
    """Adds the adjusted p-value and the status to the tested rows of one lead."""
    tested = [r for r in rows if "p" in r]
    if not tested:
        return
    for r, q in zip(tested, benjamini_hochberg(np.array([r["p"] for r in tested])), strict=True):
        r["p_adj"] = round(float(q), 4)
        r["p"] = round(r["p"], 5)
        failed = [k for k, bad in (("rpss", r["rpss"] < MIN_RPSS), ("significance", q >= ALPHA),
                                   ("roc", r["roc"] is None or r["roc"] < MIN_ROC), ("real_forecasts", r["real_rpss"] <= 0)) if bad]
        r["status"] = "not_confirmed" if failed else "confirmed"
        if failed:
            r["failed"] = failed


def reliability(p, cat, area) -> list[dict]:
    """How often 'below normal' happened, by the chance that was forecast (area-weighted unit seasons)."""
    q, e, w = p[:, 0].ravel(), cat.ravel(), np.tile(area, len(p))
    ok = np.isfinite(q) & np.isfinite(e)
    q, e, w = 100 * q[ok], e[ok] == 0, w[ok]
    out = []
    for lo, hi in zip(BINS, BINS[1:], strict=False):
        k = (q >= lo) & ((q < hi) | (hi == 100))
        if k.any():
            out.append({"from": lo, "to": hi, "n": int(k.sum()), "forecast_pct": round(float(np.average(q[k], weights=w[k])), 1),
                        "observed_pct": round(100 * float(np.average(e[k], weights=w[k])), 1)})
    return out


def build(last: date) -> dict:
    from app.adapters import chirps3, nmme
    from scripts.build_outlook_skill import DEVELOPMENT, FC, FIRST_REAL, dekad_file
    meta = chirps3.load_units()
    units = meta["units"]
    idx = np.array([u["idx"] for u in units])
    area = np.array([u["cells"] for u in units], dtype=float)
    iso = np.array([u["iso3"] for u in units])
    years = np.arange(DEVELOPMENT[0], last.year + 1)
    newest = nmme.add_months(last, -1)
    months: dict[date, np.ndarray] = {}
    for y in years:
        for m in range(1, 13):
            d = date(int(y), m, 1)
            files = [dekad_file(x) for x in chirps3.dekads(d, d.replace(day=28))]
            if d <= newest and all(f.exists() for f in files):
                months[d] = sum(np.load(f)[idx] for f in files)
    blank = np.full(len(units), np.nan)
    signs = np.random.default_rng(20261230).choice(np.array([-1.0, 1.0]), size=(FLIPS, len(DEVELOPMENT) + 1))
    base = (years >= 1991) & (years <= 2020)
    results: dict = {}
    pools: dict = {"dev": [], "real": []}
    for start in range(1, 13):
        totals = np.stack([sum(months.get(nmme.add_months(date(int(y), start, 1), k), blank) for k in range(3)) for y in years])
        cat = categories(totals, base)
        normal = np.nanmean(totals[base], axis=0)
        wet = normal >= chirps3.LOW_BASELINE_MM["3m"]
        for lead in nmme.SEASONS:
            p = np.full((len(years), 3, len(units)), np.nan)
            issued = np.array([nmme.add_months(date(int(y), start, 1), -lead).year for y in years])
            for i, y in enumerate(years):
                f = FC / f"{nmme.add_months(date(int(y), start, 1), -lead):%Y%m}.npy"
                if f.exists():
                    p[i] = np.load(f)[lead - 1][:, idx]
            dev, conf = (years[issued < FIRST_REAL], years[issued >= FIRST_REAL])
            for k, ys in (("dev", dev), ("real", conf)):
                sel = np.isin(years, ys)
                pools[k].append((lead, p[sel][:, :, wet], cat[sel][:, wet], area[wet]))
            for c in np.unique(iso):
                u = iso == c
                results.setdefault(lead, {})[(str(c), start)] = score(p[:, :, u], cat[:, u], area[u], years, wet[u],
                                                                     dev=dev, conf=conf, signs=signs)
    for rows in results.values():
        decide(list(rows.values()))
    out: dict = {}
    for lead, rows in results.items():
        for (c, start), r in rows.items():
            out.setdefault(c, {}).setdefault(str(lead), {})[str(start)] = r
    rel = {k: {str(n): reliability_all([x[1:] for x in v if x[0] == n]) for n in nmme.SEASONS} for k, v in pools.items()}
    count = {str(n): {s: sum(r["status"] == s for r in rows.values()) for s in ("confirmed", "not_confirmed", "not_tested")}
             for n, rows in results.items()}
    return {"method": METHOD, "built": datetime.now(UTC).date().isoformat(), "zones_checksum": meta["checksum"],
            "development": [DEVELOPMENT[0], DEVELOPMENT[-1]], "real": [FIRST_REAL, last.year], "observations_to": newest.isoformat()[:7],
            "base_period": [1991, 2020],
            "rules": {"min_rpss": MIN_RPSS, "min_roc": MIN_ROC, "alpha": ALPHA, "min_years": MIN_DEV_YEARS,
                      "min_real_years": MIN_CONF_YEARS, "min_area": MIN_AREA},
            "summary": count, "reliability": rel, "countries": out}


def reliability_all(sets) -> list[dict]:
    q = np.concatenate([np.moveaxis(p, 1, 0)[0].ravel() for p, _, _ in sets])
    e = np.concatenate([c.ravel() for _, c, _ in sets])
    w = np.concatenate([np.tile(a, len(c)) for _, c, a in sets])
    return reliability(np.stack([q, q, q])[None], e[None], w)
