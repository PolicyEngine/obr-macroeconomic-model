"""Contract tests for the public API consumed by downstream callers.

``run_reform`` is this repo's half of the microsimulation bridge: an externally
costed reform (e.g. a PolicyEngine static-costing revenue path, one value per
quarter) goes in as ``shock``, and the returned DataFrame is what the consumer
(PolicyEngine Macro's ScoreResult) reads to build a score. That consumer lives
in another repository, so nothing in *this* repo's CI previously failed if the
column names, their arithmetic relationships, the period labelling or the
keyword-argument names changed. Renaming ``delta_gdp_bn`` or emitting
``period`` as a Period object rather than "2025Q1" would break the bridge
silently and be caught only downstream, after release.

These tests pin that surface. They are hermetic: the expensive solver build is
monkeypatched out with a fake template (the same device as
tests/test_apply_shock.py), so they run in milliseconds on every PR — which is
the point, since the slow suites only run post-merge.

They deliberately assert the *contract*, not the economics: the numeric
invariants here are exact identities between reported columns, not tolerances.
"""

import inspect

import numpy as np
import pandas as pd
import pytest

import obr_macro
from obr_macro.full_solver import FullOBRSolver

# The exact schema downstream consumers read. Order is part of the contract:
# the frame is serialised to records/CSV for the MCP server.
EXPECTED_COLUMNS = [
    "period",
    "reform",
    "delta_gdp_m",
    "delta_gdp_bn",
    "pct_gdp",
    "delta_cons_m",
    "delta_if_m",
    # Appended 25 Dec 2026: public borrowing and what it is worth
    # (obr_macro/borrowing.py). The seven above are unchanged.
    "delta_psnb_m",
    "delta_psce_m",
    "delta_pscr_m",
    "delta_dep_m",
    "delta_psni_m",
    "delta_current_deficit_m",
    "delta_ggnb_m",
    "delta_cgnb_m",
    "delta_lanb_m",
    "borrowing_label",
    "borrowing_reason",
    "borrowing_split_label",
    "borrowing_split_reason",
    # Appended 28 Dec 2026, last: the OBR's published effect, for levers its
    # table covers (obr_macro/published_conventions.py).
    "obr_published_multiplier",
    "obr_published_gdp_m",
    "obr_published_pct_gdp",
]
TEXT_COLUMNS = [c for c in EXPECTED_COLUMNS if c.endswith(("_label", "_reason"))]
# The double has no local authority identity, so the split is withheld (NaN).
SPLIT_COLUMNS = ["delta_ggnb_m", "delta_cgnb_m", "delta_lanb_m"]
NUMERIC_COLUMNS = [c for c in EXPECTED_COLUMNS[2:] if c not in TEXT_COLUMNS]
SOLVED_COLUMNS = [c for c in NUMERIC_COLUMNS if c not in SPLIT_COLUMNS]

# Keyword names callers pass by name. Renaming any of these is a breaking change.
EXPECTED_RUN_REFORM_KWARGS = [
    "name",
    "var",
    "shock",
    "start",
    "end",
    "periods",
    "investment_closure",
    "published_conventions",
    # Added Nov 2026 (#42), last and defaulting to False, so existing callers
    # are unaffected.
    "nominal_gdp_pin",
    # Added Nov 2026 (#50), last and defaulting to False.
    "monetary_conditioning",
    # Added Nov 2026 (#60), last and defaulting to False.
    "price_passthrough",
    # Added 18 Nov 2026, last. Default None = on for a CGG shock under the
    # nominal-GDP pin: unlike the three overlays above this one changes what a
    # default CGG run does to the nominal side (borrowing moves, the IBUSX
    # deflator artefact goes); delta_gdp_m moves by under 1%.
    "nominal_consistent",
    # Added 21 Nov 2026, last and defaulting to False: the import and
    # employment overlays (obr_macro/demand_overlays.py).
    "import_response",
    "employment_response",
    # Added 21 Nov 2026, after the two above and defaulting to False: the
    # debt-interest overlay (obr_macro/debt_interest.py).
    "debt_interest",
    # Added 26 Dec 2026, last and defaulting to False: the cyclical effect on
    # borrowing (obr_macro/borrowing.py).
    "cyclical_borrowing",
    # Added 26 Dec 2026, last and defaulting to False: the OBR's small model
    # alongside a Bank Rate shock (obr_macro/small_model.py).
    "small_model",
    "policy_response",
    # Added 28 Dec 2026, last and defaulting to None: which row of the OBR's
    # table a household costing uses (obr_macro/published_conventions.py).
    "obr_row",
    # Added 29 Dec 2026, last and defaulting to False: the surveyed response to
    # an income loss (obr_macro/demand_overlays.py).
    "income_loss_response",
]


# --- Package surface --------------------------------------------------------


