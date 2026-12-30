"""The public borrowing columns of ``run_reform`` (obr_macro/borrowing.py).

The fast tests check the labels and the withholding rule. The slow ones solve
every shock the label table covers and check that the label is true of the
solve: the listing's identity closes, a "complete" shock moves no activity, a
"not modelled" one moves no borrowing.
"""

import json
import re
import warnings
from importlib import resources

import numpy as np
import pandas as pd
import pytest

from obr_macro import borrowing
from obr_macro.borrowing import (
    ACCOUNTING,
    ARTEFACT,
    BORROWING_COLUMNS,
    COMPLETE,
    LABELS,
    NOT_ASSESSED,
    NOT_MODELLED,
    SPLIT_COLUMNS,
    TOTAL_COLUMNS,
    WITHHELD,
    attach_borrowing,
    attach_cyclical_borrowing,
    classify,
)
from obr_macro.reform_analysis import LINES_WITHOUT_LEG, NOMINAL_SPENDING_LEGS

ON = {"nominal_consistent": True}
IC = {"nominal_gdp_pin": False, "investment_closure": True}


def _listing():
    return (
        resources.files("obr_macro")
        .joinpath("_data/obr_model_code_october_2025.txt")
        .read_text()
        .splitlines()
    )


def _frames(**moves):
    """Baseline and shocked frames in which the listing's identity holds."""
    index = pd.period_range("2025Q1", periods=3, freq="Q")
    series = "PSNBNSA PSCE PSCR DEP PSNI PSCB GGNB CGNB LANB".split()
    base = pd.DataFrame({s: [500.0] * 3 for s in series}, index=index)
    shocked = base.copy()
    for name, value in moves.items():
        shocked[name] += value
    return base, shocked


def _attach(var, base, shocked, **options):
    out = pd.DataFrame({"period": ["2025Q1", "2025Q2", "2025Q3"], "delta_gdp_m": 1.0})
    before = out.copy()
    attach_borrowing(out, var, base, shocked, 0, 2, **options)
    pd.testing.assert_frame_equal(out[list(before.columns)], before)
    assert list(out.columns) == [*before.columns, *BORROWING_COLUMNS]
    return out


def test_the_identity_is_the_listings():
    """PSCB = PSCR - PSCE - DEP (l.510) and PSNBNSA = -PSCB + PSNI (l.536)."""
    lines = {
        re.sub(r"\s+", "", ln) for ln in _listing() if re.match(r"(PSCB|PSNBNSA) ", ln)
    }
    assert lines == {"PSCB=PSCR-PSCE-DEP", "PSNBNSA=-PSCB+PSNI"}


def test_positive_means_more_borrowing():
    """PSCB is a surplus in the listing; the column is the deficit."""
    base, shocked = _frames(PSCE=100.0, PSCB=-100.0, PSNBNSA=100.0, GGNB=100.0)
    out = _attach("CGSB", base, shocked, **ON)
    assert (out["delta_psnb_m"] == 100.0).all()
    assert (out["delta_current_deficit_m"] == 100.0).all()
    assert (out["delta_pscr_m"] == 0.0).all()
    base, shocked = _frames(PSCR=80.0, PSCB=80.0, PSNBNSA=-80.0)
    out = _attach("VREC", base, shocked)
    assert (out["delta_psnb_m"] == -80.0).all()
    assert (out["delta_current_deficit_m"] == -80.0).all()


def test_a_figure_never_travels_without_its_label():
    """Withheld figures are missing, not zero, in the frame and in JSON."""
    base, shocked = _frames(PSNBNSA=7.0)
    for var, options in (("R", {}), ("HHDI_ADDFACTOR", {}), ("XNOG", {}), ("CGSB", {})):
        out = _attach(var, base, shocked, **options)
        assert out[["borrowing_label", "borrowing_split_label"]].notna().all().all()
        assert set(out["borrowing_label"]) <= set(LABELS)
        assert (out["borrowing_reason"].str.len() > 20).all()
        withheld = out["borrowing_label"].isin(WITHHELD).all()
        assert out[list(TOTAL_COLUMNS)].isna().all().all() == withheld
        rows = json.loads(out.to_json(orient="records"))
        assert (rows[0]["delta_psnb_m"] is None) == withheld
        assert rows[0]["borrowing_label"]


def test_missing_series_are_withheld_not_zero():
    base, shocked = _frames(PSNBNSA=7.0)
    out = _attach("CGSB", base.drop(columns="PSCE"), shocked, **ON)
    assert out[list(TOTAL_COLUMNS) + list(SPLIT_COLUMNS)].isna().all().all()
    assert set(out["borrowing_label"]) == {NOT_ASSESSED}
    assert "PSCE" in out["borrowing_reason"][0]


