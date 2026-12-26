"""Write ``results/evaluation.json``: this model's rows of the evaluation page.

The PolicyEngine Macro site fixes, for every check, its id, role and pass rule
(``evaluation/registry.json`` in PolicyEngine/macro). This script supplies the
values and the benchmarks. It works out no verdicts: the site does that.

    uv run python scripts/build_evaluation.py           # write the file
    uv run python scripts/build_evaluation.py --check   # fail if it is stale

It runs no solve. Every value is computed from a file already in ``results/``:

* ``demo_shocks.json`` -- the shock responses and the size of the costing;
* ``site_figures.json`` -- the anchored baseline against the EFO;
* ``calibration_scorecard.json`` -- the free-running emulator against the EFO.

Benchmarks were opened on the date in ``opened``. A response is negative when
the shock lowers the variable, so the Bank of England's falls are entered as
negative ranges.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = RESULTS / "evaluation.json"
OPENED = "2026-12-24"

DEMO = "results/demo_shocks.json"
SITE = "results/site_figures.json"
SCORECARD = "results/calibration_scorecard.json"

BOE = dict(
    source=(
        "Bank of England, The transmission mechanism of monetary policy, "
        "Quarterly Bulletin, May 1999"
    ),
    url=(
        "https://www.bankofengland.co.uk/-/media/boe/files/quarterly-bulletin/"
        "1999/the-transmission-mechanism-of-monetary-policy.pdf"
    ),
)
RAMEY = dict(
    source=(
        "Ramey, V. A. (2019), Ten Years after the Financial Crisis: What Have "
        "We Learned from the Renaissance in Fiscal Research?, Journal of "
        "Economic Perspectives 33(2), 89-114"
    ),
    locator="Abstract, p. 89",
    url="https://www.aeaweb.org/articles?id=10.1257/jep.33.2.89",
)
# The multipliers the OBR says it currently uses. Until 24 December 2026 both
# OBR rows cited July 2015: 0.6 for spending, 0.3 for income tax
# (docs/decisions.md).
OBR_2023 = dict(
    source=(
        "Office for Budget Responsibility, Dynamic scoring of policy measures in "
        "OBR forecasts, 9 November 2023"
    ),
    url=(
        "https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/"
    ),
)
# Quoted in the costing row's note only: the registry gives that row no benchmark.
HMRC_BN = 6.9
HMRC = (
    "HM Revenue & Customs, Direct effects of illustrative tax changes, June 2025, "
    "section 5, Income Tax rates, basic rate row, 2026 to 2027 column, "
    "https://www.gov.uk/government/statistics/"
    "direct-effects-of-illustrative-tax-changes/"
    "direct-effects-of-illustrative-tax-changes-bulletin-january-2025"
)


def _load(name):
    return json.loads((RESULTS / name).read_text())


def _r(x, places=4):
    # "+ 0.0" turns a rounded -0.0 into 0.0
    return round(float(x), places) + 0.0


def _benchmark(kind, quote, value=None, low=None, high=None, **source):
    return {
        "kind": kind,
        "value": value,
        "low": low,
        "high": high,
        "source": source["source"],
        "locator": source["locator"],
        "url": source["url"],
        "quote": quote,
        "opened": OPENED,
        "approx": False,
    }


NO_BENCHMARK = {
    "kind": "none",
    "value": None,
    "low": None,
    "high": None,
    "source": None,
    "locator": None,
    "url": None,
    "quote": None,
    "opened": None,
    "approx": False,
}


def peak(series):
    """The entry largest in absolute size, with its sign."""
    return max(series, key=abs)


def bank_rate_gdp_peak(shock):
    """Peak change in real GDP, % of baseline: the small model's, if it ran."""
    small = shock.get("run_reform", {}).get("small_model_gdp_pct")
    if small:
        return peak(small)
    return large_model_gdp_peak(shock)


def large_model_gdp_peak(shock):
    """Peak change in the large model's real GDP, % of baseline."""
    pair = shock["pair"]
    pct = [
        100 * d / b
        for d, b in zip(pair["deltas_m"]["GDPM"], pair["baseline_levels"]["GDPM"])
    ]
    return peak(pct)


def bank_rate_inflation_peak(shock):
    """Peak change in the annual CPI inflation rate, percentage points.

    The file stores the change in the CPI index but not its baseline level.
    An index that does not move in any quarter means no change in inflation;
    anything else needs the level, so it stops here instead of guessing.
    The small model gives inflation directly and is used if it ran.
    """
    small = shock.get("run_reform", {}).get("small_model_inflation_pp")
    if small:
        return peak(small)
    cpi = shock["pair"]["deltas_m"]["CPI"]
    if any(cpi):
        raise ValueError(
            "CPI now responds to Bank Rate: store the baseline CPI level in "
            "results/demo_shocks.json and compute the change in annual inflation"
        )
    return 0.0


def held(shock):
    """The same shock with imports held."""
    return {**shock, "pair": shock["pair_imports_held"]}


