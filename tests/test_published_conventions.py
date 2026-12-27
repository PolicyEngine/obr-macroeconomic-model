"""Tests for the OBR published-multiplier conventions mode.

Two layers, matching what each can prove:

- Fast tests pin the conventions TABLE and profile arithmetic against the
  OBR's published values (the November 2023 article's table, and July 2015
  EFO Box 3.2 for the dated option). They prove the
  encoded judgement is the OBR's, and nothing about the model.
- Slow tests (--runslow) prove run_reform imposes exactly that judgement on
  the two channels that cannot produce it (CGG identity, CGIPS dead), leaves
  the live household channel alone, and labels everything. They prove the
  imposition machinery works — the resulting GDP paths are the OBR's
  convention re-applied, NOT evidence about model dynamics, and the labels
  assert as much.
"""

import inspect
import warnings

import numpy as np
import pytest

from obr_macro.published_conventions import (
    INSTRUMENT_CONVENTIONS,
    MULTIPLIERS_JULY_2015,
    OBR_TABLE_2023,
    PUBLISHED_MULTIPLIERS,
    TABLES,
    TAPER_QUARTERS,
    convention_table,
    multiplier_at,
    multiplier_profile,
    target_gdp_delta,
)


# --- The table: the OBR's published values, verbatim ------------------------


def test_table_matches_obr_published_values():
    """The OBR's November 2023 table, read from the article on 24 December 2026.
    Any drift here is a misquote of the OBR, not a modelling change."""
    assert OBR_TABLE_2023 == {
        "Public investment": (1.00, 0.83, 0.43, 0.23, 0.07, 0),
        "Public services": (0.45, 0.42, 0.29, 0.13, 0.04, 0),
        "Welfare": (0.60, 0.57, 0.43, 0.23, 0.07, 0),
        "Tax": (0.33, 0.30, 0.23, 0.14, 0.05, 0),
    }


def test_each_channel_uses_its_row_of_the_2023_table():
    """Which row each channel uses. Public services for current spending, and
    one Tax row for VAT, income tax and NICs, are this repo's judgement."""
    rows = {
        "current_spending": "Public services",
        "capital_spending": "Public investment",
        "welfare": "Welfare",
        "vat": "Tax",
        "income_tax_and_nics": "Tax",
    }
    assert set(PUBLISHED_MULTIPLIERS) == set(rows)
    for channel, row in rows.items():
        entry = PUBLISHED_MULTIPLIERS[channel]
        assert entry.by_year == OBR_TABLE_2023[row]
        assert entry.impact == OBR_TABLE_2023[row][0]


def test_july_2015_table_is_kept_as_a_dated_option():
    """EFO July 2015, Box 3.2: impact values only, no yearly path."""
    assert {k: m.impact for k, m in MULTIPLIERS_JULY_2015.items()} == {
        "current_spending": 0.6,
        "capital_spending": 1.0,
        "welfare": 0.6,
        "vat": 0.35,
        "income_tax_and_nics": 0.3,
    }
    assert all(m.by_year is None for m in MULTIPLIERS_JULY_2015.values())


def test_the_option_picks_a_table_or_is_refused():
    from obr_macro.reform_analysis import run_reform

    assert convention_table(False) is None
    assert convention_table(True) == convention_table("2023-11") == "2023-11"
    assert convention_table("2015-07") == "2015-07"
    # Fails before any solver build.
    with pytest.raises(ValueError, match="2019-12"):
        run_reform("x", "CGG", 1250.0, published_conventions="2019-12")


def test_every_table_entry_names_an_obr_source():
    """Imposed numbers must carry their provenance: every entry names the OBR
    publication it is taken from."""
    for table in TABLES.values():
        for key, entry in table.items():
            assert "OBR" in entry.source, f"{key} has no OBR source"
            assert "obr.uk" in entry.source, f"{key} does not cite the publication"