def test_every_spending_line_with_a_known_behaviour_has_a_label():
    for var in NOMINAL_SPENDING_LEGS:
        assert classify(var, **ON)[0] in (COMPLETE, ACCOUNTING), var
        assert classify(var, nominal_consistent=False)[0] == ARTEFACT, var
    for var in LINES_WITHOUT_LEG:
        expected = COMPLETE if var in ("RCGIM", "RLAIM") else ARTEFACT
        assert classify(var)[0] == expected, var


def test_unchecked_runs_return_no_label_that_vouches_for_them():
    assert classify("XNOG")[0] == NOT_ASSESSED
    assert classify("CGSB", converged=False, **ON)[0] == NOT_ASSESSED
    assert classify("CGG", nominal_gdp_pin=False)[0] == NOT_ASSESSED
    assert classify("CGG", **IC)[0] == NOT_ASSESSED
    assert classify("VREC", **IC)[0] == NOT_ASSESSED
    # Local authority borrowing not solved: the public sector figure stands.
    for var, options, want in (
        ("CGSB", ON, ACCOUNTING),
        ("EMPNIC", {}, ACCOUNTING),
        ("DIPCOP", ON, COMPLETE),
        ("CGIPS", {}, ARTEFACT),
        ("LAWS", {}, ARTEFACT),
    ):
        label, _, split, _ = classify(var, la_live=False, **options)
        assert (label, split) == (want, NOT_ASSESSED), var


def test_the_debt_interest_overlay_is_never_called_complete():
    """It adds interest to the amount entered, and was solved for two shocks."""
    label, reason, *_ = classify("CGG", debt_interest=True, **ON)
    assert label == ACCOUNTING and "interest on the extra borrowing" in reason
    assert classify("RL", debt_interest=True)[0] == ACCOUNTING
    for var in borrowing._COMPLETE_LINES:
        assert classify(var, debt_interest=True, **ON)[0] == NOT_ASSESSED, var
    assert classify("VREC", debt_interest=True)[0] == NOT_ASSESSED


def test_no_receipts_line_reads_activity():
    """The reason most labels are "accounting only": the tax and national
    insurance lines of PSCR (l.430) have no equation, except sums of other
    receipts lines. If the OBR adds one, the labels must be looked at again."""
    equations = {}
    for ln in _listing():
        match = re.match(r"([A-Z][A-Z0-9]*)\s+=(.*)", ln)
        if match:
            equations[match[1]] = set(re.findall(r"[A-Z][A-Z0-9]*", match[2]))
    seen, todo = set(), ["PSCR"]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(equations.get(name, ()))
    activity = {"GDPM", "GDPMPS", "WFP", "FYEMP", "FYCPR", "CONS", "CONSPS", "HHDI"}
    assert "TYEM" in seen and "VREC" in seen
    assert not seen & activity


