"""The OBR's small economic model, for Bank Rate shocks and policy responses.

The large model's published equations carry Bank Rate to GDP through
consumption only, and to CPI not at all. The OBR keeps a separate small model
for shocks like this one and published its equations and calibration on
23 July 2026:

    Gibbs, R., "An update to the OBR's small economic model",
    https://articles.obr.uk/an-update-to-the-obrs-small-economic-model/

This module solves three of its equations as deviations from a baseline:

    y  = 0.7 y(-1) + 0.3 y(+1) - 0.1 (R(-1) - pi(-1))          IS relation
    pi = 0.75 pi(-1) + 0.1 y(-2)                               Phillips curve
    R  = 0.6 R(-1) + 0.4 (0.5 y(+1) + 1.5 pi(+4))              Taylor rule

``y`` is the output gap (% of potential output; potential does not move, so it
is also the % change in GDP), ``pi`` is inflation and ``R`` Bank Rate, both in
percentage points at an annual rate.

The exchange rate is left out. The article does not say which way its exchange
rate is quoted or how its interest rates are scaled in the parity condition,
and the readings tried all match the OBR's Chart 2 less well than leaving it
out (``docs/small_model.md``).

``bank_rate_response`` answers a Bank Rate shock. ``policy_response`` takes a GDP
path worked out with Bank Rate and prices unchanged, such as the large model's
answer to a spending shock, and lets Bank Rate, inflation and output respond to
it (``docs/policy_response.md``).
"""

from __future__ import annotations

import numpy as np

SOURCE = (
    "OBR, 'An update to the OBR's small economic model' (R. Gibbs, 23 July "
    "2026), Technical annex and Table 1, latest specification"
)
IS_LAG = 0.7
IS_REAL_RATE = -0.1
INFLATION_LAG = 0.75
INFLATION_GAP = 0.1
RATE_SMOOTHING = 0.6
RATE_GAP = 0.5
RATE_INFLATION = 1.5

# Quarters solved beyond the last one asked for; doubling it moves nothing at
# four decimals (tests/test_small_model.py).
_TAIL = 80
# The shocks ``run_reform(policy_response=True)`` takes: spending and household
# income, which reach GDP through demand. Indirect taxes and labour costs also
# move prices, and Bank Rate would respond to those too.
POLICY_RESPONSE_VARS = ("CGG", "CGSB", "CGOTR", "TYEM", "EENIC", "HHDI_ADDFACTOR")
# A lasting GDP effect fades slowly, so this solve needs a longer one.
_POLICY_TAIL = 160

# The article charts a rise held for four quarters. The output equation is close
# to a unit root, so longer paths build up fast (12 quarters gives -3.4% of GDP)
# and there is nothing published to check them against.
MAX_QUARTERS = 4

NOTE = (
    "Not the large model's dynamics: small_model_* columns are the response of "
    "the OBR's separate small economic model to the same Bank Rate path, "
    "rebuilt from its July 2026 article without the exchange rate. Bank Rate "
    "follows the shock while it lasts and the small model's policy rule after "
    "that. Do not add them to delta_gdp_m: both contain the effect on "
    "consumption. For a Bank Rate question quote these columns: the large "
    "model has no route from Bank Rate to prices or business investment. "
    "Source: " + SOURCE + "."
)
# Attached to a Bank Rate result without the columns above.
OFF_NOTE = (
    "The OBR's small economic model is not in this result, so the effect shown "
    "leaves out most of what Bank Rate does and has no effect on inflation. "
    f"It covers rises held for up to {MAX_QUARTERS} quarters, the length the "
    f"OBR charts: pass periods={MAX_QUARTERS} or less to get it."
)


def check_path(path) -> np.ndarray:
    """The Bank Rate path as an array, or a ValueError."""
    path = np.asarray(path, dtype=float)
    if path.ndim != 1 or path.size == 0 or not np.isfinite(path).all():
        raise ValueError("path must be a non-empty list of finite numbers")
    if path.size > MAX_QUARTERS:
        raise ValueError(
            f"small_model covers Bank Rate shocks of up to {MAX_QUARTERS} "
            f"quarters, the length the OBR charts; got {path.size}. "
            "Pass periods=4 or less."
        )
    return path


def bank_rate_response(path, quarters: int, *, tail: int = _TAIL) -> dict:
    """Response to Bank Rate held at ``path`` (percentage points), then the rule.

    Returns ``{"output_gap", "inflation", "bank_rate"}``, one value a quarter
    from the first quarter of the shock. Expectations are model-consistent, so
    the whole path is known from the first quarter.
    """
    path = check_path(path)
    if quarters < 1:
        raise ValueError("quarters must be positive")
    T = max(quarters, path.size) + tail
    return _named(_solve(T, rate=path), quarters)


