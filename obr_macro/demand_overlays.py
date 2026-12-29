"""Demand overlays: import leakage and an employment response.

Both are labelled as judgement overlays in ``df.attrs``. The import overlay is
on by default since 26 December 2026, wherever it can be combined with the
other options (``reform_analysis.import_response_default``); the employment
overlay is opt-in. They answer two points raised in review of the OBR's October 2025 listing:

* Imports. Total imports ``M`` have no equation, and non-oil goods imports
  are the residual ``MNOG = M - MS - MOIL`` (l.217). A demand expansion
  therefore leaves ``M`` unchanged, and any rise in services or oil imports
  lowers measured goods imports one for one.
* Employment. Total employment is ``ETLFS = 1000 * HWA / AVH`` (l.153) with
  hours ``HWA`` and average hours ``AVH`` both inputs, so it does not respond
  to output. The listing's estimated labour-demand equation is for market
  sector employment ``EMS`` (l.145), which no equation links to ``ETLFS``.

Each overlay is written in deviation form against the solved baseline and
applied to the shocked run only, so the baseline (and every result with the
flags off) is unchanged. Baseline paths enter as ``*_BASE`` columns added to
the shocked solver's data.
"""

from __future__ import annotations

import numpy as np

from obr_macro.transpiler import EViewsTranspiler

# --- Imports -----------------------------------------------------------------
# Goods. The listing has NO estimated goods-import equation (the l.215 comment
# "Changed to enable indirect T2 fix" marks where one was replaced by the
# residual). What it does publish is the goods import content of each demand
# component, MGTFE (l.211, "index of final demand weighted by import
# intensity (goods)" in the variable list). For the four domestic demand
# components its weights and the services weights MSTFE (l.219) sum to the
# total import-content weights of l.195-l.201 (0.176 + 0.081 = 0.257 for
# consumption, 0.064 + 0.030 = 0.094 for government consumption, likewise
# investment and stockbuilding; the goods-export weights do not sum this
# way).
#
# Whether those goods weights cover oil cannot be settled from the listing:
#   - for: the total weights are scaled against ALL imports, oil included
#     (MINTY, l.209), and goods plus services weights sum to them;
#   - against: l.211's export term is non-oil goods exports XNOG only (the
#     total weight is on XOIL + XNOG), and the relative price beside it
#     (PMGREL, l.213) uses the non-oil goods import price PMNOG;
#   - the baseline levels do not decide it: over 2025Q1-2027Q4 goods imports
#     are 1.04 to 1.06 times MGTFE with oil and 0.92 to 0.97 times without.
#
# The overlay takes the reading that cannot count oil twice. It holds the
# intensity of ALL goods imports, (MNOG + MOIL) / MGTFE, at its baseline
# path (an elasticity of 1 with respect to import-weighted demand) and takes
# off the oil imports the listing already computes (l.353, l.358). Until
# 22 Nov 2026 it scaled non-oil goods alone and added the oil response on
# top; oil demand has an elasticity of 1.9 to non-oil GVA in l.353, so total
# goods imports then ran above the unit-elastic path. The cost of the
# present reading, if the weights are in fact non-oil: for government
# consumption of 1% of GDP total imports are GBP 107m to 186m a quarter
# lower from quarter 2 (and GBP 54m higher in quarter 1) than under the
# earlier form. The weights are the OBR's; the unit elasticity is this
# repo's judgement (constant import content), not an estimate.
IMPORT_RESPONSE_GOODS_ELASTICITY = 1.0
_GOODS_SRC = (
    "MNOG = (MNOG_BASE + MOIL_BASE) * (MGTFE / MGTFE_BASE) ^ {elasticity} - MOIL"
)

