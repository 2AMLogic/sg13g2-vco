#!/usr/bin/env python3
"""Render the row-6 margin-ladder decks issue #50 ran on the batch fleet as deck-list (klt `decks[]`) units.

Each deck IS testbench/tb_vco_core_margin.spice.tmpl with its tokens substituted exactly as
osc_bench.sh's osc_render substitutes them (same template, same ladder, same 6 ns transient, same
oscillation criterion), so the fleet runs the local bench's own deck and grade_margin_fleet.sh grades the
returned traces with the same osc_metrics / osc_margin_grade_traces code. Three things differ from a
local render, each because the deck leaves the host:

  * model paths are `$PDK_ROOT/...` (the runner resolves them) and the repo-owned inductor model is
    `.include`d from `model-inputs/` beside the deck (klt stages it);
  * the varactor model is staged in `model-inputs/` and the device section's 32 varactor instances are on
    `svar_loc`, the local copy of the PDK subckt. Stage 1 and stage 2 keep the cards they ran with (unchanged):
    at 125 C `svar_rd125.spice`, whose only change is `dsubw tnom = 125` (the ruled 'rd' variant, operator
    ruling on #50 2026-12-06); at -40 and 27 C nothing local, the instances stay on the PDK's `sg13_hv_svaricap`.
    Under --stage3 every temperature, 125 C included, is on `svar_overlay.spice`, the same subckt on the
    sanctioned `vj = 0.3357` card (issue #628; ../supply-stage3/README.md), because a varactor left on the
    PDK subckt reads the stock `vj = 0.1` card on the fleet image at every temperature;
  * every deck carries the `.nodeset` of the retained ngspice-46 operating point (issue #50: the
    runner's ngspice-47 cannot start this deck's transient operating point without it; a pure initial
    guess -- see ../pvt-grid-hot125-rd/README.md).

Corners: the stage-1 set run_pvt_sweep.sh declares (its MARGIN_* lists: the nominal corner as the
reference + MOS {ss,ff,sf,fs} x CAP {bcs,wcs} x HBT {bcs,wcs} x T {-40,125} = 33) and the DR-004
stage-2 set supply_stage2.sh enumerates (rails x {SLOW,FAST} x T {-40,125} = 8). Both lists are READ
from those two committed files, never restated here.

Usage: gen_decks.py --decks DIR --requests DIR --record-id ID [--only BASE ...]
                      [--decks-per-request N] [--timeout-s S] [--stage3]
With --stage3, render the stage-1 margin set at both off-nominal rails, skipping the eight ladders
already measured in stage 2, all on the overlaid varactor. Use fresh output directories for this run.
Writes DIR/<corner-id>.spice + DIR/model-inputs/* (the decks: an append-only netlist-snapshots/<id>/) and,
under --requests, manifest.tsv and request-margin-<k>.request.json. The requests name each deck relative
to themselves, so klt stages the deck's own include closure (model-inputs/). The job ceiling admits at
most (3600 - 120) / timeout_s decks per request.
"""
import argparse, glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.normpath(os.path.join(HERE, "..", ".."))
REPO = os.path.normpath(os.path.join(EXP, "..", ".."))
TEMPLATE = os.path.join(EXP, "testbench", "tb_vco_core_margin.spice.tmpl")
BENCH = os.path.join(EXP, "osc_bench.sh")
HOT_DIR = os.path.join(HERE, "..", "pvt-grid-hot125-rd")
STAGE3_DIR = os.path.join(HERE, "..", "supply-stage3")
MARKER = "**** begin user architecture code"
VSUP_LINE = r"^VSUP[ \t]+VDD[ \t]+0[ \t]+dc[ \t]+[-+0-9.eE]+"
PDK_REL = "$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice"


def bench_const(name):
    m = re.search(r'^%s="([^"]*)"' % re.escape(name), open(BENCH).read(), re.M)   # a trailing comment may follow
    if not m:
        sys.exit("gen_decks.py: osc_bench.sh does not define %s" % name)
    return m.group(1)


