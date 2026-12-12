"""Cadre Harmonisé (FSNWG file on HDX): per country x situation x reference period, the latest cycle's totals over
the areas analysed; a later cycle revises the same record; partial analyses and IPC rows are labelled."""
import io
from datetime import date

import pandas as pd
from sqlalchemy import select

from app.adapters.base import uses_africa_scope
from app.adapters.cadre_harmonise import FsnwgCadreHarmonise, reference_period
from app.db import session_scope
from app.models import Observation, ObservationRevision
from app.pipeline.runner import run_ingestion
from tests.test_m6_baseline_climate import fixture

COLS = ["adm0_name", "adm0_pcod2", "adm0_pcod3", "adm0_5_name", "adm0_5_pcod2", "adm1_name", "adm1_pcod2",
        "adm1_5_name", "adm1_5_pcod2", "adm2_name", "adm2_pcod2", "adm2_5_name", "adm2_5_pcod2", "adm3_name",
        "adm3_pcod2", "exercise_code", "exercise_label", "exercise_year", "chtype", "reference_code",
        "reference_label", "reference_year", "population", "phase_class", "phase1", "phase2", "phase3", "phase4",
        "phase5", "phase35", "notes", "usethisperiod"]


def area(iso3, adm1, adm2, ex, situation, ref, pop, phases, use="Y", phase35=None):
    (ex_year, ex_code, ex_label), (ref_year, ref_code, ref_label) = ex, ref
    p = dict(zip(("phase1", "phase2", "phase3", "phase4", "phase5"), phases))
    return {"adm0_name": iso3, "adm0_pcod2": iso3[:2], "adm0_pcod3": iso3, "adm1_name": adm1, "adm1_pcod2": adm1[:4],
            "adm2_name": adm2, "adm2_pcod2": adm2, "exercise_code": ex_code, "exercise_label": ex_label,
            "exercise_year": ex_year, "chtype": situation, "reference_code": ref_code, "reference_label": ref_label,
            "reference_year": ref_year, "population": pop, "phase_class": 3 if phases[2] else 1, **p,
            "phase35": sum(phases[2:]) if phase35 is None else phase35, "usethisperiod": use}


NOV25, MAR26 = (2025, 1, "Sep-Dec"), (2026, 2, "Jan-May")
SEP_DEC_25, JAN_MAY_26, JUN_AUG_26 = (2025, 1, "Sep-Dec"), (2026, 2, "Jan-May"), (2026, 3, "Jun-Aug")


def workbook(rows) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(rows).reindex(columns=COLS).to_excel(buf, index=False)
    return buf.getvalue()


def base_rows():
    return [
        # Nigeria, November 2025 cycle: current Sep-Dec 2025 and a projection for Jun-Aug 2026
        area("NGA", "Borno", "Maiduguri", NOV25, "current", SEP_DEC_25, 1000, (500, 300, 150, 50, 0)),
        area("NGA", "Yobe", "Damaturu", NOV25, "current", SEP_DEC_25, 1000, (700, 200, 100, 0, 0)),
        area("NGA", "Borno", "Maiduguri", NOV25, "projected", JUN_AUG_26, 1000, (400, 300, 200, 100, 0), use="N"),
        area("NGA", "Yobe", "Damaturu", NOV25, "projected", JUN_AUG_26, 1000, (600, 200, 200, 0, 0), use="N"),
        # An older cycle's row for the same period with a wrong reference_code (seen in the real file)
        area("NGA", "Borno", "Bama", (2024, 1, "Sep-Dec"), "projected", (2026, 1, "Jun-Aug"), 50, (50, 0, 0, 0, 0)),
        # March 2026 cycle re-projects Jun-Aug 2026 (supersedes November) and covers only one area for Jan-May
        area("NGA", "Borno", "Maiduguri", MAR26, "projected", JUN_AUG_26, 1100, (400, 300, 300, 100, 0)),
        area("NGA", "Yobe", "Damaturu", MAR26, "projected", JUN_AUG_26, 1100, (700, 200, 200, 0, 0)),
        area("NGA", "Yobe", "Damaturu", MAR26, "current", JAN_MAY_26, 500, (300, 100, 100, 0, 0)),
        # Central African Republic rows are IPC analyses; phase35 in the file disagrees with phases 3-5
        area("CAF", "Vakaga", "Birao", NOV25, "current", SEP_DEC_25, 400, (100, 100, 150, 50, 0), phase35=10),
        # Outside scope: no country code
        {**area("NGA", "Borno", "Maiduguri", NOV25, "current", SEP_DEC_25, 1, (1, 0, 0, 0, 0)), "adm0_pcod3": None},
    ]


def obs(s, iso3, indicator, start):
    return s.scalars(select(Observation).where(Observation.dataset_id == "fsnwg-cadre-harmonise",
                                               Observation.iso3 == iso3, Observation.indicator_id == indicator,
                                               Observation.period_start == start)).all()


