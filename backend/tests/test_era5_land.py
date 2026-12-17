"""ERA5-Land admin-1 temperature and soil moisture processed by the Hub: 0.1 degree zones from the CHIRPS zones,
GRIB headers, CDS job flow, windows, anomalies, ERA5-Land-T -> final, missing key and baseline (no network)."""
import json
from datetime import date
from pathlib import Path

import httpx
import numpy as np
import pytest
from sqlalchemy import select

from app.adapters import chirps3, era5_land
from app.adapters.era5_land import (GRID, Era5LandAdmin1, add_months, coarsen_zones, grib_fields, months,
                                    request_for, retrieve, version_of, zonal_means)
from app.adapters.http import AcquisitionError
from app.db import session_scope
from app.models import Observation, ObservationRevision
from app.pipeline.runner import run_ingestion


# ------------------------------------------------------------------ zones
def _reference(z05, height, width):
    """Plain-loop version of the rule, for comparison."""
    out = np.zeros((height, width), dtype=int)
    for j in range(height):
        for k in range(width):
            sub = [int(z05[r, c]) if 0 <= r < z05.shape[0] and 0 <= c < z05.shape[1] else 0
                   for r in (2 * j - 1, 2 * j) for c in (2 * k - 1, 2 * k)]
            if sub.count(0) >= 3:
                continue
            units = [u for u in sub if u]
            out[j, k] = min(set(units), key=lambda u: (-units.count(u), u))
    return out


def test_coarsen_zones_majority_ties_and_zone_zero():
    z05 = np.array([[1, 1, 2, 2],
                    [1, 1, 2, 2],
                    [0, 0, 2, 4],
                    [0, 3, 0, 0]], dtype="uint16")
    z, shared = coarsen_zones(z05, 3, 3)
    # cell (j, k) covers CHIRPS rows 2j-1..2j and columns 2k-1..2k; outside the window counts as zone 0
    assert z.tolist() == [[0, 1, 0],   # (0,0) [0,0,0,1]: zone 0 holds 3 of 4; (0,1) [0,0,1,2]: tie -> lower index
                          [0, 2, 2],   # (1,1) [1,2,0,2]: majority 2; (1,2) [2,0,4,0]: zone 0 only half, tie -> 2
                          [0, 0, 0]]   # (2,1) [3,0,0,0]
    assert (z == _reference(z05, 3, 3)).all()
    assert set(shared) == {3, 4}  # each holds one sub-cell and wins no cell: they share the cells they overlap
    assert (list(shared[3][0]), list(shared[3][1])) == ([2 * 3 + 1], [1.0])
    assert (list(shared[4][0]), list(shared[4][1])) == ([1 * 3 + 2], [1.0])


def test_coarsen_zones_matches_reference_on_random_grid():
    rng = np.random.default_rng(7)
    z05 = rng.choice([0, 0, 1, 2, 3, 5], size=(21, 17)).astype("uint16")
    z, _ = coarsen_zones(z05, 11, 9)
    assert (z == _reference(z05, 11, 9)).all()
    z2, _ = coarsen_zones(z05.copy(), 11, 9)
    assert z.tobytes() == z2.tobytes()  # deterministic


def test_grids_are_aligned():
    """ERA5-Land values sit on multiples of 0.1 degrees; each 0.1 cell covers exactly 2 x 2 CHIRPS cells."""
    g = chirps3.GRID
    assert (g["west"], g["north"], g["res"] * 2) == (GRID["west"], GRID["north"], GRID["res"])
    assert era5_land.AREA == [GRID["north"], GRID["west"], GRID["north"] - (GRID["height"] - 1) * GRID["res"],
                              GRID["west"] + (GRID["width"] - 1) * GRID["res"]]
    assert 2 * GRID["height"] >= g["height"] + 1 and 2 * GRID["width"] >= g["width"] + 1  # whole CHIRPS window fits
    for r, c in [(0, 0), (1, 1), (1699, 1799), (850, 913)]:
        lat, lon = g["north"] - (r + 0.5) * g["res"], g["west"] + (c + 0.5) * g["res"]
        j, k = (r + 1) // 2, (c + 1) // 2
        assert abs(lat - (GRID["north"] - j * GRID["res"])) < GRID["res"] / 2
        assert abs(lon - (GRID["west"] + k * GRID["res"])) < GRID["res"] / 2


