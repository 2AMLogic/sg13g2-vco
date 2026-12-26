#!/usr/bin/env python3
"""Generate the klt-sim request + deck body for the post-#79 ISF pilot (issue #94).

Mirrors sim/phase-noise/run_isf_pilot.sh: the same impulse schedule and charge
lists, READ from the bench that script renders from (pn_bench.sh) rather than
restated here -- klt-sim/reduce_isf_fleet.sh reduces every deck against
pn_init_schedule out of that same file, so a bench edit must move the decks and
the reduction together (issue #581); same device section (the #290/#291
vco_core_body.spice, copied unchanged), but the six transients (1 reference + 4
tank-port + 1 tail-port realisations) are rows of a `corners.params` axis instead
of six rendered decks. Usage: gen_isf_request.py OUTDIR [--probe]  (--probe: 1
unit, for a smoke).

Graded-grid additions (issue #53; same device section, same estimator):
  --nper N            integer part of the impulse spacing in carrier periods (default: the
                       bench's PN_IMP_NPER, 3 today -- the pilot's; the graded grid uses 9,
                       see GRID_NPER)
  --process NAME --temp T
                      one named PVT corner (NAME = mos_cap_hbt, e.g. ss_bcs_wcs) instead of the
                      pilot's tt_typ_typ / 27 C
  --list              print the grid's process and temperature pairs in request order
  --grid UNITS_CSV OUTDIR
                      write one request per (process, temp) of the 135-point row-10/11 grid under
                      OUTDIR/<process>_<T>C/, plus OUTDIR/grid-plan.csv (which records each
                      corner's carrier AND the nper its impulse instants were baked at, so the
                      reduction driver cannot read it back against a different schedule); the
                      per-corner carrier
                      (--f0) comes from the sim/oscillator-core fleet grid's units CSV (Vctrl 1.65 V)
                      or, where that corner did not oscillate there, from the same process at 27 C
                      (recorded as f0_source=fallback-27C). Impulse times are baked into the PWL
                      sources, so the carrier calibration forces one request per corner.

The grid's axes -- the row-10/11 corner set that the nominal-rail stage of
spec/decision-records/DR-004-target-spec-ratification-pass-2.md settles -- are declared ONCE
in ../grid-axes.json, which grade_pn_grid.py reads too, and are read here for --list, --grid
and --all-corners (issue #584) through ../grid_axes.py, the one reader both scripts share
(issue #616): neither script carries the literals or the reading of them, so a revision of
the grid moves generation and grading together.

Probe additions (issue #629). Every one is opt-in; with none of them each file
written is byte-identical to before.
  --varactor stock|overlay
                       the deck carries a repo-owned copy of the v0.3.0 `sg13_hv_svaricap`
                       subcircuit (svar_deck.spice, included by the body; the 32 varactor
                       instances retargeted to it). The batch decks `.lib` the fleet image's
                       own PDK models, so the sanctioned overlay (issue #95) cannot be applied
                       to them in place. `stock` is the v0.3.0 text verbatim (vj = 0.1);
                       `overlay` is the same with ONLY `vj = 0.1 -> vj = 0.3357`, the
                       IHP-Open-PDK PR #1102 substitution, applied to the library by
                       sim/tools/svaricap_overlay.py. The library is --svaricap-lib, else
                       $PDK_ROOT's, and is refused unless its sha256 is the v0.3.0 digest
                       sim/pdk.json pins. The two decks differ in the `dsubw` card and in
                       nothing else (checked, not assumed). varactor-provenance.json beside
                       the deck records original and overlaid digests and the upstream
                       issue/PR/merge commit, as sim/README.md "Model overlay policy" asks.
  --svaricap-lib FILE [--svaricap-spec FILE]
                       the library to derive from, and its name -> sha256 pin (fixtures only;
                       the default pin is the v0.3.0 digest)
  --nodeset            `options.nodeset` = the retained ngspice-46 operating point
                       (oscillator-core/klt-sim/pvt-grid-hot125-rd/gen_nodeset.py) and an
                       `engine_version` pin to the engine that hint was validated on: the
                       fleet's ngspice-47 does not converge this deck's transient operating
                       point from the default start (klayout-tools#9182)
  --save-vdiff         `options.save_vectors: ["v(vdiff)"]`, the only vector the ISF
                       reduction reads (klt-sim/extract_vdiff.py), instead of `save all`
  --only PROCESS TEMP  with --grid, repeatable: generate just those corners of the grid;
                       grid-plan.csv keeps only their rows
  --noise PORT --process NAME --temp T
                       one port-noise request at ONE named corner (without them the
                       pilot's tt_typ_typ / 27 C request is written as before)
"""
import csv, hashlib, importlib.util, json, math, os, re, shutil, subprocess, sys
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent.parent / "oscillator-core/klt-sim/elaborate-post79"
BENCH = HERE.parent / "pn_bench.sh"   # resolved from this file, so the cwd does not matter
AXES = HERE.parent / "grid-axes.json"
TOOLS = HERE.parent.parent / "tools"
NODESET_PY = HERE.parent.parent / "oscillator-core/klt-sim/pvt-grid-hot125-rd/gen_nodeset.py"


