#!/usr/bin/env python3
"""Reduce the DR-006 device bench (issue #637): the klt reports of a record to CSV tables and a summary.

    reduce_bench.py RECORD_DIR

writes admittance.csv, junction.csv, endpoints.csv, known-answer.csv, missing.csv, control-comparison.csv,
report-integrity.csv and summary.md into RECORD_DIR, the directory run_bench.sh collected: reports/<request>.json
for each request (substrate-a and substrate-b, the substrate-connected deck's bias axis in two jobs; tied), as the
fleet returned them; decks/<request>.spice, the netlists the reports name, by sha256; and
decks/svar_overlay.spice, the deck-local varactor. Every number is read from those files; the only restated
things are algebra and the two committed references named below.

Admittance. Each unit drove 1 A AC into h_<cell>, so Z = vr + j vi (two `.meas` scalars), Y = 1 / Z,
G = Re Y, B = Im Y, C = B / (2 pi f), Q = |B| / G: sim/varactor-characterization's impedance method.

Oscillator Vctrl. Substrate-connected: the gates are on the source, so Vctrl = the source value. Well-tied: the
well and bn are on the source, so Vctrl = 3.3 - the source value (DR-006, "What the junction does to the ratio").

Junction. J(Vctrl) = C_sub(Vctrl) - C_tied(source = 3.3 - Vctrl): the two connections paired by device state
(#483), never at equal source voltage. G_J is the same difference of G. For comparison, the card's own figures are
computed from the deck's instance line and the overlaid card's text: J = cjp * pj * (1 + 3.3 / php)^(-mjsw), and
Im(Y_J) / w of that J in series with rsubw at 5 GHz, the form the measurement sees. Both are card calculations,
not measurements.

Threshold. r_eff = C_sub(Vctrl = 3.3 V) / C_sub(Vctrl = 0 V) at 5 GHz: the directed ratio, not max over min. A cell
meets DR-006's device threshold when r_eff >= the screen's R_CLEAR (1.427). One missing or non-finite datum makes
the cell `open`, whatever the other points say: missing data is neither a pass nor a fail.

Known answer. The reference network (Rref, Lref, Cref parsed from the deck) has
Z(w) = (R + jwL) / (1 - w^2 L C + jw R C) in closed form. Each unit's measured Y is checked against 1 / Z(w) at
every measured frequency to TOL, as a percentage of |Y|.

Controls. The well-tied `small` against the committed record TIED_RECORD (mos_tt, 27 C, the same source voltages
and frequencies); the substrate-connected `small` at 5 GHz against DR-006's card figures for it.

Local pre-flight probe. If the record carries local-probe/{substrate,tied}.json (run_bench.sh `probe`: two
one-unit requests on this host's engine, one bias each), their tables go under local-probe/ and a section of
summary.md says what they are. Nothing in the verdict tables reads them.

Exit 0 when every point is present and finite and the known answer holds; 1 otherwise, after writing everything:
failures are listed in missing.csv and known-answer.csv, never dropped.
"""
import ast
import csv
import hashlib
import json
import math
import os
import re
import sys
from importlib import util as importlib_util

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SCREEN = os.path.join(SIM, "tank-screen", "dr006_screen.py")
TIED_RECORD = os.path.join(SIM, "varactor-characterization", "records", "20260909-231619-de50891.csv")
RAIL_V = 3.3
F_EVAL_HZ = 5e9
COMMITTED_FREQS = (1e9, 5e9, 10e9, 20e9)
COMMITTED_BIASES = (0.0, 0.3, 0.6, 0.9, 1.2, 1.8, 2.4, 3.0, 3.3)
TOL = 0.1   # per cent: the committed method check's tolerance
# DR-006 "Recorded geometries", small row, TT/+27 C: card-based per-cell fF at 3.3 V / 0 V, and their ratio.
DR006_SMALL_FF = (18.81, 13.93)
DR006_SMALL_RATIO = 1.3506
HIGH, LOW = 3.3, 0.0    # oscillator Vctrl endpoints: the Cmax end and the Cmin end
REF = "ref"
PROBE = "local-probe"  # where run_bench.sh puts the two one-unit requests run on this host before a submit
ADMITTANCE_HEADER = ["connection", "cell", "source_v", "vctrl_v", "f_hz", "z_re_ohm", "z_im_ohm", "g_s", "b_s", "c_f", "q",
                     "status"]
