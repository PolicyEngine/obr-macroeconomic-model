# The OBR's small model for Bank Rate

The OBR's large model, which this package emulates, carries Bank Rate to GDP only through consumption and never to CPI ([Monetary conditioning](monetary_conditioning.md)). For shocks like this one the OBR also has a separate small model. It published the equations and calibration on 23 July 2026: [An update to the OBR's small economic model](https://articles.obr.uk/an-update-to-the-obrs-small-economic-model/).

```python
df = run_reform("Bank Rate +1pp", "R", 1.0, periods=4)
```

This appends three columns and changes no other: `small_model_gdp_pct` (% of GDP), `small_model_inflation_pp` and `small_model_bank_rate_pp` (percentage points, annual rate). It is on by default for a Bank Rate shock of up to four quarters (since 26 December 2026). `small_model=False` leaves the columns out. For a Bank Rate question, quote these columns and not `delta_gdp_m`.

**Do not add it to `delta_gdp_m`.** Both contain the effect on consumption. They are two answers to one question.

## Result: Bank Rate +1pp for four quarters

| | Peak GDP | Peak inflation |
|---|--:|--:|
| Large model, `import_response=False` | −0.06% | 0 |
| Large model, default (imports respond) | −0.04% | 0 |
| Large model, `monetary_conditioning=True` | −0.15% | 0 |
| Small model, rebuilt here | −0.98% (quarter 6) | −0.30pp (quarter 11) |
| Small model, OBR's Chart 2 | −1.0% | −0.31pp |
| Bank of England, 1999 | −0.2% to −0.35% | −0.2pp to −0.4pp |

The small model's inflation effect is inside the Bank's 1999 range. Its GDP effect is about three times the largest figure in it. The OBR's 2012 calibration of the same model gave about −0.35% in the same chart; the article puts the larger fall down to adding forward-looking households. So the size of the effect is uncertain, and the large model's own figure is at the low end. The [evaluation](evaluation_variants.md) scores the small model, because that is what a Bank Rate run quotes: inflation passes and GDP fails, now for falling too much instead of too little. Both values were known when the default changed.

The Bank has published newer figures. A 2024 review puts the peak effect of a 1 point rise at 0.5% to 1.4% of GDP, from four studies on UK data ([Burr and Willems 2024](https://www.bankofengland.co.uk/quarterly-bulletin/2024/2024/about-a-rate-of-general-interest-how-monetary-policy-transmits), Table A). **They do not settle the comparison.** They are for a surprise rise that fades by itself, and the article warns that the answer depends on how long the rise lasts. The small model shows the same: a rise held for one quarter lowers GDP by 0.35% and one held for four quarters by 0.98%, so the verdict would depend on which one is compared. The 1999 figures are for a rise held for a year, as here, and stay the benchmark.

After the four quarters Bank Rate follows the small model's policy rule and falls below its starting path, by up to 0.7 points. The Bank's 1999 simulation also assumes a policy rule.

## How close the rebuild is

The chart was read from the published image, to about ±0.02. Over its 20 quarters the largest gaps are 0.09 for output, 0.08 for Bank Rate and 0.02 for inflation. The largest output gap is in the last quarter, where this version returns to the baseline more slowly.

**The exchange rate is left out.** The article gives a parity condition, but not which way the rate is quoted or how interest rates are scaled in it. Read as printed, with annual rates divided by four, the peak is −0.88% and the largest output gap 0.13. Letting deviations from purchasing power parity fade gives −0.95% and 0.09. Leaving it out fits as well with fewer assumptions.

The same equations can also answer a spending or tax run: see [When the Bank of England responds](policy_response.md).

## Limits

- Up to four quarters only, the length the OBR charts. Output is close to a unit root here, so a longer rise builds up quickly: 12 quarters would give −3.4%. A longer run has only the large model's figures, and `df.attrs["small_model_note"]` says what they leave out.
- Everyone knows the whole path from the first quarter.
- The OBR says it changes these values case by case, and that its forecasts are a judgement across many tools. This is not an OBR forecast.
- Unemployment, borrowing and the spending breakdown are not in the small model.
