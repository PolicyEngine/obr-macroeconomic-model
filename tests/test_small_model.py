"""The OBR's small economic model for Bank Rate shocks."""

import numpy as np
import pytest

from obr_macro import run_reform
from obr_macro.reform_analysis import resolve_small_model
from obr_macro.small_model import (
    bank_rate_response,
    output_gap_response,
    policy_response,
)

# Read from the image of Chart 2, latest specification, quarters 1 to 20.
CHART_GDP = [-0.11, -0.36, -0.60, -0.81, -0.97, -1.00, -0.97, -0.89, -0.79, -0.69,
             -0.58, -0.49, -0.40, -0.32, -0.25, -0.20, -0.15, -0.11, -0.08, -0.055]  # fmt: skip
CHART_INFLATION = [0.0, -0.01, -0.015, -0.04, -0.085, -0.14, -0.20, -0.25, -0.28, -0.305,
                   -0.31, -0.30, -0.29, -0.27, -0.24, -0.21, -0.19, -0.16, -0.135, -0.11]  # fmt: skip
CHART_RATE = [1.0, 1.0, 1.0, 1.0, 0.25, -0.21, -0.50, -0.665, -0.735, -0.755,
              -0.73, -0.68, -0.62, -0.55, -0.47, -0.41, -0.345, -0.28, -0.23, -0.15]  # fmt: skip


def test_matches_the_obrs_chart():
    r = bank_rate_response([1.0] * 4, 20)
    np.testing.assert_allclose(r["output_gap"], CHART_GDP, atol=0.09)
    np.testing.assert_allclose(r["inflation"], CHART_INFLATION, atol=0.03)
    np.testing.assert_allclose(r["bank_rate"], CHART_RATE, atol=0.09)
    assert min(r["output_gap"]) == pytest.approx(-0.982, abs=5e-4)
    assert min(r["inflation"]) == pytest.approx(-0.300, abs=5e-4)
    assert int(np.argmin(r["output_gap"])) == 5
    assert int(np.argmin(r["inflation"])) == 10


def test_the_charts_own_points_obey_the_published_equations():
    """The equations are read as the OBR runs them: checked without the solver."""
    y, pi, r = map(np.array, (CHART_GDP, CHART_INFLATION, CHART_RATE))
    is_gap = y[1:-1] - (0.7 * y[:-2] + 0.3 * y[2:] - 0.1 * (r[:-2] - pi[:-2]))
    pc_gap = pi[2:] - (0.75 * pi[1:-1] + 0.1 * y[:-2])
    assert np.abs(is_gap).max() < 0.011
    assert np.abs(pc_gap).max() < 0.009


def test_linear_and_not_sensitive_to_the_end_point():
    a = bank_rate_response([1.0] * 4, 12)
    b = bank_rate_response([-0.5] * 4, 12)
    c = bank_rate_response([1.0] * 4, 12, tail=160)
    for k in a:
        np.testing.assert_allclose(np.array(a[k]), -2 * np.array(b[k]), atol=1e-12)
        np.testing.assert_allclose(a[k], c[k], atol=1e-4)


@pytest.mark.parametrize(
    "var, periods, match", [("CGG", 4, "Bank Rate"), ("R", 12, "up to 4")]
)
def test_refused_before_solving(var, periods, match):
    with pytest.raises(ValueError, match=match):
        run_reform("x", var, 1.0, periods=periods, small_model=True)


@pytest.mark.parametrize(
    "asked, var, shock, periods, on",
    [
        (None, "R", 1.0, 4, True),
        (None, "R", 1.0, 1, True),
        (None, "R", [1.0, 0.5], 12, True),
        (None, "R", 1.0, 5, False),
        (None, "R", 1.0, 12, False),
        (None, "CGG", 1.0, 4, False),
        (False, "R", 1.0, 4, False),
    ],
)
def test_on_by_default_only_where_it_applies(asked, var, shock, periods, on):
    assert resolve_small_model(asked, var, shock, periods) is on


@pytest.mark.slow
def test_run_reform_only_appends_columns():
    plain = run_reform("x", "R", 1.0, periods=4, small_model=False)
    out = run_reform("x", "R", 1.0, periods=4)
    added = [
        "small_model_gdp_pct",
        "small_model_inflation_pp",
        "small_model_bank_rate_pp",
    ]
    assert list(out.columns) == list(plain.columns) + added
    assert out[plain.columns].equals(plain)
    assert out["small_model_gdp_pct"].min() == pytest.approx(-0.982, abs=5e-4)
    assert "Do not add them" in out.attrs["small_model_note"]
    assert plain.attrs["small_model"] is False
    assert "periods=4 or less" in plain.attrs["small_model_note"]
