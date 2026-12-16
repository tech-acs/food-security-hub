"""CHIRPS v3 admin-1 rainfall processed by the Hub: grid window, zonal means, anomalies, prelim -> final, series."""
import re
from datetime import date

import numpy as np
import pytest
from sqlalchemy import select

from app.adapters import chirps3
from app.adapters.chirps3 import GRID, Chirps3Admin1, dekad_index, dekads, prev_dekad, raster_url, zonal_means
from app.db import session_scope
from app.models import Observation, ObservationRevision, ProductRun, WatchAlert
from app.pipeline.runner import run_ingestion
from app.services import watch
from app.services.climate import rain_series, run_rainfall_summary
from tests.test_m6_baseline_climate import ingest_rain, rain_file


def test_dekad_helpers_and_urls():
    assert dekad_index(date(2026, 1, 1)) == 0 and dekad_index(date(2026, 12, 21)) == 35
    assert prev_dekad(date(2026, 3, 1)) == date(2026, 2, 21) and prev_dekad(date(2026, 3, 21)) == date(2026, 3, 11)
    assert dekads(date(2026, 11, 15), date(2026, 12, 5)) == [date(2026, 11, 11), date(2026, 11, 21), date(2026, 12, 1)]
    assert raster_url(date(2026, 10, 21)).endswith("/chirps-dekad/v3.0/2026/10/21/chirps-v3.0.2026.10.3.tif")
    assert "/chirps-dekad-prelim/v3.0/2026/12/01/chirps-v3.0.2026.12.1.tif" in raster_url(date(2026, 12, 1), prelim=True)


def test_read_window_takes_the_africa_window_of_the_global_grid(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import Affine
    h, w = GRID["global_height"], GRID["global_width"]
    cols = np.arange(w, dtype="float32")
    data = np.tile(cols + 1e6, (h, 1))
    data[GRID["row_off"]] = cols  # only the window's first row carries the bare column number
    path = tmp_path / "global.tif"
    with rasterio.open(path, "w", driver="GTiff", width=w, height=h, count=1, dtype="float32", nodata=-9999.0,
                       crs="EPSG:4326", transform=Affine(0.05000000074505806, 0, -180, 0, -0.05000000074505806, 60),
                       compress="deflate", tiled=True, blockxsize=512, blockysize=512) as ds:
        ds.write(data, 1)
    a = chirps3.read_window(str(path))
    assert a.shape == (GRID["height"], GRID["width"])
    assert a[0, 0] == GRID["col_off"] and a[0, -1] == GRID["col_off"] + GRID["width"] - 1
    assert a[1, 0] == GRID["col_off"] + 1e6
    assert GRID["west"] == -180 + GRID["col_off"] * 0.05 and GRID["north"] == 60 - GRID["row_off"] * 0.05


def test_zonal_means_ignore_nodata_negative_and_zone_zero():
    zones = np.array([[1, 1, 2], [1, 0, 2]])
    vals = np.array([[2.0, 4.0, np.nan], [6.0, 100.0, -9999.0]])
    mean, cells = zonal_means(vals, zones, 2, nodata=-9999.0)
    assert mean[1] == 4.0 and cells[1] == 3
    assert np.isnan(mean[2]) and cells[2] == 0


# ------------------------------------------------------------------ the adapter over the shared pipeline
ZONES = np.array([[1, 1, 2, 2], [1, 1, 2, 2], [3, 3, 0, 0], [3, 3, 0, 0]], dtype="uint16")
UNITS = [{"idx": 1, "iso3": "ETH", "code": "ETH.001", "name": "Tigray", "boundary": "COD-AB ETH.001", "license": "t", "cells": 4},
         {"idx": 2, "iso3": "ETH", "code": "ETH.002", "name": "Afar", "boundary": "COD-AB ETH.002", "license": "t", "cells": 4},
         {"idx": 3, "iso3": "KEN", "code": "KEN.001", "name": "Turkana", "boundary": "COD-AB KEN.001", "license": "t", "cells": 4}]
START, TODAY = date(2026, 11, 11), date(2026, 12, 12)


@pytest.fixture()
def fake_rasters(monkeypatch):
    state = {"final_until": START}
    units = {"units": UNITS, "by_idx": {u["idx"]: u for u in UNITS}, "zones": ZONES, "checksum": "test",
             "built": "2026-12-15", "method": "test grid"}
    lta = {"lta": {"1": [10.0] * 36, "2": [10.0] * 36, "3": [1.0] * 36}, "built": "2026-12-15", "years": [1991, 2020]}
    monkeypatch.setattr(chirps3, "load_units", lambda: units)
    monkeypatch.setattr(chirps3, "load_lta", lambda: lta)

    def head_ok(client, url):
        y, m, k = re.search(r"(\d{4})\.(\d{2})\.(\d)\.tif$", url).groups()
        d = date(int(y), int(m), {"1": 1, "2": 11, "3": 21}[k])
        return "prelim" in url or d <= state["final_until"]

    def read_window(url):
        a = np.full((4, 4), 5.0)  # final: 5 mm per dekad everywhere
        if "prelim" in url:
            a[:2, :2] = 2.0  # preliminary Tigray: 2 mm
        a[0, 3] = np.nan  # one Afar cell without data
        return a
    monkeypatch.setattr(chirps3, "head_ok", head_ok)
    monkeypatch.setattr(chirps3, "read_window", read_window)
    return state


def ingest_v3():
    return run_ingestion("chirps-v3-admin1", "AFRICA", adapter=Chirps3Admin1(start=START, today=TODAY))


def _obs(s, ind, label, d):
    return s.scalar(select(Observation).where(Observation.dataset_id == "chirps-v3-admin1",
                                              Observation.indicator_id == ind, Observation.geography_label == label,
                                              Observation.period_start == d))


def test_chirps3_anomalies_prelim_revision_and_series_separation(db, fake_rasters):
    r = ingest_v3()
    assert r["status"] == "succeeded", r
    assert r["stats"]["inserted"] == 3 * 3 * 3  # 3 target dekads x 3 units x 3 indicators; lookback not stored
    with session_scope() as s:
        rain = _obs(s, "rainfall_dekad_mm", "Tigray", START)
        assert rain.value == 5.0 and rain.iso3 == "ETH" and rain.attrs["n_pixels"] == 4 and not rain.quality_flags
        assert rain.geography_level == "admin1" and rain.boundary_version == "COD-AB ETH.001"
        assert _obs(s, "rainfall_dekad_mm", "Afar", START).attrs["n_pixels"] == 3
        a3 = _obs(s, "rainfall_3m_anomaly_pct", "Tigray", START)
        assert a3.value == 50.0 and a3.unit == "% of 1991-2020 average" and a3.attrs["baseline_total_mm"] == 90.0
        a1 = _obs(s, "rainfall_1m_anomaly_pct", "Tigray", date(2026, 11, 21))
        assert a1.value == 40.0 and "prelim" in a1.quality_flags  # (5 + 5 + 2) / 30
        ken = _obs(s, "rainfall_1m_anomaly_pct", "Turkana", START)
        assert ken.value == 500.0 and "low_baseline" in ken.quality_flags  # 15 mm on a 3 mm baseline
        assert s.scalar(select(Observation).where(Observation.dataset_id == "chirps-v3-admin1",
                                                  Observation.period_start < START)) is None
    fake_rasters["final_until"] = date(2026, 11, 21)  # the final raster for 21 November is out
    r2 = ingest_v3()
    assert r2["status"] == "succeeded" and r2["stats"]["revised"] >= 3, r2
    with session_scope() as s:
        rain = _obs(s, "rainfall_dekad_mm", "Tigray", date(2026, 11, 21))
        assert rain.value == 5.0 and "prelim" not in rain.quality_flags and "revised_by_provider" in rain.quality_flags
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == rain.id))