def test_zonal_means_ignore_nan_and_zone_zero_and_weight_shared_units():
    zones = np.array([[1, 1, 2], [1, 0, 2]], dtype="uint16")
    vals = np.array([[2.0, 4.0, np.nan], [6.0, 100.0, np.nan]])
    shared = {3: (np.array([0, 4]), np.array([3.0, 1.0])), 4: (np.array([2]), np.array([1.0]))}
    mean, cells = zonal_means(vals, zones, 4, shared)
    assert mean[1] == 4.0 and cells[1] == 3
    assert np.isnan(mean[2]) and cells[2] == 0  # NaN cells: missing, never zero
    assert mean[3] == (3 * 2.0 + 100.0) / 4 and cells[3] == 2
    assert np.isnan(mean[4]) and cells[4] == 0


# ------------------------------------------------------------------ GRIB headers and fields
def _grib1(param: int, year: int, month: int, expver: bytes) -> bytes:
    pds = bytearray(52)
    pds[0:3] = len(pds).to_bytes(3, "big")
    pds[4], pds[8] = 98, param
    pds[12], pds[13], pds[14], pds[24] = (year - 1) % 100 + 1, month, 1, (year - 1) // 100 + 1
    pds[40] = 1
    pds[45:49] = expver
    body = bytes(pds) + b"7777"
    return b"GRIB" + (8 + len(body)).to_bytes(3, "big") + b"\x01" + body


def test_grib1_headers_give_variable_month_and_expver(tmp_path):
    p = tmp_path / "x.grib"
    p.write_bytes(_grib1(167, 2026, 10, b"0001") + _grib1(39, 2026, 11, b"0005"))
    assert grib_fields(p) == [{"month": date(2026, 10, 1), "var": "t2m", "expver": "0001"},
                              {"month": date(2026, 11, 1), "var": "swvl1", "expver": "0005"}]
    assert version_of("0001", date(2026, 11, 1), date(2026, 11, 1)) == "final"
    assert version_of("0005", date(2026, 9, 1), date(2026, 11, 1)) == "prelim"
    # expver unreadable: the newest PRELIM_MONTHS months count as preliminary
    assert version_of(None, date(2026, 9, 1), date(2026, 11, 1)) == "prelim"
    assert version_of(None, date(2026, 8, 1), date(2026, 11, 1)) == "final"


def test_read_fields_places_a_grib_window_on_the_africa_grid(tmp_path, monkeypatch):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.shutil import copy
    from rasterio.transform import Affine
    a = np.arange(12, dtype="float32").reshape(3, 4)
    a[0, 0] = np.nan
    tif = tmp_path / "x.tif"
    # points 37.9N..37.7N, 25.8W..25.5W: rows 1-3, columns 2-5 of the Africa grid
    with rasterio.open(tif, "w", driver="GTiff", width=4, height=3, count=1, dtype="float32", crs="EPSG:4326",
                       nodata=np.nan, transform=Affine(0.1, 0, -25.85, 0, -0.1, 37.95)) as ds:
        ds.write(a, 1)
    grb = tmp_path / "x.grib"
    copy(tif, grb, driver="GRIB", IDS="REF_TIME=2026-11-01T00:00:00Z")  # GRIB 2, as GDAL writes it
    assert grib_fields(grb) == [{"month": date(2026, 11, 1), "var": None, "expver": None}]
    monkeypatch.setattr(era5_land, "_band_var", lambda tags: "t2m")
    (month, var, expver, out), = list(era5_land.read_fields(grb))
    assert (month, var, expver) == (date(2026, 11, 1), "t2m", None)
    assert out.shape == (GRID["height"], GRID["width"])
    assert np.isnan(out[1, 2]) and out[1, 3] == 1.0 and out[3, 5] == 11.0
    assert np.isnan(out[0]).all() and np.isnan(out[4]).all() and np.isnan(out[:, 6]).all()


