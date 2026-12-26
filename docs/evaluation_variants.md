---
icon: material/stethoscope
---

# Why the benchmarked checks fail

!!! warning "This is a diagnosis, not a search for a better score"
    The variants were not chosen by fit. They are every option of `run_reform` that applies to each instrument, alone and in every combination `run_reform` accepts, and all of them are reported. The evaluation page of the PolicyEngine Macro site scores the default run only. Nothing here changes a default, a parameter or an evaluation value.

Five rows of `results/evaluation.json` have a benchmark, and the default run fails all five. This page asks which missing or switched-off channel explains each gap.

## The answer

<!-- table:summary -->
| Check | Default (scored) | Benchmark | What explains the gap |
|---|--:|--:|---|
| Bank Rate +1pp for a year: peak real GDP, % | −0.0575 | −0.35 to −0.2 | Bank Rate reaches GDP only through household interest and consumption: investment, house prices, gilt yields and the volume of trade do not respond. |
| Bank Rate +1pp for a year: peak annual CPI inflation, percentage points | 0 | −0.4 to −0.2 | No option can move it: the CPI equation (l.314) is commented out in the published listing, and no equation takes the output gap (l.743) to prices. |
| Government consumption: real GDP per real pound, first four quarters | 1.0184 | 0.45 | Spending enters the GDP identity one for one, total imports have no equation, and nothing (interest rates, sterling or real wages) crowds it out. |
| Government consumption: real GDP per real pound, 12 quarters | 1.029 | 0.6 to 1 | Same causes; letting imports respond is enough to bring the value inside the range, because the range reaches 1. |
| Income tax: current-price GDP lost per pound raised, first four quarters | 0.1575 | 0.3 | Consumption follows income slowly (short-run elasticity 0.10, l.4), and investment and the wage bill do not respond to the fall in demand. |
<!-- /table:summary -->

- **No option brings all five rows to their benchmarks.** Leaving out the imposed convention, only the 12-quarter spending multiplier ever lands in its range. No option moves inflation at all.
- **Letting imports respond is the only modelled channel that lowers the spending multiplier much.** It closes about a fifth of the first-year gap to 0.45. It also makes the Bank Rate and income tax effects smaller, which moves both further from their benchmarks.
- **Moving the mortgage rate with Bank Rate is the largest step on the Bank Rate row.** The GDP peak goes from −0.06% to −0.15%, still short of −0.2%.
- **`published_conventions` gives 0.45 because it imposes the OBR's 0.45.** It holds the published year-0 value through the first four quarters, so it lands on the benchmark by construction. It says nothing about the model.

## How to read the tables

- **Source.** `results/evaluation_variants.json`, written by `scripts/evaluation_variants.py`. The solves ran on GitHub Actions (run 51595412609, 24 December 2026), one job for each instrument.
- **Experiments.** The same as the evaluation rows: Bank Rate +1 point for four quarters, government consumption +£1,250m a quarter, and income tax +£1,725m a quarter, from 2025Q1 on the October 2026 Economic and fiscal outlook (EFO).
- **"Closer" and "further"** compare the distance to the benchmark with the default run's distance. They are not a verdict.
- **"Not usable"** means that no quarter of the run converged, so the value is a difference between two unfinished solves. All of these runs have the nominal-GDP pin off, a known property of the published closure ([nominal-GDP pin](nominal_gdp_pin.md)).

| Name in the tables | Option |
|---|---|
| Imports respond | `import_response=True` |
| Employment responds | `employment_response=True` |
| Debt interest responds | `debt_interest=True` |
| OBR published conventions | `published_conventions=True`. Applied to spending only; accepted for Bank Rate and income tax, but not applied, so it is run once for each |
| Mortgage rate follows Bank Rate | `monetary_conditioning=True` (Bank Rate only) |
| Investment closure | `investment_closure=True`, which also turns the nominal-GDP pin off |
| Nominal-GDP pin off | `nominal_gdp_pin=False`, the published closure |
| Cash legs switched | `nominal_consistent` set to the opposite of its default for that closure (spending only) |

