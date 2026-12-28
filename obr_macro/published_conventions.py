"""The OBR's published fiscal-multiplier conventions, encoded as data.

WHAT THIS MODULE IS. The OBR does not derive its fiscal multipliers from the
macro model's equations: it imposes them as judgement, then applies them as
adjustments on top of the model. This module encodes that published judgement,
the multiplier for each type of measure in each year, so that
``run_reform(..., published_conventions=True)`` can impose the same convention
on the two levers whose model channel cannot produce a multiplier at all
(government consumption: identity passthrough; government investment: dead
channel).

It also gives the ``obr_published_*`` columns that every covered run carries
beside the model's own figures (``attach_headline``), and the text summary that
puts them first (``gdp_summary``).

WHAT IT IS NOT. Nothing here is a model result, an estimate, or evidence.
A GDP path built from this table proves only that the arithmetic
``multiplier x shock`` was carried out; every run that uses it is labelled
"the OBR's published multiplier convention, not model dynamics" in
``df.attrs``.

Source. "Dynamic scoring of policy measures in OBR forecasts", staff of the
OBR, 9 November 2023, table "OBR fiscal multipliers"
(https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/,
read 24 December 2026). The article calls these the multipliers "that we
currently use". The table gives the effect on real GDP of a measure worth 1%
of GDP, for years 0 to 5.

What the OBR publishes and what is ours. The four rows of yearly values are
the OBR's (``OBR_TABLE_2023``). Three things are choices made here:

* **Within a year the value is held flat.** The table has one number a year
  and no quarterly path. Holding it keeps every four-quarter average equal to
  the published number. The cost is a step between years. Interpolating would
  be smoother, but the yearly averages would no longer be the OBR's.
* **Year 0 is the first four shocked quarters.** The article does not define
  year 0. Its text calls public investment's 1.00, the year-0 value, the
  "first-year multiplier", which fits this reading. Its income tax multiplier
  is for the year a change is announced; a run here has no announcement date,
  so announcement and implementation are treated as the same date.
* **Which row each instrument uses.** See ``PUBLISHED_MULTIPLIERS`` and
  ``INSTRUMENT_CONVENTIONS``.

The older table. ``published_conventions="2015-07"`` uses the values in force
here until 24 December 2026: the impact multipliers in the Economic and fiscal
outlook, July 2015, Box 3.2 (0.6 current spending, 1.0 capital, 0.6 welfare,
0.35 VAT, 0.3 income tax and NICs). That box gives an impact value and says
the effect tapers to zero over five years, with no yearly path, so that option
fades in a straight line, which is our choice.
"""

from collections.abc import Iterable
from dataclasses import dataclass


# Multipliers reach zero five years after the shock starts: year 5 of the 2023
# table is 0 in every row, and the July 2015 box says "taper over five years".
TAPER_QUARTERS = 20

_SOURCE_2023 = (
    "OBR, 'Dynamic scoring of policy measures in OBR forecasts', 9 November "
    "2023, table 'OBR fiscal multipliers' (https://articles.obr.uk/"
    "dynamic-scoring-of-policy-measures-in-obr-forecasts/)"
)
_SOURCE_2015 = (
    "OBR, Economic and fiscal outlook, July 2015, Box 3.2 'Fiscal "
    "multipliers' (obr.uk/box/fiscal-multipliers)"
)

# The November 2023 table, verbatim: row name -> years 0 to 5.
OBR_TABLE_2023 = {
    "Public investment": (1.00, 0.83, 0.43, 0.23, 0.07, 0.0),
    "Public services": (0.45, 0.42, 0.29, 0.13, 0.04, 0.0),
    "Welfare": (0.60, 0.57, 0.43, 0.23, 0.07, 0.0),
    "Tax": (0.33, 0.30, 0.23, 0.14, 0.05, 0.0),
}


@dataclass(frozen=True)
class PublishedMultiplier:
    """One published multiplier: a number the OBR imposes as judgement, not
    one that comes out of its model equations (or this emulator's)."""

    label: str  # the OBR's name for the type of measure
    impact: float  # published impact multiplier (year 0 of the 2023 table)
    source: str  # OBR publication the number comes from
    # Published values for years 0 to 5; None where the source gives only the
    # impact value and the five-year taper (July 2015).
    by_year: "tuple[float, ...] | None" = None