# ------------------------------------------------------------------ CDS job flow
def _cds(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_retrieve_submits_polls_and_downloads(tmp_path):
    calls, polls = [], iter(["running", "successful"])

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, req.headers.get("PRIVATE-TOKEN")))
        if req.method == "POST":
            body = json.loads(req.content)
            assert body["inputs"]["area"] == [38, -26, -47, 64]
            assert body["inputs"]["product_type"] == ["monthly_averaged_reanalysis"]
            assert body["inputs"]["variable"] == ["2m_temperature", "volumetric_soil_water_layer_1"]
            return httpx.Response(201, json={"jobID": "j1", "status": "accepted"})
        if req.url.path.endswith("/results"):
            return httpx.Response(200, json={"asset": {"value": {"href": "https://store.example/f.grib",
                                                                  "type": "application/x-grib"}}})
        if req.url.path.endswith("/jobs/j1"):
            return httpx.Response(200, json={"jobID": "j1", "status": next(polls)})
        return httpx.Response(200, content=b"GRIBDATA")

    with _cds(handler) as c:
        job = retrieve(c, request_for(2026, [9, 10]), tmp_path / "f.grib", "k", sleep=lambda s: None)
    assert job["status"] == "successful" and (tmp_path / "f.grib").read_bytes() == b"GRIBDATA"
    assert calls[0] == ("POST", "/api/retrieve/v1/processes/reanalysis-era5-land-monthly-means/execution", "k")
    assert calls[-1] == ("GET", "/f.grib", None)  # the object store gets no token
    assert request_for(2026, [9, 10])["month"] == ["09", "10"]


def test_licence_not_accepted_says_what_to_do(tmp_path):
    with _cds(lambda req: httpx.Response(403, json={"title": "required licences not accepted"})) as c:
        with pytest.raises(AcquisitionError) as e:
            retrieve(c, request_for(2026, [1]), tmp_path / "f.grib", "k", sleep=lambda s: None)
    assert e.value.status == 403 and "accept the licence" in e.value.next_step and "licences" in str(e.value)


def test_failed_job_is_an_error(tmp_path):
    def handler(req):
        if req.method == "POST":
            return httpx.Response(201, json={"jobID": "j2", "status": "failed"})
        return httpx.Response(400, json={"title": "The job has failed", "detail": "no data for 2027"})
    with _cds(handler) as c, pytest.raises(AcquisitionError, match="failed"):
        retrieve(c, request_for(2027, [1]), tmp_path / "f.grib", "k", sleep=lambda s: None)


def test_missing_key_and_missing_baseline(monkeypatch, tmp_path):
    monkeypatch.setattr(era5_land.get_settings(), "cds_api_key", "")
    with pytest.raises(AcquisitionError) as e:
        Era5LandAdmin1().acquire("AFRICA")
    assert "FSH_CDS_API_KEY" in str(e.value) and "Render" in e.value.next_step
    monkeypatch.setattr(era5_land, "LTA_FILE", tmp_path / "absent.json")
    era5_land.load_lta.cache_clear()
    try:
        with pytest.raises(AcquisitionError) as e:
            era5_land.load_lta()
        assert "build_era5_land_lta.py" in e.value.next_step
    finally:
        era5_land.load_lta.cache_clear()
    with pytest.raises(AcquisitionError, match="AFRICA"):
        Era5LandAdmin1().acquire("ETH")


# ------------------------------------------------------------------ windows
TODAY = date(2026, 12, 16)
LATEST = date(2026, 11, 1)


