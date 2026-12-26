#!/usr/bin/env python3
"""Reduce the DR-006 device bench (issue #637): the klt reports of a record to CSV tables and a summary.

    reduce_bench.py RECORD_DIR [--probe-dir WORKDIR/probe]

writes admittance.csv, junction.csv, endpoints.csv, known-answer.csv, missing.csv, control-comparison.csv,
report-integrity.csv and summary.md into RECORD_DIR, the directory run_bench.sh collected: reports/<request>.json
for each request (substrate-a and substrate-b, the substrate-connected deck's bias axis in two jobs; tied), as the
fleet returned them, with the submitted jobs in fleet/set-manifest.json; decks/request-*.json and their
body-*.spice netlists, checked against the reports by sha256; and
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

Local pre-flight probe. With --probe-dir WORKDIR/probe, read the two one-unit reports from the working
directory. Write their reduced tables and summary under local-probe/. Fleet grading uses only reports/.

Exit 0 when every point is present and finite and the known answer holds; 1 otherwise, after writing everything:
failures are listed in missing.csv and known-answer.csv, never dropped.
"""
import argparse
import ast
import csv
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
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


def submitted_requests(record):
    """Read the archived axes, including the first run's unsplit substrate request."""
    requests = []
    coverage = {c: [] for c in CONNECTIONS}
    for path in sorted((Path(record) / "decks").glob("request-*.json")):
        req = json.loads(path.read_text())
        name = path.stem[len("request-"):]
        connection = name.split("-")[0]
        if connection not in coverage or req["netlist"] != f"body-{connection}.spice":
            sys.exit(f"unexpected bench netlist in {path}")
        sweep = req["corners"]["supply_v"]["vct"]
        coverage[connection].extend(sweep)
        requests.append((name, connection, sweep))
    if any(sorted(sweep) != GEN.BIASES for sweep in coverage.values()):
        sys.exit("archived requests must cover each commissioned bias exactly once per connection")
    return requests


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


def read_reports(paths):
    """Read each report independently so a broken file leaves the other requests usable."""
    reports, errors = dict.fromkeys(paths), {}
    for name, path in paths.items():
        try:
            report = json.loads(path.read_text())
            if not (isinstance(report, dict) and isinstance(report.get("environment"), dict)
                    and isinstance(report.get("corners"), list)
                    and all(isinstance(corner, dict) for corner in report["corners"])):
                raise ValueError("expected a klt report with an environment and corners")
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            errors[name] = "unreadable klt report"
            log(f"reduce_bench.py: {errors[name]} {path}: {exc}")
        else:
            reports[name] = report
    return reports, errors


def batch_jobs(record):
    """Get the job IDs for unsharded bench requests from the submitted set manifest."""
    path = Path(record, "fleet", "set-manifest.json")
    try:
        manifest = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log(f"reduce_bench.py: unreadable batch manifest {path}: {exc}")
        return {}

    members = manifest.get("requests") if isinstance(manifest, dict) else None
    jobs = {}
    if not isinstance(members, list):
        return jobs
    for member in members:
        if not isinstance(member, dict) or not isinstance(member.get("request"), str):
            continue
        request = Path(member["request"]).name
        ids = member.get("job_ids")
        job = ids[0] if isinstance(ids, list) and len(ids) == 1 else None
        jobs[request] = job if request not in jobs and isinstance(job, str) and job else None
    return jobs


def backend_of(report):
    backend = report["environment"].get("backend")
    return backend.get("resolved") if isinstance(backend, dict) else None


def fleet_origin_error(report, job):
    if backend_of(report) != "batch":
        return "report backend is not batch"
    if job is None:
        return "no unique submitted job in fleet manifest"
    remote = report["environment"].get("remote")
    if not isinstance(remote, dict) or remote.get("job_id") != job:
        return "report job ID does not match submitted job"
    return None


