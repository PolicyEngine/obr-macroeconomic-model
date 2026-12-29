---
icon: material/stethoscope
---

# Why the benchmarked checks fail

!!! warning "This is a diagnosis, not a search for a better score"
    The variants were not chosen by fit. They are every option of `run_reform` that applies to each instrument, alone and in every combination `run_reform` accepts, and all of them are reported. The evaluation page of the PolicyEngine Macro site scores the default run only. Two defaults changed on 26 December 2026, after the first version of this page: imports respond, and Bank Rate questions use the OBR's small model. The results on this page were known then, and the page says below what each change did to every row.

Five rows of `results/evaluation.json` have a benchmark, and the default run passes two of them: Bank Rate and inflation, and the 12-quarter spending multiplier. Before 26 December 2026 it failed all five. This page asks which channel explains each result.

## The answer

<!-- table:summary -->
| Check | Default (scored) | Benchmark | What explains the gap |
|---|--:|--:|---|
| Bank Rate +1pp for a year: peak real GDP, % | −0.982 | −0.35 to −0.2 | The default quotes the OBR's small model, whose output equation is close to a unit root, so its fall is large. In the large model Bank Rate reaches GDP only through household interest and consumption. |
| Bank Rate +1pp for a year: peak annual CPI inflation, percentage points | −0.3 | −0.4 to −0.2 | The default quotes the OBR's small model. No option moves the large model's zero: its CPI equation (l.314) is commented out in the published listing, and no equation takes the output gap (l.743) to prices. |
| Government consumption: real GDP per real pound, first four quarters | 0.9112 | 0.45 | Spending enters the GDP identity one for one. About a tenth goes on imports, and nothing else (interest rates, sterling or real wages) crowds it out. |
| Government consumption: real GDP per real pound, 12 quarters | 0.9138 | 0.6 to 1 | Inside the range because imports respond. With imports held it is just above 1, outside it. About two-thirds of the import response rests on an assumed goods elasticity of 1. |
| Income tax: current-price GDP lost per pound raised, first four quarters | 0.1136 | 0.3 | Consumption follows income slowly (short-run elasticity 0.10, l.4), part of the fall in demand is a fall in imports, and investment and the wage bill do not respond. |
<!-- /table:summary -->

- **No option brings all five rows to their benchmarks.** Leaving out the imposed convention, only the 12-quarter spending multiplier and the small model's inflation response land in their ranges. No option moves the large model's inflation at all.
- **Letting imports respond is the only modelled channel that lowers the spending multiplier much.** It closes about a fifth of the first-year gap to 0.45. It also makes the income tax effect smaller, 0.11 instead of 0.16, which moves that row further from 0.3. It does the same to the large model's Bank Rate effect.
- **The two models miss the Bank Rate and GDP range on opposite sides.** The small model gives −0.98%, about three times the range's largest fall. The large model gives −0.04%, or −0.15% with the mortgage rate moved, short of the smallest.
- **`published_conventions` gives 0.45 because it imposes the OBR's 0.45.** It holds the published year-0 value through the first four quarters, so it lands on the benchmark by construction. It says nothing about the model.

## How to read the tables

- **Source.** `results/evaluation_variants.json`, written by `scripts/evaluation_variants.py`. The solves ran locally on 26 December 2026, one process for each instrument.
- **Experiments.** The same as the evaluation rows: Bank Rate +1 point for four quarters, government consumption +£1,250m a quarter, and income tax +£1,725m a quarter, from 2025Q1 on the October 2026 Economic and fiscal outlook (EFO).
- **"Closer" and "further"** compare the distance to the benchmark with the default run's distance. They are not a verdict.
- **"Not usable"** means that no quarter of the run converged, so the value is a difference between two unfinished solves. All of these runs have the nominal-GDP pin off, a known property of the published closure ([nominal-GDP pin](nominal_gdp_pin.md)).

| Name in the tables | Option |
|---|---|
| Imports held | `import_response=False`. The default lets them respond. Rows that use an option which cannot be combined with the import response (debt interest, the published conventions, the mortgage rate, the investment closure, the nominal-GDP pin off) also hold imports |
| Large model | `small_model=False` (Bank Rate only). The default quotes the OBR's small model |
| Employment responds | `employment_response=True` |
| Debt interest responds | `debt_interest=True` |
| OBR published conventions | `published_conventions=True`. Applied to spending only; accepted for Bank Rate and income tax, but not applied, so it is run once for each |
| Mortgage rate follows Bank Rate | `monetary_conditioning=True` (Bank Rate only) |
| Investment closure | `investment_closure=True`, which also turns the nominal-GDP pin off |
| Nominal-GDP pin off | `nominal_gdp_pin=False`, the published closure |
| Cash legs switched | `nominal_consistent` set to the opposite of its default for that closure (spending only) |

