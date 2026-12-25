"""Every equation of the OBR's listing, evaluated twice.

``obr_macro.transpiler`` turns the listing into Python by rewriting text with
regular expressions. A mistake there (a lag dropped inside ``dlog``, a quarter
misread, a comment kept) would give a wrong number and no error. This file has
its own reader, a small recursive-descent parser and an evaluator that walks
the parsed tree. It imports nothing from the transpiler to do that, so the two
agree only if both read the equation the same way.

For each equation, on made-up data and at several dates, it checks that

1. the right-hand side has the same value in both, and
2. the solver's new value for the left-hand variable, put back into the
   left-hand side as the OBR wrote it, gives that right-hand side.

What it does not check: the equations the solver replaces or drops after
parsing, the data, or whether an equation is good economics. One reading is
shared on purpose: in ``@dateval("2008:07")`` a number above 4 is a month.
EViews' manual is not in the repo, so that rests on the listing's own use.
Two forms that programs read differently, ``a^b^c`` and ``-a^b``, do not occur
in the listing; the parser refuses them, so a new listing cannot bring one in
unseen.

The method follows an audit of 24 December 2026, which compared 296 equations
on the model's data. Made-up data reaches the ones whose inputs are missing.
"""

import math
import re
from importlib import resources

import numpy as np
import pandas as pd
import pytest

LISTING = "_data/obr_model_code_october_2025.txt"
INDEX = pd.period_range("1968Q1", "2031Q4", freq="Q")
DATES = ("2003Q2", "2019Q3", "2026Q4")
RTOL = 1e-9
# Two sizes of made-up data. Large values overflow exp() of an interest rate;
# small ones make some logs of differences undefined.
RANGES = ((50.0, 150.0), (0.5, 2.0))

TOKEN = re.compile(
    r"""\s*(?:(?P<number>\d+\.\d*|\.\d+|\d+)(?![\w.])
          |(?P<date>\d{4}[Qq]\d)
          |(?P<string>"[^"]*")
          |(?P<name>@?[A-Za-z_]\w*)
          |(?P<op><=|>=|<>|[-+*/^(),=<>]))""",
    re.VERBOSE,
)


# --- The second reader ------------------------------------------------------


