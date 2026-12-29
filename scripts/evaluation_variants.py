"""Diagnose the five benchmarked rows of ``results/evaluation.json``.

Reruns each row's experiment with every option of ``run_reform`` that applies
to its instrument: alone, and in every combination that ``run_reform`` accepts.
Writes ``results/evaluation_variants.json`` and the tables in
``docs/evaluation_variants.md``.

This is a diagnosis. Variants are not chosen by fit: the list comes from the
option rules (``variants()``), and every run is reported. No default changes,
and the evaluation page scores the default run only.

    uv run python scripts/evaluation_variants.py --instrument R --out part.json
    uv run python scripts/evaluation_variants.py --merge part*.json
    uv run python scripts/evaluation_variants.py --render   # no solve
    uv run python scripts/evaluation_variants.py --check    # no solve

``--instrument`` solves; the other modes only read and write files.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import inspect
import json
import platform
import subprocess
import sys
import time
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np

from obr_macro import reform_analysis as ra
from obr_macro.data import input_fingerprint

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "evaluation_variants.json"
PAGE = ROOT / "docs" / "evaluation_variants.md"
START, END = "2025Q1", "2027Q4"
SERIES = (
    "GDPM GDPMPS CONS IF IBUSX M MS HHDI FYCPR PSCR PSNBNSA CPI LFSUR RMORT"
).split()
LEVELS = ("GDPM", "GDPMPS")

# The experiments of results/demo_shocks.json that the evaluation rows read.
EXPERIMENTS = {
    "R": {"demo": "bank_rate", "shock": 1.0, "periods": 4},
    "CGG": {"demo": "cgg", "shock": 1250.0, "periods": 12},
    "TYEM": {"demo": "income_tax", "shock": 6900 / 4, "periods": 12},
}
ROW_INSTRUMENT = {
    "bank_rate_100bp_gdp_peak": "R",
    "bank_rate_100bp_inflation_peak": "R",
    "gov_consumption_multiplier_y1": "CGG",
    "gov_consumption_multiplier_vs_ramey": "CGG",
    "income_tax_multiplier_y1": "TYEM",
}

# Every option of run_reform, set away from its default. For CGG the default of
# nominal_consistent depends on the closure, so its switch flips that default.
SWITCHES = {
    "small_model": False,
    "import_response": False,
    "employment_response": True,
    "debt_interest": True,
    "published_conventions": True,
    "monetary_conditioning": True,
    "price_passthrough": True,
    "investment_closure": True,
    "nominal_gdp_pin": False,
    "nominal_consistent": "flip",
    "income_loss_response": True,
}
# Accepted for these instruments but not applied (run_reform says so in attrs).
# Run alone, to show that; a combination would repeat the run without it.
NO_OP = {("R", "published_conventions"), ("TYEM", "published_conventions")}


class _Accepted(Exception):
    """run_reform's option checks passed: it asked for the model template."""


def kwargs_for(var, switches):
    kwargs = {name: SWITCHES[name] for name in switches}
    if "nominal_consistent" in kwargs:
        pin = "investment_closure" not in kwargs and "nominal_gdp_pin" not in kwargs
        if var in ra.NOMINAL_SPENDING_LEGS:
            kwargs["nominal_consistent"] = not pin
        else:
            kwargs["nominal_consistent"] = True
    return kwargs


def refusal(var, kwargs):
    """Why run_reform refuses these options, or None. Solves nothing."""

    def stop(*args, **kw):
        raise _Accepted

    original = ra._build_reform_template
    ra._build_reform_template = stop
    try:
        ra.run_reform("probe", var, EXPERIMENTS[var]["shock"], **kwargs)
    except _Accepted:
        return None
    except ValueError as error:
        return str(error)
    finally:
        ra._build_reform_template = original
    raise AssertionError("run_reform returned without building a template")


def imports_already_off(var, kwargs):
    """The other options already turn the import response off by themselves."""
    options = {
        k: v
        for k, v in kwargs.items()
        if k in inspect.signature(ra.import_response_default).parameters
    }
    return ra.import_response_default(var, **options) is not None


def variants(var):
    """Every distinct set of switches run_reform accepts for this instrument.

    The Bank Rate rows quote the small model, which no other option changes, so
    every other Bank Rate variant is of the large model: small_model off.
    """
    out = [()] if var == "R" else []
    first = ("small_model",) if var == "R" else ()
    others = [name for name in SWITCHES if name != "small_model"]
    for size in range(len(others) + 1):
        for chosen in combinations(others, size):
            switches = first + chosen
            # The investment closure already turns the pin off.
            if {"investment_closure", "nominal_gdp_pin"} <= set(switches):
                continue
            if "import_response" in chosen and imports_already_off(
                var, kwargs_for(var, chosen)
            ):
                continue
            if size > 1 and any((var, name) in NO_OP for name in chosen):
                continue
            if refusal(var, kwargs_for(var, switches)) is None:
                out.append(switches)
    return out


