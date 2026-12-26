#!/usr/bin/env python3
"""Write the DR-006 device bench (issue #637): two deck bodies, the overlaid varactor and three `klt sim` requests.

DR-006 "Decision (amended)" item 3 permits a bounded device bench before any campaign admission: probes P1-P5 with
`mos_small` as the control, well-tied and substrate-connected, admittance against frequency and bias at TT / +27 C,
both bias endpoints included. This file is the whole bench's text, so a reviewer reads the cells, the wiring and the
measurement list in one place:

  svar_overlay.spice       oscillator-core/klt-sim/supply-stage3/svar_overlay.spice, byte for byte: the PDK's
                           `sg13_hv_svaricap` subcircuit on the sanctioned `dsubw` card (`vj = 0.3357`; sim/README.md
                           "Model overlay policy"). A fleet deck reads $PDK_ROOT on the runner and cannot carry a
                           patched library, so the overlaid subckt travels with the deck, as stage 3 does.
  body-substrate.spice     the oscillator's wiring: both gates on the source `vct`, the well on the hot node (3.3 V
                           DC, the tank node's level), bn on the substrate. Oscillator Vctrl = the `vct` value.
  body-tied.spice          the committed testbench's wiring (tb_mos_varactor_vscan.spice.tmpl): G1 and G2 tied at the
                           hot node (0 V DC through the choke), W and bn tied to the source `vct`.
                           Oscillator Vctrl = 3.3 - the `vct` value.
  request-tied.json        the well-tied deck over BIASES: mos_tt, 27 C, one AC sweep, the `.meas` cards that return
                           Re and Im of Z at the hot node of every cell and of the reference network at FREQS, and
                           the corner timeout.
  request-substrate-a.json the substrate-connected deck over the first seven biases (0 to 1.65 V), and
  request-substrate-b.json over the last six (1.8 to 3.3 V): the same deck and the same measurements, the bias
                           axis split in two so that each job's bound fits the fleet's whole-job ceiling (below).

What is measured. A 1 A AC current source drives each cell's hot node, so Z(f) = v(h_<cell>) and
Y = 1/Z: G = Re Y, B = Im Y, C = B / (2 pi f), Q = |B| / G, the impedance method of sim/varactor-characterization.
A netlist `.meas` returns the real and imaginary parts of a node voltage (`vr`, `vi`) and nothing else, so every
scalar is one of those two and reduce_bench.py forms Y from them. The ideal series-RL shunted by C from
sim/testbench-common/ref-network.inc is measured the same way at the same frequencies; its Y is known in closed
form, which is the known-answer check of that arithmetic.

Bias axis. BIASES is the committed nine-point set of the well-tied record (0, 0.3, 0.6, 0.9, 1.2, 1.8, 2.4, 3.0,
3.3 V) plus 1.5, 1.65, 2.1 and 2.7 V, which makes it symmetric about 1.65 V. So the substrate-connected deck sweeps
oscillator Vctrl over BIASES, the well-tied deck sweeps its source over the same values, and
J(Vctrl) = C_sub(Vctrl) - C_tied(source = 3.3 - Vctrl) pairs the two connections by device state at every bias
(DR-006 "What the junction does to the ratio"; #483), not at equal source voltage. 1.65 V is the band centre, a
point of the oscillator bench's own Vctrl axis, and the one bias at which a single unit per connection pairs.

Operating point. The substrate-connected deck's DC solve does not converge by direct Newton iteration: on
ngspice-47 it falls through dynamic and true gmin stepping to source stepping, which completes, and that takes
two to four minutes per unit on this engine (the reverse-biased `dsubw` junction is what makes it hard: with
that one card removed from a scratch copy the same deck solves in about a second). The well-tied deck solves in
under a second. No solver option is set and the deck is not altered for it; the corner timeout is TIMEOUT_S, more
than twice the longest observed solve. Giving every corner its exact operating point as an `options.nodeset` hint
was tried and did not help (still source stepping), so the requests carry no hint.

Job bound. klt bounds a batch job by timeout_s x units + 120 s, a fully serial upper bound, and the fleet kills a
job at its whole-job ceiling of 3600 s. Thirteen substrate-connected units at 480 s would exceed it, so that
connection's bias axis is split in two; the well-tied request, at 120 s a corner, fits whole. verify() checks every
request's bound against FLEET_JOB_CEILING_S.

Frequency axis. The AC sweep is linear, 201 points from 0.1 to 20.1 GHz in 0.1 GHz steps, and every FREQS entry is
on that grid, so each `AT=` lands on a simulated point rather than between two.

Usage: gen_requests.py [--out DIR] [--check]      (default DIR: this directory)
  --check regenerates in memory and compares with the files on disk; exit 1 on any difference. No SPICE runs here.
"""
import argparse
import ast
import json
import os
import sys
from importlib import util as importlib_util

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
OVERLAY_SRC = os.path.join(SIM, "oscillator-core", "klt-sim", "supply-stage3", "svar_overlay.spice")
CHECK_DECKS = os.path.join(SIM, "oscillator-core", "klt-sim", "supply-stage3", "check_decks.py")
SCREEN = os.path.join(SIM, "tank-screen", "dr006_screen.py")
REF_NETWORK = os.path.join(SIM, "testbench-common", "ref-network.inc")