def test_public_exports_are_stable_and_importable():
    """Everything promised by __all__ must actually exist on the package."""
    expected = {
        "load_obr_data",
        "DATA_DIR",
        "parse_model_file",
        "ParsedEquation",
        "FullOBRSolver",
        "run_reform",
        "run_five_reforms",
    }
    assert set(obr_macro.__all__) >= expected, "public export removed from __all__"
    for name in obr_macro.__all__:
        assert hasattr(obr_macro, name), f"__all__ promises {name}, not importable"


def test_run_reform_keyword_names_are_stable():
    sig = inspect.signature(obr_macro.run_reform)
    assert list(sig.parameters) == EXPECTED_RUN_REFORM_KWARGS


def test_run_reform_defaults_are_stable():
    """Callers rely on the default horizon; a silent change moves every score."""
    sig = inspect.signature(obr_macro.run_reform)
    assert sig.parameters["start"].default == "2025Q1"
    assert sig.parameters["end"].default == "2027Q4"
    assert sig.parameters["periods"].default == 12
    assert sig.parameters["investment_closure"].default is False
    # The honest default is the raw model; the OBR-conventions override is
    # strictly opt-in.
    assert sig.parameters["published_conventions"].default is False
    # Since #42 the nominal-GDP pin is the default wherever it applies: None
    # resolves to True under the demand closure and False under the
    # investment closure (reform_analysis.resolve_nominal_gdp_pin).
    assert sig.parameters["nominal_gdp_pin"].default is None
    # #50: the Bank Rate conditioning overlay is strictly opt-in.
    assert sig.parameters["monetary_conditioning"].default is False
    # #60: the indirect-tax price pass-through overlay is strictly opt-in.
    assert sig.parameters["price_passthrough"].default is False
    # The nominal-consistent CGG shock resolves from the closure (None).
    assert sig.parameters["nominal_consistent"].default is None
    # 26 Dec 2026: None resolves to on wherever imports can respond
    # (reform_analysis.import_response_default), and to the OBR's small model
    # for Bank Rate held up to four quarters (resolve_small_model).
    assert sig.parameters["import_response"].default is None
    assert sig.parameters["small_model"].default is None
    # 21 Nov 2026: the employment overlay is strictly opt-in.
    assert sig.parameters["employment_response"].default is False
    # The debt-interest overlay is strictly opt-in.
    assert sig.parameters["debt_interest"].default is False
    assert sig.parameters["cyclical_borrowing"].default is False
    assert sig.parameters["policy_response"].default is False
    # None: a household costing gets no published figure until told which it is.
    assert sig.parameters["obr_row"].default is None
    assert sig.parameters["income_loss_response"].default is False


# What obr_macro/borrowing.py reads.
BORROWING_SERIES = "PSNBNSA PSCR DEP PSNI PSCB GGNB CGNB LANB".split()


# --- Fake template: a solvable stand-in with a plausible shock response ------


class _BridgeTemplate:
    """Minimal run_reform template whose GDP responds linearly to the shock.

    ``clone()`` hands back a bare solver; ``solve()`` is a no-op, so whatever
    ``apply_shock`` wrote into the shocked clone's frame stays there. GDPM is
    seeded from the shocked variable so the delta columns carry real numbers
    and their arithmetic relationships can be checked.
    """

    VAR = "CGG"
    BASE = 1000.0

    def __init__(self, periods: int = 8):
        index = pd.period_range("2025Q1", periods=periods, freq="Q")
        proto = FullOBRSolver.__new__(FullOBRSolver)
        proto.verbose = False
        proto.equations = []
        proto._build_equation_index()
        proto.data = pd.DataFrame(
            {
                self.VAR: [self.BASE] * periods,
                "CONS": [self.BASE] * periods,
                **{c: [self.BASE] * periods for c in BORROWING_SERIES},
                "IF": [self.BASE] * periods,
                # The nominal legs a default CGG shock also moves
                # (reform_analysis.NOMINAL_SPENDING_LEGS).
                "CGGPS": [self.BASE * 1.1] * periods,
                "CGGPSPSF": [self.BASE * 1.1] * periods,
                "PSCE": [self.BASE * 3.0] * periods,
            },
            index=index,
        )
        proto.index = index
        self._proto = proto

    def clone(self):
        import copy

        c = copy.copy(self._proto)
        c.data = self._proto.data.copy()

        def _solve(start, end, _c=c):
            # GDPM tracks the (possibly shocked) spending variable, so a shock
            # of +X in a quarter shows up as delta_gdp_m == +X.
            _c.data["GDPM"] = _c.data[self.VAR] * 10.0

        c.solve = _solve
        return c