JUNCTION_HEADER = ["cell", "vctrl_v", "tied_source_v", "c_sub_f", "q_sub", "c_tied_f", "q_tied", "j_f", "g_j_s", "j_ff",
                   "q_j", "card_j_ff", "card_j_eff_5ghz_ff", "status"]
KNOWN_HEADER = ["connection", "source_v", "vctrl_v", "f_ghz", "z_re_ohm", "z_im_ohm", "g_s", "b_s", "g_closed_form_s",
                "b_closed_form_s", "g_err_pct_of_y", "b_err_pct_of_y", "tol_pct"]


def gen_module():
    spec = importlib_util.spec_from_file_location("gen_requests", os.path.join(HERE, "gen_requests.py"))
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GEN = gen_module()
CELLS = [c[0] for c in GEN.CELLS]
FREQS = GEN.FREQS_HZ
TAG = {f: GEN.ftag(f) for f in FREQS}
CONNECTIONS = tuple(GEN.CONNECTIONS)
REQUESTS = tuple(GEN.REQUESTS)            # (request name, connection, its biases): the substrate axis is two requests
NAMES = [r[0] for r in REQUESTS]
SUBSTRATE, TIED = CONNECTIONS


def read(path):
    with open(path) as f:
        return f.read()


def log(message):
    print(message)


def r_clear():
    """DR-006's device threshold as the screen states it (R_CLEAR), read from the screen's source."""
    for node in ast.parse(read(SCREEN)).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "R_CLEAR":
            return ast.literal_eval(node.value)
    sys.exit("reduce_bench.py: R_CLEAR not found in %s" % SCREEN)


def ghz(f):
    return "%.2f" % (f / 1e9)


def fmt(x, form="%.6e"):
    """A number in the given printf form; blank for None and NaN; a string passes through."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    return x if isinstance(x, str) else form % x


def ff(x):
    return "open" if x is None else "%.4f" % (x * 1e15)


def finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def number(s):
    """A card value such as `100f`, `1n`, `2`, `3.74e-6`, in SI units."""
    m = re.fullmatch(r"([0-9.]+(?:[eE][-+]?[0-9]+)?)([a-zA-Z]*)", s.strip())
    if not m:
        sys.exit("reduce_bench.py: not a card value: %r" % s)
    scale = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9, "": 1.0}
    return float(m.group(1)) * scale[m.group(2).lower()]


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read_decks(record):
    """The record's deck files by request name (each substrate request carries the same deck), plus the overlay."""
    decks = {}
    for name in NAMES + ["svar_overlay"]:
        path = os.path.join(record, "decks", name + ".spice")
        if not os.path.isfile(path):
            sys.exit("reduce_bench.py: %s is missing from the record" % path)
        decks[name] = read(path)
    if decks["substrate-a"] != decks["substrate-b"]:
        sys.exit("reduce_bench.py: the two substrate-connected requests did not run the same deck")
    return decks


def deck_of(decks, connection):
    return decks[next(n for n, c, _ in REQUESTS if c == connection)]


def instances(deck):
    """{cell: instance line} of a deck."""
    return {line.split()[0][len("Xdut_"):]: line for line in deck.split("\n") if line.startswith("Xdut_")}


def card_junction(instance, card):
    """(J, Im(Y_J) / w at F_EVAL_HZ) of one cell from the card's own text: J in series with rsubw, at 3.3 V."""
    w_m = number(re.search(r"\bw=(\S+)", instance).group(1))
    l_m = number(re.search(r"\bl=(\S+)", instance).group(1))
    nx = int(re.search(r"\bNx=(\d+)", instance).group(1))
    cjp, php, mjsw = (number(re.search(r"\b%s\s*=\s*(\S+)" % k, card).group(1)) for k in ("cjp", "php", "mjsw"))
    pj = 2 * (nx * (0.38e-6 + l_m) + 1.11e-6 + (w_m + 0.97e-6))
    j = cjp * pj * (1 + RAIL_V / php) ** (-mjsw)
    rsubw = (0.2596 / math.sqrt(nx ** 0.6952)) / (w_m + 0.0009212)
    yj = 1 / (rsubw + 1 / (1j * 2 * math.pi * F_EVAL_HZ * j))
    return j, yj.imag / (2 * math.pi * F_EVAL_HZ)


