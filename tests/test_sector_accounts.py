"""Sector accounting for non-cash entries and public corporations."""

import numpy as np
import pytest

from obr_macro.reform_analysis import _build_reform_template, apply_spending_shock


@pytest.mark.slow
@pytest.mark.parametrize("var", ["DIPCOP", "RCGIM", "RLAIM"])
def test_sector_accounts(var):
    start, end = "2025Q1", "2027Q4"
    template = _build_reform_template(var, start, end, False)
    base, reform = template.clone(), template.clone()
    apply_spending_shock(reform, var, 1000, start)
    for solver in (base, reform):
        solver.solve(start, end)
        assert set(solver.last_solve_report["exit_status"].values()) == {"tol"}
    t = base.period_idx(start)
    window = slice(t, t + 12)
    np.testing.assert_allclose(
        base.data.PCNB.iloc[window],
        template.baseline.PCNB.iloc[window],
        atol=1e-6,
        rtol=0,
    )
    cols = (
        "PCNB CGNB LANB GGNB PSNBNSA CGP CGSUBP PSCE PSCR DEP PSCB PSNI "
        "TME GDPM CGGPSPSF FYCPR"
    ).split()
    delta = reform.data[cols].iloc[window] - base.data[cols].iloc[window]
    np.testing.assert_allclose(
        delta.PSNBNSA, delta.PSCE - delta.PSCR + delta.DEP + delta.PSNI, atol=1e-6
    )
    np.testing.assert_allclose(delta.PSNBNSA, delta.GGNB + delta.PCNB, atol=1e-6)
    moves = (
        {"PCNB", "PSNBNSA", "PSCE", "TME"}
        if var == "DIPCOP"
        else {"PSCR", "DEP", "TME", "CGGPSPSF"}
    )
    for col in cols:
        expected = -1000 if col == "PSCB" and var == "DIPCOP" else 1000 * (col in moves)
        np.testing.assert_allclose(delta[col], expected, atol=1e-6, err_msg=col)


def test_pcnb_requires_every_other_input():
    from obr_macro.reform_analysis import (
        PCNB_EQ,
        PCNB_TERMS,
        _restore_borrowing_identity,
    )
    from tests.test_apply_shock import _bare_solver

    assert "KGLAPC" not in PCNB_TERMS
    solver = _bare_solver()
    for col in ("PCNB", *PCNB_TERMS):
        solver.data[col] = 1.0
    args = (solver, "2025Q1", "2025Q4", PCNB_EQ, PCNB_TERMS)
    solver.data.loc[solver.index[1], "IPCPS"] = np.nan
    assert not _restore_borrowing_identity(*args)
    solver.data = solver.data.drop(columns=["IPCPS"])
    assert not _restore_borrowing_identity(*args)
    solver.data["IPCPS"] = 1.0
    assert _restore_borrowing_identity(*args)
    assert solver.eq_for_var["PCNB"] is PCNB_EQ