`price_passthrough` applies only to VAT and fuel duty, so it is not in any table. `cyclical_borrowing` only adds two borrowing columns and cannot change a value here, so it was not run. `small_model` appends the response of a different OBR model, which is not a variant of this one ([Small model](small_model.md)). [Options and overlays](options.md) lists the combinations that `run_reform` refuses.

## Bank Rate and GDP

<!-- table:bank_rate_100bp_gdp_peak -->
Benchmark: −0.35 to −0.2.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | −0.0575 | Scored |
| Imports respond | −0.0422 | Further |
| Employment responds | −0.065 | Closer |
| Debt interest responds | −0.0575 | No change |
| OBR published conventions | −0.0575 | No change |
| Mortgage rate follows Bank Rate | −0.1487 | Closer |
| Investment closure | −0.0424 | Further |
| Nominal-GDP pin off | 0.0612 | Not usable: no convergence |
| Imports respond + Employment responds | −0.046 | Further |
| Mortgage rate follows Bank Rate + Investment closure | −0.1441 | Closer |
| Mortgage rate follows Bank Rate + Nominal-GDP pin off | −0.1459 | Not usable: no convergence |
<!-- /table:bank_rate_100bp_gdp_peak -->

**What is missing.**

- **Interest paid.** In the listing, Bank Rate moves the interest households pay (l.623). With the mortgage rate held at the EFO path, the mortgage spread falls and offsets most of that. The overlay moves the mortgage rate at the listing's own 0.9 and the effect is 2.6 times larger.
- **Investment.** Total investment is held, and the cost-of-capital chain from Bank Rate is broken: the bank lending rate `RIC` (l.576) has no starting value and the cost of capital `COCU` is a fixed seed. The investment closure does not repair this, and it freezes property income, so the effect gets smaller.
- **House prices, gilt yields and sterling** have no equation. Sterling reaches trade prices only, because the volumes of exports and imports are inputs.
- **Imports and jobs.** When imports respond, part of the fall in spending lands abroad, so GDP falls by less. When employment responds, GDP falls by a little more.

The Bank's figure comes from simulations of its own model, not the OBR's equations, and they assume a policy rule (p. 170 of its article). [Monetary conditioning](monetary_conditioning.md) has the detail.

## Bank Rate and inflation

<!-- table:bank_rate_100bp_inflation_peak -->
Benchmark: −0.4 to −0.2.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 0 | Scored |
| Imports respond | 0 | No change |
| Employment responds | 0 | No change |
| Debt interest responds | 0 | No change |
| OBR published conventions | 0 | No change |
| Mortgage rate follows Bank Rate | 0 | No change |
| Investment closure | 0 | No change |
| Nominal-GDP pin off | 0 | Not usable: no convergence |
| Imports respond + Employment responds | 0 | No change |
| Mortgage rate follows Bank Rate + Investment closure | 0 | No change |
| Mortgage rate follows Bank Rate + Nominal-GDP pin off | 0 | Not usable: no convergence |
<!-- /table:bank_rate_100bp_inflation_peak -->

**The absent link is in the published equations.**

- The CPI equation (l.314) is commented out, so CPI is an input.
- The consumer spending deflator follows CPI (l.333), so it does not move either.
- The output gap (l.743) is computed but no other equation uses it.
- The mortgage rate reaches mortgage interest payments (l.316) and through them the retail prices index (RPI), not CPI.
- Average earnings (l.232) do evaluate and move a little, but they do not feed CPI, and the wage bill (l.589) is dropped, so they do not reach household income either.

So the zero is a missing channel, not an estimate that Bank Rate has no effect on prices.

## Government consumption, first year