def output_gap_response(path, quarters: int, *, tail: int = _TAIL) -> dict:
    """Response to the output gap held at ``path`` (%), then the equations.

    This is the experiment of the article's Chart 1. It is here to test the
    rebuild: nothing in ``run_reform`` uses it.
    """
    path = np.asarray(path, dtype=float)
    return _named(_solve(max(quarters, path.size) + tail, gap=path), quarters)


def policy_response(gdp_path, quarters: "int | None" = None, *, tail=_POLICY_TAIL):
    """What becomes of a GDP effect once Bank Rate and inflation respond to it.

    ``gdp_path`` is the effect on real GDP, in % of baseline, one value a
    quarter, worked out with Bank Rate and inflation at baseline. After its last
    quarter it is held at its last value. The IS relation is shifted by the
    amount that reproduces the path when the real rate does not move, and then
    all three equations are solved together. Expectations are model-consistent.

    Same keys as :func:`bank_rate_response`; ``output_gap`` is the GDP effect
    after the policy response.
    """
    path = np.asarray(gdp_path, dtype=float)
    if path.ndim != 1 or path.size == 0 or not np.isfinite(path).all():
        raise ValueError("gdp_path must be a non-empty list of finite numbers")
    quarters = path.size if quarters is None else quarters
    if quarters < 1:
        raise ValueError("quarters must be positive")
    T = max(quarters, path.size) + tail
    held = np.concatenate([[0.0], path, np.full(T + 1 - path.size, path[-1])])
    shift = held[1:-1] - IS_LAG * held[:-2] - (1.0 - IS_LAG) * held[2:]
    return _named(_solve(T, shift=shift), quarters)


def _named(x, quarters: int) -> dict:
    names = ("output_gap", "inflation", "bank_rate")
    return {name: x[:quarters, i].tolist() for i, name in enumerate(names)}


def _solve(T: int, *, rate=(), gap=(), shift=None) -> np.ndarray:
    """The three equations over ``T`` quarters, zero before and after.

    ``rate`` and ``gap`` hold Bank Rate and the output gap at given values in
    the first quarters, in place of their own equations. ``shift`` is added to
    the IS relation.
    """
    A = np.zeros((3 * T, 3 * T))
    b = np.zeros(3 * T)

    def add(row, var, t, coef):
        if 0 <= t < T:  # zero before the shock and after the horizon
            A[row, 3 * t + var] += coef

    y, pi, r = 0, 1, 2
    for t in range(T):
        row = 3 * t
        add(row, y, t, 1.0)
        if t < len(gap):
            b[row] = gap[t]
        else:
            add(row, y, t - 1, -IS_LAG)
            add(row, y, t + 1, -(1.0 - IS_LAG))
            add(row, r, t - 1, -IS_REAL_RATE)
            add(row, pi, t - 1, IS_REAL_RATE)
            if shift is not None:
                b[row] = shift[t]

        add(row + 1, pi, t, 1.0)
        add(row + 1, pi, t - 1, -INFLATION_LAG)
        add(row + 1, y, t - 2, -INFLATION_GAP)

        add(row + 2, r, t, 1.0)
        if t < len(rate):
            b[row + 2] = rate[t]
        else:
            add(row + 2, r, t - 1, -RATE_SMOOTHING)
            add(row + 2, y, t + 1, -(1.0 - RATE_SMOOTHING) * RATE_GAP)
            add(row + 2, pi, t + 4, -(1.0 - RATE_SMOOTHING) * RATE_INFLATION)
    return np.linalg.solve(A, b).reshape(T, 3)


def attach_small_model(out, path) -> None:
    """Append the small model's response to a ``run_reform`` Bank Rate frame."""
    res = bank_rate_response(path, len(out))
    out["small_model_gdp_pct"] = res["output_gap"]
    out["small_model_inflation_pp"] = res["inflation"]
    out["small_model_bank_rate_pp"] = res["bank_rate"]
    out.attrs["small_model"] = True
    out.attrs["small_model_note"] = NOTE


POLICY_NOTE = (
    "Not the large model's dynamics: policy_response_* columns let Bank Rate and "
    "inflation respond to this run's GDP effect, using the OBR's separate small "
    "economic model. policy_response_gdp_pct replaces pct_gdp for a question "
    "that includes the Bank of England's response; do not add the two. No other "
    "column changes, so consumption, investment and borrowing are still the "
    "effects with Bank Rate unchanged. After the last quarter shown the GDP "
    "effect without a response is held at its last value. An opt-in that joins "
    "two OBR models; the OBR publishes no such calculation. "
    "Source: " + SOURCE + "."
)


def attach_policy_response(out) -> None:
    """Append the GDP, inflation and Bank Rate effects with a policy response."""
    res = policy_response(out["pct_gdp"].to_numpy(dtype=float))
    out["policy_response_gdp_pct"] = res["output_gap"]
    out["policy_response_inflation_pp"] = res["inflation"]
    out["policy_response_bank_rate_pp"] = res["bank_rate"]
    out.attrs["policy_response"] = True
    out.attrs["policy_response_note"] = POLICY_NOTE
