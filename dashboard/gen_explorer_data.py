"""Generate real solver output for the dashboard's interactive explorer.

Solves five scenarios (government consumption, exports and Bank Rate) and
captures the baseline-vs-shock delta for a panel of variables across the full
horizon, then writes a compact JSON the dashboard embeds.

Every scenario is built from the template ``run_reform`` uses
(``_build_reform_template``), so it is scored around the baseline anchored to
the EFO and agrees with ``results/`` where the experiment is the same
(issue #92; tests/test_dashboard_fresh.py checks it).

    uv run python dashboard/gen_explorer_data.py

About four minutes on a laptop (15 solves, 26 Nov 2026). The file records the
fingerprint of the packaged input data it was generated from;
tests/test_dashboard_fresh.py checks that on every run, and re-solves every
scenario against the committed file under ``--runslow``.
"""

import json
from pathlib import Path

import numpy as np

from obr_macro.data import input_fingerprint
from obr_macro.reform_analysis import _build_reform_template

START, END = "2025Q1", "2027Q4"
OUT = Path(__file__).resolve().parent / "public" / "data" / "explorer_data.json"

# Corporation-tax scenarios are excluded. Historically because the closure's
# deviation diverged (~x2 per quarter, reaching tens of £bn); that was fixed
# 2026-08 (log-space anchoring gives it a steady state — see
# reform_analysis._stabilise_investment_closure), but the scenarios stay out
# until the re-estimated response has a sourced benchmark to be checked
# against (the multiplier table this repo encodes from the OBR's November 2023 article,
# obr_macro/published_conventions.py, has no corporation-tax row) — the same status as gen_reform_grid's TCPRO
# lever. The government-investment scenario (CGIPS +£3bn a quarter) is excluded because
# under the standard closure IF is a given input (CGIPS -> GGIPS -> GGI never
# reaches GDP), so it is structurally unable to move anything.
SCENARIOS = [
    dict(
        id="gov_spend",
        name="£5bn government spending",
        var="CGG",
        shock=1250,
        periods=12,
        closure=False,
        tag="Demand",
        shocklab="CGG +£1.25bn/qtr",
    ),
    dict(
        id="austerity",
        name="£10bn spending cut (austerity)",
        var="CGG",
        shock=-2500,
        periods=12,
        closure=False,
        tag="Demand",
        shocklab="CGG −£2.5bn/qtr",
    ),
    dict(
        id="export_rise",
        name="£10bn export boom",
        var="X",
        shock=2500,
        periods=12,
        closure=False,
        tag="Demand",
        shocklab="X +£2.5bn/qtr",
    ),
    dict(
        id="export_cut",
        name="£10bn export slump",
        var="X",
        shock=-2500,
        periods=12,
        closure=False,
        tag="Demand",
        shocklab="X −£2.5bn/qtr",
    ),
    dict(
        id="rate_rise",
        name="1pp Bank Rate rise",
        var="R",
        shock=1.0,
        periods=12,
        closure=False,
        tag="Monetary",
        shocklab="R +1pp",
    ),
]

# variable code -> (label, unit, kind). kind drives how the display number is computed.
VARS = [
    ("GDPM", "Real GDP", "£bn", "money"),
    ("CONS", "Household consumption", "£bn", "money"),
    ("IF", "Total investment", "£bn", "money"),
    ("IBUS", "Business investment", "£bn", "money"),
    ("ETLFS", "Employment", "000s jobs", "raw"),
    ("LFSUR", "Unemployment rate", "pp", "raw"),
    ("CPI", "Consumer prices (CPI)", "% vs base", "pct"),
    ("RHHDI", "Real household income", "£bn", "money"),
]


def disp(kind, base, shock):
    if base is None or shock is None or not (np.isfinite(base) and np.isfinite(shock)):
        return None
    d = shock - base
    if kind == "money":
        return round(d / 1000.0, 4)  # £m -> £bn
    if kind == "pct":
        return round(100.0 * d / base, 4) if abs(base) > 1e-9 else None
    return round(d, 4)  # raw (000s jobs, pp)


# Plausibility caps per display unit (same rule as gen_reform_grid). A response
# beyond these is the solver diverging, not economics — drop the variable and
# warn rather than ship a runaway value to the dashboard.
SANE = {"money": 2000.0, "pct": 100.0, "raw": 10000.0}


def is_sane(kind, arr):
    cap = SANE.get(kind, 1e12)
    return all(v is None or abs(v) <= cap for v in arr)


# Minimum |Δ| per display unit before the divergence test applies — tiny
# responses are allowed to wobble.
SMALL = {"money": 2.0, "pct": 2.0, "raw": 200.0}


def is_diverging(kind, arr):
    """A response still accelerating at the end of the horizon is the solver
    diverging (the corp-tax failure mode: ~x2 per quarter), not economics.
    A genuine multiplier path flattens; require the final value to be less
    than 2x the value a year earlier once the response is material."""
    vals = [abs(v) for v in arr if v is not None]
    if not vals or max(vals) < SMALL.get(kind, 1e12):
        return False
    a, b = arr[-5], arr[-1]
    if a is None or b is None or abs(a) < 1e-9:
        return True  # material response appearing from nothing in the last year
    return abs(b) / abs(a) > 2.0


