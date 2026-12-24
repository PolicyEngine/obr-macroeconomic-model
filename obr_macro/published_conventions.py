"""The OBR's published fiscal-multiplier conventions, encoded as data.

WHAT THIS MODULE IS. The OBR does not derive its fiscal multipliers from the
macro model's equations: it imposes them as judgement, then applies them as
adjustments on top of the model. This module encodes that published judgement,
the multiplier for each type of measure in each year, so that
``run_reform(..., published_conventions=True)`` can impose the same convention
on the two levers whose model channel cannot produce a multiplier at all
(government consumption: identity passthrough; government investment: dead
channel).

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