def test_history_loads_in_bounded_chunks(monkeypatch):
    a = Era5LandAdmin1(today=TODAY)
    assert months(date(2025, 11, 1), date(2026, 2, 1)) == [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1),
                                                           date(2026, 2, 1)]
    assert add_months(date(2026, 11, 1), 3) == date(2027, 2, 1)
    monkeypatch.setattr(a, "newest_stored", lambda: None)
    first = a.window(LATEST)
    assert first[0] == era5_land.FIRST_MONTH and len(first) == era5_land.MAX_NEW_MONTHS and a.more_to_load()
    monkeypatch.setattr(a, "newest_stored", lambda: date(2023, 6, 1))
    assert a.more_to_load()  # catching up: carry on after the newest stored month, re-read none
    assert a.window(LATEST) == months(date(2023, 7, 1), date(2023, 12, 1))
    monkeypatch.setattr(a, "newest_stored", lambda: date(2026, 7, 1))
    assert a.window(LATEST) == months(date(2026, 8, 1), date(2026, 11, 1))  # last chunk stops at the latest month
    monkeypatch.setattr(a, "newest_stored", lambda: LATEST)
    assert not a.more_to_load()
    # current: re-read the last 4 months stored (ERA5-Land-T -> final) plus new ones
    assert a.window(date(2026, 12, 1)) == months(date(2026, 8, 1), date(2026, 12, 1))
    assert era5_land.MAX_NEW_MONTHS * 777 * 4 < 28_000  # rows per catch-up run stay under the CHIRPS run's


# ------------------------------------------------------------------ the adapter over the shared pipeline
ZONES = np.array([[1, 1, 2], [2, 0, 3]], dtype="uint16")
UNITS = [{"idx": 1, "iso3": "ETH", "code": "ETH.001", "name": "Tigray", "boundary": "COD-AB ETH.001", "license": "t", "cells": 8},
         {"idx": 2, "iso3": "ETH", "code": "ETH.002", "name": "Afar", "boundary": "COD-AB ETH.002", "license": "t", "cells": 8},
         {"idx": 3, "iso3": "KEN", "code": "KEN.001", "name": "Turkana", "boundary": "COD-AB KEN.001", "license": "t", "cells": 4},
         {"idx": 4, "iso3": "KEN", "code": "KEN.002", "name": "Lamu", "boundary": "COD-AB KEN.002", "license": "t", "cells": 1}]
START = date(2026, 9, 1)


@pytest.fixture()
def fake_cds(monkeypatch):
    state = {"final_until": date(2026, 10, 1), "jobs": []}
    shared = {4: (np.array([0, 2]), np.array([1.0, 1.0]))}
    cells = np.bincount(ZONES.ravel(), minlength=5)
    cells[4] = 2
    zones = {"units": UNITS, "by_idx": {u["idx"]: u for u in UNITS}, "zones": ZONES, "shared": shared,
             "cells": cells, "checksum": "test", "source_checksum": "c", "built": "2026-12-16", "method": "test"}
    lta = {"built": "2026-12-16", "years": [1991, 2020], "zones_checksum": "test", "lta": {
        "1": {"t2m_c": [25.0] * 12, "t2m_sd": [0.5] * 12, "swvl1": [0.25] * 12, "swvl1_sd": [0.05] * 12},
        "2": {"t2m_c": [None] * 12, "t2m_sd": [None] * 12, "swvl1": [0.2] * 12, "swvl1_sd": [0.0] * 12},
        "4": {"t2m_c": [26.0] * 12, "t2m_sd": [1.0] * 12, "swvl1": [0.04] * 12, "swvl1_sd": [0.01] * 12}}}
    monkeypatch.setattr(era5_land, "load_zones", lambda: zones)
    monkeypatch.setattr(era5_land, "load_lta", lambda: lta)
    monkeypatch.setattr(era5_land, "api_key", lambda: "test-key")
    monkeypatch.setattr(era5_land, "latest_month", lambda client: LATEST)

    def fake_retrieve(client, inputs, dest, key, sleep=None):
        state["jobs"].append(inputs)
        return {"job": f"j{len(state['jobs'])}", "status": "successful", "bytes": 0}

    def fake_fields(path):
        inputs = state["jobs"][-1]
        for m in inputs["month"]:
            month = date(int(inputs["year"][0]), int(m), 1)
            final = month <= state["final_until"]
            t = np.full(ZONES.shape, 300.15 if final else 301.15)  # 27 C final, 28 C preliminary
            sm = np.full(ZONES.shape, 0.2)
            t[1, 2] = sm[1, 2] = np.nan  # Turkana's only cell: no ERA5-Land value
            yield month, "t2m", "0001" if final else "0005", t
            yield month, "swvl1", "0001" if final else "0005", sm
    monkeypatch.setattr(era5_land, "retrieve", fake_retrieve)
    monkeypatch.setattr(era5_land, "read_fields", fake_fields)
    return state


