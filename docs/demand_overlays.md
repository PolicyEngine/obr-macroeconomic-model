---
icon: material/ferry
---

# Imports and employment: what the listing does, and two overlays

Two points raised in review of the OBR's October 2025 listing:

- total imports and non-oil goods imports are fixed, so a domestic expansion lowers non-oil goods imports;
- employment is an input, not derived from GDP.

Both are confirmed below in this replication. Each has an overlay in `run_reform`. The import response is on by default since 26 December 2026 ([decisions](decisions.md)); the employment one is off. On this page "default" in a table or heading means the default at the time of the runs: both off. Every figure is from `results/demand_overlays.json` (`scripts/demand_overlays.py`, run locally on 22 Nov 2026 at 4c572fc, October 2026 EFO, window 2025Q1–2027Q4, default nominal-GDP pin). Every quarter of every run converged.

## Imports

### What the listing does

| Series | Equation | In this replication |
|---|---|---|
| Total imports `M` | none (dictionary: exogenous) | held at the EFO path |
| Services `MS` | estimated, l.223: import-weighted demand `MSTFE` (l.219), relative price `PMSREL`, specialisation index `SPECX` | dropped: `PMSREL` needs the stockbuilding deflator `PINV`, which needs inventory stocks, and `SPECX` has no data. `MS` stays at the EFO path |
| Oil `MOIL` | l.358, `TDOIL + XOIL − NSGVA`; oil demand `TDOIL` (l.353) responds to lagged non-oil GVA | live |
| Non-oil goods `MNOG` | residual, l.217: `M − MS − MOIL` | live |

- The import-content weights of l.195–l.211 feed only the indicator `MINTY` (l.209). No equation uses them to set imports.
- So imports never leak: a pound of extra demand is a pound of extra GDP.

### Government consumption +1% of GDP, imports held

`CGG` raised by 1% of baseline real GDP (£7.03bn a quarter in 2025Q1, £7.24bn in 2027Q4), for 12 quarters. Changes from baseline, £m a quarter.

| Series | q1 | q2 | q4 | q12 |
|---|--:|--:|--:|--:|
| Total imports `M` | 0 | 0 | 0 | 0 |
| Services `MS` | 0 | 0 | 0 | 0 |
| Oil `MOIL` | 0 | +251 | +202 | +190 |
| Non-oil goods `MNOG` | 0 | −251 | −202 | −190 |
| GDP per pound of shock | 1.013 | 1.017 | 1.024 | 1.039 |

- Non-oil goods imports fall, as the review said, but here the cause is oil, not services.
- In the OBR's own build l.223 is live. Applying it to this run's demand path (a partial calculation, no feedback) gives services +£242m at q1 and +£314m at q12, and so non-oil goods −£242m at q1, −£549m at q2 and −£503m at q12.

### `import_response`: imports respond (now the default)

`run_reform(..., import_response=True)` changes three equations on the shocked run only. Each is a deviation from the solved baseline, so the baseline is untouched.

| Series | Overlay | Source |
|---|---|---|
| Services `MS` | l.223 in deviation form. The equation is linear in logs, so the price, specialisation, dummy and constant terms cancel when held at baseline. That leaves the published `MSTFE` and lagged-`MS` coefficients: 0.82 on impact, long-run elasticity 1.079 | the listing's own estimated equation |
| Non-oil goods `MNOG` | `(MNOG_base + MOIL_base) × MGTFE / MGTFE_base − MOIL`: all goods imports, oil included, per unit of import-weighted demand held at baseline; non-oil goods are that total less the oil imports the listing computes | weights: l.211 (0.176 consumption, 0.064 government consumption, 0.175 investment, 0.410 goods exports). **The elasticity of 1 is our assumption.** The listing has no estimated goods-import equation |
| Total `M` | `MNOG + MS + MOIL` (l.217 inverted) | identity |