# Services. The listing's own estimated equation, l.223, written as a
# deviation from the baseline. It is linear in logs, so the terms in the
# relative price PMSREL, the specialisation index SPECX, the dummies and the
# constant cancel when those are held at baseline, leaving the MSTFE and
# lagged-MS terms with the published coefficients (long-run elasticity
# 1.079017). In levels the equation is dropped in this replication because
# PMSREL and SPECX have no data; the deviation form needs neither.
SERVICES_IMPORT_COEFFICIENTS = {
    "dlog_mstfe": (0.819114, 0.389511, -0.525436, 0.288639),
    "dlog_ms_lag1": -0.271392,
    "error_correction": -0.171294,
    "long_run_mstfe": 1.079017,
}
_c = SERVICES_IMPORT_COEFFICIENTS
_SERVICES_SRC = (
    "MS = MS_BASE * exp(log(MS(-1) / MS_BASE(-1))"
    + "".join(
        f" + ({coef}) * (dlog(MSTFE{lag}) - dlog(MSTFE_BASE{lag}))"
        for coef, lag in zip(_c["dlog_mstfe"], ("", "(-1)", "(-2)", "(-3)"))
    )
    + f" + ({_c['dlog_ms_lag1']}) * (dlog(MS(-1)) - dlog(MS_BASE(-1)))"
    + f" + ({_c['error_correction']}) * (log(MS(-1) / MS_BASE(-1))"
    + f" - {_c['long_run_mstfe']} * log(MSTFE(-1) / MSTFE_BASE(-1))))"
)
# l.217 inverted: with goods and services imports determined, total imports
# are their sum plus oil imports (MOIL, l.358, already live).
_TOTAL_SRC = "M = MNOG + MS + MOIL"

IMPORT_RESPONSE_BASE_VARS = ("MNOG", "MOIL", "MGTFE", "MS", "MSTFE")
IMPORT_RESPONSE_REPORT_VARS = ("M", "MNOG", "MS", "MOIL")
# Shocking one of these directly would fight the overlay's own equations.
IMPORT_RESPONSE_EXCLUDED_VARS = frozenset({"M", "MNOG", "MS", "MOIL"})
# Attached to every result that leaves the overlay off.
IMPORTS_HELD_NOTE = (
    "Imports do not respond in this run (import_response is off). "
    "The published listing has no equation for total imports M, so M stays at "
    "its baseline value and the whole change in demand falls on UK output. "
    "Where a shock reaches GDP only through consumption (household taxes, "
    "benefits, Bank Rate), the real GDP change equals the consumption change. "
    "Some of a change in demand would normally fall on imports, so this "
    "overstates the size of the GDP effect. import_response=True adds a "
    "labelled estimate of the import response."
)
IMPORT_RESPONSE_NOTE = (
    "Judgement overlay, not the shipped listing (which holds total imports M "
    "exogenous). Applied to the shocked run only, as deviations from the "
    "solved baseline. Services imports follow the listing's own estimated "
    "equation (l.223) with relative prices and the specialisation index held "
    "at baseline. Goods imports, oil included, move in proportion to "
    "import-weighted demand MGTFE (l.211): the weights are the OBR's, the "
    f"elasticity of {IMPORT_RESPONSE_GOODS_ELASTICITY:g} is this repo's "
    "assumption because the listing has no estimated goods-import equation. "
    "Non-oil goods imports are that total less the oil imports the listing "
    "already computes (l.353, l.358), so oil is counted once. Total imports "
    "become M = MNOG + MS + MOIL (l.217 inverted). Import "
    "prices and exports do not respond. Measured under the default "
    "nominal-GDP pin only."
)

# --- Employment --------------------------------------------------------------
# The listing's only estimated labour-demand equation is dlog(EMS), l.145:
# market sector employment on lagged market sector GVA (short-run 0.171, unit
# long-run elasticity through an error-correction term of 0.0062 a quarter)
# and the real product wage. It is live in this replication. The overlay adds
# the missing bridge to total employment: the baseline-to-shock change in EMS
# is passed one for one to ETLFS, by scaling hours worked HWA with average
# hours AVH held (so l.153 stays live and holds exactly). General government
# employment EGG has no equation and stays at baseline. The EMS equation is
# the OBR's; the one-for-one bridge is this repo's judgement.
_HOURS_SRC = "HWA = HWA_BASE * (1 + (EMS - EMS_BASE) / ETLFS_BASE)"

