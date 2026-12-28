"""The OBR's published effect beside a result: ``obr_published_*`` columns.

The columns are arithmetic (multiplier times shock), so these tests check units,
path, sign and labels. They say nothing about whether the model is right.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from obr_macro import gdp_summary, run_reform
from obr_macro.published_conventions import (
    HEADLINE_COLUMNS,
    HEADLINE_INSTRUMENTS,
    attach_headline,
)

GDP = 700_000.0
SERVICES = [0.45, 0.42, 0.29, 0.13, 0.04, 0.0]
TAX = [0.33, 0.30, 0.23, 0.14, 0.05, 0.0]


def _frame(var, shock, n=12, pgdp=125.0, ggidef=80.0, obr_row=None):
    index = pd.period_range("2025Q1", periods=n, freq="Q")
    own = np.arange(1.0, n + 1)
    out = pd.DataFrame(
        {
            "period": index.astype(str),
            "reform": "Test reform",
            "delta_gdp_m": own,
            "pct_gdp": 100 * own / GDP,
        }
    )
    baseline = pd.DataFrame({"GDPM": GDP, "PGDP": pgdp, "GGIDEF": ggidef}, index=index)
    before = out.copy()
    attach_headline(out, var, shock, baseline, obr_row)
    pd.testing.assert_frame_equal(out[list(before.columns)], before, check_exact=True)
    return out


def test_spending_follows_the_public_services_row_for_six_years():
    out = _frame("CGG", [1000.0] * 28, n=28)
    path = np.repeat([*SERVICES, 0.0], 4)
    np.testing.assert_allclose(out["obr_published_multiplier"], path)
    np.testing.assert_allclose(out["obr_published_gdp_m"], 1000 * path)
    np.testing.assert_allclose(out["obr_published_pct_gdp"], 1e5 * path / GDP)


@pytest.mark.parametrize("var", ["TYEM", "EENIC", "VREC", "TXFUEL"])
def test_a_tax_rise_lowers_gdp_and_the_cash_amount_is_deflated(var):
    out = _frame(var, [1000.0] * 24, n=24)
    # £1,000m of cash is £800m in real terms at a deflator of 125.
    np.testing.assert_allclose(out["obr_published_gdp_m"], -800 * np.repeat(TAX, 4))
    cut = _frame(var, [-1000.0] * 24, n=24)
    np.testing.assert_allclose(cut["obr_published_gdp_m"], 800 * np.repeat(TAX, 4))


def test_a_measure_of_one_per_cent_of_gdp_gives_the_table_in_per_cent():
    """The table's own definition: a measure worth 1% of (nominal) GDP."""
    nominal = 0.01 * GDP * 125.0 / 100
    out = _frame("TYEM", [-nominal] * 24, n=24)
    np.testing.assert_allclose(out["obr_published_pct_gdp"], np.repeat(TAX, 4))


@pytest.mark.parametrize(
    "var, first", [("CGSB", 480.0), ("LASBHH", 480.0), ("CGIPS", 1250.0)]
)
def test_welfare_and_investment_rows(var, first):
    out = _frame(var, [1000.0] * 12)
    assert out["obr_published_gdp_m"].iloc[0] == pytest.approx(first)
    cut = _frame(var, [-1000.0] * 12)
    assert cut["obr_published_gdp_m"].iloc[0] == pytest.approx(-first)


def test_a_path_starts_the_clock_at_its_first_nonzero_quarter():
    out = _frame("CGG", [0.0, 0.0, 100.0, 200.0, 0.0, 300.0], n=8)
    np.testing.assert_allclose(out["obr_published_gdp_m"], [0, 0, 45, 90, 0, 135, 0, 0])
    np.testing.assert_allclose(
        out["obr_published_multiplier"], [0, 0, *[0.45] * 4, 0.42, 0.42]
    )
    # A zero shock is a zero effect, and never minus zero for a tax.
    zero = _frame("TYEM", [0.0] * 4, n=4)["obr_published_gdp_m"]
    assert (zero == 0).all() and not np.signbit(zero).any()


@pytest.mark.parametrize(
    "var, reason",
    [
        ("R", "Bank Rate"),
        ("TCPRO", "tax rate"),
        ("NNSCTP", "taxes on companies"),
        ("EMPNIC", "taxes on companies"),
        ("CGOTR", "nearest is welfare"),
        ("X", "not matched X"),
    ],
)
def test_a_lever_outside_the_table_gets_no_column_and_a_reason(var, reason):
    out = _frame(var, [1.0] * 12)
    assert not set(HEADLINE_COLUMNS) & set(out.columns)
    assert out.attrs["obr_published_effect"] is False
    assert reason in out.attrs["obr_published_effect_off_reason"]
    assert "obr_published_effect_note" not in out.attrs
    text = gdp_summary(out)
    assert "No OBR published GDP effect is shown" in text and "This model" in text


# A household costing is signed as revenue raised: positive takes money from
# households, whether by a tax rise or a benefit cut.
COSTINGS = {
    "tax rise": ("tax", 1000.0, -264.0),
    "tax cut": ("tax", -1000.0, 264.0),
    "benefit cut": ("welfare", 1000.0, -480.0),
    "benefit rise": ("welfare", -1000.0, 480.0),
}


@pytest.mark.parametrize("obr_row, shock, first", COSTINGS.values(), ids=COSTINGS)
def test_a_household_costing_uses_the_row_the_caller_names(obr_row, shock, first):
    out = _frame("HHDI_ADDFACTOR", [shock] * 12, obr_row=obr_row)
    # £1,000m of cash is £800m in real terms; times 0.33 or 0.60.
    assert out["obr_published_gdp_m"].iloc[0] == pytest.approx(first)
    assert out.attrs["obr_published_effect_row"] == obr_row
    assert f'obr_row="{obr_row}"' in out.attrs["obr_published_effect_note"]
    assert f"row: {obr_row})" in gdp_summary(out)