def load_module(name, path):
    """A repo module imported by path, so the cwd does not matter."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


grid_axes = load_module("grid_axes", HERE.parent / "grid_axes.py")


def decl(name):
    """The bench's top-level `NAME="..."` literal; the last declaration wins, as it does
    when the pilot and the fleet reducer source the file."""
    try:
        hits = re.findall(rf'^[ \t]*{name}="([^"]*)"', BENCH.read_text(), re.MULTILINE)
    except OSError as e:
        raise SystemExit(f"error: cannot read {BENCH}: {e.strerror}; no deck written")
    if not hits:
        raise SystemExit(f'error: {BENCH} does not declare {name}="..."; no deck written')
    return hits[-1]


def bench(name, kind=float, hi=math.inf):
    """decl(name) as a finite `kind` with 0 < v <= hi. Anything else -- missing, not a
    number, zero or negative where the deck divides by it or walks PWL time forward --
    is a diagnostic naming the setting, raised before any deck is written."""
    raw = decl(name)
    try:
        v = kind(raw)
        ok = math.isfinite(v) and 0 < v <= hi
    except (ValueError, OverflowError):
        ok = False
    if not ok:
        raise SystemExit(f'error: {BENCH}: {name}="{raw}" is not a positive {kind.__name__}'
                         + (f" of at most {hi:g}" if hi < math.inf else "") + "; no deck written")
    return v


def charges(name):
    """decl(name) as the bench's space-separated charge list: non-empty, every entry finite."""
    raw = decl(name)
    try:
        v = [float(x) for x in raw.split()]
    except ValueError:
        v = []
    if not v or not all(map(math.isfinite, v)):
        raise SystemExit(f'error: {BENCH}: {name}="{raw}" is not a non-empty list of '
                         "finite charges; no deck written")
    return v


# The impulse schedule and the charge lists are the bench's (pn_bench.sh), read from
# it above and never restated here: the decks this writes are reduced against the
# schedule reduce_isf_fleet.sh derives from the same declarations (issue #581).
F0_NOM, N_IMP, NPER = bench("PN_F0_NOM"), bench("PN_N_IMP", int), bench("PN_IMP_NPER", int)
T1, HW, PLATEAU_FRAC = bench("PN_IMP_T1"), bench("PN_IMP_HW"), bench("PN_PLATEAU_FRAC", hi=1.0)
TANK_DQ, TAIL_DQ = charges("PN_TANK_DQ_LIST"), charges("PN_TAIL_DQ_LIST")
GRID_NPER = 9
RATE_PS_PER_S = 11.19   # circuit ps per wall-s, one core, measured by the pre-#79 pilot (pn_bench.sh)
MOS, CAP, HBT, TEMPS = grid_axes.read(AXES, suffix="no deck written")
LIBS = "libs.tech/ngspice/models/"

