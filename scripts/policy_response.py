"""Six-year multipliers with and without a policy response, against the OBR's.

Solves three sustained shocks with ``run_reform(..., policy_response=True)`` and
writes ``results/policy_response.json``. The tables in docs/policy_response.md
are generated from it.

    python scripts/policy_response.py            # solve (about 45 seconds each)
    python scripts/policy_response.py --render   # rewrite the page's tables only
    python scripts/policy_response.py --check    # no solve: exit 1 if stale
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from obr_macro.published_conventions import OBR_TABLE_2023  # noqa: E402
from obr_macro import small_model  # noqa: E402

RESULT = ROOT / "results" / "policy_response.json"
PAGE = ROOT / "docs" / "policy_response.md"
START, END, QUARTERS = "2025Q1", "2030Q4", 24
# key -> (variable, £m a quarter, the OBR's row, label, unit of the multiplier)
SHOCKS = {
    "spending": ("CGG", 1250.0, "Public services", "Government consumption", "real"),
    "welfare": ("CGSB", 1000.0, "Welfare", "Social benefits", "cash"),
    "income_tax": ("TYEM", 1725.0, "Tax", "Income tax", "cash"),
}
# Constant of the OBR's output equation, the value tried, and its label.
SENSITIVITY = (
    ("IS_REAL_RATE", -0.05, "Effect of the real rate halved (−0.05)"),
    ("IS_REAL_RATE", -0.15, "Effect of the real rate raised by half (−0.15)"),
    ("IS_LAG", 0.6, "Weight on last quarter's output 0.6"),
    ("IS_LAG", 0.8, "Weight on last quarter's output 0.8"),
)


def solve(key: str) -> dict:
    """One shock's GDP path, and the baseline needed to turn it into pounds."""
    from obr_macro import run_reform
    from obr_macro.reform_analysis import _build_reform_template

    var, shock, *_ = SHOCKS[key]
    out = run_reform(
        key, var, shock, start=START, end=END, periods=QUARTERS, policy_response=True
    )
    model = _build_reform_template(var, START, END, False, True)
    first = model.period_idx(START)
    deflator = model.data["PGDP"].iloc[first : first + QUARTERS]
    return {
        "periods": [str(p) for p in out["period"]],
        "pct_gdp": [round(float(x), 6) for x in out["pct_gdp"]],
        "delta_gdp_m": [round(float(x), 3) for x in out["delta_gdp_m"]],
        "pgdp": [round(float(x), 4) for x in deflator],
        "columns": {
            c: [round(float(x), 6) for x in out[c]]
            for c in out.columns
            if c.startswith("policy_response_")
        },
    }


def multipliers(key: str, run: dict) -> dict:
    """GDP per pound by year, positive when it has the expected sign."""
    _, shock, row, _, unit = SHOCKS[key]
    sign = -1.0 if row == "Tax" else 1.0
    without, with_ = [], []
    for i in range(QUARTERS):
        price = run["pgdp"][i] / 100 if unit == "cash" else 1.0
        base = 100 * run["delta_gdp_m"][i] / run["pct_gdp"][i]
        pounds = sign * price / shock
        without.append(run["delta_gdp_m"][i] * pounds)
        response = run["columns"]["policy_response_gdp_pct"][i]
        with_.append(response * base / 100 * pounds)

    def years(x):
        return [round(sum(x[i : i + 4]) / 4, 3) for i in range(0, QUARTERS, 4)]

    return {
        "without": years(without),
        "with": years(with_),
        "obr": list(OBR_TABLE_2023[row]),
        "without_12q": round(sum(without[:12]) / 12, 3),
        "with_12q": round(sum(with_[:12]) / 12, 3),
    }


def sensitivity(run: dict) -> list[dict]:
    """The spending multiplier by year with one coefficient changed at a time."""
    rows = []
    for name, value, label in SENSITIVITY:
        published = getattr(small_model, name)
        setattr(small_model, name, value)
        try:
            gdp = small_model.policy_response(run["pct_gdp"])["output_gap"]
        finally:
            setattr(small_model, name, published)
        columns = {**run["columns"], "policy_response_gdp_pct": gdp}
        years = multipliers("spending", {**run, "columns": columns})["with"]
        rows.append({"constant": name, "value": value, "label": label, "with": years})
    return rows