def _row_2023(row: str) -> PublishedMultiplier:
    values = OBR_TABLE_2023[row]
    return PublishedMultiplier(
        label=row.lower(), impact=values[0], source=_SOURCE_2023, by_year=values
    )


# This repo's channels -> rows of the 2023 table. Capital spending and welfare
# are direct matches. Two are judgement:
# - "current_spending" uses "Public services", the row nearest to day-to-day
#   spending on public services, which the July 2015 box named.
# - "vat" and "income_tax_and_nics" both use the single "Tax" row; the table
#   does not split taxes. The article's text also says income tax changes have a
#   multiplier of 0.3 in the year they are announced, the July 2015 value. The
#   tax rows are for reference only: no tax instrument is ever overridden.
PUBLISHED_MULTIPLIERS = {
    "current_spending": _row_2023("Public services"),
    "capital_spending": _row_2023("Public investment"),
    "welfare": _row_2023("Welfare"),
    "vat": _row_2023("Tax"),
    "income_tax_and_nics": _row_2023("Tax"),
}

# EFO July 2015, Box 3.2. Kept as a dated option.
MULTIPLIERS_JULY_2015 = {
    "current_spending": PublishedMultiplier(
        "current (day-to-day) departmental spending", 0.6, _SOURCE_2015
    ),
    "capital_spending": PublishedMultiplier(
        "capital (investment) spending", 1.0, _SOURCE_2015
    ),
    "welfare": PublishedMultiplier("welfare spending", 0.6, _SOURCE_2015),
    "vat": PublishedMultiplier("VAT", 0.35, _SOURCE_2015),
    "income_tax_and_nics": PublishedMultiplier(
        "income tax and NICs", 0.3, _SOURCE_2015
    ),
}

DEFAULT_TABLE = "2023-11"
TABLES = {DEFAULT_TABLE: PUBLISHED_MULTIPLIERS, "2015-07": MULTIPLIERS_JULY_2015}


def convention_table(option: "bool | str") -> "str | None":
    """The table a ``published_conventions`` value asks for, or None if off."""
    if isinstance(option, str):
        if option not in TABLES:
            raise ValueError(
                f"published_conventions={option!r} is not a table this repo "
                f"holds; use True (the {DEFAULT_TABLE} table) or one of "
                f"{sorted(TABLES)}"
            )
        return option
    return DEFAULT_TABLE if option else None


@dataclass(frozen=True)
class InstrumentConvention:
    """How a model instrument maps onto the published table.

    ``deflator``: the published multipliers map spending to REAL GDP, and this
    repo applies them to REAL spending, but some model instruments are nominal
    (£m current prices). For those, the shock is converted to real terms with
    the named baseline deflator (index, 100 = base year) before the multiplier
    is applied; ``None`` means the instrument is already real.
    """

    channel: str  # key into PUBLISHED_MULTIPLIERS
    deflator: "str | None"


# Instruments the conventions mode may override. ONLY levers whose model
# channel is an accounting identity or dead belong here — imposing a published
# number on top of a channel with live behaviour would mix imposed and modelled
# dynamics in one figure, which is exactly what the labelling exists to
# prevent. That is why HHDI_ADDFACTOR (household tax, live dlog(CONS) channel)
# and TCPRO (investment closure, live cost-of-capital channel) are absent.
INSTRUMENT_CONVENTIONS = {
    # Government consumption enters the GDP identity directly: the model's
    # "multiplier" is 1.0 flat by construction (accounting, not behaviour).
    "CGG": InstrumentConvention(channel="current_spending", deflator=None),
    # The government-investment levers are DEAD in the model (IF has no live
    # equation, so CGIPS -> GGIPS -> GGI -> IF never reaches GDP). They are
    # nominal £m; GGIDEF is the general-government investment deflator.
    "CGIPS": InstrumentConvention(channel="capital_spending", deflator="GGIDEF"),
    "LAIPS": InstrumentConvention(channel="capital_spending", deflator="GGIDEF"),
    "GGIPS": InstrumentConvention(channel="capital_spending", deflator="GGIDEF"),
}