def integrity_rows(record, reports, requests):
    """What each report says it ran, against the record's own deck files."""
    rows = []
    for name, connection, _ in requests:
        report = reports[name]
        if report is None:
            rows.append([name, connection, "", "", "", "no report", "", "", "", "", ""])
            continue
        env = report["environment"]
        body = env.get("netlist_sha256")
        members = env.get("netlist_closure", [])
        deck_file = f"body-{connection}.spice"
        for file in (deck_file, "svar_overlay.spice"):
            on_disk = sha256(os.path.join(record, "decks", file))
            closure = []
            for member in members if isinstance(members, list) else ():
                if not isinstance(member, dict):
                    continue
                path, digest = member.get("path"), member.get("sha256")
                if isinstance(path, str) and os.path.basename(path) == file:
                    closure.append(digest)
                elif path is None and member.get("scope") == "external" and digest == on_disk:
                    closure.append(digest)
            # klt omits paths for files outside the checkout. The two closure
            # digests still identify the body and its overlay independently.
            in_report = body if file == deck_file else (closure[0] if len(closure) == 1 else None)
            matches = isinstance(members, list) and len(members) == 2 and closure == [on_disk] and in_report == on_disk
            rows.append([name, connection, file, in_report or "", on_disk, "match" if matches else "MISMATCH",
                         report.get("status", ""), report.get("passed", ""), report.get("failed", ""),
                         report.get("errored", ""), report.get("corner_count", "")])
    return rows


def geometries(deck):
    return sorted(tuple(re.findall(r"\b(?:w|l|Nx)=\S+", line)) for line in instances(deck).values())


def unit_measurements(report, name, source, invalid):
    if name in invalid:
        return {}, invalid[name]
    if report is None:
        return {}, f"report missing: no reports/{name}.json"
    corners = [c for c in report.get("corners", []) if c.get("supply_v") == {"vct": source}
               and c.get("process") == "mos_tt" and c.get("temperature_c") == 27]
    if len(corners) != 1:
        return {}, f"expected one mos_tt/+27 C unit, found {len(corners)}"
    corner = corners[0]
    if corner.get("status") != "pass":
        return {}, f"unit {corner.get('status')}"
    measurements = corner.get("measurements")
    if not isinstance(measurements, list):
        return {}, "unit measurements unavailable"
    return {m["name"]: m for m in measurements if isinstance(m, dict) and isinstance(m.get("name"), str)}, None


def ratio(numerator, denominator):
    if numerator is None or not denominator:
        return None
    value = numerator / denominator
    return value if finite(value) else None


def admittance(measurements, cell, f):
    """Return the measured Z and derived G, B, C and Q, retaining defined quantities."""
    z = []
    errors = []
    for part in ("re", "im"):
        label = f"z{part}_{cell}_{TAG[f]}"
        m = measurements.get(label, {})
        if m.get("status") != "pass" or not finite(m.get("value")):
            errors.append(f"measurement {label} {m.get('status', 'not returned')}")
            z.append(None)
        else:
            z.append(m["value"])
    undefined = (*z, None, None, None, None)
    if errors:
        return undefined, ", ".join(errors)
    if not any(z):
        return undefined, "Y undefined at zero impedance"
    y = 1 / complex(*z)
    if not finite(y.real) or not finite(y.imag):
        return undefined, "non-finite admittance"
    q = ratio(abs(y.imag), y.real)
    point = (*z, y.real, y.imag, y.imag / (2 * math.pi * f), q)
    return point, "Q undefined for the measured conductance" if q is None else None


def check_reference(connection, source, vctrl, f, point, network):
    ycf = 1 / z_reference(f, *network)
    gerr = abs(point[2] - ycf.real) / abs(ycf) * 100
    berr = abs(point[3] - ycf.imag) / abs(ycf) * 100
    return [connection, source, vctrl, ghz(f), *point[:4], ycf.real, ycf.imag, gerr, berr, TOL]


def collect(decks, reports, requests, invalid):
    """Keep valid observations and identify every missing or ungradable coordinate."""
    points, known, failures = {}, [], {}
    for name, connection, sweep in requests:
        network = reference_network(decks[connection])
        for source in sweep:
            vctrl = vctrl_of(connection, source)
            measurements, unit_error = unit_measurements(reports[name], name, source, invalid)
            for key in CELLS + [REF]:
                for f in FREQS:
                    coord = (connection, key, source, f)
                    if unit_error:
                        failures[coord] = (name, unit_error)
                        continue
                    point, error = admittance(measurements, key, f)
                    points[coord] = point
                    if key == REF and point[2] is not None:
                        check = check_reference(connection, source, vctrl, f, point, network)
                        known.append(check)
                        if max(check[10:12]) > TOL:
                            error = "known-answer reference outside tolerance"
                    elif f == F_EVAL_HZ and vctrl == LOW and point[4] == 0:
                        error = "endpoint ratio undefined at zero denominator capacitance"
                    if error:
                        failures[coord] = (name, error)
    checked = {(c, k, s, f) for c, k, s, f in points
               if (c, k, s, f) not in failures and (c, REF, s, f) not in failures}
    missing = [[name, key, source, vctrl_of(connection, source), ghz(f), connection, reason]
               for (connection, key, source, f), (name, reason) in failures.items()]
    return points, known, missing, checked


