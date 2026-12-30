"""World Bank real-time food prices, WorldPop, WaPOR, NOAA vegetation health, ECMWF seasonal outlook and the admin-1 maps."""
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import select

from app.adapters import c3s_seasonal, chirps3, raster_grid, vhi, wb_rtfp, zone_rasters
from app.adapters.base import Acquired
from app.adapters.http import AcquisitionError
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from app.services.admin1_layers import admin1_layers, country_units, unit_areas
from app.services.climate import outlook_agreement


def loaded(adapter, content: bytes):
    """Run the whole pipeline on a file, without the network."""
    adapter.acquire = lambda scope: Acquired(content=content, source_url="https://example.org/x", content_type="text/csv", release_label="t",
                                             provider_modified_at=None, license="t", provider_metadata={}, suffix=".csv")
    return run_ingestion(adapter.dataset_id, "AFRICA", adapter=adapter)


# ------------------------------------------------------------------ World Bank
def rtfp_line(iso, market, month, index, inflation, coverage="50"):
    return f'{iso},"{market}",{month},XXX,Jul 2026,{coverage},0.9,{index},{inflation}'


HEAD = "\ufeffISO3,mkt_name,DATES,currency,last_survey_point,data_coverage_recent,index_confidence_score,c_food_price_index,inflation_food_price_index"


def test_only_the_national_rows_of_member_states_are_read():
    lines = [HEAD, rtfp_line("KEN", "Nairobi", "2026-08-01", 9, 9), rtfp_line("KEN", "Market Average", "2026-08-01", 1.5, 4),
             rtfp_line("AFG", "Market Average", "2026-08-01", 2, 2)]
    assert [(r["iso3"], r["index"]) for r in wb_rtfp.national_rows(lines, "f")] == [("KEN", "1.5")]
    with pytest.raises(AcquisitionError, match="mkt_name"):
        list(wb_rtfp.national_rows([HEAD.replace("mkt_name", "market")], "f"))


def test_food_price_estimates_load_and_a_double_row_is_flagged(client):
    rows = list(wb_rtfp.national_rows([HEAD, rtfp_line("KEN", "Market Average", "2026-08-01", 1.5, 4), rtfp_line("KEN", "Market Average", "2026-09-01", "", ""),
                                       rtfp_line("COD", "Market Average", "2026-08-01", 2.15, 2.4, 17.7),
                                       rtfp_line("COD", "Market Average", "2026-08-01", 2.19, 4.2, 17.6)], "f"))
    body = ",".join(wb_rtfp.FIELDS.values()) + "\n" + "\n".join(",".join(r[k] for k in wb_rtfp.FIELDS.values()) for r in rows)
    r = loaded(wb_rtfp.RealTimeFoodPrices(), body.encode())
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 4, r
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.iso3 == "COD", Observation.indicator_id == "food_price_index_estimated"))
        assert o.value == 2.15 and o.quality_flags == ["two_national_rows"] and o.attrs["other_index"] == 2.19
        k = s.scalar(select(Observation).where(Observation.iso3 == "KEN", Observation.indicator_id == "food_price_inflation_estimated"))
        assert k.value == 4 and k.period_end == date(2026, 8, 31) and k.evidence_type == "modelled_estimate"


# ------------------------------------------------------------------ rasters per unit
UNITS = [{"idx": 1, "code": "AAA.001", "name": "West", "iso3": "KEN", "cells": 2, "boundary": "t", "license": "CC BY-IGO"},
         {"idx": 2, "code": "BBB.001", "name": "Neighbour", "iso3": "UGA", "cells": 1, "boundary": "t", "license": "CC BY-IGO"}]


@pytest.fixture()
def small_grid(monkeypatch):
    zones = np.zeros((10, 12), dtype=np.uint16)
    zones[1, 1:3], zones[1, 3] = 1, 2
    monkeypatch.setattr(chirps3, "GRID", {"res": 0.05, "north": 1.0, "west": 30.0, "height": 10, "width": 12})
    monkeypatch.setattr(chirps3, "load_units", lambda: {"units": UNITS, "by_idx": {u["idx"]: u for u in UNITS}, "zones": zones, "checksum": "t"})
    return zones