@contextlib.contextmanager
def _recorded_clones():
    """Collect the solver clones run_reform makes, to read series it drops."""
    original, clones = ra._build_reform_template, []

    class Recorder:
        def __init__(self, template):
            self._template = template

        def __getattr__(self, name):
            return getattr(self._template, name)

        def clone(self):
            clones.append(self._template.clone())
            return clones[-1]

    ra._build_reform_template = lambda *a, **k: Recorder(original(*a, **k))
    try:
        yield clones
    finally:
        ra._build_reform_template = original


def _round(values, digits=3):
    return [round(float(x), digits) + 0.0 for x in values]


def annual_rate(index):
    """Annual % change of a quarterly index that starts four quarters early."""
    index = np.asarray(index, dtype=float)
    return 100 * (index[4:] / index[:-4] - 1)


def solve(var, switches):
    """One run_reform call and the series behind the evaluation rows."""
    exp, kwargs = EXPERIMENTS[var], kwargs_for(var, switches)
    started = time.time()
    with _recorded_clones() as clones:
        frame = ra.run_reform(
            "variant", var, exp["shock"], periods=exp["periods"], **kwargs
        )
    base, shocked = clones[0], clones[-1]
    t0, t1 = base.period_idx(START), base.period_idx(END) + 1

    def series(solver, code, lead=0):
        return solver.data[code].iloc[t0 - lead : t1].to_numpy(float)

    deltas = {c: series(shocked, c) - series(base, c) for c in SERIES}
    miss = np.abs(deltas["GDPM"] - frame["delta_gdp_m"].to_numpy(float)).max()
    if miss > 1e-6:
        raise AssertionError(f"{var} {switches}: series are not run_reform's ({miss})")
    inflation = annual_rate(series(shocked, "CPI", 4)) - annual_rate(
        series(base, "CPI", 4)
    )
    return {
        "var": var,
        "switches": list(switches),
        "kwargs": kwargs,
        "import_response": bool(frame.attrs["import_response"]),
        "small_model": {
            c: _round(frame[c])  # 3 decimals, as in results/demo_shocks.json
            for c in ("small_model_gdp_pct", "small_model_inflation_pp")
            if c in frame
        },
        "nonconverged_quarters": [
            str(q) for q in frame.attrs["solver_nonconverged_periods"]
        ],
        "published_conventions_note": frame.attrs.get("published_conventions_note"),
        "deltas_m": {c: _round(d) for c, d in deltas.items()},
        "baseline_levels": {c: _round(series(base, c)) for c in LEVELS},
        "delta_annual_cpi_inflation_pp": _round(inflation, 6),
        "runtime_s": round(time.time() - started, 1),
    }