def multiplier_at(
    channel: str, quarters_since_start: int, table: str = DEFAULT_TABLE
) -> float:
    """The convention's multiplier ``q`` quarters after the shock starts.

    November 2023: the published value for the year, held for its four
    quarters. July 2015: a straight line from the impact value to zero at
    ``TAPER_QUARTERS``, because that source has no yearly path. Both quarterly
    shapes are this repo's choice (see the module docstring).
    """
    m = TABLES[table][channel]
    if m.by_year is None:
        return m.impact * max(0.0, 1.0 - quarters_since_start / TAPER_QUARTERS)
    year = quarters_since_start // 4
    return m.by_year[year] if year < len(m.by_year) else 0.0


def multiplier_profile(
    channel: str, quarters: int, table: str = DEFAULT_TABLE
) -> "list[float]":
    """Per-quarter multiplier path ``[m(0), ..., m(quarters-1)]``."""
    return [multiplier_at(channel, q, table) for q in range(quarters)]


def target_gdp_delta(
    channel: str, real_shock_path: "Iterable[float]", table: str = DEFAULT_TABLE
) -> "list[float]":
    """The GDP delta path (£m real, per quarter) the convention implies.

    The multiplier in force ``q`` periods after the shock starts is applied to
    the fiscal impulse IN PLACE in that period, so
    ``delta_GDP(q) = m(q) * shock(q)``. The shock starts in the first non-zero
    quarter of the path: year 0 counts from there, and the delta before it is
    zero. A truncated shock therefore drops out
    of GDP when it ends, and a sustained one fades with the taper.
    ``real_shock_path`` must already be in real £m per quarter (deflate nominal
    instruments first — see ``InstrumentConvention.deflator``).
    """
    path = [float(s) for s in real_shock_path]
    start = next((q for q, s in enumerate(path) if s != 0.0), len(path))
    return [0.0] * start + [
        multiplier_at(channel, q, table) * s for q, s in enumerate(path[start:])
    ]


def path_description(channel: str, table: str = DEFAULT_TABLE) -> str:
    """The imposed path in words, saying which part of it is our choice."""
    m = TABLES[table][channel]
    if m.by_year is None:
        return (
            f"impact multiplier {m.impact}, fading linearly to zero over "
            f"{TAPER_QUARTERS} quarters from the shock start (the linear path is "
            "this repo's choice: the source gives the impact value and a "
            "five-year taper, not a path)"
        )
    values = ", ".join(f"{v:.2f}" for v in m.by_year)
    return (
        f"{values} in years 0 to {len(m.by_year) - 1}, each held for four "
        "quarters, with year 0 starting in the first shocked quarter (both are "
        "this repo's choices: the table is yearly and does not define year 0)"
    )


# --- The OBR's published effect, shown beside every covered result -----------
#
# ``run_reform`` appends these columns by default. Unlike the override above
# they replace nothing: no equation is solved for them and no other column
# reads them, so instruments with live behaviour (taxes, welfare) can have one.

_HEADLINE_NOMINAL = {
    # The single "Tax" row. Only taxes that households pay: the table does not
    # say whether the row covers taxes on companies.
    "TYEM": "income_tax_and_nics",
    "EENIC": "income_tax_and_nics",
    "VREC": "vat",
    "TXFUEL": "vat",
    "CGSB": "welfare",
    "LASBHH": "welfare",
}
# Instrument -> (channel, deflator). Spending keeps the mapping above; cash
# taxes and benefits are put in real terms with the GDP deflator, which is the
# same as taking the measure as a share of nominal GDP.
HEADLINE_INSTRUMENTS = {
    **{k: (c.channel, c.deflator) for k, c in INSTRUMENT_CONVENTIONS.items()},
    **{k: (channel, "PGDP") for k, channel in _HEADLINE_NOMINAL.items()},
}
_TAX_CHANNELS = frozenset({"income_tax_and_nics", "vat"})