def device_section():
    """design/vco.spice's device section, derived exactly as osc_derive_body derives it."""
    out = []
    for line in open(os.path.join(REPO, "design", "vco.spice")):
        if line.startswith(MARKER):
            break
        if line.startswith("**") or re.match(r"^\s*\.save\s", line):
            continue
        out.append(line.rstrip("\n"))
    joined = "\n".join(out) + "\n"
    missing = [n for n in ("^XL1 ", "^XC1 ", "^XQ1 ", "^XQ3 ", "^RREF ", "^RTE ", "^VSUP ", "^VCT ", "^XCV")
               if not re.search(n, joined, re.M)]
    if missing:
        sys.exit("gen_decks.py: the device section of design/vco.spice lacks %s" % missing)
    return out


def r_ohm(section, name):
    """osc_body_r_ohm: an instance's resistance in ohms, engineering suffixes expanded."""
    raw = next(l.split()[3] for l in section if l.split()[0].lower() == name.lower())
    s, mult = raw.lower(), 1.0
    for suf, m in (("meg", 1e6), ("k", 1e3), ("m", 1e-3), ("u", 1e-6)):
        if s.endswith(suf):
            s, mult = s[: -len(suf)], m
            break
    return float(s) * mult


def stage1_corners():
    src = open(os.path.join(EXP, "run_pvt_sweep.sh")).read()
    lst = lambda n: re.search(r'^%s="([^"]*)"$' % n, src, re.M).group(1).split()
    out = [("vco_tt_cap_typ_hbt_typ_27c", "tt", "cap_typ", "hbt_typ", "27", "3.3")]
    for mos in lst("MARGIN_MOS"):
        for cap in lst("MARGIN_CAP"):
            for hbt in lst("MARGIN_HBT"):
                for temp in lst("MARGIN_TEMPS"):
                    out.append(("vco_%s_%s_%s_%sc" % (mos, cap, hbt, temp), mos, cap, hbt, temp, "3.3"))
    return out


def stage2_corners():
    script = 'source "%s/supply_stage2.sh"; s2_check_enumeration || exit 2; s2_enumerate_margin' % EXP
    out = []
    for line in subprocess.check_output(["bash", "-c", script], cwd=EXP).decode().split("\n"):
        if line.strip():
            proc, rail, temp, mos, cap, hbt = line.split()
            out.append(("s2_%s_%sv_%sc" % (proc, rail, temp), mos, cap, hbt, temp, rail))
    return out


def stage3_corners(nominal, measured):
    rails = sorted({rail for _, _, _, _, _, rail in measured})
    prior = {corner[1:] for corner in measured}
    corners = []
    for rail in rails:
        for _, mos, cap, hbt, temp, _ in nominal:
            point = mos, cap, hbt, temp, rail
            if point not in prior:
                base = "s3_%s_%s_%s_%sc_%sv" % point
                corners.append((base, *point))
    if len(prior) != 8 or len({c[1:] for c in corners}) != 58 or len(corners) != 58:
        sys.exit("gen_decks.py: expected 66 off-nominal margin corners, including 8 measured in stage 2")
    return corners


def rail_ic(rail):
    """osc_rail_ic: the startup .ic pair, centred on the rail with the same 10 mV perturbation."""
    nominal = float(bench_const("OSC_VDD_NOM"))
    if abs(float(rail) - nominal) < 1e-9:
        return [bench_const("OSC_IC_OUTP"), bench_const("OSC_IC_OUTN")]
    h = float(bench_const("OSC_IC_DIFF_MV")) * 1e-3 / 2
    return ["%.6g" % (float(rail) + h), "%.6g" % (float(rail) - h)]