<!-- table:gov_consumption_multiplier_y1 -->
Benchmark: 0.45.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 1.0184 | Scored |
| Imports respond | 0.9112 | Closer |
| Employment responds | 1.0168 | Closer |
| Debt interest responds | 1.0184 | No change |
| OBR published conventions | 0.45 | Imposed, not a model result |
| Investment closure | 1 | Closer |
| Nominal-GDP pin off | 1 | Not usable: no convergence |
| Cash legs switched | 1.0201 | Further |
| Imports respond + Employment responds | 0.9029 | Closer |
| Imports respond + Cash legs switched | 0.9124 | Closer |
| Employment responds + Cash legs switched | 1.0185 | Further |
| Debt interest responds + Cash legs switched | 1.0201 | Further |
| OBR published conventions + Nominal-GDP pin off | 0.45 | Not usable: no convergence |
| OBR published conventions + Cash legs switched | 0.45 | Imposed, not a model result |
| Investment closure + Cash legs switched | 0.9993 | Closer |
| Nominal-GDP pin off + Cash legs switched | 1.0172 | Not usable: no convergence |
| Imports respond + Employment responds + Cash legs switched | 0.9042 | Closer |
| OBR published conventions + Nominal-GDP pin off + Cash legs switched | 0.45 | Not usable: no convergence |
<!-- /table:gov_consumption_multiplier_y1 -->

**What is missing.**

- **The first pound is accounting.** Spending is part of the GDP identity, so GDP rises by the shock itself. Consumption adds about 0.02.
- **Imports.** Total imports `M` have no equation. With the overlay, imports take about a tenth of the shock, which closes about a fifth of the gap to 0.45. Of the gap, 6% closes on the listing's own equations. The rest of that fifth rests on the assumed goods elasticity of 1 (`results/demand_overlays.json`, which also has a run with that elasticity at 0).
- **Everything that crowds spending out.** The OBR says its multipliers fade because of "changes in monetary policy, the exchange rate" and real wages ([November 2023 article](https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/)). None of these responds to spending here. No option adds them, so about four-fifths of the gap to 0.45 stays.

The `published_conventions` value equals the benchmark because both are the OBR's year-0 figure ([medium-term convergence](medium_term_convergence.md)).

The benchmark is the public services figure for year 0 in the OBR's November 2023 table; year 1 is 0.42. We match year 0 to the first four quarters because the shock starts in the first of them. The article does not define year 0. Until 24 December 2026 the benchmark was the July 2015 figure, 0.6. We changed it after seeing the result; the row fails on both.

## Government consumption, 12 quarters

<!-- table:gov_consumption_multiplier_vs_ramey -->
Benchmark: 0.6 to 1.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 1.029 | Scored |
| Imports respond | 0.9138 | Inside the range |
| Employment responds | 1.0314 | Further |
| Debt interest responds | 1.029 | No change |
| OBR published conventions | 0.3867 | Imposed, not a model result |
| Investment closure | 1 | Inside the range |
| Nominal-GDP pin off | 1.001 | Not usable: no convergence |
| Cash legs switched | 1.0332 | Further |
| Imports respond + Employment responds | 0.9043 | Inside the range |
| Imports respond + Cash legs switched | 0.9168 | Inside the range |
| Employment responds + Cash legs switched | 1.0361 | Further |
| Debt interest responds + Cash legs switched | 1.0332 | Further |
| OBR published conventions + Nominal-GDP pin off | 0.3867 | Not usable: no convergence |
| OBR published conventions + Cash legs switched | 0.3867 | Imposed, not a model result |
| Investment closure + Cash legs switched | 0.9988 | Inside the range |
| Nominal-GDP pin off + Cash legs switched | 1.0771 | Not usable: no convergence |
| Imports respond + Employment responds + Cash legs switched | 0.9076 | Inside the range |
| OBR published conventions + Nominal-GDP pin off + Cash legs switched | 0.3867 | Not usable: no convergence |
<!-- /table:gov_consumption_multiplier_vs_ramey -->

