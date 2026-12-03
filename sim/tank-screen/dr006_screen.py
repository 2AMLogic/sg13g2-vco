#!/usr/bin/env python3
"""dr006_screen.py -- arithmetic candidate screen for the DR-006 amendment
(issue #534, operator ruling r24-vco-dr006).

    dr006_screen.py --table        print the candidate screen (markdown + JSON)
    dr006_screen.py --selfcheck    print the known-answer reference checks (JSON)

SCREENING ARITHMETIC, NOT EVIDENCE.  Nothing here is a simulation or a graded
result.  Every input is a committed record or a committed PDK model card; the
script only does the algebra the amendment writes out, so a reviewer can
re-derive each cell of its table.  It writes nothing.

For each oscillator bias, reconstruct core Y(f) from the well-tied record's
parallel C and Q, and add the card's series R-J branch to substrate. Solve for
zero tank susceptance on the validated p11 grid. DR-003's loss shares are
evaluated at 5 GHz. All gate decisions refer to one integer bank and one fixed
capacitance over the ten clearing corners. These small-signal predictions omit
active loading. Junction temperature/process variation and layout parasitics
require measurement before clearance.
"""
import argparse
import csv
import json
import math
import os
import sys
from bisect import bisect_left
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tank_screen as ts  # noqa: E402

VAR_CSV = os.path.join(ts.REPO, "sim/varactor-characterization/records/"
                       "20260909-231619-de50891.csv")

# PDK card, verbatim from the committed decks (sg13g2_svaricaphv_mod.lib v0.3.0;
# the #95 overlay changes vj only, which is the negligible area term).
CJP, PHP, MJSW = 1.117e-09, 0.457, 0.2595          # F/m, V, -
RSUBW0, RSUBWF, RSUBWEXP = 0.2596, 0.0009212, 0.6952
WELL_BIAS_V = 3.3                                   # tank node DC = VDD

# design/README.md "Tank sizing": cap_cmim 3.65 um = 20.57 fF; F measured out of
# the pre-#79 elaboration = 25.5-25.9 fF, so the non-MIM part is ~5.1 fF.
MIM_BASE_F = 20.57e-15
F_PAR_F = 25.71e-15 - MIM_BASE_F
MIM_MIN_SIDE_M = 1.14e-6
Q_FIXED = 140.0                                     # DR-003 row 5, MIM
Q_ROW5_MIN = 6.0
R_ROW2 = 1.15 ** 2
R_CLEAR = 1.427                                     # DR-006 Decision 1
BAND = ts.BAND

# w, l, Nx, Ny -- sim/varactor-characterization/README.md finding 1.  `units`
# is the number of unit cells behind the record's own C figure (the record's
# mos_xlarge is four mos_large units in parallel), so J scales with it.
GEOM = {
    "mos_small":  dict(w=3.74e-6, l=0.30e-6, Nx=1, Ny=1, units=1),
    "mos_mid":    dict(w=6.00e-6, l=0.55e-6, Nx=4, Ny=1, units=1),
    "mos_large":  dict(w=9.74e-6, l=0.80e-6, Nx=10, Ny=1, units=1),
    "mos_xlarge": dict(w=9.74e-6, l=0.80e-6, Nx=10, Ny=1, units=4),
}
DEV_KEY = {"mos_small": "small", "mos_mid": "mid", "mos_large": "large",
           "mos_xlarge": "xlarge"}              # the record's device_key column
# Geometries inside the legal box that no record measures: the screen's
# unqualified set.  Legal box per DR-006 Decision 1: w 3.74-9.74 um,
# l 0.3-0.8 um, Nx 1-10.
PROBES = {
    "P1": dict(w=3.74e-6, l=0.30e-6, Nx=2, Ny=1),
    "P2": dict(w=3.74e-6, l=0.30e-6, Nx=3, Ny=1),
    "P3": dict(w=3.74e-6, l=0.30e-6, Nx=4, Ny=1),
    "P4": dict(w=6.00e-6, l=0.30e-6, Nx=1, Ny=1),
    "P5": dict(w=3.74e-6, l=0.55e-6, Nx=1, Ny=1),
}
R_INT_EXAMPLES = (1.8769, 2.0783)  # conditional intrinsic ratios for unmeasured probes
CORNER_ORDER = ["tt", "ss", "sf", "fs", "ff"]
CLEAR_TEMPS = ("-40", "27")   # DR-006 Decision 1; +125 C neither clears nor fails

