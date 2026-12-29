"""Do UK households react more to income than the listing says?

Two pieces of evidence for docs/income_losses.md, written to
``results/income_losses.json``:

* ``reestimate``: the listing's consumption equation (l.4) estimated again on
  ONS data (``results/consumption_income_ons.csv``);
* ``runs``: an income tax rise with and without ``income_loss_response``.

    python scripts/income_losses.py            # estimate and solve (about 30 seconds)
    python scripts/income_losses.py --render   # rewrite the page's tables only
    python scripts/income_losses.py --check    # no solve: exit 1 if stale
    python scripts/income_losses.py --fetch    # download the ONS series again
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RESULT = ROOT / "results" / "income_losses.json"
SERIES = ROOT / "results" / "consumption_income_ons.csv"
PAGE = ROOT / "docs" / "income_losses.md"
# ONS codes, from the OBR's variable list.
CODES = ("ABJR", "HAYO", "ABJQ", "HAYE", "NRJR", "MGSX", "NZEA")
LISTING = 0.1029795
SAMPLES = (
    ("1987Q2", "2019Q4", "All years before Covid"),
    ("1997Q1", "2019Q4", "From 1997"),
    ("1987Q2", "2007Q4", "Before the financial crisis"),
    ("2008Q1", "2019Q4", "After the financial crisis"),
    ("1987Q2", "2026Q3", "All years, leaving out 2020 and 2021"),
)
RISE = 1725.0  # £m a quarter, the evaluation row's income tax shock
RUNS = {
    "rise_default": (RISE, {}),
    "rise_with": (RISE, {"income_loss_response": True}),
    "rise_with_policy": (
        RISE,
        {"income_loss_response": True, "policy_response": True},
    ),
    "cut_default": (-RISE, {}),
    "cut_with": (-RISE, {"income_loss_response": True}),
}
OBR_TAX = (0.33, 0.30, 0.23)


def fetch() -> None:
    from obr_macro.ons_fetch import fetch_series

    frame = pd.concat({c: fetch_series(c)[0] for c in CODES}, axis=1)
    frame.index = [str(i).replace(" ", "") for i in frame.index]
    frame.loc["1986Q1":].to_csv(SERIES, index_label="quarter")


def ols(y, x, lags=4):
    """Least squares with Newey-West standard errors."""
    x = np.column_stack([np.ones(len(y)), x])
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    score = x * (y - x @ beta)[:, None]
    middle = score.T @ score
    for k in range(1, lags + 1):
        g = score[k:].T @ score[:-k]
        middle += (1 - k / (lags + 1)) * (g + g.T)
    bread = np.linalg.inv(x.T @ x)
    return beta, np.sqrt(np.diag(bread @ middle @ bread))


def reestimate() -> list[dict]:
    """The coefficient on this quarter's real income growth, by sample.

    Same form as l.4 except that housing wealth and the real interest rate are
    left out: ONS publishes no code for the first, and the second is tiny.
    """
    d = pd.read_csv(SERIES, index_col=0)
    d.index = pd.PeriodIndex(d.index, freq="Q")
    volume = d.ABJR + d.HAYO
    price = (d.ABJQ + d.HAYE) / volume
    c, y, w = np.log(volume), np.log(d.NRJR), np.log(d.NZEA / price)
    x = pd.DataFrame(
        {
            "dc": c.diff(),
            "dy": y.diff(),
            "du": d.MGSX.diff(),
            "dw": w.diff(),
            "c1": c.shift(),
            "y1": y.shift(),
            "w1": w.shift(),
        }
    )
    rows = []
    for first, last, label in SAMPLES:
        z = x.loc[first:last].dropna()
        z = z[(z.index < "2020Q1") | (z.index > "2021Q4")]
        beta, se = ols(z.dc.to_numpy(), z[list(x.columns[1:])].to_numpy())
        rows.append(
            {
                "from": first,
                "to": last,
                "label": label,
                "quarters": len(z),
                "coefficient": round(float(beta[1]), 3),
                "standard_error": round(float(se[1]), 3),
            }
        )
    return rows


def solve(key: str) -> dict:
    from obr_macro import run_reform
    from obr_macro.reform_analysis import _build_reform_template

    shock, options = RUNS[key]
    out = run_reform(key, "TYEM", shock, periods=12, **options)
    # Current prices, the evaluation row's basis: GDPMPS = PGDP * GDPM / 100.
    model = _build_reform_template("TYEM", "2025Q1", "2027Q4", False, True)
    first = model.period_idx("2025Q1")
    deflator = model.data["PGDP"].iloc[first : first + 12].to_numpy(dtype=float)
    cash = out["delta_gdp_m"].to_numpy() * deflator / 100
    record = {
        "gdp_per_pound": [
            round(float(-cash[i : i + 4].sum() / (4 * shock)), 4) for i in (0, 4, 8)
        ],
        "delta_cons_m": [round(float(v), 2) for v in out["delta_cons_m"]],
    }
    if options.get("policy_response"):
        ratio = (out["policy_response_gdp_pct"] / out["pct_gdp"]).to_numpy()
        after = cash * ratio
        record["gdp_per_pound_after_policy"] = [
            round(float(-after[i : i + 4].sum() / (4 * shock)), 4) for i in (0, 4, 8)
        ]
    return record


def tables(payload: dict) -> dict[str, str]:
    lines = ["| Years | Quarters | Coefficient | Standard error |", "|---|--:|--:|--:|"]
    lines.append(f"| **The OBR's listing (l.4)** | | **{LISTING:.2f}** | |")
    for r in payload["reestimate"]:
        lines.append(
            f"| {r['label']} ({r['from']} to {r['to']}) | {r['quarters']} "
            f"| {r['coefficient']:.2f} | {r['standard_error']:.2f} |"
        )
    runs = payload["runs"]
    rows = (
        ("Tax rise, default", runs["rise_default"]["gdp_per_pound"]),
        ("**Tax rise, with the option**", runs["rise_with"]["gdp_per_pound"]),
        (
            "Tax rise, with the option and `policy_response`",
            runs["rise_with_policy"]["gdp_per_pound_after_policy"],
        ),
        ("Tax cut, default", runs["cut_default"]["gdp_per_pound"]),
        ("Tax cut, with the option", runs["cut_with"]["gdp_per_pound"]),
        ("OBR, November 2023, all taxes", OBR_TAX),
    )
    effect = ["| Run | Year 0 | 1 | 2 |", "|---|--:|--:|--:|"]
    effect += [
        f"| {n} | " + " | ".join(f"{v:.2f}" for v in vs) + " |" for n, vs in rows
    ]
    return {"reestimate": "\n".join(lines), "runs": "\n".join(effect)}


def _block(name: str) -> tuple[str, str]:
    return f"<!-- table:{name} -->\n", f"<!-- /table:{name} -->"


def render(page: str, payload: dict) -> str:
    for name, table in tables(payload).items():
        start, end = _block(name)
        head, rest = page.split(start)
        page = head + start + table + "\n" + end + rest.split(end, 1)[1]
    return page


def problems(payload: dict, page: str) -> list[str]:
    found = []
    # Least squares differs in the last digit between machines.
    pairs = zip(payload["reestimate"], reestimate(), strict=True)
    if any(
        old[k] != new[k]
        for old, new in pairs
        for k in ("from", "to", "label", "quarters")
    ) or any(
        abs(old[k] - new[k]) > 0.0011
        for old, new in zip(payload["reestimate"], reestimate(), strict=True)
        for k in ("coefficient", "standard_error")
    ):
        found.append("the re-estimate does not follow from the ONS series")
    if render(page, payload) != page:
        found.append("docs/income_losses.md does not follow from the results")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("--render", "--check", "--fetch"):
        parser.add_argument(flag, action="store_true")
    args = parser.parse_args()
    if args.check:
        found = problems(json.loads(RESULT.read_text()), PAGE.read_text())
        print("\n".join(found) or "income_losses: up to date")
        return bool(found)
    if args.fetch:
        fetch()
    if not args.render:
        with ProcessPoolExecutor(3) as pool:
            runs = dict(zip(RUNS, pool.map(solve, RUNS), strict=True))
        payload = {"reestimate": reestimate(), "runs": runs}
        RESULT.write_text(json.dumps(payload, indent=1) + "\n")
    payload = json.loads(RESULT.read_text())
    PAGE.write_text(render(PAGE.read_text(), payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
