"""Analyse policy reforms using OBR model and generate visualisations."""

import re
import warnings

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from collections.abc import Iterable
from pathlib import Path

from obr_macro.borrowing import (
    CYCLICAL_NOTE,
    attach_borrowing,
    attach_cyclical_borrowing,
)
from obr_macro.debt_interest import (
    DEBT_INTEREST_NOTE,
    DEBT_INTEREST_OFF,
    apply_debt_interest,
)
from obr_macro.full_solver import FullOBRSolver, is_scalar_shock, shock_path
from obr_macro.published_conventions import (
    DEFAULT_TABLE,
    INSTRUMENT_CONVENTIONS,
    PUBLISHED_MULTIPLIERS,
    TABLES,
    TAPER_QUARTERS,
    attach_headline,
    check_obr_row,
    convention_table,
    path_description,
    target_gdp_delta,
)
from obr_macro.transpiler import ParsedEquation, EViewsTranspiler
from obr_macro import demand_overlays, small_model as small_model_module


# Standard equations for closure swaps
GDPM_EQ = ParsedEquation(
    lhs="GDPM",
    rhs="CGG + CONS + IF + DINV + VAL + X - M + SDE",
    original="GDPM = CGG + CONS + IF + DINV + VAL + X - M + SDE",
    equation_type="identity",
    python_expr="v['CGG'] + v['CONS'] + v['IF'] + v['DINV'] + v['VAL'] + v['X'] - v['M'] + v['SDE']",
)

# Nominal-GDP pin (optional closure). The published code determines nominal
# GDP and the investment deflator with one identity written twice: l.337
# `PIF = (GDPMPS - CGGPS - ... - SDEPS)*100/IF` is l.688
# `GDPMPS = TFEPS - MPS + SDEPS` rearranged (IFPS = IF*PIF/100, l.114), so the
# pair (GDPMPS, PIF) is one equation short and an iterative solve leaves PIF
# wherever its starting value puts it (docs/published_model_review.md, G6).
# The OBR's own alternative, l.690 `GDPMPS = PGDP*GDPM/100`, is commented out.
# In the OBR's "indirect T2 fix" configuration GDPM (dict 530) and PGDP
# (dict 534; l.711 "exogenised to enable indirect T2 fix") are both inputs,
# so nominal GDP is fixed by them and PIF is the residual that absorbs it.
# Swapping l.688 for l.690 restores that determination. PGDP is exogenous in
# this model either way (held at the EFO path), so the pin adds no new
# assumption about the deflator; it removes the free PIF. See
# docs/nominal_gdp_pin.md.
NOMINAL_GDP_PIN_EQ = ParsedEquation(
    lhs="GDPMPS",
    rhs="PGDP * GDPM / 100",
    original="GDPMPS = PGDP * GDPM / 100",
    equation_type="identity",
    python_expr="v['PGDP'] * v['GDPM'] / 100",
)


def resolve_nominal_gdp_pin(nominal_gdp_pin, investment_closure) -> bool:
    """Resolve the ``nominal_gdp_pin`` default for a reform run.

    ``None`` (the default) means "the pin wherever it applies": on under the
    demand closure, off under the investment closure, which already
    determines nominal GDP by holding PIF exogenous. An explicit True with the
    investment closure is refused; an explicit False selects the published
    closure.
    """
    if nominal_gdp_pin is None:
        return not investment_closure
    if nominal_gdp_pin and investment_closure:
        raise ValueError(
            "nominal_gdp_pin cannot be combined with investment_closure: the "
            "investment closure holds PIF exogenous, which already determines "
            "nominal GDP through l.688. Pinning GDPMPS as well would remove "
            "both l.337 and l.688 and break the nominal expenditure identity."
        )
    return bool(nominal_gdp_pin)


def apply_nominal_gdp_pin(solver) -> None:
    """Close nominal GDP with the OBR's commented-out l.690.

    Replaces the l.688 expenditure identity for GDPMPS with
    ``GDPMPS = PGDP * GDPM / 100``. The expenditure identity still holds after
    the solve, because l.337 makes PIF its residual. Do not combine with a
    closure that also holds PIF exogenous: with l.337 and l.688 both removed,
    nothing would tie nominal GDP to its components.
    """
    solver.swap_closure("GDPMPS", NOMINAL_GDP_PIN_EQ)


IBUS_EQ = ParsedEquation(
    lhs="IBUS",
    rhs="IBUSX + adjustment",
    original="IBUS = IBUSX + 17394 * @recode(...)",
    equation_type="identity",
    python_expr="v['IBUSX'] + 17394 * _recode(t, '2005Q2', '=', 1, 0)",
)

IF_EQ = ParsedEquation(
    lhs="IF",
    rhs="IBUS + GGI + PCIH + PCLEB + IH + IPRL",
    original="IF = IBUS + GGI + PCIH + PCLEB + IH + IPRL",
    equation_type="identity",
    python_expr="v['IBUS'] + v['GGI'] + v['PCIH'] + v['PCLEB'] + v['IH'] + v['IPRL']",
)


# Local authority net borrowing, l.526. The listing's identity is live but one
# of its terms, capital grants from local authorities to public corporations
# (KGLAPC), is in no published source, so the identity evaluates to NaN and
# the solver drops it (KNOWN_NONFINITE_EQUATIONS): LANB then sits on its data
# path whatever happens to its terms, and general government net borrowing
# (GGNB = CGNB + LANB, l.528) moves only with the central government half.
# Measured 26 Nov 2026, +GBP 1bn a quarter: local authority benefits LASBHH
# gave LANB 0 and GGNB -1,000 (the subsidy cut in CGNB); an employer NICs
# rise, which lifts local authority pay LAWS by about 71, gave LANB 0 and
# GGNB -1,071 against public sector net borrowing of -1,000 (#88).
#
# Reform templates therefore run l.526 with the one unpublished term left
# out, and hold a level add-factor (data minus the identity, fitted in
# _anchor_published_levels) so the baseline reproduces the LANB data path
# exactly. That is the listing's own identity with KGLAPC held at whatever
# it was: the add-factor cancels in every base-vs-shock delta, so a change in
# any other term now reaches LANB, GGNB and TDEF one for one. Nothing
# behavioural reads those three. The source is taken from the listing and
# transpiled, so it follows if the OBR changes the line.
def _borrowing_source(var: str) -> str:
    """Hold KGLAPC at zero in deviations in listing lines 526 and 532."""
    from importlib import resources

    listing = (
        resources.files("obr_macro")
        .joinpath("_data/obr_model_code_october_2025.txt")
        .read_text()
    )
    (line,) = [ln for ln in listing.splitlines() if re.match(rf"{var}\s+=", ln)]
    stripped, n = re.subn(r"\bKGLAPC\b", "0", line)
    if n != 1:
        raise RuntimeError(f"expected one KGLAPC term in {var}, found {n}: {line!r}")
    return stripped


LANB_EQ = EViewsTranspiler().parse_equation(_borrowing_source("LANB"))
PCNB_EQ = EViewsTranspiler().parse_equation(_borrowing_source("PCNB"))
LA_BORROWING_NOTE = (
    "Local authority net borrowing LANB is solved from the listing's "
    "identity (l.526) with one term left out: capital grants from local "
    "authorities to public corporations (KGLAPC), which has no published "
    "data and is held at whatever it was. A level add-factor keeps the "
    "baseline on the LANB data path. LANB, GGNB and TDEF therefore respond "
    "to every other term of l.526; a change in KGLAPC cannot be scored."
)
LA_BORROWING_HELD_NOTE = (
    "Local authority net borrowing LANB was held on its data path in this "
    "run: a term of the listing's identity (l.526) has no data in the solve "
    "window, so the identity could not be run. LANB did not respond to the "
    "shock, and general government net borrowing GGNB and TDEF moved only "
    "with central government."
)
LANB_TERMS = tuple(
    sorted(set(re.findall(r"v\['([A-Z][A-Z0-9]*)'\]", LANB_EQ.python_expr)))
)
PCNB_TERMS = tuple(
    sorted(set(re.findall(r"v\['([A-Z][A-Z0-9]*)'\]", PCNB_EQ.python_expr)))
)

# Business-investment error-correction equation, dlog(IBUSX).
# The OBR publishes this equation commented out and missing its closing
# parenthesis (identical in the March and October 2025 model code). It is
# reconstructed here (the single missing ')' restored) and transpiled with the
# real transpiler so it stays consistent with the parser. Under the investment
# closure it replaces the IBUSX residual identity, activating the
# cost-of-capital channel TCPRO -> TAF -> COC -> KSTAR -> KGAP -> IBUSX; without
# it, business investment is a pure residual and corporation-tax shocks have no
# effect on investment.
#
# Where the ')' goes: after KGAP(-2), so the error-correction bracket holds
# only log(IBUSX(-1)) - log(KMSXH(-2)*1000) + KGAP(-2), and the two impulse
# dummies and the constant sit outside it. That is how the OBR prints the
# same equation in Briefing paper No. 5, "The macroeconomic model" (October
# 2013), equation 2.38: "- 0.08*(log(IBUSX(-1)) - log(KMS(-2)*1000) +
# KGAP(-2)) + 0.05*(ifeq(201004)-ifeq(201101)) - 0.11*(...) - 0.26", and
# where the listing's other error-correction equations put impulse dummies
# and the constant (l.102, l.145, l.323, l.327; l.223 keeps step dummies
# inside its bracket but its constant outside). Until 2026-11 the ')' was put at the end of the line, which
# multiplied the dummies and the constant by -0.0418036: the constant
# contributed +0.0037 a quarter instead of -0.0884. Reform deltas were not
# affected (the log add-factor anchor absorbs a constant), but the raw
# equation over-predicted dlog(IBUSX) by a further 0.092 a quarter.
_IBUSX_SRC = (
    "dlog(IBUSX) = 0.1992007 * dlog(IBUSX(-3)) + 1.00573 * dlog(MSGVA(-1)) "
    "- 0.0012369*CBIUD - 0.0418036*(log(IBUSX(-1)) - log(KMSXH(-2) * 1000) "
    '+ KGAP(-2)) + 0.0544706 * @recode(@date = @dateval("1998:01") , 1 , 0) '
    '+ 0.0597525 * @recode(@date = @dateval("2005:02") , 1 , 0) - 0.0884031'
)
IBUSX_EQ = EViewsTranspiler().parse_equation(_IBUSX_SRC)

# Virtual reform instrument used by microsimulation consumers. It is not an
# OBR databank variable: run_reform translates it into a held add-factor on the
# household disposable-income identity.
HOUSEHOLD_COSTING_VAR = "HHDI_ADDFACTOR"


# Instruments whose post-shock LEVEL must stay inside a domain for the
# equations that consume them to mean anything. Checked before any solve.
#
# TCPRO: the tax-adjustment factor is TAF = sum_i W_i * (1 - TCPRO*D_i) /
# (1 - TCPRO). At TCPRO = 1 it is a pole; above 1 the denominator turns
# negative, TAF and hence COC = TAF*COCU turn negative, and log(COC) in KSTAR
# is undefined — solve_period then silently drops the KSTAR equation and the
# run completes with a WRONG-SIGNED investment response. Measured: shocking
# TCPRO from 0.25 to 1.05 returned delta_IF = +GBP 3.2bn, i.e. "a 105%
# corporation tax raises business investment", finite and unflagged. Below 0
# there is no such arithmetic failure, but a negative corporation-tax rate is
# not a policy this model was estimated on. Both are refused.
_INSTRUMENT_DOMAINS = {
    "TCPRO": (0.0, 1.0, "corporation tax rate"),
}


def _check_instrument_domain(template, var, values, start: str) -> None:
    """Refuse a shock that drives a rate instrument outside its usable domain."""
    domain = _INSTRUMENT_DOMAINS.get(var)
    if domain is None:
        return
    lo, hi, label = domain
    start_t = template.period_idx(start)
    for offset, s in enumerate(values):
        t = start_t + offset
        if t >= len(template.data):
            break
        level = template._get(var, t) + s
        if not (lo <= level < hi):
            raise ValueError(
                f"{var} ({label}) would become {level:.4g} at "
                f"{template.index[t]}, outside its usable domain "
                f"[{lo}, {hi}). The cost-of-capital block has a pole at "
                f"{var}=1 and sign-flips beyond it, so the model would return "
                "a finite but wrong-signed result rather than fail."
            )


# Instruments with NO transmission path to GDP under the demand closure.
# `IF` has no live equation in the published model (both IF identities are
# commented out), so it stays at its EFO value and the government-investment
# chain CGIPS -> GGIPS -> GGI -> IF never reaches the GDP identity. Measured on
# a sustained +GBP 3bn/quarter CGIPS shock (8 quarters from 2026Q1;
# results/site_figures.json, cgips_size_sweep, key 3000): delta_IF is
# EXACTLY 0.0 in every quarter and delta_GDP is small and
# NEGATIVE (-GBP 2m in the first quarter to -GBP 15m in the eighth) — i.e. a GBP 12bn/year public investment programme
# reads as a small GDP *contraction*. It is proportional to the shock and
# negative in every quarter. It is a side effect of holding IF: measured
# business investment IBUS, the residual, falls by nearly the shock; the listing
# books part of IBUS as household investment (IHHPS, l.122), which builds
# housing wealth GPW (l.831), and consumption falls with that wealth (l.4). Not a
# crowding-out result, and it is the wrong sign to report either way.
# tests/test_stress.py already excludes CGIPS from its instrument list for this
# reason; the warning makes the same fact visible to anyone calling
# run_reform directly (including run_five_reforms' government investment row).
# Government investment under the investment closure: IF = IBUS + GGI + PCIH +
# PCLEB + IH + IPRL (the listing's commented-out l.86) is live, so real
# government investment GGI = 100*GGIPS/GGIDEF enters IF and the expenditure
# identity directly. Measured 16 Nov 2026 on the October 2026 EFO, CGIPS
# +3,000 a quarter for 12 quarters: GDP +3,075 / +2,901 / +2,932 at q1/q4/q12
# (delta_IF the same to within GBP 3m, consumption about -3), every quarter
# converged.
INVESTMENT_CLOSURE_CAPITAL_NOTE = (
    "Investment closure: the listing's commented-out IF identity (l.86) is "
    "live, so real government investment (GGI = 100*GGIPS/GGIDEF) enters IF "
    "and GDP one for one. This is identity passthrough, not a validated "
    "multiplier: GDP per real pound stays flat at about 1.0 with no taper and "
    "no crowding-out (business investment follows its own equation, which "
    "does not respond to public investment). The OBR's published capital "
    "multiplier is 1.0 on impact, tapering to zero. The nominal-GDP pin is "
    "off under this closure."
)

# Terms of the expenditure identity (GDPM_EQ). Shocking one makes it exogenous
# (apply_shock -> make_exogenous), including CONS, whose l.4 equation is then
# switched off, and IF, which has no live equation anyway. Their GDP delta is
# mechanical passthrough, one for one (minus one for M), labelled as such in
# run_reform.
EXPENDITURE_IDENTITY_TERMS = frozenset(
    {"CGG", "CONS", "IF", "DINV", "VAL", "X", "M", "SDE"}
)

# How each common non-identity instrument reaches GDP under the demand
# closure, attached to run_reform output as attrs["transmission_note"].
_HOUSEHOLD_NOTE = (
    "Behavioural channel: household disposable income moves by the revenue "
    "(falls for a rise, rises for a cut), and the "
    "published consumption equation (l.4) responds to real income. Compare "
    "with the OBR's 0.3 income tax/NICs multiplier on a like-for-like "
    "(current-price) basis. The OBR's figure is an impact multiplier that "
    "fades; the model's response builds up instead, because consumption "
    "adjusts gradually and nothing in the published equations pulls it back."
)
_TRANSFER_NOTE = (
    "Behavioural channel: the transfer raises household disposable income "
    "by about its size, and the published consumption equation (l.4) "
    "responds to real income, as for a household tax change of the opposite "
    "sign. The OBR's welfare multiplier is 0.6 on impact, fading (EFO July "
    "2015, Box 3.2); the model's response is about 0.1 on impact and builds "
    "up instead, because consumption adjusts gradually and nothing in the "
    "published equations pulls it back."
)

TRANSMISSION_NOTES = {
    "CGSB": _TRANSFER_NOTE,
    "CGOTR": _TRANSFER_NOTE,
    "TYEM": _HOUSEHOLD_NOTE,
    "EENIC": _HOUSEHOLD_NOTE,
    "HHDI_ADDFACTOR": _HOUSEHOLD_NOTE,
    "VREC": (
        "Receipts reach PSCR and CGNB one for one. GDP moves only through "
        "profits: with nominal GDP pinned (the default) the tax lands on operating "
        "surplus, and households lose the quasi-corporation withdrawals "
        "(WYQC, l.641) that scale with profits. CPI is exogenous in the "
        "listing (l.314 commented out), so there is no price channel; the "
        "response is about a tenth of the OBR's figures: 0.33 for any tax "
        "in the first year (November 2023) and 0.35 for VAT (July 2015) (#60)."
    ),
    "TXFUEL": (
        "Receipts reach PSCR and CGNB one for one. GDP moves only through "
        "profits (operating surplus, then WYQC, l.641); CPI is exogenous, "
        "so there is no price channel (#60)."
    ),
    "NNSCTP": (
        "Corporation-tax receipts only: PSCR and CGNB move one for one and "
        "GDP by exactly zero. The corporation-tax GDP channel is the cost "
        "of capital: shock TCPRO with investment_closure=True."
    ),
    "R": (
        "Consumption and household interest flows only (corporate interest "
        "and the cost of capital do not respond; see cost_of_capital_channel). "
        "Investment, sterling, house prices and gilt yields have no rate "
        "term, so the peak GDP response is a fraction of the Bank of "
        "England's -0.2% to -0.35% (see docs/monetary_conditioning.md)."
    ),
}

