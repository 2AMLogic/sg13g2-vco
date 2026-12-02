#!/usr/bin/env python3
"""analyze.py <record-dir> -- fold the per-request klt sim reports of a
run_tank_ab.sh record into <record-dir>/tank-ab.csv and tank-ab-delta.csv.

Q here is the PHASE-BANDWIDTH Q of the differential impedance: f0/(f_m45-f_p45),
the frequencies where the phase of Z is -45/+45 degrees (the half-power points
of an ideal parallel RLC, but not exactly for this non-ideal tank).  f0 is the
zero-phase crossing.  Each value is one deterministic AC solve, so it has no
sampling variance; its numerical resolution is the sweep step (2 MHz) -- about
+-0.05 % on f0 and +-0.5 % on Q here.

Validation and coverage (issue #166; the request/report inventory, the
missing-report coverage, the per-report request-level coverage and -- since
issue #502 -- the corner validation and the per-report reduction are shared
with ../tank-stub-load/analyze.py through ../tools/record_inventory.py,
issues #462, #470 and #502).  A corner is reduced to numbers only if
f0, f_p45, f_m45 and zpk are finite real numbers (not bool), positive, ordered
f_p45 < f0 < f_m45, and the resulting Q is finite and positive; otherwise the
row is "NO-VALUE (<reason>)" with blank derived columns.  When the record has
decks/<name>.request.json, every expected (variant, point, process,
temperature) gets exactly one outcome in tank-ab-coverage.csv: ok, NO-VALUE,
NO-REPORT, MISSING-CORNER, DUPLICATE-CORNER or UNEXPECTED-CORNER.  Records
without request files get one COVERAGE-UNCHECKED row per report; a request file
that is present but unreadable/malformed gets REQUEST-UNREADABLE instead.
Nothing is invented.  A corner whose process is not a string or whose
temperature_c is not a finite real number (not bool/str/NaN/inf) is INVALID
("NO-VALUE (malformed corner: ...)") and never affects the other corners; a
corner whose reduction raises is "NO-VALUE (error: <Type>)" (INVALID) and
never stops the others either.  A record with neither report JSON nor request
JSON gets one EMPTY-INVENTORY row (a gap, also reported on stderr).  Exit
status: 0 whenever the analysis completes (gaps are in the CSVs and a stderr
summary); with --strict, 2 if any coverage gap or invalid
"pass" corner was found.  Model failures (corner status != pass, e.g. the
known +125 C dsubw NaN) never affect the exit status: that is spec/evidence,
not tool health.
"""
import csv, importlib.util, json, math, os, sys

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
isnum = inventory.isnum
split_name = inventory.split_name

args = [a for a in sys.argv[1:] if a != "--strict"]
strict = "--strict" in sys.argv[1:]
rec = args[0]

rows = []
cov = inventory.Coverage()


def no_report(name, why):
    variant, point, entries = inventory.no_report_coverage(rec, name, why)
    rows.append(dict(variant=variant, point=point, mim="", temp_c="", status="NO-REPORT"))
    for pr, t, outcome, detail in entries:
        cov.add(variant, point, pr, t, outcome, detail)


def reduce_report(name, d):
    variant, _ = split_name(name)
    for r in inventory.reduce_report(rec, name, d, cov):
        rows.append(dict(variant=variant, mos=r["mos"], vctrl_v=r["vctrl_v"], mim=r["process"],
                         temp_c=r["temp"], status=r["status"],
                         f0_ghz=round(r["f0"] / 1e9, 5) if r["ok"] else None,
                         zpk_ohm=r["zpk"], q_phase45=round(r["q"], 3) if r["ok"] else None,
                         job=r["job"]))


names = inventory.discover(rec)
if not names:
    cov.add("", "", "", "", "EMPTY-INVENTORY",
            "no reports/*.json and no decks/*.request.json found in " + rec)
    print("EMPTY-INVENTORY: no report or request evidence in %s" % rec, file=sys.stderr)
for name in names:
    p = os.path.join(rec, "reports", name + ".json")
    if not os.path.exists(p):
        no_report(name, "no report file")
        continue
    try:
        with open(p) as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            raise ValueError("not an object")
    except Exception:
        no_report(name, "unparseable report")
        continue
    reduce_report(name, d)