def write_tif(path, a, west, north, res, nodata=-99999.0):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", nodata=nodata, crs="EPSG:4326",
                       transform=from_origin(west, north, res, res)) as ds:
        ds.write(a.astype("float32"), 1)
    return path


def test_people_are_summed_within_their_country(tmp_path, monkeypatch):
    grid = np.zeros((40, 40), dtype="uint8")
    grid[5:10, 5:10], grid[5:10, 10:15] = 1, 2
    monkeypatch.setattr(zone_rasters, "fine_grid", lambda iso: (grid, (4440, 6720), ["KEN.001", "KEN.002"]))  # top left: 1 N, 30 E
    a = np.full((60, 60), -99999.0)
    a[5:10, 5:15] = 1.0  # 25 people in each unit
    a[4, 5] = 5.0        # one cell off the coast of the first
    a[9, 20] = 7.0       # 6 cells from the second
    a[39, 39] = 3.0      # too far from both
    a[59, 59] = 2.0      # outside the grid altogether
    path = write_tif(tmp_path / "ken.tif", a, 30.0, 1.0, 1 / 120)
    got, left = zone_rasters.country_sums(path.as_posix(), "KEN")
    assert got == {"KEN.001": 30.0, "KEN.002": 32.0} and left == 5.0
    with pytest.raises(ValueError, match="unexpected grid"):
        zone_rasters.country_sums(write_tif(tmp_path / "bad.tif", a, 30.004, 1.0, 1 / 120).as_posix(), "KEN")


def test_rasters_are_averaged_on_the_zone_grid(tmp_path, small_grid):
    a = np.full((100, 120), 40.0)
    a[10:20, 10:20], a[10:20, 20:30] = 20.0, -9999.0
    path = write_tif(tmp_path / "v.tif", a, 30.0, 1.0, 0.005, nodata=-9999.0)
    v = raster_grid.read_on_zones(path.as_posix(), scale=0.5)
    mean, cells, share = raster_grid.zone_stats(v, below=15)
    assert mean[1] == pytest.approx(10) and cells[1] == 1 and share[1] == 1 and mean[2] == pytest.approx(20) and share[2] == 0
    with pytest.raises(ValueError, match="unexpected grid"):
        raster_grid.read_on_zones(path.as_posix(), size=(5, 5))


def test_water_use_needs_five_years_for_an_average(client, small_grid, monkeypatch):
    head = b"year,unit,value,cells,average,years\n"
    r = loaded(zone_rasters.WaporEvapotranspiration(), head + b"2024,1,450.0,2,500.0,6\n2024,2,300.0,1,,3\n")
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 4, r
    with session_scope() as s:
        got = {(o.iso3, o.indicator_id): (o.value, o.availability) for o in s.scalars(select(Observation).where(Observation.dataset_id == "fao-wapor-aeti"))}
    assert got[("KEN", "evapotranspiration_pct_of_average")] == (90.0, "available")
    assert got[("UGA", "evapotranspiration_pct_of_average")] == (None, "missing") and got[("UGA", "evapotranspiration_mm")][0] == 300.0


# ------------------------------------------------------------------ vegetation
def test_noaa_weeks_cover_the_year():
    assert vhi.week_of(date(2026, 1, 1)) == (2026, 1) and vhi.week_of(date(2026, 12, 31)) == (2026, 52)
    assert vhi.week_dates(2026, 52) == (date(2026, 12, 24), date(2026, 12, 31)) and vhi.week_dates(2026, 2) == (date(2026, 1, 8), date(2026, 1, 14))
    assert vhi.shift(2027, 1, -1) == (2026, 52)
    assert all(vhi.week_dates(*vhi.week_of(date(2026, m, 15)))[0] <= date(2026, m, 15) <= vhi.week_dates(*vhi.week_of(date(2026, m, 15)))[1] for m in range(1, 13))


def test_vegetation_loads_and_a_mostly_empty_unit_is_missing(client, small_grid):
    r = loaded(vhi.NoaaVegetationHealth(), b"year,week,published,unit,vhi,stress_pct,cells\n2026,50,2026-12-20,1,31.24,60,2\n2026,50,2026-12-20,2,,,0\n")
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 4, r
    with session_scope() as s:
        got = {(o.iso3, o.indicator_id): (o.value, o.availability) for o in s.scalars(select(Observation).where(Observation.dataset_id == "noaa-star-vhi"))}
    assert got[("KEN", "vegetation_health_index")] == (31.2, "available") and got[("KEN", "vegetation_stress_area_pct")][0] == 60
    assert got[("UGA", "vegetation_health_index")] == (None, "missing")


