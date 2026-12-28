---
icon: material/rocket-launch
---

# Getting started

This page takes you from a fresh checkout to a first reform result, and explains what comes back.

## :material-download: Install { #install }

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/). From the repository root:

```bash
uv sync
```

This installs the package and its locked dependencies (`uv.lock`). The OBR model listing, the variable list, the EFO workbooks and the ONS snapshot all ship inside the package, so nothing is downloaded at run time. [Data and results](data.md) describes those files.

## :material-play-circle: Your first reform { #your-first-reform }

Start Python with `uv run python` and run:

```python
from obr_macro import gdp_summary, run_reform

df = run_reform(name="Spending rise", var="CGG", shock=1250, periods=12)
print(gdp_summary(df))
df.attrs["solver_converged"]   # True
```

This raises real government consumption (`CGG`) by £1,250m a quarter for 12 quarters, from 2025Q1, and reports how GDP differs from the baseline over the default window, 2025Q1 to 2027Q4:

```text
Change in real GDP, £bn: Spending rise
                             OBR published            This model
2025Q1 to 2025Q4          +2.25bn (+0.08%)      +4.56bn (+0.16%)
2026Q1 to 2026Q4          +2.10bn (+0.07%)      +4.57bn (+0.16%)
2027Q1 to 2027Q4          +1.45bn (+0.05%)      +4.58bn (+0.16%)
OBR published: the OBR's own multiplier (November 2023 table, row: public services) times the shock. It is not a result or a test of this model.
```

### :material-numeric-1-circle: Which figure to quote { #which-figure-to-quote }

- **OBR published** is the OBR's own multiplier times your shock: 0.45 in the first year for public services, 0.33 for tax. The article's text gives 0.3 for income tax in the year a change is announced; only the table has a path by year, so the columns use the table. **Quote this one for the GDP effect of a spending or household tax change.**
- **This model** is what the published equations give when we solve them: 0.91 for government consumption and 0.11 for income tax in the first year. Use it to see how a shock moves through the model, and for the other columns.
- **They differ because the OBR applies its multipliers as judgement, outside the equations it publishes.**
- **The published figure is not a test of this model.** It matches the OBR by construction. The evaluation still scores the model's own figures, and both first-year checks still fail.
- Do not add the two.

It covers government consumption (`CGG`), public investment (`CGIPS`, `LAIPS`, `GGIPS`), benefits (`CGSB`, `LASBHH`) and taxes that households pay (`TYEM`, `EENIC`, `VREC`, `TXFUEL`). Other levers have no published figure, and the summary says why.

**A household costing (`HHDI_ADDFACTOR`) must say what it is.** Pass `obr_row="tax"` (0.33 in the first year) or `obr_row="welfare"` (0.60). Without it there is no published figure: neither the amount nor its sign says whether it is a tax or a benefit change. The costing is signed as revenue raised either way:

| Reform | `shock` | `obr_row` | GDP |
|---|---|---|---|
| Tax rise | positive | `"tax"` | falls |
| Tax cut | negative | `"tax"` | rises |
| Benefit cut | positive | `"welfare"` | falls |
| Benefit rise | negative | `"welfare"` | rises |

`run_reform` builds the model, solves a baseline and a shocked copy, and returns the difference. The baseline is anchored to the OBR's October 2026 Economic and fiscal outlook (EFO), the OBR's twice-yearly forecast. [How it works](how-it-works.md) explains the steps.

### :material-timer-sand: How long it takes { #how-long-it-takes }

Each `run_reform` call builds and solves the model twice over 12 quarters. The first call for a given instrument, window and closure also builds a model template, which takes about as long as the two solves; later calls with the same three reuse it. The README's three Quick Start calls took about half a minute on a laptop (Apple silicon, measured 25 Nov 2026; about five minutes before the solver read each period's row once instead of once per column). Run one call before you need results in a hurry.

## :material-table-eye: Reading the output { #reading-the-output }

`run_reform` returns a pandas DataFrame with one row per quarter from `start` to `end`. The first group of columns is fixed (a test, `tests/test_bridge_contract.py`, pins their names and order):