def reference_network(deck):
    """R, L, C of the reference network, parsed out of the deck the report ran."""
    vals = []
    for name in ("Rref", "Lref", "Cref"):
        m = re.search(r"(?m)^%s \S+ \S+ (\S+)$" % name, deck)
        if not m:
            sys.exit("reduce_bench.py: no %s card in the deck" % name)
        vals.append(number(m.group(1)))
    return vals


def z_reference(f, R, L, C):
    w = 2 * math.pi * f
    return (R + 1j * w * L) / ((1 - w * w * L * C) + 1j * w * R * C)


def vctrl_of(connection, source):
    """Oscillator Vctrl of one connection's source value, rounded so it can key a lookup."""
    return source if connection == SUBSTRATE else round(RAIL_V - source, 6)


def read_report(record, name, where="reports"):
    """One request's klt report (the fleet's under reports/, a local probe's under local-probe/), or None."""
    path = os.path.join(record, where, name + ".json")
    if not os.path.isfile(path):
        return None
    with open(path) as f:
        return json.load(f)


def integrity_rows(record, reports):
    """What each report says it ran, against the record's own deck files."""
    rows = []
    for name, connection, _ in REQUESTS:
        report = reports[name]
        if report is None:
            rows.append([name, connection, "", "", "", "no report", "", "", "", "", ""])
            continue
        env = report.get("environment", {})
        body = env.get("netlist_sha256")
        closure = [m.get("sha256") for m in env.get("netlist_closure", [])]
        others = [s for s in closure if s != body]
        overlay = others[0] if len(others) == 1 else None
        for file, in_report in (("%s.spice" % name, body), ("svar_overlay.spice", overlay)):
            on_disk = sha256(os.path.join(record, "decks", file))
            rows.append([name, connection, file, in_report or "", on_disk, "match" if in_report == on_disk else "MISMATCH",
                         report.get("status", ""), report.get("passed", ""), report.get("failed", ""),
                         report.get("errored", ""), report.get("corner_count", "")])
    return rows


def geometries(deck):
    return sorted(tuple(re.findall(r"\b(?:w|l|Nx)=\S+", line)) for line in instances(deck).values())


def collect(decks, reports, where="reports", biases=None):
    """The admittance of every present point, the known-answer rows and the list of missing points."""
    points, known, missing = {}, [], []
    for name, connection, sweep in REQUESTS:
        report = reports[name]
        if report is None:
            missing.append([name, "", "", "", "", "report missing: no %s/%s.json" % (where, name)])
            continue
        R, L, C = reference_network(decks[name])
        corners = {round(float(c["supply_v"]["vct"]), 6): c for c in report.get("corners", [])}
        for source in sweep if biases is None else [b for b in biases if b in sweep]:
            vctrl = vctrl_of(connection, source)
            corner = corners.get(round(source, 6))
            if corner is None:
                missing.append([name, "", source, vctrl, "", "unit not in the report"])
                continue
            values = {}
            for m in corner.get("measurements", []):
                if corner.get("status") != "pass":
                    values[m["name"]] = (None, "unit %s" % corner.get("status"))
                elif m.get("status") != "pass" or not finite(m.get("value")):
                    values[m["name"]] = (None, "measurement %s %s" % (m["name"], m.get("status")))
                else:
                    values[m["name"]] = (float(m["value"]), None)
            for key in CELLS + [REF]:
                for f in FREQS:
                    (zre, why_re), (zim, why_im) = (values.get("z%s_%s_%s" % (p, key, TAG[f]), (None, "not returned"))
                                                    for p in ("re", "im"))
                    if zre is None or zim is None:
                        missing.append([name, key, source, vctrl, ghz(f),
                                        "; ".join(w for w in (why_re, why_im) if w)])
                        continue
                    y = 1 / complex(zre, zim)
                    g, b = y.real, y.imag
                    points[(connection, key, source, f)] = (zre, zim, g, b, b / (2 * math.pi * f), abs(b) / g)
                    if key == REF:
                        ycf = 1 / z_reference(f, R, L, C)
                        scale = abs(ycf)
                        known.append([connection, source, vctrl, ghz(f), zre, zim, g, b, ycf.real, ycf.imag,
                                      abs(g - ycf.real) / scale * 100, abs(b - ycf.imag) / scale * 100, TOL])
    return points, known, missing