- Why l.211 is the goods import content: its weights and the services weights of l.219 sum to the total import-content weights of l.195–l.201 (0.176 + 0.081 = 0.257 for consumption, 0.064 + 0.030 = 0.094 for government consumption). A test checks this.
- Whether the l.211 weights cover oil cannot be settled from the listing.
  - For: the total weights are scaled against all imports, oil included (`MINTY`, l.209), and the goods and services weights sum to them. The variable list calls `MGTFE` "final demand weighted by import intensity (goods)".
  - Against: l.211's export term is non-oil goods exports only, and the relative price beside it (`PMGREL`, l.213) uses the non-oil goods import price.
  - The baseline levels do not decide it: goods imports are 1.04 to 1.06 times `MGTFE` with oil and 0.92 to 0.97 times without.
- The overlay takes the reading that cannot count oil twice: the goods total, oil included, is unit-elastic, and the listing's oil equation only sets the split between oil and non-oil.
- Until 22 Nov 2026 it scaled non-oil goods alone and added the listing's oil response on top. Oil demand has an elasticity of 1.9 to non-oil output (l.353), so goods imports ran above the unit-elastic path.
- The cost if the weights are in fact non-oil: total imports are £107m to £186m a quarter lower from q2 (and £54m higher in q1) than under the earlier form, and GDP per pound is 0.909 / 0.907 / 0.918 at q1 / q4 / q12 instead of 0.916 / 0.888 / 0.901.
- No other source was used. An estimated goods-import elasticity from OBR or ONS documentation would replace the assumption; none is in this repo and none was downloaded.

Same shock, with the overlay. £m a quarter.

| Series | q1 | q2 | q4 | q12 |
|---|--:|--:|--:|--:|
| Total imports `M` | +723 | +794 | +809 | +850 |
| Services `MS` | +241 | +297 | +301 | +310 |
| Oil `MOIL` | 0 | +225 | +185 | +168 |
| Non-oil goods `MNOG` | +482 | +272 | +324 | +372 |
| Goods including oil | +482 | +497 | +508 | +539 |
| Imports as a share of the shock | 10.3% | 11.3% | 11.5% | 11.7% |
| GDP per pound of shock | 0.909 | 0.902 | 0.907 | 0.918 |
| Consumption | +81 | +105 | +151 | +253 |

- Without the overlay consumption rises by +90 / +117 / +169 / +285.
- For a 1p basic-rate rise (£1,616m a quarter) the overlay lowers imports by £41m at q1 and £151m at q12, and current-price GDP per pound of revenue at q12 goes from 0.37 to 0.26.

### What it is not