CURVES = Path(VAR_CSV).parent / (Path(VAR_CSV).stem + "-curves")
FREQ = 5e9
CORNERS = [(c, t) for c in CORNER_ORDER for t in CLEAR_TEMPS]
NOMINAL = ("tt", "27")
BIASES = (0.0, 3.3)  # record coordinates, oscillator 3.3 and 0 V respectively
MAX_BANK = 400
F_CASES = {"zero": 0.0, "minimum_mim": ts.mim_c(MIM_MIN_SIDE_M) + F_PAR_F,
           "baseline": MIM_BASE_F + F_PAR_F}


def junction(g):
    """(J at the tank's 3.3 V reverse bias [F], rsubw [ohm], pj [m]) per unit cell."""
    Nx, Ny, w, l = g["Nx"], g["Ny"], g["w"], g["l"]
    ax = Nx * (0.38e-6 + l) + 1.11e-6
    ay = Ny * (w + 0.97e-6)
    pj = 2.0 * (ax + ay)
    j = CJP * pj * (1.0 + WELL_BIAS_V / PHP) ** (-MJSW)
    rsub = (RSUBW0 / math.sqrt(Nx ** RSUBWEXP)) / (w + RSUBWF)
    return j, rsub, pj


def q_j(j_unit, rsub_unit, f=5e9):
    return 1.0 / (2.0 * math.pi * f * j_unit * rsub_unit)


def core_y(f, c, q):
    """The bench records parallel capacitance B/omega and Q = B/G."""
    b = math.tau * f * c
    return complex(b / q, b)


def load_varactor(path=VAR_CSV):
    rows = {}
    with open(path) as fh:
        for r in csv.DictReader(fh):
            if r["status"] == "PASS":
                c, q = float(r["c_5ghz_f"]), float(r["q_5ghz"])
                if all(math.isfinite(x) and x > 0 for x in (c, q)):
                    key = (r["device_key"], r["corner_label"], r["temp_c"], float(r["vctrl_v"]))
                    rows[key] = dict(c5=c, q5=q)
    return rows


def p11_port():
    """Series pair of fitted p11 impedances, on the validated 0.3–8.008 GHz band."""
    with open(ts.EM_CSV) as fh:
        rows = [r for r in csv.DictReader(fh)
                if r["geometry"] == "p11" and 3e8 <= float(r["f_hz"]) <= 8.008e9]
    freqs = [float(r["f_hz"]) for r in rows]
    b_ind = [(1 / (2 * complex(float(r["re_z_fitted"]), float(r["im_z_fitted"])))).imag
             for r in rows]
    return freqs, b_ind, float(rows[freqs.index(FREQ)]["q_em"])


def endpoint(rec, dev, corner, bias, freqs, curves):
    """Effective complex Y across the tank grid. Use the dense 5 GHz extraction at 5 GHz."""
    device = DEV_KEY[dev]
    scalar = rec.get((device, *corner, bias))
    path = curves / ("svaricap_mos_%s_%sc_%.1fv.csv" % (*corner, bias))
    if scalar is None or not path.is_file():
        return None
    with path.open() as fh:
        names = fh.readline().split()
        ci, qi = names.index("c_" + device), names.index("q_" + device)
        samples = {}
        for line in fh:
            row = line.split()
            f, c, q = float(row[0]), float(row[ci]), float(row[qi])
            if not all(math.isfinite(x) and x > 0 for x in (f, c, q)):
                return None
            samples[f] = core_y(f, c, q)
    if not samples:
        return None
    samples[FREQ] = core_y(FREQ, scalar["c5"], scalar["q5"])
    measured = sorted(samples)
    if measured[0] > freqs[0] or measured[-1] < freqs[-1]:
        return None

    geom = GEOM[dev]
    j, rsub, _ = junction(geom)
    result = []
    for f in freqs:
        hi = bisect_left(measured, f)
        f1 = measured[hi]
        y = samples[f1]
        if f != f1:
            f0 = measured[hi - 1]
            y = samples[f0] + (y - samples[f0]) * ((f - f0) / (f1 - f0))
        result.append(y + geom["units"] / (rsub + 1 / (1j * math.tau * f * j)))
    return result


def fixed_fraction(r):
    """Equation (1). None means even zero fixed capacitance fails."""
    return (1 - R_ROW2 / r) / (R_ROW2 - 1) if r >= R_ROW2 else None


def resonance(freqs, b_ind, fixed, b_cell, n):
    """First inductive-to-capacitive crossing, linear in total susceptance between samples."""
    prev = b_ind[0] + math.tau * freqs[0] * fixed + n / 2 * b_cell[0]
    for i in range(1, len(freqs)):
        value = b_ind[i] + math.tau * freqs[i] * fixed + n / 2 * b_cell[i]
        if prev <= 0 <= value and value > prev:
            return freqs[i - 1] - prev * (freqs[i] - freqs[i - 1]) / (value - prev)
        prev = value
    return None


