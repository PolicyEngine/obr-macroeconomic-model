---
icon: material/bank-outline
---

# Public borrowing in a run

`run_reform` returns the change in public borrowing for each quarter, with a label that says what the figure is worth. Read the label first.

**Sign: positive means more borrowing.** Spending and receipts are positive when they rise. So a tax rise has positive receipts and negative borrowing. All figures are £m in that quarter, current prices, shocked run minus baseline.

## The columns

| Column | Series | Meaning |
|---|---|---|
| `delta_psnb_m` | `PSNBNSA` | Public sector net borrowing |
| `delta_psce_m` | `PSCE` | Current spending |
| `delta_pscr_m` | `PSCR` | Current receipts |
| `delta_dep_m` | `DEP` | Depreciation |
| `delta_psni_m` | `PSNI` | Net investment |
| `delta_current_deficit_m` | `PSCB`, sign turned round | Current budget deficit. The listing's `PSCB` is a surplus |
| `delta_ggnb_m` | `GGNB` | General government net borrowing |
| `delta_cgnb_m` | `CGNB` | Central government net borrowing |
| `delta_lanb_m` | `LANB` | Local authority net borrowing |
| `borrowing_label`, `borrowing_reason` | | What the first six figures are worth, and why |
| `borrowing_split_label`, `borrowing_split_reason` | | The same for the general, central and local government figures |

The figures add up as the listing defines them (l.510 and l.536):

`delta_psnb_m` = `delta_psce_m` − `delta_pscr_m` + `delta_dep_m` + `delta_psni_m`

Depreciation moves only when imputed government consumption (`RCGIM`, `RLAIM`) is shocked.

## The labels

| Label | Meaning | Figures |
|---|---|---|
| `complete_within_listing` | Borrowing moves by the amount entered, and no income, price or activity series moves. The listing has nothing further to add | Returned |
| `accounting_only` | The amount entered reaches borrowing, but the run leaves out a known effect. Usually that is receipts responding to activity | Returned |
| `artefact` | A total held fixed or a residual line produced the figure. Do not quote it | Returned, with the label in the same row |
| `not_modelled` | The model has no route from the shock to borrowing | Missing (`NaN`; `null` in JSON) |
| `not_assessed` | The shock or option was not checked, or the run did not converge | Missing |

**None of the labels makes the figure a full costing.** No tax or national insurance line in the listing reads income, prices or spending. So a spending rise never brings back receipts, and a tax rise never loses any. Debt interest does not respond either, unless [`debt_interest=True`](debt_interest.md).

## What each shock gives

First-year change in public sector net borrowing (2025Q1 to 2025Q4), £m, from solves of every row under the default closure unless stated. `tests/test_borrowing.py` repeats them.

| Shock | Size a quarter | Label | First year | Note |
|---|--:|---|--:|---|
| Household costing (`HHDI_ADDFACTOR`) | £1,616m raised | `not_modelled` | none | Takes money from household income but not into receipts. The costing entered is the first-round borrowing effect |
| Income tax receipts (`TYEM`) | £1,725m | `accounting_only` | −6,900 | |
| Employee NICs (`EENIC`) | £1,337.5m | `accounting_only` | −5,350 | |
| Employer NICs (`EMPNIC`) | £1,000m | `accounting_only`; split `artefact` | −4,000 | General government is right. Central −4,293 and local +293 are not |
| VAT (`VREC`) | £2,200m | `accounting_only` | −8,800 | The same with `price_passthrough=True` |
| Fuel duty (`TXFUEL`) | £300m | `accounting_only` | −1,200 | |
| Corporation tax receipts (`NNSCTP`) | £900m | `complete_within_listing` | −3,600 | Moves no activity in the listing |
| Corporation tax rate (`TCPRO`) | +1 point, investment closure | `not_modelled` | none | Receipts have no equation, so the revenue is not worked out |
| Bank Rate (`R`) | +1 point | `not_modelled` | none | Neither debt interest nor receipts respond |
| Gilt yield (`RL`) | +1 point | `not_modelled` | none | |
| Gilt yield with `debt_interest=True` | +1 point from 2026Q1 | `accounting_only` | 1,252 | Interest on new gilts only; the first year is 2026 |
| Government consumption (`CGG`) | £1,250m, real | `accounting_only` | 5,405 | The cash cost. 5,541 with `debt_interest=True` |
| Government consumption, `nominal_consistent=False` | £1,250m, real | `artefact` | 0 | The spending total was held |
| Public investment (`CGIPS`, `LAIPS`) | £1,000m | `accounting_only` | 4,000 | |
| Public investment, investment closure | £1,000m | `artefact`; split `accounting_only` | 0 | The investment total is held by default. Pass `nominal_consistent=True` for 4,000 |
| Benefits and grants (`CGSB`, `CGOTR`, `LASBHH`, `LAOTRHH`) | £1,000m | `accounting_only` | 4,000 | |
| Subsidies (`LASUBP`, `LASUBPR`, `LATSUB`, `CGSUBPR`) | £1,000m | `accounting_only` | 4,000 | |
| Local authority procurement (`LAPR`) | £1,000m | `accounting_only` | 4,000 | Cash only: no activity effect |
| Debt interest (`DICGOP`, `DILAPR`, `DIPCOP`) | £1,000m | `complete_within_listing` | 4,000 | The listing pays the interest to nobody |
| Grants abroad and ended EU payments (`TROD`, `CGNCGA`, `LANCGA`, `EUVAT`, `GNP4`) | £1,000m | `complete_within_listing` | 4,000 | |
| Pay, imputed items, `ECNET`, `CGP` | £1,000m | `artefact` | 0 | [Why](limitations.md) |