| Column | Meaning |
|---|---|
| `period` | Quarter, as a string such as `"2025Q1"` |
| `reform` | The `name` you passed |
| `delta_gdp_m` | Change in real GDP (`GDPM`), chained-volume £m in that quarter |
| `delta_gdp_bn` | The same in £bn (`delta_gdp_m / 1000`) |
| `pct_gdp` | The change as a percentage of baseline GDP in that quarter |
| `delta_cons_m` | Change in real household consumption (`CONS`), £m |
| `delta_if_m` | Change in real total investment (`IF`), £m |
| `delta_psnb_m` and eight more | Change in public borrowing, spending and receipts, £m, current prices. **Positive borrowing means more borrowing** ([Public borrowing](borrowing.md)) |
| `borrowing_label`, `borrowing_reason`, `borrowing_split_label`, `borrowing_split_reason` | What those figures are worth, and why. Do not quote a figure labelled `artefact` |
| `obr_published_multiplier` | The OBR's published multiplier in that quarter (November 2023 table). Only for the levers listed above, as for the next two |
| `obr_published_gdp_m` | That multiplier times the shock: real £m, comparable with `delta_gdp_m`. A cash shock is first put in real terms with the baseline GDP deflator (`GGIDEF` for investment) |
| `obr_published_pct_gdp` | The same as a percentage of baseline GDP, comparable with `pct_gdp` |

Every delta is shocked run minus baseline in the same quarter, so positive means the variable is higher than it would otherwise be. A borrowing figure the model cannot give is missing, not zero. Values are per quarter, not cumulative.

### Reading `df.attrs`

`df.attrs` is a dictionary attached to the DataFrame. It records how the result was produced and carries any warning that applies. Read it before quoting a number.

Always set:

| Key | Meaning |
|---|---|
| `solver_converged` | `True` if every quarter of both solves reached the tolerance |
| `solver_nonconverged_periods`, `solver_exit_status`, `solver_eq_failures` | Per-quarter detail on the two solves |
| `shock_quarters`, `shock_quarters_beyond_horizon` | How many quarters the shock lasts, and how many fall after `end` |
| `nominal_gdp_pin`, `nominal_consistent` | Which closure options were used ([options](options.md)) |
| `subsidy_residual_warning`, `procurement_residual_warning` | The shocked variable is a line of public sector current expenditure and its imposed total was held, so the listing's residual line (subsidies, or procurement for pay and local authority procurement) moved by the opposite amount and the borrowing figures are not the effect of the spending change ([Limits](limitations.md)) |
| `la_borrowing_identity`, `la_borrowing_note` | Whether local authority net borrowing was solved from the listing's identity without its one unpublished term (the normal case), or held on its data path because a term had no data in the window ([Limits](limitations.md)) |
| `investment_total_warning` | A public investment shock (`CGIPS`, `LAIPS`) ran with the imposed investment total `PSNI` held, so public sector net borrowing and total managed expenditure do not include it ([Limits](limitations.md)) |
| `procurement_offset_note`, `procurement_offset_m` | Central government procurement moved to offset a change in government pay (an employer NICs shock does this). Public sector and general government borrowing are right; the split between central and local government is not ([Limits](limitations.md)) |
| `published_conventions`, `monetary_conditioning`, `price_passthrough`, `import_response`, `employment_response`, `debt_interest` | Whether each judgement overlay was on |

Set when they apply:

| Key | When |
|---|---|
| `obr_published_effect_note`, `obr_published_effect_row`, `obr_published_effect_off_reason` | What the `obr_published_*` columns are and which row of the OBR's table they use, or why there are none. `obr_published_effect` is always set and says which |
| `solver_warning`, `horizon_warning` | Some quarters did not converge, or the shock runs past `end` |
| `mechanical_passthrough`, `multiplier_warning` | The shocked variable enters the GDP identity directly, so the GDP change is accounting, not a multiplier |
| `dead_channel`, `dead_channel_warning` | The instrument has no route to GDP (government investment under the default closure) |
| `imports_note` | `import_response` is off and the shock is not to an import line itself: imports are held at baseline, so the whole change in demand falls on UK output and the GDP effect is overstated |
| `import_response_off_reason` | The import response is on by default but off in this run, and why |
| `small_model`, `small_model_note` | Bank Rate runs only: whether the OBR's small model is in the result, and how to read it |
| `policy_response`, `policy_response_note` | Only with `policy_response=True`: what the three added columns are, and that they replace the GDP effect rather than add to it |
| `transmission_note`, `obr_published_impact_multiplier` | How the instrument reaches GDP, and the OBR's published multipliers for comparison |
| `costing_sign_convention`, `delta_hhdi_m`, `delta_rhhdi_m`, `delta_gdpmps_m`, `gdp_deflator`, `gdp_per_revenue_current_price`, `gdp_per_revenue_real`, `gdp_per_revenue_basis_note` | `var="HHDI_ADDFACTOR"`: the sign convention, the household income change and GDP per pound of revenue on both bases |
| `investment_closure_plateau_fraction` and other `investment_closure_...` keys | `investment_closure=True`: how far the response has got towards its long-run level |
| `cost_of_capital_channel`, `inflation_unemployment_note` | `var="R"`: what Bank Rate does not reach |
| `convention`, `published_conventions_note` | `published_conventions=True` |
| `..._note`, `..._detail` for each overlay | That overlay was on |