def bank(port, cell, n, fixed):
    """One N/side and F for the endpoint resonances, eq. (1), and DR-003 row 5."""
    freqs, b_ind, q_l = port
    b0, b1, y0, y1 = cell
    fs = [resonance(freqs, b_ind, fixed, b, n) for b in (b0, b1)]
    v_3p3, v_0 = (n / 2 * y.imag / (math.tau * FREQ) for y in (y0, y1))
    fixed_b = math.tau * FREQ * fixed
    # Use the lower of the two endpoint Qs; this includes the DR-003 Cmax-end check.
    endpoint_q = []
    for y in (y0, y1):
        conductance = n / 2 * y.real + fixed_b / Q_FIXED
        susceptance = n / 2 * y.imag + fixed_b
        endpoint_q.append(1 / (1 / q_l + conductance / susceptance))
    ratio = y0.imag / y1.imag
    fraction = fixed_fraction(ratio)
    return dict(n_side=n, fixed_ff=fixed * 1e15, v_3p3_ff=v_3p3 * 1e15, v_0_ff=v_0 * 1e15,
                budget_ff=None if fraction is None else v_3p3 * 1e15 * fraction,
                budget_at_clear_ff=0.227 * max(v_3p3, v_0) * 1e15, device_ratio=ratio,
                tank_c_ratio=(fixed + v_3p3) / (fixed + v_0), loaded_q=min(endpoint_q),
                f_vctrl3p3=fs[0], f_vctrl0=fs[1],
                centre=None if None in fs else sum(fs) / 2,
                ratio=None if None in fs else max(fs) / min(fs))


def in_band(b):
    return b["centre"] is not None and BAND[0] <= b["centre"] <= BAND[1]


def passes(b):
    return (in_band(b) and b["device_ratio"] >= R_CLEAR and b["tank_c_ratio"] >= R_ROW2
            and b["ratio"] >= ts.RATIO_MIN and b["loaded_q"] >= Q_ROW5_MIN)


def required_share(ratio):
    """Minimum tunable share at Cmax for the constant-L tank ratio."""
    return (1 - 1 / R_ROW2) / (1 - 1 / ratio) if ratio > 1 else None


def allowed_share(q, q_l):
    """Largest tunable share allowed by row 5 at this bias."""
    if 1 / q_l + 1 / q <= 1 / Q_ROW5_MIN:
        return 1.0
    return (1 / Q_ROW5_MIN - 1 / q_l - 1 / Q_FIXED) / (1 / q - 1 / Q_FIXED)


def screen_geometry(rec, dev, port, curves=CURVES):
    cells = {}
    missing = []
    freqs = port[0]
    i5 = freqs.index(FREQ)
    for corner in CORNERS:
        ends = [endpoint(rec, dev, corner, bias, freqs, curves) for bias in BIASES]
        for bias, y in zip(BIASES, ends):
            if y is None:
                missing.append([*corner, bias])
        if all(y is not None for y in ends):
            a, b = ends
            cells[corner] = ([y.imag for y in a], [y.imag for y in b], a[i5], b[i5])
    if missing:
        return dict(status="open: incomplete endpoints", missing=missing, witness=None)

    nominal = cells[NOMINAL]
    worst = min((c[2].imag / c[3].imag, *corner) for corner, c in cells.items())
    cases = {}
    witness = None
    for name, fixed in F_CASES.items():
        banks = [bank(port, nominal, n, fixed) for n in range(1, MAX_BANK + 1)]
        # Display the in-band bank closest to 5 GHz, else the minimum physical count.
        eligible = [b for b in banks if in_band(b)]
        cases[name] = min(eligible, key=lambda b: abs(b["centre"] - FREQ)) if eligible else banks[0]
        if name == "zero" or worst[0] < R_CLEAR or witness is not None:
            continue
        for b in banks:
            if passes(b):
                corners = {"/".join(k): bank(port, c, b["n_side"], fixed) for k, c in cells.items()}
                if all(passes(row) for row in corners.values()):
                    witness = dict(b, corners=corners)
                    break

    result = dict(status="passes the screen" if witness else "no qualifying bank in screen",
                  witness=witness, cases=cases, worst_ratio=worst,
                  cell_ff=[y.imag / (math.tau * FREQ) * 1e15 for y in nominal[2:]],
                  nominal_ratio=nominal[2].imag / nominal[3].imag)
    y_3p3, y_0 = nominal[2:]
    y_max = max((y_3p3, y_0), key=lambda y: y.imag)
    result["share_needed"] = required_share(max(y_3p3.imag, y_0.imag) / min(y_3p3.imag, y_0.imag))
    result["share_allowed"] = allowed_share(y_max.imag / y_max.real, port[2])
    if dev == "mos_small":
        best = None
        for ff in range(21):
            for n in range(1, MAX_BANK + 1):
                b = bank(port, nominal, n, ff * 1e-15)
                if in_band(b) and (best is None or b["ratio"] > best["ratio"]):
                    best = b
        result["best_sampled"] = best
    return result


