"""Tests for the cross-validation analysis script (made-up answers, no AI needed)."""

from __future__ import annotations

import numpy as np

from scam_checker.scoring.scorer import fit_following_directions as deployed_fit
from scripts import cross_validate_scoring as cv


def made_up_data(count: int = 80, seed: int = 3):
    """Column 0 is a red flag that mostly appears in scams, column 1 a good sign mostly in genuine posts."""
    rng = np.random.default_rng(seed)
    y = np.array([i % 2 for i in range(count)])
    x = np.column_stack(
        [
            rng.random(count) < np.where(y == 1, 0.8, 0.15),
            rng.random(count) < np.where(y == 1, 0.2, 0.7),
            rng.random(count) < 0.5,  # noise
        ]
    ).astype(float)
    groups = [f"source{i // 2}" for i in range(count)]
    signs = np.array([1, -1, 1])
    return x, y, groups, signs


def test_c_of_1_matches_the_deployed_scoring():
    x, y, _, signs = made_up_data()
    weights, intercept = cv.fit_following_directions(x, y, signs, c=1.0)
    deployed_weights, deployed_intercept, _ = deployed_fit(x, y, signs)
    assert np.allclose(weights, deployed_weights)
    assert np.isclose(intercept, deployed_intercept)


def test_weights_follow_their_direction_at_every_c():
    x, y, _, signs = made_up_data()
    for c in cv.C_TO_TRY:
        weights, _ = cv.fit_following_directions(x, y, signs, c)
        assert all(w * s >= 0 for w, s in zip(weights, signs, strict=True))


def test_nested_cv_picks_a_c_from_the_grid_and_reports_sensible_numbers():
    x, y, groups, signs = made_up_data()
    results, picked = cv.nested_cv(x, y, groups, signs, tune=True, repeats=2)
    assert len(results) == 2
    assert len(picked) == 2 * cv.FOLDS
    assert set(picked) <= set(cv.C_TO_TRY)
    for r in results:
        assert 0.5 < r.auc <= 1.0
        assert 0 <= r.scams_caught <= int(y.sum())
        assert 0 <= r.false_alarms <= int((1 - y).sum())


def test_subsample_keeps_the_share_of_scams():
    rows = np.arange(100)
    y = np.array([1] * 40 + [0] * 60)
    picked = cv.subsample(rows, y, 50, np.random.default_rng(0))
    assert len(picked) == 50
    assert y[picked].sum() == 20
    assert len(set(picked)) == 50