@pytest.fixture
def bridge(monkeypatch):
    from obr_macro import reform_analysis

    monkeypatch.setattr(
        reform_analysis, "_build_reform_template", lambda *a, **k: _BridgeTemplate()
    )
    # The stand-in has no import series, so the import response is off here;
    # tests/test_demand_overlays.py covers the default on the real model.
    monkeypatch.setattr(
        reform_analysis, "import_response_default", lambda var, **k: "test stand-in"
    )
    return reform_analysis


# --- Nominal-consistent spending label ---------------------------------------


def test_default_cgg_run_is_labelled_nominal_consistent(bridge):
    """A default CGG run says it moved the nominal legs, and names them; the
    real-only run says it did not. A caller reading only delta_gdp_m must be
    able to tell which experiment it got."""
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    assert df.attrs["nominal_consistent"] is True
    assert df.attrs["nominal_consistent_legs"] == ["CGGPS", "CGGPSPSF", "PSCE"]
    assert "borrowing" in df.attrs["nominal_consistent_note"]

    real = bridge.run_reform(
        "r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4, nominal_consistent=False
    )
    assert real.attrs["nominal_consistent"] is False
    assert "nominal_consistent_legs" not in real.attrs
    # The fake template's GDP reads CGG only, so the two runs agree on GDP.
    assert list(real["delta_gdp_m"]) == list(df["delta_gdp_m"])


# --- Output schema ----------------------------------------------------------


def test_output_columns_exact_and_ordered(bridge):
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    assert list(df.columns) == EXPECTED_COLUMNS


def test_output_row_count_matches_start_end_window(bridge):
    """One row per quarter in [start, end] inclusive — independent of how many
    quarters the shock itself runs for."""
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=2)
    assert len(df) == 4
    df8 = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2026Q4", periods=2)
    assert len(df8) == 8


def test_period_column_is_quarter_string_not_period_object(bridge):
    """``period`` must serialise as "2025Q1" strings — a pandas Period object
    survives in-process but breaks JSON serialisation at the MCP boundary."""
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    assert list(df["period"]) == ["2025Q1", "2025Q2", "2025Q3", "2025Q4"]
    assert df["period"].map(type).eq(str).all()


def test_numeric_columns_are_float_dtype(bridge):
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    for col in NUMERIC_COLUMNS:
        assert np.issubdtype(df[col].dtype, np.floating), f"{col} is not float"


