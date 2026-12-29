---
icon: material/account-cash-outline
---

# When households lose income

In the listing a £1 income tax rise lowers GDP by 11p in the first year. The OBR's own figure is about 30p. This page asks whether the listing understates how much households cut back, and adds an option for it.

## Re-estimating the equation changes nothing

The listing's consumption equation (l.4) says spending rises 0.10% in the quarter when real income rises 1%. We estimated it again on ONS data:

<!-- table:reestimate -->
| Years | Quarters | Coefficient | Standard error |
|---|--:|--:|--:|
| **The OBR's listing (l.4)** | | **0.10** | |
| All years before Covid (1987Q2 to 2019Q4) | 131 | 0.06 | 0.04 |
| From 1997 (1997Q1 to 2019Q4) | 92 | 0.11 | 0.06 |
| Before the financial crisis (1987Q2 to 2007Q4) | 83 | 0.05 | 0.04 |
| After the financial crisis (2008Q1 to 2019Q4) | 48 | 0.10 | 0.09 |
| All years, leaving out 2020 and 2021 (1987Q2 to 2026Q3) | 150 | 0.07 | 0.04 |
<!-- /table:reestimate -->

**The data give no reason to change the OBR's number.** The estimates run from 0.05 to 0.11, so the equation stays as published. Housing wealth and the real interest rate are left out of our version, because ONS publishes no code for the first and the listing's coefficient on the second is tiny.

That coefficient is an average over income changes of every kind, large and small, up and down, expected or not. A tax rise is one particular kind.

## What households say about losing income

The Bank of England asked UK households about unexpected income changes over the past 12 months, in four survey waves ([Bunn, Le Roux, Reinold and Surico 2017](https://www.bankofengland.co.uk/working-paper/2017/the-consumption-response-to-positive-and-negative-income-changes), p. 8):

- **After a loss** they cut spending by 64p for each £1, on average (1,172 answers).
- **After a gain** they spent 14p of each £1 (1,080 answers).

The listing's first-year response is close to the second figure for gains and losses alike.

## The option

```python
df = run_reform("Income tax", "TYEM", 1725, income_loss_response=True)
```

Where a run lowers household income, spending falls by 64p for each £1 lost, from the first quarter. If the listing already gives more, it is kept. **Income gains are unchanged.** It is **off by default**.

GDP lost per £1 of tax raised (gained per £1 cut), in current prices, average by year:

<!-- table:runs -->
| Run | Year 0 | 1 | 2 |
|---|--:|--:|--:|
| Tax rise, default | 0.11 | 0.20 | 0.25 |
| **Tax rise, with the option** | 0.47 | 0.47 | 0.47 |
| Tax rise, with the option and `policy_response` | 0.39 | 0.21 | 0.10 |
| Tax cut, default | 0.11 | 0.20 | 0.25 |
| Tax cut, with the option | 0.11 | 0.20 | 0.25 |
| OBR, November 2023, all taxes | 0.33 | 0.30 | 0.23 |
<!-- /table:runs -->

Source: `results/income_losses.json`.

## How far to trust it

- **It overshoots the OBR's figure**, where the default falls short. We tried three shares from the same study: 55p, 64p and 71p. We use 64p because it is the headline average. 55p lands nearer the OBR's figure, but picking it for that reason would be fitting the answer.
- **The survey is not about tax policy alone.** For losses put down to higher taxes or lower benefits the average is higher, 71p, but on 119 answers in one wave.
- **People reported their own spending.** The survey covers unexpected changes. The effect of a tax rise announced well ahead could be smaller.
- **Only the first year has evidence.** The survey asks about 12 months. Holding the share after that is our assumption, and so is applying it from the first quarter.
- **It is a fixed cut, not a new equation.** The lower spending does not feed back into the size of the cut, and spending returns to the listing's path in the quarter the income loss ends.
- **Bank Rate does not respond** unless `policy_response=True` is also set, as in the third row.

## What it does not change

- **The evaluation page scores the default run**, so the income tax check still fails there: 0.11 against 0.30. With the option it would also fail, from above.
- Wages, employment and investment still do not respond.
- **The figure to quote is still the OBR's published one**, in the `obr_published_*` columns ([getting started](getting-started.md#which-figure-to-quote)).