# key, w (m), l (m), Nx, Ny. `small` is mos_small, the committed record's device and the DR-006 table's first
# row; p1-p5 are DR-006 "Other design candidates" rows 14-18 (the screen's `P1`-`P5`, lower case as node names
# are). cross_check_cells() reads both tables out of dr006_screen.py, so this one cannot drift from the screen's.
CELLS = [
    ("small", 3.74e-6, 0.30e-6, 1, 1),
    ("p1", 3.74e-6, 0.30e-6, 2, 1),
    ("p2", 3.74e-6, 0.30e-6, 3, 1),
    ("p3", 3.74e-6, 0.30e-6, 4, 1),
    ("p4", 6.00e-6, 0.30e-6, 1, 1),
    ("p5", 3.74e-6, 0.55e-6, 1, 1),
]
BIASES = [0.0, 0.3, 0.6, 0.9, 1.2, 1.5, 1.65, 1.8, 2.1, 2.4, 2.7, 3.0, 3.3]
RAIL_V = 3.3
AC_ARGS = "lin 201 1e8 2.01e10"
FREQS_HZ = [0.5e9, 1e9, 2e9, 3e9, 4e9, 4.5e9, 5e9, 5.5e9, 6e9, 7e9, 8e9, 10e9, 15e9, 20e9]
TEMPERATURE_C = [27]
LIB = "libs.tech/ngspice/models/cornerMOShv.lib"
OSDI = "$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice/osdi/mosvar.osdi"
SUBSTRATE, TIED = "substrate", "tied"
CONNECTIONS = (SUBSTRATE, TIED)
TIMEOUT_S = {SUBSTRATE: 480, TIED: 120}
FLEET_JOB_CEILING_S = 3600   # the batch fleet's max_job_seconds: a job still running there is killed
JOB_OVERHEAD_S = 120         # klt's job bound is timeout_s x units + this
SPLIT = 7                   # biases per substrate-connected request: the first seven, then the rest
REQUESTS = (("substrate-a", SUBSTRATE, BIASES[:SPLIT]), ("substrate-b", SUBSTRATE, BIASES[SPLIT:]),
            ("tied", TIED, BIASES))
REF_NODE = "ref"

