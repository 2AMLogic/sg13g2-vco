"""The one reader of grid-axes.json, the phase-noise grid's declaration (issue #616).

The row-10/11 corner set -- the axes MOS, MIM, HBT and temperature in C -- is declared ONCE
in grid-axes.json, beside this file: klt-sim/gen_isf_request.py builds the grid from it and
grade_pn_grid.py takes the corners a table must contain from it (issue #584), so a revision
of the grid moves generation and grading together. Each script still enumerates its own
inputs from the four axes; what they share is the reading of the file and the refusal of a
malformed one, which before this issue each carried as its own copy -- so every change to
the permitted corner names, the integer temperatures, repeated values or the diagnostics had
to be made twice for the two to keep agreeing on what a complete grid is.

Both scripts load this module by path with importlib.util, the way the grader loads
sim/tools/bench_literal.py: they run under `python3 -I` (isolated mode) and from any working
directory. Each passes the `suffix` that closes its diagnostics -- "no deck written" and
"nothing graded" -- so a refused declaration is one line naming the file or the axis at
fault and what was not done, raised as SystemExit before the script writes anything.

The accepted form is four non-empty axes: `mos`, `cap` and `hbt` hold bare corner names --
no '_', '/' or whitespace -- and `temp_c` holds integers; no axis repeats a value.
"""
import json
import re


def _bare_name(x):
    return isinstance(x, str) and x != "" and not re.search(r"[\s_/]", x)


def read(path, *, suffix):
    """-> list[list]: the grid's four ordered axes -- (MOS, MIM, HBT, temperature in C) -- out of
    the grid-axes.json at `path`. A file that is missing, not JSON or not four such axes is a
    SystemExit naming the file or the axis and ending in `suffix`."""
    def refuse(why):
        raise SystemExit(f"error: {path}: {why}; {suffix}")

    try:
        doc = json.loads(path.read_text())
    except OSError as e:
        raise SystemExit(f"error: cannot read {path}: {e.strerror}; {suffix}")
    except ValueError as e:
        refuse(f"is not JSON ({e})")
    if not isinstance(doc, dict):
        refuse("is not a JSON object of four axes")
    axes = []
    for name, ok, kind in (("mos", _bare_name, "a bare corner name"),
                           ("cap", _bare_name, "a bare corner name"),
                           ("hbt", _bare_name, "a bare corner name"),
                           ("temp_c", lambda x: type(x) is int, "an integer temperature")):
        v = doc.get(name)
        if not isinstance(v, list) or not v:
            refuse(f"axis {name} is missing or empty")
        if not all(map(ok, v)):
            refuse(f"axis {name} holds a value that is not {kind}: {[x for x in v if not ok(x)][0]!r}")
        if len(set(v)) != len(v):
            refuse(f"axis {name} repeats a value")
        axes.append(v)
    return axes