# ------------------------------------------------------------------ ECMWF
def test_chances_compare_the_forecast_with_the_models_own_past():
    past = np.arange(600, dtype=float)[:, None, None] * np.ones((1, 1, 3))
    past[:, 0, 2] = 0  # a cell where it never rains
    now = np.array([0, 100, 150, 300, 599.0])[:, None, None] * np.ones((1, 1, 3))
    now[0, 0, 1] = np.nan
    p = c3s_seasonal.chances(past, now, positive=True)
    assert p[:, 0, 0] == pytest.approx([0.6, 0.2, 0.2]) and np.isnan(p[:, 0, 1]).all() and np.isnan(p[:, 0, 2]).all()


def test_season_values_add_the_right_months(tmp_path, monkeypatch):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    path = tmp_path / "x.tif"
    bands = [(n, lead) for n in (0, 1) for lead in c3s_seasonal.LEADS]
    with rasterio.open(path, "w", driver="GTiff", width=2, height=2, count=len(bands), dtype="float32", transform=from_origin(30, 1, 1, 1)) as ds:
        for b, (n, lead) in enumerate(bands, start=1):
            ds.write(np.full((2, 2), n + 1, dtype="float32"), b)
            ds.update_tags(b, NETCDF_DIM_number=str(n), NETCDF_DIM_forecastMonth=str(lead), NETCDF_DIM_forecast_reference_time="0")
    real = rasterio.open
    monkeypatch.setattr(rasterio, "open", lambda p, *a, **k: real(path))
    got, _ = c3s_seasonal.read_seasons(tmp_path / "x.nc", "prate", 12)  # December issue: January to March is season 1
    assert got[1].shape == (2, 2, 2) and got[1][0, 0, 0] == pytest.approx(31 + 28.25 + 31) and got[1][1, 0, 0] == pytest.approx(2 * 90.25)
    assert got[3][0, 0, 0] == pytest.approx(31 + 30 + 31)  # March to May
    monkeypatch.setattr(c3s_seasonal, "LEADS", range(2, 6))
    with pytest.raises(ValueError, match="lead month"):
        c3s_seasonal.read_seasons(tmp_path / "x.nc", "prate", 12)


def test_the_newest_issue_waits_for_the_release_day():
    assert c3s_seasonal.newest_issue(date(2026, 12, 6)) == date(2026, 11, 1) and c3s_seasonal.newest_issue(date(2026, 12, 7)) == date(2026, 12, 1)


def test_unit_weights_follow_the_file_grid(small_grid):
    from rasterio.transform import from_origin
    w = c3s_seasonal.unit_weights(from_origin(29, 3, 1, 1), 5, 5)  # cell (2, 1) spans 30 to 31 E and 0 to 1 N
    assert list(w["cell"]) == [11, 11] and list(w["n"]) == [2, 1]
    with pytest.raises(ValueError, match="does not cover"):
        c3s_seasonal.unit_weights(from_origin(31, 3, 1, 1), 5, 5)


def test_agreement_counts_area_outside_the_dry_season():
    def side(cats, season):
        return {"available": True, "seasons": [{"season": season, "start": date(2027, 1, 1), "end": date(2027, 3, 31)}],
                "units": [{"code": str(i), "cells": 100, "rain": {season: {"category": c}}} for i, c in enumerate(cats)]}
    got = outlook_agreement(side(["below", "above", "below", "dry", "none"], 1), side(["below", "above", "above", "below", "below"], 2))
    assert got == [{"start": date(2027, 1, 1), "end": date(2027, 3, 31), "both_below": 25.0, "both_above": 25.0, "opposite": 25.0}]
    assert outlook_agreement({"available": False}, side(["below"], 1)) == []


# ------------------------------------------------------------------ maps
def test_every_member_state_has_a_map_and_every_unit_an_area():
    from app.registry.countries import COUNTRIES
    for c in COUNTRIES:
        _, country = country_units(c[0])
        assert country and all(u["d"].startswith("M") for u in country["units"]), c[0]
        areas = unit_areas(c[0])
        assert {u["pcode"] for u in country["units"]} == set(areas) and all(v > 0 for v in areas.values()), c[0]
    assert 570_000 < sum(unit_areas("KEN").values()) < 595_000  # about 583,000 km2