def ingest():
    return run_ingestion("era5-land-admin1", "AFRICA", adapter=Era5LandAdmin1(start=START, today=TODAY))


def _obs(s, ind, label, d):
    return s.scalar(select(Observation).where(Observation.dataset_id == "era5-land-admin1",
                                              Observation.indicator_id == ind, Observation.geography_label == label,
                                              Observation.period_start == d))


def test_era5_land_values_anomalies_missing_and_prelim_revision(db, fake_cds):
    r = ingest()
    assert r["status"] == "succeeded", r
    assert r["stats"]["inserted"] == 3 * 4 * 4  # 3 months x 4 units x 4 indicators
    assert fake_cds["jobs"][0]["year"] == ["2026"] and fake_cds["jobs"][0]["month"] == ["09", "10", "11"]
    with session_scope() as s:
        t = _obs(s, "temperature_2m_monthly_c", "Tigray", START)
        assert t.value == pytest.approx(27.0) and t.original_value == pytest.approx(300.15) and t.original_unit == "K"
        assert t.unit == "°C" and t.geography_level == "admin1" and t.boundary_version == "COD-AB ETH.001"
        assert t.evidence_type == "modelled_estimate" and t.period_end == date(2026, 9, 30) and t.attrs["n_pixels"] == 2
        assert not t.quality_flags and t.attrs["expver"] == "0001"
        ta = _obs(s, "temperature_2m_anomaly_c", "Tigray", START)
        assert ta.value == 2.0 and ta.attrs["standardized_anomaly"] == 4.0 and ta.attrs["baseline_mean"] == 25.0
        sa = _obs(s, "soil_moisture_l1_anomaly_pct", "Tigray", START)
        assert sa.value == 80.0 and sa.unit == "% of 1991-2020 average" and sa.attrs["standardized_anomaly"] == -1.0
        nov = _obs(s, "temperature_2m_anomaly_c", "Tigray", LATEST)
        assert nov.value == 3.0 and "prelim" in nov.quality_flags
        afar = _obs(s, "temperature_2m_anomaly_c", "Afar", START)
        assert afar.value is None and afar.availability == "missing" and "baseline" in afar.missing_reason
        assert _obs(s, "soil_moisture_l1_anomaly_pct", "Afar", START).attrs["standardized_anomaly"] is None  # sd 0
        tk = _obs(s, "soil_moisture_l1_m3m3", "Turkana", START)
        assert tk.value is None and tk.availability == "missing" and "No valid ERA5-Land cell" in tk.missing_reason
        assert _obs(s, "soil_moisture_l1_anomaly_pct", "Turkana", START).missing_reason == tk.missing_reason
        lamu = _obs(s, "soil_moisture_l1_anomaly_pct", "Lamu", START)
        assert lamu.value == 500.0 and {"low_baseline", "shared_cells"} <= set(lamu.quality_flags)
        assert _obs(s, "temperature_2m_monthly_c", "Lamu", START).value == pytest.approx(27.0)
    fake_cds["final_until"] = LATEST  # final data for November replace ERA5-Land-T
    r2 = ingest()
    assert r2["status"] == "succeeded" and r2["stats"]["revised"] >= 3, r2
    with session_scope() as s:
        nov = _obs(s, "temperature_2m_monthly_c", "Tigray", LATEST)
        assert nov.value == pytest.approx(27.0) and "prelim" not in nov.quality_flags
        assert "revised_by_provider" in nov.quality_flags
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == nov.id))


def test_year_boundary_splits_jobs(db, fake_cds):
    r = run_ingestion("era5-land-admin1", "AFRICA",
                      adapter=Era5LandAdmin1(start=date(2025, 12, 1), end=date(2026, 1, 1), today=TODAY))
    assert r["status"] == "succeeded", r
    assert [(j["year"], j["month"]) for j in fake_cds["jobs"]] == [(["2025"], ["12"]), (["2026"], ["01"])]