HEAD = {
    SUBSTRATE: [
        "* DR-006 device bench (issue #637), substrate-connected. Generated by gen_requests.py; do not edit.",
        "* The oscillator's wiring (design/vco.spice): both gates on VCTRL, the well on the tank node, bn on the",
        "* substrate. The tank node sits at 3.3 V DC and is the AC hot node of every cell.",
        "*   vct        the gate source: one klt corner per oscillator Vctrl (klt alters it). Vctrl = vct.",
        "*   wbias      the tank node's DC level, 3.3 V: an AC ground.",
        "*   h_<cell>   the cell's well node: 1 A AC in, so Z = v(h_<cell>). The 1 H choke only sets its DC level.",
    ],
    TIED: [
        "* DR-006 device bench (issue #637), well-tied. Generated by gen_requests.py; do not edit.",
        "* The committed testbench's wiring (tb_mos_varactor_vscan.spice.tmpl): G1 and G2 tied at the hot node,",
        "* 0 V DC through the choke; W and bn tied to the source vct. Oscillator Vctrl = 3.3 - vct.",
        "*   vct        the well/bn source: one klt corner per bias (klt alters it).",
        "*   h_<cell>   the cell's gate node: 1 A AC in, so Z = v(h_<cell>). The 1 H choke only sets its DC level.",
    ],
}
TAIL = [
    "* Ideal reference network for the known-answer check: the four cards of",
    "* sim/testbench-common/ref-network.inc, copied verbatim. Its Y is known in closed form.",
]
INCLUDE = ".include svar_overlay.spice"
SOURCE = "Vct vct 0 dc 0 ac 0"
WELL_BIAS = "Vwbias wbias 0 dc 3.3 ac 0"


def read(path):
    with open(path) as f:
        return f.read()


def load_module(name, path):
    spec = importlib_util.spec_from_file_location(name, path)
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ref_cards():
    """The `cards` section of sim/testbench-common/ref-network.inc: its non-comment lines, verbatim."""
    out, on = [], False
    for line in read(REF_NETWORK).split("\n"):
        if line == "* @@ref-network:cards@@":
            on = True
            continue
        if on and line.startswith("* @@ref-network:"):
            break
        if on and line.strip() and not line.startswith("*"):
            out.append(line)
    if len(out) != 4:
        sys.exit("gen_requests.py: expected four cards in %s's cards section, found %d" % (REF_NETWORK, len(out)))
    return out


def literal(node):
    """A dict literal or a `dict(...)` call of numbers, as dr006_screen.py writes its two geometry tables."""
    if isinstance(node, ast.Dict):
        return dict(zip(map(literal, node.keys), [literal(v) for v in node.values]))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict" and not node.args:
        return dict((kw.arg, literal(kw.value)) for kw in node.keywords)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -literal(node.operand)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
        return node.value
    sys.exit("gen_requests.py: %s: a geometry table is not plain literals" % SCREEN)


def cross_check_cells():
    """CELLS must be dr006_screen.py's PROBES plus its mos_small, name for name and number for number."""
    tables = {}
    for node in ast.parse(read(SCREEN)).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("PROBES", "GEOM"):
                tables[node.targets[0].id] = literal(node.value)
    probes = tables["PROBES"]
    small = tables["GEOM"]["mos_small"]
    expected = [("small", small["w"], small["l"], small["Nx"], small["Ny"])] + [
        (k, g["w"], g["l"], g["Nx"], g["Ny"]) for k, g in sorted(probes.items(), key=lambda kv: int(kv[0][1:]))]
    if [c[0].lower() for c in expected] != [c[0] for c in CELLS]:
        sys.exit("gen_requests.py: CELLS names %s, dr006_screen.py has %s"
                 % ([c[0] for c in CELLS], [c[0] for c in expected]))
    for got, want in zip(CELLS, expected):
        if got[1:] != want[1:]:
            sys.exit("gen_requests.py: cell %s is %s here and %s in dr006_screen.py" % (got[0], got[1:], want[1:]))


def ac_grid():
    """The frequencies of the AC sweep, parsed from AC_ARGS (`lin N f1 f2`)."""
    kind, n, f1, f2 = AC_ARGS.split()
    n = int(n)
    if kind != "lin" or n < 2:
        sys.exit("gen_requests.py: AC_ARGS must be `lin N f1 f2` with N >= 2, got %r" % AC_ARGS)
    return [float(f1) + k * (float(f2) - float(f1)) / (n - 1) for k in range(n)]


def ftag(f):
    return ("%.3f" % (f / 1e9)).rstrip("0").rstrip(".").replace(".", "p") + "g"