def test_rainfall_summary_and_watch_use_one_series(db, fake_rasters):
    assert ingest_rain(rain_file())["status"] == "succeeded"  # v2 history for ETH (WFP units ET01-ET03)
    with session_scope() as s:  # the v2 history is retired: never chosen automatically
        assert rain_series(s, "ETH", "rainfall_3m_anomaly_pct") is None
        assert rain_series(s, "ETH", "rainfall_3m_anomaly_pct", "wfp-hdx-rainfall") == "wfp-hdx-rainfall"
    assert ingest_v3()["status"] == "succeeded"
    with session_scope() as s:
        assert rain_series(s, "ETH", "rainfall_3m_anomaly_pct") == "chirps-v3-admin1"
        run = run_rainfall_summary(s, iso3="ETH", dekad=START)
        assert run.params["series"] == "chirps-v3-admin1" and run.outputs["units_expected"] == 2  # no WFP unit
        assert run.outputs["baseline"] == "1991-2020" and "1991-2020" in run.outputs["interpretation"]
        assert run.outputs["area_share_deficit_pct"] == 100.0  # both units at 50%
        old = run_rainfall_summary(s, iso3="ETH", dekad=date(2026, 11, 21), series="wfp-hdx-rainfall")
        assert old.outputs["units_expected"] == 3 and old.outputs["baseline"] == "1989-2018"
        s.flush()
        assert s.scalar(select(ProductRun).where(ProductRun.id == run.id)).status == "accepted"
        stats = watch.evaluate(s, ["W-RAIN-01"], ["ETH"], today=TODAY)
        assert stats["created"] == 1
        alert = s.scalars(select(WatchAlert)).one()
        assert "1991-2020" in alert.summary and "CHIRPS v3" in alert.summary


def test_history_loads_in_bounded_chunks(monkeypatch):
    a = Chirps3Admin1(today=TODAY)
    monkeypatch.setattr(a, "newest_stored", lambda: None)
    assert a.window() == (chirps3.FIRST_DEKAD, chirps3.MAX_NEW_DEKADS) and a.more_to_load()
    monkeypatch.setattr(chirps3, "head_ok", lambda client, url: "prelim" not in url)
    todo = a.plan(chirps3.FIRST_DEKAD, TODAY, None, chirps3.MAX_NEW_DEKADS)
    assert len(todo) == chirps3.LOOKBACK + chirps3.MAX_NEW_DEKADS and todo[0][0] == date(2020, 10, 11)
    monkeypatch.setattr(a, "newest_stored", lambda: date(2026, 12, 1))
    assert a.window() == (date(2026, 10, 1), chirps3.REFRESH_DEKADS + chirps3.MAX_NEW_DEKADS)
    assert not a.more_to_load()
    monkeypatch.setattr(a, "newest_stored", lambda: date(2023, 6, 21))
    assert a.more_to_load()  # still catching up: the scheduled refresh runs another chunk
    # ... which carries on after the newest stored dekad and re-reads none (memory on the 512 MB host)
    assert a.window() == (date(2023, 7, 1), chirps3.MAX_NEW_DEKADS) and chirps3.MAX_NEW_DEKADS <= 12
