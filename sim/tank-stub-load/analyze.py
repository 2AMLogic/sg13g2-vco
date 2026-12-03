#!/usr/bin/env python3
"""analyze.py <record-dir> -- fold the per-request klt sim reports of a
run_stub_ab.sh record into <record-dir>/stub-ab.csv, stub-ab-delta.csv and
stub-ab-tuning.csv, with per-corner coverage validation.

Q here is the PHASE-BANDWIDTH Q of the differential impedance: f0/(f_m45-f_p45),
the frequencies where the phase of Z is -45/+45 degrees (the half-power
points of an ideal parallel RLC, but not exactly for this non-ideal tank).
f0 is the zero-phase crossing.  Each value is one deterministic AC solve, so
it has no sampling variance; its numerical resolution is the sweep step
(2 MHz) -- about +-0.05 % on f0 and +-0.5 % on Q here (same estimator and
resolution as ../bn-substrate-tank/analyze.py, whose README states them).

Validation and coverage are shared with ../bn-substrate-tank/analyze.py
through ../tools/record_inventory.py (issues #166, #462, #470, #502 and
#523: the request/report inventory, the report reading, the missing-report
coverage, the per-report request-level coverage, the corner validation and
the per-report reduction).  A report that cannot be opened or decoded is
one NO-REPORT unit like a report that never came back (#523): it never
aborts the analysis of the other units.
A corner is reduced to numbers only if f0, f_p45, f_m45 and zpk are finite
real numbers, positive and ordered f_p45 < f0 < f_m45 with a positive Q;
otherwise the row is NO-VALUE(<reason>).  Every expected (variant, point,
process, temperature) appears exactly once in stub-ab-coverage.csv: the
inventory is the union of returned reports and submitted requests, so a unit
whose report never came back gets one NO-REPORT row per requested corner --
a coverage gap, which --strict turns into exit 2.  Nothing is invented.
Model failures (corner status != pass, e.g. the known +125 C dsubw NaN) never
affect the exit status: that is evidence, not tool health.  A malformed corner
is INVALID and a corner whose reduction raises is NO-VALUE (error: <Type>)
(INVALID); one bad corner never stops the others.

stub-ab-delta.csv joins the two variants per (mos, vctrl, process, temp)
and reports the f0 and Q shift the #420 stubs load onto the tank.
stub-ab-tuning.csv reduces the tt Vctrl triplet (0.0 / 1.5 / 3.3 V) to the
per-(process, temp) fractional tuning ratio f(0.0)/f(3.3), per variant, and
the stub's delta on it -- the quantity spec row 2 grades.  A ratio is
emitted only when both endpoints are 'ok' in that variant; a missing
endpoint leaves blanks, never an interpolation.
"""
import csv, importlib.util, os, sys

# Shared request/report inventory (issue #462) and per-report reduction
# (issue #502): loaded by path because this script runs under python3 -I
# (isolated mode), like make_requests.py's svaricap_overlay import.
_spec = importlib.util.spec_from_file_location(
    "record_inventory", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "..", "tools", "record_inventory.py"))
inventory = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(inventory)

# The identical helpers now live in the shared module; the aliases keep the
# call sites below unchanged.
fmt_t = inventory.fmt_t
split_name = inventory.split_name

strict = "--strict" in sys.argv[1:]
args = [a for a in sys.argv[1:] if a != "--strict"]
rec = args[0]

rows = []
cov = inventory.Coverage()


def no_report(name, why):
    variant, point, entries = inventory.no_report_coverage(rec, name, why)
    rows.append(dict(variant=variant, mos="", vctrl_v="", point=point, process="", temp_c="",
                     status="NO-REPORT", f0_hz="", q="", zpk_ohm="", job=""))
    for pr, t, outcome, detail in entries:
        cov.add(variant, point, pr, t, outcome, detail)


def reduce_report(name, d):
    variant, point = split_name(name)
    for r in inventory.reduce_report(rec, name, d, cov, missing_detail="expected, not in report"):
        # a reduced corner prints its normalized temperature; an invalid or
        # error row echoes the raw (sanitized) one
        rows.append(dict(variant=variant, mos=r["mos"], vctrl_v=r["vctrl_v"], point=point,
                         process=r["process"],
                         temp_c=fmt_t(r["temp"]) if r["kind"] == "corner" else r["temp"],
                         status=r["status"],
                         f0_hz=("%.6g" % r["f0"]) if r["ok"] else "",
                         q=("%.6g" % r["q"]) if r["ok"] else "",
                         zpk_ohm=("%.6g" % r["zpk"]) if r["ok"] else "", job=r["job"] or ""))