EMPLOYMENT_RESPONSE_BASE_VARS = ("HWA", "EMS", "ETLFS")
EMPLOYMENT_RESPONSE_REPORT_VARS = ("EMS", "ETLFS", "ULFS", "LFSUR")
EMPLOYMENT_RESPONSE_EXCLUDED_VARS = frozenset({"HWA", "AVH", "ETLFS", "EMS"})
EMPLOYMENT_RESPONSE_NOTE = (
    "Judgement overlay, not the shipped listing (which sets total employment "
    "from hours inputs, ETLFS = 1000*HWA/AVH, l.153). Applied to the shocked "
    "run only. Market sector employment EMS follows the listing's own "
    "estimated equation (l.145: lagged market sector GVA, short-run 0.171, "
    "unit long-run elasticity closing at 0.6% a quarter). The overlay passes "
    "the change in EMS one for one to total employment by scaling hours "
    "worked with average hours held; that bridge is this repo's assumption, "
    "since no published equation links EMS to ETLFS. Unemployment then moves "
    "through the labour-force identity (l.163) with participation and "
    "population held. It reaches consumption through the unemployment term "
    "of l.4 and earnings through l.232. It does not reach the wage bill or "
    "household income: WFP (l.589) is dropped in this replication for "
    "missing inputs. Government employment does not respond."
)
# Measured 27 Dec 2026 (October 2026 EFO, +1% of GDP on CGG for 12 quarters,
# results/demand_overlays.json): government GVA takes about 57% of the shock
# (l.760, from its ONS level) and market sector GVA rises by 0.4% to 0.5%, so
# l.145 raises employment. The real-product-wage term adds next to nothing.
# Until 27 December 2026 the GGVA level was a seed of 20% of GDP, about three
# quarters too high. Government GVA then took 94% to 96% of the shock and
# employment fell by up to 19.7 thousand with import_response on.
EMPLOYMENT_RESPONSE_CGG_WARNING = (
    "This is a partial jobs figure for government spending. It covers market "
    "sector jobs only: government employment has no equation in the listing, "
    "so people the government hires with the money are not counted. For +1% "
    "of GDP, employment is 34 thousand higher after a year and 61 thousand "
    "higher after three with import_response on, as it is by default, and 47 "
    "and 88 thousand higher with it off. Passing market sector jobs one for "
    "one to total employment is this repo's assumption."
)


# --- Income losses -------------------------------------------------------------
# The listing's consumption equation (l.4) moves with any change in income alike.
# UK households say they react far more to a loss than to a gain. Bunn, Le Roux,
# Reinold and Surico (2017), Bank of England Staff Working Paper 645, asked about
# actual unexpected income changes over the past 12 months, four survey waves:
# the mean share passed into spending is 0.64 for losses (N = 1,172) and 0.14
# for gains (p. 8, PDF page 10). For losses put down to higher taxes or lower
# benefits it is 0.71, but on 119 answers in one wave (Table B1), so the headline
# 0.64 is used. The listing already gives about 0.14 in the first year, so gains
# are left alone. Shares of 0.55, 0.64 and 0.71 from the same study were all
# tried. The headline is used although 0.55 lands nearest the OBR's multiplier.
INCOME_LOSS_SHARE = 0.64
INCOME_LOSS_VARS = ("TYEM", "EENIC", "CGSB", "HHDI_ADDFACTOR")
INCOME_LOSS_SOURCE = (
    "Bunn, Le Roux, Reinold and Surico (2017), 'The consumption response to "
    "positive and negative income changes', Bank of England Staff Working "
    "Paper No. 645, p. 8"
)
INCOME_LOSS_NOTE = (
    "Judgement overlay, off by default. Households cut spending by "
    f"{INCOME_LOSS_SHARE:.0%} of the income they lose, from the first quarter "
    "and for as long as the loss lasts, instead of the listing's slower "
    "response. The share is a survey average for unexpected losses over 12 "
    "months; holding it beyond the first year is our assumption. Income gains "
    "are unchanged. Re-estimating the listing's equation on ONS data does not "
    "support a larger response to income in general (docs/income_losses.md). "
    "Source: " + INCOME_LOSS_SOURCE + "."
)


class OverlayUnavailable(RuntimeError):
    """The overlay cannot be computed for this run's data or solve window."""


def _parse(src: str):
    return EViewsTranspiler().parse_equation(src)


def _add_baseline_columns(shocked, baseline_data, names) -> None:
    for name in names:
        values = baseline_data[name].astype(float).to_numpy()
        shocked.data[f"{name}_BASE"] = values