`price_passthrough` applies only to VAT and fuel duty, so it is not in any table. `cyclical_borrowing` only adds two borrowing columns and cannot change a value here, so it was not run. `policy_response` only adds columns too, and [its page](policy_response.md) says what they would do to the spending rows. The [small model](small_model.md) is a different OBR model, so for Bank Rate every other option is a variant of the large model. [Options and overlays](options.md) lists the combinations that `run_reform` refuses.

## Bank Rate and GDP

<!-- table:bank_rate_100bp_gdp_peak -->
Benchmark: −0.35 to −0.2.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | −0.982 | Scored |
| Large model | −0.0422 | Closer |
| Large model + Imports held | −0.0575 | Closer |
| Large model + Employment responds | −0.0456 | Closer |
| Large model + Debt interest responds | −0.0575 | Closer |
| Large model + OBR published conventions | −0.0575 | Closer |
| Large model + Mortgage rate follows Bank Rate | −0.1487 | Closer |
| Large model + Investment closure | −0.0424 | Closer |
| Large model + Nominal-GDP pin off | 0.0612 | Not usable: no convergence |
| Large model + Imports held + Employment responds | −0.0642 | Closer |
| Large model + Mortgage rate follows Bank Rate + Investment closure | −0.1441 | Closer |
| Large model + Mortgage rate follows Bank Rate + Nominal-GDP pin off | −0.1459 | Not usable: no convergence |
<!-- /table:bank_rate_100bp_gdp_peak -->

**What is missing in the large model.**

- **Interest paid.** In the listing, Bank Rate moves the interest households pay (l.623). With the mortgage rate held at the EFO path, the mortgage spread falls and offsets most of that. The overlay moves the mortgage rate at the listing's own 0.9 and the effect is 2.6 times larger (both with imports held).
- **Investment.** Total investment is held, and the cost-of-capital chain from Bank Rate is broken: the bank lending rate `RIC` (l.576) has no starting value and the cost of capital `COCU` is a fixed seed. The investment closure does not repair this, and it freezes property income, so the effect gets smaller.
- **House prices, gilt yields and sterling** have no equation. Sterling reaches trade prices only, because the volumes of exports and imports are inputs.
- **Imports and jobs.** When imports respond, part of the fall in spending lands abroad, so GDP falls by less (−0.04% instead of −0.06%). When employment responds, GDP falls by a little more.

The Bank's figure comes from simulations of its own model, not the OBR's equations, and they assume a policy rule (p. 170 of its article). [Monetary conditioning](monetary_conditioning.md) has the detail.

## Bank Rate and inflation

<!-- table:bank_rate_100bp_inflation_peak -->
Benchmark: −0.4 to −0.2.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | −0.3 | Scored |
| Large model | 0 | Further |
| Large model + Imports held | 0 | Further |
| Large model + Employment responds | 0 | Further |
| Large model + Debt interest responds | 0 | Further |
| Large model + OBR published conventions | 0 | Further |
| Large model + Mortgage rate follows Bank Rate | 0 | Further |
| Large model + Investment closure | 0 | Further |
| Large model + Nominal-GDP pin off | 0 | Not usable: no convergence |
| Large model + Imports held + Employment responds | 0 | Further |
| Large model + Mortgage rate follows Bank Rate + Investment closure | 0 | Further |
| Large model + Mortgage rate follows Bank Rate + Nominal-GDP pin off | 0 | Not usable: no convergence |
<!-- /table:bank_rate_100bp_inflation_peak -->

**In the large model the link is absent from the published equations.**

- The CPI equation (l.314) is commented out, so CPI is an input.
- The consumer spending deflator follows CPI (l.333), so it does not move either.
- The output gap (l.743) is computed but no other equation uses it.
- The mortgage rate reaches mortgage interest payments (l.316) and through them the retail prices index (RPI), not CPI.
- Average earnings (l.232) do evaluate and move a little, but they do not feed CPI, and the wage bill (l.589) is dropped, so they do not reach household income either.