def _evaluation_script():
    spec = importlib.util.spec_from_file_location(
        "_build_evaluation", ROOT / "scripts" / "build_evaluation.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row_value(row_id, run):
    """The evaluation row's own formula, applied to one variant."""
    ev, exp = _evaluation_script(), EXPERIMENTS[run["var"]]
    shock = {
        "shock": exp["shock"],
        "shocked_quarters": exp["periods"],
        "run_reform": run["small_model"],
        "pair": {
            "deltas_m": run["deltas_m"],
            "baseline_levels": run["baseline_levels"],
        },
    }
    value = {
        "bank_rate_100bp_gdp_peak": lambda: ev.bank_rate_gdp_peak(shock),
        "bank_rate_100bp_inflation_peak": lambda: ev.peak(
            run["small_model"].get("small_model_inflation_pp")
            or run["delta_annual_cpi_inflation_pp"]
        ),
        "gov_consumption_multiplier_y1": lambda: ev.spending_multiplier(shock, 4),
        "gov_consumption_multiplier_vs_ramey": lambda: ev.spending_multiplier(
            shock, 12
        ),
        "income_tax_multiplier_y1": lambda: ev.tax_multiplier(shock, 4),
    }[row_id]()
    return round(float(value), 4) + 0.0


def benchmark_gap(value, benchmark):
    """Distance to the benchmark: to the point, or to the nearer range end."""
    if benchmark["kind"] == "point":
        return abs(value - benchmark["value"])
    return max(benchmark["low"] - value, value - benchmark["high"], 0.0)


def reading(run, value, default, bench):
    """How a variant compares with the benchmark and with the default run."""
    if not run["switches"]:
        return "scored"
    if run["nonconverged_quarters"]:
        return "not usable: no convergence"
    if "published_conventions" in run["switches"] and (
        run["var"] in ra.INSTRUMENT_CONVENTIONS
    ):
        return "imposed, not a model result"
    if value == default:
        return "no change"
    gap = benchmark_gap(value, bench)
    if gap == 0:
        return "inside the range"
    change = round(gap - benchmark_gap(default, bench), 4)
    return "same distance" if change == 0 else "closer" if change < 0 else "further"


def rows(runs):
    evaluation = json.loads((ROOT / "results" / "evaluation.json").read_text())
    checks = {c["id"]: c for c in evaluation["checks"]}
    out = []
    for row_id, var in ROW_INSTRUMENT.items():
        bench = {
            k: checks[row_id]["benchmark"][k] for k in ("kind", "value", "low", "high")
        }
        mine = [r for r in runs if r["var"] == var]
        default = row_value(row_id, mine[0])
        assert mine[0]["switches"] == []
        listed = []
        for run in mine:
            value = row_value(row_id, run)
            listed.append(
                {
                    "switches": run["switches"],
                    "value": value,
                    "reading": reading(run, value, default, bench),
                    "converged": not run["nonconverged_quarters"],
                }
            )
        out.append(
            {
                "id": row_id,
                "unit": checks[row_id]["unit"],
                "benchmark": bench,
                "why": WHY[row_id],
                "variants": listed,
            }
        )
    return out


def merge(parts):
    loaded = [json.loads(Path(p).read_text()) for p in parts]
    runs = [
        run
        for var in EXPERIMENTS
        for p in loaded
        for run in p["runs"]
        if run["var"] == var
    ]
    head = {
        k: loaded[0][k] for k in ("model_commit", "machine", "python", "inputs_sha256")
    }
    for part in loaded:
        assert {k: part[k] for k in head} == head, "parts come from different runs"
    return {
        "schema": 1,
        "source": "scripts/evaluation_variants.py",
        **head,
        "window": [START, END],
        "units": "changes from baseline: GBP m a quarter (GDPM, CONS, IF, IBUSX, M and "
        "MS chained volume, the rest current prices); CPI index points; LFSUR and "
        "RMORT percentage points",
        "purpose": "diagnosis: variants are not chosen by fit, and the evaluation "
        "page scores the default only",
        "rows": rows(runs),
        "runs": runs,
    }


LABELS = {
    "small_model": "Large model",
    "import_response": "Imports held",
    "employment_response": "Employment responds",
    "debt_interest": "Debt interest responds",
    "published_conventions": "OBR published conventions",
    "monetary_conditioning": "Mortgage rate follows Bank Rate",
    "investment_closure": "Investment closure",
    "nominal_gdp_pin": "Nominal-GDP pin off",
    "nominal_consistent": "Cash legs switched",
    "income_loss_response": "Households cut back more",
}
# One plain sentence a row: the missing or switched-off channel behind the gap.
WHY = {
    "bank_rate_100bp_gdp_peak": (
        "The default quotes the OBR's small model, whose output equation is close to a "
        "unit root, so its fall is large. In the large model Bank Rate reaches GDP only "
        "through household interest and consumption."
    ),
    "bank_rate_100bp_inflation_peak": (
        "The default quotes the OBR's small model. No option moves the large model's "
        "zero: its CPI equation (l.314) is commented out in the published listing, and "
        "no equation takes the output gap (l.743) to prices."
    ),
    "gov_consumption_multiplier_y1": (
        "Spending enters the GDP identity one for one. About a tenth goes on imports, "
        "and nothing else (interest rates, sterling or real wages) crowds it out."
    ),
    "gov_consumption_multiplier_vs_ramey": (
        "Inside the range because imports respond. With imports held it is just above 1, "
        "outside it. About two-thirds of the import response rests on an assumed goods "
        "elasticity of 1."
    ),
    "income_tax_multiplier_y1": (
        "Consumption follows income slowly (short-run elasticity 0.10, l.4), part of the "
        "fall in demand is a fall in imports, and investment and the wage bill do not "
        "respond."
    ),
}
HEADINGS = {
    "bank_rate_100bp_gdp_peak": "Bank Rate +1pp for a year: peak real GDP, %",
    "bank_rate_100bp_inflation_peak": (
        "Bank Rate +1pp for a year: peak annual CPI inflation, percentage points"
    ),
    "gov_consumption_multiplier_y1": (
        "Government consumption: real GDP per real pound, first four quarters"
    ),
    "gov_consumption_multiplier_vs_ramey": (
        "Government consumption: real GDP per real pound, 12 quarters"
    ),
    "income_tax_multiplier_y1": (
        "Income tax: current-price GDP lost per pound raised, first four quarters"
    ),
}


def number(value):
    return f"{value:.4f}".rstrip("0").rstrip(".").replace("-", "−") if value else "0"


def benchmark_text(bench):
    if bench["kind"] == "point":
        return number(bench["value"])
    return f"{number(bench['low'])} to {number(bench['high'])}"


def table(row):
    lines = [
        f"Benchmark: {benchmark_text(row['benchmark'])}.",
        "",
        "| Run | Value | Against the benchmark |",
        "|---|--:|---|",
    ]
    for v in row["variants"]:
        name = " + ".join(LABELS[s] for s in v["switches"]) or "**Default**"
        lines.append(f"| {name} | {number(v['value'])} | {v['reading'].capitalize()} |")
    return "\n".join(lines)


def summary(payload):
    lines = [
        "| Check | Default (scored) | Benchmark | What explains the gap |",
        "|---|--:|--:|---|",
    ]
    for row in payload["rows"]:
        lines.append(
            f"| {HEADINGS[row['id']]} | {number(row['variants'][0]['value'])} | "
            f"{benchmark_text(row['benchmark'])} | {row['why']} |"
        )
    return "\n".join(lines)


def rendered(page, payload):
    """The page with each generated table put between its markers."""
    blocks = {"summary": summary(payload)}
    blocks |= {row["id"]: table(row) for row in payload["rows"]}
    for name, block in blocks.items():
        start, end = f"<!-- table:{name} -->", f"<!-- /table:{name} -->"
        if page.count(start) != 1 or page.count(end) != 1:
            raise ValueError(f"docs/evaluation_variants.md needs one {start} block")
        head, rest = page.split(start)
        page = f"{head}{start}\n{block}\n{end}{rest.split(end)[1]}"
    return page


def problems(payload, page):
    """What makes the committed file or page out of date. No solve."""
    out = []
    if payload["inputs_sha256"] != input_fingerprint():
        out.append("the input data changed since the runs")
    evaluation = json.loads((ROOT / "results" / "evaluation.json").read_text())
    scored = {c["id"]: c["value"] for c in evaluation["checks"]}
    if payload["rows"] != rows(payload["runs"]):
        out.append("the rows are not what the stored runs and benchmarks give")
    for row in payload["rows"]:
        if row["variants"][0]["value"] != scored[row["id"]]:
            out.append(f"{row['id']}: the default is not results/evaluation.json's")
    for var in EXPERIMENTS:
        stored = [tuple(r["switches"]) for r in payload["runs"] if r["var"] == var]
        if stored != variants(var):
            out.append(f"{var}: run_reform's options changed, so the run list did")
    if rendered(page, payload) != page:
        out.append("the tables in docs/evaluation_variants.md differ from the JSON")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--instrument", choices=EXPERIMENTS)
    mode.add_argument("--merge", nargs="+", metavar="PART")
    mode.add_argument("--render", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--only", type=int, help="solve only this many variants")
    args = parser.parse_args(argv)
    if args.instrument:
        if args.out is None:
            parser.error("--instrument needs --out")
        warnings.filterwarnings("ignore")
        runs = []
        for switches in variants(args.instrument)[: args.only]:
            runs.append(solve(args.instrument, switches))
            print(
                switches,
                runs[-1]["deltas_m"]["GDPM"],
                runs[-1]["runtime_s"],
                flush=True,
            )
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        part = {
            "model_commit": commit,
            "machine": f"{platform.system()} {platform.machine()}",
            "python": platform.python_version(),
            "inputs_sha256": input_fingerprint(),
            "runs": runs,
        }
        args.out.write_text(json.dumps(part, indent=1) + "\n")
        return 0
    if args.merge:
        OUT.write_text(json.dumps(merge(args.merge), indent=1) + "\n")
        return 0
    payload = json.loads(OUT.read_text())
    if args.render:
        PAGE.write_text(rendered(PAGE.read_text(), payload))
        return 0
    found = problems(payload, PAGE.read_text())
    for problem in found:
        print(f"stale: {problem}", file=sys.stderr)
    if not found:
        print("results/evaluation_variants.json and its page are up to date")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