def test_reform_name_is_echoed_verbatim(bridge):
    df = bridge.run_reform("VAT +1pp", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    assert list(df["reform"].unique()) == ["VAT +1pp"]


# --- Arithmetic relationships between reported columns ----------------------


def test_bn_column_is_exactly_millions_over_1000(bridge):
    """Downstream sums the £bn column; a unit drift here is a 1000x error."""
    df = bridge.run_reform("r", "CGG", 250.0, "2025Q1", "2025Q4", periods=4)
    assert np.allclose(df["delta_gdp_bn"], df["delta_gdp_m"] / 1000.0, rtol=0, atol=0)


def test_pct_gdp_is_consistent_with_delta_and_baseline(bridge):
    """pct_gdp must be the delta as a percentage of the *baseline* GDP level."""
    df = bridge.run_reform("r", "CGG", 250.0, "2025Q1", "2025Q4", periods=4)
    baseline_gdp = _BridgeTemplate.BASE * 10.0
    assert np.allclose(df["pct_gdp"], 100 * df["delta_gdp_m"] / baseline_gdp)


def test_zero_shock_gives_all_zero_deltas(bridge):
    """The bridge's null case: costing a reform at zero must score as zero."""
    df = bridge.run_reform("null", "CGG", 0.0, "2025Q1", "2025Q4", periods=4)
    for col in SOLVED_COLUMNS:
        assert df[col].abs().max() == 0.0, f"{col} nonzero under a zero shock"


def test_all_outputs_are_finite(bridge):
    df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    for col in SOLVED_COLUMNS:
        assert np.isfinite(df[col].to_numpy()).all(), f"{col} has NaN/inf"
    # Withheld figures are NaN, never zero, and the label beside them says so.
    assert df[SPLIT_COLUMNS].isna().all().all()
    assert set(df["borrowing_split_label"]) == {"not_assessed"}


# --- Costed-path semantics (the microsim hand-off) --------------------------


def test_costed_path_maps_quarter_by_quarter(bridge):
    """A per-quarter costing path is the microsim hand-off format: quarter i of
    the path must land in quarter i of the results, with no shifting."""
    path = [100.0, 200.0, 300.0, 400.0]
    df = bridge.run_reform("costed", "CGG", path, "2025Q1", "2025Q4")
    assert list(df["delta_gdp_m"]) == [1000.0, 2000.0, 3000.0, 4000.0]


def test_costed_path_shorter_than_window_pads_with_zero(bridge):
    """A 2-quarter costing over a 4-quarter window leaves the tail at zero —
    the shock stops, it does not persist or wrap."""
    df = bridge.run_reform("costed", "CGG", [100.0, 200.0], "2025Q1", "2025Q4")
    assert list(df["delta_gdp_m"]) == [1000.0, 2000.0, 0.0, 0.0]


def test_costed_path_length_overrides_periods(bridge):
    """``periods`` is documented as ignored for a sequence; pin it, because a
    caller that passes both must not get a silently truncated costing."""
    df = bridge.run_reform(
        "costed", "CGG", [100.0, 200.0, 300.0], "2025Q1", "2025Q4", periods=1
    )
    assert list(df["delta_gdp_m"]) == [1000.0, 2000.0, 3000.0, 0.0]


def test_negative_costed_path_is_signed_through(bridge):
    """A revenue-raising reform arrives as a negative path; the sign must
    survive to the output rather than being taken as a magnitude."""
    df = bridge.run_reform("raise", "CGG", [-100.0, -200.0], "2025Q1", "2025Q2")
    assert list(df["delta_gdp_m"]) == [-1000.0, -2000.0]


def test_costed_path_is_linear_in_scale(bridge):
    """Doubling the costing doubles the scored delta under the fake linear
    template — pins that run_reform does not rescale or clip the input path."""
    a = bridge.run_reform("a", "CGG", [100.0, 200.0], "2025Q1", "2025Q2")
    b = bridge.run_reform("b", "CGG", [200.0, 400.0], "2025Q1", "2025Q2")
    assert np.allclose(b["delta_gdp_m"].to_numpy(), 2 * a["delta_gdp_m"].to_numpy())


# --- Fail-fast contract -----------------------------------------------------


@pytest.mark.parametrize(
    "bad,exc",
    [
        ("1250", TypeError),  # a stringified costing
        (b"1250", TypeError),
        (True, TypeError),
        ({"2025Q1": 1.0}, TypeError),  # a quarter->value mapping
        ([1.0, None], TypeError),  # a gap in the costing path
        ([1.0, "2"], TypeError),
        ([], ValueError),  # an empty costing
    ],
)
def test_malformed_costings_raise_not_silently_coerced(bridge, bad, exc):
    """A malformed costing must raise, never be coerced into a plausible-looking
    score. Silent coercion is the failure mode that produces confident wrong
    numbers downstream."""
    with pytest.raises(exc):
        bridge.run_reform("bad", "CGG", bad, "2025Q1", "2025Q4")


def test_unknown_start_quarter_raises(bridge):
    with pytest.raises(KeyError):
        bridge.run_reform("bad", "CGG", [1.0], "1900Q1", "1900Q4")


def test_shock_longer_than_horizon_is_flagged_not_silently_truncated(bridge):
    """A shock path past ``end`` is applied but never solved or reported.

    Downstream (the MCP obr_shock tool) passes periods up to 40 against the
    default 12-quarter window and sums the reported rows as "the shocked
    quarters", so the truncation must be visible on the frame.
    """
    with pytest.warns(UserWarning, match="not solved or reported"):
        df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=6)
    assert len(df) == 4
    assert df.attrs["shock_quarters"] == 6
    assert df.attrs["shock_quarters_beyond_horizon"] == 2


def test_shock_inside_horizon_reports_no_overflow(bridge):
    import warnings as _w

    with _w.catch_warnings():
        _w.filterwarnings("error", message=".*not solved or reported.*")
        df = bridge.run_reform("r", "CGG", 100.0, "2025Q1", "2025Q4", periods=4)
    assert df.attrs["shock_quarters"] == 4
    assert df.attrs["shock_quarters_beyond_horizon"] == 0


def test_household_ratio_bases_are_attached_on_both_bases():
    """Issue #63: the household lever reports GDP per pound of revenue on the
    real and the current-price basis; quarters outside the shock get None."""
    import pandas as pd

    from obr_macro.reform_analysis import (
        HOUSEHOLD_RATIO_BASIS_NOTE,
        _attach_household_ratio_bases,
    )

    out = pd.DataFrame({"delta_gdp_m": [-100.0, -200.0, -50.0]})
    _attach_household_ratio_bases(
        out,
        revenue=[1000.0, 1000.0],
        delta_gdpmps=[-110.0, -230.0, -60.0],
        pgdp=[110.0, 115.0, 120.0],
    )
    assert out.attrs["gdp_per_revenue_real"] == [0.1, 0.2, None]
    assert out.attrs["gdp_per_revenue_current_price"] == [0.11, 0.23, None]
    assert out.attrs["gdp_deflator"] == [1.1, 1.15, 1.2]
    assert out.attrs["delta_gdpmps_m"] == [-110.0, -230.0, -60.0]
    assert "#63" in out.attrs["gdp_per_revenue_basis_note"]
    assert out.attrs["gdp_per_revenue_basis_note"] == HOUSEHOLD_RATIO_BASIS_NOTE
