"""The rainfall and crop-stress rules, version 2: widespread and lasting, as tested against harvests."""
from datetime import date

import pytest
from sqlalchemy import select

from app.adapters import chirps3
from app.models import Observation
from app.services import watch
from scripts import build_rule_evaluation as E


def _obs(ind, dataset, unit, d, value, **attrs):
    return Observation(record_key=f"{ind}{unit}{d}", dataset_id=dataset, release_id="r", first_release_id="r", ingestion_run_id="i",
                       indicator_id=ind, evidence_type="modelled_estimate", iso3="ETH", geography_level="admin1", geography_label=unit,
                       period_start=d, period_end=d, value=value, availability="available", validation_status="provisional",
                       quality_flags=[], method_version="t", attrs=attrs, restricted=False)


class Rows:
    """Stands in for the database session: the rules read observations only."""

    def __init__(self, rows):
        self.rows = rows

    def scalars(self, q):
        return self.rows


DEKADS = chirps3.dekads(date(2026, 1, 1), date(2026, 12, 11))


def rain(monkeypatch, low_dekads, low_units=("A",), normal=100.0):
    rows = [_obs("rainfall_3m_anomaly_pct", "chirps-v3-admin1", u, d, 50.0 if u in low_units and d in low_dekads else 100.0,
                 n_pixels=w, baseline_total_mm=normal) for d in DEKADS for u, w in (("A", 4), ("B", 6))]
    from app.services import climate
    monkeypatch.setattr(climate, "rain_series", lambda *a, **k: "chirps-v3-admin1")
    monkeypatch.setattr(climate, "latest_period", lambda *a, **k: DEKADS[-1])
    monkeypatch.setattr(climate, "expected_units", lambda *a, **k: {"A": 4.0, "B": 6.0})
    return watch.eval_rain(Rows(rows), "ETH", date(2026, 12, 25))


def test_rain_rule_needs_six_dekads_and_forty_percent(monkeypatch):
    assert rain(monkeypatch, DEKADS[:5]) == []
    c, = rain(monkeypatch, DEKADS[:6])
    assert c.values["dekads"] == 6 and c.values["area_share_deficit_pct"] == 40.0 and c.period_start == date(2026, 1, 1)
    assert c.severity == "watch" and "1991-2020" in c.summary
    monkeypatch.setitem(watch.RULES["W-RAIN-01"]["thresholds"], "area_share_watch_pct", 41.0)
    assert rain(monkeypatch, DEKADS[:6]) == []


def test_rain_rule_leaves_dry_seasons_out(monkeypatch):
    assert rain(monkeypatch, DEKADS[:20], normal=29.0) == []


def test_live_rule_and_the_tested_rule_are_the_same():
    """What was evaluated is what runs: thresholds in the rule equal the version the evaluation chose and accepted."""
    import json
    from pathlib import Path
    doc = json.loads((Path(watch.__file__).parents[1] / "registry" / "data" / "rule_evaluation.json").read_text(encoding="utf-8"))
    for rid, key in (("W-RAIN-01", "area_share_watch_pct"), ("W-ASI-01", "regions_pct")):
        best, th = doc["rules"][rid]["chosen"], watch.RULES[rid]["thresholds"]
        assert best["accepted"] and (th[key], th["min_dekads"]) == (best["pct"], best["dekads"])
        assert watch.RULES[rid]["evaluation"]["peirce"] == best["confirmed_on"]["peirce"]


def test_evaluation_scores_and_choice():
    events = {(c, y): -20.0 if (ord(c) + y) % 4 == 0 else 5.0 for c in "ABCDEFGH" for y in range(2000, 2020)}
    perfect = {k: v <= -10 for k, v in events.items()}
    assert E.evaluate(perfect, events)["peirce"] == 1 and E.evaluate(perfect, events)["informative"]
    always = E.evaluate(dict.fromkeys(events, True), events)
    assert always["hit_rate_pct"] == 100 and always["peirce"] == 0 and not always["informative"]
    import numpy as np
    shares = {k: np.array([60.0] * 6 if bad else [60.0] * 2 + [0.0] * 4) for k, bad in perfect.items()}
    best = E.choose(shares, events, [(30, 1), (30, 6)])
    assert (best["pct"], best["dekads"], best["accepted"]) == (30, 6, True)
    assert best["chosen_on"]["years"][1] < best["confirmed_on"]["years"][0]


def test_asi_rule_reads_the_database(db):
    from app.db import session_scope
    with session_scope() as s:
        assert watch.eval_asi(s, "ETH", date(2026, 12, 25)) == []
        assert s.scalar(select(Observation).limit(1)) is None


@pytest.mark.parametrize("n,expect", [(5, 0), (6, 1)])
def test_asi_rule_needs_half_the_regions_for_six_dekads(n, expect):
    rows = [_obs("agricultural_stress_index", "fao-asis-asi", u, d, 40.0 if u == "A" and i < n else 5.0) for i, d in enumerate(DEKADS) for u in "AB"]

    class S(Rows):
        def scalar(self, q):
            return DEKADS[-1]
    got = watch.eval_asi(S(rows), "ETH", date(2026, 12, 25))
    assert len(got) == expect and (not got or (got[0].values["regions_flagged"], got[0].values["regions_reporting"]) == (1, 2))