@pytest.mark.parametrize("shock", [1000.0, -1000.0])
def test_a_household_costing_without_a_row_gets_no_figure(shock):
    out = _frame("HHDI_ADDFACTOR", [shock] * 12)
    assert not set(HEADLINE_COLUMNS) & set(out.columns)
    reason = out.attrs["obr_published_effect_off_reason"]
    for words in ("0.33 for tax", "0.60 for welfare", 'obr_row="tax"', "welfare"):
        assert words in reason, words
    assert reason in gdp_summary(out)


@pytest.mark.parametrize(
    "var, obr_row, match",
    [
        ("TYEM", "tax", "only for HHDI_ADDFACTOR"),
        ("CGSB", "welfare", "only for HHDI_ADDFACTOR"),
        ("R", "tax", "only for HHDI_ADDFACTOR"),
        ("HHDI_ADDFACTOR", "Tax", "'tax' or 'welfare'"),
        ("HHDI_ADDFACTOR", "benefits", "'tax' or 'welfare'"),
        ("HHDI_ADDFACTOR", True, "'tax' or 'welfare'"),
        ("HHDI_ADDFACTOR", "", "'tax' or 'welfare'"),
    ],
)
def test_a_wrong_row_is_refused_before_solving(var, obr_row, match):
    with pytest.raises(ValueError, match=match):
        run_reform("x", var, 1.0, obr_row=obr_row)


@pytest.mark.slow
@pytest.mark.parametrize("obr_row, shock, first", COSTINGS.values(), ids=COSTINGS)
def test_published_and_own_effects_of_a_costing_agree_in_sign(obr_row, shock, first):
    """On the real model, and the row changes no other column."""
    out = run_reform("x", "HHDI_ADDFACTOR", shock, periods=12, obr_row=obr_row)
    assert (np.sign(out["obr_published_gdp_m"]) == np.sign(first)).all()
    assert (np.sign(out["delta_gdp_m"]) == np.sign(first)).all()
    # Household income moves the same way.
    assert (np.sign(out.attrs["delta_hhdi_m"]) == np.sign(first)).all()
    plain = run_reform("x", "HHDI_ADDFACTOR", shock, periods=12)
    assert list(out.columns) == [*plain.columns, *HEADLINE_COLUMNS]
    pd.testing.assert_frame_equal(out[list(plain.columns)], plain, check_exact=True)


@pytest.mark.parametrize("var", sorted(HEADLINE_INSTRUMENTS))
def test_the_note_says_what_the_figure_is(var):
    note = _frame(var, [1.0] * 12).attrs["obr_published_effect_note"]
    for words in (
        "not a result of this model",
        "by construction",
        "do not add the two",
        "9 November 2023",
        "articles.obr.uk",
    ):
        assert words in note, words
    assert ("one row for all tax" in note) == (HEADLINE_INSTRUMENTS[var][0] in
        ("income_tax_and_nics", "vat"))  # fmt: skip


def test_the_summary_puts_the_published_figure_first():
    lines = gdp_summary(_frame("CGG", [1000.0] * 12)).splitlines()
    assert "Test reform" in lines[0]
    assert 0 < lines[1].index("OBR published") < lines[1].index("This model")
    assert lines[2].startswith("2025Q1 to 2025Q4")
    # 4 x £450m, and 450 / 700,000; then 1 + 2 + 3 + 4 = £10m.
    assert lines[2].index("+1.80bn (+0.06%)") < lines[2].index("+0.01bn (+0.00%)")
    assert "row: public services" in lines[-1]
    assert "not a result or a test of this model" in lines[-1]


@pytest.mark.slow
@pytest.mark.parametrize("var, shock", [("CGG", 1250.0), ("TYEM", 1725.0)])
def test_the_columns_change_nothing_else(monkeypatch, var, shock):
    """The same run with and without the columns, on the real model."""
    out = run_reform("x", var, shock, periods=12)
    monkeypatch.setattr(
        "obr_macro.reform_analysis.attach_headline", lambda *a, **k: None
    )
    plain = run_reform("x", var, shock, periods=12)
    assert list(out.columns) == [*plain.columns, *HEADLINE_COLUMNS]
    pd.testing.assert_frame_equal(out[list(plain.columns)], plain, check_exact=True)


@pytest.mark.slow
def test_spending_matches_the_run_that_imposes_the_same_row():
    out = run_reform("x", "CGG", 1250.0, periods=12, published_conventions=True)
    np.testing.assert_allclose(out["obr_published_gdp_m"], out["delta_gdp_m"], atol=0.5)


def test_the_printed_example_in_the_docs_is_what_the_code_gives():
    """README and getting started show the summary of the committed CGG run."""
    root = Path(__file__).resolve().parents[1]
    run = json.loads((root / "results" / "demo_shocks.json").read_text())["shocks"][
        "cgg"
    ]
    out = pd.DataFrame(
        {"period": run["periods"], "reform": "Spending rise", **run["run_reform"]}
    )
    baseline = pd.DataFrame(run["pair"]["baseline_levels"])
    attach_headline(out, "CGG", [run["shock"]] * run["shocked_quarters"], baseline)
    text = gdp_summary(out)
    for page in ("README.md", "docs/getting-started.md"):
        assert text in (root / page).read_text(), page
