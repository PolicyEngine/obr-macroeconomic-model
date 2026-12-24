---
icon: material/pin
---

# The nominal-GDP pin (l.690)

The nominal-GDP pin swaps the l.688 nominal-GDP identity for the OBR's
commented-out l.690:

```
GDPMPS = PGDP * GDPM / 100
```

**It is the default since 6 Nov 2026 (#42).** `baseline.build`,
`calibration_score.raw_solve` and `build_scorecard`, and `forecast.forecast`
default to `nominal_gdp_pin=True`. `run_reform` defaults to
`nominal_gdp_pin=None`, which means the pin under the demand closure and the
published closure under `investment_closure=True` (corporation-tax runs). The
investment closure holds PIF exogenous, so l.688 already determines nominal GDP
there and the pin would remove both l.337 and l.688; an explicit
`nominal_gdp_pin=True` with the investment closure is refused.

The published closure stays available: pass `nominal_gdp_pin=False`, or
`--published-closure` on the scorecard and forecast CLIs. Its numbers are
kept below for comparison. The tables in this file that say "Published
closure" vs "Nominal GDP pinned" were measured when the pin was opt-in; the
regression gates now pin the right-hand column.

## Caveats of the pin as the default

- **PIF levels sit above the EFO over long horizons.** The pin determines
  PIF, but in the 25-quarter reform baseline (2025Q1–2031Q1) it runs
  +0.4% above the EFO in 2025Q1, up to +6.0% within the first 12 quarters
  and +7.8% by 2031Q1 (121.7 against 112.9). Reform deltas are unaffected,
  because the baseline and the shocked run share the path. PIF levels feed
  PIBUS (l.124), sectoral nominal investment (IHHPS, ICCPS, IPCPS), VALPS
  (l.106) and GGIDEF (l.100), so level readings of those series beyond
  2027 carry this gap. It does not reach real business investment: COCU uses
  a fixed seed. `test_pinned_reform_baseline_pif_stays_near_the_efo_over_25_quarters`
  bounds it at 10% over the full horizon and 7.5% in the first 12 quarters.
- **Company profits take more than the whole of a spending shock.** For
  +£1.25bn a quarter of CGG, FYCPR rises £1.33bn to £1.46bn a quarter (nominal
  GDP rises at the fixed PGDP while compensation is exogenous). In this model
  corporation-tax receipts do not follow: `CT = NSCTP + NNSCTP` (l.408) and
  neither component has an equation, so no in-model receipt moves, and
  borrowing moves only by the cash cost of the spending itself (since 18 Nov
  2026; not at all under the real-only shock). Nothing in this repo or in the hosted PolicyEngine/macro
  scoring reads FYCPR. A downstream scorer that applied the 25% main rate to
  the FYCPR delta would book about £0.33bn to £0.37bn a quarter of extra
  corporation tax per £1.25bn of spending, which is an artefact of the
  exogenous wage bill, not an estimate of the profits response. Do not
  feed FYCPR deltas into fiscal scoring without re-deriving them.
- **A real-only spending shock moves measured business investment.** Under
  the demand closure IBUS is the residual `IF − GGI − …` with IF exogenous.
  A real CGG shock with nominal CGGPS held makes l.337 absorb the nominal
  gap in PIF (about +0.94), which raises GGIDEF and lowers real GGI, so IBUSX
  reads +17.5% of the shock on the March 2026 EFO (16.9% on the October
  2026 EFO, 2026Q1–2027Q4; 0.09% under the published closure). This is deflator propagation, not an investment response. GDP
  is unaffected. A nominal-consistent shock (CGGPS moved too) removes it,
  and since 18 Nov 2026 that is what a default `CGG` shock under the pin
  is (`reform_analysis.NOMINAL_SPENDING_LEGS`): `run_reform` also moves
  CGGPS, CGGPSPSF and PSCE by shock × baseline CGGPS/CGG, so IBUSX stays
  within 0.3% of the shock and borrowing rises by the cash cost. The
  real-only shock described in this bullet is `nominal_consistent=False`.

## The problem it solves

Three published equations involve nominal GDP and the investment deflator:

| Line | Equation | Status in the October 2025 code |
|---|---|---|
| l.114 | `IFPS = IF * PIF / 100` | live |
| l.337 | `PIF = (GDPMPS - CGGPS - CONSPS - DINVPS - VALPS - XPS + MPS - SDEPS) * 100 / IF` | live ("re-written to enable indirect T2 fix") |
| l.688 | `GDPMPS = TFEPS - MPS + SDEPS` | live |
| l.690 | `' GDPMPS = PGDP * GDPM / 100` | commented out |
| l.713 | `'PGDP = 100 * GDPMPS / GDPM` | commented out ("exogenised to enable indirect T2 fix") |

With l.114 and TFEPS (l.681) substituted in, l.337 and l.688 are the same
equation (published_model_review.md, G6). The pair (GDPMPS, PIF) is one
equation short. A Gauss-Seidel solve leaves PIF at whatever value it starts
from. In the de-seeded raw scorecard solve, which restarts each quarter from
the model's own previous value, PIF random-walks (106.7 → −4.6 → 317 against
an EFO path of about 105). Nominal GDP follows it, and company profits (a
residual of nominal GDP) swing by up to £235bn.