A household costing, for example, reports the change in household income and both versions of the GDP-per-pound ratio:

```python
df = run_reform(
    name="Household tax reform",
    var="HHDI_ADDFACTOR",
    shock=[250, 500, 750, 1000],   # £m a quarter; positive = revenue raised
    start="2025Q1",
    end="2025Q4",
    obr_row="tax",
)
df[["period", "obr_published_gdp_m", "delta_gdp_m", "delta_cons_m"]]
df.attrs["delta_hhdi_m"]
df.attrs["gdp_per_revenue_current_price"]
```

More calls, with sign conventions and published results, are on the [worked examples](examples.md) page. Every option is on the [options](options.md) page.

## :material-chart-bar: Run the five standard reforms with charts { #run-the-five-standard-reforms-with-charts }

```bash
uv run python -m obr_macro.reform_analysis
```

This runs `run_five_reforms()`, which calls `run_reform` five times over the default window, each for 12 quarters:

| Reform | Call |
|---|---|
| £5bn a year government spending | `CGG`, +1,250 a quarter |
| 5pp corporation tax cut | `TCPRO`, −0.05, `investment_closure=True` |
| 5pp corporation tax rise | `TCPRO`, +0.05, `investment_closure=True` |
| £3bn a quarter government investment (£12bn a year, cash) | `CGIPS`, +3,000 a quarter, default closure. This is the dead channel: `IF` does not move. It is kept so the defect stays visible. The shock is about £11bn a year in real terms at the baseline deflator (`GGIDEF`, 105.0 in 2025Q1 and 108.5 in 2027Q4). |
| £10bn a year spending cut | `CGG`, −2,500 a quarter |

It writes `reform_results.csv` and four charts to `outputs/` at the repository root (gitignored): `reform_gdp_impact.png`, `reform_gdp_pct.png`, `reform_comparison.png` and `reform_spending_vs_tax.png`. It then prints the first-year GDP change for each reform, the OBR's published figure first. The government-investment run prints the dead-channel warning. The `readme-cli` job in `.github/workflows/demo.yml` runs this command on GitHub Actions and uploads the log and `outputs/`.

## :material-chat-processing: Optional: the chat server { #optional-the-chat-server }

`chat/` holds a small local web app in which a Claude agent answers questions about the emulator. The agent's tools read the pre-computed dashboard data in `dashboard/public/data/*.json`; they do not run the solver, so answers are quick. It needs an Anthropic API key in a `.env` file at the repository root and the optional dependencies:

```bash
uv sync --locked --group chat
uv run --group chat uvicorn chat.server:app --reload --port 8000
```

Then open `http://localhost:8000`. The server listens on `127.0.0.1` only. Setup details and limits are in [`chat/README.md`](https://github.com/PolicyEngine/obr-macroeconomic-model/blob/main/chat/README.md).

## :material-view-dashboard: Optional: the dashboard { #optional-the-dashboard }

`dashboard/` is a Next.js web app with five tabs: About, How it works, Explore scenarios, Variables (a searchable glossary) and Equations (the published EViews code beside the transpiled Python). To run it locally:

```bash
cd dashboard
npm install
npm run dev      # http://localhost:3000
```

It reads three JSON files in `dashboard/public/data/`, generated by `dashboard/gen_model_data.py`, `gen_explorer_data.py` and `gen_reform_grid.py`. See [`dashboard/README.md`](https://github.com/PolicyEngine/obr-macroeconomic-model/blob/main/dashboard/README.md).

!!! note "Dashboard and chat numbers"
    The explorer file was regenerated on 24 Dec 2026 and the reform grid on 26 Nov 2026, both against the October 2026 EFO, and tests now fail when they fall behind the model ([`dashboard/README.md`](https://github.com/PolicyEngine/obr-macroeconomic-model/blob/main/dashboard/README.md), [testing](testing.md)). The chat agent reads the same files. Since 24 Dec 2026 the explorer scores each shock around the baseline anchored to the EFO, as `run_reform` does, so it agrees with `results/` where the experiment is the same: a `CGG` rise of £1,250m a quarter in real spending alone moves first-quarter GDP by £1,267m, and a 1pp Bank Rate rise by −£128m. The reform sliders use a different baseline, held add-factors over 2026Q1 to 2027Q4. `results/` is the source of record.
