#!/usr/bin/env python3
"""Compare this run's ngspice-47 + nodeset units with the retained ngspice-46 values of the SAME decks.

This is the evidence that `options.nodeset` (a pure initial guess) lands today's fleet engine on the
solution the validated engine gave (issue #50; README.md "The engine"). Everything is read from
committed reports and CSVs, so the comparison can be re-run at any time:

  A  probe 2 (10 ns): the 12 PDK-body units at TYP / SLOW / FAST against the retained ngspice-46
     re-measure report (Vctrl 3.3 V, 6 units: all seven measurements) and the retained 5 ns grid CSV
     (Vctrl 0 V, 6 units: the ten-period time, which is window-independent)
  B  probe 2b (2 ns): the #303 control decks against the ngspice-46 fleet values of the same decks
     (hot-startup-trace reports: rd at 27 / 125 C, c0 at 27 C), and the negative control (c0 at 125 C
     must still abort: the hint does not cure the dsubw NaN)
  C  the 90 band-centre units (10 ns) against the retained 5 ns grid CSV at Vctrl 1.65 V

Prints the worst relative difference per group and exits 1 if any exceeds TOL, or if the negative
control did not abort. A difference is not a variance estimate (one `.ic`, no seeds): it is the
engine-to-engine reproducibility of a deterministic estimator.
Usage: compare_retained_46.py [--tol 1e-4]
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KS = os.path.normpath(os.path.join(HERE, ".."))
EV = os.path.join(HERE, "evidence")
GRID = os.path.join(KS, "..", "records", "20261105-152054-a6be03f-pvt-grid-units.csv")
REMEASURE = os.path.join(KS, "remeasure-nonhot-post79", "evidence", "report.json")
TRACE = os.path.join(KS, "hot-startup-trace", "evidence", "units")
MEAS = ["t_10_periods", "vdiff_max", "vdiff_min", "vcm_max", "vcm_min", "isup_avg", "vtail_avg"]


def key(c):
    return c["process"], "%.1f" % c["supply_v"]["vct"], str(c["temperature_c"])


def meas(c):
    return {m["name"]: m.get("value") for m in c["measurements"]}


def corners(path):
    return json.load(open(path))["corners"]


grid = {}
for r in csv.DictReader(open(GRID)):
    if r["status"] == "pass":
        grid[(r["process"], "%.1f" % float(r["vct_V"]), r["temp_C"])] = float(r["t_10_periods_s"])
remeasure = {key(c): meas(c) for c in corners(REMEASURE) if c["status"] == "pass"}


def rel(a, b):
    return abs(a - b) / abs(b) if b else abs(a - b)


def worst(pairs, label):
    w = max(pairs)
    print("%-52s worst relative difference %.2e over %d comparisons" % (label, w, len(pairs)))
    return w


tol = float(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 1e-4
bad = 0

# ---- A -------------------------------------------------------------------------------
pairs_a = []
p10 = corners(os.path.join(EV, "probe2-nodeset", "request-probe2-ns-pdk-10ns", "report.json"))
for c in p10:
    k = key(c)
    if k in remeasure:
        pairs_a += [rel(meas(c)[m], remeasure[k][m]) for m in MEAS]
    elif k in grid:
        pairs_a.append(rel(meas(c)["t_10_periods"], grid[k]))
    else:
        sys.exit("compare_retained_46.py: %s has no retained ngspice-46 value" % (k,))
bad += worst(pairs_a, "A  probe 2, 10 ns, PDK body, Vctrl 0 and 3.3 V") > tol

# ---- B -------------------------------------------------------------------------------
r46 = {c["corner_id"]: c for c in corners(os.path.join(TRACE, "request-rd", "report.json"))}
c46 = {c["corner_id"]: c for c in corners(os.path.join(TRACE, "request-c0", "report.json"))}
pairs_b = []
for name, old in (("request-probe2b-ns-rd-2ns", r46), ("request-probe2b-ns-pdk-2ns", c46)):
    for c in corners(os.path.join(EV, "grid", name, "report.json")):
        o = old[c["corner_id"]]
        if o["status"] == "pass":
            new = meas(c)["vdiff_pp"]
            was = o["measurements"][0]["value"]
            print("   %-34s %-22s %+.7f V (ngspice-46 %+.7f V)" % (name, c["corner_id"], new, was))
            pairs_b.append(rel(new, was))
        else:
            neg = c["status"] != "pass" and any(d.get("code") == "timestep_too_small" for d in c["diagnostics"])
            print("   %-34s %-22s %s (negative control: ngspice-46 aborted here too)" % (
                name, c["corner_id"], "ABORTED, timestep_too_small" if neg else "DID NOT ABORT"))
            bad += not neg
bad += worst(pairs_b, "B  probe 2b, 2 ns, the #303 control decks") > tol

# ---- C -------------------------------------------------------------------------------
pairs_c = []
for c in corners(os.path.join(EV, "grid", "request-row8-bandcentre-nonhot", "report.json")):
    k = key(c)
    if k not in grid:
        sys.exit("compare_retained_46.py: %s has no retained ngspice-46 value" % (k,))
    pairs_c.append(rel(meas(c)["t_10_periods"], grid[k]))
bad += worst(pairs_c, "C  band-centre units, 10 ns, ten-period time") > tol

print("tolerance %.0e: %s" % (tol, "WITHIN" if not bad else "EXCEEDED"))
sys.exit(1 if bad else 0)