## Why the OBR commented out l.690

The listing and the OBR's documentation point the same way.

1. **The 2013 model was closed differently.** Briefing Paper No. 5 (OBR,
   October 2013) has nominal GDP as the expenditure identity
   (`GDPM£ = TFE£ – M£ + SDE£`, eq. 2.133), real GDP as an identity
   (eq. 2.139), the GDP deflator as the ratio of the two
   (`PGDP = 100*(GDP£/GDP)`, eq. 2.143) and PIF as an estimated behavioural
   equation (eq. 4.43). That system is exactly determined. l.690 was not
   needed, because PGDP was an output.
2. **The October 2025 code is in its "indirect T2 fix" configuration.** The
   OBR's own comments mark the switches: real GDP's identity is "switched off"
   (l.701–703) and DINV is its residual (l.17–19); PGDP is "exogenised"
   (l.711–713); PIF's estimated equation is commented out and PIF is
   "re-written" as the residual of nominal GDP (l.335–339). The variable
   dictionary agrees: GDPM (dict 530) and PGDP (dict 534) are "Exogenous / No
   Equation". The same pattern recurs for total investment (IF exogenous,
   IBUS residual, l.82–86), imports (M exogenous, MNOG residual, l.215) and
   spending (PSCE exogenous, CGSUBP residual, l.502). In each case a target
   the OBR forecasts outside the model is imposed, and one component is made
   the residual that absorbs it.
3. **Once GDPM and PGDP are both inputs, l.690 is redundant as an equation
   but true as a fact.** With both imposed, nominal GDP is fixed by
   definition. Keeping l.690 live alongside l.688 would give GDPMPS two
   equations. The OBR kept the expenditure form and made PIF the residual of
   it. That only determines PIF if nominal GDP is imposed as well. Briefing
   Paper No. 5 (paras 1.11–1.12) says imposed values "override" the
   placeholder equations in the code, so the most likely reading is that the
   OBR imposes its nominal-GDP forecast on GDPMPS in the working file, and
   PIF absorbs it. The release does not show this step.
4. **The published forecast obeys l.690.** In the EFO data shipped with this
   repo, `PGDP × GDPM / 100` equals GDPMPS to within 0.05% in every quarter
   from 2021Q1 to 2031Q1 (rounding; October 2026 EFO: 0.05% in outturn and
   0.0135% in forecast quarters, to 2032Q1). The l.337 residual reproduces the
   published PIF to within 0.3–0.7% over 2025Q1–2027Q4.

The label "T2 fix" is the OBR's and is not defined in the release or in
Briefing Paper No. 5. The reading above is inferred from the code comments and
the dictionary; it is not documented by the OBR.

## Is the pin consistent with how the OBR runs the model?

Partly, and the difference matters.

- **What matches.** In the OBR's configuration nominal GDP equals the imposed
  deflator times imposed real GDP, and PIF is the residual. The pin gives the
  same determination: PGDP is exogenous in this repo too (held at the EFO
  path), so the pin adds no assumption about the deflator. It removes the
  free PIF.
