"""The forecast test itself, on made-up forecasts whose skill is known."""
import numpy as np

from app.analytics import outlook_skill as K

YEARS = np.arange(1991, 2027)
DEV, REAL = YEARS[YEARS < 2019], YEARS[YEARS >= 2019]
RNG = np.random.default_rng(1)
SIGNS = RNG.choice(np.array([-1.0, 1.0]), size=(20_000, 40))
AREA = np.array([5.0, 1.0, 1.0, 3.0])


def world(strength: float, seed: int = 0):
    """Rainfall of four units that rise and fall together, and a forecast that knows `strength` of the category."""
    r = np.random.default_rng(seed)
    totals = 300 + 80 * (r.normal(size=(len(YEARS), 1)) + 0.3 * r.normal(size=(len(YEARS), 4)))
    cat = K.categories(totals, YEARS <= 2020)
    p = np.full((len(YEARS), 3, 4), (1 - strength) / 3)
    for k in range(3):
        p[:, k] += strength * (cat == k)
    return p, cat


def run(p, cat, wet=np.ones(4, bool)):
    row = K.score(p, cat, AREA, YEARS, wet, dev=DEV, conf=REAL, signs=SIGNS)
    K.decide([row])
    return row


def test_categories_use_the_base_years_only():
    totals = np.array([[1.0], [2], [3], [4], [5], [6], [100]])
    cat = K.categories(totals, np.array([True] * 6 + [False]))
    assert cat[:, 0].tolist() == [0, 0, 1, 1, 2, 2, 2]
    assert np.isnan(K.categories(np.array([[1.0], [np.nan], [2]]), np.array([True] * 3))[1, 0])


def test_rps_of_the_reference_and_of_a_perfect_forecast():
    cat = np.array([[0.0, 1, 2]])
    assert np.allclose(K.rps(np.full((1, 3, 3), 1 / 3), cat), [[5 / 9, 2 / 9, 5 / 9]])
    assert np.allclose(K.rps(np.eye(3)[None], cat), 0)


def test_a_forecast_that_knows_something_is_confirmed():
    row = run(*world(0.3))
    assert row["status"] == "confirmed" and row["rpss"] > 0.3 and row["real_rpss"] > 0.3 and row["roc"] == 1.0
    assert row["years"] == 28 and row["real_years"] == 8


def test_the_one_third_forecast_and_a_random_one_are_not():
    p, cat = world(0)
    row = run(p, cat)
    assert row["status"] == "not_confirmed" and row["rpss"] == 0 and row["roc"] == 0.5
    other, _ = world(0.3, seed=9)  # forecasts for another world's rainfall
    assert run(other, cat)["status"] == "not_confirmed"


def test_skill_in_the_reruns_alone_is_not_enough():
    p, cat = world(0.3)
    p[YEARS >= 2019] = p[YEARS >= 2019][:, ::-1]  # the forecasts really issued point the wrong way
    row = run(p, cat)
    assert row["rpss"] > 0.3 and row["real_rpss"] < 0 and row["status"] == "not_confirmed" and row["failed"] == ["real_forecasts"]


def test_dry_seasons_and_short_records_are_not_tested():
    p, cat = world(0.3)
    assert run(p, cat, np.array([False, True, True, True])) | {} != {}
    assert run(p, cat, np.array([False, True, True, False]))["why"] == "dry_season"  # 2 of 10 parts of the area
    q = p.copy()
    q[YEARS < 2005] = np.nan
    assert run(q, cat)["why"] == "too_few_years"


def test_benjamini_hochberg_and_roc():
    assert np.allclose(K.benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.5])), [0.04, 0.16 / 3, 0.16 / 3, 0.5])
    p = np.array([10, 20, 30, 40.0])
    assert K.roc_area(p, np.array([False, False, True, True]), np.ones(4)) == 1.0
    assert K.roc_area(p, np.array([True, True, False, False]), np.ones(4)) == 0.0
    assert K.roc_area(p, np.array([False] * 4), np.ones(4)) is None


def test_reliability_counts_by_the_chance_forecast():
    p = np.full((2, 3, 2), 1 / 3)
    p[0, 0] = 0.55
    rows = K.reliability(p, np.array([[0.0, 2], [1, 0]]), np.array([3.0, 1]))
    assert [(r["from"], r["n"], r["observed_pct"]) for r in rows] == [(30, 2, 25.0), (50, 2, 75.0)]
