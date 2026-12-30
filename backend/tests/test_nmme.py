"""NMME seasonal outlook: which season a band is, unit means, missing and dry seasons, the country summary, freshness."""
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import select

from app.adapters import chirps3, nmme
from app.adapters.http import AcquisitionError, Fetched
from app.adapters.nmme import NmmeSeasonalOutlook, season, unit_means
from app.db import session_scope
from app.models import Observation, WatchAlert
from app.pipeline.runner import run_ingestion
from app.services.climate import outlook_category
from app.services.status import indicator_freshness, record_freshness

ISSUE = date(2026, 12, 1)
UNITS = [{"idx": i, "iso3": c, "code": f"{c}.{i:03}", "name": n, "boundary": "COD-AB", "license": "t", "cells": w}
         for i, c, n, w in ((1, "ETH", "Tigray", 300), (2, "ETH", "Afar", 100), (3, "KEN", "Turkana", 100))]


@pytest.fixture()
def fake_nmme(monkeypatch):
    state = {"issue": ISSUE}
    lta = {"1": [20.0] * 36, "2": [1.0] * 36, "3": [20.0] * 36}  # 180 mm a season; Afar 9 mm: usually dry
    monkeypatch.setattr(chirps3, "load_units", lambda: {"units": UNITS, "by_idx": {u["idx"]: u for u in UNITS}, "checksum": "t"})
    monkeypatch.setattr(chirps3, "load_lta", lambda: {"lta": lta})
    monkeypatch.setattr(nmme, "load_weights", lambda: {"unit": np.array([1, 1, 2, 3]), "cell": np.array([0, 1, 1, 2]),
                                                       "n": np.array([200.0, 100.0, 100.0, 100.0]), "size": 4})
    monkeypatch.setattr(nmme, "latest_issue", lambda today: state["issue"])
    monkeypatch.setattr(nmme, "fetch", lambda url, **k: Fetched(url, url.encode(), 200, {"Last-Modified": "Mon, 07 Dec 2026 19:20:16 GMT"}))

    def read_seasons(path, issue):
        for n in range(1, 6):
            a = np.full((3, 181 * 360), np.nan)
            a[:, 0], a[:, 1] = (0.6, 0.2, 0.2), (0.3, 0.4, 0.3)  # cell 2 (Turkana) has no calibrated value
            yield n, a.reshape(3, 181, 360)
    monkeypatch.setattr(nmme, "read_seasons", read_seasons)
    return state


def ingest():
    return run_ingestion("noaa-nmme-seasonal", "AFRICA", adapter=NmmeSeasonalOutlook())


def test_seasons_start_the_month_after_the_issue():
    assert season(ISSUE, 1) == (date(2027, 1, 1), date(2027, 3, 31))
    assert season(ISSUE, 5) == (date(2027, 5, 1), date(2027, 7, 31))
    assert season(date(2026, 7, 1), 5) == (date(2026, 12, 1), date(2027, 2, 28))


def test_file_layout_is_checked_and_the_first_band_is_skipped(tmp_path, monkeypatch):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    first = (2026 - 1960) * 12 + 11
    paths = {}
    for k, v in zip(nmme.TERCILES, (0.5, 0.3, 0.2)):
        paths[k] = tmp_path / f"{k}.tif"
        with rasterio.open(paths[k], "w", driver="GTiff", width=360, height=181, count=7, dtype="float32", nodata=9.0,
                           transform=from_origin(-0.5, 90.5, 1, 1)) as ds:
            for b in range(1, 8):
                ds.write(np.full((181, 360), v if b == 2 else 1 / 3, dtype="float32"), b)
                ds.update_tags(b, NETCDF_DIM_target=str(first + b - 1))
    real = rasterio.open
    monkeypatch.setattr(rasterio, "open", lambda p, *a, **k: real(paths[p.rsplit("prob_", 1)[1]]))
    got = dict(nmme.read_seasons("x.nc", ISSUE))
    assert list(got) == [1, 2, 3, 4, 5]
    assert got[1][:, 0, 0] == pytest.approx([0.5, 0.3, 0.2]) and got[2][0, 0, 0] == pytest.approx(1 / 3)
    with pytest.raises(ValueError, match="target months"):
        next(nmme.read_seasons("x.nc", date(2026, 11, 1)))


def test_unit_means_weight_by_area_and_report_the_share_with_a_value():
    f = np.full((3, 181 * 360), np.nan)
    f[:, 0], f[:, 1] = (0.6, 0.2, 0.2), (0.3, 0.4, 0.3)
    w = {"unit": np.array([1, 1, 2, 2]), "cell": np.array([0, 1, 1, 5]), "n": np.array([3.0, 1.0, 1.0, 3.0]), "size": 3}
    means, share = unit_means(f.reshape(3, 181, 360), w)
    assert means[:, 1] == pytest.approx([0.525, 0.25, 0.225]) and share[1] == 1
    assert means[:, 2] == pytest.approx([0.3, 0.4, 0.3]) and share[2] == 0.25