# (var, shock, options, label, split label, first-year PSNB, CGNB, LANB, £m)
CASES = [
    ("CGG", 1250.0, {}, ACCOUNTING, ACCOUNTING, 5404.7, 5404.7, 0),
    (
        "CGG",
        1250.0,
        {"published_conventions": True},
        ACCOUNTING,
        ACCOUNTING,
        5404.7,
        5404.7,
        0,
    ),
    (
        "CGG",
        1250.0,
        {"debt_interest": True},
        ACCOUNTING,
        ACCOUNTING,
        5541.5,
        5541.5,
        0,
    ),
    ("CGG", 1250.0, {"nominal_consistent": False}, ARTEFACT, ARTEFACT, 0, 0, 0),
    ("CGG", 1250.0, {"investment_closure": True}, NOT_ASSESSED, NOT_ASSESSED, *[0] * 3),
    ("HHDI_ADDFACTOR", 1616.0, {}, NOT_MODELLED, NOT_MODELLED, 0, 0, 0),
    ("R", 1.0, {}, NOT_MODELLED, NOT_MODELLED, 0, 0, 0),
    ("TCPRO", 0.01, {"investment_closure": True}, NOT_MODELLED, NOT_MODELLED, 0, 0, 0),
    ("RL", 1.0, {"start": "2026Q1"}, NOT_MODELLED, NOT_MODELLED, 0, 0, 0),
    (
        "RL",
        1.0,
        {"start": "2026Q1", "debt_interest": True},
        ACCOUNTING,
        ACCOUNTING,
        1252.2,
        1252.2,
        0,
    ),
    ("VREC", 2200.0, {}, ACCOUNTING, ACCOUNTING, -8800, -8800, 0),
    (
        "VREC",
        2200.0,
        {"price_passthrough": True},
        ACCOUNTING,
        ACCOUNTING,
        -8800,
        -8800,
        0,
    ),
    ("TXFUEL", 300.0, {}, ACCOUNTING, ACCOUNTING, -1200, -1200, 0),
    ("TYEM", 1725.0, {}, ACCOUNTING, ACCOUNTING, -6900, -6900, 0),
    ("EENIC", 1337.5, {}, ACCOUNTING, ACCOUNTING, -5350, -5350, 0),
    ("EMPNIC", 1000.0, {}, ACCOUNTING, ARTEFACT, -4000, -4293.4, 293.4),
    ("NNSCTP", 900.0, {}, COMPLETE, COMPLETE, -3600, -3600, 0),
    ("CGIPS", 1000.0, {}, ACCOUNTING, ACCOUNTING, 4000, 4000, 0),
    ("LAIPS", 1000.0, {}, ACCOUNTING, ACCOUNTING, 4000, 0, 4000),
    ("CGIPS", 1000.0, {"investment_closure": True}, ARTEFACT, ACCOUNTING, 0, 4000, 0),
    (
        "CGIPS",
        1000.0,
        {"investment_closure": True, "nominal_consistent": True},
        ACCOUNTING,
        ACCOUNTING,
        4000,
        4000,
        0,
    ),
    *[
        (v, 1000.0, {}, ACCOUNTING, ACCOUNTING, 4000, 4000, 0)
        for v in ("CGSB", "CGOTR", "CGSUBPR")
    ],
    *[
        (v, 1000.0, {}, ACCOUNTING, ACCOUNTING, 4000, 0, 4000)
        for v in ("LASBHH", "LAOTRHH", "LASUBP", "LASUBPR", "LATSUB", "LAPR")
    ],
    *[
        (v, 1000.0, {}, COMPLETE, COMPLETE, 4000, 4000, 0)
        for v in ("TROD", "CGNCGA", "DICGOP", "EUVAT", "GNP4")
    ],
    *[(v, 1000.0, {}, COMPLETE, COMPLETE, 4000, 0, 4000) for v in ("LANCGA", "DILAPR")],
    ("DIPCOP", 1000.0, {}, COMPLETE, COMPLETE, 4000, 0, 0),
    ("ECNET", 1000.0, {}, ARTEFACT, ARTEFACT, 0, -4000, 0),
    ("LAWS", 1000.0, {}, ARTEFACT, ARTEFACT, 0, -4000, 4000),
    ("CGWS", 1000.0, {}, ARTEFACT, ARTEFACT, 0, -56.3, 56.3),
    ("RCGIM", 1000.0, {}, COMPLETE, COMPLETE, 0, 0, 0),
    ("RLAIM", 1000.0, {}, COMPLETE, COMPLETE, 0, 0, 0),
    ("CGP", 1000.0, {}, ARTEFACT, ARTEFACT, 0, 0, 0),
]


def test_the_solved_cases_cover_the_whole_table():
    assert {c[0] for c in CASES} == (
        set(borrowing._COMPLETE_LINES)
        | set(borrowing._ACCOUNTING_LINES)
        | set(borrowing._ARTEFACT_LINES)
        | set(borrowing._NOT_MODELLED_LINES)
        | {"RL"}
    )


@pytest.mark.slow
@pytest.mark.parametrize(
    "var, shock, options, label, split_label, psnb, cgnb, lanb",
    CASES,
    ids=[f"{c[0]}-{'-'.join(c[2]) or 'default'}" for c in CASES],
)
def test_the_label_is_true_of_the_solve(
    monkeypatch, var, shock, options, label, split_label, psnb, cgnb, lanb
):
    from obr_macro import reform_analysis

    seen = {}

    def spy(out, name, base, shocked, t0, t1, **kwargs):
        frame = shocked.iloc[t0 : t1 + 1] - base.iloc[t0 : t1 + 1]
        seen["d"] = frame.select_dtypes("number")
        attach_borrowing(out, name, base, shocked, t0, t1, **kwargs)

    monkeypatch.setattr(reform_analysis, "attach_borrowing", spy)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = reform_analysis.run_reform("case", var, shock, **options)
    d = seen["d"]
    assert df.attrs["solver_converged"]
    assert set(df["borrowing_label"]) == {label}
    assert set(df["borrowing_split_label"]) == {split_label}

    # The listing's identity closes in every run, whatever the label.
    np.testing.assert_allclose(
        d["PSNBNSA"], d["PSCE"] - d["PSCR"] + d["DEP"] + d["PSNI"], atol=1e-6
    )
    np.testing.assert_allclose(d["GGNB"], d["CGNB"] + d["LANB"], atol=1e-6)
    # First-year figures from the solve, shown or withheld.
    for series, want in (("PSNBNSA", psnb), ("CGNB", cgnb), ("LANB", lanb)):
        np.testing.assert_allclose(
            d[series].iloc[:4].sum(), want, atol=0.5, err_msg=series
        )

    if label in WITHHELD:
        assert df[list(TOTAL_COLUMNS)].isna().all().all()
        assert df[list(SPLIT_COLUMNS)].isna().all().all()
    else:
        np.testing.assert_allclose(
            df["delta_psnb_m"],
            df["delta_psce_m"]
            - df["delta_pscr_m"]
            + df["delta_dep_m"]
            + df["delta_psni_m"],
            atol=1e-6,
        )
        np.testing.assert_allclose(df["delta_psnb_m"], d["PSNBNSA"], atol=1e-9)
        np.testing.assert_allclose(df["delta_current_deficit_m"], -d["PSCB"], atol=1e-9)
    if label == COMPLETE:  # no activity or income response is left out
        for series in ("GDPM", "GDPMPS", "HHDI"):
            np.testing.assert_allclose(d[series], 0.0, atol=1e-3, err_msg=series)
    if label == NOT_MODELLED:  # nothing the public accounts hold moved
        for series in ("PSNBNSA", "PSCE", "PSCR", "CGNB", "LANB"):
            np.testing.assert_allclose(d[series], 0.0, atol=1e-6, err_msg=series)