def test_reference_periods():
    assert reference_period("Jun-Aug", 2026) == (date(2026, 6, 1), date(2026, 8, 31))
    assert reference_period("Sep-Dec", 2025) == (date(2025, 9, 1), date(2025, 12, 31))
    assert reference_period("Oct-Feb", 2025) == (date(2025, 10, 1), date(2026, 2, 28))
    assert uses_africa_scope("fsnwg-cadre-harmonise") and uses_africa_scope("wb-wdi-population")
    assert not uses_africa_scope("wfp-hdx-food-prices")


def test_latest_cycle_per_period_with_labels_and_revision(db):
    adapter = fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx")
    r = run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=adapter)
    assert r["status"] == "succeeded", r
    with session_scope() as s:
        # Jun-Aug 2026 projection: one record, from the March 2026 cycle, not the superseded November figures
        (p3,) = obs(s, "NGA", "acute_fi_phase3plus", date(2026, 6, 1))
        assert p3.value == 600 and p3.evidence_type == "projection" and p3.represented_population == 2200
        assert p3.attrs["analysis_cycle"] == "Jan-May 2026" and p3.attrs["earlier_cycles_for_period"] == 2
        assert p3.attrs["phases"]["phase4"] == 100 and p3.attrs["share_phase3plus_pct"] == 27.3
        (cur,) = obs(s, "NGA", "acute_fi_phase3plus", date(2025, 9, 1))
        assert cur.value == 300 and cur.evidence_type == "consensus_classification" and cur.period_end == date(2025, 12, 31)
        assert cur.attrs["classification_system"] == "Cadre Harmonisé"
        # One area of two analysed in Jan-May 2026: flagged as partial, never read as a national figure
        (part,) = obs(s, "NGA", "acute_fi_population_analysed", date(2026, 1, 1))
        assert part.value == 500 and "partial_area_coverage" in part.quality_flags
        assert "partial_area_coverage" not in cur.quality_flags
        (caf,) = obs(s, "CAF", "acute_fi_phase3plus", date(2025, 9, 1))
        assert caf.attrs["classification_system"] == "IPC" and caf.value == 200  # phase 3 + 4 + 5, not the file's 10
        assert "IPC" in caf.original_provider

    # A later file revises the Jun-Aug 2026 projection: same record, new value, history kept
    rows = base_rows() + [area("NGA", "Borno", "Maiduguri", (2026, 3, "Jun-Aug"), "projected", JUN_AUG_26, 1100,
                               (300, 300, 400, 100, 0)),
                          area("NGA", "Yobe", "Damaturu", (2026, 3, "Jun-Aug"), "projected", JUN_AUG_26, 1100,
                               (700, 200, 200, 0, 0))]
    r2 = run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=fixture(FsnwgCadreHarmonise, workbook(rows), ".xlsx"))
    assert r2["status"] == "succeeded", r2
    with session_scope() as s:
        (p3,) = obs(s, "NGA", "acute_fi_phase3plus", date(2026, 6, 1))
        assert p3.value == 700 and p3.attrs["analysis_cycle"] == "Jun-Aug 2026"
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == p3.id)) is not None


def test_schema_change_is_quarantined(db):
    bad = workbook([{k: v for k, v in area("NGA", "Borno", "Maiduguri", NOV25, "current", SEP_DEC_25, 1,
                                           (1, 0, 0, 0, 0)).items() if k != "phase35"}])
    buf = io.BytesIO()
    pd.read_excel(io.BytesIO(bad)).drop(columns=["phase35"]).to_excel(buf, index=False)
    r = run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=fixture(FsnwgCadreHarmonise, buf.getvalue(), ".xlsx"))
    assert r["status"] in ("failed", "quarantined"), r


def test_api_ingestion_runs_in_a_child_process_and_records_a_dead_child(db, monkeypatch):
    """The endpoint's worker starts `app.cli ingest` in a separate process; a child that dies without recording a
    result (e.g. out of memory) leaves no run marked 'running'."""
    import subprocess
    from types import SimpleNamespace

    from app.api import operations
    from app.models import IngestionRun
    calls = []

    def dead_child(args, **kw):
        calls.append(args)
        with session_scope() as s:  # the child got as far as opening its run, then was killed
            s.add(IngestionRun(dataset_id="fsnwg-cadre-harmonise", scope="AFRICA", trigger="api"))
        return SimpleNamespace(returncode=-9, stderr="Killed")
    monkeypatch.setattr(subprocess, "run", dead_child)
    operations._run_bg("fsnwg-cadre-harmonise", ["AFRICA"], "admin-id")
    assert calls[0][1:] == ["-m", "app.cli", "ingest", "fsnwg-cadre-harmonise", "--country", "AFRICA",
                            "--trigger", "api", "--actor", "admin-id"]
    with session_scope() as s:
        (run,) = s.scalars(select(IngestionRun).where(IngestionRun.dataset_id == "fsnwg-cadre-harmonise")).all()
        assert run.status == "failed" and "code -9" in run.error and run.finished_at is not None