def test_the_map_serves_the_newest_period_and_counts_people(client):
    idx = {u["code"]: u["idx"] for u in chirps3.load_units()["units"]}
    units = [u["pcode"] for u in country_units("RWA")[1]["units"]]
    a, b = idx[units[0]], idx[units[1]]
    loaded(vhi.NoaaVegetationHealth(), f"year,week,published,unit,vhi,stress_pct,cells\n2026,49,,{a},,99,9999\n2026,50,,{a},30,80,9999\n2026,50,,{b},,20,9999\n".encode())
    loaded(zone_rasters.WorldPopAdmin1(), f"year,unit,value,cells,average,years\n2026,{a},1000,1,,\n2026,{b},3000,1,,\n".encode())
    out = client.get("/api/v1/climate/RWA/admin1-map").json()
    got = {x["id"]: x for x in out["layers"]}
    assert set(got) == {"vhi", "stress", "density"} and got["stress"]["values"] == {units[0]: 80, units[1]: 20}
    assert got["density"]["people"][units[1]] == 3000 and got["density"]["values"][units[1]] > 0
    assert got["density"]["freshness"] == "current"  # an estimate for the whole current year is not out of date
    assert out["people_under_stress"] == {"units": 1, "of_units": 5, "people": 1000, "pct": 25.0, "min_area_pct": 50}
    with session_scope() as s:
        assert admin1_layers(s, "GHA")["available"] is False and admin1_layers(s, "ZZZ")["available"] is False


def test_new_sources_never_enter_a_rule_or_the_observed_prices():
    from app.services.watch import RULES
    assert not any("c3s" in str(r["inputs"]).lower() or "rtfp" in str(r["inputs"]).lower() for r in RULES.values())
    assert SimpleNamespace(e=wb_rtfp.INDICATORS).e.keys() == {"food_price_index_estimated", "food_price_inflation_estimated"}


def test_reduced_copies_and_oversized_files_are_read_in_small_parts(tmp_path, monkeypatch):
    """The coarsest copy with four cells across a zone cell is used; a population file is read window by window."""
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin

    from app.adapters import raster_grid, zone_rasters
    path = tmp_path / "fine.tif"
    values = np.random.default_rng(1).integers(100, 200, (1024, 1024)).astype("int32")
    with rasterio.open(path, "w", driver="GTiff", width=1024, height=1024, count=1, dtype="int32", crs="EPSG:4326", nodata=-9999,
                       tiled=True, blockxsize=256, blockysize=256, transform=from_origin(30, 10, 0.003, 0.003)) as d:
        d.write(values, 1)
        d.build_overviews([2, 4, 8], Resampling.average)
    levels, real = [], rasterio.open
    monkeypatch.setattr(rasterio, "open", lambda *a, **k: (levels.append(k.get("overview_level")), real(*a, **k))[1])
    v = raster_grid.read_on_zones(path.as_posix(), size=(1024, 1024))
    assert levels == [None, 1]  # factor 4
    assert abs(np.nanmean(v) - values.mean()) < 0.5

    iso = "RWA"
    grid, (top, left), codes = zone_rasters.fine_grid(iso)
    r, c = (int(x[0]) for x in np.nonzero(grid))
    people = np.zeros((grid.shape[0] + 40, grid.shape[1] + 40), dtype="float32")
    people[r + 20, c + 20], people[-1, -1] = 12.5, 3
    pop = tmp_path / "pop.tif"
    t = from_origin(-26 + (left - 20) / 120, 38 - (top - 20) / 120, 1 / 120, 1 / 120)
    with real(pop, "w", driver="GTiff", width=people.shape[1], height=people.shape[0], count=1, dtype="float32",
              crs="EPSG:4326", transform=t) as d:
        d.write(people, 1)
    monkeypatch.setattr(zone_rasters, "WINDOW", 64)
    got, out = zone_rasters.country_sums(pop.as_posix(), iso)
    assert got[codes[grid[r, c] - 1]] == 12.5 and out == 3 and sum(got.values()) == 12.5