def is_symmetric(pos_arr, neg_arr):
    """Same guard as gen_reform_grid: a genuine response to ± shocks roughly
    mirrors; a response dominated by non-converged-equation noise is
    direction-invariant (or wildly lopsided) and fails this."""
    pairs = [
        (x, y) for x, y in zip(pos_arr, neg_arr) if x is not None and y is not None
    ]
    if not pairs:
        return False
    mag = max(max(abs(x) for x, _ in pairs), max(abs(y) for _, y in pairs))
    if mag < 0.05:
        return True
    worst = max(abs(x + y) for x, y in pairs)
    return worst <= 0.6 * mag


def _delta_series(bdat, sdat, t0, t1):
    """Per-variable display deltas (shock minus base) over the horizon."""
    out = {}
    for code, _lab, _unit, kind in VARS:
        if code not in bdat.columns or code not in sdat.columns:
            continue
        out[code] = [
            disp(kind, float(bdat.iloc[t][code]), float(sdat.iloc[t][code]))
            for t in range(t0, t1 + 1)
        ]
    return out


def run_scenario(sc):
    # Baseline and shocked runs are clones of run_reform's own template: the
    # same closures, the instrument exogenous in both, and the add-factors that
    # hold the baseline on the EFO path frozen into both. The delta then
    # isolates the shock.
    template = _build_reform_template(sc["var"], START, END, sc["closure"])
    base = template.clone()

    # apply_shock moves the instrument alone. For CGG that is the real-only
    # shock (run_reform's nominal_consistent=False).
    shock = template.clone()
    shock.apply_shock(sc["var"], sc["shock"], START, periods=sc["periods"])

    # Mirror run (same magnitude, opposite sign) purely for the symmetry
    # guard: channels whose ± responses do not roughly mirror are dominated
    # by non-converged-equation noise, not economics, and are dropped.
    mirror = template.clone()
    mirror.apply_shock(sc["var"], -sc["shock"], START, periods=sc["periods"])

    base.solve(START, END)
    bdat = base.data.copy()
    shock.solve(START, END)
    sdat = shock.data.copy()
    mirror.solve(START, END)
    mdat = mirror.data.copy()

    t0, t1 = base.period_idx(START), base.period_idx(END)
    periods = [str(base.index[t]) for t in range(t0, t1 + 1)]

    shock_series = _delta_series(bdat, sdat, t0, t1)
    mirror_series = _delta_series(bdat, mdat, t0, t1)

    series = {}
    for code, _lab, _unit, kind in VARS:
        if code not in shock_series:
            continue
        arr = shock_series[code]
        if not is_symmetric(arr, mirror_series.get(code, [])):
            print(
                f"[gen]   ! dropping {code} (± responses do not mirror; "
                "artifact-dominated)",
                flush=True,
            )
            continue
        if not is_sane(kind, arr):
            print(f"[gen]   ! dropping {code} (diverged, |Δ| over cap)", flush=True)
            continue
        if is_diverging(kind, arr):
            print(
                f"[gen]   ! dropping {code} (still accelerating at horizon end)",
                flush=True,
            )
            continue
        # keep only if something actually moves
        if any(v is not None and abs(v) > 1e-9 for v in arr):
            series[code] = arr
    return periods, series


NOTE = (
    "Emulator output (15 Oct 2025 OBR model code). Deltas are shocked-minus-control "
    "with identical model structure in both runs, around a baseline anchored to the "
    "OBR's published forecast. Under the demand closure the shock "
    "lands directly in the GDP identity and the behavioural second round is largely "
    "inactive, so the impact multiplier is ~1 by construction (the OBR's own published "
    "first-year multiplier for public services is 0.45, November 2023). "
    "Under this closure business investment is a residual, so its change in the "
    "spending and export scenarios is a price artefact, not a response of firms. "
    "Corporation-tax scenarios are not part of this explorer: they need the investment "
    "closure (see the README). Scenarios whose ± responses fail a symmetry check are "
    "dropped by the generator. Imports are held, as in the published listing "
    "(run_reform's import_response=False). Illustrative, not an OBR forecast."
)


def build_data():
    periods_ref = None
    out_scen = []
    for sc in SCENARIOS:
        print(f"[gen] running {sc['id']} ...", flush=True)
        periods, series = run_scenario(sc)
        periods_ref = periods_ref or periods
        if not series:
            print(
                f"[gen]   ! dropping scenario {sc['id']} entirely: no channel "
                "survived the divergence guards",
                flush=True,
            )
            continue
        out_scen.append(
            {
                "id": sc["id"],
                "name": sc["name"],
                "tag": sc["tag"],
                "var": sc["var"],
                "shock": sc["shocklab"],
                "closure": "investment" if sc["closure"] else "standard",
                "series": series,
            }
        )
        moved = ", ".join(series.keys())
        print(f"[gen]   moved: {moved}", flush=True)

    return {
        "meta": {
            "start": START,
            "end": END,
            "inputs_sha256": input_fingerprint(),
            "note": NOTE,
        },
        "periods": periods_ref,
        "variables": [{"code": c, "label": lbl, "unit": u} for c, lbl, u, _ in VARS],
        "scenarios": out_scen,
    }


def main():
    data = build_data()
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"[gen] wrote {OUT}", flush=True)


if __name__ == "__main__":
    main()