def ghz(f):
    return "%g" % (f / 1e9)


def um(x):
    """A length in metres as the deck writes it: 3.74e-6 -> `3.74e-6`."""
    return "%se-6" % ("%g" % (x * 1e6))


def measurements():
    """Every scalar the requests return: Re and Im of Z at FREQS for each cell and for the reference network."""
    out = []
    for key, _, _, _, _ in CELLS + [("ref", None, None, None, None)]:
        node = REF_NODE if key == "ref" else "h_" + key
        for f in FREQS_HZ:
            for part in ("re", "im"):
                name = "z%s_%s_%s" % (part, key, ftag(f))
                out.append({"name": name, "unit": "ohm",
                            "spice": ".meas ac %s FIND v%s(%s) AT=%se9" % (name, part, node, ghz(f))})
    return out


def body(connection):
    lines = list(HEAD[connection]) + [INCLUDE, SOURCE]
    if connection == SUBSTRATE:
        lines.append(WELL_BIAS)
    for key, w, l, nx, ny in CELLS:
        lines.append("* %s: w %.2f um, l %.2f um, Nx %d" % (key, w * 1e6, l * 1e6, nx))
        if connection == SUBSTRATE:
            lines.append("Lh_%s h_%s wbias 1" % (key, key))
        else:
            lines.append("Lh_%s h_%s 0 1" % (key, key))
        lines.append("Iin_%s 0 h_%s dc 0 ac 1" % (key, key))
        card = "Xdut_%s %%s svar_loc w=%s l=%s Nx=%d" % (key, um(w), um(l), nx)
        if connection == SUBSTRATE:
            lines.append(card % ("vct h_%s vct 0" % key))
        else:
            lines.append(card % ("h_%s vct h_%s vct" % (key, key)))
    return "\n".join(lines + TAIL + ref_cards()) + "\n"


def request(name, connection, biases):
    return {
        "netlist": "body-%s.spice" % connection,
        "engine": "ngspice",
        "models": {"pdk": "ihp-sg13g2", "lib": LIB},
        "corners": {
            "process": [{"name": "mos_tt", "sections": [{"section": "mos_tt", "lib": LIB}]}],
            "supply_v": {"vct": biases},
            "temperature_c": TEMPERATURE_C,
        },
        "analysis": {"kind": "ac", "args": AC_ARGS},
        "measurements": measurements(),
        "options": {"timeout_s": TIMEOUT_S[connection], "keep_artifacts": True, "osdi_preload": [OSDI]},
    }


def job_bound_s(name, connection, biases):
    return TIMEOUT_S[connection] * len(biases) * len(TEMPERATURE_C) + JOB_OVERHEAD_S


def outputs():
    out = {"svar_overlay.spice": read(OVERLAY_SRC),
           "body-%s.spice" % SUBSTRATE: body(SUBSTRATE),
           "body-%s.spice" % TIED: body(TIED)}
    for name, connection, biases in REQUESTS:
        out["request-%s.json" % name] = json.dumps(request(name, connection, biases), indent=1) + "\n"
    return out


