#!/usr/bin/env python3
"""Write the DR-009 stage-3 supply-cross inputs and requests (issues #595, #628).

DR-009 requires the full MOS x MIM x HBT x T grid (the 135-point stage-1 grid, 45 process corners x 3 temperatures)
crossed with the three rails {2.970, 3.300, 3.630} V = 405 model-grid points. The 3.300 V third is stage 1 (graded,
unchanged). The 2.970 and 3.630 V thirds are 270 model-grid points; the 6 of them that are the stage-2 aggregate
vertices (SLOW/TYP/FAST x 3 temperatures x 2 rails = 18 points) already ran as stage 2 and are valid evidence, not
re-run (DR-009 Decision 2). Remaining: 252 model-grid points x the 10-point Vctrl axis = 2520 units, in four request
families (rail x {-40/27 C, 125 C}) that gen below splits no further; klt --max-units-per-job shards them.

Every request is the committed ../remeasure-nonhot-post79/request-remeasure-nonhot-post79.json with only the
differences ../supply-stage2-post79/gen_requests.py documents (rail-edited body, the ngspice-46 operating point as
options.nodeset, engine_version "47"), and one more that is stage 3's own (issue #634): two measurements are
appended, `vtail_min` and `vtail_max` (MIN and MAX of v(tail) over the same 5-10 ns window). Row 7's compliance
condition, (VDD + Vpp_diff/4) - V(TAIL)_min <= 2.2 V, needs the cycle minimum, and its sampling bound needs the
tail's peak-to-peak; the base request measures only the average. Deck, model card, analysis and the existing
measurements are unchanged.

The varactor (issue #628). Every request, at all three temperatures, runs its 32 varactor cells on `svar_loc`, the
PDK subckt carried with the deck, whose `dsubw` card is the sanctioned overlay (sim/README.md, "Model overlay
policy"): `vj = 0.3357`, no `tnom` override. The card's text is printed by sim/tools/svaricap_overlay.py and is never
restated here. Stage 2 ran the two older cards and is unchanged: the PDK's stock card from $PDK_ROOT at -40/27 C, and
the ruled `tnom = 125` card at 125 C. A varactor left on `sg13_hv_svaricap` reads that stock card on the fleet image,
so stage 3 moves every temperature onto the local copy.

  svar_overlay.spice           stage 2's svar_rd125.spice with its one `dsubw` card line replaced by the overlay
                               card; putting the old line back gives stage 2's file byte for byte
  vco_core_body_rail<R>.spice  stage 2's PDK-varactor body for rail R with the overlay include added and the 32
                               varactor instances moved to svar_loc; undoing both gives stage 2's body byte for
                               byte, and the result is also stage 2's _rd125 body with its include renamed, so one
                               body per rail serves both temperature families

gen.sh runs this file and then check_decks.py, which refuses any deck that does not carry the overlay.
Run gen.sh, not this file.
"""
import copy, json, os, re, subprocess, sys
from importlib import util as importlib_util

HERE = os.path.dirname(os.path.abspath(__file__))
HOT = os.path.normpath(os.path.join(HERE, "..", "pvt-grid-hot125-rd"))
STAGE2 = os.path.normpath(os.path.join(HERE, "..", "supply-stage2-post79"))
BASE = os.path.join(HERE, "..", "remeasure-nonhot-post79", "request-remeasure-nonhot-post79.json")
VCTRL_10 = [0.0, 0.3, 0.6, 0.9, 1.2, 1.65, 1.8, 2.4, 3.0, 3.3]

INC_IND = ".include sg13g2_inductor_em.spice\n"
INC_RD125 = ".include svar_rd125.spice\n"
INC_OVERLAY = ".include svar_overlay.spice\n"
CARD_LINE = r"^\.model dsubw d .*$"
# row 7 compliance (issue #634): appended to the base request's measurements
TAIL_MEAS = [{"name": "vtail_%s" % k, "unit": "V",
              "spice": ".meas tran vtail_%s %s v(tail) FROM=5n TO=10n" % (k, k.upper())} for k in ("min", "max")]


def put(name, obj):
    path = os.path.join(HERE, name)
    with open(path, "w") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f, indent=1)
            f.write("\n")


