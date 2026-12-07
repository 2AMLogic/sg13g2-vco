"""Read a grader bound out of a bench file's top-level shell literal (issue #577).

The ratified spec bounds have exactly one checked copy per experiment: the
`OSC_ROW*` literals in sim/oscillator-core/osc_bench.sh and the `PN_ROW4_*`
literals in sim/phase-noise/pn_bench.sh, which
.github/scripts/check-grader-spec-agreement.py parses and compares against
spec/target-spec.md.  The Python graders (../oscillator-core/grade_fleet_grid.py
and ../phase-noise/grade_pn_grid.py) read those literals through this module
instead of restating the numbers, as every shell consumer sources the bench
file, so an authorised spec revision that follows spec/README.md ("update the
grader constant named by MAPPING") reaches their verdicts too.

The accepted form is the gate's own contract for a mapped constant
(check-grader-spec-agreement.py, grader_value): a column-0 `NAME="literal"`
assignment whose value is one plain number -- no shell expansion, no trailing
text besides a comment, and one value if it is assigned more than once.
Anything else raises BenchLiteralError, so a grader that cannot read a bound
stops with a diagnostic instead of grading against a number nobody checked.

The consumers run under `python3 -I` (isolated mode), so they load this module
by path with importlib.util, the way sim/bn-substrate-tank/analyze.py loads
record_inventory.py.
"""
import os
import re
from decimal import Decimal
from fractions import Fraction

NUM = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
_NUMBER = re.compile(r"^%s$" % NUM)


class BenchLiteralError(Exception):
    """The bench file does not state the constant as one plain top-level literal."""


def bench_literal(path, name):
    """-> str: the literal `name` is assigned at column 0 of the bench file at `path`."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise BenchLiteralError("cannot read %s: %s" % (path, exc)) from None
    found = []
    for m in re.finditer(r"^%s=(.*)$" % re.escape(name), text, re.M):
        rest = m.group(1)
        if rest[:1] in ('"', "'"):
            end = rest.find(rest[0], 1)
            if end < 0:
                raise BenchLiteralError("%s: %s has an unterminated quote" % (path, name))
            value, tail = rest[1:end], rest[end + 1:]
        else:
            vm = re.match(r"[^\s#]*", rest)
            value, tail = vm.group(0), rest[vm.end():]
        if tail.strip() and not tail.strip().startswith("#"):
            raise BenchLiteralError("%s: %s has trailing text after the value; use a plain "
                                    "literal assignment" % (path, name))
        if re.search(r"[$`]", value):
            raise BenchLiteralError("%s: %s='%s' is not a plain literal (expansion)" % (path, name, value))
        found.append(value)
    if not found:
        raise BenchLiteralError("%s: no top-level assignment of %s found" % (path, name))
    if len(set(found)) > 1:
        raise BenchLiteralError("%s: %s is assigned more than once at top level with different "
                                "values %s" % (path, name, sorted(set(found))))
    return found[0]


def bench_float(path, name, scale=1):
    """-> float: the number `name` is assigned in the bench file at `path`, times `scale`.

    `scale` converts the bench's unit to the caller's and must be an exact
    ratio: an int or a fractions.Fraction, e.g. Fraction(1, 10**9) for Hz to
    GHz or 1000 for W to mW.  It is applied in exact arithmetic before the one
    conversion to float, so the result is the double nearest the decimal the
    bench states -- the double a literal of that value in the caller would
    hold.  A float `scale` is refused: its product can land one ulp off.
    """
    if isinstance(scale, float):
        raise TypeError("bench_float: scale must be an exact ratio (int or Fraction), not float")
    raw = bench_literal(path, name)
    if not _NUMBER.match(raw):
        raise BenchLiteralError("%s: %s='%s' is not a plain number" % (path, name, raw))
    return float(Fraction(Decimal(raw)) * scale)
