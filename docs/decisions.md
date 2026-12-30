---
icon: material/scale-balance
---

# Decisions

Dated modelling decisions, the evidence behind each, and what was left out.
Newest first.

## 28 December 2026 (the OBR's published effect first)

- **Decision.** For the levers in the OBR's November 2023 table, `run_reform`
  appends the OBR's published GDP effect, and `gdp_summary` prints it before
  the model's own. No existing column, option or default changes.
- **Why.** The model's first-year effect is 0.91 for government consumption
  against the OBR's 0.45, and 0.11 for income tax against about 0.3. The OBR
  applies its multipliers as judgement, outside the equations it publishes.
- **Not a validation.** The new figures match the OBR by construction. The
  evaluation keeps scoring the model's own dynamics, and both rows still fail.
- **Why not `published_conventions`.** It replaces the model's GDP path,
  switches the import response off, solves again, and refuses levers with live
  behaviour such as income tax. The new columns use the same table.
- **Judgement in the mapping.** The table has one tax row (0.33 in year 0); the
  text gives 0.3 for income tax. The columns use the row, because only it has a
  path. Company taxes get no figure, because the article does not say whether
  the row covers them. A household costing gets a figure
  only if the caller says it is a tax or a benefit change (`obr_row`): the
  figures are 0.33 and 0.60, and neither the amount nor its sign tells.

### Why the model's own income tax effect is 0.11

Checked on `TYEM` +£1,725m a quarter. No coding error was found in the channel:
iterating l.4 by hand from the income path gives the model's consumption path to
within £0.1m.

- **Income falls by the whole tax.** `HHDI` falls by £1,741m in the first
  quarter: the tax, and a little lost profit income.
- **Consumption takes little of it.** Real consumption falls by 10% of the lost
  real income in quarter 1 and 20% in quarter 4. The short-run elasticity in l.4
  is 0.10, and an eighth of the gap to the long run closes each quarter.
- **Imports take over a quarter of that fall.** With imports held the effect is
  0.16.
- **What 0.3 would need.** About 40% of the lost income in the first year. The
  equation reaches that only in the long run (41%).
- **What the OBR says.** Its multipliers reflect how much people save and how
  much goes on imports. It does not derive them from these equations.
- **One real gap, small in the first year.** Lost saving never lowers household
  wealth. Deposits, unsecured debt, equity and pensions (`DEPHHx`, `OLPEx`,
  `EQHH`, `PIHH`) lack inputs and are dropped from the solve, so `NFWPE` even
  rises by about £40m. If all lost saving came off `NFWPE`, consumption would
  fall by about 4% more in the first year and 26% more in the third (a hand
  estimate, not a solve). Left open: a fix needs those inputs or a rule for them.

## 27 December 2026 (government output level)

The listing gives government value added (`GGVA`) only as growth, so its level
is ours to set. It was seeded at 20% of GDP, a round number with no source.

| Question | Decision | Why |
|---|---|---|
| Level of `GGVA` | The ONS nominal series `GGVAPS` in the price reference year | Real and nominal totals are equal in that year. The market sector deflator then averages 100 there, as every other deflator does; with the seed it averaged 112 |
| Which year | Read from the data: the one year where `CGGPS` and `CGG` have the same total (2023) | It moves when the ONS re-bases |
| If the data is missing | Stop with an error | A fallback share is what this replaces |

- Government output was about three quarters too high, and market sector
  output about a tenth too low.
- `employment_response` for government consumption changes sign: +1% of GDP
  now raises employment by 34 thousand after a year and 61 thousand after
  three with imports responding. It used to fall by up to 19.7 thousand.
- `BPA` (15% of GDP) and `EMS` (80% of employment) also have a fallback
  share. It is never used in a solve: `BPA` has data from 1972 and `EMS` from
  1998.