_DEAD_UNDER_DEMAND_CLOSURE = {
    "CGIPS": "central government investment (nominal)",
    "LAIPS": "local authority investment (nominal)",
    "GGIPS": "general government investment (nominal)",
}


# THE INVESTMENT CLOSURE'S SHOCK DEVIATION NOW HAS A STEADY STATE.
#
# Until 2026-08 it did not: the deviation compounded at 1.21-1.27x per quarter
# for all 25 quarters measured (|delta_IF| for a sustained +5pp TCPRO rise:
# GBP 1.0bn at q8, 2.9bn at q12, 43.4bn at q25) and run_reform warned on every
# run. The cause was NOT the missing MSGVA feedback, as this file previously
# claimed: with MSGVA frozen, the published equation's own error-correction
# term -0.0418*(log(IBUSX(-1)) - log(KSTAR(-2))) (KMSXH cancels against KGAP)
# already gives the log-deviation a stable root converging to
# dlog(KSTAR) = -0.4*dlog(TAF). What destroyed it was the anchoring
# convention: LEVEL add-factors on a LOG-difference equation multiply the
# deviation by rho = 1 - af/level each quarter, and with the equation
# over-predicting by 20-27% a quarter (af/level in [-0.27, -0.18]), rho was
# 1.18-1.28 — the measured compounding, reproduced to two decimal places.
# Anchoring in log space (_stabilise_investment_closure) removed the
# amplification; nothing else changed.
#
# Measured after the fix (sustained +5pp TCPRO, 2025Q1 start, current
# DB/DP/DV estimates): |delta_IF| GBP 0.24bn at q8, 0.38bn at q12, 0.68bn at
# q25, converging monotonically from below towards the analytic plateau
# IBUSX*(1-exp(dlog KSTAR)) ~ GBP 0.95bn/q with quarter-on-quarter growth
# falling 1.90 -> 1.023 by q25 and never rising. The error-correction root is
# slow (~0.958/quarter, half-life ~17 quarters), so the 12-quarter figure
# every published result uses is a partial response — ~40% of the plateau —
# and the attrs below say so. That is a statement about horizon choice, not
# about stability, hence no warning for it; the divergence warning is kept
# and fires only if the deviation ever overshoots its own steady-state target
# while still growing (the pre-fix signature).
# --- Monetary conditioning (#50) -------------------------------------------
# In the OBR's October 2025 listing, Bank Rate R reaches only the real-rate term
# in consumption (l.4) and the interest flows in household and corporate income
# (DIPHH l.623, DIPHHmf l.619, DIRHHf l.627, RIC l.576). Retail rates (RMORT,
# RDEP), gilt yields (RL), sterling (RX) and house prices (APH) have no
# equation: they are the OBR's conditioning assumptions, held at the EFO path
# unless the user moves them. ``monetary_conditioning=True`` moves those inputs
# with R, but ONLY where a pass-through coefficient has a citable source. It is
# a judgement overlay, like published_conventions, not model dynamics.
#
# Each entry: input -> (coefficient on the R shock in pp, source). Channels
# with no sourced coefficient are listed in MONETARY_CONDITIONING_OFF and are
# NOT moved; inventing a number for them would put a judgement in the model's
# mouth.
# Opt-in indirect-tax price pass-through (issue #60). The listing's CPI block
# is cost-push: RPCOST (l.270) carries indirect taxes as (BPAPS/GVA)/TXRATEBASE
# at weight 11.56, and so do the cost indices it averages, SCOST (3.52), CCOST
# (0.51) and UTCOST (2.90), which are markup-free identities (l.264-l.268).
# Solving those three with PPIY held (it is exogenous in the shipped template)
# gives a total weight of 13.84 on the tax term. CPIX = RPCOST * MKR * base
# (l.288), and the commented-out l.314 makes CPI a (1-W1, W1) geometric mean of
# CPIX and rents, W1 = 0.084 (commented constant). The shipped listing instead
# solves the markup MKR as the residual of an exogenous CPI (the "indirect T2
# fix", l.284), so a VAT rise squeezes margins and prices do not move.
# price_passthrough=True switches the other way for the shock only: MKR held at
# baseline, l.314 and l.270 applied in deviation form,
#   dlog CPI = (1 - W1) * 0.1384 * dlog(BPAPS / GVA)   (shocked minus baseline).
# The levels cannot be evaluated (SCOST, CCOST, UTCOST and the bases are
# unpublished, see KNOWN_NONFINITE_EQUATIONS), so the weights stand in for
# shares, which holds when each component ratio is near its base: on the
# repo's data the 2025 tax ratio against its 2009 base is 1.59 and CPI's is
# 1.60 (RPCOST itself is unpublished, so CPI proxies it); the tax ratio drifts
# to about 1.75 by 2028.
PRICE_PASSTHROUGH_W1 = 0.084
PRICE_PASSTHROUGH_TAX_WEIGHT = 0.1384
PRICE_PASSTHROUGH_ELASTICITY = (1 - PRICE_PASSTHROUGH_W1) * PRICE_PASSTHROUGH_TAX_WEIGHT
PRICE_PASSTHROUGH_VARS = frozenset({"VREC", "TXFUEL"})
PRICE_PASSTHROUGH_PASSES = 3
PRICE_PASSTHROUGH_NOTE = (
    "Judgement overlay, not the shipped listing: the indirect-tax rise is "
    "passed into CPI (and so PCE and real household income) through the "
    "listing's own cost-push weights (RPCOST l.270 with SCOST/CCOST/UTCOST, "
    "total tax weight 13.84; CPI from the commented-out l.314, W1 = 0.084), "
    "with the retail markup MKR held at baseline. The shipped listing does "
    "the opposite (CPI exogenous, MKR the residual, l.284). Holding MKR means "
    "full and immediate pass-through of the cost change. Weights stand in for "
    "unpublished shares (linearised at base). The GDP deflator PGDP stays at "
    "its EFO path under the nominal-GDP pin. Nothing in the published "
    "equations makes the consumption response fade, so later quarters can "
    "exceed the OBR's tapering figures: 0.33 for any tax in the first year "
    "(November 2023) and 0.35 for VAT (July 2015)."
)

MONETARY_CONDITIONING = {
    "RMORT": (
        0.9,
        "OBR model code (Oct 2025) l.623: DIPHH = (LHP(-1)+OLPE(-1))*"
        "((1+(0.9*R+0.2)/100)^0.25-1), i.e. the OBR's own effective rate on "
        "the household loan stock moves 0.9pp per 1pp of Bank Rate, in the "
        "same quarter. This is the OBR's modelling assumption for the "
        "effective rate on the loan stock, not a BoE estimate of new-mortgage "
        "pass-through. Applied to RMORT so the mortgage spread term DIPHHmf "
        "l.619 (RMORT-R) agrees with it.",
    ),
}
MONETARY_CONDITIONING_OFF = {
    "RDEP": (
        "No point estimate: BoE (Saunders speech, Mar 2019) reports sight-deposit "
        "pass-through of over 80% on average in earlier tightening cycles but "
        "around 40% in 2017-18, a range too wide to pick from. RDEP reaches "
        "deposit FISIM (DIRHHf l.627) and deposit holdings (l.779), not HHDI "
        "directly; round 3 measured it as a minor channel."
    ),
    "RL": (
        "No sourced Bank Rate -> 20-year gilt yield coefficient in BoE/OBR "
        "documentation found."
    ),
    "RX": (
        "No sourced coefficient; and X, M have no equation, so sterling cannot "
        "move trade volumes in this model (it only moves PXNOG/PMNOG prices)."
    ),
    "APH": "No sourced Bank Rate -> house price coefficient in BoE/OBR documentation found.",
}
MONETARY_CONDITIONING_SCOPE_NOTE = (
    "CPI and unemployment do not respond to Bank Rate in this model by design: "
    "the OBR's CPI identity (l.314) and PGDP (l.713) are commented out, so CPI "
    "and PGDP are exogenous, and LFSUR (l.165) has no demand or rate term. Any "
    "inflation or labour-market response must come from outside the model."
)
# The note above describes the default run. With employment_response=True a
# Bank Rate shock does move unemployment (measured 22 Nov 2026: +1 point held
# for four quarters from 2025Q1 gives -8.1 thousand jobs and +0.022pp on
# LFSUR at the peak, quarter 6), so that run must not carry it unqualified.
MONETARY_CONDITIONING_SCOPE_NOTE_EMPLOYMENT_OVERLAY = (
    " This run has employment_response=True, so unemployment does move here: "
    "the overlay passes the change in market sector employment (l.145) to "
    "total employment. That is the overlay's assumed bridge, not a term in "
    "l.165, and CPI still does not respond."
)


def bank_rate_scope_note(employment_response: bool = False) -> str:
    """The inflation/unemployment note for a Bank Rate run.

    The default text says unemployment does not respond. That is false when
    the employment overlay is on, so the note says so for that run.
    """
    if employment_response:
        return (
            MONETARY_CONDITIONING_SCOPE_NOTE
            + MONETARY_CONDITIONING_SCOPE_NOTE_EMPLOYMENT_OVERLAY
        )
    return MONETARY_CONDITIONING_SCOPE_NOTE


# R -> RIC -> CDEBT -> RWACC -> COCU -> COC -> KSTAR: the chain is broken at
# RIC, which is NaN over the solve window (no history), and again at COCU.
# COCU's published equation (l.68) needs DELTA, DEBTW (via RWACC l.64) and NDIV
# (via CEQUITY l.62), none of which the OBR publishes (variables workbook rows
# 31, 32, 36: "No Equation", "Exogenous", no codes), so COCU is held at its
# declared seed (full_solver.UNPUBLISHED_COST_OF_CAPITAL_SEEDS) and COC moves
# only through TAF (corporation tax). The deviation of COCU after a d(RIC) is
# DEBTW*d(RIC)/(DELTA+RWACC) — both factors unpublished — so it is not closed
# here; every Bank Rate run is labelled instead (see run_reform).
COST_OF_CAPITAL_RATE_CHANNEL_NOTE = (
    "Bank Rate does not reach corporate interest or business investment. RIC "
    "(l.576), CDEBT (l.60) and RWACC (l.64) are NaN over the solve window in "
    "both closures (l.576 is error-correcting in RIC(-1) and has no starting "
    "value; cause not yet traced), so R reaches neither "
    "the corporate interest flows (DIPIC, DIRIC) nor the cost of capital; and "
    "COCU (l.68) is a fixed seed because DELTA, DEBTW and NDIV are "
    "unpublished. COC, KSTAR and IBUSX do not respond to R even under "
    "investment_closure=True. In the OBR's own working file the investment "
    "equation (l.92) is commented out as well."
)

_INVESTMENT_CLOSURE_CREDIBLE_QUARTERS = 12
# Quarter-on-quarter growth of |delta_IF| above which the tail has not yet
# settled. A converging error-correction response approaches 1.0 from above;
# combined with target overshoot (which a stable path cannot produce under a
# sustained shock) growth above this threshold marks genuine divergence.
_INVESTMENT_CLOSURE_COMPOUNDING_QOQ = 1.05
# |dlog(IBUSX)| may exceed |dlog(KSTAR)| transiently after a shock is
# switched off (the target collapses to ~0 faster than the slow root decays),
# so overshoot alone is not divergence; overshoot by more than this factor
# WHILE the deviation is still compounding is.
_INVESTMENT_CLOSURE_OVERSHOOT_TOL = 1.10


def _apply_household_costing(solver, shock, start: str, periods: int) -> None:
    """Apply an externally costed household reform to disposable income.

    ``shock`` is the static budgetary impact in £m per quarter using the fiscal
    convention: positive means revenue raised. Revenue raised reduces household
    disposable income, hence the minus sign on the HHDI level add-factor.
    """
    values = shock_path(shock, periods)
    start_t = solver.period_idx(start)
    if "HHDI" not in solver.eq_for_var:
        raise RuntimeError(
            "HHDI_ADDFACTOR requires the endogenous HHDI identity, but HHDI "
            "has no live equation in this model closure"
        )
    for offset, costing in enumerate(values):
        t = start_t + offset
        if t < len(solver.data):
            key = ("HHDI", t)
            solver.add_factors[key] = solver.add_factors.get(key, 0.0) - costing
    solver._shock_active = True


def _ensure_ibusx_inputs(solver):
    """Ensure inputs to the reconstructed IBUSX equation exist on the solver.

    CBIUD (a business-investment uncertainty differential) is referenced only by
    the reconstructed dlog(IBUSX) equation, so it is never seen by the solver's
    missing-variable initialisation and is absent from the EFO data. Default it
    to zero: it is neutral and cancels between the baseline and shocked runs, so
    it does not distort the corporation-tax differential.
    """
    if "CBIUD" not in solver.data.columns:
        # (May emit a benign pandas fragmentation PerformanceWarning, as
        # elsewhere in the solver; harmless for a single added column.)
        solver.data["CBIUD"] = 0.0


# Gauss-Seidel iteration cap for investment-closure solves (see
# _stabilise_investment_closure). 25 fully settles the corporation-tax ->
# investment response while cutting the irrelevant slow-converging tail.
_IC_MAX_ITER = 25