def build(runs: dict) -> dict:
    return {
        "schema": 1,
        "generator": "scripts/policy_response.py",
        "note": (
            "GDP per pound of a sustained shock from 2025Q1, by year. 'without' "
            "holds Bank Rate and prices at baseline; 'with' lets them respond by "
            "the equations of the OBR's small economic model; 'obr' is the OBR's "
            "November 2023 table. Nothing was fitted to that table."
        ),
        "runs": runs,
        "multipliers": {key: multipliers(key, runs[key]) for key in SHOCKS},
        "sensitivity": sensitivity(runs["spending"]),
    }


def tables(payload: dict) -> dict:
    def cells(values):
        return " | ".join(f"{v:.2f}".replace("-", "−") for v in values)

    lines = [
        "| Shock | Run | Year 0 | 1 | 2 | 3 | 4 | 5 |",
        "|---|---|--:|--:|--:|--:|--:|--:|",
    ]
    for key, (*_, label, _unit) in SHOCKS.items():
        m = payload["multipliers"][key]
        lines.append(f"| {label} | Bank Rate unchanged | {cells(m['without'])} |")
        lines.append(f"| | **With the policy response** | {cells(m['with'])} |")
        lines.append(f"| | OBR, November 2023 | {cells(m['obr'])} |")
    published = payload["multipliers"]["spending"]["with"]
    tried = [
        "| Spending, with the policy response | Year 0 | 1 | 2 | 3 | 4 | 5 |",
        "|---|--:|--:|--:|--:|--:|--:|",
        f"| **The OBR's values** (−0.1 and 0.7) | {cells(published)} |",
    ]
    for row in payload["sensitivity"]:
        tried.append(f"| {row['label']} | {cells(row['with'])} |")
    return {"multipliers": "\n".join(lines), "sensitivity": "\n".join(tried)}


def render(page: str, payload: dict) -> str:
    for name, table in tables(payload).items():
        start, end = f"<!-- table:{name} -->", f"<!-- /table:{name} -->"
        if page.count(start) != 1 or page.count(end) != 1:
            raise SystemExit(f"{PAGE.name}: markers for table {name!r} missing")
        head, rest = page.split(start)
        page = f"{head}{start}\n{table}\n{end}{rest.split(end)[1]}"
    return page


def problems(payload: dict, page: str) -> list[str]:
    """What is out of date, without solving the large model again."""
    found = []
    for key, run in payload["runs"].items():
        again = small_model.policy_response(run["pct_gdp"])
        for column, name in (
            ("policy_response_gdp_pct", "output_gap"),
            ("policy_response_inflation_pp", "inflation"),
            ("policy_response_bank_rate_pp", "bank_rate"),
        ):
            pairs = zip(run["columns"][column], again[name], strict=True)
            if max(abs(a - b) for a, b in pairs) > 5e-6:
                found.append(f"{key}: {column} does not follow from the stored path")
    if build(payload["runs"]) != payload:
        found.append("the multipliers do not follow from the stored runs")
    if render(page, payload) != page:
        found.append("the tables in the page are out of date")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    if args.check:
        found = problems(json.loads(RESULT.read_text()), PAGE.read_text())
        for line in found:
            print(line)
        print("stale" if found else "results/policy_response.json and its page agree")
        return bool(found)
    if args.render:
        payload = json.loads(RESULT.read_text())
    else:
        with ProcessPoolExecutor(max_workers=len(SHOCKS)) as pool:
            payload = build(dict(zip(SHOCKS, pool.map(solve, SHOCKS), strict=True)))
        RESULT.write_text(json.dumps(payload, indent=1) + "\n")
    if PAGE.exists():
        PAGE.write_text(render(PAGE.read_text(), payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