def junction_table(points, inst, card, vctrls=None):
    """J(Vctrl) at F_EVAL_HZ for every cell, over the oscillator Vctrl values named (the sweep by default)."""
    rows = []
    for key in CELLS:
        j_card, j_eff = card_junction(inst[key], card)
        for vctrl in GEN.BIASES if vctrls is None else vctrls:
            sub, tied = (points.get((SUBSTRATE, key, vctrl, F_EVAL_HZ)),
                         points.get((TIED, key, vctrl_of(TIED, vctrl), F_EVAL_HZ)))
            row = [key, vctrl, vctrl_of(TIED, vctrl), fmt(j_card * 1e15, "%.4f"), fmt(j_eff * 1e15, "%.4f")]
            if sub is None or tied is None:
                rows.append(row[:3] + [""] * 9 + row[3:] + ["open"])
                continue
            j, gj = sub[4] - tied[4], sub[2] - tied[2]
            rows.append(row[:3] + [sub[4], sub[5], tied[4], tied[5], j, gj, fmt(j * 1e15, "%.4f"),
                                   2 * math.pi * F_EVAL_HZ * j / gj if gj > 0 else float("nan")] + row[3:] + ["pass"])
    return rows


def endpoints_table(points, junction, missing, clear):
    rows = []
    for key in CELLS:
        hi, lo = points.get((SUBSTRATE, key, HIGH, F_EVAL_HZ)), points.get((SUBSTRATE, key, LOW, F_EVAL_HZ))
        thi, tlo = points.get((TIED, key, 0.0, F_EVAL_HZ)), points.get((TIED, key, RAIL_V, F_EVAL_HZ))
        gaps = [m for m in missing if m[1] in ("", key)]
        r_eff = hi[4] / lo[4] if hi and lo else None
        verdict = "open" if gaps else ("meets" if r_eff >= clear else "misses")
        rows.append([key, hi and hi[4], lo and lo[4], r_eff, thi and thi[4], tlo and tlo[4],
                     thi and tlo and thi[4] / tlo[4], hi and hi[5], lo and lo[5], hi and hi[2], lo and lo[2],
                     verdict, len(gaps)])
    return rows