def test_real_weights_cover_every_unit_cell():
    units, w = chirps3.load_units(), nmme.load_weights()
    assert w["n"].sum() == np.count_nonzero(units["zones"])
    nairobi = next(u["idx"] for u in units["units"] if u["iso3"] == "KEN" and u["name"].startswith("Nairobi"))
    cells = {(90 - int(c) // 360, int(c) % 360) for c in w["cell"][w["unit"] == nairobi]}
    assert (-1, 37) in cells and all(abs(la + 1.3) <= 1.2 and abs(lo - 36.9) <= 1.2 for la, lo in cells)


@pytest.mark.parametrize("p,want", [((50, 30, 20), "below"), ((20, 30, 50), "above"), ((30, 41, 29), "normal"),
                                    ((38, 32, 30), "none"), ((40, 25, 35), "none"), ((33.3, 33.3, 33.4), "none")])
def test_category(p, want):
    assert outlook_category(dict(zip(("below", "normal", "above"), p))) == want
    assert outlook_category(None) is None


def test_outlook_from_load_to_country_summary(client, fake_nmme):
    r = ingest()
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 3 * 5 * 2, r
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.indicator_id == "seasonal_rain_below_normal_prob",
                                               Observation.geography_label == "Tigray", Observation.period_start == date(2027, 1, 1)))
        assert o.value == 50.0 and o.evidence_type == "forecast" and o.publication_date == date(2026, 12, 7)
        assert o.forecast["probabilities_pct"] == {"below": 50.0, "normal": 26.7, "above": 23.3} and o.forecast["issue"] == "2026-12-01"
        k = s.scalar(select(Observation).where(Observation.geography_label == "Turkana").limit(1))
        assert k.value is None and k.availability == "missing" and "no calibrated probability" in k.missing_reason
        assert s.scalar(select(WatchAlert)) is None
    out = client.get("/api/v1/climate/ETH/summary").json()["seasonal_outlook"]
    assert out["issue"] == "2026-12-01" and [x["start"] for x in out["seasons"]][0] == "2027-01-01" and len(out["seasons"]) == 5
    assert out["seasons"][0]["rain"]["area_pct"] == {"below": 75.0, "dry": 25.0}  # Afar's season is usually dry: not counted
    assert out["seasons"][0]["temp"]["area_pct"] == {"below": 75.0, "normal": 25.0}
    assert client.get("/api/v1/climate/KEN/summary").json()["seasonal_outlook"]["seasons"][0]["rain"]["area_pct"] == {"missing": 100.0}
    assert client.get("/api/v1/climate/GHA/summary").json()["seasonal_outlook"]["available"] is False
    assert client.get("/api/v1/climate/ETH/summary").json()["seasonal_outlook"]["freshness"] in ("current", "stale", "expired")  # by today's date
    assert ingest()["status"] == "no_change"
    fake_nmme["issue"] = date(2027, 1, 1)  # the next issue adds records: the December one is kept, the panel shows the new one
    assert ingest()["stats"]["inserted"] == 30
    out = client.get("/api/v1/climate/ETH/summary").json()["seasonal_outlook"]
    assert out["issue"] == "2027-01-01" and [x["start"] for x in out["seasons"]][0] == "2027-02-01"
    assert out["seasons"][0]["rain"]["area_pct"] == {"below": 75.0, "dry": 25.0}


def test_a_changed_file_is_refused(client, fake_nmme, monkeypatch):
    def broken(path, issue):
        raise ValueError("unexpected target months")
        yield
    monkeypatch.setattr(nmme, "read_seasons", broken)
    with pytest.raises(AcquisitionError, match="not as expected"):
        NmmeSeasonalOutlook().acquire("AFRICA")


def test_an_outlook_is_as_fresh_as_its_issue():
    ind = SimpleNamespace(evidence_type="forecast", stale_after_days=50, expire_after_days=80)
    this_month = date.today().replace(day=1)
    end = season(this_month, 5)[1]
    assert indicator_freshness(ind, end) == "current"
    old = nmme.add_months(this_month, -4)
    assert indicator_freshness(ind, season(old, 5)[1]) == "expired"
    assert record_freshness(SimpleNamespace(forecast={"issue": this_month.isoformat()}, period_end=end), ind) == "current"
    measured = SimpleNamespace(evidence_type="observation", stale_after_days=50, expire_after_days=80)
    assert indicator_freshness(measured, end) == "future_dated"


def test_the_forecast_alert_needs_confirmed_skill(client, fake_nmme, monkeypatch):
    from app.services import outlook_skill, watch
    ingest()
    today = date(2026, 12, 20)
    with session_scope() as s:
        monkeypatch.setattr(outlook_skill, "table", lambda: None)
        assert watch.eval_forecast(s, "ETH", today) == []
        cell = {"rpss": 0.08, "real_rpss": 0.05, "roc": 0.66, "years": 27, "real_years": 7, "area_pct": 90}

        def doc(status):
            return {"method": "t", "built": "2026-12-30", "development": [1991, 2018], "real": [2019, 2026], "observations_to": "2026-11", "rules": {},
                    "summary": {"1": {"confirmed": 1, "not_confirmed": 0, "not_tested": 0}},
                    "countries": {"ETH": {"1": {"1": cell | {"status": status}}}}}
        monkeypatch.setattr(outlook_skill, "table", lambda: doc("not_confirmed"))
        assert watch.eval_forecast(s, "ETH", today) == []
        monkeypatch.setattr(outlook_skill, "table", lambda: doc("confirmed"))
        got = watch.eval_forecast(s, "ETH", today)
        assert [(c.period_start, c.period_end) for c in got] == [(date(2027, 1, 1), date(2027, 3, 31))]  # only the season with skill
        assert got[0].values["area_share_pct"] == 100.0 and got[0].values["skill"]["roc"] == 0.66  # Afar's dry season is not counted
        assert watch.eval_forecast(s, "ETH", date(2027, 3, 1)) == []  # the issue is too old
    skill = [x["skill"]["status"] for x in client.get("/api/v1/climate/ETH/summary").json()["seasonal_outlook"]["seasons"]]
    assert skill == ["confirmed"] + ["not_tested"] * 4