- Reform templates now fit `EMS`, `PSAVEI` and `PMSGVA` together (#110).
  The fitting solve holds all three at their data paths. Both runs then use
  the same log adjustments for employment and pay and level adjustment for
  the deflator. This replaces the old pay residual and leaves the general
  exclusion of equations with date dummies in place. Total employment still
  follows the change in market jobs one for one under the overlay.

## 26 December 2026 (two defaults)

### Imports respond by default, and the small model answers short Bank Rate shocks

- **Decision.** `import_response` is on wherever it can be combined with the
  shock and the other options. `small_model` is on for a Bank Rate shock of up
  to four quarters. `import_response=False, small_model=False` gives the
  published listing alone, as before.
- **Made with the results known.** Both changes move rows of the evaluation
  page, and the values were in `results/evaluation_variants.json` and
  `docs/small_model.md` before the decision. The 12-quarter spending multiplier
  goes from 1.03 to 0.91, inside its 0.6 to 1 range. Bank Rate's effect on
  inflation goes from none to −0.30pp, inside its range. No benchmark, range or
  rule changed.
- **What gets worse.** The first-year income tax multiplier moves away from
  the OBR's 0.3, from 0.16 to 0.11. The Bank Rate effect on GDP goes from too
  small (−0.06%) to too large (−0.98%, against −0.2% to −0.35%).
- **Why imports.** GDP is solved here, so fixed imports mean that no extra
  demand goes abroad. The OBR names imports as one reason why multipliers
  differ. This reverses the choice of 21 November 2026 below, which kept the
  option off because the goods elasticity of 1 is an assumption. It still is,
  and no published source for it was found. It carries about two-thirds of the
  response: with an elasticity of 0 the multiplier would be 0.97 to 1.00.
- **Why the small model.** The large listing has no route from Bank Rate to
  prices or business investment. The OBR keeps the small model for such shocks.
  It covers up to four quarters only, the length the OBR charts.
- **Consequence for comparisons.** Options that cannot be combined with the
  import response turn it off. Compare them with a run that sets
  `import_response=False`; `df.attrs["import_response_off_reason"]` says so.

## 25 December 2026 (public borrowing)

### A run returns public borrowing, with a label

- **Decision.** `run_reform` appends the change in public sector net
  borrowing, its parts, and the central and local split. A label and a reason
  sit in the same row. The seven earlier columns do not change.
- **Why a label.** Most of these figures are the amount the user entered. No
  receipts line in the listing reads activity, so a spending rise never brings
  back tax. Some figures are wrong, because a residual line absorbed the shock.
- **When there is no figure.** If the model has no route to borrowing (Bank
  Rate, the corporation tax rate, the household costing), or the run was not
  checked, the figure is missing rather than zero.
- **Why columns.** Attributes are lost when frames are joined or saved, which
  would separate a number from its label.
- **Evidence.** Every row of the table in [Public borrowing](borrowing.md) was
  solved. There is no independent benchmark in the repo for these figures.

## 24 December 2026 (remaining spending lines)

### Debt interest, other subsidies and the ended EU payments reach borrowing

- **Evidence.** Every line in
  [#100](https://github.com/PolicyEngine/obr-macroeconomic-model/issues/100)
  was measured at +£1,000m a quarter under the default closure. For each one
  public sector net borrowing did not move, because the listing imposes
  current expenditure `PSCE` and a residual absorbs the shock.
- **Decision.** `DICGOP`, `DIPCOP`, `LATSUB` (and its parts `LASUBP` and
  `LASUBPR`), `CGSUBPR`, `EUVAT` and `GNP4` now move `PSCE` by the shock, on
  by default under the nominal-GDP pin.
- **The rule.** A line gets this only if the listing subtracts it from `PSCE`
  (l.504) and also adds it, directly or through `CGTSUB` (l.387), to one
  sector's net borrowing (l.524, l.526 or l.532). Then the listing itself says who pays and nothing is assumed. A test
  checks the rule against the listing for every line.
- **Not done, and why.**
  - `ECNET` is in `PSCE` but in no sector's net borrowing, so the listing does
    not say who pays. It is also zero in the baseline, so the shock is
    hypothetical.
  - `CGWS` and `LAWS` need an assumption about whether employers in government
    are given cash for higher pay. So does the central and local split of an
    employer NICs change (`EMPNIC`).
  - `RCGIM` and `RLAIM` are imputed depreciation. Moving `PSCE` with them
    would raise borrowing for something nobody pays.
  - `LAPR` still moves cash only: a demand effect needs an assumed real
    response.
  - `PCNB` (l.532) is still dropped: it needs data no published source gives.
  - The legs stay off by default under the investment closure.
- **Effect on published figures.** None. The baseline does not change and no
  published scenario shocks these lines.

## 24 December 2026 (OBR multipliers)

### The OBR's November 2023 multipliers replace the July 2015 set

- **Evidence.** The article "[Dynamic scoring of policy measures in OBR
  forecasts](https://articles.obr.uk/dynamic-scoring-of-policy-measures-in-obr-forecasts/)"
  (staff of the OBR, 9 November 2023) was read. Its table "OBR fiscal
  multipliers" gives the ones the OBR says it currently uses:

  | Row | Year 0 | 1 | 2 | 3 | 4 | 5 |
  |---|--:|--:|--:|--:|--:|--:|
  | Public investment | 1.00 | 0.83 | 0.43 | 0.23 | 0.07 | 0 |
  | Public services | 0.45 | 0.42 | 0.29 | 0.13 | 0.04 | 0 |
  | Welfare | 0.60 | 0.57 | 0.43 | 0.23 | 0.07 | 0 |
  | Tax | 0.33 | 0.30 | 0.23 | 0.14 | 0.05 | 0 |

- **Decision 1: the convention.** `published_conventions=True` imposes these
  values. It is still off by default. The July 2015 values (0.6 current
  spending, 1.0 capital, 0.6 welfare, 0.35 VAT, 0.3 income tax and NICs, with
  a straight-line fade over 20 quarters) stay available as
  `published_conventions="2015-07"`.
- **Decision 2: the benchmark.** `gov_consumption_multiplier_y1` in
  `results/evaluation.json` is measured against 0.45, not 0.6. We made this
  change after seeing our result, 1.018. The row failed before and fails now,
  by more. The 10% tolerance does not change. `income_tax_multiplier_y1` keeps
  its value, 0.3, but its source moves from July 2015 to the 2023 article,
  whose text gives 0.3 for income tax in the year a change is announced. The
  table's single tax row is 0.33 in year 0; the row fails on both.
- **Our choices, not the OBR's.**
  - *Rows.* Government consumption uses public services, and the investment
    levers use public investment. VAT, income tax and NICs share the one tax
    row, for reference only: no tax lever is ever overridden.
  - *Within a year.* Each value is held for four quarters. Every yearly
    average is then the published number. Interpolating would be smoother, but
    the averages would no longer be the OBR's.
  - *Year 0.* The first four shocked quarters. The article does not define
    year 0; its text calls public investment's 1.00 a "first-year multiplier".
- **What changed.** Only the opt-in convention, the benchmark, and text that
  quotes the OBR's figure. No default result changes.

  | Figure | Before | After |
  |---|--:|--:|
  | `CGG` +£1,250m with the convention: GDP at q1 / q4 / q12, £m | +750 / +637 / +337 | +562 / +562 / +362 |
  | The same, per pound, first year | 0.555 | 0.450 |
  | The same, per pound, 12 quarters | 0.435 | 0.387 |
  | Benchmark of `gov_consumption_multiplier_y1` | 0.6 | 0.45 |
  | Share of that gap closed when imports respond | about a quarter | about a fifth |
  | `df.attrs["obr_published_impact_multiplier"]`: current spending / VAT / income tax and NICs | 0.6 / 0.35 / 0.3 | 0.45 / 0.33 / 0.33 |

- **This replaces** decision 1 of 22 November 2026, below.

## 26 November 2026 (borrowing accounts)

### Local authority lines, grants abroad and public investment move the right borrowing aggregate

The four cases left open in
[#88](https://github.com/PolicyEngine/obr-macroeconomic-model/issues/88),
each read from the listing and measured at +£1,000m a quarter under the
default closure.

- **Local authority lines lowered central government borrowing.** Two causes.
  The subsidy residual (l.504) or, for procurement `LAPR`, the procurement
  residual (l.377) absorbed the shock, and both residuals are central
  government lines of `CGNB` (l.524). And the local authority identity
  (l.526) was dropped by the solver, because one term, capital grants to
  public corporations `KGLAPC`, is in no published source: `LANB` stayed on
  its data path, so `GGNB = CGNB + LANB` (l.528) moved only with `CGNB`.
  - **Decision.** `LASBHH`, `LAOTRHH`, `LANCGA` and `DILAPR` get a `PSCE`
    leg; `LAPR` gets `CGGPSPSF` and `PSCE` legs. Reform templates run l.526
    without `KGLAPC` and hold a level add-factor, so the baseline `LANB` is
    the data path to within £0.00001m and every other term passes through.
    Result: `LANB`, `GGNB`, `PSNBNSA` +1,000 and `CGNB` 0.
  - **Why the identity and not a `LANB` leg.** A leg would fix only the
    lines given one. The identity also fixes local authority receipts
    (council tax `CC` is a term) and the pay effect of employer NICs below.
    Nothing behavioural reads `LANB`, `GGNB` or `TDEF`, so no GDP figure
    moves. No committed results file records any of the three. One
    diagnostic count does change: a reform solve now drops 81 equations for
    missing inputs, not 82, so the `dropped` field of
    `results/demo_shocks.json` will read 81 when that file is next
    regenerated. It was not regenerated here. Every result records which
    way it ran in `df.attrs["la_borrowing_identity"]`.
  - **Left out.** `LAPR` moves cash only, not real consumption `CGG`, so GDP
    does not respond. Pay (`CGWS`, `LAWS`) has its own equations and keeps
    its warning.
- **Government investment did not reach public sector net borrowing.**
  `PSNBNSA = −PSCB + PSNI` (l.536) and `PSNI` is imposed (l.520 is commented
  out). The listing's residual is central government inventories `DINVCG`
  (l.33), a term of `CGNB`; it needs `KGLAPC` and `ASSETSA`, which are not
  published, so it is dropped here. That is why `CGNB` moved at all: as the
  listing is written, inventories fall by the shock and `CGNB` does not move
  either.
  - **Decision.** `CGIPS` and `LAIPS` get a `PSNI` leg under
    `nominal_consistent`, with the existing default: on under the
    nominal-GDP pin, off under the published and investment closures.
    `PSNI` stays an imposed total. Making it endogenous (l.520) is a
    modelling choice this change does not make, and `PSGI` (l.516) cannot be
    evaluated on published data anyway.
  - **Open for review.** Under the investment closure the leg is pure
    accounting: `CGIPS` +1,000 gives the same GDP with and without it
    (+1,025 / +967 / +968) and `PSNBNSA` +1,000 instead of 0. It is off by
    default there only because switching it on would change `PSNBNSA` in the
    committed `cgips_investment_closure` run (`results/demo_shocks.json`)
    from 0 to +3,000. The run now carries `investment_total_warning`.
    Turning it on is one line in `resolve_nominal_consistent`.
- **Grants abroad (`CGNCGA`) and the −1,926 / +125 / −146 subsidy path.** Not
  a model response. `CGNCGA` has a live equation, `CGNCGA = TROD` (l.403),
  and `TROD` is flat at 2,687 in the databank while the `CGNCGA` data is not
  (3,613, 1,589, 1,914, 1,562 in 2025). The measurement shocked `CGNCGA` on a
  template built for another instrument, so the shocked run lost l.403 and
  the baseline kept it: the difference was the shock plus the data-minus-
  `TROD` gap (3,613 − 2,687 + 1,000 = 1,926). Through `run_reform`, which
  removes the equation from both runs, the response is flat: subsidies
  −1,000 with `PSCE` held.
  - **Decision.** `TROD` and `CGNCGA` get a `PSCE` leg. `TROD` is the
    instrument to use: it also moves transfer debits (l.485) and the current
    balance (−1,000 / −1,015 / −1,056).
- **Employer NICs moved `CGNB` by −1,073.** `EMPNIC` raises central and
  local government pay through employers' social contributions (l.369,
  l.371; +179 and +71), and the procurement residual falls by the sum.
  `CGNB` = −1,000 receipts +179 pay −250 procurement = −1,071.
  - **Decision.** No leg. With l.526 live the local authority pay rise is in
    `LANB` (+71), so `GGNB` is −1,000 like `PSNBNSA` (before: −1,071). The
    central/local split is still the listing's, and `run_reform` records it
    in `df.attrs["procurement_offset_note"]`. Compensating public employers
    would be a policy assumption, and needs the pay response before the
    totals can be moved; not offered.

## 25 November 2026 (validity review)

### Social benefits and other current grants carry a `PSCE` leg by default

- **The finding.** The listing imposes public sector current expenditure
  `PSCE` as a total and makes central government subsidies its residual
  (`CGSUBP`, l.504). A shock to any single line of `PSCE` is therefore
  offset by subsidies. For social benefits `CGSB` +£1,000m a quarter:
  borrowing 0, subsidies −£1,000m, taxes less subsidies on products
  +£1,000m, profits −£917m in the first quarter, household income +£867m
  instead of about +£1,000m, and no warning
  ([#88](https://github.com/PolicyEngine/obr-macroeconomic-model/issues/88)).
  The 18 November decision below fixed this for `CGG` only.
- **Decision.** `CGSB` and `CGOTR` (other current grants) get a `PSCE` leg
  equal to the shock, under the existing `nominal_consistent` option and
  with the same default as `CGG`: on under the nominal-GDP pin, off under
  the published and investment closures. With the leg, `CGNB`, `PSNBNSA`
  and `TME` rise by the shock and subsidies do not move.
- **What changes.** A default `run_reform` on `CGSB` or `CGOTR`: GDP per
  £1,000m goes from +80 / +167 / +286 to +92 / +191 / +323 at q1 / q4 /
  q12, and borrowing from 0 to +1,000. Nothing else changes; no committed
  results file holds a `CGSB` or `CGOTR` run.
- **What was left out.**
  - Local authority benefits `LASBHH` and transfers `LAOTRHH`. With a
    `PSCE` leg public sector net borrowing rises by the shock but general
    government net borrowing stays at 0, so the local authority accounts
    need more than this leg. (Done on 26 November, above.)
  - Central government grants abroad `CGNCGA` (called grants to local
    authorities here until 26 November). A flat +£1,000m moved subsidies
    by −1,926 / +125 / −146, which was not explained at the time. It was
    the measurement, not the model: see the 26 November entry above.
  - The other lines of l.504. All of these now set
    `df.attrs["subsidy_residual_warning"]` and warn, except pay and local
    authority procurement (`CGWS`, `LAWS`, `LAPR`, `RCGIM`, `RLAIM`), which
    central government procurement absorbs first (l.377): those set
    `df.attrs["procurement_residual_warning"]`.
- **Open for review.** Default-on changes what a welfare shock returns for
  anyone calling `run_reform` or the hosted server with `var="CGSB"`. The
  alternative is to keep the old default and only warn; `nominal_consistent`
  already selects either.

## 22 November 2026 (Fable 5.2 review round)

Three items left open by the 21 November round. No default and no published
figure changes.

### 1. `published_conventions` stays on the July 2015 multipliers (G11)

*Replaced on 24 December 2026, above.*

- **The question.** `obr_macro/published_conventions.py` imposes 0.6 for
  current spending, from the OBR's July 2015 EFO Box 3.2. The review
  (`published_model_review.md`, G11) records that the OBR's November 2023
  dynamic-scoring article gives 0.45 for public services and 0.33 for tax,
  with capital (1.00) and welfare (0.60) the same in both.
- **Decision.** Keep the 2015 set for every impact value. The 2023 article
  stays the source for the taper wording only. No default changes.
- **Why.**
  - One table, one vintage. All five impact values (0.6, 1.0, 0.6, 0.35,
    0.3) come from Box 3.2. Swapping one of them would mix vintages.
  - Figures quoted elsewhere are on this basis: `docs/demo.md` row 1b
    (+750 / +637 / +337 for a 1,250 shock), `results/demo_shocks.json` and
    the comparison text in `run_reform`.
  - The 2023 values were not re-read this round. This repo records them in
    two places, the review doc and `tests/test_tax_scenarios.py`, and the
    second gives tax as 0.33 in year 0, 0.30 in year 1 and 0.23 in year 2.
    So for tax, 0.3 (2015) and 0.33 (2023, year 0) are close and may be the
    same judgement on a different year index. Whether the 0.45 for public
    services is a year-0 figure on the same footing as 0.6 cannot be
    settled from files in this repo.
- **What it means for a reader.** The opt-in `published_conventions=True`
  path for `CGG` is the 2015 convention. On 0.45 it would be a quarter
  smaller (0.45 / 0.6): +563 on impact for a 1,250 shock, against +750.
  That is arithmetic, not a run. The capital path would not change.
- **What would change it.** A check of the 2023 article's table against
  Box 3.2 on a like-for-like year, then a switch of the whole table to the
  2023 vintage in one change, with before and after for every figure that
  quotes it.

### 2. `RL` is the 20-year gilt yield

- **Evidence.** The OBR's variables workbook (row 462) says "Long rates: 20
  year gilt yield". The loader reads EFO table 1.9, column "Long-term
  interest rates (20-year gilts)", sourced there to Bank of England series
  IUQALNPY.
- **Decision.** The loaded series is right and is not changed. The text
  that said 10-year (`monetary_conditioning.md` and the
  `monetary_conditioning_off` note) now says 20-year.
- **Left.** `results/demo_shocks.json` still carries the old note string
  until the demo workflow next regenerates it. No number in it is affected.

### 3. The gilt-yield response is the listing's, not a bug

- **The question.** +1 point on `RL` lowers GDP by £479m in the first
  quarter and £989m in the fourth, more than Bank Rate.
- **Finding.** l.649 scales employees' pension contributions `EECPP` with
  `RL` on a £2.98tn stock, which takes £5.2bn a quarter off household
  income. The run matches l.649 to the pound. The matching income (`APIIH`)
  has no equation, so only one leg moves.
- **Decision.** No code change and no overlay. Documented in
  `monetary_conditioning.md` ("A gilt-yield shock") and pinned by
  `tests/test_gilt_yield_channel.py`.
- **Left.** The baseline level of `EECPP` steps up at the first solved
  quarter (£26,865m to £38,488m) because l.649 over-predicts the ONS
  series. Fixing that would move baseline household income; it needs its
  own before and after.

## 21 November 2026 (imports and employment)

Two points raised in review: imports do not respond to demand, and
employment is an input. Both are confirmed in `demand_overlays.md`. Each
gets an opt-in overlay; no default changes and no published figure moves.

| Question | Decision | Why |
|---|---|---|
| Make imports respond by default | No. Opt-in `import_response` (reversed on 26 December 2026, above) | The goods elasticity is an assumption. Defaults carry no behavioural assumption (section 3 below) |
| Goods-import elasticity | 1, kept and labelled, on the listing's l.211 import-content weights | The listing has no estimated goods-import equation. Its weights are the only published source in the repo. The services elasticity (1.079, l.223) was not carried over to goods |
| Oil in the goods leg (22 Nov review) | Counted once: goods imports including oil are unit-elastic to `MGTFE`; non-oil goods are that total less the listing's oil imports | The listing does not settle whether the l.211 weights cover oil (for: they sum with the services weights to totals scaled on all imports; against: the export term and the relative price beside it are non-oil). This form cannot double count under either reading. Cost if the weights are non-oil: total imports £107m–£186m a quarter lower from q2 than under the earlier form |
| Drop the goods leg, keep services (22 Nov review) | No. Kept, labelled | With oil netted off, the leg needs one number beyond the listing's weights, and it is stated. Dropping it means an elasticity of 0, also an assumption, and a less plausible one. The elasticity-0 run is in `results/demand_overlays.json` so the reader sees what rests on it |
| Services imports | The listing's l.223 in deviation form | Its missing inputs (`PMSREL`, `SPECX`) cancel against the baseline, so no data is invented |
| Link employment to GDP | Opt-in `employment_response`, through the listing's l.145 | The only labour-demand equation in the listing. The bridge to total employment is an assumption |
| Okun-type rule | Not added | No coefficient in the listing and no OBR or ONS source in the repo; nothing was downloaded |

- Measured for government consumption of 1% of GDP: GDP per pound 1.01–1.04
  by default, 0.90–0.93 with `import_response` (0.97–1.00 with the goods
  elasticity set to 0, so the assumption carries about 0.07).
- (Superseded on 27 December 2026, above.) The employment overlay gives −14,500 jobs at quarter 12 for a 1p
  basic-rate rise. For government consumption it is near zero and
  wrong-signed in places (employment falls by 0.8 to 1.9 thousand from
  quarter 2 to quarter 5, and by up to 19.7 thousand with imports on),
  because government GVA takes almost all of that shock and government
  employment has no equation. The run carries a warning that says so.
- Left open: an estimated goods-import elasticity and a government
  employment link, each needing a source outside the repo.

## 18 November 2026 (Fable 5.2 review round)

The 17 November review (#72) left three code changes open, each of which
changes a default or moves figures the PolicyEngine Macro site quotes. Each
was decided on a run. Two are adopted, in their own pull requests; one is
rejected here. Sections 1 and 2 describe those pull requests: until they
merge, main still has the behaviour in their "before" columns.

| Change | Decision | Where |
|---|---|---|
| Anchor unemployment to the EFO ("anchor `PART16`") | Adopted, as a population fix | implemented in #74, merged 18 Nov 2026 (6f21531) |
| Nominal-consistent government-consumption shock | Adopted as the default for `CGG` | implemented in #75, merged 18 Nov 2026 (0e44ec8) |
| Default `monetary_conditioning=True` | Rejected | this note, `monetary_conditioning.md` |
| Regenerate `fig_outturn` on the current ONS vintage | Not possible from this repo | this note |

### 1. Unemployment tracks the EFO: fix the population, not the participation rate (adopted, #74)

**What was proposed.** Anchor the participation rate `PART16` so the
anchored unemployment rate stops draining (3.75% against the EFO's 5.07% at
2027Q4, 1.05% against 4.17% by 2031Q1).

**What the run showed.** `PART16` was already on the EFO path in every
quarter, and so was employment. Making `PART16` exogenous changed nothing,
to the last digit. The series that was off was the 16+ population `POP16`:
beyond its last ONS observation (2026Q1, 56.6m) it was held at its trailing
four-quarter mean, 56.4m, like every other snapshot series, while the EFO's
employment kept rising. The labour-force identity
`ULFS = POP16·PART16/100 − ETLFS` (l.163) then removed the difference from
unemployment.

**The fix.** The EFO publishes unemployment, employment and the
participation rate. The listing's l.175 gives the population they imply,
`POP16 = 100·(ULFSU + ETLFS)/PART16`. Over 2019Q1–2026Q1 that equals the
ONS series to 1 part in 100,000, so it is a derivation, not a judgement.
The forecast tail of `POP16` now uses it. Published observations are
untouched.

**Why adopt it.** The flat population was an extrapolation artefact that
contradicted three published EFO series. The fix uses only published
inputs and the model's own identity.

**What it moves** (October 2026 EFO, default closure):

| Figure | Before | After |
|---|---|---|
| Anchored unemployment, 2027Q4 / 2031Q1 (EFO 5.07% / 4.17%) | 3.75% / 1.05% | 5.07% / 4.17% |
| Anchored GDP MAPE, 2025Q1–2027Q4 / to 2031Q1 | 0.44% / 0.77% | 0.24% / 0.45% |
| Anchored consumption MAPE, 2025Q1–2027Q4 | 0.72% | 0.40% |
| Anchored GDP gap at 2031Q1 | 1.24% | 0.77% |
| Free-running GDP / consumption MAPE | 4.05% / 6.92% | 4.24% / 7.23% |
| Free-running unemployment | 1.17pp | 0.62pp |
| Free-running company profits | 11.66% | 12.88% |
| Free-running lines within band | 8 of 11 | 9 of 11 |
| Held-add-factor forecast: GDP / consumption | 0.35% / 0.39% | 0.63% / 0.85% |
| Bank Rate +100bp, GDP at q8 / q12 (£m) | −474.9 / −503.1 | −472.2 / −499.6 |

The anchored fit improves and the free-running and held-add-factor fits of
GDP and consumption get slightly worse, for one reason: the consumption
equation (l.4) carries −0.0084·d(LFSUR), so a draining unemployment rate
had been lifting consumption. That lift was the artefact. Reform deltas in
the first four quarters do not move; later quarters move by under 1%.

**What it is not.** Not an unemployment forecast. Nothing in the listing
moves unemployment when a policy changes; a reform still leaves `LFSUR`
exactly at baseline.

### 2. Government-consumption shock is nominal-consistent by default (adopted, #75)

**What was proposed.** Make a `CGG` shock move nominal spending too, so
borrowing moves.

**What the run showed.** `CGG` is real government consumption. The listing
imposes the nominal totals (the "indirect T2 fix"), so a real-only shock
raises real spending with nominal spending held: the government deflator
falls 0.9 index points per £1.25bn, no borrowing aggregate moves at all,
and under the nominal-GDP pin the investment deflator absorbs the gap, so
measured business investment reads +16% to +24% of the shock with no
investment response behind it. Moving nominal consumption `CGGPS` alone
removes the investment artefact but still moves no borrowing. Moving
`CGGPS` and its public-finances counterpart `CGGPSPSF` moves procurement,
but the subsidy residual (l.504) offsets it one for one. Borrowing moves
only when public sector current expenditure `PSCE` moves as well.

**The change.** A default `CGG` shock under the nominal-GDP pin also moves
`CGGPS`, `CGGPSPSF` and `PSCE` by the cash cost, shock × baseline
`CGGPS/CGG`. `nominal_consistent=False` gives the real-only shock.

**Why adopt it.** A spending increase that costs nothing in cash is not
the experiment anyone asks for, and the real-only shock reports an
investment response that is deflator arithmetic. The consistent shock
changes the GDP answer by under 1% and makes the fiscal side add up.

**What it moves** (+£1.25bn a quarter of `CGG` for 12 quarters from 2025Q1;
before/after figures for q1 / q4 / q12 are in #75 and
`results/demo_shocks.json`): the GDP multiplier goes from 1.01–1.05 to
1.01–1.04; central government net borrowing and public sector net
borrowing go from exactly zero to the cash cost (about £1.34bn to £1.42bn
a quarter); IBUSX goes from about +£200m to +£295m a quarter to within £4m
of zero.

**What it is not.** Not a fiscal multiplier with a financing response:
receipts have no equation in the listing and do not move.

### 3. `monetary_conditioning` stays opt-in (rejected)

**What was proposed.** Default `monetary_conditioning=True`, so a Bank Rate
shock moves the mortgage rate at the OBR's l.623 pass-through (GDP −0.149%
per 100bp at the peak instead of −0.057%).

**Decision.** Rejected. The full reasoning and arithmetic are in
`monetary_conditioning.md`, "Why the default stays `False`". In short,
strongest reason first:

- A default run should not carry a behavioural assumption. The overlay
  moves a different variable, the mortgage rate, by an assumed pass-through
  coefficient (0.9); the listing treats retail rates as conditioning
  assumptions set outside the model. The other two overlays are opt-in for
  the same reason. The nominal-consistent `CGG` shock in section 2 is a
  different kind of thing: it moves the nominal side of the same
  transaction at the data deflator, with no coefficient.
- Both modes are below the Bank of England benchmark, and CPI and
  unemployment respond in neither. Switching would multiply the reported
  GDP effect by 2.6 without making it an estimate.
- The overlay makes interest paid consistent with l.623 but leaves interest
  received unmoved (it has no equation), so it books the full £4.68bn a
  quarter rise in household interest payments against no rise in income on
  about £2.25tn of deposits. An illustration in the note, using a
  sight-deposit pass-through range for the whole stock, puts the net fall
  at about £0.2bn to £2.4bn a quarter, with the default's £1.41bn inside
  it. That is not a model result; it shows only that the conditioned run
  is not obviously nearer the net household effect.

The docs keep quoting both runs side by side (`results/demo_shocks.json`,
rows `bank_rate` and `bank_rate_conditioned`). The wording that called the
default run "a lower bound" is corrected: neither run bounds the full
effect.

**What would change it.** A sourced pass-through from Bank Rate to the
effective deposit rate, or an OBR statement of how it conditions retail
rates on Bank Rate.

### 4. `fig_outturn` on the current ONS vintage (not possible from this repo)

The outturn chart, its script (`papers/obr-macro/figures/fig_outturn.py`),
its data file and its vintage pin (`validation/figures/chart_data.json`)
all live in PolicyEngine/macro, not here (checked with a code search of
the organisation and a read of a local PolicyEngine/macro working copy on
a round branch, not main). That script's docstring says it refuses to run
on anything but the November 2025 EFO study it documents and that the
site's chart takes its ONS column from the pinned vintage file. Nothing in
this repository generates or feeds the figure, and the ONS snapshot
vendored here was pulled on 11 July 2026, so it could not supply a current
vintage without a new download. The regeneration belongs with the site
work in PolicyEngine/macro.
