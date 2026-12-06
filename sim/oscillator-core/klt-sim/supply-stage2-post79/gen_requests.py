#!/usr/bin/env python3
"""Write the DR-004 stage-2 supply sub-corner inputs and requests (issue #50).

The 18 sub-corners supply_stage2.sh enumerates -- rails {2.970, 3.630} V x {SLOW, TYP, FAST} x
{-40, 27, 125} C, the process vertices aggregate -- each over the 10-point Vctrl axis: 180 units in four
klt sim requests. Every request is the committed ../remeasure-nonhot-post79/request-remeasure-nonhot-
post79.json (read-only) with only these differences, so stage 2 is measured by the estimator, the analysis
and the measurement set stage 1 was measured with:

  netlist       one body per (rail, varactor), derived from the stage-1 body by exactly the two edits
                run_supply_stage2.sh's osc_render makes for a non-nominal rail -- the one
                `VSUP VDD 0 dc <v>` line rewritten to the sub-corner rail, and the startup .ic centred on
                that rail with the same 10 mV perturbation (osc_rail_ic). At 125 C the same body with its
                32 varactor instances on `svar_loc` (the ruled 'rd' variant), exactly as the stage-1
                hot-row body differs from the stage-1 PDK body;
  corners       the three aggregate vertices, by their section triples;
  options       the ngspice-46 operating point as `options.nodeset`, and engine_version "47" (the fleet's
                ngspice-47 cannot start this deck without the hint; ../pvt-grid-hot125-rd/README.md).

Run gen.sh, not this file: it regenerates ../pvt-grid-hot125-rd first. Each body is checked by undoing its
declared edits and requiring the stage-1 PDK body byte for byte.
"""
import copy, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOT = os.path.normpath(os.path.join(HERE, "..", "pvt-grid-hot125-rd"))
BASE = os.path.join(HERE, "..", "remeasure-nonhot-post79", "request-remeasure-nonhot-post79.json")
VCTRL_10 = [0.0, 0.3, 0.6, 0.9, 1.2, 1.65, 1.8, 2.4, 3.0, 3.3]


def put(name, obj):
    path = os.path.join(HERE, name)
    with open(path, "w") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f, indent=1)
            f.write("\n")


base = json.load(open(BASE))
assert base["analysis"] == {"kind": "tran", "args": "1p 10n 0 2p"} and len(base["corners"]["process"]) == 45
by_name = {p["name"]: p for p in base["corners"]["process"]}
nodeset = json.loads(subprocess.check_output([sys.executable, os.path.join(HOT, "gen_nodeset.py")]))
hint = [{"match": {}, "values": nodeset}]
diff_mv = float(re.search(r'^OSC_IC_DIFF_MV="([^"]*)"',
                          open(os.path.join(HERE, "..", "..", "osc_bench.sh")).read(), re.M).group(1))

script = 'source "%s/supply_stage2.sh"; s2_check_enumeration || exit 2; echo "${S2_RAILS}"; s2_enumerate' % (
    os.path.normpath(os.path.join(HERE, "..", "..")))
lines = subprocess.check_output(["bash", "-c", script], cwd=HERE).decode().split("\n")
rails, points = lines[0].split(), [l.split() for l in lines[1:] if l.strip()]
assert len(points) == 18 and len(rails) == 2, (len(points), rails)

put("sg13g2_inductor_em.spice", open(os.path.join(HOT, "sg13g2_inductor_em.spice")).read())
put("svar_rd125.spice", open(os.path.join(HOT, "svar_rd125.spice")).read())
stage1 = open(os.path.join(HOT, "vco_core_body.spice")).read()

stage1_ic = re.search(r"^\.ic .*$", stage1, re.M).group(0)
inc = ".include sg13g2_inductor_em.spice\n"


def derive(text, rail, hot):
    """The body for one (rail, varactor): osc_render's two rail edits, then the 'rd' swap."""
    text, n = re.subn(r"^(VSUP[ \t]+VDD[ \t]+0[ \t]+dc[ \t]+)[0-9.]+", r"\g<1>" + rail, text, count=1, flags=re.M)
    assert n == 1, "exactly one VSUP line must be rewritten"
    h = diff_mv * 1e-3 / 2
    text, n = re.subn(r"^\.ic .*$", ".ic v(OUTP)=%.6g v(OUTN)=%.6g" % (float(rail) + h, float(rail) - h),
                      text, count=1, flags=re.M)
    assert n == 1, "exactly one .ic line must be rewritten"
    if hot:
        assert text.count(inc) == 1 and text.count(" sg13_hv_svaricap ") == 32
        text = text.replace(inc, inc + ".include svar_rd125.spice\n", 1).replace(" sg13_hv_svaricap ", " svar_loc ")
    return text


def reverse(text, rail, hot):
    """Undo the declared edits: the result must be the stage-1 PDK body byte for byte."""
    if hot:
        text = text.replace(".include svar_rd125.spice\n", "", 1).replace(" svar_loc ", " sg13_hv_svaricap ")
    text = re.sub(r"^(VSUP[ \t]+VDD[ \t]+0[ \t]+dc[ \t]+)[0-9.]+", r"\g<1>3.3", text, count=1, flags=re.M)
    return re.sub(r"^\.ic .*$", stage1_ic, text, count=1, flags=re.M)


bodies, units = {}, 0
for rail in rails:
    # one request per (rail, varactor): the PDK body carries both non-hot temperatures, the rd body the hot one
    for hot, temps in ((False, ["-40", "27"]), (True, ["125"])):
        name = "vco_core_body_rail%s%s.spice" % (rail.replace(".", "p"), "_rd125" if hot else "")
        text = derive(stage1, rail, hot)
        assert reverse(text, rail, hot) == stage1, name
        put(name, text)
        bodies[(rail, hot)] = name
        # a stage-1 corner is named mos + the cap and hbt section suffixes: ss + cap_wcs + hbt_wcs = ss_wcs_wcs
        names = ["%s_%s_%s" % (mos, cap[len("cap_"):], hbt[len("hbt_"):])
                 for proc, r, t, mos, cap, hbt in points if r == rail and t == temps[0]]
        assert len(names) == 3
        req = copy.deepcopy(base)
        req["netlist"] = name
        req["engine_version"] = "47"
        req["options"]["nodeset"] = hint
        req["corners"]["process"] = [by_name[n] for n in names]
        req["corners"]["supply_v"] = {"vct": VCTRL_10}
        req["corners"]["temperature_c"] = [int(t) for t in temps]
        units += len(names) * len(VCTRL_10) * len(temps)
        put("request-stage2-rail%s-%s.json" % (rail.replace(".", "p"), "hot125-rd" if hot else "tneg40p27"), req)
assert units == 180, units
print("wrote %d bodies and request-stage2-rail{2p970,3p630}-{tneg40p27,hot125-rd}.json (%d units)" % (len(bodies), units))
