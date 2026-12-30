"""Reform baseline and shock regressions."""

import numpy as np
import pytest

from obr_macro.reform_analysis import _build_reform_template, run_reform

pytestmark = pytest.mark.slow


def test_market_paths():
    template = _build_reform_template("CGG", "2025Q1", "2027Q4", False)
    base = template.clone()
    base.solve("2025Q1", "2027Q4")
    assert set(base.last_solve_report["exit_status"].values()) == {"tol"}
    t = base.period_idx("2025Q1")
    cols = ["EMS", "PSAVEI", "PMSGVA"]
    actual = base.data[cols].iloc[t : t + 12]
    expected = template.baseline[cols].iloc[t : t + 12]
    np.testing.assert_allclose(actual, expected, rtol=1e-8)


def test_no_jobs_without_a_shock():
    result = run_reform("zero", "CGG", 0, employment_response=True)
    assert result.attrs["solver_converged"]
    detail = result.attrs["employment_response_detail"]
    for series in ("delta_ems_thousands", "delta_etlfs_thousands"):
        np.testing.assert_allclose(detail[series], 0, atol=1e-6)


def test_default_gdp_unchanged():
    result = run_reform("spending", "CGG", 1250)
    assert result.attrs["solver_converged"]
    assert result.delta_gdp_m.iloc[:4].sum() == pytest.approx(4556.23347, abs=0.001)
    assert result.delta_gdp_m.iloc[-1] == pytest.approx(1147.21532, abs=0.001)