# A household costing can be a tax or a benefit change, and neither the amount
# nor its sign says which, so the caller does (``run_reform(obr_row=...)``).
_COSTING = "HHDI_ADDFACTOR"
OBR_ROWS = {"tax": "income_tax_and_nics", "welfare": "welfare"}

_COMPANY_TAX_REASON = (
    "the OBR's table has one row for all tax and does not say whether it covers "
    "taxes on companies"
)
_OTHER_GRANTS_REASON = (
    "{var} covers other grants, not only benefits paid to households, so it is "
    "not a clear match to a row; the nearest is welfare "
    f"({OBR_TABLE_2023['Welfare'][0]:.2f} in year 0)"
)
_HEADLINE_REASONS = {
    _COSTING: "a household costing can be a tax or a benefit change, and the OBR's "
    f"figures differ ({OBR_TABLE_2023['Tax'][0]:.2f} for tax and "
    f"{OBR_TABLE_2023['Welfare'][0]:.2f} for welfare in year 0). Pass "
    'obr_row="tax" or obr_row="welfare" to run_reform',
    "CGOTR": _OTHER_GRANTS_REASON.format(var="CGOTR"),
    "LAOTRHH": _OTHER_GRANTS_REASON.format(var="LAOTRHH"),
    "R": "it is a table of tax and spending measures, and Bank Rate is neither",
    "TCPRO": _COMPANY_TAX_REASON
    + "; the shock is also a tax rate, not an amount of money",
    "NNSCTP": _COMPANY_TAX_REASON,
    "EMPNIC": _COMPANY_TAX_REASON,
}

HEADLINE_COLUMNS = (
    "obr_published_multiplier",
    "obr_published_gdp_m",
    "obr_published_pct_gdp",
)


def check_obr_row(var: str, obr_row: "str | None") -> None:
    """Refuse an ``obr_row`` that is unknown or not for a household costing."""
    if obr_row is None:
        return
    if var != _COSTING:
        raise ValueError(
            f"obr_row is only for {_COSTING}, which can be a tax or a benefit "
            f"change; got var={var!r}, whose row of the OBR's table, if any, is "
            "fixed"
        )
    if not isinstance(obr_row, str) or obr_row not in OBR_ROWS:
        raise ValueError(f"obr_row must be 'tax' or 'welfare', got {obr_row!r}")


def _headline_instrument(
    var: str, obr_row: "str | None"
) -> "tuple[str, str | None] | None":
    """(channel, deflator) for a shock, or None if it has no published figure."""
    check_obr_row(var, obr_row)
    if obr_row is not None:
        return OBR_ROWS[obr_row], "PGDP"
    return HEADLINE_INSTRUMENTS.get(var)


def headline_off_reason(var: str, obr_row: "str | None" = None) -> "str | None":
    """Why a shock to ``var`` gets no published figure, or None if it does."""
    if _headline_instrument(var, obr_row) is not None:
        return None
    reason = _HEADLINE_REASONS.get(
        var, f"this repo has not matched {var} to a row of the OBR's table"
    )
    return f"No OBR published GDP effect is shown: {reason}."


def headline_note(var: str, obr_row: "str | None" = None) -> str:
    """What the ``obr_published_*`` columns are, for ``df.attrs``."""
    channel, deflator = _headline_instrument(var, obr_row)
    row = PUBLISHED_MULTIPLIERS[channel]
    tax = channel in _TAX_CHANNELS
    note = (
        "obr_published_* columns are the OBR's published multiplier times the "
        "size of this shock, not a result of this model and not a test of it: "
        f"they match the OBR by construction. Row: {row.label}, "
        f"{path_description(channel)}. A quarter's effect is that quarter's "
        "shock times its multiplier, so it is zero once the shock ends; the "
        "table does not say what follows a temporary measure. "
        "obr_published_gdp_m is real £m a quarter, like delta_gdp_m. "
    )
    note += (
        "The shock is already in real terms. "
        if deflator is None
        else f"The cash shock is put in real terms with baseline {deflator}. "
    )
    if tax:
        note += (
            "The table has one row for all tax. A tax rise (a positive shock) "
            "lowers GDP. "
        )
    elif var == _COSTING:
        note += (
            "A positive costing is money taken from households, so a benefit cut "
            "(a positive shock) lowers GDP and a benefit rise (a negative one) "
            "raises it. "
        )
    if channel == "income_tax_and_nics":
        note += (
            "The article's text gives 0.3 for income tax in the year a change "
            "is announced; only the table has a path by year. "
        )
    if var == _COSTING:
        note += f'The caller chose this row (obr_row="{obr_row}"). '
    return note + (
        "delta_gdp_m is the separate GDP effect in this run; do not add the two. "
        f"Source: {row.source}."
    )