- The default misses the top of the range by about 0.03, which is the consumption second round.
- **Imports** bring it inside the range for an economic reason: part of the demand goes abroad.
- **The investment closure** also gives 1.0, but for a mechanical reason. It freezes property income, which removes the second round. That is less behaviour, not more.
- Being inside this range is a weak test. The range runs from 0.6 to 1, and only the paper's abstract was read, so the match on country and financing is unchecked.

## Income tax, first year

<!-- table:income_tax_multiplier_y1 -->
Benchmark: 0.3.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 0.1575 | Scored |
| Imports respond | 0.1136 | Further |
| Employment responds | 0.1704 | Closer |
| Debt interest responds | 0.1575 | No change |
| OBR published conventions | 0.1575 | No change |
| Investment closure | 0.1539 | Further |
| Nominal-GDP pin off | 0.0845 | Not usable: no convergence |
| Imports respond + Employment responds | 0.1202 | Further |
<!-- /table:income_tax_multiplier_y1 -->

The benchmark is the November 2023 article's figure for income tax: "income tax changes have a multiplier of 0.3 in the year they are announced". The article's table has a single row for all tax, 0.33 in year 0. Against 0.33 the gap would be wider, and the row fails on both. The source moved from July 2015 to this article on 24 December 2026, with the value unchanged.

**What is missing.**

- **Speed.** Household income falls by the whole tax at once, but consumption takes up only 9% of the loss in quarter 1 and 19% in quarter 4. The short-run elasticity of consumption to income is 0.10 and the long-run one is 0.44 (l.4). In this run GDP lost per pound raised passes 0.3 in quarter 8, while the OBR's multiplier is falling by then.
- **Second-round effects.** Total investment is held, and the wage bill (l.589) does not evaluate, so lower demand does not cut household pay or investment.
- **Employment** adds a little. **Imports** take some away, because part of the lost consumption was imported. The gap is therefore not explained by the missing import channel; it is wider once that is added.

## Should any option become the default?

A recommendation only. The case for an option rests on economics and evidence, not on the "closer" column.

| Option | Good case? | Reason |
|---|---|---|
| Imports respond | **Yes in principle, not yet** | The OBR names "the extent to which spending goes on imports" as a reason multipliers differ. Holding total imports fixed suits the published listing, where GDP is an input. Here GDP is solved, so fixed imports mean that no extra demand leaks abroad. But the goods elasticity of 1 is our assumption and carries about two-thirds of the response |
| Mortgage rate follows Bank Rate | No | It raises the interest households pay but not the interest they receive, and no pass-through to deposit income is sourced. Rejected on 18 November 2026 for this reason |
| Employment responds | No | The one-for-one link to total employment is assumed, government employment has no equation, and a spending rise lowers employment for part of the window |
| Investment closure | No | A stop-gap for corporation tax. It freezes property income and the investment deflator |
| Nominal-GDP pin off | No | No quarter converges |
| OBR published conventions | No | It replaces the model's answer with the benchmark. It must stay a labelled choice |
| Debt interest responds | No case from these rows | It changes borrowing, not GDP |
| Cash legs switched | No | The default already books the cash cost of spending, so borrowing rises. Off, it does not |

**Recommendation.** Change no default now. Make `import_response` the first candidate, once a goods-import elasticity can be taken from a published OBR or ONS source instead of assumed. That would be right even though it moves the Bank Rate and income tax rows further from their benchmarks. [Modelling decisions](decisions.md) records the earlier choice (21 November 2026) to keep it opt-in for the same reason.

## Reproduce

```bash
for v in R CGG TYEM; do
  uv run python scripts/evaluation_variants.py --instrument $v --out part-$v.json
done
uv run python scripts/evaluation_variants.py --merge part-*.json
uv run python scripts/evaluation_variants.py --render
uv run python scripts/evaluation_variants.py --check   # no solve; runs in CI
```

The solves took about two to eight minutes for each instrument on GitHub Actions. `--check` fails if the input data, the list of accepted options, the evaluation file or this page no longer matches the stored runs.
