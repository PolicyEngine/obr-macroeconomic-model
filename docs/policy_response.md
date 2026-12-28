---
icon: material/bank-transfer
---

# When the Bank of England responds

In the large model a spending rise adds about 91p of GDP for every £1, and keeps adding it for as long as the spending lasts. The OBR's own multipliers fade to zero by year 5. It gives the reasons: "changes in monetary policy, the exchange rate" and real wages ([November 2023 article](https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/)). None of them responds in the large model's listing.

`policy_response=True` adds the first one.

```python
df = run_reform("Spending", "CGG", 1250, end="2030Q4", periods=24, policy_response=True)
```

It appends three columns and changes no other: `policy_response_gdp_pct` (% of GDP), `policy_response_inflation_pp` and `policy_response_bank_rate_pp` (percentage points). It is **off by default**.

## Result

GDP per £1 of a sustained shock from 2025Q1, average by year:

<!-- table:multipliers -->
| Shock | Run | Year 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|--:|--:|--:|--:|--:|--:|
| Government consumption | Bank Rate unchanged | 0.91 | 0.91 | 0.92 | 0.92 | 0.92 | 0.92 |
| | **With the policy response** | 0.74 | 0.41 | 0.22 | 0.10 | 0.04 | 0.01 |
| | OBR, November 2023 | 0.45 | 0.42 | 0.29 | 0.13 | 0.04 | 0.00 |
| Social benefits | Bank Rate unchanged | 0.11 | 0.20 | 0.25 | 0.28 | 0.30 | 0.32 |
| | **With the policy response** | 0.09 | 0.10 | 0.09 | 0.06 | 0.04 | 0.02 |
| | OBR, November 2023 | 0.60 | 0.57 | 0.43 | 0.23 | 0.07 | 0.00 |
| Income tax | Bank Rate unchanged | 0.11 | 0.20 | 0.25 | 0.28 | 0.31 | 0.32 |
| | **With the policy response** | 0.09 | 0.10 | 0.09 | 0.06 | 0.04 | 0.03 |
| | OBR, November 2023 | 0.33 | 0.30 | 0.23 | 0.14 | 0.05 | 0.00 |
<!-- /table:multipliers -->

Spending and its GDP effect are in real terms; for the other two both are in current prices. Source: `results/policy_response.json`.

- **Spending now fades.** The effect falls by half in about a year and a half instead of lasting. That it ends near zero is built into the OBR's output equation; the speed is what the comparison tests.
- **The speed is close to the OBR's, but not firmly pinned down.** With the published values, year 1 is 0.41 against 0.42. Reasonable changes to one coefficient move it between 0.25 and 0.60 (table below). Nothing was fitted.
- **The first year is still too high.** A rate rise takes time to work, and the spending itself is part of GDP.
- **Taxes and welfare stay too small.** The large model passes too little of an income change into spending. A policy response cannot fix that, and makes the later years smaller still.

## How it works

1. The large model gives the GDP effect with Bank Rate and prices unchanged.
2. The IS relation of the [OBR's small model](small_model.md) is shifted by exactly the amount that reproduces that effect when the real interest rate does not move.
3. The three equations are then solved together: higher output raises inflation, the policy rule raises Bank Rate, and the higher real rate lowers output.

After the last quarter of the run, the effect without a response is held at its last value.

## How far to trust it

- **The OBR publishes no such calculation.** Joining its two models this way is our choice. It does say that it has used the small model, with other evidence, to estimate the effect of government policy on Bank Rate ([July 2026 article](https://articles.obr.uk/an-update-to-the-obrs-small-economic-model/)).
- **A close match is not independent proof.** The OBR may have used a version of the same small model when it set its multipliers. The article does not say.
- **The rebuild matches the OBR's Chart 1**, where the output gap is held 1 point below for four quarters: Bank Rate to within 0.08 points, inflation to within 0.03 and the output gap to within 0.09 over 20 quarters (points read from the image; tested).
- **It does not match Chart 3**, a rise in inflation. There Bank Rate has already moved before the shock starts, which the published equations do not produce without an assumption the article does not state. So this option takes GDP effects only, not price shocks.
- **Bank Rate would return to its starting path even if the spending lasts for ever.** That follows from the OBR's output equation, whose coefficients on past and future output add up to one.

How much the answer moves when one coefficient changes:

<!-- table:sensitivity -->
| Spending, with the policy response | Year 0 | 1 | 2 | 3 | 4 | 5 |
|---|--:|--:|--:|--:|--:|--:|
| **The OBR's values** (−0.1 and 0.7) | 0.74 | 0.41 | 0.22 | 0.10 | 0.04 | 0.01 |
| Effect of the real rate halved (−0.05) | 0.81 | 0.60 | 0.43 | 0.30 | 0.21 | 0.14 |
| Effect of the real rate raised by half (−0.15) | 0.69 | 0.30 | 0.11 | 0.04 | 0.01 | −0.01 |
| Weight on last quarter's output 0.6 | 0.63 | 0.25 | 0.09 | 0.03 | 0.00 | −0.01 |
| Weight on last quarter's output 0.8 | 0.80 | 0.53 | 0.34 | 0.20 | 0.12 | 0.06 |
<!-- /table:sensitivity -->

## What it does not change

- `delta_gdp_m`, consumption, investment, imports, borrowing and unemployment are still the effects with Bank Rate unchanged. Do not add the two GDP figures.
- **The evaluation page scores the default run.** Switched on, this option would bring first-year spending closer to its benchmark (0.74 instead of 0.91, against 0.45), and would take the 12-quarter multiplier below its range (0.46, against 0.6 to 1). The two benchmarks disagree about how fast the effect fades.
- **The figure to quote is still the OBR's published one**, in the `obr_published_*` columns ([getting started](getting-started.md#which-figure-to-quote)).

## Which shocks it takes

Government consumption (`CGG`), social benefits and other grants (`CGSB`, `CGOTR`), income tax and employee NICs (`TYEM`, `EENIC`) and a household costing (`HHDI_ADDFACTOR`). These reach GDP through demand.

It refuses everything else. VAT, fuel duty and employer NICs also raise prices or labour costs, so Bank Rate could rise when GDP falls. Bank Rate shocks have [their own answer](small_model.md). It is also refused with `published_conventions`, which already includes a fade, and with `price_passthrough` or `investment_closure`.