def control_comparison(points):
    """The control cell against its two committed references."""
    rows = []
    with open(TIED_RECORD) as f:
        ref = {(float(r["vctrl_v"]), f): r for r in csv.DictReader(f)
               if r["device_class"] == "mos" and r["device_key"] == "small" and r["corner_label"] == "tt"
               and r["temp_c"] == "27" for f in COMMITTED_FREQS}
    for source in COMMITTED_BIASES:
        for f in COMMITTED_FREQS:
            r, mine = ref.get((source, f)), points.get((TIED, "small", source, f))
            if r is None or mine is None:
                continue
            c_ref, q_ref = float(r["c_%dghz_f" % (f / 1e9)]), float(r["q_%dghz" % (f / 1e9)])
            rows.append(["well-tied small, source %.1f V" % source, ghz(f), mine[4], c_ref, (mine[4] / c_ref - 1) * 100,
                         mine[5], q_ref, (mine[5] / q_ref - 1) * 100, os.path.basename(TIED_RECORD)])
    for vctrl, c_ref in zip((HIGH, LOW), DR006_SMALL_FF):
        mine = points.get((SUBSTRATE, "small", vctrl, F_EVAL_HZ))
        if mine is not None:
            rows.append(["substrate-connected small, Vctrl %.1f V" % vctrl, ghz(F_EVAL_HZ), mine[4], c_ref * 1e-15,
                         (mine[4] / (c_ref * 1e-15) - 1) * 100, mine[5], "", "", "DR-006 card figure"])
    hi, lo = points.get((SUBSTRATE, "small", HIGH, F_EVAL_HZ)), points.get((SUBSTRATE, "small", LOW, F_EVAL_HZ))
    if hi and lo:
        r_eff = hi[4] / lo[4]
        rows.append(["substrate-connected small, r_eff", ghz(F_EVAL_HZ), r_eff, DR006_SMALL_RATIO,
                     (r_eff / DR006_SMALL_RATIO - 1) * 100, "", "", "", "DR-006 card figure"])
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def write_tables(record, points, junction, endpoints, known, missing, control, integrity, clear, probe_text=""):
    write_csv(os.path.join(record, "admittance.csv"), ADMITTANCE_HEADER,
              [[c, k, s, vctrl_of(c, s), f] + list(p) + ["pass"] for (c, k, s, f), p in sorted(points.items())])
    write_csv(os.path.join(record, "junction.csv"), JUNCTION_HEADER, junction)
    write_csv(os.path.join(record, "endpoints.csv"),
              ["cell", "c_sub_3p3_f", "c_sub_0_f", "r_eff", "c_tied_3p3_f", "c_tied_0_f", "r_int", "q_sub_3p3",
               "q_sub_0", "g_sub_3p3_s", "g_sub_0_s", "verdict", "missing_points"], endpoints)
    write_csv(os.path.join(record, "known-answer.csv"), KNOWN_HEADER, known)
    write_csv(os.path.join(record, "missing.csv"), ["request", "cell", "source_v", "vctrl_v", "f_ghz", "reason"], missing)
    write_csv(os.path.join(record, "control-comparison.csv"),
              ["what", "f_ghz", "c_this_f", "c_ref_f", "c_diff_pct", "q_this", "q_ref", "q_diff_pct", "reference"], control)
    write_csv(os.path.join(record, "report-integrity.csv"),
              ["request", "connection", "file", "sha256_in_report", "sha256_of_file", "check", "status", "passed",
               "failed", "errored", "corner_count"], integrity)
    with open(os.path.join(record, "summary.md"), "w") as f:
        f.write("| Cell | C_sub, 3.3 V (fF) | C_sub, 0 V (fF) | r_eff | Q_sub, 3.3 V | Q_sub, 0 V | G_sub, 3.3 V (uS) | "
                "G_sub, 0 V (uS) | Against r_eff >= %s |\n|---|---:|---:|---:|---:|---:|---:|---:|---|\n" % clear)
        for e in endpoints:
            f.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s%s |\n" % (
                e[0], ff(e[1]), ff(e[2]), fmt(e[3], "%.4f"), fmt(e[7], "%.2f"), fmt(e[8], "%.2f"), fmt(e[9] and e[9] * 1e6, "%.4f"),
                fmt(e[10] and e[10] * 1e6, "%.4f"), e[11], "" if not e[12] else " (%d missing)" % e[12]))
        f.write("\n| Cell | C_tied, 3.3 V (fF) | C_tied, 0 V (fF) | r_int | Card J (fF) | Card J, series R, 5 GHz (fF) | "
                "J, 3.3 V (fF) | J, 0 V (fF) | J over the sweep (fF) |\n|---|---:|---:|---:|---:|---:|---:|---:|---|\n")
        for e, key in zip(endpoints, CELLS):
            rows = [j for j in junction if j[0] == key and j[13] == "pass"]
            vals = [float(j[9]) for j in rows]
            by = {float(j[1]): j[9] for j in rows}
            f.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s |\n" % (
                key, ff(e[4]), ff(e[5]), fmt(e[6], "%.4f"), rows[0][11] if rows else "", rows[0][12] if rows else "",
                by.get(HIGH, "open"), by.get(LOW, "open"), "%.4f..%.4f" % (min(vals), max(vals)) if vals else "open"))
        worst = max([max(k[10], k[11]) for k in known], default=float("nan"))
        f.write("\nKnown-answer check: %d of %d reference points within %g %% of |Y|; worst %.4g %%.\n\n"
                % (sum(1 for k in known if max(k[10], k[11]) <= TOL), len(known), TOL, worst))
        f.write("Missing or failed points: %d.\n\n" % len(missing))
        f.write("| Control | f (GHz) | C, this run (F) | C, reference (F) | diff (%) | Q, this run | Q, reference | diff (%)"
                " | Reference |\n|---|---:|---:|---:|---:|---:|---:|---:|---|\n")
        for row in control:
            f.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s |\n" % (
                row[0], row[1], fmt(row[2]), fmt(row[3]), fmt(row[4], "%.3f"), fmt(row[5], "%.2f"), fmt(row[6], "%.2f"),
                fmt(row[7], "%.3f"), row[8]))
        f.write(probe_text)