def junction_table(points, checked, inst, card, vctrls=None):
    """J(Vctrl) at F_EVAL_HZ for every cell, over the oscillator Vctrl values named (the sweep by default)."""
    rows = []
    for key in CELLS:
        j_card, j_eff = card_junction(inst[key], card)
        for vctrl in GEN.BIASES if vctrls is None else vctrls:
            tied_source = vctrl_of(TIED, vctrl)
            sub_coord = (SUBSTRATE, key, vctrl, F_EVAL_HZ)
            tied_coord = (TIED, key, tied_source, F_EVAL_HZ)
            sub, tied = points.get(sub_coord), points.get(tied_coord)
            c_sub, q_sub = sub[4:] if sub else (None, None)
            c_tied, q_tied = tied[4:] if tied else (None, None)
            j = gj = qj = None
            if c_sub is not None and c_tied is not None:
                j = c_sub - c_tied
                gj = sub[2] - tied[2]
                if gj > 0:
                    qj = ratio(2 * math.pi * F_EVAL_HZ * j, gj)
            status = "pass" if sub_coord in checked and tied_coord in checked else "open"
            rows.append([key, vctrl, tied_source, c_sub, q_sub, c_tied, q_tied, j, gj,
                         fmt(j * 1e15, "%.4f") if j is not None else "", qj, fmt(j_card * 1e15, "%.4f"),
                         fmt(j_eff * 1e15, "%.4f"), status])
    return rows


