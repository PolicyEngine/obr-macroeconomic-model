"""The OBR's small economic model, for Bank Rate shocks.

The large model's published equations carry Bank Rate to GDP through
consumption only, and to CPI not at all. The OBR keeps a separate small model
for shocks like this one and published its equations and calibration on
23 July 2026:

    Gibbs, R., "An update to the OBR's small economic model",
    https://articles.obr.uk/an-update-to-the-obrs-small-economic-model/

This module solves the three equations that matter for a Bank Rate shock, as
deviations from a baseline:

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
    A = np.zeros((3 * T, 3 * T))
    b = np.zeros(3 * T)

    def add(row, var, t, coef):
        if 0 <= t < T:  # zero before the shock and after the horizon
            A[row, 3 * t + var] += coef

    y, pi, r = 0, 1, 2
    for t in range(T):
        row = 3 * t
        add(row, y, t, 1.0)
        add(row, y, t - 1, -IS_LAG)
        add(row, y, t + 1, -(1.0 - IS_LAG))
        add(row, r, t - 1, -IS_REAL_RATE)
        add(row, pi, t - 1, IS_REAL_RATE)

        add(row + 1, pi, t, 1.0)
        add(row + 1, pi, t - 1, -INFLATION_LAG)
        add(row + 1, y, t - 2, -INFLATION_GAP)

        add(row + 2, r, t, 1.0)
        if t < path.size:
            b[row + 2] = path[t]
        else:
            add(row + 2, r, t - 1, -RATE_SMOOTHING)
            add(row + 2, y, t + 1, -(1.0 - RATE_SMOOTHING) * RATE_GAP)
            add(row + 2, pi, t + 4, -(1.0 - RATE_SMOOTHING) * RATE_INFLATION)
    x = np.linalg.solve(A, b).reshape(T, 3)[:quarters]
    return {
        "output_gap": x[:, y].tolist(),
        "inflation": x[:, pi].tolist(),
        "bank_rate": x[:, r].tolist(),
    }


def attach_small_model(out, path) -> None:
    """Append the small model's response to a ``run_reform`` Bank Rate frame."""
    res = bank_rate_response(path, len(out))
    out["small_model_gdp_pct"] = res["output_gap"]
    out["small_model_inflation_pp"] = res["inflation"]
    out["small_model_bank_rate_pp"] = res["bank_rate"]
    out.attrs["small_model"] = True
    out.attrs["small_model_note"] = NOTE
