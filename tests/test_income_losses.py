"""The opt-in income-loss response, and the evidence behind its page."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from obr_macro import run_reform
from obr_macro.demand_overlays import INCOME_LOSS_SHARE

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def script():
    path = ROOT / "scripts" / "income_losses.py"
    spec = importlib.util.spec_from_file_location("income_losses_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def payload(script):
    return json.loads(script.RESULT.read_text())


@pytest.mark.parametrize(
    "var, options, match",
    [
        ("CGG", {}, "household income shocks only"),
        ("R", {}, "household income shocks only"),
        ("TYEM", {"investment_closure": True}, "default closure"),
        ("TYEM", {"published_conventions": True}, "default closure"),
        ("TYEM", {"employment_response": True}, "default closure"),
        ("TYEM", {"debt_interest": True, "import_response": False}, "default closure"),
    ],
)
def test_refused_before_solving(var, options, match):
    with pytest.raises(ValueError, match=match):
        run_reform("x", var, 1.0, income_loss_response=True, **options)


def test_the_page_follows_from_the_results(script, payload):
    page = script.PAGE.read_text()
    assert script.problems(payload, page) == []
    changed = json.loads(json.dumps(payload))
    changed["runs"]["rise_with"]["gdp_per_pound"][0] += 0.01
    assert script.problems(changed, page)


def test_ons_data_do_not_support_a_larger_coefficient(script, payload):
    """The page says so; a 95% interval above the listing would contradict it."""
    for row in payload["reestimate"]:
        assert row["coefficient"] - 1.96 * row["standard_error"] < script.LISTING
        assert row["coefficient"] < script.LISTING + 0.02


def test_what_the_page_says_about_the_effect(payload):
    runs = payload["runs"]
    assert runs["rise_default"]["gdp_per_pound"][0] == pytest.approx(0.1136, abs=1e-3)
    # Above the benchmark's range (0.3 plus or minus 10%), so the row fails too.
    assert runs["rise_with"]["gdp_per_pound"][0] > 0.33
    np.testing.assert_allclose(
        runs["cut_with"]["delta_cons_m"], runs["cut_default"]["delta_cons_m"], atol=0.02
    )


@pytest.mark.slow
def test_only_losses_move_and_the_cached_model_is_untouched():
    shock = [1725.0] * 2 + [-1725.0] * 2
    plain = run_reform("x", "TYEM", shock)
    out = run_reform("x", "TYEM", shock, income_loss_response=True)
    detail = out.attrs["income_loss_response_detail"]
    loss = np.array(detail["real_income_loss_m"])
    extra = np.array(detail["extra_spending_cut_m"])
    assert (loss[:2] > 0).all() and (extra[:2] > 0).all()
    # A pound handed back is not a loss: nothing is added in those quarters.
    assert (extra[2:4] == 0).all()
    np.testing.assert_allclose(
        -out["delta_cons_m"][:2], INCOME_LOSS_SHARE * loss[:2], rtol=1e-3
    )
    assert list(out.columns) == list(plain.columns)
    assert "income_loss_response" not in plain.attrs
    again = run_reform("x", "TYEM", shock)
    assert again.equals(plain)