So the large model's zero is a missing channel, not an estimate that Bank Rate has no effect on prices.

## Government consumption, first year

<!-- table:gov_consumption_multiplier_y1 -->
Benchmark: 0.45.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 0.9112 | Scored |
| Imports held | 1.0184 | Further |
| Employment responds | 0.9291 | Further |
| Debt interest responds | 1.0184 | Further |
| OBR published conventions | 0.45 | Imposed, not a model result |
| Investment closure | 1 | Further |
| Nominal-GDP pin off | 1 | Not usable: no convergence |
| Cash legs switched | 0.9124 | Further |
| Imports held + Employment responds | 1.0525 | Further |
| Imports held + Cash legs switched | 1.0201 | Further |
| Employment responds + Cash legs switched | 0.9303 | Further |
| Debt interest responds + Cash legs switched | 1.0201 | Further |
| OBR published conventions + Nominal-GDP pin off | 0.45 | Not usable: no convergence |
| OBR published conventions + Cash legs switched | 0.45 | Imposed, not a model result |
| Investment closure + Cash legs switched | 0.9993 | Further |
| Nominal-GDP pin off + Cash legs switched | 1.0172 | Not usable: no convergence |
| Imports held + Employment responds + Cash legs switched | 1.0543 | Further |
| OBR published conventions + Nominal-GDP pin off + Cash legs switched | 0.45 | Not usable: no convergence |
<!-- /table:gov_consumption_multiplier_y1 -->

**What is missing.**

- **The first pound is accounting.** Spending is part of the GDP identity, so GDP rises by the shock itself. Consumption adds about 0.02.
- **Imports.** Total imports `M` have no equation. In the default run they take about a tenth of the shock, which closes about a fifth of the gap to 0.45. Of the gap, 6% closes on the listing's own equations. The rest of that fifth rests on the assumed goods elasticity of 1 (`results/demand_overlays.json`, which also has a run with that elasticity at 0).
- **Everything that crowds spending out.** The OBR says its multipliers fade because of "changes in monetary policy, the exchange rate" and real wages ([November 2023 article](https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/)). None of these responds to spending here. No option adds them, so about four-fifths of the gap to 0.45 stays.

The `published_conventions` value equals the benchmark because both are the OBR's year-0 figure ([medium-term convergence](medium_term_convergence.md)).

The benchmark is the public services figure for year 0 in the OBR's November 2023 table; year 1 is 0.42. We match year 0 to the first four quarters because the shock starts in the first of them. The article does not define year 0. Until 24 December 2026 the benchmark was the July 2015 figure, 0.6. We changed it after seeing the result; the row fails on both.

## Government consumption, 12 quarters

<!-- table:gov_consumption_multiplier_vs_ramey -->
Benchmark: 0.6 to 1.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 0.9138 | Scored |
| Imports held | 1.029 | Further |
| Employment responds | 0.9401 | Inside the range |
| Debt interest responds | 1.029 | Further |
| OBR published conventions | 0.3867 | Imposed, not a model result |
| Investment closure | 1 | Inside the range |
| Nominal-GDP pin off | 1.001 | Not usable: no convergence |
| Cash legs switched | 0.9168 | Inside the range |
| Imports held + Employment responds | 1.0821 | Further |
| Imports held + Cash legs switched | 1.0332 | Further |
| Employment responds + Cash legs switched | 0.9433 | Inside the range |
| Debt interest responds + Cash legs switched | 1.0332 | Further |
| OBR published conventions + Nominal-GDP pin off | 0.3867 | Not usable: no convergence |
| OBR published conventions + Cash legs switched | 0.3867 | Imposed, not a model result |
| Investment closure + Cash legs switched | 0.9988 | Inside the range |
| Nominal-GDP pin off + Cash legs switched | 1.0771 | Not usable: no convergence |
| Imports held + Employment responds + Cash legs switched | 1.0868 | Further |
| OBR published conventions + Nominal-GDP pin off + Cash legs switched | 0.3867 | Not usable: no convergence |
<!-- /table:gov_consumption_multiplier_vs_ramey -->

