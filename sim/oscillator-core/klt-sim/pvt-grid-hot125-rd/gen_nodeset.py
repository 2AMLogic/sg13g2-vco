#!/usr/bin/env python3
"""Print the ngspice-46 operating point this issue's fleet requests use as `options.nodeset` (JSON object).

Source (committed evidence, read-only): the retained LOCAL ngspice-46 pass of the plain body at
tt_nominal / Vctrl 0 V / 27 C, 20 ns tran -- oscillator-core/yield/evidence-s0-ngspice47-regression/
local-repro/plain-body-ngspice46-pass.log, the one full ngspice-46 "Initial Transient Solution" the repo
holds. Branch currents (`...#branch`) are dropped: they are not nodes, and `options.nodeset` accepts bare
node identifiers only.

Usage: gen_nodeset.py            -> {"vdd": 3.3, "xl1.n02": 3.305, ...} on stdout
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.normpath(os.path.join(
    HERE, "..", "..", "yield", "evidence-s0-ngspice47-regression", "local-repro",
    "plain-body-ngspice46-pass.log"))

rows, state = [], 0
with open(LOG) as f:
    for line in f:
        s = line.rstrip("\n")
        if state == 0:
            if s.startswith("Initial Transient Solution"):
                state = 1
            continue
        if state == 1:                      # header: dashes, "Node  Voltage", dashes
            if s.startswith("Node "):
                state = 2
            continue
        if state == 2:
            if set(s) <= {"-", " "}:
                continue
            state = 3
        if not s.strip():
            break                           # blank line closes the table
        m = re.match(r"^(\S+)\s+([-+0-9.eE]+)$", s)
        if not m:
            sys.exit("gen_nodeset.py: unparsed line in %s: %r" % (LOG, s))
        rows.append((m.group(1), float(m.group(2))))

if not rows:
    sys.exit("gen_nodeset.py: no 'Initial Transient Solution' table found in %s" % LOG)
nodes = {n: v for n, v in rows if "#branch" not in n}
if len(nodes) != len(rows) - sum(1 for n, _ in rows if "#branch" in n):
    sys.exit("gen_nodeset.py: duplicate node names in %s" % LOG)
bad = [n for n in nodes if not re.match(r"^[A-Za-z_][A-Za-z0-9_.:]*$", n)]
if bad:
    sys.exit("gen_nodeset.py: node names options.nodeset would refuse: %s" % bad)

import json
if len(sys.argv) > 1 and sys.argv[1] == "--summary":
    print("rows=%d nodes=%d branches_dropped=%d" % (
        len(rows), len(nodes), sum(1 for n, _ in rows if "#branch" in n)))
    for k in ("vdd", "outp", "outn", "vctrl", "tail", "nbias", "te", "xq1.t", "xq3.t"):
        print("  %-8s %s" % (k, nodes[k]))
else:
    print(json.dumps(nodes, sort_keys=True))