def attach_headline(
    out,
    var: str,
    shock: "Iterable[float]",
    baseline,
    obr_row: "str | None" = None,
) -> None:
    """Append the OBR's published GDP effect to a ``run_reform`` frame.

    ``shock`` is the path from the first row of ``out``; ``baseline`` holds the
    baseline levels for the same rows. ``obr_row`` ("tax" or "welfare") says
    what a household costing is; without it that lever gets no figure. Arithmetic only: nothing is solved and
    no existing column changes.
    """
    reason = headline_off_reason(var, obr_row)
    out.attrs["obr_published_effect"] = reason is None
    if reason is not None:
        out.attrs["obr_published_effect_off_reason"] = reason
        return
    channel, deflator = _headline_instrument(var, obr_row)
    n = len(out)
    path = [float(s) for s in shock][:n]
    path += [0.0] * (n - len(path))
    if deflator is not None:
        index = [float(x) for x in baseline[deflator]]
        path = [100.0 * s / p for s, p in zip(path, index, strict=True)]
    # A positive shock takes money from households for every tax, and for a
    # household costing whichever row it uses (revenue raised, or benefits cut).
    sign = -1.0 if channel in _TAX_CHANNELS or var == _COSTING else 1.0
    start = next((q for q, s in enumerate(path) if s != 0.0), n)
    gdp = [sign * x if x else 0.0 for x in target_gdp_delta(channel, path)]
    out["obr_published_multiplier"] = [0.0] * start + multiplier_profile(
        channel, n - start
    )
    out["obr_published_gdp_m"] = gdp
    out["obr_published_pct_gdp"] = [
        100.0 * x / float(g) for x, g in zip(gdp, baseline["GDPM"], strict=True)
    ]
    out.attrs["obr_published_effect_row"] = PUBLISHED_MULTIPLIERS[channel].label
    out.attrs["obr_published_effect_note"] = headline_note(var, obr_row)


def gdp_summary(df) -> str:
    """A ``run_reform`` result as text, the OBR's published figure first.

    One line for every four quarters from the start of the window: real GDP
    over those quarters, £bn, and as a percentage of baseline GDP.
    """
    published = "obr_published_gdp_m" in df.columns
    imposed = bool(df.attrs.get("published_conventions"))
    columns = [("This run (imposed)" if imposed else "This model", "delta_gdp_m")]
    if published:
        columns.insert(0, ("OBR published", "obr_published_gdp_m"))
    lines = [
        f"Change in real GDP, £bn: {df['reform'].iloc[0]}",
        " " * 20 + "".join(f"{name:>22}" for name, _ in columns),
    ]
    percent = {"delta_gdp_m": "pct_gdp", "obr_published_gdp_m": "obr_published_pct_gdp"}
    for i in range(0, len(df), 4):
        part = df.iloc[i : i + 4]
        cells = "".join(
            f"{f'{part[c].sum() / 1000:+.2f}bn ({part[percent[c]].mean():+.2f}%)':>22}"
            for _, c in columns
        )
        lines.append(
            f"{part['period'].iloc[0]} to {part['period'].iloc[-1]:<10}{cells}"
        )
    if published:
        lines.append(
            "OBR published: the OBR's own multiplier (November 2023 table, row: "
            f"{df.attrs.get('obr_published_effect_row', 'not recorded')}) times "
            "the shock. It is not a result or a test of this model."
        )
    else:
        lines.append(
            df.attrs.get("obr_published_effect_off_reason", "No OBR published figure.")
        )
    if df.attrs.get("small_model"):
        lines.append(
            "For Bank Rate, quote the small_model_* columns instead of this table."
        )
    return "\n".join(lines)