def endpoints_table(points, missing, clear):
    rows = []
    for key in CELLS:
        hi, lo = points.get((SUBSTRATE, key, HIGH, F_EVAL_HZ)), points.get((SUBSTRATE, key, LOW, F_EVAL_HZ))
        thi, tlo = points.get((TIED, key, 0.0, F_EVAL_HZ)), points.get((TIED, key, RAIL_V, F_EVAL_HZ))
        gaps = {(m[0], m[2], m[4]) for m in missing if m[1] in (REF, key)}
        r_eff = ratio(hi and hi[4], lo and lo[4])
        r_int = ratio(thi and thi[4], tlo and tlo[4])
        verdict = "open" if gaps or r_eff is None or r_int is None else ("meets" if r_eff >= clear else "misses")
        rows.append([key, hi and hi[4], lo and lo[4], r_eff, thi and thi[4], tlo and tlo[4],
                     r_int, hi and hi[5], lo and lo[5], hi and hi[2], lo and lo[2],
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
            if r is None or mine is None or mine[4] is None:
                continue
            c_ref, q_ref = float(r["c_%dghz_f" % (f / 1e9)]), float(r["q_%dghz" % (f / 1e9)])
            rows.append(["well-tied small, source %.1f V" % source, ghz(f), mine[4], c_ref, (mine[4] / c_ref - 1) * 100,
                         mine[5], q_ref, (mine[5] / q_ref - 1) * 100 if mine[5] is not None else None, os.path.basename(TIED_RECORD)])
    for vctrl, c_ref in zip((HIGH, LOW), DR006_SMALL_FF):
        mine = points.get((SUBSTRATE, "small", vctrl, F_EVAL_HZ))
        if mine and mine[4] is not None:
            rows.append(["substrate-connected small, Vctrl %.1f V" % vctrl, ghz(F_EVAL_HZ), mine[4], c_ref * 1e-15,
                         (mine[4] / (c_ref * 1e-15) - 1) * 100, mine[5], "", "", "DR-006 card figure"])
    hi, lo = points.get((SUBSTRATE, "small", HIGH, F_EVAL_HZ)), points.get((SUBSTRATE, "small", LOW, F_EVAL_HZ))
    r_eff = ratio(hi and hi[4], lo and lo[4])
    if r_eff is not None:
        rows.append(["substrate-connected small, r_eff", ghz(F_EVAL_HZ), r_eff, DR006_SMALL_RATIO,
                     (r_eff / DR006_SMALL_RATIO - 1) * 100, "", "", "", "DR-006 card figure"])
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def write_admittance(record, points, checked):
    rows = []
    for coord, point in sorted(points.items()):
        connection, cell, source, f = coord
        status = "pass" if coord in checked else "open"
        rows.append([connection, cell, source, vctrl_of(connection, source), f, *point, status])
    write_csv(os.path.join(record, "admittance.csv"), ADMITTANCE_HEADER, rows)


def write_tables(record, points, checked, junction, endpoints, known, missing, control, integrity, clear, probe_text=""):
    write_admittance(record, points, checked)
    write_csv(os.path.join(record, "junction.csv"), JUNCTION_HEADER, junction)
    write_csv(os.path.join(record, "endpoints.csv"),
              ["cell", "c_sub_3p3_f", "c_sub_0_f", "r_eff", "c_tied_3p3_f", "c_tied_0_f", "r_int", "q_sub_3p3",
               "q_sub_0", "g_sub_3p3_s", "g_sub_0_s", "verdict", "missing_points"], endpoints)
    write_csv(os.path.join(record, "known-answer.csv"), KNOWN_HEADER, known)
    write_csv(os.path.join(record, "missing.csv"), ["request", "cell", "source_v", "vctrl_v", "f_ghz", "connection", "reason"], missing)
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
        if known:
            errors = [max(k[10:12]) for k in known]
            f.write("\nKnown-answer check: %d of %d reference points within %g %% of |Y|; worst %.4g %%.\n\n"
                    % (sum(err <= TOL for err in errors), len(errors), TOL, max(errors)))
        else:
            f.write("\nKnown-answer check: no reference points available.\n\n")
        f.write("Missing or failed points: %d.\n\n" % len(missing))
        f.write("| Control | f (GHz) | C, this run (F) | C, reference (F) | diff (%) | Q, this run | Q, reference | diff (%)"
                " | Reference |\n|---|---:|---:|---:|---:|---:|---:|---:|---|\n")
        for row in control:
            f.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s |\n" % (
                row[0], row[1], fmt(row[2]), fmt(row[3]), fmt(row[4], "%.3f"), fmt(row[5], "%.2f"), fmt(row[6], "%.2f"),
                fmt(row[7], "%.3f"), row[8]))
        f.write(probe_text)


PROBE_TEXT = """## Local pre-flight probe (this host's engine; not fleet evidence; nothing above uses it)

{description} Known answer: {good} of {total} reference points within {tol} % of |Y|.

| Cell | C_sub (fF) | Q_sub | C_tied (fF) | Q_tied | J (fF) | Card J, series R, 5 GHz (fF) |
|---|---:|---:|---:|---:|---:|---:|
"""