flds = ["variant", "mos", "vctrl_v", "mim", "temp_c", "status", "f0_ghz", "zpk_ohm", "q_phase45", "job"]
with open(os.path.join(rec, "tank-ab.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, flds, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
key = lambda r: (r.get("mos"), r.get("vctrl_v"), r.get("mim"), r.get("temp_c"))
base = {key(r): r for r in rows if r["variant"] == "bn-tank" and r["status"] == "ok"}
out = []
skipped = 0
for r in rows:
    if r["variant"] == "bn-tank" or r["status"] != "ok":
        continue
    b = base.get(key(r))
    if not b:
        continue
    if not all(isnum(b[k]) and b[k] > 0 for k in ("f0_ghz", "q_phase45", "zpk_ohm")):
        skipped += 1
        continue
    d = dict(variant=r["variant"], mos=r["mos"], vctrl_v=r["vctrl_v"], mim=r["mim"],
             temp_c=r["temp_c"], f0_old_ghz=b["f0_ghz"], f0_new_ghz=r["f0_ghz"],
             df0_pct=round(100 * (r["f0_ghz"] / b["f0_ghz"] - 1), 2),
             q_old=b["q_phase45"], q_new=r["q_phase45"],
             dq_pct=round(100 * (r["q_phase45"] / b["q_phase45"] - 1), 2),
             zpk_ratio=round(r["zpk_ohm"] / b["zpk_ohm"], 3),
             q_scaling_db=round(20 * math.log10(r["q_phase45"] / b["q_phase45"]), 2))
    if not all(isnum(v) for k, v in d.items() if k.endswith(("_pct", "_ratio", "_db"))):
        skipped += 1
        continue
    out.append(d)
if skipped:
    cov.add("", "", "", "", "DELTA-SKIPPED", "%d pair(s) with zero/invalid baseline" % skipped)
flds2 = ["variant", "mos", "vctrl_v", "mim", "temp_c", "f0_old_ghz", "f0_new_ghz", "df0_pct",
         "q_old", "q_new", "dq_pct", "zpk_ratio", "q_scaling_db"]
with open(os.path.join(rec, "tank-ab-delta.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, flds2); w.writeheader(); w.writerows(out)
print(len(rows), "rows;", len(out), "paired deltas")

# tuning ratio at the two ends of the Vctrl domain (tt MOS corner only: the
# other MOS corners were run at band-centre Vctrl 1.5 only)
by = {}
for r in rows:
    if r["status"] == "ok" and r.get("mos") == "tt":
        by[(r["variant"], r["mim"], r["temp_c"], r["vctrl_v"])] = r["f0_ghz"]
tun = []
try:
    items = sorted(by.items())
except TypeError:  # mixed-type keys from odd inputs: stable textual order
    items = sorted(by.items(), key=lambda kv: tuple(map(str, kv[0])))
for (v, mim, t, vc), f in items:
    if vc != 0.0 or (v, mim, t, 3.3) not in by:
        continue
    fmax, fmin = f, by[(v, mim, t, 3.3)]
    if not (isnum(fmin) and fmin > 0 and isnum(fmax)):
        skipped += 1
        continue
    tun.append(dict(variant=v, mim=mim, temp_c=t, f0_vctrl0_ghz=fmax, f0_vctrl3p3_ghz=fmin,
                    fmax_over_fmin=round(fmax / fmin, 4)))
with open(os.path.join(rec, "tank-ab-tuning.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, list(tun[0]) if tun else ["variant", "mim", "temp_c", "f0_vctrl0_ghz", "f0_vctrl3p3_ghz", "fmax_over_fmin"]); w.writeheader(); w.writerows(tun)
with open(os.path.join(rec, "tank-ab-coverage.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, ["variant", "point", "process", "temp_c", "outcome", "detail"])
    w.writeheader(); w.writerows(cov.rows)

counts = {}
for c in cov.rows:
    counts[c["outcome"]] = counts.get(c["outcome"], 0) + 1
print("coverage:", ", ".join("%s=%d" % kv for kv in sorted(counts.items())) or "(none)",
      file=sys.stderr)
if strict and cov.gap:
    print("--strict: coverage/validity gaps found (see tank-ab-coverage.csv)", file=sys.stderr)
    sys.exit(2)
