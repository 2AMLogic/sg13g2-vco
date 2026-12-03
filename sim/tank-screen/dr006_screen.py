#!/usr/bin/env python3
"""dr006_screen.py -- arithmetic candidate screen for the DR-006 amendment
(issue #534, operator ruling r24-vco-dr006).

    dr006_screen.py --table        print the candidate screen (markdown + JSON)
    dr006_screen.py --selfcheck    print the known-answer reference checks (JSON)

SCREENING ARITHMETIC, NOT EVIDENCE.  Nothing here is a simulation or a graded
result.  Every input is a committed record or a committed PDK model card; the
script only does the algebra the amendment writes out, so a reviewer can
re-derive each cell of its table.  It writes nothing.

METHOD.  Oscillator coordinates throughout (Cmax at Vctrl = 3.3 V, Cmin at
Vctrl = 0; DR-006 "Notation").
  * Intrinsic MOS core, bn tied to the well: sim/varactor-characterization/
    records/20260909-231619-de50891.csv, c_5ghz_f / q_5ghz (1 GHz C where the
    5 GHz extraction is loss-dominated, Q5 < 10; for a series R-C Ceff/C is
    Q^2/(1+Q^2), so a Q of 2.7 reads 12 % low).
  * Well-to-substrate junction, bn = substrate: the PDK `dsubw` card and the
    `sg13_hv_svaricap` area/pj/rsubw expressions copied verbatim into every
    committed bn-substrate deck (sim/bn-substrate-tank/records/*/decks/*.spice)
    and sim/tools/svaricap_overlay.py.  The well sits on the tank node (3.3 V
    DC), so the junction sees a constant 3.3 V reverse bias whatever Vctrl is:
    J is a constant added to the cell.  Its zero-bias area term (cjo x area,
    area in m^2) is ~1e-26 F in these runs; the capacitance is the sidewall
    term, cjp x pj x (1 + 3.3/php)^-mjsw.  Checked against the tank-calibrated
    mos_small value (design/README.md: 18.99 - 10.46 / 14.07 - 5.57 fF).
  * r_eff = (Ccore_max + J) / (Ccore_min + J)  (DR-006 "What the junction does").
  * Row 2, constant L (DR-006 eq. 1): F <= V (1 - R/r) / (R - 1), R = 1.3225.
    Realised ratio with the EM-fitted p11 L(f): the self-consistent lumped
    solve of sim/tank-screen/tank_screen.py (f0_of), two inductors in series,
    C_diff = F + (N/2) x C_eff.
  * Row 5, DR-003's 1/Q ~ sum(share_i / Q_i) at 5 GHz with the shares taken at
    the Cmax end of the tank: inductor q_em (p11, 5 GHz), MOS core q_5ghz at
    the Cmax end, junction 1/(w rsubw J), fixed C 140 (DR-003's MIM figure).
    Q falls as the varactor share rises, so the share at which Q = 6 is the
    largest varactor share row 5 allows; row 2 needs at least 1/(1 + F_max/V).
  * Row 1: centre = arithmetic mean of the two endpoint f0 (design/README.md,
    "Candidate re-tune (#93)"), in 4.5-5.5 GHz.

LIMITS.  Lumped LC; no HBT pair loading; cell scaling assumed (the record's
mos_xlarge evidence covers 4x mos_large only); small-signal, tt/27 C inputs
with the -40/+27 C and process spread of the record quoted as bounds; no
large-signal junction modulation; the ~5 fF parasitic part of F is the pre-#79
elaboration figure and is assumed unchanged and lossless; the rule reads about
30 % below the committed bench's phase-bandwidth Q for the 16-cell bank
(10.00 at 27 C), so it is the conservative side for the small cell.
"""
import argparse
import csv
import json
import math
import os
import sys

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
R_INT_MEASURED = (1.8769, 2.0783)                # min / max over the record, tt/27 C
CORNER_ORDER = ["tt", "ss", "sf", "fs", "ff"]
CLEAR_TEMPS = ("-40", "27")   # DR-006 Decision 1; +125 C neither clears nor fails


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


def load_varactor(path=VAR_CSV):
    rows = {}
    with open(path) as fh:
        for r in csv.DictReader(fh):
            if r["device_class"] != "mos" or r["status"] != "PASS":
                continue
            key = (r["device_key"], r["corner_label"], r["temp_c"], float(r["vctrl_v"]))
            rows[key] = dict(c1=float(r["c_1ghz_f"]), c5=float(r["c_5ghz_f"]),
                             q5=float(r["q_5ghz"]))
    return rows