def test_2023_profile_holds_each_published_value_for_four_quarters():
    """Holding the value is this repo's choice. Its point is that every
    four-quarter average is the number the OBR prints for that year."""
    for channel, entry in PUBLISHED_MULTIPLIERS.items():
        prof = multiplier_profile(channel, TAPER_QUARTERS + 8)
        for year, value in enumerate(entry.by_year):
            assert prof[4 * year : 4 * year + 4] == [value] * 4
        assert multiplier_at(channel, TAPER_QUARTERS) == 0.0  # published year 5
        assert all(m == 0.0 for m in prof[TAPER_QUARTERS:])  # stays zero


def test_2015_profile_fades_in_a_straight_line_to_zero():
    """July 2015 gives an impact value and a five-year taper. The straight
    line between them is this repo's choice."""
    for channel, entry in MULTIPLIERS_JULY_2015.items():
        prof = multiplier_profile(channel, TAPER_QUARTERS + 4, "2015-07")
        assert prof[0] == entry.impact
        assert all(m == 0.0 for m in prof[TAPER_QUARTERS:])
        steps = np.diff(prof[: TAPER_QUARTERS + 1])
        assert steps == pytest.approx([-entry.impact / TAPER_QUARTERS] * TAPER_QUARTERS)


def test_target_path_applies_multiplier_to_in_place_impulse():
    """delta_GDP(q) = m(q) * shock(q): a truncated shock must drop out of the
    target when it ends, and a sustained one must fade with the taper."""
    target = target_gdp_delta("capital_spending", [1000.0] * 5 + [0.0, 0.0])
    assert target == [1000.0] * 4 + [830.0, 0.0, 0.0]
    old = target_gdp_delta("capital_spending", [1000.0, 1000.0, 0.0], "2015-07")
    assert old == [1000.0, 1000.0 * (1 - 1 / TAPER_QUARTERS), 0.0]


def test_year_0_starts_in_the_first_non_zero_quarter():
    """A path with leading zeros is a shock that starts later: the multipliers
    must not fade before there is a shock."""
    for table in TABLES:
        plain = target_gdp_delta("current_spending", [1000.0] * 8, table)
        late = target_gdp_delta("current_spending", [0.0] * 6 + [1000.0] * 8, table)
        assert late == [0.0] * 6 + plain
    # A gap after the start does not restart the count.
    gap = target_gdp_delta("current_spending", [0.0, 1000.0, 0.0, 0.0, 0.0, 1000.0])
    assert gap == [0.0, 450.0, 0.0, 0.0, 0.0, 420.0]
    assert target_gdp_delta("current_spending", [0.0, 0.0]) == [0.0, 0.0]


def test_instrument_map_covers_only_identity_or_dead_channels():
    """Only the levers whose model channel is an identity or dead may be
    overridden. The household-tax instrument and the corporation-tax rate have
    live behaviour and must never appear here — imposing published numbers on
    live channels would mix judgement and model dynamics in one figure."""
    from obr_macro.reform_analysis import HOUSEHOLD_COSTING_VAR

    assert set(INSTRUMENT_CONVENTIONS) == {"CGG", "CGIPS", "LAIPS", "GGIPS"}
    assert HOUSEHOLD_COSTING_VAR not in INSTRUMENT_CONVENTIONS
    assert "TCPRO" not in INSTRUMENT_CONVENTIONS
    # CGG is real; the investment levers are nominal and must be deflated.
    assert INSTRUMENT_CONVENTIONS["CGG"].deflator is None
    for v in ("CGIPS", "LAIPS", "GGIPS"):
        assert INSTRUMENT_CONVENTIONS[v].deflator == "GGIDEF"
        assert INSTRUMENT_CONVENTIONS[v].channel == "capital_spending"
    assert INSTRUMENT_CONVENTIONS["CGG"].channel == "current_spending"


def test_flag_defaults_to_off():
    """The honest default is the raw model: published_conventions is opt-in."""
    from obr_macro.reform_analysis import run_reform

    param = inspect.signature(run_reform).parameters["published_conventions"]
    assert param.default is False