# ---- the deck-local varactor (issue #629) -------------------------------------------------
# The batch deck `.lib`s the fleet image's PDK models, so the sanctioned overlay (issue #95)
# cannot touch them in place: --varactor puts a repo-owned copy of the v0.3.0 subcircuit in
# the deck under its own name instead, as pvt-grid-hot125-rd/ does for its `rd` variant.
# `stock` and `overlay` are the same copy and differ in the `dsubw` card alone.
VARACTORS = ("pdk", "stock", "overlay")
SVAR_LIB = "sg13g2_svaricaphv_mod.lib"
SVAR_PDK = SVAR_MOS = "sg13_hv_svaricap"   # the PDK subcircuit, and the mosvar model it defines
SVAR_LOCAL, SVAR_LOCAL_MOS = "svar_deck", "svar_deck_mod"   # their names in the deck-local copy
SVAR_FILE, SVAR_PROVENANCE = SVAR_LOCAL + ".spice", "varactor-provenance.json"
N_SVAR = 32   # varactor instances in the body, 16 per side
NODESET_ENGINE = "47"   # the engine the operating-point hint was validated on (pvt-grid-hot125-rd/README.md)


def svaricap_library(explicit, spec_file):
    """(bytes, spec, path) of the library --varactor derives from: --svaricap-lib, else
    $SG13G2_NGSPICE_MODELS / $PDK_ROOT's (sim/env.sh). spec is None for svaricap_overlay's own
    v0.3.0 pin, else the --svaricap-spec mapping (fixtures)."""
    if explicit:
        path = Path(explicit)
    else:
        models = os.environ.get("SG13G2_NGSPICE_MODELS")
        if not models and os.environ.get("PDK_ROOT"):
            models = os.path.join(os.environ["PDK_ROOT"], "ihp-sg13g2", "libs.tech", "ngspice", "models")
        if not models:
            raise SystemExit("error: --varactor needs the pinned PDK library: set PDK_ROOT (sim/env.sh)"
                             " or pass --svaricap-lib FILE; no deck written")
        path = Path(models) / SVAR_LIB
    try:
        data = path.read_bytes()
    except OSError as e:
        raise SystemExit(f"error: cannot read {path}: {e.strerror}; no deck written")
    spec = None
    if spec_file:
        try:
            spec = json.loads(Path(spec_file).read_text())
        except (OSError, ValueError) as e:
            raise SystemExit(f"error: cannot read --svaricap-spec {spec_file}: {e}; no deck written")
    return data, spec, path


def subckt_block(data, where):
    """The library's one `.subckt sg13_hv_svaricap ... .ends sg13_hv_svaricap` block, verbatim."""
    lines = data.decode("utf-8").splitlines(True)
    starts = [i for i, l in enumerate(lines) if l.startswith(f".subckt {SVAR_PDK} ")]
    ends = [i for i, l in enumerate(lines) if l.rstrip() == f".ends {SVAR_PDK}"]
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise SystemExit(f"error: {where}: expected one .subckt {SVAR_PDK} ... .ends {SVAR_PDK} block,"
                         f" found {len(starts)} and {len(ends)}; no deck written")
    return "".join(lines[starts[0]:ends[0] + 1])


def namespace(block, where):
    """The PDK subcircuit under the deck-local names: its own (definition and .ends) and its
    mosvar model's (definition and the two OSDI core instances). Any other shape is refused."""
    out, n_sub, n_mos = [], 0, 0
    for l in block.splitlines(True):
        if l.startswith(".subckt " + SVAR_PDK + " "):
            l = ".subckt " + SVAR_LOCAL + l[len(".subckt " + SVAR_PDK):]
            n_sub += 1
        elif l.rstrip() == ".ends " + SVAR_PDK:
            l = ".ends " + SVAR_LOCAL + "\n"
            n_sub += 1
        elif not l.startswith("*"):
            l, k = re.subn(r"(?<=\s)" + re.escape(SVAR_MOS) + r"(?=\s)", SVAR_LOCAL_MOS, l)
            n_mos += k
        out.append(l)
    if (n_sub, n_mos) != (2, 3):
        raise SystemExit(f"error: {where}: the {SVAR_PDK} subcircuit names itself {n_sub} time(s) and"
                         f" its mosvar model {n_mos}; expected 2 and 3; no deck written")
    return "".join(out)


