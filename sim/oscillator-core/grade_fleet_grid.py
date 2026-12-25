#!/usr/bin/env python3
"""Grade rows 1/2/3/7 and 8 from a fleet per-unit CSV (issues #94, #50).

Reads a records/*-units.csv (columns: process,vct_V,temp_C,status,
t_10_periods_s,f_osc_GHz_from_10_periods,vdiff_pp_V,diagnostic_codes[,vsup_v,
isup_avg_A]) and applies the SAME bounds as osc_bench.sh (spec/target-spec.md
rows 1,2,3,7,8), read from that file's OSC_ROW* literals -- the one copy
.github/scripts/check-grader-spec-agreement.py checks against the spec -- and
never restated here (issue #577). A curve is graded only when COMPLETE; anything else
is INCOMPLETE, never graded on a partial curve.

Row 7's BVCEO compliance, (VDD + Vpp_diff/4) - V(TAIL)_min <= OSC_ROW7_BVCEO_MIN_V,
is graded when the CSV has vtail_min_V and vtail_max_V (issue #634), over the FULL
Vctrl axis, not only W (DR-004 (e)). The sampling bound is osc_bench.sh's
osc_row7_point with the tail frequency taken as 2 * f_osc (the fleet measures none):
MET needs the upper value at or under the limit; a measured value under it whose
upper value is not is WITHIN SAMPLING BOUND; a measured value over it is NOT MET,
even on a partial curve; a missing, errored, duplicated or unexpected point, or a
blank value, is otherwise INCOMPLETE. A curve with no tail value at all, and every
curve of a CSV without the columns, is NOT GRADED.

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

Columns 28-29, row7_vce_max_V / row7_vce_max_upper_V (the measured VCE maximum and
the one with the sampling bound), are written only when the input has the tail
columns, so older CSVs re-grade byte for byte. Both are nan unless compliance was
graded; on a NOT MET partial curve they cover the points that have values.

Usage: grade_fleet_grid.py UNITS.csv OUT.csv
"""
import csv, math, sys, collections, os, importlib.util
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
    BV = bench_literal.bench_float(OSC_BENCH, "OSC_ROW7_BVCEO_MIN_V")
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


def sample_err(half_pp, f_hz):
    """osc_bench.sh r7_sample_err at the tran card's timestep ceiling: A*(1-cos(pi*f*dt))."""
    return half_pp * 2.0 * math.sin(math.pi * f_hz * DT_MAX_S / 2.0) ** 2


def vce_point(x, vdd):
    """-> (vce, vce_upper) for one unit, as osc_row7_point; None where a value it needs is absent."""
    def num(key):
        try:
            v = float(x.get(key) or "")
        except ValueError:
            return None
        return v if math.isfinite(v) else None
    vpp, vtmin, vtmax, f = (num(k) for k in ("vdiff_pp_V", "vtail_min_V", "vtail_max_V",
                                             "f_osc_GHz_from_10_periods"))
    if x["status"] != "pass" or vpp is None or vtmin is None:
        return None, None
    vce = vdd + vpp / 4.0 - vtmin
    if vtmax is None or vtmax < vtmin or f is None or f <= 0:
        return vce, None
    f_hz = f * 1e9
    ev = sample_err(vpp, f_hz)                                  # one extreme each way, A = vpp/2
    et = sample_err((vtmax - vtmin) / 2.0, 2.0 * f_hz)
    return vce, vdd + (vpp + ev) / 4.0 - (vtmin - et)


def compliance(curve, vdd):
    """-> (verdict, vce_max, vce_max_upper) over every row of one curve."""
    if not any(x.get("vtail_min_V") or x.get("vtail_max_V") for x in curve):
        return "NOT GRADED", None, None
    vals = [vce_point(x, vdd) for x in curve]
    vce = max((a for a, _ in vals if a is not None), default=None)
    vup = max((b for _, b in vals if b is not None), default=None)
    if vce is not None and vce > BV:
        return "NOT MET", vce, vup
    if sorted(x["vct_V"] for x in curve) != sorted(FULL) or any(b is None for _, b in vals):
        return "INCOMPLETE", None, None
    return ("MET" if vup <= BV else "WITHIN SAMPLING BOUND"), vce, vup