def core_c_at(rec, dev, corner, temp, vrec):
    """Intrinsic core C at record axis vctrl_v = vrec: the 5 GHz value when the
    5 GHz extraction is not loss-dominated (Q5 >= 10), else the 1 GHz value."""
    r = rec[(DEV_KEY[dev], corner, temp, vrec)]
    return (r["c5"], "5 GHz") if r["q5"] >= 10.0 else (r["c1"], "1 GHz")


def eff_cell(rec, dev, g, corner="tt", temp="27"):
    """Effective cell at bn = substrate: intrinsic core + junction, oscillator
    coordinates (cmax at Vctrl = 3.3 V, cmin at Vctrl = 0).  qcore is the 5 GHz
    Q of the Cmax end, the row-5 quantity."""
    j = g.get("units", 1) * junction(g)[0]
    cmax, basis = core_c_at(rec, dev, corner, temp, 0.0)   # Vctrl = 3.3 V
    cmin, _ = core_c_at(rec, dev, corner, temp, 3.3)       # Vctrl = 0 V
    return dict(cmax=cmax + j, cmin=cmin + j, j=j, ccore_max=cmax, ccore_min=cmin,
                qcore_max=rec[(DEV_KEY[dev], corner, temp, 0.0)]["q5"], basis=basis)


def r_eff(cell):
    return cell["cmax"] / cell["cmin"]


def f_max_const_l(r, R=R_ROW2):
    """DR-006 eq. (1) as F/V: largest fixed-C fraction at capacitance ratio r
    (-1 if r <= R)."""
    if r <= R:
        return -1.0
    return (1.0 - R / r) / (R - 1.0)


def share_needed_row2(r, R=R_ROW2):
    """Varactor share of the tank capacitance at the Cmax end that eq. (1)
    allows: 1 / (1 + F_max/V)."""
    fm = f_max_const_l(r, R)
    return float("inf") if fm < 0 else 1.0 / (1.0 + fm)


def loaded_q_share(s_var, cell, qj, q_l):
    """Loaded Q at 5 GHz when the varactor (core + junction) is the share
    `s_var` of the tank capacitance at the Cmax end and the rest is fixed C."""
    f_core = cell["ccore_max"] / cell["cmax"]
    s_core, s_j = s_var * f_core, s_var * (1.0 - f_core)
    inv = 1.0 / q_l + s_core / cell["qcore_max"] + s_j / qj + (1.0 - s_var) / Q_FIXED
    return 1.0 / inv, dict(core=s_core, junction=s_j, fixed=1.0 - s_var)


def share_for_q(q_target, cell, qj, q_l):
    """Varactor share at which the loaded Q equals q_target.  Closed form of
    loaded_q_share; Q falls monotonically with the share."""
    f_core = cell["ccore_max"] / cell["cmax"]
    a = f_core / cell["qcore_max"] + (1.0 - f_core) / qj - 1.0 / Q_FIXED
    return (1.0 / q_target - 1.0 / q_l - 1.0 / Q_FIXED) / a


def bank(curve, n_side, f_fixed, cell):
    """Endpoint f0, centre, realised and constant-L ratios, and the varactor
    share at the Cmax end, of an N/side bank."""
    c_hi = f_fixed + n_side / 2.0 * cell["cmin"]   # Vctrl = 0   -> f_max
    c_lo = f_fixed + n_side / 2.0 * cell["cmax"]   # Vctrl = 3.3 -> f_min
    fa, fb = ts.f0_of(curve, c_hi), ts.f0_of(curve, c_lo)
    if fa is None or fb is None:
        return None
    return dict(f_hi=fa, f_lo=fb, centre=0.5 * (fa + fb), ratio=fa / fb,
                const_l=math.sqrt(c_lo / c_hi), n_side=n_side, f_fixed=f_fixed,
                v=n_side / 2.0 * cell["cmax"], v_min=n_side / 2.0 * cell["cmin"],
                s_var=n_side / 2.0 * cell["cmax"] / c_lo)


