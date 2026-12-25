#!/usr/bin/env python3
"""Build the paired card-shift probe of issue #628: the same few points with the varactor card stage 1 and stage 2
ran with, and with the sanctioned overlay stage 3 runs with.

Stage 1 and stage 2 measured the -40/27 C points on the PDK's stock `dsubw` card (`vj = 0.1`, read from $PDK_ROOT
through `sg13_hv_svaricap`) and the 125 C points on the ruled `tnom = 125` card (`svar_rd125.spice`). Stage 3
measures every point on the overlay (`vj = 0.3357`, `svar_overlay.spice`). The escalation report compares a stage-3
margin with the stage-1 margin at the matching nominal-rail point, so the card shift is inside every compared movement.
This probe measures it on a small set, each point with both cards.

Points: the three stage-2 aggregate vertices (SLOW, TYP, FAST; their section triples are read from the stage-1
re-measure request, the base of every stage-3 request, never restated) x both off-nominal rails x {-40, 27, 125} C
x Vctrl {0.0, 1.65, 3.3} V (the band ends and the band centre: row 1's f_min/f_max and row 8's power points), x the
card stage 1/2 used at that temperature and the overlay: 3 x 2 x 3 x 3 x 2 = 108 units. Every body is a committed file, verbatim: stage 2's for the older cards,
stage 3's for the overlay. The older cards are the bytes `supply-stage3/` carried before #628 (it copied stage 2's).

    request-pdk-<V>-<R>.json      stage 2's vco_core_body_rail<R>.spice          at -40 and 27 C
    request-rd125-<V>-<R>.json    stage 2's vco_core_body_rail<R>_rd125.spice    at 125 C
    request-overlay-<V>-<R>.json  stage 3's vco_core_body_rail<R>.spice          at all three temperatures

Why the bodies are prefixed with three .lib lines and the requests carry no corners.process: klt 0.9.2's local
backend ignores `corners.process[]` altogether, so each body names its vertex's section libraries itself, as
absolute paths under --pdk-root. That is exactly how the fleet runner composes a corner deck (three .lib lines,
then the netlist: see any retained corner.cir under ../supply-stage2-post79/evidence/), so the engine sees the
deck the fleet would run.

Usage: gen_probe.py --pdk-root DIR [--out DIR]      (default OUT: this directory; run_probe.sh runs the requests)
"""
import argparse, copy, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE3 = os.path.normpath(os.path.join(HERE, ".."))
STAGE2 = os.path.normpath(os.path.join(STAGE3, "..", "supply-stage2-post79"))
BASE = os.path.join(STAGE3, "..", "remeasure-nonhot-post79", "request-remeasure-nonhot-post79.json")
PDK = "ihp-sg13g2"
VERTICES = (("SLOW", "ss_wcs_wcs"), ("TYP", "tt_typ_typ"), ("FAST", "ff_bcs_bcs"))
RAILS = ("2.970", "3.630")
VCTRL = ("0.0", "1.65", "3.3")
INDUCTOR = "sg13g2_inductor_em.spice"
# card -> where its bytes are committed, the body, the varactor file staged beside it, the temperatures it was the
# stage-1/2 card at (the overlay: all three)
CARDS = {
    "pdk": (STAGE2, "vco_core_body_rail%s.spice", None, [-40, 27]),
    "rd125": (STAGE2, "vco_core_body_rail%s_rd125.spice", "svar_rd125.spice", [125]),
    "overlay": (STAGE3, "vco_core_body_rail%s.spice", "svar_overlay.spice", [-40, 27, 125]),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdk-root", required=True, help="an IHP-Open-PDK install: <DIR>/%s/libs.tech/ngspice/models" % PDK)
    ap.add_argument("--out", default=HERE)
    a = ap.parse_args()
    for src, _, svar, _ in CARDS.values():
        for staged in [INDUCTOR] + ([svar] if svar else []):
            with open(os.path.join(src, staged), "rb") as f, open(os.path.join(a.out, staged), "wb") as g:
                g.write(f.read())
    with open(BASE) as f:
        sections = {p["name"]: p["sections"] for p in json.load(f)["corners"]["process"]}
    units, requests = 0, 0
    for rail in RAILS:
        with open(os.path.join(STAGE3, "request-stage3-rail%s-tneg40p27.json" % rail.replace(".", "p"))) as f:
            stage3 = json.load(f)
        for vertex, corner in VERTICES:
            libs = "".join('.lib "%s/%s/%s" %s\n' % (os.path.abspath(a.pdk_root), PDK, s["lib"], s["section"])
                           for s in sections[corner])
            assert len(sections[corner]) == 3
            for card, (src, body, _, temps) in CARDS.items():
                name = "%s-%s-%s" % (card, vertex, rail.replace(".", "p"))
                with open(os.path.join(src, body % rail.replace(".", "p"))) as f:
                    text = f.read()
                with open(os.path.join(a.out, "body-%s.spice" % name), "w") as f:
                    f.write(libs + text)
                req = copy.deepcopy(stage3)
                req["netlist"] = "body-%s.spice" % name
                # the probe ran the seven measurements the stage-3 requests had before issue #634 added the tail extrema
                req["measurements"] = [m for m in req["measurements"] if m["name"] not in ("vtail_min", "vtail_max")]
                req["corners"] = {"supply_v": {"vct": [float(v) for v in VCTRL]}, "temperature_c": temps}
                req["options"]["threads_per_worker"] = 1     # one single-threaded ngspice per worker on a shared host
                with open(os.path.join(a.out, "request-%s.json" % name), "w") as f:
                    json.dump(req, f, indent=1)
                    f.write("\n")
                units += len(VCTRL) * len(temps)
                requests += 1
    assert units == 108 and requests == 18, (units, requests)
    print("wrote %d probe bodies and requests (%d units)" % (requests, units))


if __name__ == "__main__":
    main()