- **Imports** put the default inside the range for an economic reason: part of the demand goes abroad. With imports held it misses the top by about 0.03, which is the consumption second round.
- **The pass rests on an assumption.** About two-thirds of the import response comes from the assumed goods elasticity of 1. With that elasticity at 0 the multiplier is 0.97 to 1.00, at the top edge of the range.
- **The investment closure** also gives 1.0, but for a mechanical reason. It freezes property income, which removes the second round. That is less behaviour, not more.
- Being inside this range is a weak test. The range runs from 0.6 to 1, and only the paper's abstract was read, so the match on country and financing is unchecked.

## Income tax, first year

<!-- table:income_tax_multiplier_y1 -->
Benchmark: 0.3.

| Run | Value | Against the benchmark |
|---|--:|---|
| **Default** | 0.1136 | Scored |
| Imports held | 0.1575 | Closer |
| Employment responds | 0.1195 | Closer |
| Debt interest responds | 0.1575 | Closer |
| OBR published conventions | 0.1575 | Closer |
| Investment closure | 0.1539 | Closer |
| Nominal-GDP pin off | 0.0845 | Not usable: no convergence |
| Households cut back more | 0.475 | Closer |
| Imports held + Employment responds | 0.169 | Closer |
| Imports held + Households cut back more | 0.6588 | Further |
<!-- /table:income_tax_multiplier_y1 -->

The benchmark is the November 2023 article's figure for income tax: "income tax changes have a multiplier of 0.3 in the year they are announced". The article's table has a single row for all tax, 0.33 in year 0. Against 0.33 the gap would be wider, and the row fails on both. The source moved from July 2015 to this article on 24 December 2026, with the value unchanged.

**What is missing.**

- **Speed.** Household income falls by the whole tax at once, but consumption takes up only 9% of the loss in quarter 1 and 19% in quarter 4. The short-run elasticity of consumption to income is 0.10 and the long-run one is 0.44 (l.4). GDP lost per pound raised is still rising at quarter 12, to 0.26, while the OBR's multiplier is falling by then.
- **Second-round effects.** Total investment is held, and the wage bill (l.589) does not evaluate, so lower demand does not cut household pay or investment.
- **Employment** adds a little. **Imports** take some away, because part of the lost consumption was imported. The gap is therefore not explained by the missing import channel; it is wider now that imports respond.

## Should any option become the default?

The case for an option rests on economics and evidence, not on the "closer" column.

| Option | Good case? | Reason |
|---|---|---|
| Imports respond | **Default since 26 December 2026** | The OBR names "the extent to which spending goes on imports" as a reason multipliers differ. Holding total imports fixed suits the published listing, where GDP is an input. Here GDP is solved, so fixed imports mean that no extra demand leaks abroad. The goods elasticity of 1 is our assumption and carries about two-thirds of the response |
| Small model for Bank Rate | **Default since 26 December 2026** | It is the model the OBR published for interest-rate questions. It has an inflation channel, which the large model lacks. Its GDP fall is too large against the Bank of England's range |
| Mortgage rate follows Bank Rate | No | It raises the interest households pay but not the interest they receive, and no pass-through to deposit income is sourced. Rejected on 18 November 2026 for this reason |
| Employment responds | No | The one-for-one link to total employment is assumed, government employment has no equation, and a spending rise lowers employment for part of the window |
| Investment closure | No | A stop-gap for corporation tax. It freezes property income and the investment deflator |
| Nominal-GDP pin off | No | No quarter converges |
| OBR published conventions | No | It replaces the model's answer with the benchmark. It must stay a labelled choice |
| Debt interest responds | No case from these rows | It changes borrowing, not GDP |
| Cash legs switched | No | The default already books the cash cost of spending, so borrowing rises. Off, it does not |

**What was decided.** Until 26 December 2026 this page recommended changing no default until a goods-import elasticity could be taken from a published source. That source has not been found. The import response was made the default anyway, because holding imports fixed is also an assumption, an elasticity of 0. The change moves the income tax row further from its benchmark. [Modelling decisions](decisions.md) records both defaults and the earlier choice.

**Still wanted.** A published goods-import elasticity, to replace the assumed 1.

## Reproduce

```bash
for v in R CGG TYEM; do
  uv run python scripts/evaluation_variants.py --instrument $v --out part-$v.json
done
uv run python scripts/evaluation_variants.py --merge part-*.json
uv run python scripts/evaluation_variants.py --render
uv run python scripts/evaluation_variants.py --check   # no solve; runs in CI
```

The solves took about two to eight minutes for each instrument. `--check` fails if the input data, the list of accepted options, the evaluation file or this page no longer matches the stored runs.