def row1_banks(curve, f_fixed, cell, n_min=1, n_max=400):
    return [b for n in range(n_min, n_max + 1)
            for b in [bank(curve, n, f_fixed, cell)]
            if b and BAND[0] <= b["centre"] <= BAND[1]]


def best_in_band(curve, f_fixed, cell):
    """The in-band bank whose centre is nearest 5.0 GHz (ties: the smaller N)."""
    bs = row1_banks(curve, f_fixed, cell)
    return min(bs, key=lambda b: (abs(b["centre"] - 5e9), b["n_side"])) if bs else None


def max_realised_ratio_in_band(curve, cell):
    """Largest realised f_hi/f_lo over every integer bank centred in row 1, and
    the largest over F = 0 .. 20 fF in 1 fF steps (the F axis is swept because
    the best N moves with F)."""
    out = (0.0, None, None)
    for step in range(0, 21):
        for b in row1_banks(curve, step * 1e-15, cell):
            if b["ratio"] > out[0]:
                out = (b["ratio"], b["n_side"], step * 1e-15)
    return out


def worst_corners(rec, dev, g):
    """(min r_eff, its corner) and (min core Q5, its corner) over the required
    clearing corners (-40 and +27 C, five MOS sections)."""
    rs, qs = [], []
    for c in CORNER_ORDER:
        for t in CLEAR_TEMPS:
            if (DEV_KEY[dev], c, t, 0.0) not in rec:
                continue
            rs.append((r_eff(eff_cell(rec, dev, g, c, t)), c, t))
            qs.append((rec[(DEV_KEY[dev], c, t, 0.0)]["q5"], c, t))
    return min(rs), min(qs)


def q_l_5ghz():
    """p11 raw-EM Q at 5 GHz: the row-5 ratification basis (DR-003 §Row 5)."""
    with open(ts.EM_CSV) as fh:
        rows = [r for r in csv.DictReader(fh) if r["geometry"] == "p11"]
    return min(float(r["q_em"]) for r in rows if abs(float(r["f_hz"]) - 5e9) < 1e7)


def verdict(dev, g):
    """Screen verdict for one of the four record geometries."""
    r = g["r_eff"]
    ratio_ok = g["r_eff_worst"][0] >= R_CLEAR
    share_ok = g["share_allowed_row5"] >= g["share_needed_row2"]
    centre_ok = any(c is not None for c in g["cases"].values())
    row2_ok = g["max_realised_ratio_in_band"][0] >= 1.15
    fails = [n for n, ok in (("device ratio", ratio_ok), ("row 5 Q", share_ok),
                             ("row 1 centre", centre_ok), ("row 2, p11 L(f)", row2_ok))
             if not ok]
    return dict(device_ratio=ratio_ok, row5=share_ok, row1_centre=centre_ok,
                row2_realised=row2_ok, fails=fails,
                status="ruled out" if fails else "passes the screen")