# --- The opt-in cyclical effect -------------------------------------------


def _cyclical(label, pct_gdp=1.0, quarters=8):
    index = pd.period_range("2025Q1", periods=quarters, freq="Q")
    base = pd.DataFrame({"GDPMPS": [800_000.0] * quarters}, index=index)
    out = pd.DataFrame(
        {"pct_gdp": pct_gdp, "delta_psnb_m": 100.0, "borrowing_label": label},
        index=range(quarters),
    )
    before = out.copy()
    attach_cyclical_borrowing(out, base, 0, quarters - 1)
    pd.testing.assert_frame_equal(out[list(before.columns)], before)
    return out


def test_one_percent_of_gdp_lowers_borrowing_by_the_published_shares():
    out = _cyclical(ACCOUNTING)
    np.testing.assert_allclose(out["delta_psnb_cyclical_m"][:4], -4000.0)
    np.testing.assert_allclose(out["delta_psnb_cyclical_m"][4:], -5600.0)
    np.testing.assert_allclose(out["delta_psnb_after_cyclical_m"][:4], -3900.0)
    lower = _cyclical(ACCOUNTING, pct_gdp=-1.0)
    assert (lower["delta_psnb_cyclical_m"] > 0).all()


def test_no_change_in_gdp_leaves_borrowing_alone():
    out = _cyclical(COMPLETE, pct_gdp=0.0)
    assert (out["delta_psnb_cyclical_m"] == 0).all()
    assert not np.signbit(out["delta_psnb_cyclical_m"]).any()


@pytest.mark.parametrize("quarters", [1, 3, 4])
def test_a_short_window_has_no_lagged_effect(quarters):
    out = _cyclical(ACCOUNTING, quarters=quarters)
    np.testing.assert_allclose(out["delta_psnb_cyclical_m"], -4000.0)


@pytest.mark.parametrize("label", [ARTEFACT, NOT_MODELLED, NOT_ASSESSED])
def test_no_total_is_given_where_the_first_round_figure_is_not_usable(label):
    out = _cyclical(label)
    assert out["delta_psnb_cyclical_m"].isna().all()
    assert out["delta_psnb_after_cyclical_m"].isna().all()


def test_the_cyclical_effect_is_refused_with_debt_interest():
    from obr_macro import run_reform

    with pytest.raises(ValueError, match="cyclical_borrowing"):
        run_reform("x", "CGG", 1.0, debt_interest=True, cyclical_borrowing=True)


@pytest.mark.slow
@pytest.mark.parametrize(
    "shock, options, years",
    [
        (("CGG", 1250), {}, (2952, 2031, 2021)),
        (("CGG", 1250), {"import_response": False}, (2664, 1586, 1544)),
        (("CGG", 1250), {"published_conventions": True}, (4194, 3917, 4361)),
        (("TYEM", 1725), {}, (-6508, -6052, -5758)),
        (("TYEM", 1725), {"import_response": False}, (-6357, -5711, -5285)),
    ],
)
def test_the_documented_figures(shock, options, years):
    from obr_macro import run_reform

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out = run_reform("x", *shock, cyclical_borrowing=True, **options)
    after = out["delta_psnb_after_cyclical_m"].to_numpy().reshape(3, 4).sum(axis=1)
    np.testing.assert_allclose(after, years, atol=5)
    assert "Judgement overlay" in out.attrs["cyclical_borrowing_note"]