def read_listing(text):
    """``[(line number, equation text)]``, comments removed."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        code = line.split("'", 1)[0].strip()
        if code and not code.upper().startswith("@ADD"):
            out.append((number, code))
    return out


def tokenise(text):
    tokens, position = [], 0
    text = text.rstrip()
    while position < len(text):
        match = TOKEN.match(text, position)
        if match is None:
            raise SyntaxError(f"cannot read {text[position : position + 30]!r}")
        tokens.append((match.lastgroup, match[match.lastgroup]))
        position = match.end()
    return tokens


class Parser:
    """Nodes are tuples: ("num", x), ("var", name, lag), ("neg", a),
    ("bin", op, a, b), ("call", name, a), ("recode", op, period, a, b),
    ("trend", period), ("elem", name, period)."""

    def __init__(self, tokens):
        self.tokens, self.i = tokens, 0

    def peek(self, ahead=0):
        i = self.i + ahead
        return self.tokens[i] if i < len(self.tokens) else (None, None)

    def take(self, value=None):
        kind, text = self.peek()
        if kind is None or (value is not None and text != value):
            raise SyntaxError(f"expected {value!r}, found {text!r}")
        self.i += 1
        return text

    def equation(self):
        if self.peek()[1] == "@IDENTITY":  # EViews' marker, not part of the sum
            self.take()
        left = self.sum()
        self.take("=")
        right = self.sum()
        if self.i != len(self.tokens):
            raise SyntaxError(f"left over: {self.tokens[self.i :]}")
        return left, right

    def sum(self):
        node = self.product()
        while self.peek()[1] in ("+", "-"):
            node = ("bin", self.take(), node, self.product())
        return node

    def product(self):
        node = self.signed()
        while self.peek()[1] in ("*", "/"):
            node = ("bin", self.take(), node, self.signed())
        return node

    def signed(self):
        if self.peek()[1] in ("+", "-"):
            sign = self.take()
            node = self.signed()
            if node[:2] == ("bin", "^"):
                # Programs differ on whether -a^b is -(a^b). The listing has none.
                raise SyntaxError("a sign in front of a power")
            return ("neg", node) if sign == "-" else node
        return self.power()

    def power(self):
        node = self.atom()
        if self.peek()[1] == "^":
            self.take()
            node = ("bin", "^", node, self.exponent())
            if self.peek()[1] == "^":
                # EViews and Python group a^b^c differently. The listing has none.
                raise SyntaxError("chained powers")
        return node

    def exponent(self):
        if self.peek()[1] == "-":
            self.take()
            return ("neg", self.atom())
        return self.atom()

    def atom(self):
        kind, text = self.peek()
        if kind == "number":
            return ("num", float(self.take()))
        if text == "(":
            self.take()
            node = self.sum()
            self.take(")")
            return node
        if kind != "name":
            raise SyntaxError(f"unexpected {text!r}")
        self.take()
        lower = text.lower()
        if lower == "@recode":
            return self.recode()
        if lower == "@trend":
            self.take("(")
            period = quarter(self.take())
            self.take(")")
            return ("trend", period)
        if lower == "@elem":
            self.take("(")
            name = self.take()
            self.take(",")
            period = quarter(self.take())
            self.take(")")
            return ("elem", name, period)
        if text.startswith("@"):
            raise SyntaxError(f"unknown function {text}")
        if self.peek()[1] != "(":
            return ("var", text, 0)
        if lower in ("log", "exp", "d", "dlog"):
            self.take("(")
            node = self.sum()
            self.take(")")
            return ("call", lower, node)
        self.take("(")
        sign = -1 if self.peek()[1] == "-" else 1
        if self.peek()[1] in ("-", "+"):
            self.take()
        shift = sign * int(self.take())
        self.take(")")
        return ("var", text, shift)

    def recode(self):
        self.take("(")
        assert self.take().lower() == "@date"
        op = self.take()
        assert self.take().lower() == "@dateval"
        self.take("(")
        period = quarter(self.take())
        self.take(")")
        self.take(",")
        yes = self.sum()
        self.take(",")
        no = self.sum()
        self.take(")")
        return ("recode", op, period, yes, no)


def quarter(text):
    year, part = re.fullmatch(r'"?(\d{4})[Qq:](\d{1,2})"?', text).groups()
    part = int(part)
    return pd.Period(
        year=int(year), quarter=part if part < 5 else -(-part // 3), freq="Q"
    )


# --- The second evaluator ---------------------------------------------------


def value(node, t, data, override=None):
    """Value of a node at position ``t``. ``override``: ``{(name, t): x}``."""

    def at(child, when=t):
        return value(child, when, data, override)

    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        key = (node[1], t + node[2])
        if override and key in override:
            return override[key]
        return data[node[1]][key[1]]
    if kind == "neg":
        return -at(node[1])
    if kind == "bin":
        a, b = at(node[2]), at(node[3])
        with np.errstate(all="ignore"):
            if node[1] == "+":
                return a + b
            if node[1] == "-":
                return a - b
            if node[1] == "*":
                return a * b
            if node[1] == "/":
                return np.float64(a) / b
            return np.float64(a) ** b
    if kind == "call":
        with np.errstate(all="ignore"):
            if node[1] == "log":
                return np.log(at(node[2]))
            if node[1] == "exp":
                return np.exp(at(node[2]))
            # The whole expression is taken one quarter back, lags included.
            now, before = at(node[2]), at(node[2], t - 1)
            if node[1] == "d":
                return now - before
            return np.log(now) - np.log(before)
    if kind == "recode":
        here = INDEX[t]
        hit = {
            "=": here == node[2],
            ">=": here >= node[2],
            "<=": here <= node[2],
            ">": here > node[2],
            "<": here < node[2],
        }[node[1]]
        return at(node[3] if hit else node[4])
    if kind == "trend":
        return float(t - INDEX.get_loc(node[1]))
    return data[node[1]][INDEX.get_loc(node[2])]


def walk(node):
    yield node
    for child in node[1:]:
        if isinstance(child, tuple):
            yield from walk(child)


# --- Both readings, side by side --------------------------------------------


@pytest.fixture(scope="module")
def reference():
    text = resources.files("obr_macro").joinpath(LISTING).read_text()
    return [
        (n, code, *Parser(tokenise(code)).equation()) for n, code in read_listing(text)
    ]


@pytest.fixture(scope="module")
def package():
    """The package's equations, on a bare solver that holds only data."""
    from obr_macro import DATA_DIR, parse_model_file
    from obr_macro.full_solver import FullOBRSolver

    solver = FullOBRSolver.__new__(FullOBRSolver)
    solver._code_cache = {}
    solver.index = INDEX
    solver.equations = parse_model_file(str(DATA_DIR / LISTING.split("/")[1]))
    return solver


