#!/usr/bin/env python3
"""Grade rows 1/2/3/7 (partial) and 8 from a fleet per-unit CSV (issues #94, #50).

Reads a records/*-units.csv (columns: process,vct_V,temp_C,status,
t_10_periods_s,f_osc_GHz_from_10_periods,vdiff_pp_V,diagnostic_codes[,vsup_v,
isup_avg_A]) and applies the SAME bounds as osc_bench.sh (spec/target-spec.md
rows 1,2,3,7,8), read from that file's OSC_ROW* literals -- the one copy
.github/scripts/check-grader-spec-agreement.py checks against the spec -- and
never restated here (issue #577). A curve is graded only when COMPLETE; anything else
is INCOMPLETE, never graded on a partial curve. Row 7's BVCEO compliance needs
the cycle minimum of V(TAIL), which the fleet report does not carry: NOT graded
here.

Columns 1-19 are issue #94's graded layout, unchanged. Columns 20-26 are
appended (issue #50): vsup_v, the rail identity (a CSV without the column, or an
empty value, is the nominal 3.3 V rail, and two rails of one process are never
merged); f_centre_GHz / row1_at_centre, row 1 at the band-centre control voltage
-- run_pvt_sweep.sh's own row-1 definition (ROW1_AT_CENTRE); isup_centre_A /
row8_p_core_mW / row8 / row8_stretch, row 8 at band centre: the large-signal
average supply current times the rail against 10 mW (target) and 5 mW
(stretch). A unit that carries no supply current is NOT AVAILABLE, never 0.
Row 8 is stated at nominal temperature, so its verdict is the 27 C rows; the
other temperatures are descriptors. row2_floor_pct is row 2's quantization floor
and carries the rule osc_emit_tuning applies: `row2` / `row2_stretch` read
WITHIN QUANTIZATION FLOOR OF BOUND for a ratio inside the floor of its bound,
never a bare pass or a clean miss there.

Usage: grade_fleet_grid.py UNITS.csv OUT.csv
"""
import csv, sys, collections, os, importlib.util
from fractions import Fraction

# Loaded by path: this grader runs under python3 -I (isolated mode).
_spec = importlib.util.spec_from_file_location(
    "bench_literal", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "..", "tools", "bench_literal.py"))
bench_literal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench_literal)

# The spec bounds, read from the adjacent bench at the unit factor stated at each read.
OSC_BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "osc_bench.sh")
try:
    F1 = (bench_literal.bench_float(OSC_BENCH, "OSC_ROW1_F_MIN_HZ", Fraction(1, 10**9)),
          bench_literal.bench_float(OSC_BENCH, "OSC_ROW1_F_MAX_HZ", Fraction(1, 10**9)))  # Hz -> GHz
    R2 = bench_literal.bench_float(OSC_BENCH, "OSC_ROW2_RATIO")
    R2S = bench_literal.bench_float(OSC_BENCH, "OSC_ROW2_RATIO_STRETCH")
    COV = bench_literal.bench_float(OSC_BENCH, "OSC_ROW3_COVERAGE_MIN")
    KMEAN = bench_literal.bench_float(OSC_BENCH, "OSC_ROW3_KVCO_MEAN_MIN_HZ_PER_V",
                                      Fraction(1, 10**6))  # Hz/V -> MHz/V
    INL = bench_literal.bench_float(OSC_BENCH, "OSC_ROW3_CHORD_INL_PCT")
    VPP = bench_literal.bench_float(OSC_BENCH, "OSC_ROW7_VPP_MIN_V")
    P8 = bench_literal.bench_float(OSC_BENCH, "OSC_ROW8_P_MAX_W", 1000)  # W -> mW
except bench_literal.BenchLiteralError as exc:
    sys.exit("error: %s" % exc)
P8S = 5.0                  # row 8 core power stretch, mW: the one bound with no gated constant
W = ["1.65", "1.8", "2.4", "3.0", "3.3"]
FULL = ["0.0", "0.3", "0.6", "0.9", "1.2", "1.65", "1.8", "2.4", "3.0", "3.3"]
CENTRE = "1.65"          # the band-centre control voltage rows 1 and 8 are read at
NOMINAL_TEMP = "27"      # row 8 is stated at nominal temperature
# Row 2's quantization floor, the rule osc_emit_tuning applies: a ratio inside the floor of its
# bound is neither a pass nor a clean miss. osc_quant_floor_pct's bound on a crossing-counted
# frequency is dt_max * f / cycles; here dt_max is the tran card's timestep ceiling (2 ps) and
# cycles is the .meas card's ten periods; the ratio's floor is the two endpoints' sum (worst case).
DT_MAX_S, PERIODS = 2e-12, 10


def row2_verdict(ratio, bound, floor_pct):
    if ratio >= bound * (1 + floor_pct / 100.0):
        return "MET"
    if ratio >= bound * (1 - floor_pct / 100.0):
        return "WITHIN QUANTIZATION FLOOR OF BOUND"
    return "NOT MET"
pts = collections.defaultdict(dict)
for r in csv.DictReader(open(sys.argv[1])):
    pts[(r["process"], r["temp_C"], "%.3f" % float(r.get("vsup_v") or 3.3))][r["vct_V"]] = r