def _stabilise_investment_closure(baseline, start: str, end: str):
    """Tame the investment-closure instability (Option 1 fix).

    The reconstructed dlog(IBUSX) equation is faithful to the OBR source, but as
    an active closure on this data-starved model it sits inside an explosive
    accelerator loop and diverges even with no shock:

        IBUSX -> IF -> GDPM -> MSGVA (= GDPM - BPA - GGVA) -> back into dlog(IBUSX)
        via both 1.00573*dlog(MSGVA(-1)) and the KSTAR target (KSTAR ~ MSGVA).

    Here the market-sector supply block that would discipline MSGVA is not
    populated (see docs/history/stage1c_data_scope.md), so MSGVA is a ~1:1 mirror of
    investment-driven demand and the closed loop's eigenvalue exceeds 1 (the raw
    baseline runs IBUSX ~86,000 -> ~522,000 over 2025Q1-2027Q4 under the
    nominal-GDP pin, ~586,000 under the published closure; ~94,000 ->
    ~8,000,000 before the bracket fix, #59). Two coupled
    defects: (a) that spurious accelerator feedback, and (b) a mis-scaled KSTAR
    level (desired capital ~=GBP 12.5tn vs a capital stock ~=GBP 2.5tn, because
    MSGVA/COC/deflators are off the OBR's calibrated scale), which puts the
    error-correction target ~=GBP 13tn instead of the published ~GBP 77.5bn.

    Fix (confined to the investment closure):
      1. Break the accelerator by decoupling MSGVA from the IBUSX feedback: hold
         it at a reference path taken from a tracking solve in which IBUSX is
         pinned to its OBR published values (so demand, and hence MSGVA, is not
         driven by the diverging investment). With MSGVA frozen the equation is
         dynamically stable, and the corporation-tax channel survives intact
         because KSTAR still responds to COC (TCPRO -> TAF -> COC -> KSTAR).
      2. Re-centre the level by anchoring dlog(IBUSX) to the OBR published path
         with held add-factors in LOG space (the EViews convention for a
         log-difference equation — see the block below for why the level
         convention used before 2026-08 destroyed the deviation's steady
         state). Applied identically in the baseline and every shocked clone,
         they cancel in the delta and only fix the shared level.

    Mutates ``baseline`` in place (freezes MSGVA, PIF and PIRHH; sets
    ``log_add_factors``). The
    reference MSGVA and add-factors are held constant across the base/shock pair,
    so the reported delta isolates the cost-of-capital response. This is a
    stop-gap for the missing supply-side calibration, not a substitute for it:
    when the market-sector block is populated, the frozen reference should be
    replaced by the genuine endogenous MSGVA.
    """
    # Cap Gauss-Seidel iterations for every solve off this baseline (the
    # tracking pass and, via clone(), the baseline and shocked runs). With the
    # investment closure the only variable still moving after ~20 iterations is
    # NAOTAROW (rest-of-world national accounts): it converges slowly but is off
    # the corporation-tax -> investment chain, so grinding it to tol spends ~50
    # extra iterations/period without moving the investment response (which is
    # settled to within ~1% by iteration 25). This tail is the dominant cost of
    # the closure; capping it cuts each solve from ~6.5s to ~2.7s locally.
    baseline.max_iter = _IC_MAX_ITER

    t0, t1 = baseline.period_idx(start), baseline.period_idx(end)
    actual_ibusx = baseline.baseline["IBUSX"].copy()  # OBR published path

    # --- Tracking pass: pin IBUSX to the published path, solve the rest. ---
    trk = baseline.clone()
    trk.make_exogenous("IBUSX")
    for t in range(t0, t1 + 1):
        trk._set("IBUSX", t, actual_ibusx.iloc[t])
    if getattr(baseline, "anchor_residuals", False):
        # Anchored template: track around the anchored baseline, so the frozen
        # MSGVA/PIF/PIRHH references and the IBUSX add-factors below are taken
        # from the path reforms are scored against. HHDI is held at its
        # published value here (as baseline.build does); the template's own
        # HHDI anchor is fitted afterwards (_anchor_published_levels).
        trk.make_exogenous("HHDI")
    trk._shock_active = True
    trk.solve(start, end)
    msgva_ref = trk.data["MSGVA"].copy()

    # Held add-factors, in LOG space: actual dlog minus predicted dlog, the
    # EViews convention for add-factoring a log-difference equation (applied
    # in solve_period as new_val * exp(af)). This choice, not a nicety, is
    # what gives the closure a steady state in deviation space. Until 2026-08
    # the anchor was a LEVEL add-factor (actual - predicted level); because
    # the reconstructed equation persistently over-predicts IBUSX by ~20-25%
    # a quarter on this data-starved model (~8-17% since the bracket fix,
    # #59), those add-factors were ~ -0.2 to -0.27 of the level, and a level add-factor af turns the base-vs-shock
    # deviation recursion into exp(x_t) = rho*exp(x_{t-1}+delta) + (1-rho)
    # with rho = 1 - af/level ~ 1.18-1.28 — measured deviation compounding of
    # 1.21-1.27x per quarter, which exactly matched the divergence this
    # closure used to warn about. In log space the recursion is
    # x_t = x_{t-1} + delta_t and the published equation's own -0.0418
    # error-correction term (log(IBUSX(-1)) - log(KSTAR(-2)), once KGAP's
    # KMSXH cancels) gives the deviation a stable root: x converges to
    # dlog(KSTAR) = -0.4*dlog(TAF), a genuine steady state.
    log_add_factors = {}
    for t in range(t0, t1 + 1):
        pred_dlog = trk._evaluate(IBUSX_EQ.python_expr, trk._build_context(t))
        prev = actual_ibusx.iloc[t - 1]
        actual = actual_ibusx.iloc[t]
        if np.isfinite(pred_dlog) and prev > 0 and actual > 0:
            log_add_factors[("IBUSX", t)] = np.log(actual) - np.log(prev) - pred_dlog

    # --- Apply to the baseline: freeze the leak paths, hold the IBUSX
    # add-factors. MSGVA breaks the spurious accelerator (above). PIF and
    # PIRHH close two demand-side leaks exposed by the March 2026 re-anchor
    # (invariant test_corp_tax_rise_lowers_investment caught them): PIF's
    # shock response compounds through GGIDEF/GGIDEF(-1) = PIF/PIF(-1), so a
    # sub-percent investment-deflator dip snowballs into a double-digit
    # GGIDEF collapse that inflates real GGI (= 100*GGIPS/GGIDEF, nominal
    # GGIPS exogenous) by ~GBP 3.5bn/q; and PIRHH (household property
    # income) carries an uncalibrated ~receipts-sized response straight
    # into HHDI -> CONS. Neither is part of the cost-of-capital channel
    # this closure exists to expose; both are held at the tracking-pass
    # reference, identically in baseline and shocked clones, so they cancel
    # in the delta. Same stop-gap status as the MSGVA freeze: replace when
    # the market-sector supply and price blocks are calibrated
    # (docs/history/stage1c_data_scope.md).
    freeze_refs = {
        "MSGVA": msgva_ref,
        "PIF": trk.data["PIF"].copy(),
        "PIRHH": trk.data["PIRHH"].copy(),
    }
    for var, ref in freeze_refs.items():
        window = ref.iloc[t0 : t1 + 1]
        if not np.isfinite(window).all():
            raise RuntimeError(
                f"tracking pass produced non-finite {var} over the solve "
                "window; refusing to freeze the closure to a broken "
                "reference (inspect the EFO ingestion)"
            )
        baseline.make_exogenous(var)
        for t in range(t0, t1 + 1):
            baseline._set(var, t, ref.iloc[t])
    # Merge rather than assign: FullOBRSolver's own structural anchors (the
    # OSHH level add-factor) live in the additive dict and must survive.
    baseline.log_add_factors.update(log_add_factors)


# Published EFO aggregates computed by LEVEL identities in the reform template.
# The anchoring residuals reach only behavioural equations, so these get a held
# level add-factor instead (_anchor_published_levels). HHDI is live in every
# reform template; IF only under the investment closure (IF_EQ).
_ANCHORED_LEVEL_IDENTITIES = ("HHDI", "IF", "PMSGVA")
_MARKET_DLOG = ("EMS", "PSAVEI")


def _anchor_published_levels(template, start: str, end: str) -> None:
    """Fit level identities and market labour equations jointly on the data path.

    The anchoring residuals only reach behavioural (dlog/d/ratio) equations.
    HHDI (and IF, under the investment closure) are level identities with no
    residual. The standalone anchored baseline (baseline.build) pins HHDI by
    deleting its equation; a reform template cannot — the household-costing
    instrument (HHDI_ADDFACTOR) works through the live identity, and the
    investment closure needs IF live to carry the investment response to
    GDP — so the same anchor is imposed as a held LEVEL add-factor, the
    device already used for OSHH:

        af_t = X_EFO_t - RHS_X_t(anchored solution with X held at EFO)

    With af_t added, X = EFO is a fixed point of the template's own solve,
    i.e. the template reproduces the anchored path with X endogenous. Both
    identities are plain sums of flows, so an additive add-factor drops out
    of every base-vs-shock delta exactly: it re-levels and nothing else. The
    household-costing instrument adds to the same HHDI key (``+=``), so the
    two compose.

    Fit EMS and PSAVEI in log changes with PMSGVA held alongside them.
    Only the factors change. The fitting solve runs on a clone, so
    the cached template stays unsolved.
    """
    targets = [
        v
        for v in (*_ANCHORED_LEVEL_IDENTITIES, *_MARKET_DLOG)
        if v in template.eq_for_var
    ]
    # Local authority net borrowing, when the template runs l.526 without its
    # unpublished term (_restore_la_borrowing_identity). Its reference is the
    # databank path, which the listing's own (dropped) identity left in place.
    if template.eq_for_var.get("LANB") is LANB_EQ:
        targets.append("LANB")
    if not targets:
        return
    t0, t1 = template.period_idx(start), template.period_idx(end)
    fit = template.clone()
    for var in targets:
        fit.make_exogenous(var)
    fit.solve(start, end)
    for var in targets:
        eq = template.eq_for_var[var]
        for t in range(t0, t1 + 1):
            published = template.baseline.iloc[t][var]
            rhs = fit._evaluate(eq.python_expr, fit._build_context(t))
            if not (np.isfinite(published) and np.isfinite(rhs)):
                raise RuntimeError(
                    f"cannot anchor {var} at {template.index[t]}: published "
                    f"{published}, identity {rhs}. Refusing to score reforms "
                    "around a partly anchored baseline."
                )
            key = (var, t)
            if var in _MARKET_DLOG:
                # Replace any frozen residual (PSAVEI). EMS has a date dummy
                # and is excluded from the solver's general residual pass.
                lag = fit._lag(var, 1, t)
                if not (published > 0 and np.isfinite(lag) and lag > 0):
                    raise RuntimeError(
                        f"cannot anchor dlog({var}) at {template.index[t]}"
                    )
                template.anchor_terms.pop(key, None)
                template.log_add_factors[key] = np.log(published / lag) - rhs
                continue
            template.add_factors[key] = template.add_factors.get(key, 0.0) + (
                published - rhs
            )


def _restore_la_borrowing_identity(template, start: str, end: str) -> bool:
    """Run the local authority net borrowing identity (l.526) in a template.

    Swaps the listing's LANB identity, which the solver drops because KGLAPC
    has no data, for the same line without that term (LANB_EQ). The level
    add-factor that keeps the baseline on the LANB data path is fitted later
    by _anchor_published_levels. Returns False, and leaves the template as it
    was, when LANB or any remaining term is missing or non-finite over the
    window (before 1996 for local authority procurement): the identity would
    drop again and there would be nothing to anchor.
    """
    return _restore_borrowing_identity(template, start, end, LANB_EQ, LANB_TERMS)


def _restore_borrowing_identity(template, start, end, equation, terms):
    """Restore only if the target and every remaining input are available."""
    var = equation.lhs.strip()
    t0, t1 = template.period_idx(start), template.period_idx(end)
    for col in (var, *terms):
        if col not in template.data.columns:
            return False
        window = template.data[col].iloc[t0 : t1 + 1].to_numpy(dtype=float)
        if not np.isfinite(window).all():
            return False
    template.swap_closure(var, equation)
    return True


# Cache of stabilised, unsolved reform templates keyed by structure
# (var, start, end, investment_closure) — NOT the shock size. Building the
# solver (~15s) and, for the investment closure, running the tracking pass
# (~3s) depend only on that structure, so they are done once and every scenario
# clones the pristine template. The template is never solved or shocked in
# place, so clones stay deterministic and independent.
_REFORM_TEMPLATE_CACHE = {}


def _build_reform_template(var, start, end, investment_closure, nominal_gdp_pin=None):
    """Build (and cache) the stabilised, unsolved baseline template.

    The baseline and shocked runs must be structurally identical (same closures,
    same exogenous instrument, same starting data, same stabilisation) so the
    delta isolates the shock — hence a single shared template that both clone.
    """
    nominal_gdp_pin = resolve_nominal_gdp_pin(nominal_gdp_pin, investment_closure)
    key = (var, start, end, investment_closure, nominal_gdp_pin)
    cached = _REFORM_TEMPLATE_CACHE.get(key)
    if cached is not None:
        return cached

    baseline = FullOBRSolver(verbose=False)
    baseline.swap_closure("DINV", GDPM_EQ)
    if nominal_gdp_pin:
        apply_nominal_gdp_pin(baseline)
    if investment_closure:
        _ensure_ibusx_inputs(baseline)
        baseline.swap_closure("IBUSX", IBUSX_EQ)
        baseline.swap_closure("IBUS", IBUS_EQ)
        # IF has no live equation in the published model (both IF identities
        # are commented out), so IF_EQ is a pure addition. Guard against a
        # second live IF equation ever coexisting: remove any existing one
        # before adding (swap on "IF" is a no-op removal when none exists).
        assert "IF" not in baseline.eq_for_var, (
            "Model already has a live IF equation; adding IF_EQ would create "
            "two competing IF equations."
        )
        baseline.swap_closure("IF", IF_EQ)
    # Before make_exogenous: a shock to LANB itself still removes the identity.
    _restore_la_borrowing_identity(baseline, start, end)
    if _restore_borrowing_identity(baseline, start, end, PCNB_EQ, PCNB_TERMS):
        # swap_closure appends PCNB. Keep its copy (l.534) immediately
        # after it so PCNBCY never reads the previous iteration's balance.
        baseline.swap_closure("PCNBCY", baseline.eq_for_var["PCNBCY"])
        if var == "DIPCOP":
            # Interest changes NAFCO through PSNBCY. Its relative stopping
            # error can otherwise leave different amounts of numerical noise
            # in the two GDP paths despite no transmission to activity.
            baseline.solve_tol = 1e-9
    if var != HOUSEHOLD_COSTING_VAR:
        baseline.make_exogenous(var)
    # Score around the ANCHORED baseline: the anchoring residuals apply in the
    # baseline and every shocked clone alike (freeze_anchoring), so they
    # recentre the shared level onto the EFO and cancel in the delta. Before
    # this, _shock_active=True below also switched the residuals off, and
    # every reform was scored around the free-running model (GDP ~4.3% and
    # consumption ~7.3% off the EFO path).
    baseline.freeze_anchoring()
    if investment_closure:
        # Stabilise the reconstructed dlog(IBUSX) closure (breaks the spurious
        # MSGVA accelerator and anchors the level to the OBR path) before the
        # baseline/shock split, so both runs share the identical stabilisation.
        _stabilise_investment_closure(baseline, start, end)
    _anchor_published_levels(baseline, start, end)
    # IPCPS depends on investment prices. Under the investment closure the
    # iteration cap also leaves a small gap in LANB after releasing the
    # market equations. Fit both balances on the live scoring baseline.
    balances = []
    if baseline.eq_for_var.get("PCNB") is PCNB_EQ:
        balances.append("PCNB")
    if investment_closure and baseline.eq_for_var.get("LANB") is LANB_EQ:
        balances.append("LANB")
    if balances:
        live = baseline.clone()
        live.solve(start, end)
        for balance in balances:
            for t in range(baseline.period_idx(start), baseline.period_idx(end) + 1):
                gap = baseline.baseline[balance].iloc[t] - live.data[balance].iloc[t]
                if not np.isfinite(gap) or balance in live.last_solve_report["dropped"]:
                    raise RuntimeError(
                        f"cannot anchor {balance} at {baseline.index[t]}"
                    )
                key = (balance, t)
                baseline.add_factors[key] = baseline.add_factors.get(key, 0) + gap
    # Base-vs-shock pair mode. It no longer disables the residuals (they are
    # frozen above); it marks that the template's data must not be re-fitted.
    baseline._shock_active = True

    _REFORM_TEMPLATE_CACHE[key] = baseline
    return baseline


def _label_investment_closure_divergence(
    out: pd.DataFrame, dlog_ibusx_end: float, dlog_kstar_end: float
) -> None:
    """Label an investment-closure result with its convergence diagnostics.

    Since the 2026-08 log-anchoring fix the deviation converges: under a
    sustained shock |dlog(IBUSX)| approaches its steady-state target
    |dlog(KSTAR)| from below with quarter-on-quarter growth falling towards
    1.0 (see the measured path at ``_INVESTMENT_CLOSURE_CREDIBLE_QUARTERS``).
    The attrs report where on that path the horizon-end figure sits, because
    the error-correction root is slow (~0.958/quarter): a 12-quarter figure is
    ~40% of the plateau, which a caller quoting it should know — that is
    horizon information, not an instability, so it is recorded without a
    warning.

    The divergence warning is retained as a tripwire and fires only on the
    pre-fix signature — the deviation OVERSHOOTING its own steady-state target
    while still compounding — which a stable error-correction path cannot
    produce under a sustained shock. If it fires again, the deviation dynamics
    have genuinely broken (e.g. the anchoring convention regressed); do not
    quote magnitudes from such a run.
    """
    d = out["delta_if_m"].abs().to_numpy(dtype=float)
    tail_growth = None
    if len(d) >= 2 and np.isfinite(d[-1]) and np.isfinite(d[-2]) and d[-2] > 1e-9:
        tail_growth = float(d[-1] / d[-2])
    out.attrs["investment_closure_quarters"] = len(out)
    out.attrs["investment_closure_reference_quarters"] = (
        _INVESTMENT_CLOSURE_CREDIBLE_QUARTERS
    )
    out.attrs["investment_closure_tail_qoq_growth"] = tail_growth
    # Steady-state target of the deviation (dlog KSTAR = -0.4*dlog TAF under a
    # sustained shock) and the fraction of it attained at the horizon end.
    out.attrs["investment_closure_deviation_dlog"] = dlog_ibusx_end
    out.attrs["investment_closure_deviation_target_dlog"] = dlog_kstar_end
    plateau_fraction = None
    if np.isfinite(dlog_ibusx_end) and abs(dlog_kstar_end) > 1e-12:
        plateau_fraction = float(dlog_ibusx_end / dlog_kstar_end)
    out.attrs["investment_closure_plateau_fraction"] = plateau_fraction

    overshoot = (
        plateau_fraction is not None
        and plateau_fraction > _INVESTMENT_CLOSURE_OVERSHOOT_TOL
    )
    compounding = (
        tail_growth is not None and tail_growth > _INVESTMENT_CLOSURE_COMPOUNDING_QOQ
    )
    diverging = overshoot and compounding
    out.attrs["investment_closure_diverging"] = diverging
    if diverging:
        msg = (
            "Investment-closure result does not converge: |dlog(IBUSX)| is "
            f"{plateau_fraction:.2f}x its steady-state target |dlog(KSTAR)| "
            f"and still growing {tail_growth:.2f}x per quarter at the horizon "
            "end. A stable error-correction deviation cannot overshoot its "
            "own target under a sustained shock, so the deviation dynamics "
            "are broken (this is the signature of the pre-2026-08 level "
            "add-factor amplification). Read the sign and the direction, not "
            "the magnitude, and do not extrapolate the path."
        )
        out.attrs["investment_closure_warning"] = msg
        warnings.warn(msg, stacklevel=3)


# Imposing a published convention (see _impose_published_convention): the
# reported GDP delta must be within this many £m of multiplier x shock in every
# quarter, and the add-factor is corrected for at most this many solves.
# Measured under the nominal-GDP pin: the first solve misses by about 1.4% of
# the add-factor (£7m on a £1.25bn CGG shock), the second by about 1.4% of
# that. Six leaves a wide margin and bounds the cost.
_CONVENTION_TOL_M = 0.5
_CONVENTION_MAX_PASSES = 6


