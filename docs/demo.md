---
icon: material/presentation-play
---

# Demo script

Six shocks that show what the emulator does and where it stops. Every number below comes from `results/demo_shocks.json`, produced by `scripts/demo_shocks.py`. The committed file was run on 26 Dec 2026 at 269504d (a branch commit; the file records it as `model_commit`), when two defaults changed: imports respond to demand, and the OBR's small model answers short Bank Rate shocks ([decisions](decisions.md)). For each shock where imports respond, the file also holds the same run with imports held (`pair_imports_held`), which equals the figures this page gave before. `tests/test_demo_shocks_fresh.py` compares the file with `run_reform` nightly. The baseline is the OBR's October 2026 EFO. The window still starts in 2025Q1 so the figures compare like for like with the March 2026 runs; 2025Q1–2026Q2 are now outturn quarters in that EFO, so read those quarters as counterfactual history.

**Closure.** Rows 1–4 and 6 use the default closure, the nominal-GDP pin. It sets current-price GDP equal to real GDP times the GDP deflator (the OBR's commented-out l.690), with the deflator on the OBR's forecast path. Row 5 uses the investment closure, which cannot be combined with the pin and holds the investment deflator instead. Every shock is sustained from 2025Q1 to the end of the window (2027Q4) unless stated otherwise. All baseline and shocked solves converged to tolerance in 12 of 12 quarters. "Converged" covers the equations that evaluate: 81 of the 372 are dropped because their inputs are missing, and they keep their data values.

**Units.** GDP is chained-volume £m per quarter. For the tax rows (2–4) the ratio column is current-price GDP per pound of current-price revenue, the basis of the OBR's multipliers. Rows 1 and 1b are real GDP per real pound of spending.

To regenerate: `uv run python scripts/demo_shocks.py` (about 70 solves; about eight minutes on a laptop, longer in the Actions job `.github/workflows/demo.yml`).

## Setup for the room

```bash
uv sync
uv run python
```

```python
from obr_macro import run_reform
df = run_reform(name="demo", var="CGG", shock=1250, periods=12)
df[["period", "delta_gdp_m", "pct_gdp"]]
df.attrs["solver_converged"]   # True
```

The first `run_reform` call builds the model template and takes about 10 seconds; the README Quick Start (three calls) took about half a minute on a laptop (25 Nov 2026). Run one call before the session starts.

## The shocks

| # | Shock (`var`, size per quarter) | GDP £m: q1 / q4 / q12 | Ratio | Published benchmark |
|---|---|--:|--:|---|
| 1 | Government consumption (`CGG`, +1,250) | +1,136 / +1,133 / +1,147 | 0.91 / 0.91 / 0.92 | OBR 0.45 in year 0, fading |
| 1b | Same, `published_conventions=True` | +562 / +562 / +362 | 0.45 / 0.45 / 0.29 | imposed OBR public services multipliers |
| 2 | Income tax basic rate +1p (`TYEM`, 1,725) | −117 / −239 / −399 | 0.07 / 0.15 / 0.26 | OBR 0.3, fading |
| 3 | Employee NICs +1pp (`EENIC`, 1,337.5) | −90 / −185 / −309 | 0.07 / 0.15 / 0.26 | OBR 0.3, fading |
| 4 | VAT +1pp (`VREC`, 2,200) | −20 / −37 / −58 | 0.009 / 0.018 / 0.030 | OBR 0.35 (July 2015); 0.33 for all tax (Nov 2023); fading |
| 4b | Same, `price_passthrough=True` | −363 / −697 / −1,231 | 0.175 / 0.345 / 0.638 | OBR 0.35 (July 2015); 0.33 for all tax (Nov 2023); fading |
| 5 | Corporation tax rate +5pp (`TCPRO`, +0.05, `investment_closure=True`) | 0 / −78 / −384 | n/a | no sourced OBR multiplier |
| 6 | Bank Rate +1pp for 4 quarters (`R`, +1.0, `periods=4`) | −93 / −298 / −25 | peak −0.042% of GDP (q4) | BoE −0.2% to −0.35% after about a year |
| 6b | Same, `monetary_conditioning=True` | −432 / −1,051 / −217 | peak −0.149% of GDP (q4) | BoE −0.2% to −0.35% after about a year |
| 7 | Government investment (`CGIPS`, +3,000, `investment_closure=True`) | +3,075 / +2,901 / +2,903 | 1.03 / 0.97 / 0.97 (real GDP per nominal £) | OBR 1.0, tapering |

Ratios are at q1 / q4 / q12. Row 6 is the large model. **For Bank Rate quote the small model instead**, which the same run returns: GDP −0.98% (q6) and inflation −0.30 points (q11) at the peak ([small model](small_model.md)).

Imports respond in rows 1, 2, 3, 4 and 6 and are held in the others, because those options cannot be combined with the import response. Do not read row 4 against 4b, or 6 against 6b, as the effect of the option alone: with imports held, row 4 is −27 / −52 / −82 and row 6 is −128 / −406 / −40.

Sizes come from HMRC's ready reckoner (June 2025, 2026-27 column, divided by four): £6.9bn a year for 1p on the basic rate, £5.35bn for 1pp on employee NICs, £8.8bn for 1pp of VAT. These are 2026-27 yields applied as a flat path from 2025Q1. The household row on [Limits](limitations.md) uses £1,616m a quarter for the same 1p; the ratios are the same (0.26 at q12).

The OBR spending multipliers in rows 1 and 1b are from its November 2023 table ("[Dynamic scoring of policy measures in OBR forecasts](https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/)"), which it says it currently uses. The figures for separate taxes are the interim OBR's June 2010 estimates, restated in EFO July 2015 Box 3.2, because the 2023 table has one row for all tax: 0.33 in year 0. All taper to zero over five years. The Bank of England range is for a 1pp rise held for one year, from its 1999 Quarterly Bulletin ("The transmission mechanism of monetary policy"), which is the same experiment as row 6.

Receipts (`PSCR`) and central government net borrowing (`CGNB`) move one for one with the revenue in rows 2–4 (+1,725 / −1,725 for income tax; +1,337.5 / −1,337.5 for NICs; +2,200 / −2,200 for VAT, every quarter). There is no second round: lower consumption does not reduce other receipts. In row 1 borrowing (`CGNB`, and public sector net borrowing) rises by the cash cost of the spending, +1,336 / +1,364 / +1,419, and receipts do not move: since 18 Nov 2026 the default `CGG` shock carries its nominal legs (`nominal_consistent=False` gives the earlier real-only shock, with borrowing at exactly zero). In rows 5 and 6 `PSCR` and `CGNB` do not move at all: the corporation-tax rate rise raises no receipts (it works through the cost of capital only), and borrowing does not respond to Bank Rate. In rows 2, 3, 4 and 6 over a quarter of the change in consumption falls on imports, so GDP moves by less than consumption.

## One line on each

1. **Government consumption.** GDP rises by most of the shock (0.91 on impact, 0.92 by q12), because the shock enters the expenditure identity directly and about a tenth goes on imports (+129m in q1, +147m by q12). A small part of the extra nominal GDP reaches consumption (+14m in q1, +44m by q12). Borrowing rises by the cash cost and nothing else on the fiscal side responds. This is accounting, not a multiplier: the OBR's figure is 0.45 in year 0, fading. `published_conventions=True` imposes the OBR's yearly values as a labelled judgement adjustment (add-factor) path: 0.45, 0.42 and 0.29 in the three years, each held for four quarters.
2. **Income tax.** The main live behavioural channel: household income to consumption. Household income falls by the revenue, and the published consumption equation lowers spending. Current-price GDP per pound is 0.07 on impact, 0.15 at q4 and 0.26 at q12 (0.11 averaged over year 1). The OBR's 0.3 is an impact multiplier that fades to zero. The order of magnitude is right but the profile is the reverse: consumption adjusts gradually to lower income, and nothing in the published equations (no output gap closing, no monetary response) pulls it back.
3. **NICs.** The same channel as income tax and the same ratios.
4. **VAT.** Receipts and borrowing move one for one, but GDP barely moves (0.018 at q4, 0.030 at q12). CPI is exogenous in the OBR's listing, so the model cannot pass VAT into prices. The tax lands on profits, and only the income the self-employed and partnerships draw from their businesses (quasi-corporation withdrawals), which follows profits, reaches households.
5. **Corporation tax rate.** Works through the cost of capital under the investment closure. Nothing moves in q1–q2, because the investment equation responds to the capital gap with a lag. Business investment then falls by 78m at q4, 240m at q8 and 384m at q12 (0.5% of its level), and GDP by the same amount (384m at q12, 0.05% of GDP). The run is 40% of the way to its plateau after 12 quarters (`df.attrs["investment_closure_plateau_fraction"]` = 0.40); the plateau is about £0.96bn a quarter, 1.2% of business investment. The OBR multiplier table this repo encodes has no corporation-tax row, so there is no sourced benchmark.
6. **Bank Rate.** The OBR's small model gives the answer to quote (above). The large model works through household interest flows and consumption only; corporate interest and the cost of capital do not respond (`df.attrs["cost_of_capital_channel"]`). Its peak is −0.042% of GDP at q4. With `monetary_conditioning=True`, which moves the mortgage rate at the 0.9 pass-through in the OBR's own household-interest equation (line 623 of the listing), it is −0.149%. Both are smaller than the Bank of England's −0.2% to −0.35%: about a fifth of it unconditioned, about half with the mortgage rate moved. The small model's fall is about three times the largest figure in that range.

## Caveats to state out loud

- **The model reproduces the OBR's equations, not its judgements.** Where the OBR adds a channel by judgement (price pass-through, monetary transmission, a multiplier convention), the emulator has no equation for it.
- **The default closure is this emulator's choice.** Under the closure as published, no quarter converges in a demand-closure run; the nominal-GDP pin is the OBR's own commented-out identity, switched on.
- **Government investment has no channel under the default closure.** `IF` has no live equation in the OBR's listing, so a government-investment shock (`CGIPS`) leaves GDP unchanged, against the OBR's capital multiplier of 1.0. `run_reform` warns, and names the two labelled routes. With `investment_closure=True` the listing's commented-out `IF` identity is live and +3,000 a quarter moves GDP by +3,075 / +2,901 / +2,903 at q1 / q4 / q12. That is identity passthrough at about 1.0, with no taper (row 7).
- **VAT (#60).** The OBR's 0.35 is its July 2015 figure for VAT. Its November 2023 table gives 0.33 for all tax. Both are judgements, not outputs of its listing. `price_passthrough=True` (row 4b) passes the tax into CPI through the listing's own cost-push weights, with the retail markup held at baseline. That is an assumption: the shipped listing holds CPI and lets the markup absorb the tax. CPI rises about 0.4%, and the ratio is 0.345 at q4, near both figures. It then keeps rising to 0.638 by q12, because nothing in the published equations makes consumption fade. The q4 match is not a calibration. `docs/price_passthrough.md` has the side-by-side table, the list of price equations that are held, and the proposal to keep the overlay opt-in, with the reasons on each side.
- **Bank Rate.** About −0.16% is the ceiling even with mortgage and deposit rates both moved (measured in the 14 Nov review, not rerun here), because investment, sterling, house prices and gilt yields have no interest-rate equation (`docs/monetary_conditioning.md`). This is a property of the published equations, not a solver fault.
- **Household-tax ratio basis (#63).** Quote the current-price ratio (0.15 / 0.26) against the OBR's 0.3. Real GDP per pound of current-price revenue (0.14 / 0.23 in this run) mixes two bases and understates by the GDP deflator (a factor of 1.06 to 1.14 here).
- **Free-running scorecard.** The ~4% free-running GDP error on [Limits](limitations.md) is a closure artifact of this emulator (GDP made endogenous, unpublished inputs seeded). It is not an OBR forecast error, and should not be presented as one.
- **Debt interest.** It does not respond to borrowing or to gilt yields in any row above. `debt_interest=True` (off by default) adds it for conventional gilts: for row 1, +8 / +61 / +230 at q1 / q4 / q12 on top of the borrowing shown, with GDP unchanged (`docs/debt_interest.md`, `results/debt_interest_examples.json`).
- **Point estimates only.** There are no confidence bands.

## What not to run live, and what to say if asked

- **Government investment (`CGIPS`) under the default closure.** GDP does not move (see the caveat above). Run it with `investment_closure=True` (row 7) instead, and say it is identity passthrough.
- **Corporation tax as receipts (`NNSCTP`).** Receipts and borrowing move (+900 / −900) and GDP by exactly zero. Use `TCPRO` with the investment closure (row 5) instead.
- **The published closure (`nominal_gdp_pin=False`) in a demand-closure run.** No quarter converges. Row 5 also has `nominal_gdp_pin=False` but converges, because the investment closure holds the investment deflator.
- **Hosted results.** Do not show them until the hosted server's model pin moves from e4d7faa to current main: they come from the published closure (no quarter converges, CGG exactly 1.00) and will not match this page. That applies to `obr_shock` as well as `score_reform`. After the pin moves, start `score_reform` through `start_job` before the session: a 5-year score takes about 12 minutes (tracked in the hosted-server repo, #243).
- **Fuel duty** is supported (`TXFUEL`; +5% = 300 a quarter gives GDP −5 at q4, −8 at q12), but it is the VAT story at a seventh of the size. With `price_passthrough=True` it gives −50 / −96 / −170 at q1 / q4 / q12 (current-price ratio 0.178 / 0.349 / 0.647).

## Business-investment bracket (#61)

- #61 corrects the business-investment equation's bracket and is on main. Corporation-tax deltas (row 5) were unchanged to the pound by it; only the unguarded zero-shock level path in the README moved.

*The two sections below are a log of earlier changes, all with imports held.*

## October 2026 EFO re-anchor

- Moving the baseline from the March 2026 EFO to the October 2026 EFO changes the shock figures by revision size only: GDP deltas by at most £8.8m a quarter (row 6b, q5), the household ratio from 0.37 to 0.38 at q12, VAT from 0.044 to 0.043 at q12. Every baseline and shocked solve still converges in 12 of 12 quarters, and the same 81 equations are dropped.

## Forecast population on the EFO-implied path (18 Nov 2026)

- Putting the forecast 16+ population on the path the EFO implies (it had been held flat) leaves every q1–q4 figure on this page unchanged and moves later quarters by under 1%: the household ratio at q12 from 0.376 to 0.374 (shown as 0.38, now 0.37), income tax GDP at q12 from −569 to −565, VAT with pass-through from −1,240 to −1,231 (0.643 to 0.638), government investment from +2,932 to +2,903. Regenerated on Actions run 44392261807.