def varactor_text(variant, explicit_lib, spec_file):
    """-> (svar_deck.spice text, provenance dict) for --varactor stock|overlay. The library goes
    through svaricap_overlay.patch_bytes for BOTH variants, so the v0.3.0 digest and the
    exactly-once card text are what admit a deck, whatever variant is asked for."""
    svaricap_overlay = load_module("svaricap_overlay", TOOLS / "svaricap_overlay.py")
    data, spec, path = svaricap_library(explicit_lib, spec_file)
    try:
        patched = svaricap_overlay.patch_bytes(SVAR_LIB, data, spec)
    except svaricap_overlay.OverlayError as e:
        raise SystemExit(f"error: --varactor {variant} refused: {e}; no deck written")
    sha = svaricap_overlay.sha256(data)
    old, new = svaricap_overlay.OLD.decode(), svaricap_overlay.NEW.decode()
    stock_b, over_b = subckt_block(data, path), subckt_block(patched, path)
    if stock_b.count(old) != 1 or over_b.count(new) != 1 or over_b != stock_b.replace(old, new):
        raise SystemExit(f"error: {path}: the {SVAR_PDK} subcircuit does not carry the dsubw card exactly once; no deck written")
    text = (f"* {SVAR_LOCAL}: the IHP-Open-PDK v0.3.0 {SVAR_PDK} subcircuit (libs.tech/ngspice/models/{SVAR_LIB},\n"
            f"* sha256 {sha}) under a deck-local name, written by sim/phase-noise/klt-sim/gen_isf_request.py\n"
            f"* --varactor. sim/pdk.json pins the source; $PDK_ROOT is never written.\n"
            + namespace(stock_b if variant == "stock" else over_b, path))
    up = svaricap_overlay.UPSTREAM
    prov = {
        "schema": "sg13g2-vco/model-overlay/1",
        "overlay": "svaricap-dsubw-vj",
        "change": "dsubw vj = 0.1 -> vj = 0.3357 (nothing else)",
        "pdk_pin": "IHP-Open-PDK v0.3.0 (sim/pdk.json)",
        "upstream_issue": up["issue"],
        "upstream_pull_request": up["pull_request"],
        "upstream_merge_commit": up["merge_commit"],
        "files": [{"name": SVAR_LIB, "original_sha256": sha,
                   "overlaid_sha256": svaricap_overlay.sha256(patched)}],
        "varactor": {"variant": variant, "subckt": SVAR_LOCAL, "mosvar_model": SVAR_LOCAL_MOS,
                     "deck_file": SVAR_FILE, "deck_sha256": svaricap_overlay.sha256(text.encode()),
                     "source_library": str(path)},
    }
    return text, prov


def write_varactor(out, varactor):
    """--varactor stock|overlay: the rendered (svar_deck.spice text, provenance) that passed the
    preflight, written as svar_deck.spice + varactor-provenance.json into <out>."""
    text, prov = varactor
    (out / SVAR_FILE).write_text(text)
    (out / SVAR_PROVENANCE).write_text(json.dumps(prov, indent=1) + "\n")


def varactor_body(body, where):
    """The device body on the deck-local varactor: its varactor instances retargeted to it and
    the copy included after the inductor model's, as pvt-grid-hot125-rd's rd body does."""
    out, n, inc = [], 0, 0
    for l in body.splitlines(True):
        if l.startswith("XCV") and f" {SVAR_PDK} " in l:
            l = l.replace(f" {SVAR_PDK} ", f" {SVAR_LOCAL} ")
            n += 1
        out.append(l)
        if l.rstrip() == ".include sg13g2_inductor_em.spice":
            out.append(f".include {SVAR_FILE}\n")
            inc += 1
    if n != N_SVAR or inc != 1:
        raise SystemExit(f"error: {where}: {n} varactor instance(s) on {SVAR_PDK} and {inc} inductor"
                         f" include(s); expected {N_SVAR} and 1; no deck written")
    return "".join(out)


def hint(req):
    """`options.nodeset` = the retained ngspice-46 operating point, the initial guess the fleet's
    ngspice-47 needs for this deck's transient operating point (klayout-tools#9182), with
    `engine_version` pinned to the engine that hint was validated on."""
    try:
        values = json.loads(subprocess.check_output([sys.executable, str(NODESET_PY)], text=True))
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(f"error: no operating-point guess from {NODESET_PY.name}: {e}; no deck written")
    req["options"]["nodeset"] = [{"match": {}, "values": values}]
    req["engine_version"] = NODESET_ENGINE
    return req


