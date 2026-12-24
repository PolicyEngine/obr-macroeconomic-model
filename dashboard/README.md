# OBR Macroeconomic Model — dashboard

A Next.js 14 (App Router) + React + Tailwind dashboard for the OBR model emulator,
built on PolicyEngine's design system. Five tabs: **About**, **How it works**,
**Explore scenarios** (interactive recharts), **Variables** (searchable glossary),
**Equations** (published EViews + transpiled Python).

## Run locally

```bash
cd dashboard
npm install
npm run dev      # http://localhost:3000
```

`npm run build && npm run start` runs the production build. Deploys on Vercel
(`vercel.json`, framework `nextjs`).

## Data

The tabs read three JSON files from `public/data/`, regenerated from the repo root:

```bash
uv run python dashboard/gen_model_data.py      # -> public/data/model_data.json    (variables + equations; about a second)
uv run python dashboard/gen_explorer_data.py   # -> public/data/explorer_data.json (15 solves; about four minutes)
uv run python -m dashboard.gen_reform_grid     # -> public/data/reform_grid.json   (10 solves; about half a minute)
```

Timings are from a laptop on 26 Nov 2026. The `demo.yml` workflow's
`dashboard-data` job runs the same three commands on GitHub Actions and uploads
the files as an artefact.

`gen_model_data.py` parses the OBR variable list and transpiles each equation.
It also writes the identical packaged copy `obr_macro/seeds/model_glossary.json`.
`gen_explorer_data.py` solves the five reform scenarios (a control, the shock
and a mirror shock each). `gen_reform_grid.py` solves the two ends of each
slider against a held-add-factor baseline. The chat agent in `chat/` reads
`model_data.json` and `explorer_data.json`; it has no data of its own.

**Vintage.** All three files are on the October 2026 EFO. The glossary and the
grid were regenerated on 26 Nov 2026, the explorer on 24 Dec 2026.

**Same baseline as `run_reform`.** The explorer builds each scenario from the
template `run_reform` uses, so a shock is scored around the baseline anchored to
the EFO. Until 24 Dec 2026 it scored shocks around the free-running model, and
its figures differed a little from `results/demo_shocks.json` (issue #92):

| Real GDP change, £m (q1 / q4) | Explorer before | Explorer now | `results/demo_shocks.json` |
|---|--:|--:|--:|
| `CGG` +1,250 a quarter, real only | +1,267.9 / +1,285.8 | +1,266.8 / +1,283.3 | +1,266.8 / +1,283.3 (`cgg_real_only`) |
| Bank Rate +1pp | −133.2 / −401.3 | −128.4 / −406.3 | −128.4 / −406.3 (`bank_rate`) |

Two differences are by design. The explorer's spending shock carries no nominal
legs (the demo's default `cgg` row does), so its business investment change
(+£0.29bn in the first quarter) is a price artefact: with the legs it is about
−£2m ([docs/nominal_gdp_pin.md](../docs/nominal_gdp_pin.md)). Business
investment is a residual under this closure, so the smaller changes in the export
scenarios (about ±£0.02bn in the first quarter) are a price artefact too. The
file's note says so, on the page and in the chat agent's answers. And it holds the Bank Rate rise for 12
quarters where the demo holds it for 4. `results/` is the source of record for
figures quoted in the docs. The reform grid is a different experiment: it uses
the held-add-factor baseline over 2026Q1 to 2027Q4.

**Staleness checks** (`tests/test_dashboard_fresh.py`). On every test run:
`model_data.json` and its packaged copy are rebuilt and compared byte for
byte, and the explorer and the grid must record the fingerprint of the input
data now in `obr_macro/_data` and `obr_macro/seeds` (`meta.inputs_sha256`),
along with the generators' current scenario lists, labels and notes. The
explorer's spending and Bank Rate scenarios must also equal the committed
`results/` files. Nightly
(`--runslow`): every scenario and the whole grid are solved again and compared
with the committed numbers. If a check fails, run the three commands above and
commit the result.

## Structure

- `app/page.jsx` — tab routing, data fetch, layout
- `app/globals.css` — PolicyEngine design tokens + component classes
- `src/components/*Tab.jsx` — one component per tab
- `src/lib/` — `formatters`, `colors`, `chartUtils` (shared with the PolicyEngine template)