def test_conventions_refused_with_investment_closure():
    """The corporation-tax channel has live (if non-converging) behaviour;
    combining it with an imposed convention must be refused up front (fails in
    milliseconds, before any solver build)."""
    from obr_macro.reform_analysis import run_reform

    with pytest.raises(ValueError, match="published_conventions"):
        run_reform(
            "refused",
            "TCPRO",
            0.05,
            periods=12,
            investment_closure=True,
            published_conventions=True,
        )


# --- The imposition loop, on a solver double (fast, no model build) ---------


class _FeedbackSolver:
    """A solver double whose GDPM responds to its own add-factor.

    GDPM_t = base + passthrough*shock + gain*af_t + lag_gain*af_(t-1). With
    gain = 1 and lag_gain = 0 the add-factor has no feedback (the published
    closure, l.688). gain = 1.0137 is the feedback measured under the
    nominal-GDP pin (l.690): nominal GDP -> profits -> household income ->
    consumption -> GDPM.
    """

    BASE = 600_000.0

    def __init__(self, gain, lag_gain=0.0, passthrough=1.0, n=12):
        import pandas as pd

        self.gain, self.lag_gain, self.passthrough, self.n = (
            gain,
            lag_gain,
            passthrough,
            n,
        )
        self.add_factors = {}
        self.shock = [0.0] * n
        self.solves = 0
        self.data = pd.DataFrame({"GDPM": [self.BASE] * n, "GGIDEF": [120.0] * n})

    def clone(self):
        twin = _FeedbackSolver(self.gain, self.lag_gain, self.passthrough, self.n)
        twin.add_factors = dict(self.add_factors)
        twin.counter = getattr(self, "counter", self)
        return twin

    def apply_shock(self, var, shock, start, periods=None):
        self.shock = [float(shock)] * self.n

    def solve(self, start, end):
        root = getattr(self, "counter", self)
        root.solves += 1
        for t in range(self.n):
            af = self.add_factors.get(("GDPM", t), 0.0)
            af_lag = self.add_factors.get(("GDPM", t - 1), 0.0)
            self.data.loc[t, "GDPM"] = (
                self.BASE
                + self.passthrough * self.shock[t]
                + self.gain * af
                + self.lag_gain * af_lag
            )


def _impose_on_double(template, shock=1250.0, **kwargs):
    from obr_macro.reform_analysis import _impose_published_convention

    n = template.n
    baseline = template.clone()
    baseline.solve("s", "e")
    raw = template.clone()
    raw.apply_shock("CGG", shock, "s", periods=n)
    raw.solve("s", "e")
    template.solves = 0  # count only the imposition's own solves
    data, detail = _impose_published_convention(
        template,
        baseline.data.copy(),
        raw.data.copy(),
        INSTRUMENT_CONVENTIONS["CGG"],
        "CGG",
        shock,
        "s",
        "e",
        n,
        0,
        n - 1,
        **kwargs,
    )
    delta = (data["GDPM"] - baseline.data["GDPM"]).to_numpy(dtype=float)
    return delta, detail


def test_imposition_lands_on_the_convention_when_the_add_factor_feeds_back():
    """The bug behind #54's red slow suite. Under the nominal-GDP pin each £1
    of GDPM add-factor moves GDP by about £1.0137, so the one-shot add-factor
    (target - raw delta) delivered 742.9 where 0.6 x 1250 = 750: a multiplier
    of 0.594 reported as the OBR's 0.6, the table used then. The imposition must correct the
    add-factor until the delta IS multiplier x shock."""
    template = _FeedbackSolver(gain=1.0137, lag_gain=0.004, passthrough=1.0137)
    delta, detail = _impose_on_double(template)
    target = np.array(target_gdp_delta("current_spending", [1250.0] * 12))
    assert np.abs(delta - target).max() < 0.5
    assert delta[0] / 1250.0 == pytest.approx(0.45, abs=0.0005)
    assert detail["imposition_solves"] > 1  # the one-shot guess was not enough
    assert detail["imposition_solves"] == template.solves
    assert detail["max_abs_miss_m"] < 0.5
    assert detail["table"] == "2023-11"