def _replace_equation(shocked, var: str, src: str) -> None:
    """Swap ``var``'s equation (if any) for ``src`` on this solver only.

    ``clone()`` gives each solver its own equation list, so the cached
    template and the baseline are untouched.
    """
    if any(key[0] == var for key in (getattr(shocked, "anchor_terms", None) or {})):
        raise RuntimeError(
            f"{var} carries an anchoring residual; the overlay equation would "
            "inherit it and no longer be a pure deviation from baseline."
        )
    shocked.swap_closure(var, _parse(src))


def _require_finite(baseline_data, names, t_start, t_end, overlay: str) -> None:
    window = baseline_data.iloc[t_start : t_end + 1]
    bad = [
        n
        for n in names
        if n not in window.columns
        or not np.all(np.isfinite(window[n].astype(float).to_numpy()))
        or np.any(window[n].astype(float).to_numpy() <= 0)
    ]
    if bad:
        raise OverlayUnavailable(
            f"{overlay} needs a finite, positive baseline path for "
            f"{', '.join(bad)} over the solve window."
        )


def apply_import_response(shocked, baseline_data, t_start: int, t_end: int) -> None:
    """Make imports respond to demand on the shocked solver (see module doc)."""
    _require_finite(
        baseline_data, IMPORT_RESPONSE_BASE_VARS, t_start, t_end, "import_response"
    )
    _add_baseline_columns(shocked, baseline_data, IMPORT_RESPONSE_BASE_VARS)
    _replace_equation(
        shocked, "MNOG", _GOODS_SRC.format(elasticity=IMPORT_RESPONSE_GOODS_ELASTICITY)
    )
    _replace_equation(shocked, "MS", _SERVICES_SRC)
    _replace_equation(shocked, "M", _TOTAL_SRC)


def apply_employment_response(shocked, baseline_data, t_start: int, t_end: int) -> None:
    """Link total employment to market sector employment on the shocked solver."""
    _require_finite(
        baseline_data,
        EMPLOYMENT_RESPONSE_BASE_VARS,
        t_start,
        t_end,
        "employment_response",
    )
    if "EMS" not in shocked.eq_for_var:
        raise RuntimeError(
            "employment_response needs the listing's dlog(EMS) equation "
            "(l.145) to be live."
        )
    _add_baseline_columns(shocked, baseline_data, EMPLOYMENT_RESPONSE_BASE_VARS)
    _replace_equation(shocked, "HWA", _HOURS_SRC)


def apply_income_loss_response(
    shocked, baseline_data, listing_data, t_start: int, t_end: int
) -> dict:
    """Top consumption up to the surveyed share of the income households lose.

    ``listing_data`` is the same shock already solved on the listing's own
    equation. Its whole response is kept (income, wealth, rates); only the
    part of the surveyed cut it falls short of is added. Quarters with no
    income loss, or where the listing already gives more, are unchanged.
    """
    names = ("CONS", "RHHDI")
    _require_finite(baseline_data, names, t_start, t_end, "income_loss_response")
    _require_finite(listing_data, names, t_start, t_end, "income_loss_response")
    base_cons, base_income = (baseline_data[n].astype(float) for n in names)
    cons, income = (listing_data[n].astype(float) for n in names)
    loss = np.maximum(0.0, (base_income - income).to_numpy())
    listing_cut = (base_cons - cons).to_numpy()
    extra = np.where(
        loss > 0, np.maximum(0.0, INCOME_LOSS_SHARE * loss - listing_cut), 0.0
    )
    outside = np.ones(len(extra), dtype=bool)
    outside[t_start : t_end + 1] = False
    extra[outside] = 0.0
    shocked.data["CONS_LISTING"] = cons.to_numpy()
    shocked.data["CONS_EXTRA_CUT"] = extra
    # The listing's path already carries any anchoring residual on CONS.
    # clone() shares anchor_terms with the cached template: copy, never mutate.
    terms = getattr(shocked, "anchor_terms", None)
    if terms:
        shocked.anchor_terms = {k: v for k, v in terms.items() if k[0] != "CONS"}
    _replace_equation(shocked, "CONS", "CONS = CONS_LISTING - CONS_EXTRA_CUT")
    window = slice(t_start, t_end + 1)
    return {
        "share": INCOME_LOSS_SHARE,
        "source": INCOME_LOSS_SOURCE,
        "real_income_loss_m": loss[window].tolist(),
        "listing_spending_cut_m": listing_cut[window].tolist(),
        "extra_spending_cut_m": extra[window].tolist(),
    }