def build():
    rec = load_varactor()
    p11 = ts.load_inductors()["p11"]
    q_l = q_l_5ghz()
    f_floor = ts.mim_c(MIM_MIN_SIDE_M) + F_PAR_F
    f_base = MIM_BASE_F + F_PAR_F
    f_cases = (("none", 0.0), ("floor", f_floor), ("baseline", f_base))

    geoms = {}
    for dev, g in GEOM.items():
        j_u, rsub_u, pj = junction(g)
        cell = eff_cell(rec, dev, g)
        qj = q_j(j_u, rsub_u)
        wr, wq = worst_corners(rec, dev, g)
        r = r_eff(cell)
        cases = {}
        for name, ff in f_cases:
            b = best_in_band(p11, ff, cell)
            cases[name] = None if b is None else dict(
                n_side=b["n_side"], f_fixed=b["f_fixed"], v=b["v"], v_min=b["v_min"],
                f_hi=b["f_hi"], f_lo=b["f_lo"], centre=b["centre"], ratio=b["ratio"],
                const_l=b["const_l"], s_var=b["s_var"],
                loaded_q=loaded_q_share(b["s_var"], cell, qj, q_l)[0],
                f_max_const_l=b["v"] * f_max_const_l(r))
        geoms[dev] = dict(
            geometry=dict(w_um=g["w"] * 1e6, l_um=g["l"] * 1e6, Nx=g["Nx"], Ny=g["Ny"],
                          units=g.get("units", 1)),
            pj_um=pj * 1e6, j_ff=j_u * 1e15 * g.get("units", 1),
            rsubw_ohm=rsub_u / g.get("units", 1), q_j=qj,
            ccore_max_ff=cell["ccore_max"] * 1e15, ccore_min_ff=cell["ccore_min"] * 1e15,
            ccore_min_over_pj=cell["ccore_min"] * 1e15 / (pj * 1e6),
            c_eff_max_ff=cell["cmax"] * 1e15, c_eff_min_ff=cell["cmin"] * 1e15,
            basis=cell["basis"], r_eff=r, r_eff_worst=wr, q5_max_end=cell["qcore_max"],
            q5_worst=wq, f_max_over_v=f_max_const_l(r),
            share_needed_row2=share_needed_row2(r),
            share_allowed_row5=share_for_q(Q_ROW5_MIN, cell, qj, q_l),
            q_full_bank=loaded_q_share(1.0, cell, qj, q_l)[0],
            max_realised_ratio_in_band=max_realised_ratio_in_band(p11, cell),
            cases=cases)
        geoms[dev]["verdict"] = verdict(dev, geoms[dev])

    probes = {}
    for name, g in PROBES.items():
        j_u, rsub_u, pj = junction(g)
        j_ff = j_u * 1e15
        need = {("%.4f" % ri): j_ff * 0.427 / (ri - R_CLEAR) for ri in R_INT_MEASURED}
        probes[name] = dict(
            geometry=dict(w_um=g["w"] * 1e6, l_um=g["l"] * 1e6, Nx=g["Nx"], Ny=g["Ny"]),
            pj_um=pj * 1e6, j_ff=j_ff, rsubw_ohm=rsub_u, q_j=q_j(j_u, rsub_u),
            ccore_min_needed_ff=need,
            ccore_min_area_scaled_ff=geoms["mos_small"]["ccore_min_ff"] *
            g["w"] * g["l"] * g["Nx"] / (GEOM["mos_small"]["w"] * GEOM["mos_small"]["l"]),
            status="unqualified: intrinsic C(V) and Q at 5 GHz not in any record")
    return dict(label="SCREENING ARITHMETIC, NOT EVIDENCE", q_l_5ghz=q_l,
                c_tot_5ghz_ff=ts.c_diff_for(p11, 5e9) * 1e15,
                f_floor_ff=f_floor * 1e15, f_baseline_ff=f_base * 1e15,
                mim_min_ff=ts.mim_c(MIM_MIN_SIDE_M) * 1e15, f_par_ff=F_PAR_F * 1e15,
                r_row2=R_ROW2, r_clear=R_CLEAR, window=dict(
                    ccore_min_over_pj_needed_ff_per_um={
                        "%.4f" % ri: (CJP * 1e-6 * (1.0 + WELL_BIAS_V / PHP) ** (-MJSW)) * 1e15
                        * 0.427 / (ri - R_CLEAR) for ri in R_INT_MEASURED},
                    q_core_min=Q_ROW5_MIN),
                geoms=geoms, probes=probes)


def reference_checks():
    """The two reference checks of issue #534's test plan, the card-vs-tank
    cross-check of J on mos_small, and the per-geometry verdicts."""
    rec = load_varactor()
    cal = ts.calibrate()                       # per-cell effective C, Vctrl 0 / 3.3 V
    c_hi, c_lo = cal[0.0], cal[3.3]
    small = eff_cell(rec, "mos_small", GEOM["mos_small"])
    cc_max = rec[("small", "tt", "27", 0.0)]["c5"]
    cc_min = rec[("small", "tt", "27", 3.3)]["c5"]
    v_hist = 8 * cc_max
    res = build()
    return dict(
        label="SCREENING ARITHMETIC, NOT EVIDENCE",
        small_cell_effective_ff=dict(vctrl3p3=c_lo * 1e15, vctrl0=c_hi * 1e15),
        small_cell_ratio_tank_calibrated=c_lo / c_hi,
        small_cell_ratio_card=r_eff(small),
        j_tank_implied_ff=dict(vctrl3p3=(c_lo - cc_max) * 1e15, vctrl0=(c_hi - cc_min) * 1e15),
        j_card_ff=small["j"] * 1e15,
        historical_bank_cmax_ff=v_hist * 1e15,
        f_allowed_at_clear_ff=0.227 * v_hist * 1e15,
        baseline_mim_ff=MIM_BASE_F * 1e15,
        verdicts={d: g["verdict"]["status"] for d, g in res["geoms"].items()},
        fails={d: g["verdict"]["fails"] for d, g in res["geoms"].items()},
        max_realised_ratio_in_band={d: g["max_realised_ratio_in_band"][0]
                                    for d, g in res["geoms"].items()})