def _impose_published_convention(
    template,
    baseline_data,
    raw_shocked_data,
    convention,
    var,
    shock,
    start: str,
    end: str,
    periods: int,
    t_start: int,
    t_end: int,
    nominal_consistent: bool = False,
    table: str = DEFAULT_TABLE,
):
    """Impose the OBR's published multiplier convention as a GDPM add-factor path.

    Returns ``(shocked_data, detail)`` where ``shocked_data`` is the solved
    data of a third run — the shock plus add-factors on the GDPM identity that
    move the reported GDP delta onto the convention's path — and ``detail`` is
    the metadata run_reform records in ``df.attrs``.

    WHAT THIS PROVES AND CANNOT PROVE. The resulting delta_gdp path proves
    only that ``published multiplier x shock`` was imposed successfully; it is
    the OBR's judgement re-applied, not a model response, and it carries no
    information about this model's dynamics (the raw solve already measured
    those: 1.0-flat identity passthrough for CGG, exactly zero for
    CGIPS/LAIPS/GGIPS).

    Mechanics, and why add-factors rather than post-hoc arithmetic: add-factors
    are the OBR's own device for imposing judgement on a model solve, and this
    repo already uses them (solver.add_factors). Everywhere else they are
    applied to the baseline AND every shocked clone alike so they cancel in the
    delta; here they are applied to the shocked run ONLY, deliberately, so they
    do NOT cancel — the non-cancelling difference IS the convention. The
    add-factor for each quarter starts at (convention target - measured raw
    delta) and is then corrected until the imposed run lands on the target,
    including the removal of the small GDP fall that a dead CGIPS shock
    leaves in the raw run (a side effect of holding IF; it is part of what is
    being overridden).

    Why the correction passes. The one-shot add-factor is exact only when the
    GDPM add-factor has no feedback onto GDPM. That holds under the published
    closure (l.688), where real GDP reaches nothing behavioural. Under the
    nominal-GDP pin (the OBR's commented-out l.690, GDPMPS = PGDP*GDPM/100)
    it does not: real GDP sets nominal GDP, the income side books the change
    in profits, part of it reaches household income (OSHH -> HHDI) and
    consumption responds through the RHHDI terms of dlog(CONS) (l.4), which
    is itself a component of GDPM. Each £1 of add-factor therefore moved GDP
    by about £1.014, and a one-shot imposition delivered 0.594 where the
    convention then in use says 0.6 (#54). The add-factor is the fixed point of
    af <- af + (target - delta); the loop below iterates it until every
    quarter is within ``_CONVENTION_TOL_M`` of the target, and raises rather
    than report a multiplier it did not impose. Under the published closure
    there is no such feedback: the first solve misses only by stall residue
    (up to about £1.5m on a £1.25bn CGG shock, measured 11 Nov 2026), which
    one correction solve removes.

    Units: the OBR multipliers map real spending to real GDP. Nominal
    instruments (CGIPS/LAIPS/GGIPS, £m current prices) are converted to real
    £m with the baseline path of the deflator named in the convention entry
    before the multiplier is applied; CGG is already real.
    """
    values = shock_path(shock, periods)
    horizon = t_end - t_start + 1
    real_shock = []
    for q in range(horizon):
        s = values[q] if q < len(values) else 0.0
        if convention.deflator is not None and s != 0.0:
            defl = float(baseline_data.iloc[t_start + q][convention.deflator])
            if not np.isfinite(defl) or defl <= 0:
                raise RuntimeError(
                    f"baseline {convention.deflator} is {defl} at offset {q}; "
                    "cannot deflate the nominal shock to real terms, so the "
                    "published-convention path cannot be computed"
                )
            s = 100.0 * s / defl
        real_shock.append(float(s))
    target = target_gdp_delta(convention.channel, real_shock, table)

    base_gdp = [float(baseline_data.iloc[t_start + q]["GDPM"]) for q in range(horizon)]
    # First guess: (target - raw delta), exact when the add-factor has no
    # feedback onto GDPM (the published closure).
    add = [
        target[q] - (float(raw_shocked_data.iloc[t_start + q]["GDPM"]) - base_gdp[q])
        for q in range(horizon)
    ]
    passes = 0
    while True:
        passes += 1
        # A fresh clone each pass: every pass is the same solve from the same
        # start, differing only in the add-factor path.
        conv = template.clone()
        apply_spending_shock(
            conv, var, shock, start, periods, nominal_consistent=nominal_consistent
        )
        for q in range(horizon):
            key = ("GDPM", t_start + q)
            # += so the structural add-factors already on the template (e.g.
            # the OSHH anchor) are preserved, not clobbered.
            conv.add_factors[key] = conv.add_factors.get(key, 0.0) + add[q]
        conv.solve(start, end)
        miss = [
            target[q] - (float(conv.data.iloc[t_start + q]["GDPM"]) - base_gdp[q])
            for q in range(horizon)
        ]
        worst = max((abs(m) for m in miss), default=0.0)
        if not np.isfinite(worst):
            raise RuntimeError(
                "published-convention solve produced a non-finite GDPM; the "
                "convention cannot be imposed"
            )
        if worst <= _CONVENTION_TOL_M:
            break
        if passes >= _CONVENTION_MAX_PASSES:
            raise RuntimeError(
                f"published convention not imposed: after {passes} solves the "
                f"GDP delta is still £{worst:.2f}m from the convention path "
                f"(tolerance £{_CONVENTION_TOL_M}m). Refusing to report a "
                "multiplier the run does not deliver."
            )
        add = [a + m for a, m in zip(add, miss)]

    entry = TABLES[table][convention.channel]
    detail = {
        "instrument": var,
        "channel": convention.channel,
        "channel_label": entry.label,
        "table": table,
        "impact_multiplier": entry.impact,
        "multiplier_by_year": list(entry.by_year) if entry.by_year else None,
        "taper_quarters": TAPER_QUARTERS,
        "taper_shape": path_description(convention.channel, table),
        "source": entry.source,
        "deflator": convention.deflator,
        "real_shock_m": real_shock,
        "target_delta_gdp_m": target,
        # How the imposition landed: solves used (1 = the one-shot add-factor
        # was already on target, i.e. no feedback) and the largest remaining
        # distance from the convention path, £m.
        "imposition_solves": passes,
        "max_abs_miss_m": worst,
        # Per-quarter exit status of the imposed solve (None for a solver
        # double that reports nothing), so a reader can see whether the
        # reported path is a converged solve.
        "solver_exit_status": dict(
            (getattr(conv, "last_solve_report", None) or {}).get("exit_status", {})
        )
        or None,
    }
    return conv.data.copy(), detail


def published_impact_multipliers() -> dict:
    """The OBR's published impact multipliers, for ``df.attrs``.

    Read from ``PUBLISHED_MULTIPLIERS`` so the comparison figures attached to
    a result cannot drift from the encoded table. ``personal_tax_and_nics``
    is the key this attribute has always used for the table's
    ``income_tax_and_nics`` row; it is kept so existing callers still work.
    There is no corporation-tax entry because the table has no such row.
    """
    table = {key: row.impact for key, row in PUBLISHED_MULTIPLIERS.items()}
    table["personal_tax_and_nics"] = table.pop("income_tax_and_nics")
    return table


HOUSEHOLD_RATIO_BASIS_NOTE = (
    "delta_gdp_m is chained-volume (real) GDP; the household shock is "
    "current-price revenue. gdp_per_revenue_real = -delta_gdp_m / revenue "
    "mixes the two bases. The OBR's 0.3 income-tax multiplier (EFO July "
    "2015, Box 3.2) is like for like, so compare it with "
    "gdp_per_revenue_current_price = -delta_GDPMPS / revenue, which equals "
    "the real ratio times PGDP/100 (issue #63)."
)


def _attach_household_ratio_bases(out, revenue, delta_gdpmps, pgdp):
    """Attach GDP per pound of revenue on both bases (issue #63).

    ``revenue`` is the per-quarter shock path from the first reported quarter;
    quarters outside it (revenue 0) get None. ``delta_gdpmps`` and ``pgdp``
    are aligned with the rows of ``out``.
    """
    n = len(out)
    rev = [float(x) for x in revenue[:n]] + [0.0] * max(0, n - len(revenue))
    real, nominal = [], []
    for i in range(n):
        if rev[i] == 0.0:
            real.append(None)
            nominal.append(None)
            continue
        real.append(float(-out["delta_gdp_m"].iloc[i] / rev[i]))
        nominal.append(float(-delta_gdpmps[i] / rev[i]))
    out.attrs["delta_gdpmps_m"] = [float(x) for x in delta_gdpmps]
    out.attrs["gdp_deflator"] = [float(x) / 100.0 for x in pgdp]
    out.attrs["gdp_per_revenue_real"] = real
    out.attrs["gdp_per_revenue_current_price"] = nominal
    out.attrs["gdp_per_revenue_basis_note"] = HOUSEHOLD_RATIO_BASIS_NOTE


def _apply_price_passthrough(shocked, baseline_data, start, end, t_start, t_end):
    """Impose dlog CPI = PRICE_PASSTHROUGH_ELASTICITY * dlog(BPAPS/GVA) on the
    solved shocked run and re-solve, PRICE_PASSTHROUGH_PASSES times, so the CPI
    shift is consistent with the indirect-tax take it produces. Returns the
    final shocked data, its solve report and a detail dict for df.attrs."""
    j_cpi = shocked.data.columns.get_loc("CPI")
    window = slice(t_start, t_end + 1)
    base_cpi = baseline_data["CPI"].astype(float).to_numpy()
    base_ratio = (baseline_data["BPAPS"] / baseline_data["GVA"]).astype(float)
    dlog_prev = None
    changes = []
    for _ in range(PRICE_PASSTHROUGH_PASSES):
        ratio = (shocked.data["BPAPS"] / shocked.data["GVA"]).astype(float)
        dlog = np.zeros(len(shocked.data))
        dlog[window] = PRICE_PASSTHROUGH_ELASTICITY * (
            np.log(ratio.to_numpy()[window]) - np.log(base_ratio.to_numpy()[window])
        )
        if dlog_prev is not None:
            changes.append(float(np.max(np.abs(dlog[window] - dlog_prev[window]))))
        dlog_prev = dlog
        shocked.data.iloc[t_start : t_end + 1, j_cpi] = base_cpi[window] * np.exp(
            dlog[window]
        )
        shocked.solve(start, end)
    report = getattr(shocked, "last_solve_report", None)
    final_ratio = (shocked.data["BPAPS"] / shocked.data["GVA"]).astype(float)
    implied = PRICE_PASSTHROUGH_ELASTICITY * (
        np.log(final_ratio.to_numpy()[window]) - np.log(base_ratio.to_numpy()[window])
    )
    detail = {
        "elasticity": round(PRICE_PASSTHROUGH_ELASTICITY, 6),
        "tax_weight": PRICE_PASSTHROUGH_TAX_WEIGHT,
        "w1": PRICE_PASSTHROUGH_W1,
        "passes": PRICE_PASSTHROUGH_PASSES,
        "cpi_pct_delta": [round(100 * float(x), 4) for x in dlog_prev[window]],
        "max_change_last_pass": changes[-1] if changes else None,
        "residual_vs_final_take": float(np.max(np.abs(implied - dlog_prev[window]))),
    }
    return shocked.data.copy(), report, detail