PROBE_TEXT = """## Local pre-flight probe (this host's engine; not fleet evidence; nothing above uses it)

One unit per connection at source {sources} V (oscillator Vctrl {vctrls} V for the substrate-connected deck), run
with `klt sim --backend local` before the submit. Known answer: {good} of {total} reference points within {tol} % of |Y|.

| Cell | C_sub (fF) | Q_sub | C_tied (fF) | Q_tied | J (fF) | Card J, series R, 5 GHz (fF) |
|---|---:|---:|---:|---:|---:|---:|
"""


def probe(decks, record, inst, card):
    """Tables for the local pre-flight probe (local-probe/*.json), if the record carries one: two one-unit
    requests run on this host's engine before a fleet submit, evidence that the deck runs on the real model and
    never an input to the verdict tables. Returns the summary's section for it."""
    reports = {n: read_report(record, n, PROBE) for n in NAMES}
    if not any(reports.values()):
        return ""
    biases = sorted({round(float(c["supply_v"]["vct"]), 6) for r in reports.values() if r for c in r["corners"]})
    points, known, _ = collect(decks, reports, PROBE, biases)
    junction = [j for j in junction_table(points, inst, card, [vctrl_of(SUBSTRATE, b) for b in biases]) if j[13] == "pass"]
    out = os.path.join(record, PROBE)
    write_csv(os.path.join(out, "admittance.csv"), ADMITTANCE_HEADER,
              [[c, k, s, vctrl_of(c, s), f] + list(p) + ["pass"] for (c, k, s, f), p in sorted(points.items())])
    write_csv(os.path.join(out, "known-answer.csv"), KNOWN_HEADER, known)
    write_csv(os.path.join(out, "junction.csv"), JUNCTION_HEADER, junction)
    env = []
    for name, report in reports.items():
        if report is None:
            continue
        e = report.get("environment", {})
        build = e.get("engine_build") or {}
        env.append([name, (e.get("backend") or {}).get("resolved"), e.get("engine_host"), e.get("engine_version"),
                    build.get("binary_sha256"), e.get("netlist_sha256"),
                    "/".join(o.get("sha256") or "?" for o in e.get("osdi_preload", [])),
                    (report.get("provenance") or {}).get("klt_version")])
    write_csv(os.path.join(out, "provenance.csv"),
              ["request", "backend", "engine_host", "engine_version", "ngspice_binary_sha256", "netlist_sha256",
               "mosvar_osdi_sha256", "klt_version"], env)
    text = PROBE_TEXT.format(sources=", ".join("%g" % b for b in biases),
                             vctrls=", ".join("%g" % vctrl_of(SUBSTRATE, b) for b in biases),
                             good=sum(1 for k in known if max(k[10], k[11]) <= TOL), total=len(known), tol=TOL)
    for row in junction:
        text += "| %s | %.4f | %.2f | %.4f | %.2f | %s | %s |\n" % (
            row[0], row[3] * 1e15, row[4], row[5] * 1e15, row[6], row[9], row[12])
    return text


def main(record):
    clear = r_clear()
    decks = read_decks(record)
    inst = instances(deck_of(decks, SUBSTRATE))
    if sorted(inst) != sorted(CELLS) or geometries(deck_of(decks, TIED)) != geometries(deck_of(decks, SUBSTRATE)):
        sys.exit("reduce_bench.py: the two decks do not instantiate the same six cells")
    card = re.search(r"(?m)^\.model dsubw d .*$", decks["svar_overlay"]).group(0)
    reports = {n: read_report(record, n) for n in NAMES}
    points, known, missing = collect(decks, reports)
    junction = junction_table(points, inst, card)
    endpoints = endpoints_table(points, junction, missing, clear)
    control = control_comparison(points)
    write_tables(record, points, junction, endpoints, known, missing, control, integrity_rows(record, reports), clear,
                 probe(decks, record, inst, card))
    bad = [k for k in known if max(k[10], k[11]) > TOL]
    log("reduce_bench.py: %d admittance points, %d missing or failed, known answer %d of %d within %g %%"
        % (len(points), len(missing), len(known) - len(bad), len(known), TOL))
    return 1 if missing or bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
