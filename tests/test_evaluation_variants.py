"""``results/evaluation_variants.json`` and ``docs/evaluation_variants.md``.

A diagnosis of the five benchmarked evaluation rows. The fast tests solve
nothing: the page must match the file, the file must hold every option set
``run_reform`` accepts, and its defaults must be the scored values. The slow
test reruns one variant for each instrument.
"""

import copy
import importlib.util
import inspect
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location(
        "_evaluation_variants", ROOT / "scripts" / "evaluation_variants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def payload():
    return json.loads((ROOT / "results" / "evaluation_variants.json").read_text())


@pytest.fixture(scope="module")
def page():
    return (ROOT / "docs" / "evaluation_variants.md").read_text()


def _values(payload, row_id):
    row = next(r for r in payload["rows"] if r["id"] == row_id)
    return {tuple(v["switches"]): v["value"] for v in row["variants"]}


def test_the_committed_file_and_page_are_current(script, payload, page):
    assert script.problems(payload, page) == []
    assert script.main(["--check"]) == 0


def test_the_check_reports_what_is_stale(script, payload, page):
    def found(mutate, text=page):
        changed = copy.deepcopy(payload)
        mutate(changed)
        return " ".join(script.problems(changed, text))

    assert "input data" in found(lambda p: p.update(inputs_sha256="x"))
    assert "options changed" in found(lambda p: p["runs"].pop())
    assert "rows are not" in found(
        lambda p: p["rows"][0]["variants"][1].update(value=9)
    )
    assert "tables" in found(lambda p: None, page.replace("−0.1487", "−0.2"))


def test_every_option_of_run_reform_is_considered(script):
    from obr_macro import run_reform

    experiment = {"name", "var", "shock", "start", "end", "periods"}
    # They only append columns, so no scored figure changes. What the second
    # would do to the spending rows is in docs/policy_response.md.
    # obr_row only picks the row of the published columns of a household costing.
    appends_only = {"cyclical_borrowing", "policy_response", "obr_row"}
    assert set(inspect.signature(run_reform).parameters) - experiment == (
        set(script.SWITCHES) | appends_only
    )


def test_defaults_are_the_scored_values(payload):
    scored = json.loads((ROOT / "results" / "evaluation.json").read_text())["checks"]
    benchmarked = {c["id"]: c for c in scored if c["benchmark"]["kind"] != "none"}
    assert {r["id"] for r in payload["rows"]} == set(benchmarked)
    for row_id, check in benchmarked.items():
        assert _values(payload, row_id)[()] == check["value"]


def test_values_follow_from_the_stored_series(payload):
    """Recomputed here without the script's helpers."""
    runs = {(r["var"], tuple(r["switches"])): r for r in payload["runs"]}
    held = ("import_response",)
    spending = runs["CGG", held]["deltas_m"]["GDPM"]
    assert _values(payload, "gov_consumption_multiplier_y1")[held] == pytest.approx(
        sum(spending[:4]) / 5000, abs=5e-5
    )
    assert _values(payload, "gov_consumption_multiplier_vs_ramey")[
        held
    ] == pytest.approx(sum(spending) / 15000, abs=5e-5)
    tax = runs["TYEM", held]["deltas_m"]
    assert _values(payload, "income_tax_multiplier_y1")[held] == pytest.approx(
        -sum(tax["GDPMPS"][:4]) / 6900, abs=5e-5
    )
    rate = runs["R", ("small_model", "monetary_conditioning")]
    pct = 100 * np.divide(rate["deltas_m"]["GDPM"], rate["baseline_levels"]["GDPM"])
    assert _values(payload, "bank_rate_100bp_gdp_peak")[
        ("small_model", "monetary_conditioning")
    ] == pytest.approx(pct.min(), abs=5e-5)
    assert all(set(r["deltas_m"]["CPI"]) == {0.0} for r in payload["runs"])


def test_the_page_states_its_purpose_and_quotes_the_runs(payload, page):
    opening = page.split("## The answer")[0]
    assert "not chosen by fit" in opening
    assert "scores the default run only" in opening
    # Only runs with the nominal-GDP pin off fail to converge.
    for run in payload["runs"]:
        assert bool(run["nonconverged_quarters"]) == (
            "nominal_gdp_pin" in run["switches"]
        )
    tax = next(
        r["deltas_m"]
        for r in payload["runs"]
        if r["var"] == "TYEM" and r["switches"] == []
    )
    share = [100 * c / h for c, h in zip(tax["CONS"], tax["HHDI"])]
    assert f"{share[0]:.0f}% of the loss in quarter 1 and {share[3]:.0f}%" in page
    lost = [-g / 1725 for g in tax["GDPMPS"]]
    assert lost == sorted(lost) and lost[11] < 0.3
    assert f"still rising at quarter 12, to {lost[11]:.2f}" in page
    peaks = _values(payload, "bank_rate_100bp_gdp_peak")
    ratio = (
        peaks["small_model", "monetary_conditioning"]
        / peaks["small_model", "import_response"]
    )
    assert f"{ratio:.1f} times larger" in page


def test_the_page_splits_the_import_effect_as_the_overlay_runs_do(page):
    shock = json.loads((ROOT / "results" / "demand_overlays.json").read_text())[
        "shocks"
    ]["cgg_1pct_gdp"]

    def year_one(run):
        return sum(shock[run]["gdp_per_pound"][:4]) / 4

    default = year_one("default")
    listing = default - year_one("import_response_goods_elasticity_0")
    full = default - year_one("import_response")
    gap = default - 0.45
    share = f"{100 * listing / gap:.0f}%"
    assert f"Of the gap, {share} closes on the listing's own equations" in page
    assert 0.17 < full / gap < 0.22  # "about a fifth"


@pytest.mark.slow
@pytest.mark.parametrize(
    "var, switches",
    [
        ("R", ()),
        ("R", ("small_model", "monetary_conditioning")),
        ("CGG", ("import_response", "employment_response")),
        ("TYEM", ("import_response",)),
    ],
)
def test_a_variant_still_reproduces(script, payload, var, switches):
    stored = next(
        r
        for r in payload["runs"]
        if r["var"] == var and tuple(r["switches"]) == switches
    )
    fresh = script.solve(var, switches)
    for code, path in stored["deltas_m"].items():
        np.testing.assert_allclose(
            fresh["deltas_m"][code], path, atol=0.01, rtol=1e-5, err_msg=code
        )
    for row_id, instrument in script.ROW_INSTRUMENT.items():
        if instrument == var:
            assert script.row_value(row_id, fresh) == pytest.approx(
                script.row_value(row_id, stored), abs=1e-4
            )
