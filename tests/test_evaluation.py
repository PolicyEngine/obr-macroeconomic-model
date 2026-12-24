"""``results/evaluation.json``, the rows this repo supplies to the evaluation
page of the PolicyEngine Macro site.

Hermetic: reads committed files only. The ids and roles below are copied from
``evaluation/registry.json`` in PolicyEngine/macro, which owns them; the site's
build fails on an id or role it does not know. The arithmetic is recomputed
here from the raw series, without calling the script's helpers.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from obr_macro.data import input_fingerprint

ROOT = Path(__file__).resolve().parents[1]

ROLES = {
    "bank_rate_100bp_gdp_peak": "held_out",
    "bank_rate_100bp_inflation_peak": "held_out",
    "gov_consumption_multiplier_y1": "held_out",
    "gov_consumption_multiplier_vs_ramey": "held_out",
    "income_tax_multiplier_y1": "held_out",
    "basic_rate_1p_costing": "by_construction",
    "anchored_baseline_gap_gdp": "by_construction",
    "free_running_gap_gdp": "regression_pin",
    "free_running_gap_consumption": "regression_pin",
}
# The registry's benchmark numbers: (value, low, high). The site's build fails
# on a number that differs from the registry.
BENCHMARKS = {
    "bank_rate_100bp_gdp_peak": (None, -0.35, -0.2),
    "bank_rate_100bp_inflation_peak": (None, -0.4, -0.2),
    "gov_consumption_multiplier_y1": (0.45, None, None),
    "gov_consumption_multiplier_vs_ramey": (None, 0.6, 1.0),
    "income_tax_multiplier_y1": (0.3, None, None),
}
# The costing is an input, and the calibration gaps are measured against the
# EFO itself, so the registry gives these no benchmark.
NO_BENCHMARK = {
    "basic_rate_1p_costing",
    "anchored_baseline_gap_gdp",
    "free_running_gap_gdp",
    "free_running_gap_consumption",
}


def _script():
    spec = importlib.util.spec_from_file_location(
        "_build_evaluation", ROOT / "scripts" / "build_evaluation.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _results(name):
    return json.loads((ROOT / "results" / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def evaluation():
    return _results("evaluation")


@pytest.fixture(scope="module")
def checks(evaluation):
    return {c["id"]: c for c in evaluation["checks"]}


@pytest.fixture(scope="module")
def shocks():
    return _results("demo_shocks")["shocks"]


def test_the_committed_file_is_what_the_script_writes():
    script = _script()
    assert script.OUT.read_text() == script.serialise(script.build()), (
        "run `uv run python scripts/build_evaluation.py` and commit the result"
    )
    assert script.main(["--check"]) == 0


def test_check_mode_fails_on_a_stale_file(tmp_path, monkeypatch):
    script = _script()
    stale = tmp_path / "evaluation.json"
    monkeypatch.setattr(script, "OUT", stale)
    assert script.main(["--check"]) == 1  # missing
    stale.write_text(script.serialise(script.build()).replace("held_out", "x", 1))
    assert script.main(["--check"]) == 1  # edited by hand


def test_every_registered_check_is_present_once_with_its_role(evaluation):
    assert evaluation["schema"] == 1
    assert evaluation["model_id"] == "obr-macro"
    got = [(c["id"], c["role"]) for c in evaluation["checks"]]
    assert sorted(got) == sorted(ROLES.items())


def test_benchmarks_are_sourced(checks):
    for id_ in ROLES:
        bench = checks[id_]["benchmark"]
        if id_ in NO_BENCHMARK:
            assert bench["kind"] == "none"
            assert (bench["value"], bench["low"], bench["high"]) == (None,) * 3
            continue
        numbers = (bench["value"], bench["low"], bench["high"])
        assert numbers == BENCHMARKS[id_], id_
        assert bench["kind"] == ("range" if numbers[0] is None else "point")
        for field in ("source", "locator", "url", "quote", "opened"):
            assert bench[field], f"{id_}: benchmark has no {field}"
        assert bench["url"].startswith("https://")
        assert len(bench["quote"].split()) <= 15


def test_evidence_files_and_tests_exist(checks):
    for id_, check in checks.items():
        assert (ROOT / check["evidence"]["path"]).is_file(), id_
        path, _, name = check["evidence"]["test"].partition("::")
        assert f"def {name}" in (ROOT / path).read_text(), id_
        assert check["note"], id_


def test_bank_rate_rows(checks, shocks):
    run = shocks["bank_rate"]
    # The Bank's experiment: +1pp for one year.
    assert (run["var"], run["shock"], run["shocked_quarters"]) == ("R", 1.0, 4)
    assert run["kwargs"] == {}
    delta = run["pair"]["deltas_m"]["GDPM"]
    level = run["pair"]["baseline_levels"]["GDPM"]
    trough = min(range(12), key=lambda q: delta[q] / level[q])
    assert trough == 3, "the note says the peak is in quarter 4"
    value = checks["bank_rate_100bp_gdp_peak"]["value"]
    assert value == pytest.approx(100 * delta[trough] / level[trough], abs=5e-5)
    # Independent of the pair: run_reform's own percentage, stored to 3 places.
    assert value == pytest.approx(min(run["run_reform"]["pct_gdp"]), abs=1e-3)
    assert set(run["pair"]["deltas_m"]["CPI"]) == {0.0}
    assert checks["bank_rate_100bp_inflation_peak"]["value"] == 0.0


def test_inflation_row_refuses_a_cpi_response_it_cannot_convert():
    shock = {"pair": {"deltas_m": {"CPI": [0.0, -0.1]}}}
    with pytest.raises(ValueError, match="baseline CPI level"):
        _script().bank_rate_inflation_peak(shock)


def test_multiplier_rows(checks, shocks):
    cgg = shocks["cgg"]
    assert (cgg["var"], cgg["kwargs"]) == ("CGG", {})
    gdp = cgg["pair"]["deltas_m"]["GDPM"]
    assert checks["gov_consumption_multiplier_y1"]["value"] == pytest.approx(
        sum(gdp[:4]) / (4 * 1250), abs=5e-5
    )
    assert checks["gov_consumption_multiplier_vs_ramey"]["value"] == pytest.approx(
        sum(gdp) / (12 * 1250), abs=5e-5
    )

    tax = shocks["income_tax"]
    deltas = tax["pair"]["deltas_m"]
    assert deltas["PSCR"] == [1725.0] * 12  # the revenue is the shock
    value = checks["income_tax_multiplier_y1"]["value"]
    assert value == pytest.approx(-sum(deltas["GDPMPS"][:4]) / 6900, abs=5e-5)
    # The note's claim: with prices held, current-price GDP per pound is, in each
    # quarter, the real GDP change in per cent for a tax rise of 1% of GDP.
    levels = tax["pair"]["baseline_levels"]
    for q in range(4):
        real_pct = 100 * deltas["GDPM"][q] / levels["GDPM"][q]
        tax_pct = 100 * 1725 / levels["GDPMPS"][q]
        assert deltas["GDPMPS"][q] / 1725 == pytest.approx(real_pct / tax_pct, rel=1e-4)


def test_costing_and_calibration_rows(checks, shocks):
    costing = checks["basic_rate_1p_costing"]["value"]
    assert costing == pytest.approx(4 * shocks["household_costing"]["shock"] / 1000)
    hmrc = 6.9  # £bn, 2026-27; quoted in the note, not a benchmark
    note = checks["basic_rate_1p_costing"]["note"]
    assert f"HMRC gives £{hmrc}bn" in note
    assert f"{100 * (1 - costing / hmrc):.1f}% lower" in note

    anchored = _results("site_figures")["figures"]["anchored_horizon"]
    assert (
        checks["anchored_baseline_gap_gdp"]["value"]
        == anchored["gdp_mape_pct_2025Q1_2027Q4"]
    )

    scorecard = _results("calibration_scorecard")
    assert scorecard["inputs_sha256"] == input_fingerprint(), (
        "results/calibration_scorecard.json was solved from other input data: "
        "rerun `python -m obr_macro.calibration_score --out "
        "results/calibration_scorecard.json`"
    )
    assert scorecard["closure"] == "nominal GDP pinned (l.690)"
    rows = {r["variable"]: r for b in scorecard["blocks"] for r in b["rows"]}
    page = (ROOT / "docs" / "calibration_scorecard.md").read_text()
    for id_, code, label in (
        ("free_running_gap_gdp", "GDPM", "Real GDP"),
        ("free_running_gap_consumption", "CONS", "Consumption"),
    ):
        assert checks[id_]["value"] == pytest.approx(rows[code]["error"], abs=5e-5)
        assert f"| {label} | {rows[code]['error']:.2f}% |" in page