# --- Nominal-consistent government-consumption shock -------------------------
# ``CGG`` is real government consumption. The listing has no live equation for
# its nominal counterpart: l.381 (CGGPS = pay + procurement + depreciation) is
# commented out, and the "indirect T2 fix" imposes the spending totals instead
# (CGP = CGGPSPSF - pay - ..., l.377; CGSUBP = PSCE - ..., l.504). A shock to
# CGG alone therefore raises real spending with nominal spending held, which
# (i) lowers the government deflator GGFCD = 100*CGGPS/CGG (l.383) by about
# 0.9 index points per GBP 1.25bn, (ii) leaves every borrowing aggregate
# exactly unchanged, and (iii) under the nominal-GDP pin pushes the nominal
# gap into the investment deflator (l.337), so measured business investment
# IBUSX moves by 16-24% of the shock with no investment response behind it.
#
# The nominal-consistent shock moves the three imposed nominal totals by the
# same cash amount, ``shock * CGGPS/CGG`` (the baseline deflator):
#   CGGPS     nominal government consumption (GDP expenditure side, l.681)
#   CGGPSPSF  its public-sector-finances counterpart -> procurement CGP (l.377)
#   PSCE      public sector current expenditure      -> PSCB (l.510), PSNB
# so GGFCD is unchanged, CGNB/GGNB/PSNBNSA/TME rise by the cash cost, and the
# IBUSX artefact disappears. Moving CGGPSPSF without PSCE is not enough: the
# subsidy residual CGSUBP (l.504) then falls one for one and borrowing is
# unchanged. This is accounting (the spending is paid for), not a behavioural
# fiscal response: receipts do not move in this model.
#
# The same residual catches every cash line of PSCE (#88). Central government
# social benefits CGSB and other current grants CGOTR are both terms of l.504,
# so a shock to either with PSCE held lowers subsidies one for one: borrowing
# does not move, BPAPS rises by the shock and profits fall by about 92% of it
# (measured 25 Nov 2026, +GBP 1bn a quarter: CGNB 0, CGSUBP -1,000, FYCPR
# -917 at q1). They are cash already, so their only leg is PSCE at the shock
# itself: then CGSUBP is unchanged and CGNB/PSNBNSA/TME rise by the shock.
#
# Three more groups follow the same pattern (26 Nov 2026, #88), each measured
# at +GBP 1bn a quarter under the default closure:
#
# - Local authority cash lines of l.504: benefits LASBHH, other transfers
#   LAOTRHH, net current grants abroad LANCGA and debt interest DILAPR. With
#   PSCE held, subsidies fell by 1,000, and because subsidies are a central
#   government line (CGTSUB in l.524) CGNB fell by 1,000: a local authority
#   spending rise reported as a central government saving. With the PSCE leg
#   subsidies and CGNB do not move and PSNBNSA rises by 1,000; LANB and GGNB
#   rise by 1,000 through the local authority identity (LANB_EQ above).
# - Local authority procurement LAPR. It is a term of both l.504 and the
#   procurement residual l.377 (CGP = CGGPSPSF - ... - LAPR - ...), so with
#   the consumption total CGGPSPSF held, central government procurement fell
#   by 1,000 and CGNB with it. Its legs are CGGPSPSF and PSCE. Real
#   government consumption CGG and its national accounts value CGGPS are not
#   moved: the leg is the cash cost only, and GDP does not respond.
# - Central government grants abroad. CGNCGA has a live equation, CGNCGA =
#   TROD (l.403), and TROD is also a transfer debit in the current account
#   (TRAND, l.485). TROD is therefore the instrument to shock: it moves
#   CGNCGA and the current balance CB (-1,000). CGNCGA shocked directly has
#   its equation removed and moves the fiscal side only. Both get a PSCE leg.
#
# Public investment is the same design one identity along. Public sector net
# investment PSNI is imposed (l.520 is commented out, "Changed to enable
# indirect T2 fix") and the listing's residual is central government
# inventories, DINVCG = PSNI - CGIPS - LAIPS - ... (l.33), a term of CGNB.
# DINVCG needs KGLAPC and ASSETSA, which are not published, so here it is
# dropped and nothing absorbs the shock: central government investment CGIPS
# +1,000 gave CGNB +1,000 and PSNBNSA 0 (PSNBNSA = -PSCB + PSNI, l.536),
# local authority investment LAIPS gave 0 everywhere. Their leg is PSNI at
# the shock: PSNBNSA and TME then rise by 1,000. PSNI stays an imposed total.
#
# The last group (24 Dec 2026, #100) is the other cash lines of l.504 that
# the listing also books in one sector's borrowing account, so that both
# identities agree on who pays: central government debt interest DICGOP and
# production subsidies CGSUBPR (l.524), local authority subsidies LATSUB
# (l.526), public corporations' debt interest DIPCOP (l.532, dropped for
# missing data, so only the public sector total shows it) and the two EU
# payments that ended in 2021, EUVAT and GNP4 (l.524). LATSUB is the sum of
# product and production subsidies, LASUBP + LASUBPR (l.391), and only those
# two reach companies (l.695, l.715): they are the instruments to shock.
# LINES_WITHOUT_LEG below says why the remaining lines have none.
NOMINAL_SPENDING_LEGS = {
    "CGG": ("CGGPS", "CGGPSPSF", "PSCE"),
    "CGSB": ("PSCE",),
    "CGOTR": ("PSCE",),
    "LASBHH": ("PSCE",),
    "LAOTRHH": ("PSCE",),
    "LANCGA": ("PSCE",),
    "DILAPR": ("PSCE",),
    "LAPR": ("CGGPSPSF", "PSCE"),
    "CGNCGA": ("PSCE",),
    "TROD": ("PSCE",),
    "DICGOP": ("PSCE",),
    "DIPCOP": ("PSCE",),
    "LATSUB": ("PSCE",),
    "LASUBP": ("PSCE",),
    "LASUBPR": ("PSCE",),
    "CGSUBPR": ("PSCE",),
    "EUVAT": ("PSCE",),
    "GNP4": ("PSCE",),
    "CGIPS": ("PSNI",),
    "LAIPS": ("PSNI",),
}
# Instruments that are not themselves a term of l.504 but set one through a
# live equation of the listing (TROD -> CGNCGA, l.403; LASUBP and LASUBPR ->
# LATSUB, l.391).
PSCE_LINE_SET_BY = {"TROD": "CGNCGA", "LASUBP": "LATSUB", "LASUBPR": "LATSUB"}
# Terms of public sector gross investment (l.516) with a PSNI leg.
PSNI_LEG_LINES = frozenset({"CGIPS", "LAIPS"})
# Real instruments and the nominal series that prices them: the cash path is
# shock * nominal / real. Instruments not listed here are already cash.
REAL_SPENDING_NOMINAL = {"CGG": "CGGPS"}
CASH_SPENDING_NOTE = (
    "The {var} shock is matched by the same cash amount on public sector "
    "current expenditure PSCE, which the listing imposes as a total, so "
    "borrowing (CGNB, GGNB, PSNBNSA) and TME rise by the shock. Without it "
    "the subsidy residual CGSUBP (l.504) falls one for one, borrowing does "
    "not move and profits fall by about the size of the shock (#88). "
    "Accounting only: receipts have no equation in the listing and do not "
    "respond. Pass nominal_consistent=False for the shock without the PSCE "
    "leg."
)
# Local authority lines and the lines added for #100: not every account moves
# for them, so the note names public sector net borrowing and leaves the
# split to CASH_LINE_NOTES.
OTHER_CASH_LINE_NOTE = (
    "The {var} shock is matched by the same cash amount on public sector "
    "current expenditure PSCE, which the listing imposes as a total, so "
    "public sector net borrowing (PSNBNSA) and TME rise by the shock, and so "
    "does the net borrowing of the sector that pays it, where the model "
    "solves that account. Without it the subsidy residual CGSUBP (l.504) falls one for one and public "
    "sector net borrowing does not move (#88, #100). "
    "Accounting only: receipts have no equation in the listing and do not "
    "respond. Pass nominal_consistent=False for the shock without the PSCE "
    "leg."
)
# What a reader needs to know about each of them, added to that note.
_COMPANY_SUBSIDY_NOTE = (
    " The subsidy is received by companies: profits rise by about the shock."
)
_LOCAL_AUTHORITY_NOTE = (
    " Local authorities pay it: LANB and GGNB rise by the shock, CGNB does not move."
)
_ENDED_EU_NOTE = (
    " This payment to the EU ended with the transition period and is zero in "
    "the baseline, so the shock is hypothetical."
)
CASH_LINE_NOTES = {
    "LASBHH": _LOCAL_AUTHORITY_NOTE,
    "LAOTRHH": _LOCAL_AUTHORITY_NOTE,
    "LANCGA": _LOCAL_AUTHORITY_NOTE,
    "DILAPR": _LOCAL_AUTHORITY_NOTE,
    "DICGOP": (
        " Only the government accounts move: no equation in the listing passes "
        "the interest on to the households or companies that receive it."
    ),
    "DIPCOP": (
        " Public corporations pay it, and they are outside general government, "
        "so CGNB, LANB and GGNB do not move. PCNB (l.532) includes the "
        "interest when all inputs other than KGLAPC are available."
    ),
    "LATSUB": (
        " LATSUB is a sum (l.391) that companies do not see: only the "
        "government accounts move. Shock LASUBP (subsidies on products) or "
        "LASUBPR (subsidies on production) for a subsidy that is received."
    ),
    "LASUBP": _COMPANY_SUBSIDY_NOTE,
    "LASUBPR": _COMPANY_SUBSIDY_NOTE,
    "CGSUBPR": _COMPANY_SUBSIDY_NOTE,
    "EUVAT": _ENDED_EU_NOTE,
    "GNP4": _ENDED_EU_NOTE,
}
# Lines of l.504 that keep only a warning, and why no leg is offered (#100).
_PAY_NO_LEG = (
    " No option moves the total for this line: whether departments and "
    "councils are given extra cash for higher pay or absorb it within fixed "
    "budgets is a policy assumption (#100)."
)
_IMPUTED = ("RCGIM", "RLAIM")
_IMPUTED_NOTE = (
    "This is imputed depreciation. Receipts and depreciation rise equally, "
    "leaving borrowing unchanged. TME includes depreciation (l.522)."
)
LINES_WITHOUT_LEG = {
    "CGWS": _PAY_NO_LEG,
    "LAWS": _PAY_NO_LEG,
    **dict.fromkeys(_IMPUTED, _IMPUTED_NOTE),
    "ECNET": (
        " No option moves PSCE for this line: the listing counts it in public "
        "sector current expenditure (l.504) but in no sector's net borrowing "
        "(l.524, l.526, l.532), so it does not say who pays (#100). It is also "
        "zero in the baseline, so the shock is hypothetical."
    ),
    "CGP": (
        " It is central government procurement, the cash side of government "
        "consumption: shock CGG, which moves the cash totals with it."
    ),
}
PROCUREMENT_CASH_NOTE = (
    "The {var} shock is matched by the same cash amount on general "
    "government consumption in the public finances CGGPSPSF and on public "
    "sector current expenditure PSCE, both of which the listing imposes as "
    "totals, so central government procurement (CGP, l.377) and subsidies "
    "(CGSUBP, l.504) do not move and borrowing (LANB, GGNB, PSNBNSA) and TME "
    "rise by the shock. Cash accounting only: real government consumption "
    "CGG and its national accounts value CGGPS are not moved, so GDP does "
    "not respond. For the demand effect of extra government consumption "
    "shock CGG. Pass nominal_consistent=False for the shock without the legs."
)
INVESTMENT_CASH_NOTE = (
    "The {var} shock is matched by the same cash amount on public sector net "
    "investment PSNI, which the listing imposes as a total (l.520 is "
    "commented out), so public sector net borrowing (PSNBNSA = -PSCB + PSNI, "
    "l.536) and TME rise by the shock, in line with CGNB or LANB. PSNI is "
    "still imposed, not solved. Accounting only: receipts do not respond. "
    "Pass nominal_consistent=False for the shock without the PSNI leg."
)
INVESTMENT_TOTAL_WARNING = (
    "{var} is a line of public sector gross investment, and public sector "
    "net investment PSNI was held at baseline in this run. The listing "
    "imposes PSNI as a total (l.520 is commented out), so public sector net "
    "borrowing (PSNBNSA, l.536) and TME do not include the shock, although "
    "CGNB or LANB and general government net borrowing do. Do not quote "
    "PSNBNSA or TME from this run as the effect of the investment change; "
    "pass nominal_consistent=True to move PSNI with the shock (#88)."
)
# How the l.377 procurement residual shows up in a run whose instrument is not
# a consumption line: an employer NICs rise (EMPNIC) lifts central and local
# government pay through l.369 and l.371, and with the consumption total
# CGGPSPSF held, central government procurement falls by the sum.
PROCUREMENT_OFFSET_NOTE = (
    "Central government procurement (CGP), the residual of the imposed "
    "consumption total CGGPSPSF (l.377), moved by {cgp} (GBP m a quarter, "
    "first / last solved quarter) to offset a change in government pay of "
    "{cgws} for central government (CGWS) and {laws} for local authorities "
    "(LAWS). The listing holds general government consumption fixed in cash, "
    "so public sector and general government net borrowing are unaffected "
    "by the pay change. The split between the two is not: the whole offset "
    "is booked to central government, so CGNB is lower and LANB higher by "
    "the local authority pay change than if each sector absorbed its own "
    "(#88)."
)
# Every term of the listing's subsidy residual, l.504:
#   CGSUBP = PSCE - (CGWS + CGP + RCGIM + LAWS + LAPR + RLAIM) - LATSUB
#            - (CGSB + LASBHH) - CGNCGA - ECNET - LANCGA - (CGOTR + LAOTRHH)
#            - (DICGOP + DILAPR + DIPCOP) - EUVAT - GNP4 - CGSUBPR
# A shock to any of them with PSCE held is absorbed by another line. For most
# it is subsidies. The five terms of the first bracket other than CGP are
# also terms of the procurement residual, l.377:
#   CGP = CGGPSPSF - (CGWS + LAWS) - LAPR - (RCGIM + RLAIM)
# so the bracket sums to the imposed CGGPSPSF whatever they do, and a shock to
# one of them is absorbed by procurement instead (measured 25 Nov 2026, +GBP
# 1bn a quarter on LAPR: CGP -1,000, CGSUBP 0, CGNB -1,000).
PSCE_RESIDUAL_LINES = frozenset(
    {
        "CGWS",
        "CGP",
        "RCGIM",
        "LAWS",
        "LAPR",
        "RLAIM",
        "LATSUB",
        "CGSB",
        "LASBHH",
        "CGNCGA",
        "ECNET",
        "LANCGA",
        "CGOTR",
        "LAOTRHH",
        "DICGOP",
        "DILAPR",
        "DIPCOP",
        "EUVAT",
        "GNP4",
        "CGSUBPR",
    }
)
PROCUREMENT_RESIDUAL_LINES = frozenset({"CGWS", "LAWS", "LAPR", "RCGIM", "RLAIM"})
PROCUREMENT_RESIDUAL_WARNING = (
    "{var} is a line of general government consumption in cash terms, and its "
    "total CGGPSPSF was held at baseline in this run. The listing imposes that "
    "total and makes central government procurement its residual (CGP, "
    "l.377), so procurement moved by the opposite amount and public sector "
    "current expenditure did not change. Do not quote the borrowing figures "
    "of this run as the effect of the spending change (#88)."
)
SUBSIDY_RESIDUAL_WARNING = (
    "{var} is a line of public sector current expenditure, and PSCE was held "
    "at baseline in this run. The listing imposes PSCE as a total and makes "
    "central government subsidies its residual (CGSUBP, l.504), so subsidies "
    "moved by the opposite amount: borrowing does not reflect the shock, "
    "taxes less subsidies on products (BPAPS) moved with it and, for most "
    "lines, profits absorbed the difference. Do not quote the borrowing, profits or "
    "household-income figures of this run as the effect of the spending "
    "change (#88)."
)
NOMINAL_CONSISTENT_NOTE = (
    "The real CGG shock is matched by the same cash amount (shock x baseline "
    "CGGPS/CGG) on nominal government consumption CGGPS, its public-finances "
    "counterpart CGGPSPSF and public sector current expenditure PSCE, so the "
    "government deflator is unchanged and borrowing (CGNB, GGNB, PSNBNSA) "
    "rises by the cash cost. Accounting only: receipts have no equation in "
    "the listing and do not respond. Pass nominal_consistent=False for the "
    "real-only shock (nominal spending held, borrowing unchanged)."
)


def _label_procurement_offset(out, var, baseline_data, shocked_data, t0, t1):
    """Note a procurement offset the instrument did not ask for (#88).

    Sets ``out.attrs["procurement_offset_note"]`` when central government
    procurement moved by more than GBP 0.5m in any solved quarter and the
    instrument is neither procurement itself, a line the procurement
    residual absorbs directly (labelled separately) nor government
    consumption. No Python warning: the public sector and general government
    totals of such a run are right, only the central/local split is not.
    """
    if var == "CGP" or var in PROCUREMENT_RESIDUAL_LINES or var == "CGG":
        return
    cols = ("CGP", "CGWS", "LAWS")
    if any(
        c not in baseline_data.columns or c not in shocked_data.columns for c in cols
    ):
        return
    delta = {
        c: (
            shocked_data[c].iloc[t0 : t1 + 1].to_numpy(dtype=float)
            - baseline_data[c].iloc[t0 : t1 + 1].to_numpy(dtype=float)
        )
        for c in cols
    }
    if not np.all(np.isfinite(delta["CGP"])) or np.abs(delta["CGP"]).max() <= 0.5:
        return
    ends = {c: f"{d[0]:+,.0f} / {d[-1]:+,.0f}" for c, d in delta.items()}
    out.attrs["procurement_offset_note"] = PROCUREMENT_OFFSET_NOTE.format(
        cgp=ends["CGP"], cgws=ends["CGWS"], laws=ends["LAWS"]
    )
    out.attrs["procurement_offset_m"] = {c: d.tolist() for c, d in delta.items()}


def resolve_nominal_consistent(
    nominal_consistent: "bool | None", var: str, nominal_gdp_pin: bool
) -> bool:
    """Default None: on for a spending shock with nominal legs (the keys of
    NOMINAL_SPENDING_LEGS) under the nominal-GDP pin, else off.

    Under the published closure (l.688, PIF free) the CGG shock was erratic
    when measured (docs/nominal_gdp_pin.md), so it is not the default there;
    an explicit True is honoured. True for any other instrument raises.
    """
    if nominal_consistent is None:
        return var in NOMINAL_SPENDING_LEGS and bool(nominal_gdp_pin)
    if nominal_consistent and var not in NOMINAL_SPENDING_LEGS:
        raise ValueError(
            "nominal_consistent applies only to a spending shock with nominal "
            f"legs ({', '.join(sorted(NOMINAL_SPENDING_LEGS))}); got var={var!r}."
        )
    return bool(nominal_consistent)


# Calling this for both LATSUB and one of its parts (LASUBP, LASUBPR) on the
# same solver moves PSCE twice.
def apply_spending_shock(
    solver, var, shock, start, periods=12, nominal_consistent=True
):
    """Apply a ``var`` shock and, if asked, its nominal legs.

    Returns the list of nominal legs moved (empty for the shock on its own).
    For real ``CGG`` the cash path is ``shock * CGGPS/CGG`` on the solver's
    pre-shock data, so it must be computed before the real shock is applied.
    For every other instrument (all cash lines) the cash path is the shock. A
    leg that is missing or non-finite in the databank raises through
    ``apply_shock`` rather than being skipped: a half-applied nominal shock
    would report a borrowing delta that is neither the real-only nor the
    consistent one.
    """
    values = shock_path(shock, periods)
    legs = NOMINAL_SPENDING_LEGS.get(var, ()) if nominal_consistent else ()
    cash = None
    if legs:
        # Validate every leg before mutating anything.
        missing = [leg for leg in legs if leg not in solver.data.columns]
        if missing:
            raise KeyError(
                f"cannot build the nominal-consistent {var} shock: "
                f"{', '.join(missing)} not in the databank. Pass "
                "nominal_consistent=False for the shock without them."
            )
        t0 = solver.period_idx(start)
        n = min(len(values), len(solver.data) - t0)
        price = REAL_SPENDING_NOMINAL.get(var)
        if price is None:
            # Already cash: the legs move by the shock itself.
            cash = [float(values[q]) for q in range(n)]
        else:
            nominal = solver.data[price].iloc[t0 : t0 + n].to_numpy(dtype=float)
            real = solver.data[var].iloc[t0 : t0 + n].to_numpy(dtype=float)
            ratio = nominal / real
            if not np.all(np.isfinite(ratio)) or np.any(ratio <= 0):
                raise ValueError(
                    f"cannot build the nominal-consistent {var} shock: baseline "
                    f"{price}/{var} is non-finite or non-positive in the "
                    "shocked window."
                )
            cash = [float(values[q]) * float(ratio[q]) for q in range(n)]
    solver.apply_shock(var, shock, start, periods=periods)
    if var in _IMPUTED:
        # PSCR and DEP already move together. Include the imputation in
        # consumption (l.377), but exclude it from the cash subsidy residual
        # (l.504) and the surplus subtracted from company profits (l.731).
        # Otherwise a bookkeeping entry crowds out purchases or income.
        solver.apply_shock("CGGPSPSF", values, start)
        t0 = solver.period_idx(start)
        for q, amount in enumerate(values[: len(solver.data) - t0]):
            for target, sign in (("CGSUBP", 1), ("OSGG", -1)):
                if target in solver.eq_for_var:
                    key = (target, t0 + q)
                    solver.add_factors[key] = (
                        solver.add_factors.get(key, 0) + sign * amount
                    )
    for leg in legs:
        solver.apply_shock(leg, cash, start)
    return list(legs)


def import_response_default(
    var,
    *,
    investment_closure=False,
    published_conventions=False,
    nominal_gdp_pin=None,
    monetary_conditioning=False,
    price_passthrough=False,
    debt_interest=False,
) -> "str | None":
    """Why ``import_response`` defaults to off for a run, or None if it is on.

    The default is on wherever the overlay was measured. It is off for the
    shocks and options :func:`_check_demand_overlays` refuses, so choosing one
    of those options never raises because of a default.
    """
    if var in demand_overlays.IMPORT_RESPONSE_EXCLUDED_VARS:
        return f"the shock is to {var}, an import line itself"
    for chosen, name in (
        (investment_closure, "investment_closure"),
        (published_conventions, "published_conventions"),
        (nominal_gdp_pin is False, "nominal_gdp_pin=False"),
        (monetary_conditioning, "monetary_conditioning"),
        (price_passthrough, "price_passthrough"),
        (debt_interest, "debt_interest"),
    ):
        if chosen:
            return f"it was not measured together with {name}"
    return None


def resolve_small_model(small_model, var, shock, periods) -> bool:
    """Resolve the ``small_model`` default: on for Bank Rate held up to four quarters."""
    if small_model is not None:
        return bool(small_model)
    if var != "R":
        return False
    return len(shock_path(shock, periods)) <= small_model_module.MAX_QUARTERS