def argval(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def schedule(f0, nper):
    """Impulse schedule for a carrier f0: (dt, tstop, times). Mirrors pn_bench.sh / the reducer."""
    dt = (nper + 1.0 / N_IMP) / f0
    return dt, T1 + N_IMP * dt, [T1 + k * dt for k in range(N_IMP)]


def expected_n_plateau(f0_actual, f0_design, nper):
    """Worst-case crossings (one per period) in the last PLATEAU_FRAC of an interval when the
    true carrier is f0_actual but the spacing was designed at f0_design: floor of the plateau
    length in periods (a window of length w holds at least floor(w) rising edges)."""
    import math
    return math.floor(PLATEAU_FRAC * (nper + 1.0 / N_IMP) * f0_actual / f0_design + 1e-9)


def process_bundle(name):
    mos, cap, hbt = name.split("_")
    return {"name": name, "sections": [
        {"section": f"hbt_{hbt}", "lib": LIBS + "cornerHBT.lib"},
        {"section": f"mos_{mos}", "lib": LIBS + "cornerMOShv.lib"},
        {"section": f"cap_{cap}", "lib": LIBS + "cornerCAP.lib"}]}


def pwl(times, pname):
    s = "0 0"
    for t in times:
        s += f" {t-HW:.12e} 0 {t:.12e} {{{pname}/{HW:.6e}}} {t+HW:.12e} 0"
    return s


def all_process_names():
    return [f"{m}_{c}_{h}" for m in MOS for c in CAP for h in HBT]


def grid_corners():
    return product(all_process_names(), TEMPS)


def noise(out, port, all_corners=False, process=None, temp=None, varactor=None, nodeset=False):
    """Port-noise request (tb_vco_port_noise.spice.tmpl equivalent): small-signal `noise`
    analysis, probe + output as a matched pair, 7 points over 3..9 GHz; the 7 inoise_spectrum
    points come back as expr measurements. The `.ic` line is dropped (the pilot's noise deck
    has none; `noise` runs from the DC operating point). `noise` has no impulse schedule, so
    --all-corners puts the whole 45 x 3 grid in ONE request (no carrier dependence); --process
    and --temp name one corner instead of the pilot's."""
    probe, outv = {"tank": ("IPROBE OUTN OUTP dc 0 ac 1", "v(OUTP,OUTN)"),
                   "tail": ("IPROBE 0 TAIL dc 0 ac 1", "v(TAIL)")}[port]
    body = "".join(l for l in (CORE / "vco_core_body.spice").read_text().splitlines(True)
                   if not l.startswith(".ic")) + probe + "\n"
    if varactor is not None:
        write_varactor(out, varactor)
        body = varactor_body(body, CORE / f"vco_noise_{port}_body.spice")
    (out / f"vco_noise_{port}_body.spice").write_text(body)
    shutil.copy(CORE / "sg13g2_inductor_em.spice", out)
    req = json.loads((CORE / "request-elaborate-post79.json").read_text())
    req["netlist"] = f"vco_noise_{port}_body.spice"
    req["corners"]["supply_v"] = {"vct": [1.65]}
    if all_corners:
        req["corners"]["process"] = [process_bundle(n) for n in all_process_names()]
        req["corners"]["temperature_c"] = TEMPS
    elif process is not None or temp is not None:
        if process is not None:
            req["corners"]["process"] = [process_bundle(process)]
        if temp is not None:
            req["corners"]["temperature_c"] = [int(temp)]
    req["analysis"] = {"kind": "noise", "args": f"{outv} IPROBE lin 7 3e9 9e9"}
    req["measurements"] = [{"name": f"inoise_{k}", "unit": "A/sqrt(Hz)",
                            "expr": f"inoise_spectrum[{k}]"} for k in range(7)]
    if nodeset:
        hint(req)
    corner = f"{req['corners']['process'][0]['name']}_{req['corners']['temperature_c'][0]}C"
    if process is None and temp is None:   # the pilot's (and the --all-corners grid's) names, unchanged
        name = f"request-noise-{port}-{'grid' if all_corners else 'post79'}.json"
        print(f"noise {port}: 7 points" + (f" x {len(all_process_names()) * len(TEMPS)} corners" if all_corners else ""))
    else:
        name = f"request-noise-{port}-{corner}.json"
        print(f"noise {port}: 7 points at {corner}")
    (out / name).write_text(json.dumps(req, indent=1) + "\n")


def isf(out, f0, nper, process=None, temp=None, probe=False, varactor=None,
        nodeset=False, save_vdiff=False):
    """Write the ISF transient request + deck for one carrier. Returns (n_units, tstop)."""
    out.mkdir(parents=True, exist_ok=True)
    dt, tstop, times = schedule(f0, nper)
    body = (CORE / "vco_core_body.spice").read_text()
    if varactor is not None:
        write_varactor(out, varactor)
        body = varactor_body(body, CORE / "vco_core_body.spice")
    body += "\n* ISF impulse trains (sim/phase-noise/pn_bench.sh schedule); amplitude = dq/hw from .param rows\n"
    body += ".param dqd=0 dqt=0\n"
    body += f"IISFD OUTN OUTP PWL({pwl(times, 'dqd')})\nIISFT 0 TAIL PWL({pwl(times, 'dqt')})\n"
    (out / "vco_isf_body.spice").write_text(body)
    shutil.copy(CORE / "sg13g2_inductor_em.spice", out)
    req = json.loads((CORE / "request-elaborate-post79.json").read_text())
    req["netlist"] = "vco_isf_body.spice"
    rows = [(0.0, 0.0)] + [(q, 0.0) for q in TANK_DQ] + [(0.0, q) for q in TAIL_DQ]
    if probe:
        rows = rows[:2]
    if process is not None:
        req["corners"]["process"] = [process_bundle(process)]
        req["corners"]["temperature_c"] = [int(temp)]
    req["corners"]["params"] = {"dqd": [r[0] for r in rows], "dqt": [r[1] for r in rows]}
    req["corners"]["supply_v"] = {"vct": [1.65]}
    req["analysis"] = {"kind": "tran", "args": f"1p {tstop:.12e} 0 2p"}
    req["measurements"] = [{"name": "vdiff_max", "unit": "V",
        "spice": f".meas tran vdiff_max MAX v(vdiff) FROM=2.5n TO={tstop:.6e}"}]
    req["options"]["waveforms"] = True
    if save_vdiff:
        req["options"]["save_vectors"] = ["v(vdiff)"]
    if nodeset:
        hint(req)
    (out / "request-isf-post79.json").write_text(json.dumps(req, indent=1) + "\n")
    return len(rows), tstop


def read_f0(units_csv):
    """{(process, temp): f_osc_Hz} for the passing Vctrl = 1.65 V units of the #50 fleet grid."""
    f = {}
    for r in csv.DictReader(open(units_csv)):
        if r["vct_V"] == "1.65" and r["status"] == "pass" and r["f_osc_GHz_from_10_periods"]:
            f[(r["process"], int(r["temp_C"]))] = float(r["f_osc_GHz_from_10_periods"]) * 1e9
    return f


def grid(units_csv, out, nper, only=(), varactor=None, nodeset=False, save_vdiff=False):
    """One request per (process, temp) + grid-plan.csv (the cost the entry point prints). `only`
    (--only) keeps just those corners of the grid, in the decks and in the plan alike. The
    deck-local varactor arrives rendered and validated (None for the PDK's own subcircuit)."""
    corners = [c for c in grid_corners() if not only or c in only]
    stray = sorted(set(only) - set(corners))
    if stray:
        raise SystemExit(f"error: --only {stray[0][0]} {stray[0][1]} is not a corner of the grid in"
                         f" {AXES.name}; no deck written")
    out.mkdir(parents=True, exist_ok=True)
    f0s = read_f0(units_csv)
    # The reduction driver needs the spacing each corner was GENERATED at -- the impulse
    # instants are baked into that corner's PWL sources, so reducing it against any other
    # nper reads the steps at the wrong instants and reports nothing wrong (issue #329).
    # Nothing depends on this column order: every consumer reads the table by header name
    # (klt-sim/read_plan.py, issue #572).
    plan = [["process", "temp_c", "f0_hz", "f0_source", "tstop_s", "n_units", "n_plateau_expected",
             "cost_cpu_h", "nper"]]
    for proc, t in corners:
        if (proc, t) in f0s:
            f0, src = f0s[(proc, t)], "oscillator-core-fleet-grid"
        elif (proc, 27) in f0s:
            f0, src = f0s[(proc, 27)], "fallback-27C"
        else:
            raise SystemExit(f"error: no carrier for {proc} at {t} C or 27 C in {units_csv}")
        n, tstop = isf(out / f"{proc}_{t}C", f0, nper, proc, t, varactor=varactor,
                       nodeset=nodeset, save_vdiff=save_vdiff)
        cost = n * tstop * 1e12 / RATE_PS_PER_S / 3600.0
        plan.append([proc, t, f"{f0:.6e}", src, f"{tstop:.6e}", n,
                     expected_n_plateau(f0, f0, nper), f"{cost:.3f}", nper])
    with open(out / "grid-plan.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows(plan)
    tot = sum(float(r[7]) for r in plan[1:])
    print(f"grid: {len(plan) - 1} corners, {sum(int(r[5]) for r in plan[1:])} units, "
          f"{tot:.1f} CPU-h at {RATE_PS_PER_S} ps/wall-s; "
          f"{sum(1 for r in plan[1:] if r[3] != 'oscillator-core-fleet-grid')} corners on fallback carrier")


def pairs(flag):
    """Every `flag A B` on the command line, as (A, int(B))."""
    out, i = [], 1
    while i < len(sys.argv):
        if sys.argv[i] != flag:
            i += 1
            continue
        if i + 2 >= len(sys.argv):
            raise SystemExit(f"error: {flag} takes a process and a temperature; no deck written")
        try:
            out.append((sys.argv[i + 1], int(sys.argv[i + 2])))
        except ValueError:
            raise SystemExit(f"error: {flag} temperature '{sys.argv[i + 2]}' is not an integer;"
                             " no deck written")
        i += 3
    return out


def main():
    if sys.argv[1] == "--list":
        for proc, t in grid_corners():
            print(proc, t)
        return
    nper = int(argval("--nper", NPER))
    deck = {"variant": argval("--varactor", "pdk"), "svaricap_lib": argval("--svaricap-lib"),
            "svaricap_spec": argval("--svaricap-spec")}
    if deck["variant"] not in VARACTORS:
        raise SystemExit(f"error: --varactor '{deck['variant']}' is not one of"
                         f" {', '.join(VARACTORS)}; no deck written")
    if deck["variant"] == "pdk" and (deck["svaricap_lib"] or deck["svaricap_spec"]):
        raise SystemExit("error: --svaricap-lib and --svaricap-spec go with --varactor stock or"
                         " overlay; no deck written")
    # The deck-local varactor is validated and rendered ONCE, here, before any output directory
    # exists (so a refused library leaves nothing behind); every corner then writes this pair.
    common = {"nodeset": "--nodeset" in sys.argv,
              "varactor": None if deck["variant"] == "pdk" else varactor_text(
                  deck["variant"], deck["svaricap_lib"], deck["svaricap_spec"])}
    if "--grid" in sys.argv:
        i = sys.argv.index("--grid")
        return grid(sys.argv[i + 1], Path(sys.argv[i + 2]), nper, pairs("--only"),
                    save_vdiff="--save-vdiff" in sys.argv, **common)
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    if "--noise" in sys.argv:
        return noise(out, argval("--noise"), "--all-corners" in sys.argv,
                     argval("--process"), argval("--temp"), **common)
    f0 = float(argval("--f0", F0_NOM))  # grid-design carrier; pass the MEASURED reference carrier
    n, tstop = isf(out, f0, nper, argval("--process"), argval("--temp"), "--probe" in sys.argv,
                   save_vdiff="--save-vdiff" in sys.argv, **common)
    print(f"tstop={tstop:.6e} dt={schedule(f0, nper)[0]:.6e} units={n}")


main()