def test_real_zone_grid_derivation():
    z = era5_land.load_zones()
    assert z["zones"].shape == (GRID["height"], GRID["width"]) and z["zones"].dtype == np.uint16
    held = set(np.unique(z["zones"])) - {0}
    assert len(held) + len(z["shared"]) == len(z["units"]) - 1  # all but Jwaneng, which holds no CHIRPS cell either
    assert not held & set(z["shared"])
    assert Path(era5_land.OUT_DIR).name == "era5_land"


def test_climate_summary_shows_era5_land_per_unit_and_national(client, fake_cds):
    assert ingest()["status"] == "succeeded"
    eth = client.get("/api/v1/climate/ETH/summary").json()["temperature_soil"]
    assert eth["available"] and eth["month"] == "2026-11-01" and eth["prelim"] and eth["baseline"] == "1991-2020"
    n = eth["national"]
    assert n["t2m_c"] == pytest.approx(28.0) and n["t2m_anom_c"] == pytest.approx(3.0)  # Afar has no temperature baseline: Tigray only
    assert n["sm_pct"] == pytest.approx(88.9) and n["sm_pct_units"] == 2  # 100 x (0.2x2 + 0.2x2) / (0.25x2 + 0.2x2)
    assert n["sm_units"] == 2 and n["sm_pct_min_share"] == 0.5
    assert n["units"] == 2 and n["units_expected"] == 2
    assert n["units_drier"] == ["Tigray"] and n["units_warmer"] == ["Tigray"] and not n["units_wetter"]
    assert n["units_t_assessed"] == 1 and n["units_sm_assessed"] == 1  # Afar: no temperature baseline, soil sd 0
    tig = next(u for u in eth["units"] if u["unit"] == "Tigray")
    assert tig["t2m_anom"] == 3.0 and tig["sm_pct"] == 80.0 and tig["sm_z"] == -1.0 and tig["prelim"]
    assert [p["month"] for p in eth["series"]] == ["2026-09-01", "2026-10-01", "2026-11-01"]
    assert [p["prelim"] for p in eth["series"]] == [False, False, True]
    assert [p["t2m_anom_c"] for p in eth["series"]] == [2.0, 2.0, 3.0]
    ken = client.get("/api/v1/climate/KEN/summary").json()["temperature_soil"]
    # Lamu's soil normal is near-dry (500 %): flagged, kept per unit, left out of the national % and the counts
    assert ken["national"]["sm_pct"] is None and ken["national"]["units_low_baseline"] == 1
    assert not ken["national"]["units_wetter"]
    assert next(u for u in ken["units"] if u["unit"] == "Lamu")["sm_pct"] == 500.0
    assert ken["national"]["units"] == 1  # Turkana: no valid ERA5-Land cell
    assert client.get("/api/v1/climate/NGA/summary").json()["temperature_soil"]["available"] is False


def test_national_soil_moisture_pct_needs_half_the_units_with_a_value():
    """Units with a near-dry normal are left out of the national %; when they leave fewer than half of the units
    with a value, there is no national % (Mauritania, 1 of 15, in November 2026)."""
    from app.services.climate import _national

    def unit(low, sm=0.1, normal=0.2):
        return {"sm": sm, "sm_normal": normal, "w": 10, "low_baseline": low, "t2m": 20.0, "t2m_anom": 1.0}

    half = _national([unit(False), unit(True)])  # 1 of 2: exactly half is enough
    assert half["sm_pct"] == 50.0 and half["sm_pct_units"] == 1 and half["sm_units"] == 2
    under = _national([unit(False), unit(True), unit(True)])  # 1 of 3
    assert under["sm_pct"] is None and under["sm_pct_units"] == 1 and under["sm_units"] == 3
    assert under["sm_m3m3"] == 0.1 and under["t2m_anom_c"] == 1.0  # the other national figures stay
    none = _national([unit(True), unit(True)])
    assert none["sm_pct"] is None and none["sm_pct_units"] == 0
    no_value = _national([unit(False), {**unit(True), "sm": None}])  # a unit without a value does not count
    assert no_value["sm_pct"] == 50.0 and no_value["sm_units"] == 1