def test_imposition_uses_the_table_it_is_given():
    """The dated option reaches the imposed path and its label."""
    template = _FeedbackSolver(gain=1.0137)
    delta, detail = _impose_on_double(template, table="2015-07")
    target = [0.6 * (1 - q / TAPER_QUARTERS) * 1250.0 for q in range(12)]
    assert np.abs(delta - target).max() < 0.5
    assert detail["table"] == "2015-07" and detail["impact_multiplier"] == 0.6
    assert "linearly" in detail["taper_shape"]


def test_imposition_costs_one_solve_when_there_is_no_feedback():
    """Under the published closure (l.688) the GDPM add-factor reaches nothing
    behavioural, so the first solve is already on the convention path and no
    correction solve may be spent."""
    template = _FeedbackSolver(gain=1.0)
    delta, detail = _impose_on_double(template)
    target = np.array(target_gdp_delta("current_spending", [1250.0] * 12))
    assert np.abs(delta - target).max() < 1e-6
    assert detail["imposition_solves"] == 1 == template.solves


def test_imposition_raises_instead_of_reporting_a_multiplier_it_missed():
    """If the correction does not converge the run must fail: a frame labelled
    'the OBR's 0.45' that delivers something else is the defect being fixed."""
    template = _FeedbackSolver(gain=2.5)  # |1 - gain| > 1: correction diverges
    with pytest.raises(RuntimeError, match="published convention not imposed"):
        _impose_on_double(template)


# --- Imposition on the model (slow: needs OBR download + solver build) ------


@pytest.fixture(scope="module")
def cgg_conventions():
    from obr_macro.reform_analysis import run_reform

    return run_reform(
        "cgg conventions",
        "CGG",
        1250.0,  # £1.25bn/quarter, sustained for 12 quarters
        periods=12,
        published_conventions=True,
    )


@pytest.mark.slow
def test_cgg_conventions_follows_published_profile(cgg_conventions):
    """A CGG shock under conventions must follow the OBR's public services row:
    0.45, 0.42 and 0.29 in the three years. The whole path is asserted, not
    just the first quarter, because a flat number would still be the identity
    mechanics in disguise. What this proves: the imposition lands the reported
    delta on multiplier x shock exactly. What it cannot prove: anything about
    the economy or the model — the profile is the OBR's judgement re-applied."""
    df = cgg_conventions
    shock = 1250.0
    target = [m * shock for m in [0.45] * 4 + [0.42] * 4 + [0.29] * 4]
    assert len(df) == len(target)
    got = df["delta_gdp_m"].to_numpy(dtype=float)
    # 1 £m absolute tolerance (was 5). Under the default nominal-GDP pin the
    # GDPM add-factor feeds back on GDP (about 1.014 per £1), so the
    # imposition iterates the add-factor until every quarter is within
    # £0.5m; measured 11 Nov 2026 on the July 2015 table: 3 solves, worst
    # quarter £0.04m off. The smallest step between years is £37.5m, so the
    # profile is resolved far beyond the tolerance.
    for q, (g, t) in enumerate(zip(got, target)):
        assert abs(g - t) < 1.0, f"quarter {q}: delta {g:.1f} vs convention {t:.1f}"
    # Explicitly: the first four quarters average the published year-0 value.
    assert got[:4].mean() / shock == pytest.approx(0.45, abs=0.001)
    conv = df.attrs["convention"]
    assert conv["max_abs_miss_m"] <= 0.5
    assert set(conv["solver_exit_status"].values()) == {"tol"}
    # Components are NOT overridden; they are what the model's own equations
    # give in the imposed run. Convention stated (#42, #54): under the
    # default closure, the OBR's commented-out l.690 GDPMPS = PGDP*GDPM/100,
    # the imposed real GDP sets nominal GDP, the income side books it in
    # profits, part reaches household income, and consumption responds through
    # the RHHDI terms of dlog(CONS) (l.4). So consumption is no longer inert
    # (it was, to under 0.1% of the shock, when the published l.688 closure
    # was the default). Measured 11 Nov 2026: +10.1m in q0 rising to +23.3m
    # by q9, i.e. 0.8% to 1.9% of the shock and 1.3% to 6.8% of the imposed
    # GDP delta. The GDP total is still exactly the convention: the
    # add-factor absorbs the consumption response.
    cons = df["delta_cons_m"].to_numpy(dtype=float)
    assert (cons > 0).all(), f"income channel should add to consumption: {cons}"
    assert cons.max() < 0.03 * shock, f"consumption response {cons.max():.1f}m"