def diode_bounds(rec, q_l):
    """Optimistic 5 GHz tuning and loss shares, using all nine nominal bias samples."""
    bounds = {}
    for dev in ("dasm", "dalg", "dpsm", "dplg"):
        rows = [rec.get((dev, *NOMINAL, v)) for v in (0., .3, .6, .9, 1.2, 1.8, 2.4, 3., 3.3)]
        if None in rows:
            bounds[dev] = dict(status="open: missing bias")
            continue
        caps = [r["c5"] for r in rows]
        ratio = max(caps) / min(caps)
        q = max(r["q5"] for r in rows)
        # Equation (1) in share form; >1 means even a fully tunable tank falls short.
        needed = required_share(ratio)
        allowed = allowed_share(q, q_l)
        bounds[dev] = dict(ratio=ratio, cmin_ff=min(caps) * 1e15, cmax_ff=max(caps) * 1e15,
                           q_best=q, share_needed=needed, share_allowed=allowed)
    return bounds


def build():
    rec = load_varactor()
    port = p11_port()
    geoms = {dev: screen_geometry(rec, dev, port) for dev in GEOM}
    probes = {}
    for name, g in PROBES.items():
        j, rsub, pj = junction(g)
        qj = q_j(j, rsub)
        j_parallel_ff = j * 1e15 / (1 + 1 / qj**2)
        probes[name] = dict(pj_um=pj * 1e6, j_ff=j * 1e15, q_j=qj,
                            core_min_needed_ff=[j_parallel_ff * (R_CLEAR - 1) / (ri - R_CLEAR)
                                                for ri in R_INT_EXAMPLES],
                            status="open: unmeasured core admittance")
    return dict(label="SCREENING ARITHMETIC, NOT EVIDENCE", q_l_5ghz=port[2], geoms=geoms,
                diodes=diode_bounds(rec, port[2]), probes=probes)


def reference_checks(res):
    cal = ts.calibrate()
    core = ts.CELL_BN_TANK_F
    v_hist = 8 * core[3.3] * 1e15
    return dict(label=res["label"],
                small_cell_effective_ff={"vctrl3p3": cal[3.3] * 1e15, "vctrl0": cal[0.0] * 1e15},
                small_cell_ratio_tank_calibrated=cal[3.3] / cal[0.0],
                j_card_ff=junction(GEOM["mos_small"])[0] * 1e15,
                j_tank_implied_ff={str(v): (cal[v] - core[v]) * 1e15 for v in BIASES},
                historical_bank_cmax_ff=v_hist, f_allowed_at_clear_ff=0.227 * v_hist,
                substrate_bank_cmax_ff=8 * cal[3.3] * 1e15, baseline_mim_ff=MIM_BASE_F * 1e15,
                geoms=res["geoms"], probes=res["probes"], diodes=res["diodes"])


def fmt_table(res):
    lines = ["| cell | N/side | F (fF) | V(3.3)/V(0) (fF) | r at 5 GHz | "
             "centre (GHz) | fmax/fmin | Q at 5 GHz | result |", "|" + "---|" * 9]
    for dev, g in res["geoms"].items():
        if "missing" in g:
            lines.append(f"| {dev} | | | | | | | | {g['status']} |")
            continue
        display = [(b, "TT/+27 °C example") for b in g["cases"].values()]
        if g["witness"] is not None:
            display.append((g["witness"], "qualifying bank at all clearing corners"))
        for b, status in display:
            centre = "open" if b["centre"] is None else f"{b['centre']/1e9:.3f}"
            ratio = "open" if b["ratio"] is None else f"{b['ratio']:.4f}"
            lines.append(f"| {dev} | {b['n_side']} | {b['fixed_ff']:.2f} | "
                         f"{b['v_3p3_ff']:.2f}/{b['v_0_ff']:.2f} | {b['device_ratio']:.4f} | "
                         f"{centre} | {ratio} | {b['loaded_q']:.2f} | {status} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--table", action="store_true")
    mode.add_argument("--selfcheck", action="store_true")
    args = parser.parse_args()
    res = build()
    if args.table:
        print(fmt_table(res), end="\n\n")
    else:
        res = reference_checks(res)
    print(json.dumps(res, indent=1, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