def f2(x):
    return "none" if x is None else "%.2f" % x


def fmt_table(res):
    head = ("| candidate | w, l, Nx (um, um) | J (fF) | C_eff max/min (fF) | r_eff tt/27 C "
            "| r_eff worst (-40/+27 C) | Q_core 5 GHz (Cmax end) | F_max/V eq. (1) | "
            "share row 2 needs / row 5 allows | row-1 bank, F assumed | V / V_min (fF) | "
            "centre (GHz) | ratio const-L / p11 L(f) | loaded Q 5 GHz | status |")
    L = [head, "|" + "---|" * 15]
    for dev, g in res["geoms"].items():
        geo = g["geometry"]
        first = True
        for name, c in g["cases"].items():
            L.append("| %s | %.2f, %.2f, %d%s | %s | %s | %.4f | %.4f (%s, %s C) | %.2f | %.4f | "
                     "%.1f %% / %.1f %% | %s | %s | %s | %s | %s | %s |" % (
                         dev if first else "", geo["w_um"], geo["l_um"], geo["Nx"],
                         " x%d" % geo["units"] if geo["units"] > 1 else "",
                         "%.3f" % g["j_ff"] if first else "",
                         "%.2f / %.2f" % (g["c_eff_max_ff"], g["c_eff_min_ff"]) if first else "",
                         g["r_eff"], g["r_eff_worst"][0], g["r_eff_worst"][1], g["r_eff_worst"][2],
                         g["q5_max_end"], g["f_max_over_v"],
                         100 * g["share_needed_row2"], 100 * g["share_allowed_row5"],
                         "N = %d/side, F = %s fF" % (c["n_side"], f2(c["f_fixed"] * 1e15))
                         if c else "no N >= 1 in 4.5-5.5 GHz",
                         "%.2f / %.2f" % (c["v"] * 1e15, c["v_min"] * 1e15) if c else "",
                         "%.3f" % (c["centre"] / 1e9) if c else "",
                         "%.4f / %.4f" % (c["const_l"], c["ratio"]) if c else "",
                         "%.2f" % c["loaded_q"] if c else "",
                         g["verdict"]["status"] + " (" + ", ".join(g["verdict"]["fails"]) + ")"
                         if first else ""))
            first = False
    L.append("")
    L.append("Best realised ratio over all in-band banks and F = 0..20 fF, p11 L(f): " + ", ".join(
        "%s %.4f (N = %s/side, F = %s fF)" % (d, g["max_realised_ratio_in_band"][0],
                                             g["max_realised_ratio_in_band"][1] or "none",
                                             f2(g["max_realised_ratio_in_band"][2] * 1e15)
                                             if g["max_realised_ratio_in_band"][2] is not None else "-")
        for d, g in res["geoms"].items()))
    L.append("")
    L.append("| unqualified probe | w, l, Nx (um, um) | pj (um) | J (fF) | Q_J | C_core,min needed "
             "for r_eff >= 1.427 (fF), r_int = %.4f / %.4f | C_core,min if C scaled with gate area "
             "(fF; an estimate, not a record) | status |" % R_INT_MEASURED)
    L.append("|" + "---|" * 9)
    for name, p in res["probes"].items():
        geo = p["geometry"]
        need = p["ccore_min_needed_ff"]
        L.append("| %s | %.2f, %.2f, %d | %.2f | %.3f | %.2f | %.2f / %.2f | %.2f | %s |" % (
            name, geo["w_um"], geo["l_um"], geo["Nx"], p["pj_um"], p["j_ff"], p["q_j"],
            need["%.4f" % R_INT_MEASURED[0]], need["%.4f" % R_INT_MEASURED[1]],
            p["ccore_min_area_scaled_ff"], p["status"]))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck == a.table:
        ap.error("pass exactly one of --table / --selfcheck")
    if a.selfcheck:
        out = reference_checks()
    else:
        out = build()
        print(fmt_table(out))
        print()
    print(json.dumps(out, indent=1, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