def _check_demand_overlays(
    var,
    import_response,
    employment_response,
    investment_closure,
    published_conventions,
    nominal_gdp_pin=None,
    price_passthrough=False,
    monetary_conditioning=False,
) -> None:
    """Fail fast on combinations the demand overlays were not built for."""
    for flag, name, excluded in (
        (
            import_response,
            "import_response",
            demand_overlays.IMPORT_RESPONSE_EXCLUDED_VARS,
        ),
        (
            employment_response,
            "employment_response",
            demand_overlays.EMPLOYMENT_RESPONSE_EXCLUDED_VARS,
        ),
    ):
        if not flag:
            continue
        if var in excluded:
            raise ValueError(
                f"{name} gives {var} its own equation on the shocked run; "
                f"shocking {var!r} directly would be overwritten."
            )
        if investment_closure:
            raise ValueError(
                f"{name} is defined for the demand closure only; it was not "
                "measured with the investment closure."
            )
        if nominal_gdp_pin is False:
            raise ValueError(
                f"{name} was measured under the default nominal-GDP pin only; "
                "under the published closure no quarter converges."
            )
        if published_conventions:
            raise ValueError(
                f"{name} is a model-dynamics overlay; published_conventions "
                "imposes the GDP path, so the two would mix imposed and "
                "modelled leakage in one number. Run one or the other."
            )
        for other, other_name in (
            (price_passthrough, "price_passthrough"),
            (monetary_conditioning, "monetary_conditioning"),
        ):
            if other:
                raise ValueError(
                    f"{name} was not measured together with {other_name}; "
                    "run one or the other."
                )


def _attach_demand_overlay_labels(
    out,
    var,
    import_response,
    employment_response,
    baseline_data,
    shocked_data,
    t_start,
    t_end,
    import_response_off_reason=None,
) -> None:
    """Record the demand overlays (on or off) in ``out.attrs``."""
    out.attrs["import_response"] = bool(import_response)
    if import_response_off_reason:
        out.attrs["import_response_off_reason"] = (
            "import_response is on by default but off in this run: "
            f"{import_response_off_reason}. Do not read the difference between "
            "this run and a default run as the effect of the option alone; "
            "compare it with a run that sets import_response=False."
        )
    if not import_response and var not in demand_overlays.IMPORT_RESPONSE_EXCLUDED_VARS:
        out.attrs["imports_note"] = demand_overlays.IMPORTS_HELD_NOTE
    if import_response:
        out.attrs["import_response_detail"] = demand_overlays.import_response_detail(
            baseline_data, shocked_data, t_start, t_end
        )
        out.attrs["import_response_note"] = demand_overlays.IMPORT_RESPONSE_NOTE
        # mechanical_passthrough stays as it was: the shock still enters the GDP
        # identity one for one, and only the import part of it is a response.
        if "multiplier_warning" in out.attrs:
            out.attrs["multiplier_warning"] += (
                " import_response is on in this run (the default): imports respond "
                "through a labelled overlay (see import_response_note), so "
                "the GDP delta is below the passthrough figures quoted above "
                "(for CGG about 0.91 to 0.92). The rest is still passthrough."
            )
    out.attrs["employment_response"] = bool(employment_response)
    if employment_response:
        out.attrs["employment_response_detail"] = (
            demand_overlays.employment_response_detail(
                baseline_data, shocked_data, t_start, t_end
            )
        )
        out.attrs["employment_response_note"] = demand_overlays.EMPLOYMENT_RESPONSE_NOTE
        if var == "CGG":
            out.attrs["employment_response_warning"] = (
                demand_overlays.EMPLOYMENT_RESPONSE_CGG_WARNING
            )