def overlay_module():
    """sim/tools/svaricap_overlay.py, the one source of the overlay text, loaded by path (-I safe)."""
    path = os.path.normpath(os.path.join(HERE, "..", "..", "..", "tools", "svaricap_overlay.py"))
    spec = importlib_util.spec_from_file_location("svaricap_overlay", path)
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def overlaid_subckt(rd_text, overlay):
    """svar_overlay.spice: stage 2's local varactor copy with its `dsubw` card replaced by the overlay's."""
    old = re.findall(CARD_LINE, rd_text, re.M)
    # the card being retired is exactly the v0.3.0 card with `tnom = 125` put in front
    assert old == [overlay.V030_DSUBW_CARD.replace(".model dsubw d ", ".model dsubw d tnom = 125 ", 1)], old
    card = overlay.overlaid_card()
    text, n = re.subn(CARD_LINE, lambda _: card, rd_text, flags=re.M)
    assert n == 1 and text.count(card) == 1
    assert text.replace(card, old[0], 1) == rd_text
    return text


def on_overlay(pdk_body):
    """The stage-3 body for one rail: stage 2's PDK-varactor body on the local overlaid subckt."""
    assert pdk_body.count(INC_IND) == 1 and pdk_body.count(" sg13_hv_svaricap ") == 32
    text = pdk_body.replace(INC_IND, INC_IND + INC_OVERLAY, 1).replace(" sg13_hv_svaricap ", " svar_loc ")
    assert text.replace(INC_OVERLAY, "", 1).replace(" svar_loc ", " sg13_hv_svaricap ") == pdk_body
    return text


base = json.load(open(BASE))
assert base["analysis"] == {"kind": "tran", "args": "1p 10n 0 2p"} and len(base["corners"]["process"]) == 45
by_name = {p["name"]: p for p in base["corners"]["process"]}
nodeset = json.loads(subprocess.check_output([sys.executable, os.path.join(HOT, "gen_nodeset.py")]))
hint = [{"match": {}, "values": nodeset}]

script = 'source "%s/supply_stage2.sh"; s2_check_enumeration || exit 2; echo "${S2_RAILS}"; s2_enumerate' % (
    os.path.normpath(os.path.join(HERE, "..", "..")))
lines = subprocess.check_output(["bash", "-c", script], cwd=HERE).decode().split("\n")
rails, points = lines[0].split(), [l.split() for l in lines[1:] if l.strip()]
assert len(points) == 18 and len(rails) == 2, (len(points), rails)

put("sg13g2_inductor_em.spice", open(os.path.join(STAGE2, "sg13g2_inductor_em.spice")).read())
put("svar_overlay.spice", overlaid_subckt(open(os.path.join(STAGE2, "svar_rd125.spice")).read(), overlay_module()))

vertex = set()  # the stage-2 aggregate vertices' corner names: already run, not re-run
for proc, r, t, mos, cap, hbt in points:
    vertex.add("%s_%s_%s" % (mos, cap[len("cap_"):], hbt[len("hbt_"):]))
assert len(vertex) == 3

bodies, units = {}, 0
for rail in rails:
    # one body per rail, shared by both temperature families: the varactor no longer depends on the temperature
    name = "vco_core_body_rail%s.spice" % rail.replace(".", "p")
    body = on_overlay(open(os.path.join(STAGE2, name)).read())
    assert body == open(os.path.join(STAGE2, name[:-len(".spice")] + "_rd125.spice")).read().replace(INC_RD125, INC_OVERLAY, 1)
    put(name, body)
    bodies[rail] = name
    for hot, temps in ((False, ["-40", "27"]), (True, ["125"])):
        names = [p["name"] for p in base["corners"]["process"] if p["name"] not in vertex]
        assert len(names) == 42
        req = copy.deepcopy(base)
        req["netlist"] = name
        req["engine_version"] = "47"
        req["measurements"] += copy.deepcopy(TAIL_MEAS)
        req["options"]["nodeset"] = hint
        req["corners"]["process"] = [by_name[n] for n in names]
        req["corners"]["supply_v"] = {"vct": VCTRL_10}
        req["corners"]["temperature_c"] = [int(t) for t in temps]
        units += len(names) * len(VCTRL_10) * len(temps)
        put("request-stage3-rail%s-%s.json" % (rail.replace(".", "p"), "hot125" if hot else "tneg40p27"), req)
assert units == 2520, units
print("wrote svar_overlay.spice, %d bodies and request-stage3-rail{2p970,3p630}-{tneg40p27,hot125}.json (%d units)"
      % (len(bodies), units))