Any other shock returns `not_assessed`. So does any other combination with the published closure, the investment closure or `debt_interest=True`.

The overlays that change activity only (published conventions, price pass-through, import and employment responses) keep the label. They were solved with government consumption, VAT or public investment, not with every shock. The label rests on the listing: no receipts line reads activity.

## When GDP changes too

The listing's receipts do not respond when GDP changes. `cyclical_borrowing=True` adds that effect from outside the model. It appends two columns, solves nothing again and changes no other column.

| Column | Meaning |
|---|---|
| `delta_psnb_cyclical_m` | Borrowing effect of the run's own change in GDP. Negative when GDP rises |
| `delta_psnb_after_cyclical_m` | `delta_psnb_m` plus that effect |

The rule: when GDP is 1% higher relative to potential, borrowing is 0.5% of GDP lower in the same year and a further 0.2% lower a year later. These are the OBR's cyclical-adjustment coefficients ([Working Paper No. 3](https://obr.uk/download/working-paper-no-3-cyclically-adjusting-the-public-finances), 2012).

Change in borrowing over each year, £m, shocks sustained for three years:

| Run | | Year 1 | Year 2 | Year 3 |
|---|---|--:|--:|--:|
| Government consumption, £1,250m real a quarter | Cost alone | 5,405 | 5,586 | 5,663 |
| | After the cyclical effect | 2,952 | 2,031 | 2,021 |
| | The same with imports held | 2,664 | 1,586 | 1,544 |
| The same with `published_conventions=True` | After the cyclical effect | 4,194 | 3,917 | 4,361 |
| Income tax receipts, £1,725m a quarter | Yield alone | −6,900 | −6,900 | −6,900 |
| | After the cyclical effect | −6,508 | −6,052 | −5,758 |
| | The same with imports held | −6,357 | −5,711 | −5,285 |

Read this before quoting one:

- **The effect is only as good as the change in GDP.** The model's own spending multiplier is about 0.9, against the OBR's 0.45, so the first spending row overstates the saving. The row with `published_conventions=True` uses the OBR's multipliers.
- **The coefficients are averages over past economic cycles**, not estimates for a particular tax or spending change. A shock that moves an unusual part of the economy will differ.
- **The source was not opened.** The two coefficients come from the paper's abstract as quoted by a web search on 26 December 2026. Whether the OBR still uses them was not confirmed.
- The coefficients are annual. Each quarter here uses its own change in GDP and the change four quarters earlier.
- Both columns are missing where the first-round figure is an artefact or not modelled, and the option cannot be combined with `debt_interest=True`.

## No independent benchmark

The repo holds one published ready reckoner that bears on borrowing: HMRC's "Direct effects of illustrative tax changes" (June 2025). It cannot test these figures.

- For VAT, income tax, employee NICs, fuel duty and corporation tax receipts, HMRC's yield is the size of the shock. First-year borrowing equals minus that yield because the receipts line is moved by hand. Agreement is by construction.
- For the corporation tax rate, HMRC gives £3.6bn a year for 1 point (2026-27). The model works out no revenue, so there is no figure to compare.
- The OBR has published ready reckoners for debt interest. None is in the repo, and none was downloaded for this page.

So these columns are checked for accounting, not validated against outside evidence.