def _data(reference, bounds):
    names = {
        node[1]
        for _, _, left, right in reference
        for node in (*walk(left), *walk(right))
        if node[0] in ("var", "elem")
    }
    rng = np.random.default_rng(0)
    return {name: rng.uniform(*bounds, len(INDEX)) for name in sorted(names)}


def _positions(left, right):
    dates = {pd.Period(d, freq="Q") for d in DATES}
    for node in (*walk(left), *walk(right)):
        if node[0] == "recode":  # both sides of the date it switches on
            dates |= {node[2] - 1, node[2], node[2] + 1}
    return sorted(INDEX.get_loc(d) for d in dates)


def _compare(reference, solver, bounds):
    """``(checked line numbers, mismatches)`` for one draw of the data."""
    data = _data(reference, bounds)
    solver.data = pd.DataFrame(data, index=INDEX)
    solver.base_values = {
        f"{node[1]}_{node[2]}": data[node[1]][INDEX.get_loc(node[2])]
        for _, _, left, right in reference
        for node in (*walk(left), *walk(right))
        if node[0] == "elem"
    }
    contexts, checked, wrong = {}, set(), []
    for (number, code, left, right), eq in zip(
        reference, solver.equations, strict=True
    ):
        for t in _positions(left, right):
            if t not in contexts:
                contexts[t] = solver._build_context(t)
            want = float(value(right, t, data))
            got = float(solver._evaluate(eq.python_expr, contexts[t]))
            if math.isnan(want) and math.isnan(got):
                continue
            if not np.isclose(got, want, rtol=RTOL, atol=0, equal_nan=True):
                wrong.append(f"l.{number} at {INDEX[t]}: {got} != {want}: {code}")
                continue
            name, kind, lag = solver._parse_lhs(eq.lhs)
            new = solver._lhs_new_value(name, kind, lag, got, t)
            if not np.isfinite(want) or not np.isfinite(new):
                continue  # exp() of a large made-up number
            if new == 0 and kind in ("dlog", "log"):
                continue  # exp() underflowed, so its log is lost
            back = float(value(left, t, data, {(name, t): new}))
            # d(X) and dlog(X) subtract two close numbers: allow for rounding.
            if not np.isclose(back, want, rtol=1e-7, atol=1e-9):
                wrong.append(f"l.{number} left side at {INDEX[t]}: {back} != {want}")
                continue
            checked.add(number)
    return checked, wrong


def test_both_readers_find_the_same_equations(reference, package):
    assert len(reference) == len(package.equations) > 300
    squash = re.compile(r"\s+")
    for (number, code, _, _), eq in zip(reference, package.equations, strict=True):
        assert squash.sub("", eq.original) == squash.sub("", code), f"l.{number}"


def test_every_equation_has_the_same_value_in_both(reference, package):
    checked, wrong = set(), []
    for bounds in RANGES:
        done, bad = _compare(reference, package, bounds)
        checked |= done
        wrong += bad
    assert not wrong, "\n".join(wrong[:20])
    unchecked = [code for number, code, *_ in reference if number not in checked]
    assert not unchecked, unchecked


@pytest.mark.parametrize(
    "find, replace",
    [
        ("_lag('CONS', 1)", "_lag('CONS', 2)"),  # a lag misread
        ("v['GDPM']", "_lag('GDPM', 1)"),  # a lag invented
        ("'2005Q1', '>='", "'2005Q1', '>'"),  # a dummy that starts a quarter late
        (" - ", " + "),  # a sign
    ],
)
def test_the_check_would_catch_a_misreading(reference, package, find, replace):
    from dataclasses import replace as copy

    original = package.equations
    i = next(i for i, eq in enumerate(original) if find in eq.python_expr)
    broken = copy(
        original[i], python_expr=original[i].python_expr.replace(find, replace, 1)
    )
    package.equations = [*original[:i], broken, *original[i + 1 :]]
    try:
        wrong = [w for b in RANGES for w in _compare(reference, package, b)[1]]
    finally:
        package.equations = original
    assert wrong and all(w.startswith(f"l.{reference[i][0]} ") for w in wrong)


@pytest.mark.parametrize("text", ["X = A^B^C", "X = -A^B", "X = 2 * -A(-1)^B"])
def test_the_parser_refuses_powers_that_programs_read_differently(text):
    with pytest.raises(SyntaxError):
        Parser(tokenise(text)).equation()