def render(record_id, section, corner, overlay=False):
    """One ladder deck. With overlay (stage 3) the varactor is the overlaid local copy at every temperature."""
    base, mos, cap, hbt, temp, rail = corner
    corner_id = prefix = "mg_" + base
    hot = temp == "125"
    local, varactor = overlay or hot, "overlay" if overlay else ("rd125" if hot else "pdk")
    svar = "svar_overlay.spice" if overlay else "svar_rd125.spice"
    off_nominal = abs(float(rail) - float(bench_const("OSC_VDD_NOM"))) >= 1e-9
    ladder = " ".join("%d" % (r_ohm(section, "RREF") * float(s)) for s in bench_const("OSC_MARGIN_SCALES").split())
    ic_outp, ic_outn = rail_ic(rail)
    sub = {
        "@@RECORD_ID@@": record_id, "@@CORNER_ID@@": corner_id, "@@MODELS_DIR@@": PDK_REL + "/models",
        "@@HBT_SECTION@@": hbt, "@@MOS_SECTION@@": "mos_" + mos, "@@CAP_SECTION@@": cap,
        "@@IND_MODEL@@": "model-inputs/sg13g2_inductor_em.spice", "@@TEMP_C@@": temp,
        "@@IC_OUTP@@": ic_outp, "@@IC_OUTN@@": ic_outn,
        "@@OSDI_MOSVAR@@": PDK_REL + "/osdi/mosvar.osdi",
        "@@VCTRL@@": bench_const("OSC_MARGIN_VCTRL"), "@@TSTEP@@": bench_const("OSC_TSTEP"),
        "@@TSTOP@@": bench_const("OSC_MARGIN_TSTOP"), "@@TMAX@@": bench_const("OSC_TMAX"),
        "@@OUT_PREFIX@@": prefix, "@@OSC_CRIT_MULT@@": bench_const("OSC_OSC_CRIT_MULT"),
        "@@IC_DIFF_MV@@": bench_const("OSC_IC_DIFF_MV"), "@@RREF_LADDER@@": ladder,
    }
    text = open(TEMPLATE).read()
    for k, v in sub.items():
        text = text.replace(k, v)
    lines, spliced = [], 0
    for line in text.split("\n"):
        if line.strip() != "@@VCO_BODY@@":
            lines.append(line)
            continue
        for bl in section:
            if off_nominal and re.match(VSUP_LINE, bl):
                bl, n = re.subn(r"dc[ \t]+[-+0-9.eE]+", "dc " + rail, bl, count=1)
                spliced += n
            if local:
                bl = bl.replace(" sg13_hv_svaricap ", " svar_loc ")
            lines.append(bl)
    deck = "\n".join(lines) + "\n"
    ind = ".include model-inputs/sg13g2_inductor_em.spice\n"
    if local:
        if deck.count(ind) != 1 or deck.count(" svar_loc ") != 32:
            sys.exit("gen_decks.py: %s: the body did not come out as 32 instances on svar_loc" % corner_id)
        deck = deck.replace(ind, ind + ".include model-inputs/" + svar + "\n", 1)
    if off_nominal and spliced != 1:
        sys.exit("gen_decks.py: could not rewrite exactly one VSUP line for rail %s in %s" % (rail, corner_id))
    nodeset = json.loads(subprocess.check_output([sys.executable, os.path.join(HOT_DIR, "gen_nodeset.py")]))
    hint = ".nodeset\n" + "".join("+ v(%s)=%s\n" % (n, v) for n, v in nodeset.items())
    if deck.count("\n.control\n") != 1:
        sys.exit("gen_decks.py: %s: expected exactly one .control block" % corner_id)
    deck = deck.replace("\n.control\n", "\n" + hint + ".control\n", 1)
    if any("@@" in l for l in deck.split("\n") if not l.lstrip().startswith("*")):
        sys.exit("gen_decks.py: unsubstituted token left in %s" % corner_id)
    outputs = ["%s_%s_%s" % (prefix, sig, rr) for rr in ladder.split() for sig in ("vdiff", "vte", "vtail")]
    row = {"corner": corner_id, "base": base, "mos": mos, "cap": cap, "hbt": hbt, "temp": temp, "rail": rail,
           "varactor": varactor, "ladder": ladder, "prefix": prefix}
    return {"id": corner_id, "deck": corner_id + ".spice", "outputs": outputs}, deck, row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", required=True, help="where the decks and their model-inputs/ go (netlist-snapshots/<id>)")
    ap.add_argument("--requests", required=True, help="where the klt requests and manifest.tsv go (this directory)")
    ap.add_argument("--record-id", required=True)
    ap.add_argument("--stage3", action="store_true", help="render the remaining DR-009 off-nominal ladders")
    ap.add_argument("--only", nargs="*", default=None, help="render just these base ids (a probe)")
    ap.add_argument("--decks-per-request", type=int, default=5)
    ap.add_argument("--timeout-s", type=int, default=600)
    a = ap.parse_args()
    decks, reqs = os.path.abspath(a.decks), os.path.abspath(a.requests)
    if a.stage3 and any(os.path.isdir(d) and os.listdir(d) for d in (decks, reqs)):
        sys.exit("gen_decks.py: stage 3 needs fresh deck and request directories")
    os.makedirs(os.path.join(decks, "model-inputs"), exist_ok=True)
    os.makedirs(reqs, exist_ok=True)
    # the varactor staged with the decks: the card each stage ran, or (stage 3) the sanctioned overlay
    svar_src = os.path.join(STAGE3_DIR, "svar_overlay.spice") if a.stage3 else os.path.join(HOT_DIR, "svar_rd125.spice")
    for src, dst in ((os.path.join(REPO, "sim", "inductor-model", "sg13g2_inductor_em.spice"), "sg13g2_inductor_em.spice"),
                     (svar_src, os.path.basename(svar_src))):
        open(os.path.join(decks, "model-inputs", dst), "w").write(open(src).read())
    section = device_section()
    nominal, measured = stage1_corners(), stage2_corners()
    if len(nominal) != 33 or len(measured) != 8:
        sys.exit("gen_decks.py: expected 33 stage-1 and 8 stage-2 margin corners")
    if a.stage3:
        corners = [("stage3", c) for c in stage3_corners(nominal, measured)]
    else:
        corners = [("stage1", c) for c in nominal] + [("stage2", c) for c in measured]
    # The request names each deck relative to itself, so klt stages the deck's own include closure.
    rel = os.path.relpath(decks, reqs)
    units, manifest = [], []
    for stage, c in corners:
        if a.only and c[0] not in a.only:
            continue
        unit, deck, row = render(a.record_id, section, c, a.stage3)
        unit["timeout_s"] = a.timeout_s
        if os.path.exists(os.path.join(decks, unit["deck"])) and open(os.path.join(decks, unit["deck"])).read() != deck:
            sys.exit("gen_decks.py: %s already exists with other bytes; netlist-snapshots/ is append-only" % unit["deck"])
        open(os.path.join(decks, unit["deck"]), "w").write(deck)
        unit["deck"] = os.path.join(rel, unit["deck"])
        units.append(unit)
        manifest.append([stage] + [row[k] for k in ("corner", "base", "mos", "cap", "hbt", "temp", "rail", "varactor", "ladder", "prefix")])
    if not units:
        sys.exit("gen_decks.py: --only matched no corner")
    with open(os.path.join(reqs, "manifest.tsv"), "w") as f:
        f.write("stage\tcorner\tbase\tmos\tcap\thbt\ttemp_c\trail_v\tvaractor\tladder_ohm\tprefix\n")
        for m in manifest:
            f.write("\t".join(str(x) for x in m) + "\n")
    for stale in glob.glob(os.path.join(reqs, "request-margin-*.request.json")):
        os.remove(stale)
    n = 0
    for n, i in enumerate(range(0, len(units), a.decks_per_request), 1):
        req = {"backend": "batch", "engine": "ngspice", "models": {"pdk": "ihp-sg13g2"},
               "decks": units[i:i + a.decks_per_request], "options": {"timeout_s": a.timeout_s},
               "engine_version": "47"}
        with open(os.path.join(reqs, "request-margin-%d.request.json" % n), "w") as f:
            json.dump(req, f, indent=1)
            f.write("\n")
    print("wrote %d margin decks under %s and %d request(s) under %s" % (len(units), decks, n, reqs))


if __name__ == "__main__":
    main()