def verify(outdir):
    """Fail unless what is on disk is the bench this file describes. Called after every write and by --check."""
    cross_check_cells()
    covered = {c: sorted(x for _, d, biases in REQUESTS if d == c for x in biases) for c in CONNECTIONS}
    if any(covered[c] != BIASES for c in CONNECTIONS) or len(set(covered[SUBSTRATE])) != len(BIASES):
        sys.exit("gen_requests.py: REQUESTS must cover BIASES exactly once, per connection")
    for name, connection, biases in REQUESTS:
        if job_bound_s(name, connection, biases) > FLEET_JOB_CEILING_S:
            sys.exit("gen_requests.py: request-%s.json's job bound %d s exceeds the fleet's %d s ceiling"
                     % (name, job_bound_s(name, connection, biases), FLEET_JOB_CEILING_S))
    card = load_module("svaricap_overlay", os.path.join(SIM, "tools", "svaricap_overlay.py")).overlaid_card()
    check = load_module("check_decks", CHECK_DECKS)
    for connection in CONNECTIONS:
        deck = os.path.join(outdir, "body-%s.spice" % connection)
        ok, reasons, _ = check.check(deck, card)
        if not ok:
            sys.exit("gen_requests.py: %s: %s" % (deck, "; ".join(reasons)))
    if read(os.path.join(outdir, "svar_overlay.spice")) != read(OVERLAY_SRC):
        sys.exit("gen_requests.py: svar_overlay.spice is not %s" % OVERLAY_SRC)

    grid = ac_grid()
    for f in FREQS_HZ:
        if f not in grid:
            sys.exit("gen_requests.py: %g Hz is not a point of the AC sweep `%s`" % (f, AC_ARGS))
    meas = measurements()
    names = [m["name"] for m in meas]
    if len(set(names)) != len(names) or len(meas) != 2 * len(FREQS_HZ) * (len(CELLS) + 1):
        sys.exit("gen_requests.py: measurement names are not unique or not complete")
    for name, connection, biases in REQUESTS:
        with open(os.path.join(outdir, "request-%s.json" % name)) as f:
            req = json.load(f)
        want = request(name, connection, biases)
        want["measurements"] = meas
        if req != want:
            sys.exit("gen_requests.py: request-%s.json is not what this file writes" % name)
    for connection in CONNECTIONS:
        text = read(os.path.join(outdir, "body-%s.spice" % connection))
        for key, w, l, nx, _ in CELLS:
            inst = [x for x in text.split("\n") if x.startswith("Xdut_%s " % key)]
            pins = ["vct", "h_" + key, "vct", "0"] if connection == SUBSTRATE else ["h_" + key, "vct", "h_" + key, "vct"]
            if len(inst) != 1 or inst[0].split()[1:] != pins + ["svar_loc", "w=" + um(w), "l=" + um(l), "Nx=%d" % nx]:
                sys.exit("gen_requests.py: body-%s.spice: cell %s is not instantiated once, as designed" % (connection, key))
        for m in meas:
            if not m["spice"].startswith(".meas ac %s FIND " % m["name"]) or " AT=" not in m["spice"]:
                sys.exit("gen_requests.py: measurement %s is not a FIND card at one frequency" % m["name"])
        if ".meas" in text:
            sys.exit("gen_requests.py: body-%s.spice carries a .meas card; the requests own them" % connection)
        if text.count(SOURCE) != 1 or text.count(INCLUDE) != 1 or text.count("sg13_hv_svaricap") != 0:
            sys.exit("gen_requests.py: body-%s.spice: source, overlay include or stock-subckt count is wrong" % connection)
        if (text.count(WELL_BIAS) == 1) != (connection == SUBSTRATE) or text.count("\nIref 0 ref dc 0 ac 1\n") != 1:
            sys.exit("gen_requests.py: body-%s.spice: the well bias or the reference network is not as designed" % connection)
        if len(text.split("\nIin_")) - 1 != len(CELLS) or len(text.split("\nLh_")) - 1 != len(CELLS):
            sys.exit("gen_requests.py: body-%s.spice: one drive and one choke per cell expected" % connection)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--check", action="store_true", help="compare with what is on disk; write nothing")
    a = ap.parse_args(argv)
    want = outputs()
    if a.check:
        for name, text in want.items():
            path = os.path.join(a.out, name)
            if not os.path.isfile(path) or read(path) != text:
                print("FAIL %s differs from gen_requests.py" % name)
                return 1
        verify(a.out)
        print("PASS %d files match gen_requests.py" % len(want))
        return 0
    for name, text in want.items():
        with open(os.path.join(a.out, name), "w") as f:
            f.write(text)
    verify(a.out)
    units = sum(len(biases) for _, _, biases in REQUESTS) * len(TEMPERATURE_C)
    print("wrote svar_overlay.spice, body-{substrate,tied}.spice and request-{substrate-a,substrate-b,tied}.json "
          "(%d cells, %d measurements per unit, %d units)" % (len(CELLS), len(measurements()), units))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