def run_reform(
    name: str,
    var: str,
    shock: "float | Iterable[float]",
    start: str = "2025Q1",
    end: str = "2027Q4",
    periods: int = 12,
    investment_closure: bool = False,
    published_conventions: bool | str = False,
    nominal_gdp_pin: "bool | None" = None,
    monetary_conditioning: bool = False,
    price_passthrough: bool = False,
    nominal_consistent: "bool | None" = None,
    import_response: "bool | None" = None,
    employment_response: bool = False,
    debt_interest: bool = False,
    cyclical_borrowing: bool = False,
    small_model: "bool | None" = None,
    policy_response: bool = False,
    obr_row: "str | None" = None,
    income_loss_response: bool = False,
):
    """Run a reform scenario and return results DataFrame.

    Args:
        name: Name of the reform for labeling
        var: Variable to shock (must be exogenous - no equation computes it),
            or ``"HHDI_ADDFACTOR"`` for an externally costed household reform.
        shock: Size of shock (units depend on variable). A scalar is applied
            for ``periods`` quarters; a sequence of per-quarter values is
            applied from ``start`` and its length overrides ``periods``
            (externally costed reforms — e.g. a microsimulation revenue
            path — arrive as one value per quarter). For
            ``HHDI_ADDFACTOR``, values are quarterly £m using the fiscal
            convention: positive = revenue raised = disposable income falls.
        start: Start quarter (e.g., "2025Q1")
        end: End quarter for simulation
        periods: Number of quarters to apply shock (ignored for a sequence)
        investment_closure: If True, use investment closure (for corp tax shocks)
        published_conventions: If True (or "2023-11"), and ``var`` is an instrument whose
            model channel is an accounting identity or dead (CGG,
            CGIPS/LAIPS/GGIPS), impose the OBR's PUBLISHED multiplier
            convention (obr_macro.published_conventions) as a GDPM add-factor
            path on the shocked run, so ``delta_gdp`` follows the convention
            instead of the raw mechanics. The values are the OBR's November
            2023 table, held flat within each year; ``"2015-07"`` uses the
            July 2015 values with a linear fade. The result is labelled in
            ``df.attrs`` as the OBR's published multiplier convention, not
            model dynamics. Instruments with live behaviour (the household-tax
            channel; the investment closure) are NEVER overridden: the
            household channel is left alone with an attrs note, and combining
            the flag with ``investment_closure=True`` raises. Default False —
            the honest default is the raw model.
        nominal_gdp_pin: If True, close nominal GDP with the OBR's
            commented-out l.690 ``GDPMPS = PGDP*GDPM/100`` instead of the
            l.688 expenditure identity, so the investment deflator PIF is
            determined (as its l.337 residual) rather than left free. Holds
            the GDP deflator PGDP at its EFO path, which it is anyway (PGDP is
            exogenous). Default None (since #42): the pin under the demand
            closure, the published closure under ``investment_closure``
            (which already determines nominal GDP by holding PIF). False
            selects the published closure; True with ``investment_closure``
            raises (see resolve_nominal_gdp_pin). See docs/nominal_gdp_pin.md.
        monetary_conditioning: Only for ``var="R"`` (Bank Rate). If True, also
            move the OBR's conditioning inputs that a Bank Rate change would
            move in practice, using only SOURCED pass-throughs
            (MONETARY_CONDITIONING; currently RMORT at 0.9, from the OBR's own
            l.623). Inputs without a sourced coefficient (RDEP, RL, RX, APH)
            are left at the EFO path and listed in ``df.attrs``. A labelled
            judgement overlay, not model dynamics. Default False (unchanged).
            CPI and unemployment do not respond in either mode, by design
            (unemployment moves only with ``employment_response``).
        price_passthrough: Only for an indirect-tax shock (``VREC``,
            ``TXFUEL``) under the demand closure. If True, pass the tax into
            CPI through the listing's own cost-push weights with the retail
            markup held at baseline (PRICE_PASSTHROUGH_NOTE), iterating
            ``PRICE_PASSTHROUGH_PASSES`` times so the CPI shift matches the
            solved indirect-tax take. A labelled judgement overlay, not the
            shipped listing (which holds CPI exogenous). Default False
            (unchanged). See issue #60.
        nominal_consistent: Only for a spending shock with nominal legs
            (the keys of NOMINAL_SPENDING_LEGS). If True, a real ``CGG``
            shock is matched by the same cash amount on the imposed nominal
            spending totals (CGGPS, CGGPSPSF, PSCE), so the government
            deflator is unchanged and borrowing rises by the cash cost. If
            False, only real CGG moves: nominal spending and every borrowing
            aggregate stay at baseline and the investment deflator absorbs
            the gap. The GDP delta differs by under 1% between the two; the
            borrowing and IBUSX deltas differ completely. For the cash lines
            of current spending (``CGSB``, ``CGOTR``, the local authority
            lines ``LASBHH``, ``LAOTRHH``, ``LANCGA``, ``DILAPR`` and
            ``LAPR``, local authority subsidies ``LASUBP``, ``LASUBPR`` or
            their sum ``LATSUB``, grants abroad ``TROD`` or ``CGNCGA``, debt
            interest ``DICGOP`` and ``DIPCOP``, production subsidies
            ``CGSUBPR``, and the ended EU payments ``EUVAT`` and ``GNP4``),
            True also moves PSCE by the shock (and CGGPSPSF for ``LAPR``), so
            borrowing rises by it; False leaves the totals at baseline, and
            the listing's subsidy residual (l.504) or procurement residual
            (l.377) then absorbs the shock: public sector borrowing does not
            move, and for a local authority line central government
            borrowing falls (issues #88 and #100). For public investment
            (``CGIPS``, ``LAIPS``), True moves the imposed public sector net investment
            PSNI by the shock, so PSNBNSA and TME rise with CGNB or LANB;
            False leaves them at zero. Default None: True under the
            nominal-GDP pin, False under the published or investment closure
            (see resolve_nominal_consistent). See docs/nominal_gdp_pin.md.
        import_response: If True, imports respond to demand on the shocked
            run: services through the listing's own l.223 in deviation form,
            goods including oil in proportion to import-weighted demand
            (l.211 weights, unit elasticity assumed), non-oil goods as that
            total less the listing's oil imports, and total imports as the
            sum. A labelled judgement overlay, not the shipped listing
            (which holds total imports exogenous). Demand closure only; not
            with price_passthrough or monetary_conditioning. Default None: on
            wherever it can be combined with the other options, else off (see
            resolve_import_response). False gives the listing as published.
            See obr_macro/demand_overlays.py.
        employment_response: If True, the change in market sector employment
            from the listing's own l.145 is passed one for one to total
            employment on the shocked run, so unemployment responds. A
            labelled judgement overlay, not the shipped listing (which sets
            employment from hours inputs). Demand closure only. For a
            government-consumption shock it leaves out government jobs (the
            run carries a warning). Default False (unchanged). See obr_macro/demand_overlays.py.
        debt_interest: If True, central government debt interest responds
            to the reform: the extra borrowing is financed by gilts at the
            gilt yield ``RL``, and a shock to ``RL`` reprices the gilts the
            EFO plans to issue (obr_macro/debt_interest.py). The interest is
            added to ``DICGOP`` and ``PSCE``, so borrowing rises by it. The
            overlay adds no GDP effect (GDP is the same with it on or off);
            an ``RL`` shock still moves GDP through the listing's own l.649
            either way. Default closure only; not with price_passthrough,
            monetary_conditioning, import_response or employment_response. A labelled judgement
            overlay, not the shipped listing (which holds debt interest
            exogenous). Default False (unchanged). See docs/debt_interest.md.
        cyclical_borrowing: If True, append ``delta_psnb_cyclical_m`` and
            ``delta_psnb_after_cyclical_m``: the borrowing effect of the run's
            own change in GDP, at the OBR's 2012 cyclical-adjustment
            coefficients. Nothing is solved again and no other column changes.
            Not with debt_interest. A labelled judgement overlay. Default
            False (unchanged). See docs/borrowing.md.
        small_model: Only for ``var="R"`` (Bank Rate) held for up to four
            quarters. If True, append ``small_model_gdp_pct``,
            ``small_model_inflation_pp`` and ``small_model_bank_rate_pp``: the
            response of the OBR's separate small economic model to the same
            shock. Nothing is solved again and no other column changes. Default
            None: on for a Bank Rate shock of up to four quarters, else off.
            These columns are the answer to quote for Bank Rate; the
            ``delta_*`` columns leave out most of its effect. See
            docs/small_model.md.
        policy_response: If True, append ``policy_response_gdp_pct``,
            ``policy_response_inflation_pp`` and
            ``policy_response_bank_rate_pp``: this run's GDP effect once Bank
            Rate and inflation respond to it, by the equations of the OBR's
            small economic model. Nothing is solved again and no other column
            changes. For demand shocks only (CGG, CGSB, CGOTR, TYEM, EENIC,
            HHDI_ADDFACTOR), under the default closure and without
            published_conventions. A labelled overlay that joins two OBR models.
            Default False (unchanged). See docs/policy_response.md.
        income_loss_response: If True, households cut spending by the share of
            a lost pound that UK households report in a Bank of England survey
            (0.64), where the listing's own response is smaller. Income gains
            are unchanged. For household income shocks only (TYEM, EENIC,
            CGSB, HHDI_ADDFACTOR), under the default closure. A labelled
            overlay. Default False (unchanged). See docs/income_losses.md.
        obr_row: Only for ``var="HHDI_ADDFACTOR"``: ``"tax"`` or ``"welfare"``,
            the row of the OBR's table for this costing. It sets the
            ``obr_published_*`` columns and nothing else. Default None: a
            household costing then gets no published figure, because the
            amount does not say which it is.

    For a lever the OBR's November 2023 table covers (public services and
    investment spending, benefits, taxes that households pay) three columns,
    ``obr_published_multiplier``, ``obr_published_gdp_m`` and
    ``obr_published_pct_gdp``, are the OBR's own published effect: its
    multiplier times the shock, not a result of this model. For any other lever
    ``df.attrs["obr_published_effect_off_reason"]`` says why there is none.
    ``obr_macro.gdp_summary(df)`` prints that figure first and this model's
    beside it.
    """
    check_obr_row(var, obr_row)
    import_response_by_default = import_response is None
    import_response_off_reason = None
    if import_response_by_default:
        import_response_off_reason = import_response_default(
            var,
            investment_closure=investment_closure,
            published_conventions=published_conventions,
            nominal_gdp_pin=nominal_gdp_pin,
            monetary_conditioning=monetary_conditioning,
            price_passthrough=price_passthrough,
            debt_interest=debt_interest,
        )
        import_response = import_response_off_reason is None
    small_model = resolve_small_model(small_model, var, shock, periods)
    _check_demand_overlays(
        var,
        import_response,
        employment_response,
        investment_closure,
        published_conventions,
        nominal_gdp_pin,
        price_passthrough,
        monetary_conditioning,
    )
    if monetary_conditioning and var != "R":
        raise ValueError(
            "monetary_conditioning applies only to a Bank Rate shock (var='R'); "
            f"got var={var!r}."
        )
    if small_model:
        if var != "R":
            raise ValueError(
                f"small_model applies only to a Bank Rate shock (var='R'); got var={var!r}."
            )
        small_model_module.check_path(shock_path(shock, periods))
    if policy_response:
        allowed = small_model_module.POLICY_RESPONSE_VARS
        if var not in allowed:
            raise ValueError(
                f"policy_response takes demand shocks only ({', '.join(allowed)}), "
                f"not {var!r}: a shock that sets Bank Rate or moves prices needs "
                "more than its GDP effect."
            )
        if investment_closure or published_conventions or price_passthrough:
            raise ValueError(
                "policy_response is defined for the default closure without "
                "published_conventions or price_passthrough: the first already "
                "includes a policy response and the second moves prices itself."
            )
    if income_loss_response:
        if var not in demand_overlays.INCOME_LOSS_VARS:
            raise ValueError(
                "income_loss_response takes household income shocks only "
                f"({', '.join(demand_overlays.INCOME_LOSS_VARS)}), not {var!r}."
            )
        if (
            investment_closure
            or published_conventions
            or nominal_gdp_pin is False
            or employment_response
            or debt_interest
        ):
            raise ValueError(
                "income_loss_response is defined for the default closure and was "
                "not measured with investment_closure, published_conventions, "
                "nominal_gdp_pin=False, employment_response or debt_interest."
            )
    if price_passthrough and var not in PRICE_PASSTHROUGH_VARS:
        raise ValueError(
            "price_passthrough applies only to an indirect-tax shock "
            f"({', '.join(sorted(PRICE_PASSTHROUGH_VARS))}); got var={var!r}."
        )
    if price_passthrough and investment_closure:
        raise ValueError(
            "price_passthrough is defined for the demand closure only; the "
            "investment closure holds the investment deflator and was not "
            "measured with it."
        )
    if cyclical_borrowing and debt_interest:
        raise ValueError(
            "cyclical_borrowing was not combined with debt_interest: the interest "
            "overlay prices borrowing before the cyclical effect. Run one or the "
            "other."
        )
    if debt_interest and (investment_closure or published_conventions):
        raise ValueError(
            "debt_interest is defined for the default closure without "
            "published_conventions; it was not measured with the investment "
            "closure or with an imposed GDP path."
        )
    if debt_interest and (price_passthrough or monetary_conditioning):
        other = "price_passthrough" if price_passthrough else "monetary_conditioning"
        raise ValueError(
            f"debt_interest was not measured together with {other}; "
            "run one or the other."
        )
    if debt_interest and (import_response or employment_response):
        raise ValueError(
            "debt_interest was not measured together with import_response or "
            "employment_response; run one or the other."
        )
    if debt_interest and nominal_gdp_pin is False:
        raise ValueError(
            "debt_interest needs the default nominal-GDP pin: under the "
            "published closure no quarter converges, so the borrowing delta "
            "it accumulates is a difference of two non-converged solves."
        )
    table = convention_table(published_conventions)  # raises on an unknown table
    if published_conventions and investment_closure:
        raise ValueError(
            "published_conventions covers only instruments whose model channel "
            "is an accounting identity or dead (CGG, CGIPS/LAIPS/GGIPS). The "
            "investment closure has a live cost-of-capital channel; imposing "
            "the OBR's published corporation-tax convention on top of it would "
            "mix imposed and modelled dynamics in a single number. Run one or "
            "the other."
        )
    # Normalize/validate the shock spec BEFORE _build_reform_template: a bad
    # spec must fail in milliseconds, not after an expensive template solve.
    # (apply_shock re-normalizes; this early pass exists for fail-fast UX and
    # is pinned by test_run_reform_validates_before_template_build.)
    if not is_scalar_shock(shock):
        shock = shock_path(shock, periods)
        periods = len(shock)
    # Clone the shared (cached) template for both runs; the template is pristine
    # and unsolved, so the baseline and shocked clones are structurally
    # identical and the delta isolates the shock.
    nominal_gdp_pin = resolve_nominal_gdp_pin(nominal_gdp_pin, investment_closure)
    nominal_consistent = resolve_nominal_consistent(
        nominal_consistent, var, nominal_gdp_pin
    )
    template = _build_reform_template(
        var, start, end, investment_closure, nominal_gdp_pin
    )
    if var != HOUSEHOLD_COSTING_VAR:
        _check_instrument_domain(template, var, shock_path(shock, periods), start)
    baseline = template.clone()
    shocked = template.clone()
    if employment_response:
        # The hours bridge runs only on the shocked clone. Resolve both
        # paths more closely so iteration noise does not register as jobs
        # even when the instrument is unchanged.
        baseline.solve_tol = shocked.solve_tol = 1e-9
    if var == HOUSEHOLD_COSTING_VAR:
        _apply_household_costing(shocked, shock, start, periods)
    else:
        apply_spending_shock(
            shocked, var, shock, start, periods, nominal_consistent=nominal_consistent
        )
    if monetary_conditioning:
        r_path = shock_path(shock, periods)
        for _input, (_coef, _src) in MONETARY_CONDITIONING.items():
            shocked.apply_shock(_input, [_coef * float(x) for x in r_path], start)

    baseline.solve(start, end)
    # getattr, not attribute access: solve() always sets this, but the
    # bridge-contract tests drive run_reform with a solver double that
    # implements solve() and nothing else. A missing report means "not
    # reported", never a crash.
    baseline_report = getattr(baseline, "last_solve_report", None)
    baseline_data = baseline.data.copy()
    held = None
    if import_response:
        if import_response_by_default:
            held = shocked.clone()
        try:
            demand_overlays.apply_import_response(
                shocked,
                baseline_data,
                baseline.period_idx(start),
                baseline.period_idx(end),
            )
        except demand_overlays.OverlayUnavailable as error:
            # A default must not stop a run that solves without it. The result
            # says why imports were held; asking for the overlay still raises.
            if held is None:
                raise
            shocked, import_response = held, False
            import_response_off_reason = str(error)
    if employment_response:
        demand_overlays.apply_employment_response(
            shocked, baseline_data, baseline.period_idx(start), baseline.period_idx(end)
        )
    shocked.solve(start, end)
    shocked_report = getattr(shocked, "last_solve_report", None)
    try:
        demand_overlays.require_overlay_equations_live(
            shocked_report, import_response, employment_response
        )
    except demand_overlays.OverlayUnavailable as error:
        if held is None or not import_response:
            raise
        shocked, import_response = held, False
        import_response_off_reason = str(error)
        if employment_response:
            demand_overlays.apply_employment_response(
                shocked,
                baseline_data,
                baseline.period_idx(start),
                baseline.period_idx(end),
            )
        shocked.solve(start, end)
        shocked_report = getattr(shocked, "last_solve_report", None)
        demand_overlays.require_overlay_equations_live(
            shocked_report, False, employment_response
        )
    shocked_data = shocked.data.copy()

    # Build results
    t_start = baseline.period_idx(start)
    t_end = baseline.period_idx(end)

    income_loss_detail = None
    if income_loss_response:
        income_loss_detail = demand_overlays.apply_income_loss_response(
            shocked, baseline_data, shocked_data, t_start, t_end
        )
        shocked.solve(start, end)
        shocked_report = getattr(shocked, "last_solve_report", None)
        demand_overlays.require_overlay_equations_live(
            shocked_report, import_response, False, income_loss_response=True
        )
        shocked_data = shocked.data.copy()

    passthrough_detail = None
    if price_passthrough:
        shocked_data, shocked_report, passthrough_detail = _apply_price_passthrough(
            shocked, baseline_data, start, end, t_start, t_end
        )

    debt_interest_detail = None
    if debt_interest:
        shocked_data, shocked_report, debt_interest_detail = apply_debt_interest(
            shocked, baseline_data, start, end, t_start, t_end
        )

    # Published-conventions override: only for instruments whose model channel
    # is an identity or dead. The raw solve above is kept as the measurement of
    # what the model does; a third solve imposes the convention on top of it.
    convention = INSTRUMENT_CONVENTIONS.get(var) if published_conventions else None
    convention_detail = None
    if convention is not None:
        shocked_data, convention_detail = _impose_published_convention(
            template,
            baseline_data,
            shocked_data,
            convention,
            var,
            shock,
            start,
            end,
            periods,
            t_start,
            t_end,
            nominal_consistent=nominal_consistent,
            table=table,
        )

    results = []
    for t in range(t_start, t_end + 1):
        period = str(baseline.index[t])
        gdp_base = baseline_data.iloc[t]["GDPM"]
        gdp_shock = shocked_data.iloc[t]["GDPM"]
        delta_gdp = gdp_shock - gdp_base
        pct_gdp = 100 * delta_gdp / gdp_base

        cons_base = baseline_data.iloc[t]["CONS"]
        cons_shock = shocked_data.iloc[t]["CONS"]
        delta_cons = cons_shock - cons_base

        if_base = baseline_data.iloc[t]["IF"]
        if_shock = shocked_data.iloc[t]["IF"]
        delta_if = if_shock - if_base
        results.append(
            {
                "period": period,
                "reform": name,
                "delta_gdp_m": delta_gdp,
                "delta_gdp_bn": delta_gdp / 1000,
                "pct_gdp": pct_gdp,
                "delta_cons_m": delta_cons,
                "delta_if_m": delta_if,
            }
        )

    out = pd.DataFrame(results)
    # Which nominal-GDP closure produced this frame (#42): True = l.690 pin
    # (the default under the demand closure), False = published l.688.
    out.attrs["nominal_gdp_pin"] = nominal_gdp_pin
    # Whether a CGG shock carried its nominal legs (borrowing moves) or was
    # real-only (borrowing unchanged). Always False for other instruments.
    out.attrs["nominal_consistent"] = nominal_consistent
    if nominal_consistent:
        out.attrs["nominal_consistent_legs"] = list(NOMINAL_SPENDING_LEGS[var])
        if var in REAL_SPENDING_NOMINAL:
            note = NOMINAL_CONSISTENT_NOTE
        elif var in PSNI_LEG_LINES:
            note = INVESTMENT_CASH_NOTE.format(var=var)
        elif var in PROCUREMENT_RESIDUAL_LINES:
            note = PROCUREMENT_CASH_NOTE.format(var=var)
        else:
            extra = CASH_LINE_NOTES.get(var)
            note = CASH_SPENDING_NOTE if extra is None else OTHER_CASH_LINE_NOTE
            note = note.format(var=var) + (extra or "")
        out.attrs["nominal_consistent_note"] = note
    elif var in _IMPUTED:
        out.attrs["imputed_depreciation_note"] = _IMPUTED_NOTE
        warnings.warn(_IMPUTED_NOTE, stacklevel=2)
    elif var in PSNI_LEG_LINES:
        # PSNI is imposed and was not moved (#88). Say so.
        msg = INVESTMENT_TOTAL_WARNING.format(var=var)
        out.attrs["investment_total_warning"] = msg
        warnings.warn(msg, stacklevel=2)
    elif var in PROCUREMENT_RESIDUAL_LINES:
        # The shock is offset by the procurement residual (#88). Say so.
        msg = PROCUREMENT_RESIDUAL_WARNING.format(var=var)
        msg += LINES_WITHOUT_LEG.get(var, "")
        out.attrs["procurement_residual_warning"] = msg
        warnings.warn(msg, stacklevel=2)
    elif var in PSCE_RESIDUAL_LINES or var in PSCE_LINE_SET_BY:
        # The shock is offset by the subsidy residual (#88). Say so.
        line = PSCE_LINE_SET_BY.get(var)
        label = var if line is None else f"{var} (which sets {line})"
        msg = SUBSIDY_RESIDUAL_WARNING.format(var=label)
        msg += LINES_WITHOUT_LEG.get(var, "")
        out.attrs["subsidy_residual_warning"] = msg
        warnings.warn(msg, stacklevel=2)
    _label_procurement_offset(out, var, baseline_data, shocked_data, t_start, t_end)
    # Whether local authority net borrowing was solved (l.526 without its
    # unpublished term) or left on its data path, as before 26 Nov 2026.
    la_live = getattr(template, "eq_for_var", {}).get("LANB") is LANB_EQ
    out.attrs["la_borrowing_identity"] = la_live
    out.attrs["pc_borrowing_identity"] = (
        getattr(template, "eq_for_var", {}).get("PCNB") is PCNB_EQ
    )
    out.attrs["la_borrowing_note"] = (
        LA_BORROWING_NOTE if la_live else LA_BORROWING_HELD_NOTE
    )

    # A shock path longer than the [start, end] window is applied to the data
    # but never solved or reported, so a caller summing "the shocked quarters"
    # silently sums only the first len(out) of them. The MCP obr_shock tool
    # allows periods up to 40 but always solves the default 12-quarter window,
    # so periods=20 returned 12 rows while echoing periods=20. Say so.
    n_shock = len(shock_path(shock, periods))
    out.attrs["shock_quarters"] = n_shock
    out.attrs["shock_quarters_beyond_horizon"] = max(0, n_shock - len(out))
    if n_shock > len(out):
        msg = (
            f"shock runs for {n_shock} quarters but the solve window "
            f"{start}..{end} has {len(out)}: the last {n_shock - len(out)} "
            "shocked quarters are not solved or reported. Pass a later `end` "
            "to see them."
        )
        out.attrs["horizon_warning"] = msg
        warnings.warn(msg, stacklevel=2)

    # Solver convergence, carried on the frame. solve() already computes a
    # per-period exit status and a non-converged list, but until now it was
    # left on the solver and dropped here, so a caller -- and every MCP
    # consumer downstream -- read the deltas with no way to know whether the
    # Gauss-Seidel iteration had reached tol or merely stopped improving.
    #
    # That matters because a reported delta is the difference of TWO solves.
    # Where both stall, the residual noise does not cancel: on the 1p
    # basic-rate score every one of the 20 quarters exits 'stall' in both
    # runs, and the first year of the GDP path oscillates (-0.13, -0.48,
    # +0.21, -0.24 bn) under a shock that is FLAT across those four quarters.
    # A constant input cannot produce that shape; it is solver residue, and
    # a sign flip in a headline number is exactly the thing a caller must be
    # able to see rather than infer.
    if baseline_report is not None and shocked_report is not None:
        nonconverged = sorted(
            set(baseline_report["nonconverged"]) | set(shocked_report["nonconverged"])
        )
        out.attrs["solver_converged"] = not nonconverged
        out.attrs["solver_nonconverged_periods"] = nonconverged
        out.attrs["solver_exit_status"] = {
            "baseline": dict(baseline_report["exit_status"]),
            "shocked": dict(shocked_report["exit_status"]),
        }
        out.attrs["solver_eq_failures"] = {
            "baseline": sum(baseline_report["eq_failures"].values()),
            "shocked": sum(shocked_report["eq_failures"].values()),
        }
    else:
        nonconverged = []
    if nonconverged:
        out.attrs["solver_warning"] = (
            f"{len(nonconverged)} of {len(out)} quarters did not converge to "
            "tolerance in the baseline and/or shocked solve (Gauss-Seidel "
            "exited on the stall break). Reported deltas are differences of "
            "two non-converged solves: treat small or sign-flipping "
            "quarter-to-quarter movements as solver residue, not as the "
            "model's answer."
        )

    # Honest-labelling metadata (df.attrs travels with the frame). Under the
    # demand closure a spending shock's GDP response is MECHANICAL PASSTHROUGH:
    # the shock lands in the GDPM expenditure identity with a flat multiplier
    # of ~1.0 and no decay, because every second-round behavioural channel is
    # structurally absent from the published October-2025 model file as
    # parsed/populated here:
    #   - import leakage: M has NO behavioural equation in the published file
    #     (MNOG is computed residually as M - MS - MOIL, so M is exogenous);
    #     the live dlog(MS) equation is dead on this data (PMSREL/SPECX NaN);
    #   - consumption: the dlog(CONS) equation is live, but its income input
    #     RHHDI does not respond to demand because the labour-income chain
    #     (GDP -> employment -> wages -> HHDI) is unpopulated
    #     (docs/history/stage1c_data_scope.md);
    #   - crowding out/decay: no monetary rule (R is exogenous) and no output
    #     gap, so nothing closes the multiplier over the horizon.
    # Activating any of these would mean inventing equations or data the OBR
    # did not publish, so the passthrough is kept and labelled instead of
    # being dressed up as a validated multiplier profile.
    #
    # AGAINST THE PUBLISHED RANGE. The OBR's own year-0 multipliers are 1.0 for
    # public investment, 0.45 for public services, 0.6 for welfare and 0.33 for
    # tax (published_conventions.py, November 2023 table), and all of them fall
    # to zero by year 5. (A 0.2
    # corporation-tax figure used to be listed here and in df.attrs; it had no
    # source in this repo and was dropped, #54.) This model returns 1.00 flat for a
    # government-CONSUMPTION shock — measured impact 1.0000, quarter 12 0.9995,
    # linear in shock size from GBP 0.1bn to GBP 10bn. So it overstates the
    # OBR's public-services multiplier 2.2 times on impact and by more in later
    # years, because nothing here decays. An earlier version of
    # this comment claimed the impact quarter "matches the OBR's ~1.0
    # multiplier for government consumption": 1.0 is the OBR's CAPITAL
    # multiplier, not its current-spending one, and the claim was wrong.
    if convention_detail is not None:
        # The reported delta_gdp is IMPOSED, so the raw-mechanics labels
        # (mechanical_passthrough / multiplier_warning / dead-channel warning)
        # would describe a number this frame no longer contains. They are
        # replaced by the convention labels; the dead-channel FACT is still
        # recorded because the underlying channel is still dead — only the
        # reported GDP total is overridden.
        entry = TABLES[table][convention_detail["channel"]]
        out.attrs["published_conventions"] = True
        out.attrs["convention"] = convention_detail
        out.attrs["dead_channel"] = var in _DEAD_UNDER_DEMAND_CLOSURE
        out.attrs["published_conventions_note"] = (
            "delta_gdp follows the OBR's published multiplier convention, not "
            f"model dynamics: {entry.label}, "
            f"{path_description(convention_detail['channel'], table)}. Source: "
            f"{entry.source}. Imposed as a GDPM add-factor "
            "on the shocked run only; the model's own channel for this "
            "instrument is "
            + (
                "dead (no transmission path to GDP)"
                if var in _DEAD_UNDER_DEMAND_CLOSURE
                else "an accounting identity (1.0-flat passthrough)"
            )
            + " and cannot produce this profile. Component deltas "
            "(delta_cons_m, delta_if_m) are NOT overridden — they are what "
            "the model's own equations give in the imposed run, so e.g. "
            "delta_if_m stays exactly zero for a capital-spending shock even "
            "though delta_gdp follows the convention."
            + (
                " Under the nominal-GDP pin (l.690) delta_cons_m is the "
                "income channel's response to the imposed GDP path (nominal "
                "GDP -> profits -> household income -> consumption), a few "
                "per cent of the GDP delta; the add-factor absorbs it, so "
                "the GDP total is still exactly the convention."
                if nominal_gdp_pin
                else ""
            )
        )
    elif not investment_closure:
        out.attrs["published_conventions"] = False
        out.attrs["mechanical_passthrough"] = var in EXPENDITURE_IDENTITY_TERMS
        out.attrs["obr_published_impact_multiplier"] = published_impact_multipliers()
        if var in TRANSMISSION_NOTES:
            out.attrs["transmission_note"] = TRANSMISSION_NOTES[var]
        # The passthrough label is true only for a term of the expenditure
        # identity (GDPM_EQ). It used to be attached to every demand-closure
        # run, so an income-tax or Bank Rate result was labelled as
        # mechanical passthrough with a multiplier of 1.0.
        if var in EXPENDITURE_IDENTITY_TERMS and var != "CGG":
            sign = "minus one" if var == "M" else "one"
            out.attrs["multiplier_warning"] = (
                f"Demand-closure shock to {var}, a term of the expenditure "
                f"identity: it is held exogenous and enters GDP {sign} for one. "
                "The GDP delta is accounting, not a multiplier; do not compare "
                "it with an OBR multiplier."
            )
        elif var == "CGG":
            out.attrs["multiplier_warning"] = (
                "Demand-closure shock: GDP delta is mechanical passthrough via the "
                "expenditure identity (multiplier 1.0 under the published closure; "
                "under the default nominal-GDP pin about 1.01 on impact, drifting "
                "up to about 1.04 by q12 because the extra nominal GDP lands in "
                "profits and a small part reaches household income and "
                "consumption; no decay). Import leakage and crowding-out channels "
                "are structurally inert in the published model file/data. This "
                "does NOT match the OBR's "
                "published multiplier for public services (0.45 in year 0, "
                "fading to zero by year 5; November 2023) — it is more than "
                "twice that figure on impact and drifts up where the OBR's "
                "fades. Do not read the "
                "path as a multiplier profile."
            )
        if var in _DEAD_UNDER_DEMAND_CLOSURE:
            msg = (
                f"{var} ({_DEAD_UNDER_DEMAND_CLOSURE[var]}) has NO transmission "
                "path to GDP under the demand closure: IF has no live equation "
                "in the published model, so the CGIPS -> GGIPS -> GGI -> IF "
                "chain never reaches the GDP identity. delta_IF is exactly "
                "zero. GDP still falls a little, in proportion to the shock. "
                "That is a side effect of holding IF: business investment, the "
                "residual, falls by nearly the shock, the listing counts part of "
                "it as household investment, so housing wealth and consumption "
                "slip. It is not crowding out. This result is not a public-investment "
                "multiplier and must not be reported as one. Two labelled "
                "routes give it a path: investment_closure=True switches on "
                "the listing's commented-out IF identity (l.86), so GDP moves "
                "one for one with real government investment (identity "
                "passthrough, no taper, no crowding-out); "
                "published_conventions=True imposes the OBR's capital-spending "
                "convention (1.0, tapering) as a labelled add-factor."
            )
            out.attrs["dead_channel"] = True
            out.attrs["dead_channel_warning"] = msg
            warnings.warn(msg, stacklevel=2)
        else:
            out.attrs["dead_channel"] = False
        if published_conventions:
            # The flag was requested but no convention is wired for this
            # instrument. Deliberate for the household channel: it has live
            # behaviour, and imposing a published number on top of behaviour
            # would mix judgement and model dynamics in one figure.
            if var == HOUSEHOLD_COSTING_VAR:
                out.attrs["published_conventions_note"] = (
                    "published_conventions requested but NOT applied: the "
                    "household-tax channel has live model behaviour "
                    "(dlog(CONS) responds to real income), so the model's own "
                    "response is reported unchanged. The OBR's published "
                    "tax multiplier (0.33 in year 0 of the November 2023 "
                    "table; the article's text gives 0.3 for income tax in the "
                    "year a change is announced) is in "
                    "obr_macro.published_conventions for reference but is "
                    "never imposed on a live channel."
                )
            else:
                out.attrs["published_conventions_note"] = (
                    f"published_conventions requested but NOT applied: no "
                    f"published convention is wired for instrument {var!r} "
                    "(only identity/dead channels — CGG, CGIPS/LAIPS/GGIPS — "
                    "are overridden). The raw model result is reported."
                )
    else:
        out.attrs["published_conventions"] = False
        out.attrs["mechanical_passthrough"] = var in _DEAD_UNDER_DEMAND_CLOSURE
        out.attrs["dead_channel"] = False
        if var in _DEAD_UNDER_DEMAND_CLOSURE:
            out.attrs["transmission_note"] = INVESTMENT_CLOSURE_CAPITAL_NOTE
        # End-of-horizon log deviations of investment and its steady-state
        # target, for the convergence diagnostics (guarded: a broken run can
        # leave non-positive levels, which must label as NaN, not raise).
        with np.errstate(invalid="ignore", divide="ignore"):
            dlog_ibusx_end = float(
                np.log(shocked_data.iloc[t_end]["IBUSX"])
                - np.log(baseline_data.iloc[t_end]["IBUSX"])
            )
            dlog_kstar_end = float(
                np.log(shocked_data.iloc[t_end]["KSTAR"])
                - np.log(baseline_data.iloc[t_end]["KSTAR"])
            )
        _label_investment_closure_divergence(out, dlog_ibusx_end, dlog_kstar_end)
    if var == HOUSEHOLD_COSTING_VAR:
        out.attrs["costing_sign_convention"] = (
            "Quarterly £m; positive = revenue raised = household disposable "
            "income falls."
        )
        window = slice(t_start, t_end + 1)
        out.attrs["delta_hhdi_m"] = (
            shocked_data.iloc[window]["HHDI"] - baseline_data.iloc[window]["HHDI"]
        ).tolist()
        out.attrs["delta_rhhdi_m"] = (
            shocked_data.iloc[window]["RHHDI"] - baseline_data.iloc[window]["RHHDI"]
        ).tolist()
        _attach_household_ratio_bases(
            out,
            revenue=shock_path(shock, periods),
            delta_gdpmps=(
                shocked_data.iloc[window]["GDPMPS"]
                - baseline_data.iloc[window]["GDPMPS"]
            ).tolist(),
            pgdp=baseline_data.iloc[window]["PGDP"].tolist(),
        )
    if var == "R":
        out.attrs["cost_of_capital_channel"] = COST_OF_CAPITAL_RATE_CHANNEL_NOTE
        out.attrs["inflation_unemployment_note"] = bank_rate_scope_note(
            employment_response
        )
    out.attrs["price_passthrough"] = bool(price_passthrough)
    if passthrough_detail is not None:
        out.attrs["price_passthrough_detail"] = passthrough_detail
        out.attrs["price_passthrough_note"] = PRICE_PASSTHROUGH_NOTE
    _attach_demand_overlay_labels(
        out,
        var,
        import_response,
        employment_response,
        baseline_data,
        shocked_data,
        t_start,
        t_end,
        import_response_off_reason,
    )
    out.attrs["debt_interest"] = bool(debt_interest)
    if debt_interest_detail is not None:
        out.attrs["debt_interest_detail"] = debt_interest_detail
        out.attrs["debt_interest_off"] = dict(DEBT_INTEREST_OFF)
        out.attrs["debt_interest_note"] = DEBT_INTEREST_NOTE
    out.attrs["monetary_conditioning"] = bool(monetary_conditioning)
    if monetary_conditioning:
        out.attrs["monetary_conditioning_on"] = {
            k: {"passthrough": c, "source": src}
            for k, (c, src) in MONETARY_CONDITIONING.items()
        }
        out.attrs["monetary_conditioning_off"] = dict(MONETARY_CONDITIONING_OFF)
        out.attrs["monetary_conditioning_note"] = (
            "Judgement overlay, not model dynamics: Bank Rate's pass-through to "
            "the listed conditioning inputs is imposed from the cited sources; "
            "channels without a sourced coefficient stay at the EFO path."
        )
    # Public borrowing, with a label saying what the figure is worth. Appended
    # columns: nothing above changes.
    attach_borrowing(
        out,
        var,
        baseline_data,
        shocked_data,
        t_start,
        t_end,
        nominal_consistent=nominal_consistent,
        nominal_gdp_pin=nominal_gdp_pin,
        investment_closure=investment_closure,
        debt_interest=debt_interest,
        converged=out.attrs.get("solver_converged", True),
        la_live=la_live,
    )
    if income_loss_response:
        out.attrs["income_loss_response"] = True
        out.attrs["income_loss_response_detail"] = income_loss_detail
        out.attrs["income_loss_response_note"] = demand_overlays.INCOME_LOSS_NOTE
    # The OBR's own published effect, for the levers its table covers.
    attach_headline(
        out,
        var,
        shock_path(shock, periods),
        baseline_data.iloc[t_start : t_end + 1],
        obr_row,
    )
    if cyclical_borrowing:
        out.attrs["cyclical_borrowing"] = True
        attach_cyclical_borrowing(out, baseline_data, t_start, t_end)
        out.attrs["cyclical_borrowing_note"] = CYCLICAL_NOTE
    if policy_response:
        small_model_module.attach_policy_response(out)
    if small_model:
        small_model_module.attach_small_model(out, shock_path(shock, periods))
    elif var == "R":
        out.attrs["small_model"] = False
        out.attrs["small_model_note"] = small_model_module.OFF_NOTE
    return out