- Not the OBR's public services multiplier (0.45 in year 0, fading). Leakage of 9% to 12% takes the figure to 0.90 to 0.93, and nothing makes it fade.
- Import prices and exports do not respond. Relative prices are held at baseline in l.223.
- Non-oil goods imports jump at q1 and fall back at q2 (+482, then +272). Oil imports respond with a one-quarter lag (l.353), so in q1 the whole goods response lands on non-oil goods. The goods total is smooth.
- The services leg and the inverted identity rest on the listing alone. The goods leg rests on the unit-elasticity assumption and carries about two-thirds of the response (£482m to £539m of £723m to £850m).
- Sensitivity, goods elasticity 0 (only the listing's own equations respond; not an option of `run_reform`): imports rise by £241m / £302m / £312m at q1 / q4 / q12 (2% to 4% of the shock) and GDP per pound is 0.978 / 0.980 / 0.995. So the assumption accounts for about 0.07 of the fall in GDP per pound, and the listing's services equation for about 0.04.
- Measured under the default nominal-GDP pin only; `nominal_gdp_pin=False` is refused.
- Nominal side, checked in one local run on 22 Nov 2026 at 9c5ca4b (same shock; not in the results file). £m a quarter at q1 / q4 / q12:
  - borrowing (`CGNB`, `PSNBNSA`) is the same with and without the overlay, +7,516 / +7,698 / +8,221: receipts have no equation;
  - current-price imports rise by +736 / +834 / +917 and the trade balance falls by the same amount; import prices do not move;
  - current-price GDP rises by +6,792 / +6,956 / +7,578 instead of +7,570 / +7,856 / +8,584, and the difference falls on company profits;
  - measured business investment moves by −16 / −11 / −2 (default −9 / −13 / −3), so the overlay brings no deflator artefact.
- It cannot be combined with `published_conventions`, the investment closure, `price_passthrough`, `monetary_conditioning` or `debt_interest` (none was measured with it).

## Employment

### What the listing does

| Series | Equation | In this replication |
|---|---|---|
| Total employment `ETLFS` | l.153, `1000 × HWA / AVH` | live, but hours `HWA` (l.169 is commented out) and average hours `AVH` are EFO inputs |
| Unemployment `ULFS`, rate `LFSUR` | l.163 and l.165, from population, participation and `ETLFS` | live; reproduces the EFO, and moves with nothing |
| Market sector employment `EMS` | estimated, l.145: lagged market sector GVA `MSGVA` (short-run 0.171, long-run elasticity 1 closing at 0.6% a quarter) and the real product wage | live |
| General government employment `EGG` | none | held at the EFO path |
| Private wage bill `WFP` | l.589, uses `EMS` | dropped (`ADJW` has no data), so employment does not reach household income |

- No equation links `EMS` to `ETLFS`. A shock moves `EMS` and leaves total employment, unemployment and hours exactly unchanged.

### `employment_response=True`

`run_reform(..., employment_response=True)` adds one equation on the shocked run: `HWA = HWA_base × (1 + (EMS − EMS_base) / ETLFS_base)`.

- The change in `EMS` passes one for one to `ETLFS`, with average hours held. Unemployment then follows from l.163 with participation and population held.
- The `EMS` equation is the OBR's. **The one-for-one bridge is our assumption.**
- It reaches consumption through the unemployment term of l.4 (−0.0084 per point) and earnings through l.232. It does not reach the wage bill or household income.
- No Okun coefficient (a rule of thumb linking unemployment to GDP) is used: none is in the listing, and no OBR or ONS source for one is in this repo.
- Measured under the default nominal-GDP pin only (`nominal_gdp_pin=False` is refused). It cannot be combined with `published_conventions`, the investment closure, `price_passthrough`, `monetary_conditioning` or `debt_interest` (none was measured with it). It can be combined with `import_response`.

### Results

Changes from baseline. Employment in thousands, unemployment rate in percentage points.

| Shock | Mode | Employment q4 | q8 | q12 | Unemployment rate q12 | GDP q12, £m |
|---|---|--:|--:|--:|--:|--:|
| 1p basic rate, £1,616m a quarter | default | 0 | 0 | 0 | 0 | −529 |
| | employment | −3.8 | −9.0 | −13.1 | +0.036 | −601 |
| | employment + imports | −2.7 | −6.2 | −8.9 | +0.025 | −408 |
| Government consumption +1% of GDP | default | 0 | 0 | 0 | 0 | +7,527 |
| | employment | +46.8 | +75.3 | +87.7 | −0.241 | +7,911 |
| | employment + imports | +34.2 | +52.4 | +60.7 | −0.167 | +6,827 |

### Read the government-consumption rows with care

- The listing's labour demand covers the market sector only, and government employment has no equation. People the government hires with the money are not counted, so this is a partial jobs figure.
- Government GVA rises with government consumption (l.760, `GGVA/GGVA(-1) = CGG/CGG(-1)`) and takes about 57% of the shock. Market sector GVA rises by £2.4bn to £2.7bn a quarter on a £7bn shock, and l.145 turns that into jobs.
- The real-product-wage term of l.145 adds next to nothing: `PSAVEI/PMSGVA` falls by 0.5% on impact and is back to baseline by q12.
- The table above predates the joint fit of market employment, pay and the market GVA deflator. With imports held, the q12 jobs effect in thousands changed from +87.75 to +80.95 for government consumption and from −13.06 to −12.03 for the household tax rise (`tests/test_demand_overlays.py`). The size of the correction depends on the shock.
- A run with `var="CGG"` carries `employment_response_warning` in `df.attrs`, which says this in plain words.

**Corrected on 27 December 2026.** The government GVA level used to be a seed of 20% of GDP. It now comes from the ONS series: £79bn a quarter in early 2023, not £138bn. With the old seed government GVA took 94% to 96% of a spending shock, market sector GVA fell, and this overlay showed employment falling by up to 19.7 thousand when spending rose.

## Reproduce

```bash
uv run python scripts/demand_overlays.py          # about seven minutes
uv run pytest --runslow tests/test_demand_overlays.py
```