- **What differs.** This repo makes real GDP endogenous (`GDPM_EQ`, DINV held
  at its EFO path), so that shocks can move GDP. Under the pin, a shock that
  moves real GDP moves nominal GDP at an unchanged GDP deflator. Any mismatch
  between the deflators of the components (PCE, GGFCD and so on) and the fixed
  PGDP lands in PIF. That is a property of combining an endogenous GDPM with
  the OBR's exogenous PGDP; the OBR never faces it, because its GDPM is
  imposed too.
- **The alternative closure** holds PIF at its EFO path instead
  (`make_exogenous("PIF")`). l.688 then determines nominal GDP from its
  components and the implied deflator moves. This is what the investment
  closure in `reform_analysis.py` already does, for a separate reason. It is
  not the OBR's configuration, because PIF is a residual there and not an
  input. Both closures are tabled below.

The ~4% raw GDP error in the scorecard (4.24% under the pin, 4.28% under the
published closure, 18 Nov 2026 on the October 2026 EFO) is a closure artifact of this
emulator (GDPM is exogenous in the OBR's published model). It is not an OBR
forecast error, under either closure.

## Results

Measured on 6 Nov 2026 on the March-2026 EFO vintage. Scripts and JSON are
in the round-2 session notes (`r2.py`, `score.json`, `forecast.json`,
`hh.json`, `cgg.json`, `r.json`, `debtu.json`).

### Raw calibration scorecard (2025Q1–2027Q4, de-seeded raw solve)

| Variable | Published closure | Nominal GDP pinned (l.690) | PIF held at EFO |
|---|--:|--:|--:|
| Real GDP (closure artifact, see above) | 4.32% | 4.16% | 4.19% |
| Consumption | 7.22% | 6.96% | 7.00% |
| Business investment | 15.28% | 8.38% | 9.80% |
| Unemployment rate | 1.01pp | 1.01pp | 1.01pp |
| RPI inflation | 1.71pp | 1.71pp | 1.71pp |
| Household income | 6.18% | 4.66% | 4.81% |
| Real household income | 5.94% | 4.42% | 4.57% |
| Company profits | 82.77% | **18.04%** | 23.71% |
| Current account (% of GDP) | 3.02 | 2.19 | 2.18 |
| Trade balance (% of GDP) | 0.69 | 0.68 | 0.68 |
| Within band | 6 of 11 | **7 of 11** | 7 of 11 |
| PIF range over the window | −4.6 to 317 | 106.8 to 114.3 | 102.7 to 107.4 (EFO) |
| `GDPMPS − PGDP·GDPM/100`, max | £337bn | 0 | £10.3bn |
| Expenditure identity gap, max | 0 | 0 | 0 |

This table was measured on 6 Nov 2026, before the receipts identities went
live (#56). Re-measured on 11 Nov 2026 with them live, the pinned column
reads consumption 6.95%, household income 4.65%, real household income
4.41% and company profits 17.90% (the rest unchanged); the published
closure reads real GDP 4.16%, consumption 6.96%, business investment
16.90%, household income 6.00%, real household income 5.76%, company
profits 41.71%, current account 2.99% and trade balance 0.68% of GDP. The
PIF-held column was not re-run.

Re-measured again on 15 Nov 2026 with the ended EU payments `GNP4` and
`EUVAT` held at zero (#62; calibration-scorecard job of CI run 43720827000
on main 6fbbe06). Pinned: real GDP 4.12%, consumption 6.90%, business
investment 8.38%, household income 4.50%, real household income 4.26%,
company profits 12.45%, current account 1.19% and trade balance 0.68% of
GDP; 8 of 11 within band. Published closure: 4.14%, 6.92%, 17.19%, 5.97%,
5.73%, 43.64%, 2.11% and 0.68%; 6 of 11. Unemployment (1.01pp) and RPI
inflation (1.71pp) are unchanged. The table above is kept as the 6 Nov
record. The PIF-held column was not re-run.

Re-measured on 16 Nov 2026 after the re-anchor to the October 2026 EFO
(calibration-scorecard job of CI run 43866052221, commit 5eccd49; that run's
hard-gate jobs failed on the pins re-set in 41dd8f1, whose full CI run
43885876247 is green). Pinned: real GDP 4.25%, consumption 7.24%, business
investment 7.34%, household income 4.30%, real household income 4.52%,
company profits 12.32%, unemployment 1.17pp, RPI inflation 2.32pp, current
account 0.91% and trade balance 0.41% of GDP; 8 of 11 within band. Published
closure: 4.51%, 7.67%, 18.21%, 6.51%, 6.72%, 109.96%, 1.17pp, 2.32pp, 3.32%
and 0.41%; 6 of 11. On the October databank the EFO's own forecast deflator
is not exactly nominal over real GDP (at most 0.0135%, 2026Q4), so the pin
moves nominal GDP off the published path by at most that much.

Re-measured later on 16 Nov 2026 after household taxes `TYWHH` (l.612) were
held on their data path (their ONS components are not seasonally adjusted;
the gap had put a first-quarter dip of 11% to 13% into raw household
income). Pinned: real GDP 4.05%,
consumption 6.92%, business investment 7.34%, household income 3.08%, real
household income 3.29%, company profits 11.66%; the rest unchanged; 8 of 11.
Published closure: real GDP 3.82%, consumption 6.55%, business investment 22.13%, 3.69%, 3.82%, 47.74%,
current account 1.03% of GDP; 7 of 11. The fall is the removal of a
data-basis artefact, not better fit.

Re-measured 18 Nov 2026 with the forecast 16+ population on the EFO-implied
path instead of held flat (`calibration_scorecard.md`). These are the current
figures. Pinned: real GDP 4.24%, consumption 7.23%, business investment
7.34%, unemployment 0.62pp, household income 3.10%, real household income
3.30%, company profits 12.88%; the rest unchanged; 9 of 11. Published
closure: 4.28%, 7.30%, 14.19%, 0.62pp, 4.04%, 4.25%, 22.47%, current account
1.33% of GDP; 8 of 11.

Employment (a trivial identity) scores 0.00% in all three. Under the pin PIF
runs 3–6% above the EFO path, because real GDP does (the closure artifact).

### Held-add-factor forecast (anchored, 2026Q1–2027Q4)

The anchored forecast barely moves: real GDP 0.27% → 0.28%, consumption
0.19% both ways, unemployment 0.69pp both ways, business investment 13.32% →
10.00%, company profits 14.86% → 13.48%, current account 1.39% → 1.51% of
GDP, trade balance 0.25% both ways. Within band stays 6 of 8 (business
investment moves into band, the current account moves just out of it).

### Shock sweeps (run_reform machinery, 2025Q1–2031Q1, 25 quarters)

Every quarter of every pinned run exits on the convergence tolerance. Under
the published closure every quarter exits on the stall break (#38).
Re-measured on 11 Nov 2026 (Actions run 43015054425, 2025Q1–2031Q1): 25 of
25 quarters exit on tolerance in the baseline and the shocked solve for CGG
+£1.25bn, the household tax, Bank Rate +1pp and CGIPS +£3bn, and in the
published-conventions solve. The tolerance covers the equations that
evaluate; equations with missing inputs are dropped and keep their data
values.

### Published conventions under the pin

`run_reform(..., published_conventions=True)` imposes the OBR's multiplier as
an add-factor on the GDPM identity. Under the published closure that
add-factor has no feedback. Under the pin it does: real GDP sets nominal GDP
(l.690), profits take the change, part reaches household income and
consumption responds (l.4), and consumption is in GDPM. Each £1 of add-factor
moved GDP by about £1.014, so the one-shot add-factor delivered 0.594 where
the convention used then said 0.6 (742.9 against 750 in the first quarter of a
+£1.25bn CGG shock). The add-factor is now iterated until every quarter is
within £0.5m of multiplier × shock (3 solves; 749.999 against 750), and the
run raises if it cannot get there. Consumption is not overridden: under the
pin it moves by +£10m to +£23m in that run (0.8% to 1.9% of the shock),
where under the published closure it stayed under £1m.

| | Published closure | Nominal GDP pinned |
|---|--:|--:|
| Household tax, rise + cut, max (% of peak) | 125% | 0.2% |
| Household tax, 4x vs 4 × 1x, max (% of peak) | 51% | 0.3% |
| Household tax, 12q rise, GDP at q24 | −853m | −93m (peak −533m at q11) |
| Household multiplier, year 1 / q11 | 0.145 / 0.342 | 0.145 / 0.330 |
| Bank Rate, peak GDP per 100bp (+25 / +100 / −100 / +200bp) | 0.138 / 0.061 / 0.064 / 0.076% | 0.058 / 0.057 / 0.059 / 0.057% |
| Bank Rate, 0.25pp × 4 vs 1pp, max (% of peak) | 180% | 1.0% |
| Bank Rate, GDP per 100bp at q8 / q16 / q24 | −0.015 / −0.012 / −0.038% | −0.008 / −0.003 / −0.001% |
| CGG +£1.25bn × 12q, rise + cut, max (% of peak) | 51% | 0.001% |
| CGG, GDP per £ of shock at q0 / q11 / q12 / q24 | 1.000 / 0.999 / 0.000 / −0.51 | 1.014 / 1.049 / 0.039 / 0.017 |
| CGG, max change in PIF | 11.3 (at q24) | 0.97 (in the window) |

Under the published closure, the +£1.25bn CGG run, the +25bp, +100bp and
+200bp Bank Rate runs all show the same late jump in PIF (about +11 index
points at q24), which moves GDP by £0.6bn. That is the free PIF, not the
shock.

**What the pin changes for a spending shock.** Under the published closure a
CGG shock is pure passthrough (multiplier 1.000), because nominal GDP does not
respond at all. CGGPS has no equation, so a real CGG shock with nominal
spending held lowers the deflator GGFCD (l.383) instead. Under the pin,
nominal GDP rises at the fixed PGDP. Wages are exogenous, so the extra
nominal income goes almost entirely to company profits (FYCPR +£1.33bn per
£1.25bn of CGG). Household income rises by about £170m a quarter,
consumption follows (+£17m on impact, +£59m by q10), and the
multiplier rises from 1.014 on impact to 1.049 by q11. When the shock ends, it
drops to 0.039 and decays to 0.017 by q24. With the real-only shock, PIF
absorbs the nominal gap (+0.94 index points per £1.25bn). Shocking CGGPS by
`shock × GGFCD/100` as well, so the shock is consistent in nominal terms,
removes the PIF move (at most 0.015) and leaves GDP almost unchanged
(1.013 → 1.042, then 0.031 at q12). So the multiplier above 1 is the model's
income side, live for the first time, and not a PIF artifact. Since 18 Nov
2026 this is the default `CGG` shock under the pin, with CGGPSPSF and PSCE
moved by the same cash amount so that borrowing moves too: on the October
2026 EFO, +£1.25bn a quarter for 12 quarters gives a multiplier of 1.013 on
impact and 1.040 at q12 (1.013 and 1.047 real-only), CGNB and PSNBNSA up by
£1.34bn to £1.42bn a quarter (exactly zero real-only), and IBUSX within £4m
of zero (+£200m to +£295m real-only). Moving CGGPS alone leaves borrowing
unchanged, and moving CGGPS and CGGPSPSF without PSCE still does: the
subsidy residual CGSUBP (l.504) offsets procurement one for one. Under the
published closure the same nominal-consistent shock is erratic: +£445m at
q16, four quarters after the shock ends, with PIF −3.6.

With the pin as the default, `test_temporary_government_consumption_shock_ends_when_it_ends`
and the CGG multiplier gates, which expected exactly 1.000, are re-pinned to
the measured pinned profile. A 4-quarter shock now leaves a +£19m tail (1.5%) that decays to
+£2.6m by q24.

### DEBTU (#43) on top of the pin

Adding the re-pulled DEBTU column (115 quarters to 2025Q4; snapshot not
committed) moves the pinned scorecard a little: real GDP 4.16% → 4.38%,
consumption 6.96% → 7.32%, household income 4.66% → 4.70%, real household
income 4.42% → 4.46%, company profits 18.04% → 19.39%; business investment,
the current account, the trade balance, LFSUR and RPI do not move. Within
band stays 7 of 11. Under the published closure the same column moved company
profits 82.77% → 38.17% and the current account 3.02 → 3.49% of GDP. Those
moves were PIF drift, not DEBTU.