# Reform 4 below. CGIPS is in current prices, so the size is a cash size.
GOV_INVESTMENT_REFORM_NAME = (
    "£3bn a quarter Gov Investment (£12bn a year, cash; dead channel)"
)


def run_five_reforms():
    """Run five interesting policy reforms."""

    reforms = []

    # 1. Government spending increase: £5bn/year (£1.25bn/quarter)
    print("Running Reform 1: £5bn government spending increase...")
    df = run_reform(
        name="£5bn Gov Spending",
        var="CGG",
        shock=1250,  # £1.25bn per quarter = £5bn/year
        periods=12,
        investment_closure=False,
    )
    reforms.append(df)

    # 2. Corporation tax cut: -5pp (from 25% to 20%)
    print("Running Reform 2: 5pp corporation tax cut...")
    df = run_reform(
        name="5pp Corp Tax Cut",
        var="TCPRO",
        shock=-0.05,  # -5pp
        periods=12,
        investment_closure=True,
    )
    reforms.append(df)

    # 3. Corporation tax rise: +5pp (from 25% to 30%)
    print("Running Reform 3: 5pp corporation tax rise...")
    df = run_reform(
        name="5pp Corp Tax Rise",
        var="TCPRO",
        shock=0.05,  # +5pp
        periods=12,
        investment_closure=True,
    )
    reforms.append(df)

    # 4. Government investment boost: £3bn a quarter in cash (£12bn a year)
    # Chain: CGIPS (exog) → GGIPS = CGIPS + LAIPS → GGI = 100 * GGIPS / GGIDEF
    # GGIDEF is 105.0 in 2025Q1 and 108.5 in 2027Q4 on the baseline of this
    # run (default closure; solved 26 Nov 2026, October 2026 EFO), so £3bn of
    # cash is about £2.8bn to £2.9bn of real GGI a quarter, about £11bn a year.
    # (Under investment_closure=True the baseline GGIDEF is 97.5 in 2025Q1 and
    # 103.2 in 2027Q4.) An earlier comment here said "GGIDEF ≈ 119, so £3bn
    # nominal is £2.5bn real"; 119 matches neither baseline. The shock was
    # sized from it and is left at 3,000 because tests, the transmission audit
    # and the demo battery all pin CGIPS +3,000. The reform was called "£10bn"
    # until 24 Dec 2026; its name now states its size in cash (issue #93).
    #
    # KNOWN DEAD: the chain stops at GGI. IF has no live equation under the
    # demand closure, so GGI never reaches the GDP identity — delta_IF is
    # exactly zero and delta_GDP is -£2m to -£15m over 8 quarters from 2026Q1
    # (results/site_figures.json, cgips_size_sweep, key 3000). run_reform emits a dead_channel warning for it. Kept in the
    # demo so the defect is visible rather than quietly dropped; do not quote
    # this row as a public-investment multiplier.
    print(
        "Running Reform 4: government investment +£3bn a quarter, £12bn a year "
        "in cash (DEAD CHANNEL — see note)..."
    )
    df = run_reform(
        name=GOV_INVESTMENT_REFORM_NAME,
        var="CGIPS",
        shock=3000,  # £3bn cash a quarter, about £2.8bn real (GGIDEF 105 to 108)
        periods=12,
        investment_closure=False,
    )
    reforms.append(df)

    # 5. Austerity scenario: -£10bn government spending
    print("Running Reform 5: £10bn spending cut...")
    df = run_reform(
        name="£10bn Spending Cut",
        var="CGG",
        shock=-2500,  # -£2.5bn per quarter
        periods=12,
        investment_closure=False,
    )
    reforms.append(df)

    return pd.concat(reforms, ignore_index=True)


def create_visualisations(results: pd.DataFrame, output_dir: str = None):
    """Create reform impact visualisations."""

    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "outputs"
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)

    # Set style
    plt.style.use("seaborn-v0_8-whitegrid")

    reforms = results["reform"].unique()
    colors = plt.cm.tab10(np.linspace(0, 1, len(reforms)))
    color_map = dict(zip(reforms, colors))

    # Figure 1: GDP impact over time (£bn)
    fig, ax = plt.subplots(figsize=(12, 6))
    for reform in reforms:
        df = results[results["reform"] == reform]
        ax.plot(
            df["period"],
            df["delta_gdp_bn"],
            label=reform,
            color=color_map[reform],
            linewidth=2,
        )
    ax.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax.set_xlabel("Quarter", fontsize=12)
    ax.set_ylabel("Change in GDP (£bn)", fontsize=12)
    ax.set_title(
        "GDP Impact of Policy Reforms\n(This model, not the OBR's published effect)",
        fontsize=14,
    )
    ax.legend(loc="best", fontsize=10)
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(output_dir / "reform_gdp_impact.png", dpi=150)
    plt.close()
    print(f"Saved: {output_dir / 'reform_gdp_impact.png'}")

    # Figure 2: GDP impact (% change)
    fig, ax = plt.subplots(figsize=(12, 6))
    for reform in reforms:
        df = results[results["reform"] == reform]
        ax.plot(
            df["period"],
            df["pct_gdp"],
            label=reform,
            color=color_map[reform],
            linewidth=2,
        )
    ax.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax.set_xlabel("Quarter", fontsize=12)
    ax.set_ylabel("Change in GDP (%)", fontsize=12)
    ax.set_title(
        "GDP Impact of Policy Reforms (% Change)\n(This model, not the OBR's published effect)",
        fontsize=14,
    )
    ax.legend(loc="best", fontsize=10)
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(output_dir / "reform_gdp_pct.png", dpi=150)
    plt.close()
    print(f"Saved: {output_dir / 'reform_gdp_pct.png'}")

    # Figure 3: Final period comparison (bar chart)
    final_period = results["period"].iloc[-1]
    final_results = results[results["period"] == final_period].copy()

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(final_results))
    bars = ax.bar(
        x,
        final_results["delta_gdp_bn"],
        color=[color_map[r] for r in final_results["reform"]],
    )
    ax.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels(final_results["reform"], rotation=30, ha="right")
    ax.set_ylabel("Change in GDP in that quarter (£bn)", fontsize=12)
    # Final-quarter deltas, not cumulative: each bar is GDP in final_period
    # minus its baseline value in the same quarter.
    ax.set_title(
        f"GDP impact in {final_period}\n(This model, not the OBR's published effect)",
        fontsize=14,
    )

    # Add value labels
    for bar, val in zip(bars, final_results["delta_gdp_bn"]):
        height = bar.get_height()
        ax.annotate(
            f"{val:+.1f}",
            xy=(bar.get_x() + bar.get_width() / 2, height),
            xytext=(0, 3 if height >= 0 else -12),
            textcoords="offset points",
            ha="center",
            va="bottom" if height >= 0 else "top",
            fontsize=10,
        )

    plt.tight_layout()
    plt.savefig(output_dir / "reform_comparison.png", dpi=150)
    plt.close()
    print(f"Saved: {output_dir / 'reform_comparison.png'}")

    # Figure 4: Spending vs Tax reforms
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    # Spending reforms
    spending_reforms = [
        "£5bn Gov Spending",
        GOV_INVESTMENT_REFORM_NAME,
        "£10bn Spending Cut",
    ]
    for reform in spending_reforms:
        if reform in reforms:
            df = results[results["reform"] == reform]
            ax1.plot(df["period"], df["delta_gdp_bn"], label=reform, linewidth=2)
    ax1.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax1.set_xlabel("Quarter")
    ax1.set_ylabel("Change in GDP (£bn)")
    ax1.set_title("Spending Policy Reforms")
    ax1.legend()
    ax1.tick_params(axis="x", rotation=45)

    # Tax reforms
    tax_reforms = ["5pp Corp Tax Cut", "5pp Corp Tax Rise"]
    for reform in tax_reforms:
        if reform in reforms:
            df = results[results["reform"] == reform]
            ax2.plot(df["period"], df["delta_gdp_bn"], label=reform, linewidth=2)
    ax2.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax2.set_xlabel("Quarter")
    ax2.set_ylabel("Change in GDP (£bn)")
    ax2.set_title("Corporation Tax Reforms")
    ax2.legend()
    ax2.tick_params(axis="x", rotation=45)

    plt.tight_layout()
    plt.savefig(output_dir / "reform_spending_vs_tax.png", dpi=150)
    plt.close()
    print(f"Saved: {output_dir / 'reform_spending_vs_tax.png'}")

    return output_dir


def main():
    """Run all reforms and create visualisations."""
    print("=" * 70)
    print("OBR MODEL: POLICY REFORM ANALYSIS")
    print("=" * 70)
    print()

    # Run reforms
    results = run_five_reforms()

    # Save results
    output_dir = Path(__file__).parent.parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    results.to_csv(output_dir / "reform_results.csv", index=False)
    print(f"\nSaved results: {output_dir / 'reform_results.csv'}")

    # Create visualisations
    print("\nCreating visualisations...")
    create_visualisations(results, output_dir)

    # Print summary
    print("\n" + "=" * 70)
    print("SUMMARY: GDP in the first four quarters, £bn")
    print(
        "OBR published = the OBR's own multiplier times the shock, not a model result"
    )
    print("=" * 70)
    pad = results["reform"].str.len().max() + 2
    print(f"{'':<{pad}}{'OBR published':>14}{'This model':>12}")
    for reform, run in results.groupby("reform", sort=False):
        first = run.iloc[:4]
        # Missing for a lever the OBR's table does not cover (corporation tax).
        obr = first["obr_published_gdp_m"].sum(min_count=4) / 1000
        shown = "none" if np.isnan(obr) else f"{obr:+.2f}"
        print(f"{reform:<{pad}}{shown:>14}{first['delta_gdp_bn'].sum():>+12.2f}")

    return results


if __name__ == "__main__":
    main()