@pytest.mark.slow
def test_cgg_conventions_is_labelled_as_convention_not_model(cgg_conventions):
    attrs = cgg_conventions.attrs
    assert attrs["published_conventions"] is True
    note = attrs["published_conventions_note"]
    assert "the OBR's published multiplier convention, not model dynamics" in note
    assert "0.45, 0.42, 0.29, 0.13, 0.04, 0.00 in years 0 to 5" in note
    assert "this repo's choices" in note
    conv = attrs["convention"]
    assert conv["impact_multiplier"] == 0.45
    assert conv["multiplier_by_year"] == [0.45, 0.42, 0.29, 0.13, 0.04, 0.0]
    assert conv["table"] == "2023-11"
    assert conv["channel"] == "current_spending"
    assert conv["taper_quarters"] == TAPER_QUARTERS
    assert "OBR" in conv["source"] and "obr.uk" in conv["source"]
    # The raw-mechanics labels describe a number this frame no longer
    # contains, so they must be absent rather than contradictory.
    assert "mechanical_passthrough" not in attrs
    assert "multiplier_warning" not in attrs


@pytest.mark.slow
def test_cgips_conventions_imposes_capital_multiplier_of_one():
    """CGIPS under conventions: impact multiplier 1.0 on the REAL shock (the
    nominal £3bn/qtr is deflated by baseline GGIDEF), 0.83 and 0.43 in the next
    two years; the
    dead-channel warning does not fire because the reported number now follows
    the convention — but delta_IF stays exactly zero, because only the GDP
    total is imposed and the underlying channel is still dead."""
    from obr_macro.reform_analysis import run_reform

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        df = run_reform(
            "cgips conventions",
            "CGIPS",
            3000.0,
            periods=12,
            published_conventions=True,
        )
    dead_warnings = [w for w in caught if "NO transmission path" in str(w.message)]
    assert not dead_warnings, (
        "dead-channel warning fired under conventions mode — the warning "
        "describes the raw result, which this run no longer reports"
    )
    conv = df.attrs["convention"]
    real_shock = conv["real_shock_m"]
    # Deflation sanity: GGIDEF ~ 119, so £3,000m nominal ~ £2,500m real.
    assert 2000.0 < real_shock[0] < 3000.0
    got = df["delta_gdp_m"].to_numpy(dtype=float)
    assert got[0] / real_shock[0] == pytest.approx(1.0, abs=0.01)
    for q in range(len(df)):
        target = (1.0, 0.83, 0.43)[q // 4] * real_shock[q]
        # 1 £m (was 5): the add-factor is iterated to within £0.5m. Measured
        # 11 Nov 2026 under the default pin: 3 solves, worst quarter £0.14m.
        assert abs(got[q] - target) < 1.0, f"quarter {q}: {got[q]:.1f} vs {target:.1f}"
    # The channel itself is still dead and recorded as such.
    assert df.attrs["dead_channel"] is True
    assert (df["delta_if_m"] == 0.0).all()
    assert conv["impact_multiplier"] == 1.0
    assert conv["deflator"] == "GGIDEF"


@pytest.mark.slow
def test_dead_channel_warning_still_fires_when_conventions_off():
    """The honest default must keep announcing the dead channel: turning the
    conventions machinery ON for some runs must not soften the raw runs."""
    from obr_macro.reform_analysis import run_reform

    with pytest.warns(UserWarning, match="NO transmission path"):
        df = run_reform("cgips raw", "CGIPS", 3000.0, periods=12)
    assert df.attrs["dead_channel"] is True
    assert df.attrs["published_conventions"] is False
    assert "convention" not in df.attrs


@pytest.mark.slow
def test_cgg_run_without_overlays_is_the_raw_passthrough():
    """With conventions off and imports held, the raw model with its raw
    labels: the identity passthrough, mechanical_passthrough True, and the
    multiplier warning naming the published 0.45 it fails to match.

    Convention stated (#42, #54). The default closure is the nominal-GDP pin,
    the OBR's commented-out l.690. Under it the raw passthrough is 1.013 on
    impact and drifts up to about 1.040 by q11 (measured 18 Nov 2026 with the
    nominal-consistent shock, the default since then; 1.0136 and 1.0493
    real-only, 11 Nov), because the
    extra nominal GDP lands in profits and a small part reaches household
    income and consumption. Under the published l.688 closure it is 1.000 and
    flat (0.9988 at q11), which is what this test pinned before the default
    changed. The bands are the ones the invariants gate
    (test_government_consumption_multiplier_gap_vs_obr_is_pinned) uses:
    impact 1.00 to 1.03, drift +0.02 to +0.06. It still does not fade, which
    is the property that matters against the OBR's tapering path.

    Imports respond by default since 26 Dec 2026, so they are held here. The
    default run (0.91) is pinned in tests/test_model_invariants.py."""
    from obr_macro.reform_analysis import run_reform

    df = run_reform("cgg raw", "CGG", 1250.0, periods=12, import_response=False)
    assert df.attrs["nominal_gdp_pin"] is True  # the default closure
    assert df.attrs["nominal_consistent"] is True  # and so the default shock
    mult = df["delta_gdp_m"].to_numpy(dtype=float) / 1250.0
    assert 1.00 <= mult[0] <= 1.03, f"impact passthrough {mult[0]:.4f}"
    drift = mult[-1] - mult[0]
    assert 0.02 <= drift <= 0.06, f"drift to q11 {drift:+.4f}"  # no fade
    assert df.attrs["published_conventions"] is False
    assert df.attrs["mechanical_passthrough"] is True
    assert "0.45" in df.attrs["multiplier_warning"]


@pytest.mark.slow
def test_household_tax_is_untouched_by_the_flag():
    """The household channel has real behaviour, so conventions mode must
    leave it bit-for-bit alone and say so in attrs. Asking for conventions
    also turns the default import response off, so the plain run holds imports
    too, and the flagged run must say why they are held."""
    from obr_macro.reform_analysis import run_reform

    kwargs = dict(
        var="HHDI_ADDFACTOR",
        shock=[1615.0] * 4,  # ~£6.46bn/yr, the repo's worked costing
        start="2025Q1",
        end="2025Q4",
    )
    raw = run_reform("household raw", import_response=False, **kwargs)
    flagged = run_reform("household flagged", published_conventions=True, **kwargs)

    assert np.array_equal(
        raw["delta_gdp_m"].to_numpy(), flagged["delta_gdp_m"].to_numpy()
    )
    assert raw.attrs["delta_hhdi_m"] == flagged.attrs["delta_hhdi_m"]
    assert flagged.attrs["published_conventions"] is False
    assert "published_conventions" in flagged.attrs["import_response_off_reason"]
    note = flagged.attrs["published_conventions_note"]
    assert "NOT applied" in note
    assert "live model behaviour" in note
    # The raw run carries no conventions note at all — nothing was requested.
    assert "published_conventions_note" not in raw.attrs