def probe(decks, record, inst, card, probe_dir):
    """Reduce raw probe reports from the work directory, outside the fleet record."""
    reports, _ = read_reports({n: Path(probe_dir, n, "report.json") for n in NAMES})
    requests = []
    for name, connection, sweep in REQUESTS:
        report = reports[name]
        if report is None:
            continue
        corners = report["corners"]
        if backend_of(report) != "local" or len(corners) != 1:
            log(f"reduce_bench.py: ignoring {name} probe without a single local unit")
            continue
        sources = [b for b in sweep if corners[0].get("supply_v") == {"vct": b}]
        if sources:
            requests.append((name, connection, sources))
    invalid = {row[0]: "report deck or overlay mismatch"
               for row in integrity_rows(record, reports, requests) if row[5] == "MISMATCH"}
    points, known, _, checked = collect(decks, reports, requests, invalid)
    if not points:
        return
    axes = {c: {s for conn, _, s, _ in points if c == conn} for c in CONNECTIONS}
    paired = axes[SUBSTRATE] & {vctrl_of(TIED, s) for s in axes[TIED]}
    junction = junction_table(points, checked, inst, card, sorted(paired))
    out = os.path.join(record, PROBE)
    os.makedirs(out, exist_ok=True)
    write_admittance(out, points, checked)
    write_csv(os.path.join(out, "known-answer.csv"), KNOWN_HEADER, known)
    write_csv(os.path.join(out, "junction.csv"), JUNCTION_HEADER, junction)
    env = []
    for name, connection, _ in requests:
        if name in invalid or not axes[connection]:
            continue
        report = reports[name]
        e = report["environment"]
        build = e["engine_build"] if isinstance(e.get("engine_build"), dict) else {}
        provenance = report["provenance"] if isinstance(report.get("provenance"), dict) else {}
        osdi = e["osdi_preload"] if isinstance(e.get("osdi_preload"), list) else []
        env.append([name, backend_of(report), e.get("engine_host"), e.get("engine_version"),
                    build.get("binary_sha256"), e.get("netlist_sha256"),
                    "/".join(str(o.get("sha256") or "?") for o in osdi if isinstance(o, dict)),
                    provenance.get("klt_version")])
    write_csv(os.path.join(out, "provenance.csv"),
              ["request", "backend", "engine_host", "engine_version", "ngspice_binary_sha256", "netlist_sha256",
               "mosvar_osdi_sha256", "klt_version"], env)
    sources = ", ".join("%g" % b for b in sorted(axes[SUBSTRATE] | axes[TIED]))
    if all(axes.values()):
        vctrls = ", ".join("%g" % b for b in sorted(axes[SUBSTRATE]))
        description = (f"One unit per connection at source {sources} V (oscillator Vctrl {vctrls} V for the "
                       "substrate-connected deck), run\nwith `klt sim --backend local` before the submit.")
    else:
        connection = SUBSTRATE if axes[SUBSTRATE] else TIED
        description = f"The {connection} probe returned measurements at source {sources} V."
    text = PROBE_TEXT.format(description=description,
                             good=sum(1 for k in known if max(k[10], k[11]) <= TOL), total=len(known), tol=TOL)
    for row in junction:
        if row[13] != "pass":
            continue
        text += "| %s | %.4f | %.2f | %.4f | %.2f | %s | %s |\n" % (
            row[0], row[3] * 1e15, row[4], row[5] * 1e15, row[6], row[9], row[12])
    Path(out, "summary.md").write_text(text)


def main(record, probe_dir=None):
    clear = r_clear()
    requests = submitted_requests(record)
    decks = {c: read(Path(record, "decks", f"body-{c}.spice")) for c in CONNECTIONS}
    inst = instances(decks[SUBSTRATE])
    if sorted(inst) != sorted(CELLS) or geometries(decks[TIED]) != geometries(decks[SUBSTRATE]):
        sys.exit("reduce_bench.py: the two decks do not instantiate the same six cells")
    overlay = read(Path(record, "decks", "svar_overlay.spice"))
    card = re.search(r"(?m)^\.model dsubw d .*$", overlay).group(0)
    reports, invalid = read_reports({n: Path(record, "reports", f"{n}.json") for n, _, _ in requests})
    jobs = batch_jobs(record)
    for name, report in reports.items():
        if report is not None:
            error = fleet_origin_error(report, jobs.get(f"request-{name}.json"))
            if error:
                invalid[name] = error
    integrity = integrity_rows(record, reports, requests)
    for row in integrity:
        if row[5] == "MISMATCH":
            invalid.setdefault(row[0], "report deck or overlay mismatch")
    points, known, missing, checked = collect(decks, reports, requests, invalid)
    junction = junction_table(points, checked, inst, card)
    endpoints = endpoints_table(points, missing, clear)
    if probe_dir is not None:
        probe(decks, record, inst, card, probe_dir)
    probe_summary = Path(record, PROBE, "summary.md")
    control = control_comparison({(c, k, s, f): p for (c, k, s, f), p in points.items() if (c, REF, s, f) in checked})
    write_tables(record, points, checked, junction, endpoints, known, missing, control, integrity, clear,
                 probe_summary.read_text() if probe_summary.exists() else "")
    bad = [k for k in known if max(k[10], k[11]) > TOL]
    log("reduce_bench.py: %d admittance points, %d missing or failed, known answer %d of %d within %g %%"
        % (len(points), len(missing), len(known) - len(bad), len(known), TOL))
    return 1 if missing or bad else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record")
    parser.add_argument("--probe-dir")
    args = parser.parse_args()
    sys.exit(main(args.record, args.probe_dir))
