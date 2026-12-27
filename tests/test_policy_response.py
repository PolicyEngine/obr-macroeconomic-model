"""The opt-in policy response: a GDP effect with Bank Rate allowed to move."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from obr_macro import run_reform
from obr_macro.small_model import output_gap_response, policy_response

ROOT = Path(__file__).resolve().parents[1]

# Read from the image of the article's Chart 1, latest specification, quarters
# 1 to 20. None: another line or the legend covers the point.
CHART_1_GAP = [-1.0, -1.0, -1.0, -1.0, -0.87, -0.75, -0.63, -0.53, -0.43, -0.35,
               -0.28, -0.21, None, -0.12, -0.09, -0.065, -0.04, -0.025, -0.015, -0.01]  # fmt: skip
CHART_1_INFLATION = [0.0, 0.015, -0.09, -0.165, -0.23, -0.275, -0.29, -0.295, -0.29,
                     -0.27, -0.25, -0.22, None, -0.17, -0.145, -0.125, -0.10, -0.085,
                     -0.07, -0.055]  # fmt: skip
CHART_1_RATE = [-0.295, -0.515, -0.67, -0.785, None, -0.82, -0.78, None, -0.645, None,
                -0.505, None, None, None, -0.245, None, -0.165, None, -0.095, None]  # fmt: skip


def _compare(ours, chart, tolerance):
    pairs = [(a, b) for a, b in zip(ours, chart, strict=True) if b is not None]
    assert len(pairs) >= 11
    assert max(abs(a - b) for a, b in pairs) < tolerance


def test_matches_the_obrs_chart_1():
    r = output_gap_response([-1.0] * 4, 20)
    _compare(r["output_gap"], CHART_1_GAP, 0.09)
    _compare(r["inflation"], CHART_1_INFLATION, 0.03)
    _compare(r["bank_rate"], CHART_1_RATE, 0.08)


def test_the_solution_obeys_the_published_equations():
    """Checked without the solver, on a path that changes every quarter."""
    path = np.array([0.1, 0.4, 0.3, 0.5, 0.2, 0.2, 0.6, 0.6])
    r = policy_response(path, 40)
    y, pi, rate = (np.array(r[k]) for k in ("output_gap", "inflation", "bank_rate"))
    held = np.concatenate([path, np.full(32, path[-1])])
    shift = held[1:-1] - 0.7 * held[:-2] - 0.3 * held[2:]
    real = rate[:-2] - pi[:-2]
    np.testing.assert_allclose(
        y[1:-1], 0.7 * y[:-2] + 0.3 * y[2:] - 0.1 * real + shift, atol=1e-10
    )
    np.testing.assert_allclose(pi[2:], 0.75 * pi[1:-1] + 0.1 * y[:-2], atol=1e-10)
    rule = 0.6 * rate[:-5] + 0.4 * (0.5 * y[2:-3] + 1.5 * pi[5:])
    np.testing.assert_allclose(rate[1:-4], rule, atol=1e-10)


def test_policy_leans_against_the_effect_and_it_fades():
    r = policy_response([1.0] * 24)
    gdp = np.array(r["output_gap"])
    assert (np.diff(gdp) < 0).all() and 0 < gdp[-1] < 0.05
    assert min(r["bank_rate"]) > 0 and min(r["inflation"]) >= 0
    np.testing.assert_allclose(policy_response([-2.0] * 24)["output_gap"], -2 * gdp)
    np.testing.assert_allclose(policy_response([0.0] * 8)["bank_rate"], 0, atol=1e-15)


def test_the_end_point_does_not_matter():
    a = policy_response([1.0] * 24)
    b = policy_response([1.0] * 24, tail=320)
    for k in a:
        np.testing.assert_allclose(a[k], b[k], atol=1e-9)


@pytest.mark.parametrize("bad", [[], [1.0, float("nan")], [[1.0]]])
def test_bad_paths_are_refused(bad):
    with pytest.raises(ValueError, match="gdp_path"):
        policy_response(bad)


@pytest.mark.parametrize(
    "var, options, match",
    [
        ("R", {}, "demand shocks only"),
        ("VREC", {}, "demand shocks only"),
        ("EMPNIC", {}, "demand shocks only"),
        ("CGIPS", {}, "demand shocks only"),
        ("CGG", {"published_conventions": True}, "default closure"),
        ("CGG", {"investment_closure": True}, "default closure"),
    ],
)
def test_refused_before_solving(var, options, match):
    with pytest.raises(ValueError, match=match):
        run_reform("x", var, 0.01, policy_response=True, **options)


@pytest.fixture(scope="module")
def script():
    path = ROOT / "scripts" / "policy_response.py"
    spec = importlib.util.spec_from_file_location("policy_response_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_page_follows_from_the_results(script):
    payload, page = json.loads(script.RESULT.read_text()), script.PAGE.read_text()
    assert script.problems(payload, page) == []
    payload["runs"]["welfare"]["pct_gdp"][3] += 0.01
    assert script.problems(payload, page)


def test_what_the_page_says_about_the_multipliers(script):
    m = json.loads(script.RESULT.read_text())["multipliers"]
    spending = m["spending"]
    gaps = np.array(spending["with"]) - np.array(spending["obr"])
    assert np.abs(gaps[1:]).max() < 0.08 and gaps[0] > 0.25
    assert spending["with"][1] == pytest.approx(0.41, abs=0.005)
    assert spending["with"][0] == pytest.approx(0.74, abs=0.005)
    assert spending["with_12q"] == pytest.approx(0.46, abs=0.005)
    for key in ("welfare", "income_tax"):
        assert (np.array(m[key]["with"][:4]) < np.array(m[key]["obr"][:4])).all()
    year_1 = [
        r["with"][1] for r in json.loads(script.RESULT.read_text())["sensitivity"]
    ]
    assert min(year_1) == pytest.approx(0.25, abs=0.01)
    assert max(year_1) == pytest.approx(0.60, abs=0.01)


@pytest.mark.slow
def test_run_reform_only_appends_columns(script):
    plain = run_reform("x", "CGG", 1250.0, periods=12)
    out = run_reform("x", "CGG", 1250.0, periods=12, policy_response=True)
    added = [
        "policy_response_gdp_pct",
        "policy_response_inflation_pp",
        "policy_response_bank_rate_pp",
    ]
    assert list(out.columns) == list(plain.columns) + added
    assert out[plain.columns].equals(plain)
    assert "do not add the two" in out.attrs["policy_response_note"]
    assert "policy_response" not in plain.attrs


@pytest.mark.slow
def test_the_committed_spending_run_is_current(script):
    stored = json.loads(script.RESULT.read_text())["runs"]["spending"]
    fresh = script.solve("spending")
    np.testing.assert_allclose(fresh["pct_gdp"], stored["pct_gdp"], atol=1e-5)
    np.testing.assert_allclose(fresh["pgdp"], stored["pgdp"], atol=1e-3)
