#!/usr/bin/env python3
"""Read the graded grid's grid-plan.csv BY HEADER for the shell drivers (issue #572).

  read_plan.py PLAN.csv [--number NAME]... NAME [NAME ...]

Prints one line per plan row: the named columns, space-separated, in the order asked for,
in plan order. Blank rows are skipped. `--number NAME` additionally requires every cell of
column NAME to be a finite non-negative ASCII decimal number (so no blank, NaN, inf, negative or
non-ASCII-digit cell).

run_pn_sweep.sh (the cost of --submit and the identity of each request) and
reduce_pn_grid.sh (each corner's carrier, spacing and unit count) both go through this one
reader, so no script knows a column's position: the plan's layout belongs to
gen_isf_request.py alone.

Exit 1 with a one-line reason on stderr when a named column is absent, a row is shorter
than the header, a requested cell is empty or holds whitespace (it would shift the fields
of its line), or a --number column holds something that is not such a number. A cost the
reader refuses must never reach a shell as a 0.
"""
import csv
import math
import re
import sys

# re.ASCII: \d is otherwise any Unicode decimal digit (Arabic-Indic '١٢٣' passes float()), and
# a downstream awk prices such a cell at 0.
NUMBER = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?\Z", re.ASCII)


def die(msg):
    sys.stderr.write("error: " + msg + "\n")
    raise SystemExit(1)


def is_number(cell):
    return bool(NUMBER.match(cell)) and math.isfinite(float(cell))


def main():
    args = sys.argv[1:]
    if len(args) < 2 or args[0].startswith("-"):
        sys.exit(__doc__)
    path, rest, numbers, i = args[0], [], [], 1
    while i < len(args):
        if args[i] == "--number":
            if i + 1 >= len(args):
                sys.exit(__doc__)
            numbers.append(args[i + 1])
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if not rest:
        sys.exit(__doc__)
    try:
        with open(path, newline="") as fh:
            rows = list(csv.reader(fh))
    except OSError as e:
        die(f"cannot read {path} ({e.strerror})")
    except csv.Error as e:
        die(f"{path} is not readable CSV ({e})")
    if not rows:
        die(f"{path} is empty (no header row)")
    header = rows[0]
    at = {}
    for i, name in enumerate(header):
        at.setdefault(name, i)
    for name in rest + numbers:
        if name not in at:
            die(f"{path} has no '{name}' column (its columns: {','.join(header)})")
    out = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < len(header):
            die(f"{path} row {n} has {len(row)} field(s), the header has {len(header)}")
        for name in numbers:
            if not is_number(row[at[name]]):
                die(f"{path} row {n}: '{name}' is '{row[at[name]]}', not a non-negative number")
        cells = [row[at[name]] for name in rest]
        for name, cell in zip(rest, cells):
            if not cell.strip() or any(c.isspace() for c in cell):
                die(f"{path} row {n}: '{name}' is '{cell}', which is empty or holds whitespace")
        out.append(" ".join(cells))
    if out:
        sys.stdout.write("\n".join(out) + "\n")


main()