out = csv.writer(open(sys.argv[2], "w"), lineterminator="\n")
out.writerow(["process", "temp_C", "n_pass", "full_complete", "f_min_GHz", "f_max_GHz",
              "row1", "row2_ratio", "row2", "row2_stretch", "W_complete", "row3_single_signed",
              "row3_coverage", "row3_kvco_mean_MHz_per_V", "row3_chord_inl_pct", "row3",
              "row7_vpp_min_in_W_V", "row7_swing", "row7_bvceo_compliance",
              "vsup_v", "f_centre_GHz", "row1_at_centre", "isup_centre_A", "row8_p_core_mW", "row8", "row8_stretch",
              "row2_floor_pct"])
tally = collections.Counter()
p8 = collections.defaultdict(list)
for (proc, temp, rail), d in sorted(pts.items()):
    ok = {v: x for v, x in d.items() if x["status"] == "pass"}
    f = {v: float(x["f_osc_GHz_from_10_periods"]) for v, x in ok.items()}
    full = all(v in ok for v in FULL); wc = all(v in ok for v in W)
    row = [proc, temp, len(ok), full]
    row += ["%.4f" % min(f.values()), "%.4f" % max(f.values())] if f else ["nan", "nan"]
    floor_pct = 100.0 * DT_MAX_S * (min(f.values()) + max(f.values())) * 1e9 / PERIODS if f else float("nan")
    if not full:
        row += ["INCOMPLETE", "nan", "INCOMPLETE", "INCOMPLETE"]
    else:
        inside = F1[0] <= min(f.values()) and max(f.values()) <= F1[1]
        ratio = max(f.values()) / min(f.values())
        row += ["BOTH ENDPOINTS INSIDE" if inside else "AN ENDPOINT OUTSIDE", "%.5f" % ratio,
                row2_verdict(ratio, R2, floor_pct), row2_verdict(ratio, R2S, floor_pct)]
    if not wc:
        row += [wc, "nan", "nan", "nan", "nan", "INCOMPLETE", "nan", "INCOMPLETE", "NOT GRADED"]
    else:
        fw = [f[v] for v in W]; vw = [float(v) for v in W]
        sl = [(fw[i+1]-fw[i])/(vw[i+1]-vw[i]) for i in range(4)]
        single = all(s < 0 for s in sl) or all(s > 0 for s in sl)
        span_w = f["1.65"] - f["3.3"]
        cov = span_w / (f["0.0"] - f["3.3"]) if full and f["0.0"] != f["3.3"] else float("nan")
        kmean = abs(span_w) / 1.65 * 1000.0
        chord = [fw[0] + (fw[4]-fw[0])*(v-vw[0])/(vw[4]-vw[0]) for v in vw]
        inl = 100*max(abs(a-b) for a, b in zip(fw, chord))/abs(fw[4]-fw[0]) if fw[4] != fw[0] else float("nan")
        good = single and cov == cov and cov >= COV and kmean >= KMEAN and inl == inl and inl <= INL
        vm = min(float(ok[v]["vdiff_pp_V"]) for v in W)
        row += [wc, single, "%.4f" % cov if cov == cov else "nan", "%.1f" % kmean,
                "%.2f" % inl if inl == inl else "nan", "MET" if good else "NOT MET",
                "%.4f" % vm, "MET" if vm >= VPP else "NOT MET", "NOT GRADED"]
    # ---- appended (issue #50): row 1 at band centre, then row 8 ------------------
    r8 = "nan"
    if CENTRE in ok:
        fc = f[CENTRE]
        row += [rail, "%.4f" % fc, "MET" if F1[0] <= fc <= F1[1] else "NOT MET"]
        isup = ok[CENTRE].get("isup_avg_A")
        if isup:
            p_mw = abs(float(isup)) * float(rail) * 1000.0
            r8 = "MET" if p_mw <= P8 else "NOT MET"
            row += [isup, "%.4f" % p_mw, r8, "MET" if p_mw <= P8S else "NOT MET"]
            p8[(rail, temp)].append(p_mw)
        else:
            row += ["nan", "nan", "NOT AVAILABLE", "NOT AVAILABLE"]
    else:
        row += [rail, "nan", "INCOMPLETE", "nan", "nan", "NOT AVAILABLE", "NOT AVAILABLE"]
    row += ["%.4f" % floor_pct if floor_pct == floor_pct else "nan"]
    out.writerow(row)
    tally[(rail, temp, row[6], row[8], row[15], row[17], row[21], r8)] += 1
for k, n in sorted(tally.items()):
    print("rail=%s temp=%s row1=%s row2=%s row3=%s row7_swing=%s : %d corners" % (*k[:6], n))
for (rail, temp), v in sorted(p8.items()):
    print("rail=%s temp=%s row8: %d/%d corners <= %g mW, worst %.4f mW; stretch (%g mW): %d" % (
        rail, temp, sum(1 for x in v if x <= P8), len(v), P8, max(v), P8S, sum(1 for x in v if x <= P8S)))
