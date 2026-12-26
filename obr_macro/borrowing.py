"""The change in public borrowing a run reports, and what it is worth.

``run_reform`` appends these columns to its result. Every figure is the
shocked run minus the baseline, £m in that quarter, current prices.

Sign convention: a positive borrowing or deficit figure means MORE borrowing.
Spending and receipts are positive when they rise, so a tax rise that works
has ``delta_pscr_m`` positive and ``delta_psnb_m`` negative.

The identity is the listing's (l.510 and l.536)::

    PSCB    = PSCR - PSCE - DEP
    PSNBNSA = -PSCB + PSNI

so ``delta_psnb_m = delta_psce_m - delta_pscr_m + delta_dep_m + delta_psni_m``.
Depreciation ``DEP`` is part of it. It moves only when imputed government
consumption (``RCGIM``, ``RLAIM``) is shocked.

No tax or national insurance line in the listing has an equation that reads
income, prices or spending. So receipts move only by what the user puts in,
and debt interest does not respond to borrowing unless ``debt_interest=True``.
That is why each figure carries a label (``LABELS``) and a reason. There are
two: one for the public sector figures, one for the split between central and
local government, because in some runs one is right and the other is not.

The table below was written from solves of every entry, not from the listing
alone; ``tests/test_borrowing.py`` repeats them. An instrument or option that
is not in it returns no figures.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

COMPLETE = "complete_within_listing"
ACCOUNTING = "accounting_only"
ARTEFACT = "artefact"
NOT_MODELLED = "not_modelled"
NOT_ASSESSED = "not_assessed"

LABELS = {
    COMPLETE: (
        "The shock moves borrowing by the amount entered and moves no income, "
        "price or activity series, so the listing has nothing further to add."
    ),
    ACCOUNTING: (
        "The amount entered reaches borrowing, but the run leaves out a known "
        "effect: usually that receipts do not respond to the change in activity."
    ),
    ARTEFACT: (
        "The figure is produced by a total held fixed or a residual line. Do "
        "not quote it as the effect of the policy."
    ),
    NOT_MODELLED: "The model has no route from this shock to borrowing. No figure.",
    NOT_ASSESSED: "This shock or option was not checked, or did not converge. No figure.",
}
# Labels under which the figures are withheld (NaN; null in JSON).
WITHHELD = frozenset({NOT_MODELLED, NOT_ASSESSED})

# Column -> (series, sign). PSCB is a surplus, so its sign is turned round.
TOTAL_COLUMNS = {
    "delta_psnb_m": ("PSNBNSA", 1.0),
    "delta_psce_m": ("PSCE", 1.0),
    "delta_pscr_m": ("PSCR", 1.0),
    "delta_dep_m": ("DEP", 1.0),
    "delta_psni_m": ("PSNI", 1.0),
    "delta_current_deficit_m": ("PSCB", -1.0),
}
SPLIT_COLUMNS = {
    "delta_ggnb_m": ("GGNB", 1.0),
    "delta_cgnb_m": ("CGNB", 1.0),
    "delta_lanb_m": ("LANB", 1.0),
}
LABEL_COLUMNS = (
    "borrowing_label",
    "borrowing_reason",
    "borrowing_split_label",
    "borrowing_split_reason",
)
BORROWING_COLUMNS = (*TOTAL_COLUMNS, *SPLIT_COLUMNS, *LABEL_COLUMNS)

_NO_RECEIPTS = "Receipts do not respond to the change in activity."
_ENTERED = (
    "Borrowing moves by the amount entered, and nothing else in the listing moves."
)

_ABROAD = (
    "Paid abroad. Borrowing moves by the amount entered, and nothing else in "
    "the public accounts moves. The current account does."
)

# Shocks to a receipts line: the revenue is the input, not a result.
_RECEIPTS_LINES = ("TYEM", "EENIC", "VREC", "TXFUEL", "EMPNIC")
_RECEIPTS_REASON = (
    "The revenue is the amount entered, not something the model works out. "
    "Other receipts do not respond to the lower activity it causes."
)
# Payments with no route to income or activity in the listing.
_COMPLETE_LINES = {
    "TROD": _ABROAD,
    "CGNCGA": "Paid abroad. " + _ENTERED,
    "LANCGA": "Paid abroad or to other sectors. " + _ENTERED,
    "DICGOP": _ENTERED + " The listing pays the interest to nobody.",
    "DILAPR": _ENTERED + " The listing pays the interest to nobody.",
    "DIPCOP": _ENTERED + " The listing pays the interest to nobody.",
    "EUVAT": _ABROAD + " The payment ended and is zero in the baseline.",
    "GNP4": _ABROAD + " The payment ended and is zero in the baseline.",
    "NNSCTP": (
        "The revenue is the amount entered, not something the model works out. "
        "Corporation tax receipts move no activity in the listing."
    ),
}
_ACCOUNTING_LINES = {
    **{var: _RECEIPTS_REASON for var in _RECEIPTS_LINES},
    "CGG": "The cash cost of the spending. " + _NO_RECEIPTS,
    "CGSB": "The cash cost of the benefits. " + _NO_RECEIPTS,
    "CGOTR": "The cash cost of the grants. " + _NO_RECEIPTS,
    "LASBHH": "The cash cost of the benefits. " + _NO_RECEIPTS,
    "LAOTRHH": "The cash cost of the grants. " + _NO_RECEIPTS,
    "LASUBP": "The cash cost of the subsidy. " + _NO_RECEIPTS,
    "LASUBPR": "The cash cost of the subsidy. " + _NO_RECEIPTS,
    "CGSUBPR": "The cash cost of the subsidy. " + _NO_RECEIPTS,
    "LATSUB": (
        "The cash cost only. LATSUB is a sum that companies do not see; shock "
        "LASUBP or LASUBPR for a subsidy that is received."
    ),
    "LAPR": (
        "The cash cost only. Real government consumption is not moved, so there "
        "is no activity and no receipts effect; shock CGG for that."
    ),
    "CGIPS": (
        "The cash cost only. Receipts do not respond, and under the default "
        "closure the investment does not reach GDP by itself."
    ),
    "LAIPS": (
        "The cash cost only. Receipts do not respond, and under the default "
        "closure the investment does not reach GDP by itself."
    ),
}
_PAY = (
    "The consumption total was held, so procurement fell to pay for it. "
    "Whether higher pay is funded is a policy assumption the model does not make."
)
_IMPUTED = (
    "Imputed depreciation is not a payment. It should leave borrowing "
    "unchanged; the sector figures moved because procurement is a residual."
)
_ARTEFACT_LINES = {
    "CGWS": _PAY,
    "LAWS": _PAY,
    "RCGIM": _IMPUTED,
    "RLAIM": _IMPUTED,
    "ECNET": (
        "Subsidies fell to offset it, because the listing counts this line in "
        "spending but in no sector's borrowing."
    ),
    "CGP": (
        "Current spending was held, so subsidies fell to offset it. Shock CGG "
        "for government procurement."
    ),
}
_TOTAL_HELD = (
    "The spending total was held (nominal_consistent off), so public sector net "
    "borrowing does not include the shock."
)
_NOT_MODELLED_LINES = {
    "HHDI_ADDFACTOR": (
        "This shock takes money from household income but not into receipts, so "
        "the model shows no change in borrowing. The costing you entered is the "
        "first-round borrowing effect; shock TYEM to pass it through receipts."
    ),
    "TCPRO": (
        "The rate changes investment, but corporation tax receipts have no "
        "equation, so the revenue is not worked out. Shock NNSCTP with a costing."
    ),
    "R": (
        "Neither debt interest nor receipts respond to Bank Rate in the listing, "
        "so the model shows no change in borrowing."
    ),
}
_RL_OFF = (
    "Debt interest does not respond to the gilt yield unless debt_interest=True, "
    "so the model shows no change in borrowing."
)
_RL_ON = (
    "Extra interest on new gilts from the debt_interest overlay only. " + _NO_RECEIPTS
)
_CGG_DEBT_INTEREST = (
    "The cash cost of the spending, plus interest on the extra borrowing from "
    "the debt_interest overlay. " + _NO_RECEIPTS
)
_LA_NOT_SOLVED = "Local authority borrowing could not be solved in this window."
_EMPNIC_SPLIT = (
    "General government borrowing is right. The split is not: local authority pay "
    "rises with the contribution and the listing books it as a central government "
    "saving."
)


def classify(
    var,
    *,
    nominal_consistent=False,
    nominal_gdp_pin=True,
    investment_closure=False,
    debt_interest=False,
    converged=True,
    la_live=True,
):
    """``(label, reason, split_label, split_reason)`` for one run.

    The first pair is for the public sector figures, the second for general,
    central and local government borrowing. The overlays that change activity
    only (conventions, price pass-through, import and employment responses)
    do not change a label: receipts do not respond with them either. The
    debt-interest overlay does change borrowing, and was solved with ``CGG``
    and ``RL`` only, so any other shock with it is not assessed.
    """
    label, reason, split_label, split_reason = _classify(
        var,
        nominal_consistent,
        nominal_gdp_pin,
        investment_closure,
        debt_interest,
        converged,
    )
    if not la_live and split_label not in WITHHELD:
        split_label, split_reason = NOT_ASSESSED, _LA_NOT_SOLVED
    return label, reason, split_label, split_reason


def _classify(
    var,
    nominal_consistent,
    nominal_gdp_pin,
    investment_closure,
    debt_interest,
    converged,
):
    """``classify`` before the check on the local authority identity."""
    if var in _NOT_MODELLED_LINES:
        reason = _NOT_MODELLED_LINES[var]
        return NOT_MODELLED, reason, NOT_MODELLED, reason
    if var == "RL" and not debt_interest:
        return NOT_MODELLED, _RL_OFF, NOT_MODELLED, _RL_OFF

    def nothing(reason):
        return NOT_ASSESSED, reason, NOT_ASSESSED, reason

    if not converged:
        return nothing("Some quarters did not converge.")
    investment = var in ("CGIPS", "LAIPS")
    if investment_closure and not investment:
        return nothing("Not checked for this shock under the investment closure.")
    if not nominal_gdp_pin and not investment_closure:
        return nothing("Not checked under the published closure.")
    if debt_interest and var not in ("RL", "CGG"):
        return nothing("Not checked for this shock with debt_interest=True.")

    if var == "RL":
        label, reason = ACCOUNTING, _RL_ON
    elif var in _ARTEFACT_LINES:
        reason = _ARTEFACT_LINES[var]
        return ARTEFACT, reason, ARTEFACT, reason
    elif var in _COMPLETE_LINES or var in _ACCOUNTING_LINES:
        from .reform_analysis import NOMINAL_SPENDING_LEGS

        if var in NOMINAL_SPENDING_LEGS and not nominal_consistent:
            if investment:
                # The investment itself is a term of l.524 or l.526.
                return (
                    ARTEFACT,
                    _TOTAL_HELD,
                    ACCOUNTING,
                    "The cash cost only. " + _NO_RECEIPTS,
                )
            return ARTEFACT, _TOTAL_HELD, ARTEFACT, _TOTAL_HELD
        if var in _COMPLETE_LINES:
            label, reason = COMPLETE, _COMPLETE_LINES[var]
        elif investment and investment_closure:
            label, reason = ACCOUNTING, "The cash cost only. " + _NO_RECEIPTS
        elif debt_interest:  # CGG, by the check above
            label, reason = ACCOUNTING, _CGG_DEBT_INTEREST
        else:
            label, reason = ACCOUNTING, _ACCOUNTING_LINES[var]
    else:
        return nothing(f"{var} was not checked.")

    if var == "EMPNIC":
        return label, reason, ARTEFACT, _EMPNIC_SPLIT
    if var == "DIPCOP":
        return (
            label,
            reason,
            label,
            "Public corporations pay it, so general government borrowing does not "
            "move. Their own account (PCNB) is not solved.",
        )
    return label, reason, label, reason


def attach_borrowing(out, var, baseline_data, shocked_data, t_start, t_end, **options):
    """Append ``BORROWING_COLUMNS`` to a ``run_reform`` result, in place.

    Existing columns are not touched. A figure whose label is in ``WITHHELD``,
    or whose series is missing, is NaN and never zero.
    """
    needed = [s for s, _ in (*TOTAL_COLUMNS.values(), *SPLIT_COLUMNS.values())]
    missing = [
        s
        for s in needed
        if s not in baseline_data.columns or s not in shocked_data.columns
    ]
    label, reason, split_label, split_reason = classify(var, **options)
    if missing and label not in WITHHELD:
        reason = split_reason = "Not in the databank: " + ", ".join(missing) + "."
        label = split_label = NOT_ASSESSED
    window = slice(t_start, t_end + 1)
    for columns, tag in ((TOTAL_COLUMNS, label), (SPLIT_COLUMNS, split_label)):
        for column, (series, sign) in columns.items():
            if tag in WITHHELD:
                out[column] = np.nan
                continue
            delta = pd.to_numeric(shocked_data[series].iloc[window]).to_numpy(
                dtype=float
            ) - pd.to_numeric(baseline_data[series].iloc[window]).to_numpy(dtype=float)
            # + 0.0 turns -0.0 into 0.0.
            out[column] = sign * delta + 0.0
    for column, value in zip(
        LABEL_COLUMNS, (label, reason, split_label, split_reason), strict=True
    ):
        out[column] = value


# Borrowing falls by this share of GDP when GDP is 1% higher relative to
# potential: in the same year, and additionally a year later. OBR Working
# Paper No. 3, "Cyclically adjusting the public finances" (June 2012), whose
# abstract gives 0.5 and a lagged 0.2 for net borrowing. Read from the abstract
# as quoted by a web search on 26 December 2026; the paper itself was not
# opened, and whether the OBR still uses these values was not confirmed.
CYCLICAL_COEFFICIENTS = (0.5, 0.2)
CYCLICAL_COLUMNS = ("delta_psnb_cyclical_m", "delta_psnb_after_cyclical_m")
CYCLICAL_NOTE = (
    "Judgement overlay, not model dynamics: receipts and welfare spending are "
    "assumed to respond to the change in GDP as they do over an average "
    "economic cycle (0.5% of GDP per 1% in the same year and 0.2% a year later, "
    "OBR Working Paper No. 3, 2012). The effect is only as good as the run's "
    "change in GDP."
)


def attach_cyclical_borrowing(out, baseline_data, t_start, t_end):
    """Add the borrowing effect of the run's own change in GDP, in place.

    ``delta_psnb_cyclical_m`` is negative when GDP rises.
    ``delta_psnb_after_cyclical_m`` adds it to ``delta_psnb_m``. The published
    coefficients are annual; here each quarter uses that quarter's change in
    GDP and the change four quarters earlier. Potential output is unchanged in
    every run, so the change in GDP is the change in the output gap.

    Filled only where the run's borrowing figure is ``accounting_only`` or
    ``complete_within_listing``. Elsewhere the first-round cost is missing or
    wrong, so a total would be too.
    """
    now, later = CYCLICAL_COEFFICIENTS
    share = out["pct_gdp"].to_numpy(dtype=float) / 100.0
    year_ago = np.concatenate([np.zeros(4), share])[: len(share)]
    nominal = pd.to_numeric(baseline_data["GDPMPS"].iloc[t_start : t_end + 1]).to_numpy(
        dtype=float
    )
    effect = -(now * share + later * year_ago) * nominal + 0.0
    usable = out["borrowing_label"].isin([ACCOUNTING, COMPLETE]).to_numpy()
    out["delta_psnb_cyclical_m"] = np.where(usable, effect, np.nan)
    out["delta_psnb_after_cyclical_m"] = (
        out["delta_psnb_m"] + out["delta_psnb_cyclical_m"]
    )