pts = collections.defaultdict(dict)
curves = collections.defaultdict(list)   # every row, so a duplicate cannot hide one for compliance
reader = csv.DictReader(open(sys.argv[1]))
has_tail = {"vtail_min_V", "vtail_max_V"} <= set(reader.fieldnames or [])
for r in reader:
    key = (r["process"], r["temp_C"], "%.3f" % float(r.get("vsup_v") or 3.3))
    pts[key][r["vct_V"]] = r
    curves[key].append(r)
out = csv.writer(open(sys.argv[2], "w"), lineterminator="\n")
out.writerow(["process", "temp_C", "n_pass", "full_complete", "f_min_GHz", "f_max_GHz",
              "row1", "row2_ratio", "row2", "row2_stretch", "W_complete", "row3_single_signed",
              "row3_coverage", "row3_kvco_mean_MHz_per_V", "row3_chord_inl_pct", "row3",
              "row7_vpp_min_in_W_V", "row7_swing", "row7_bvceo_compliance",
              "vsup_v", "f_centre_GHz", "row1_at_centre", "isup_centre_A", "row8_p_core_mW", "row8", "row8_stretch",
              "row2_floor_pct"] + (["row7_vce_max_V", "row7_vce_max_upper_V"] if has_tail else []))
tally = collections.Counter()
p8 = collections.defaultdict(list)
row7c = collections.Counter()
for (proc, temp, rail), d in sorted(pts.items()):
    ok = {v: x for v, x in d.items() if x["status"] == "pass"}
    f = {v: float(x["f_osc_GHz_from_10_periods"]) for v, x in ok.items()}
    full = all(v in ok for v in FULL); wc = all(v in ok for v in W)
    row = [proc, temp, len(ok), full]
    row += ["%.4f" % min(f.values()), "%.4f" % max(f.values())] if f else ["nan", "nan"]
    bvceo, vce, vup = compliance(curves[(proc, temp, rail)], float(rail))
    floor_pct = 100.0 * DT_MAX_S * (min(f.values()) + max(f.values())) * 1e9 / PERIODS if f else float("nan")
    if not full:
        row += ["INCOMPLETE", "nan", "INCOMPLETE", "INCOMPLETE"]
    else:
        inside = F1[0] <= min(f.values()) and max(f.values()) <= F1[1]
        ratio = max(f.values()) / min(f.values())
        row += ["BOTH ENDPOINTS INSIDE" if inside else "AN ENDPOINT OUTSIDE", "%.5f" % ratio,
                row2_verdict(ratio, R2, floor_pct), row2_verdict(ratio, R2S, floor_pct)]
    if not wc:
        row += [wc, "nan", "nan", "nan", "nan", "INCOMPLETE", "nan", "INCOMPLETE", bvceo]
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
                "%.4f" % vm, "MET" if vm >= VPP else "NOT MET", bvceo]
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
    if has_tail:
        row += ["nan" if x is None else "%.6f" % x for x in (vce, vup)]
        row7c[(rail, temp, bvceo)] += 1
    out.writerow(row)
    tally[(rail, temp, row[6], row[8], row[15], row[17], row[21], r8)] += 1
for k, n in sorted(tally.items()):
    print("rail=%s temp=%s row1=%s row2=%s row3=%s row7_swing=%s : %d corners" % (*k[:6], n))
for (rail, temp, verdict), n in sorted(row7c.items()):
    print("rail=%s temp=%s row7_bvceo_compliance=%s : %d corners" % (rail, temp, verdict, n))
for (rail, temp), v in sorted(p8.items()):
    print("rail=%s temp=%s row8: %d/%d corners <= %g mW, worst %.4f mW; stretch (%g mW): %d" % (
        rail, temp, sum(1 for x in v if x <= P8), len(v), P8, max(v), P8S, sum(1 for x in v if x <= P8S)))
