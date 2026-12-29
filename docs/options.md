---
icon: material/tune-variant
---

# Options and overlays

`run_reform` is the one entry point. This page lists every keyword argument it takes, with its default, what it does and where it is explained in depth. The signature is in [`obr_macro/reform_analysis.py`](https://github.com/PolicyEngine/obr-macroeconomic-model/blob/main/obr_macro/reform_analysis.py); the full docstring is on the [API reference](api.md) page.

```python
run_reform(
    name, var, shock,
    start="2025Q1", end="2027Q4", periods=12,
    investment_closure=False,
    published_conventions=False,
    nominal_gdp_pin=None,
    monetary_conditioning=False,
    price_passthrough=False,
    nominal_consistent=None,
    import_response=None,
    employment_response=False,
    debt_interest=False,
    cyclical_borrowing=False,
    small_model=None,
    policy_response=False,
    obr_row=None,
    income_loss_response=False,
)
```

The arguments fall into three groups: what to shock, how the model is closed, and judgement overlays. Line numbers such as l.690 refer to lines of the OBR's published model listing. The EFO is the OBR's Economic and fiscal outlook, whose forecast is the baseline. An add-factor is a fixed term added to an equation to move its result onto a chosen path.

!!! warning "Two judgement overlays are on by default"
    Ten options add assumptions that are **not** in the OBR's published listing: `published_conventions`, `monetary_conditioning`, `price_passthrough`, `import_response`, `employment_response`, `debt_interest`, `cyclical_borrowing`, `small_model`, `policy_response` and `income_loss_response`. `import_response` and `small_model` are on by default wherever they apply, since 26 December 2026 ([why](decisions.md)); the other eight are off. `import_response=False, small_model=False` gives the published listing alone. When one is on, `df.attrs` carries a note saying it is a labelled judgement overlay, not model dynamics. Quote such a result as "the model plus this assumption".

## :material-target: What to shock { #what-to-shock }

| Argument | Default | What it does |
|---|---|---|
| `name` | required | A label. It is copied into the `reform` column of the output. |
| `var` | required | The variable to shock. It must be exogenous (no equation computes it), or the virtual instrument `"HHDI_ADDFACTOR"` for an externally costed household reform. A variable that is missing or non-finite over the shocked window raises an error rather than returning a zero effect. |
| `shock` | required | The size of the shock, in the units of `var`. It is added to the variable. A single number is applied for `periods` quarters from `start`. A list gives one value per quarter from `start`, and its length overrides `periods`. For `HHDI_ADDFACTOR`, values are £m a quarter and positive means revenue raised, so household income falls. |
| `start` | `"2025Q1"` | First quarter of the shock and of the solve window. |
| `end` | `"2027Q4"` | Last quarter of the solve window. The output has one row per quarter from `start` to `end`. |
| `obr_row` | `None` | Only for `HHDI_ADDFACTOR`: `"tax"` or `"welfare"`, the row of the OBR's table for this costing. It sets the `obr_published_*` columns and changes nothing else. With `None` a household costing has no published figure, and the result says to pass this. For any other lever, or any other value, it raises an error. |
| `periods` | `12` | How many quarters a single-number shock lasts. Ignored when `shock` is a list. If the shock runs past `end`, the extra quarters are not solved and `df.attrs["horizon_warning"]` says so. |

Units and sign conventions for the common instruments are on the [worked examples](examples.md) page.

!!! info "The OBR's published effect is always beside the model's"
    For the levers the OBR's November 2023 table covers, the result has three `obr_published_*` columns, with no option to set, except for a household costing (`obr_row`, below). They replace nothing and nothing is solved for them ([which figure to quote](getting-started.md#which-figure-to-quote)). `published_conventions=True` is different: it solves the model again so that `delta_gdp_m` itself follows the OBR's path, for spending levers only.

## :material-lock-outline: How the model is closed { #how-the-model-is-closed }

A **closure** is the choice of which variables the model solves for and which it takes as given. These three options are model choices, not judgement overlays, but they change results and are recorded in `df.attrs`.

| Argument | Default | What it does | Read more |
|---|---|---|---|
| `nominal_gdp_pin` | `None`, which resolves to on under the default closure and off under `investment_closure` | Closes nominal GDP with the OBR's commented-out l.690, `GDPMPS = PGDP*GDPM/100`, instead of the l.688 expenditure identity. This makes the investment deflator `PIF` determined rather than free. `False` selects the published closure, under which no quarter converges in a demand-closure run. `True` together with `investment_closure=True` raises an error. | [Nominal-GDP pin](nominal_gdp_pin.md) |
| `investment_closure` | `False` | Switches on the reconstructed business-investment equation `dlog(IBUSX)` and the listing's commented-out `IF` identity, so the corporation tax rate (`TCPRO`) reaches investment through the cost of capital and government investment reaches GDP. To keep it stable it freezes `MSGVA`, `PIF` and `PIRHH` at a reference path. A stop-gap; it turns the nominal-GDP pin off. | [How it works](how-it-works.md#the-investment-closure) |
| `nominal_consistent` | `None`, which resolves to on under the nominal-GDP pin for a shock with nominal legs and off otherwise | For government consumption (`CGG`), central government transfers (`CGSB`, `CGOTR`), the local authority lines (`LASBHH`, `LAOTRHH`, `LANCGA`, `DILAPR`, `LAPR`), local authority subsidies (`LASUBP`, `LASUBPR`, or their sum `LATSUB`), grants abroad (`TROD`, `CGNCGA`), debt interest (`DICGOP`, `DIPCOP`), production subsidies (`CGSUBPR`), the ended EU payments (`EUVAT`, `GNP4`) and public investment (`CGIPS`, `LAIPS`). When on, the shock is matched by the same cash amount on the totals the listing imposes: `CGGPS`, `CGGPSPSF` and `PSCE` for real `CGG`; `PSCE` for the cash lines of current spending (and `CGGPSPSF` for `LAPR`); `PSNI` for investment. Borrowing then rises by the cash cost in the right aggregate. When off, only the shocked line moves, a residual line of the listing absorbs it, and the run carries `subsidy_residual_warning`, `procurement_residual_warning` or `investment_total_warning`. `True` for any other variable raises an error. | [Nominal-GDP pin](nominal_gdp_pin.md), [Limits](limitations.md) |

## :material-layers-triple: Judgement overlays { #judgement-overlays }

| Argument | Default | What it does | Applies to | Read more |
|---|---|---|---|---|
| `published_conventions` | `False` | Imposes the OBR's published multipliers (November 2023 table) as a GDP add-factor path on the shocked run. `CGG` uses the public services row: 0.45, 0.42, 0.29, 0.13, 0.04 and 0 in years 0 to 5. The investment levers use the public investment row: 1.00, 0.83, 0.43, 0.23, 0.07 and 0. Holding each value for four quarters, and starting year 0 in the first shocked quarter, are this repo's choices. `"2015-07"` uses the July 2015 values instead: 0.6 or 1.0, fading in a straight line over 20 quarters. Component columns (`delta_cons_m`, `delta_if_m`) are not overridden. For any other instrument the flag is accepted but not applied, and `df.attrs["published_conventions_note"]` says so; for the household channel that is deliberate, because it has live behaviour. | `CGG`, `CGIPS`, `LAIPS`, `GGIPS` | [Medium-term convergence](medium_term_convergence.md), [decisions](decisions.md) |
| `monetary_conditioning` | `False` | Also moves the mortgage rate `RMORT` with Bank Rate at 0.9 per point, the pass-through in the OBR's own l.623. Deposit rates, gilt yields, sterling and house prices stay on the EFO path because no sourced coefficient exists; `df.attrs["monetary_conditioning_off"]` lists them with the reason. | `R` only | [Monetary conditioning](monetary_conditioning.md) |
| `price_passthrough` | `False` | Passes an indirect-tax rise into CPI through the listing's own cost-push weights, with the retail markup held at baseline. The shipped listing holds CPI exogenous instead. | `VREC`, `TXFUEL` | [Price pass-through](price_passthrough.md) |
| `import_response` | `None`, which resolves to on, or to off where it cannot be combined with the shock or another option; `df.attrs["import_response_off_reason"]` then says why | Lets imports respond to demand on the shocked run: services through the listing's l.223, goods in proportion to import-weighted demand with a unit elasticity that is this repo's assumption. | Any `var` except `M`, `MNOG`, `MS`, `MOIL` | [Demand overlays](demand_overlays.md) |
| `employment_response` | `False` | Passes the change in market-sector employment from the listing's l.145 one for one to total employment, so unemployment responds. For a government-consumption shock it leaves out government jobs; that run carries a warning. | Any `var` except `HWA`, `AVH`, `ETLFS`, `EMS` | [Demand overlays](demand_overlays.md) |
| `debt_interest` | `False` | Makes central government debt interest respond: extra borrowing is financed with gilts at the 20-year gilt yield `RL`, and a shock to `RL` reprices planned gilt issuance. The interest is added to `DICGOP` and `PSCE`, so borrowing rises by it. GDP is the same as in a run with `import_response=False`. Conventional gilts only. | Any `var` | [Debt interest](debt_interest.md) |
| `cyclical_borrowing` | `False` | Appends the borrowing effect of the run's own change in GDP, at the OBR's 2012 cyclical-adjustment coefficients. Nothing is solved again and no other column changes. | Any `var` whose borrowing label is `accounting_only` or `complete_within_listing` | [Borrowing](borrowing.md#when-gdp-changes-too) |
| `small_model` | `None`, which resolves to on for a Bank Rate shock of up to four quarters and off otherwise | Appends the response of the OBR's separate small economic model to the same Bank Rate shock, held for up to four quarters. These columns are the answer to quote for Bank Rate. Nothing is solved again and no other column changes. | `R` only | [Small model](small_model.md) |
| `policy_response` | `False` | Appends this run's GDP effect once Bank Rate and inflation respond to it, by the equations of the OBR's small economic model. Nothing is solved again and no other column changes. | `CGG`, `CGSB`, `CGOTR`, `TYEM`, `EENIC`, `HHDI_ADDFACTOR` | [Policy response](policy_response.md) |
| `income_loss_response` | `False` | Households cut spending by 64p for each £1 of income they lose, the average UK households report to the Bank of England, where the listing's own response is smaller. Income gains are unchanged. | `TYEM`, `EENIC`, `CGSB`, `HHDI_ADDFACTOR` | [When households lose income](income_losses.md) |

## :material-alert-circle: Combinations that raise an error { #combinations-that-raise-an-error }

`run_reform` checks these before building the model, so a bad combination fails in milliseconds:

- `published_conventions` with `investment_closure`.
- `nominal_gdp_pin=True` with `investment_closure`.
- `monetary_conditioning` with any `var` other than `R`.
- `price_passthrough` with any `var` other than `VREC` or `TXFUEL`, or with `investment_closure`.
- `nominal_consistent=True` with a `var` that has no nominal legs (the list is in the table above).
- `import_response=True` or `employment_response` with `investment_closure`, `published_conventions`, `price_passthrough`, `monetary_conditioning` or `nominal_gdp_pin=False`. The two can be combined with each other.
- `debt_interest` with `investment_closure`, `published_conventions`, `price_passthrough`, `monetary_conditioning`, `import_response=True`, `employment_response` or `nominal_gdp_pin=False`.
- `cyclical_borrowing` with `debt_interest`.
- `small_model=True` with any `var` other than `R`, or a shock longer than four quarters.
- `policy_response` with any `var` other than the six in the table above, or with `investment_closure`, `published_conventions` or `price_passthrough`.
- `income_loss_response` with any `var` other than the four in the table above, or with `investment_closure`, `published_conventions`, `nominal_gdp_pin=False`, `employment_response` or `debt_interest`.

The defaults never raise. Choosing `price_passthrough`, `monetary_conditioning`, `debt_interest`, `published_conventions`, `investment_closure` or `nominal_gdp_pin=False` also turns the import response off. To see the effect of one of these options alone, compare it with a run that sets `import_response=False`.

One more check runs after the model template is built: a `TCPRO` shock that would put the corporation tax rate outside `[0, 1)` is refused.

## :material-tag-search: How to tell which options a result used { #how-to-tell-which-options-a-result-used }

Every result records its options in `df.attrs`: `nominal_gdp_pin`, `nominal_consistent`, `published_conventions`, `price_passthrough`, `import_response`, `employment_response`, `debt_interest` and `monetary_conditioning` are always set; `cyclical_borrowing`, `policy_response` and `income_loss_response` only when on, and `small_model` for every Bank Rate run and no other. With `import_response` off, `imports_note` says that imports are held. Each overlay that is on adds a `..._note` and usually a `..._detail` entry. [Getting started](getting-started.md#reading-dfattrs) lists the other keys.