def spending_multiplier(shock, quarters):
    """Cumulative real GDP per real pound of government consumption."""
    if shock["shocked_quarters"] < quarters:
        raise ValueError("the shock stops before the multiplier window ends")
    return sum(shock["pair"]["deltas_m"]["GDPM"][:quarters]) / (
        shock["shock"] * quarters
    )


def tax_multiplier(shock, quarters):
    """Current-price GDP lost per pound of revenue raised, as a positive number."""
    deltas = shock["pair"]["deltas_m"]
    return -sum(deltas["GDPMPS"][:quarters]) / sum(deltas["PSCR"][:quarters])


def _scorecard_error(scorecard, code):
    row = next(
        r for b in scorecard["blocks"] for r in b["rows"] if r["variable"] == code
    )
    if row["status"] != "computed" or row["metric"] != "lvl":
        raise ValueError(f"{code} is not a computed level in the scorecard")
    return row["error"]


def _check(id_, role, value, unit, benchmark, path, test, note):
    return {
        "id": id_,
        "role": role,
        "value": _r(value),
        "unit": unit,
        "interval": None,
        "benchmark": benchmark,
        "evidence": {"path": path, "test": test},
        "note": note,
    }


def build():
    shocks = _load("demo_shocks.json")["shocks"]
    anchored = _load("site_figures.json")["figures"]["anchored_horizon"]
    scorecard = _load("calibration_scorecard.json")
    rate, cgg = shocks["bank_rate"], shocks["cgg"]
    costing_bn = shocks["household_costing"]["shock"] * 4 / 1000
    costing_gap = 100 * (1 - costing_bn / HMRC_BN)
    demo_test = "tests/test_demo_shocks_fresh.py::test_run_reform_reproduces_the_committed_shock"
    gate = "tests/test_model_invariants.py::"

    checks = [
        _check(
            "bank_rate_100bp_gdp_peak",
            "held_out",
            bank_rate_gdp_peak(rate),
            "% of baseline real GDP",
            _benchmark(
                "range",
                "maximum fall of between 0.2% and 0.35% of GDP after around five quarters",
                low=-0.35,
                high=-0.2,
                locator="p. 170 and Chart 1",
                **BOE,
            ),
            DEMO,
            demo_test,
            "The answer of the OBR's separate small model (July 2026), which is "
            "what run_reform quotes for Bank Rate held for up to four quarters. "
            "Same shock as the Bank's: +1pp for one year; after that Bank Rate "
            "follows the small model's rule. It was rebuilt without the exchange "
            f"rate. The large model alone gives {large_model_gdp_peak(rate):.2f}%, "
            "through household interest and consumption only. The small model "
            "became the default on 26 December 2026, after both values were "
            "known; the row fails on both, now because the fall is too large.",
        ),
        _check(
            "bank_rate_100bp_inflation_peak",
            "held_out",
            bank_rate_inflation_peak(rate),
            "percentage points, annual CPI inflation",
            _benchmark(
                "range",
                "reduce inflation by around 0.2 percentage points to 0.4 percentage points",
                low=-0.4,
                high=-0.2,
                locator="p. 162; path in Chart 2, p. 170",
                **BOE,
            ),
            DEMO,
            demo_test,
            "Same run as the GDP row: the OBR's separate small model, over 12 "
            "quarters, so it covers the second and third years where the Bank "
            "finds the peak. The large model gives zero, because CPI is an input "
            "in its published listing; that is a missing channel, not an "
            "estimate. The small model became the default on 26 December 2026, "
            "after this value was known to be inside the range. The effect on "
            "GDP behind it is about three times the Bank's.",
        ),
        _check(
            "gov_consumption_multiplier_y1",
            "held_out",
            spending_multiplier(cgg, 4),
            "real GDP per real pound, first-year total",
            _benchmark(
                "point",
                "Public services 0.45 0.42 0.29 0.13 0.04",
                value=0.45,
                locator="Table 'OBR fiscal multipliers', Public services, year 0",
                **OBR_2023,
            ),
            DEMO,
            demo_test,
            "The benchmark is year 0 of the OBR's table. The shock starts in the "
            "first of these four quarters, so year 0 is our match for them. The "
            "article does not define year 0, though its text calls public "
            "investment's year-0 value a first-year multiplier. Year 1 is 0.42. "
            "The table does not say if the spending is real or cash; the shock "
            "here is real (+£1.25bn a quarter, chained volumes). Until 24 "
            "December 2026 the benchmark was the July 2015 figure, 0.6, and was "
            "changed after this value was known; the row fails on both. Spending "
            "enters the GDP identity directly, so a value near 1 is mostly "
            "accounting, not behaviour. Imports respond by default since 26 "
            "December 2026; with imports held the value is "
            f"{spending_multiplier(held(cgg), 4):.2f}. The opt-in "
            "published_conventions run imposes the OBR's 0.45 "
            "and is not used here.",
        ),
        _check(
            "gov_consumption_multiplier_vs_ramey",
            "held_out",
            spending_multiplier(cgg, 12),
            "real GDP per real pound, cumulative over 12 quarters",
            _benchmark(
                "range",
                "0.6 to 1 for spending multipliers",
                low=0.6,
                high=1.0,
                **RAMEY,
            ),
            DEMO,
            demo_test,
            "Cumulative over the full 12-quarter run, the nearest match to the "
            "average multipliers the paper surveys. It is inside the range because "
            "imports respond, the default since 26 December 2026, a change made "
            "after this value was known. With imports held it is "
            f"{spending_multiplier(held(cgg), 12):.2f}, outside. About two-thirds "
            "of the import response rests on an assumed elasticity of 1 for goods "
            "imports. Only the abstract was read. It prints this range "
            "for average spending multipliers, but the match on "
            "country, financing and monetary response was not checked. In this "
            "run Bank Rate and taxes do not respond, and the spending is "
            "borrowed.",
        ),
        _check(
            "income_tax_multiplier_y1",
            "held_out",
            tax_multiplier(shocks["income_tax"], 4),
            "current-price GDP lost per pound raised, first-year total",
            _benchmark(
                "point",
                "income tax changes have a multiplier of 0.3 in the year they are "
                "announced",
                value=0.3,
                locator="Text above the table 'OBR fiscal multipliers'",
                **OBR_2023,
            ),
            DEMO,
            "tests/test_tax_scenarios.py::"
            "test_income_tax_gdp_per_pound_raised_is_pinned",
            "1p on the basic rate (£1.725bn a quarter from 2025Q1). GDP and "
            "revenue are both in current prices and prices do not move, which "
            "equals the real GDP change in per cent for a tax rise of 1% of GDP, "
            "the OBR's basis. The 0.3 is the article's figure for income tax. "
            "Its table has a single row for all tax, 0.33 in year 0; against "
            "0.33 the gap would be wider, and the row fails on both. The source "
            "moved from the OBR's July 2015 outlook to this article on 24 "
            "December 2026, with the value unchanged. Imports respond by default "
            "since 26 December 2026, which moves this row further from the 0.3: "
            f"with imports held it is {tax_multiplier(held(shocks['income_tax']), 4):.2f}. "
            "The profile also differs: "
            "the OBR's fades to zero over five years, and this one keeps "
            "rising through quarter 12.",
        ),
        _check(
            "basic_rate_1p_costing",
            "by_construction",
            costing_bn,
            "£bn a year, 2026-27",
            NO_BENCHMARK,
            DEMO,
            gate + "test_basic_rate_costing_is_within_15pct_of_hmrc_reckoner",
            "Not an output of this model. The figure is the PolicyEngine UK "
            "microsimulation's static costing, which the emulator takes as given "
            "as the size of a household-income shock. For comparison, HMRC gives "
            f"£{HMRC_BN}bn for the same year ({HMRC}); this costing is "
            f"{costing_gap:.1f}% lower. "
            "HMRC's figure includes behavioural responses and this one does not. "
            "Only 2026-27 is matched. In 2028-29 HMRC gives £8.2bn and the "
            "costing, interpolated between its 2026 and 2030 values, is about "
            "£6.9bn, so the gap is wider.",
        ),
        _check(
            "anchored_baseline_gap_gdp",
            "by_construction",
            anchored["gdp_mape_pct_2025Q1_2027Q4"],
            "% mean absolute gap, 2025Q1 to 2027Q4",
            NO_BENCHMARK,
            SITE,
            gate + "test_anchored_reproduces_efo_published_aggregates",
            "Against the October 2026 EFO. Add-factors hold the baseline on the "
            "EFO path, so a small gap says nothing about accuracy.",
        ),
        _check(
            "free_running_gap_gdp",
            "regression_pin",
            _scorecard_error(scorecard, "GDPM"),
            "% mean absolute gap, 2025Q1 to 2027Q4",
            NO_BENCHMARK,
            SCORECARD,
            gate + "test_raw_calibration_scorecard_does_not_regress",
            "The emulator with add-factors off, against the October 2026 EFO. It "
            "measures this emulator's closure and its unpublished inputs. It is "
            "not an error in the OBR's forecast, and nothing here is compared "
            "with outturn.",
        ),
        _check(
            "free_running_gap_consumption",
            "regression_pin",
            _scorecard_error(scorecard, "CONS"),
            "% mean absolute gap, 2025Q1 to 2027Q4",
            NO_BENCHMARK,
            SCORECARD,
            gate + "test_raw_calibration_scorecard_does_not_regress",
            "As for GDP. Consumption is the demand component the emulator solves "
            "itself; exports, imports and total investment are held at the EFO's "
            "values, so they show no gap.",
        ),
    ]
    return {
        "schema": 1,
        "model_id": "obr-macro",
        "generator": "scripts/build_evaluation.py",
        "data_vintage": (
            "OBR Economic and fiscal outlook, October 2026; "
            "OBR model listing, October 2025"
        ),
        "checks": checks,
    }


def serialise(payload):
    return json.dumps(payload, indent=1, ensure_ascii=False) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if the committed file is not what this script writes",
    )
    args = parser.parse_args(argv)
    text = serialise(build())
    if args.check:
        if not OUT.is_file() or OUT.read_text() != text:
            print(
                "results/evaluation.json is stale: run "
                "`uv run python scripts/build_evaluation.py` and commit it",
                file=sys.stderr,
            )
            return 1
        print("results/evaluation.json is up to date")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