# Shared inventory discovery (issue #462): the union of returned reports and
# submitted requests, so a requested unit whose report never came back still
# gets one NO-REPORT coverage row per requested corner.  The report is read
# through the shared helper too (issue #523): one that cannot be opened is
# that unit's NO-REPORT outcome, and the other units are still reduced.
names = inventory.discover(rec)
if not names:
    cov.add("", "", "", "", "EMPTY-INVENTORY", "no reports and no request files")
for name in names:
    d, why = inventory.read_report(rec, name)
    if why == "absent":
        no_report(name, "no report file")
    elif why == "unreadable":
        no_report(name, "report is unreadable")
    elif why == "not-json":
        no_report(name, "report is not JSON")
    elif not isinstance(d, dict):
        no_report(name, "report is empty")
    elif "corners" not in d:
        no_report(name, "report has no corners")
    else:
        reduce_report(name, d)

with open(os.path.join(rec, "stub-ab.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, ["variant", "mos", "vctrl_v", "point", "process", "temp_c",
                            "status", "f0_hz", "q", "zpk_ohm", "job"])
    w.writeheader()
    w.writerows(rows)

# ---- delta: join nostub/stub per (mos, vctrl, process, temp) --------------
ok_rows = {(r["variant"], r["mos"], r["vctrl_v"], r["process"], str(r["temp_c"])): r
           for r in rows if r["status"] == "ok"}
delta = []
for (v, mos, vc, pr, t) in sorted(ok_rows):
    if v != "nostub":
        continue
    key = ("stub", mos, vc, pr, t)
    if key not in ok_rows:
        continue
    a, b = ok_rows[(v, mos, vc, pr, t)], ok_rows[key]
    f0a, f0b = float(a["f0_hz"]), float(b["f0_hz"])
    qa, qb = float(a["q"]), float(b["q"])
    delta.append(dict(mos=mos, vctrl_v=vc, process=pr, temp_c=t,
                      f0_nostub_hz=a["f0_hz"], f0_stub_hz=b["f0_hz"],
                      df0_hz="%.6g" % (f0b - f0a),
                      df0_pct="%.4f" % (100.0 * (f0b - f0a) / f0a),
                      q_nostub=("%.4f" % qa), q_stub=("%.4f" % qb),
                      dq_pct="%.4f" % (100.0 * (qb - qa) / qa)))
with open(os.path.join(rec, "stub-ab-delta.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, ["mos", "vctrl_v", "process", "temp_c", "f0_nostub_hz",
                            "f0_stub_hz", "df0_hz", "df0_pct", "q_nostub", "q_stub", "dq_pct"])
    w.writeheader()
    w.writerows(delta)

# ---- tuning ratio at tt: f(0.0)/f(3.3) per (process, temp), per variant ---
tuning = []
pros = sorted({r["process"] for r in rows if r["mos"] == "tt"})
temps = sorted({str(r["temp_c"]) for r in rows if r["mos"] == "tt"})
for pr in pros:
    for t in temps:
        entry = dict(process=pr, temp_c=t)
        for variant in ("nostub", "stub"):
            lo = ok_rows.get((variant, "tt", 0.0, pr, t))
            hi = ok_rows.get((variant, "tt", 3.3, pr, t))
            if lo and hi:
                ratio = float(lo["f0_hz"]) / float(hi["f0_hz"])
                entry["f0_%s_v0" % variant] = lo["f0_hz"]
                entry["f0_%s_v3p3" % variant] = hi["f0_hz"]
                entry["ratio_%s" % variant] = "%.5f" % ratio
            else:
                entry["f0_%s_v0" % variant] = ""
                entry["f0_%s_v3p3" % variant] = ""
                entry["ratio_%s" % variant] = ""
        if entry.get("ratio_nostub") and entry.get("ratio_stub"):
            entry["dratio_pct"] = "%.4f" % (100.0 * (float(entry["ratio_stub"])
                                                     / float(entry["ratio_nostub"]) - 1.0))
        else:
            entry["dratio_pct"] = ""
        tuning.append(entry)
with open(os.path.join(rec, "stub-ab-tuning.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, ["process", "temp_c", "f0_nostub_v0", "f0_nostub_v3p3",
                            "ratio_nostub", "f0_stub_v0", "f0_stub_v3p3", "ratio_stub",
                            "dratio_pct"])
    w.writeheader()
    w.writerows(tuning)

with open(os.path.join(rec, "stub-ab-coverage.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, ["variant", "point", "process", "temp_c", "outcome", "detail"])
    w.writeheader()
    w.writerows(cov.rows)

n_ok = sum(1 for r in rows if r["status"] == "ok")
print("stub-ab: %d corner rows (%d ok), %d deltas, %d coverage rows, gap=%s"
      % (len(rows), n_ok, len(delta), len(cov.rows), cov.gap))
if cov.gap:
    print("coverage gaps present; see stub-ab-coverage.csv", file=sys.stderr)
if strict and cov.gap:
    sys.exit(2)