def require_overlay_equations_live(
    report, import_response, employment_response, income_loss_response=False
):
    """Raise if the shocked solve dropped an equation an overlay relies on.

    ``solve`` tolerates a non-finite MS or EMS (both are known to drop in some
    windows), which would turn an overlay into a silent zero response.
    """
    if report is None:
        return
    needed = set()
    if import_response:
        needed |= {"M", "MNOG", "MS", "MGTFE", "MSTFE"}
    if employment_response:
        needed |= {"HWA", "EMS", "ETLFS"}
    if income_loss_response:
        needed |= {"CONS", "RHHDI"}
    dropped = sorted(needed & set(report.get("dropped", ())))
    if dropped:
        raise OverlayUnavailable(
            f"overlay equation(s) {', '.join(dropped)} evaluated non-finite and "
            "were dropped in the shocked solve; the overlay response would be "
            "silently incomplete."
        )


def overlay_deltas(baseline_data, shocked_data, names, t_start: int, t_end: int):
    """Per-quarter shocked-minus-baseline paths for ``names`` over the window."""
    window = slice(t_start, t_end + 1)
    return {
        name: (
            shocked_data.iloc[window][name].astype(float)
            - baseline_data.iloc[window][name].astype(float)
        ).tolist()
        for name in names
    }


def import_response_detail(baseline_data, shocked_data, t_start, t_end) -> dict:
    deltas = overlay_deltas(
        baseline_data, shocked_data, IMPORT_RESPONSE_REPORT_VARS, t_start, t_end
    )
    return {
        "goods_elasticity": IMPORT_RESPONSE_GOODS_ELASTICITY,
        "goods_source": "import-content weights MGTFE, OBR model code l.211; "
        "unit elasticity assumed for goods imports including oil; non-oil "
        "goods are that total less the listing's oil imports",
        "services_coefficients": dict(SERVICES_IMPORT_COEFFICIENTS),
        "services_source": "OBR model code l.223, deviation form",
        "delta_m": {name: deltas[name] for name in IMPORT_RESPONSE_REPORT_VARS},
    }


def employment_response_detail(baseline_data, shocked_data, t_start, t_end) -> dict:
    deltas = overlay_deltas(
        baseline_data, shocked_data, EMPLOYMENT_RESPONSE_REPORT_VARS, t_start, t_end
    )
    return {
        "source": "OBR model code l.145 (dlog(EMS)); one-for-one bridge to "
        "ETLFS assumed",
        "delta_ems_thousands": deltas["EMS"],
        "delta_etlfs_thousands": deltas["ETLFS"],
        "delta_ulfs_thousands": deltas["ULFS"],
        "delta_lfsur_pp": deltas["LFSUR"],
    }


def services_imports_partial_response(ms_base, mstfe_base, mstfe_shocked):
    """Services-import change l.223 implies for a given MSTFE path.

    A partial calculation with no feedback: it applies the deviation form of
    l.223 to baseline and shocked import-weighted demand over the window
    (deviations are zero before it). Used to say what the published model,
    where l.223 is live and total imports are fixed, would do to the goods
    residual under a run in which imports did not respond.
    """
    c = SERVICES_IMPORT_COEFFICIENTS
    m = np.log(np.asarray(mstfe_shocked, float) / np.asarray(mstfe_base, float))
    d = np.zeros(len(m))

    def at(path, i):
        return path[i] if i >= 0 else 0.0

    for t in range(len(m)):
        step = sum(
            coef * (at(m, t - k) - at(m, t - k - 1))
            for k, coef in enumerate(c["dlog_mstfe"])
        )
        step += c["dlog_ms_lag1"] * (at(d, t - 1) - at(d, t - 2))
        step += c["error_correction"] * (
            at(d, t - 1) - c["long_run_mstfe"] * at(m, t - 1)
        )
        d[t] = at(d, t - 1) + step
    return (np.asarray(ms_base, float) * (np.exp(d) - 1.0)).tolist()
