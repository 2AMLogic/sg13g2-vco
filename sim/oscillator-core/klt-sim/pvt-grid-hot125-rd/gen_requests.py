#!/usr/bin/env python3
"""Write this directory's klt sim requests from the graded -40/27 C re-measure request (issue #50).

Every grid request here is the committed `../remeasure-nonhot-post79/request-remeasure-nonhot-post79.json`
(read-only input) with ONLY the differences named below, so the 125 C row is measured by the same
estimator, the same analysis and the same corner list as the -40/27 C rows it completes:

  request-hot125-rd.json               netlist -> vco_core_body_rd125.spice, T {125} C, all 10 Vctrl (450 units)
  request-row8-bandcentre-nonhot.json  Vctrl {1.65} V, T {-40, 27} C (90 units; the 5 ns grid's report.json
                                       that would carry isup_avg at band centre was never retained)
  request-probe2b-ns-rd-2ns.json       the #303 'rd' control deck (2 ns, vdiff_pp) at 27 and 125 C (2 units)
  request-probe2b-ns-pdk-2ns.json      the #303 'c0' control deck (2 ns, vdiff_pp) at 27 and 125 C (2 units)
  request-probe2-ns-pdk-10ns.json      10 ns estimator, PDK body: tt / SLOW / FAST x Vctrl {0, 3.3} x T {-40, 27} (12 units)
  request-probe2-ns-rd-10ns.json       10 ns estimator, rd body: tt / SLOW / FAST x Vctrl {0, 3.3} x T {125} (6 units)

All of them carry `options.nodeset` = the retained ngspice-46 operating point (gen_nodeset.py). WHY: the
batch image runs ngspice-47, whose first direct Newton attempt at this deck's transient operating point
fails and whose homotopy fallback hands VBIC's self-heating limiter a NaN ("Transient op failed, timestep
too small") at EVERY temperature -- probe 1 (request-probe-*.json, no nodeset) reproduced that on the fleet
for the plain body at 27 C and for the rd body at 125 C. The hint changes no netlist byte and no model: it
only gives the solve a sane start, and the controls above are what show it lands on the ngspice-46 solution.

  request-probe-pdk27.json / request-probe-rd125.json   probe 1, one unit each, NO nodeset (kept as the
                                       evidence of what the un-hinted deck does on the runner's ngspice-47)

Usage: gen_requests.py  (writes beside itself; the files are regenerated, never hand-edited)
"""
import json, os, copy, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "..", "remeasure-nonhot-post79", "request-remeasure-nonhot-post79.json")
TRACE_RD = os.path.join(HERE, "..", "hot-startup-trace", "request-rd.json")
VCTRL_10 = [0.0, 0.3, 0.6, 0.9, 1.2, 1.65, 1.8, 2.4, 3.0, 3.3]
PROBE_CORNERS = ["tt_typ_typ", "ss_wcs_wcs", "ff_bcs_bcs"]   # TYP, SLOW (DR-004 aggregate), FAST


def nodeset_rule():
    values = json.loads(subprocess.check_output([sys.executable, os.path.join(HERE, "gen_nodeset.py")]))
    return [{"match": {}, "values": values}]


def write(name, req):
    with open(os.path.join(HERE, name), "w") as f:
        json.dump(req, f, indent=1)
        f.write("\n")


def pick(req, names):
    req["corners"]["process"] = [p for p in req["corners"]["process"] if p["name"] in names]
    assert [p["name"] for p in req["corners"]["process"]] == names, "base request lacks one of %s" % names


base = json.load(open(BASE))
assert base["analysis"] == {"kind": "tran", "args": "1p 10n 0 2p"}, "base request is not the 10 ns re-measure"
assert [m["name"] for m in base["measurements"]] == [
    "t_10_periods", "vdiff_max", "vdiff_min", "vcm_max", "vcm_min", "isup_avg", "vtail_avg"], "base measurements changed"
assert len(base["corners"]["process"]) == 45, "base request does not carry the 45 process corners"
assert base["netlist"] == "vco_core_body.spice", "base request is not the PDK-body re-measure"

NS = nodeset_rule()


# engine_version pins the engine the hint was validated on (probe 2, below): if the image changes
# under a run, the pin fails closed instead of mixing engines inside one record.
ENGINE = "47"


def hinted(req, drop=()):
    req["options"]["nodeset"] = [{"match": {}, "values": {n: v for n, v in NS[0]["values"].items() if n not in drop}}]
    req["engine_version"] = ENGINE
    return req


# ---- the grids -------------------------------------------------------------------------------------
hot = hinted(copy.deepcopy(base))
hot["netlist"] = "vco_core_body_rd125.spice"
hot["corners"]["supply_v"] = {"vct": VCTRL_10}
hot["corners"]["temperature_c"] = [125]
write("request-hot125-rd.json", hot)

row8 = hinted(copy.deepcopy(base))
row8["corners"]["supply_v"] = {"vct": [1.65]}
row8["corners"]["temperature_c"] = [-40, 27]
write("request-row8-bandcentre-nonhot.json", row8)

# ---- probe 1: no hint (what the un-hinted deck does on the runner) ------------------------------------
def unhinted(req):
    """Probe 1 exactly as submitted on 2026-12-06: no hint and no engine pin (their sha256 equals the
    batch receipts' request_sha256 under evidence/probe*/)."""
    req["options"].pop("nodeset")
    req.pop("engine_version", None)
    return req


probe_pdk = unhinted(copy.deepcopy(row8))
pick(probe_pdk, ["tt_typ_typ"])
probe_pdk["corners"]["temperature_c"] = [27]
write("request-probe-pdk27.json", probe_pdk)

probe_rd = unhinted(copy.deepcopy(hot))
pick(probe_rd, ["tt_typ_typ"])
probe_rd["corners"]["supply_v"] = {"vct": [1.65]}
write("request-probe-rd125.json", probe_rd)

# ---- probe 2: the hint, against retained ngspice-46 controls -----------------------------------------
# The 2 ns control decks are the #303 files themselves (read-only, referenced in place so their
# relative includes -- ind_orig.spice, svar-rd.spice -- resolve beside them): rd = the ruled variant,
# c0 = the same deck on the PDK body. Retained ngspice-46 fleet values, job klt-sim-49870272e038 (rd)
# and klt-sim-663c8abf3d22 (c0): rd 0.5858467 V at 27 C / 0.5051826 V at 125 C; c0 0.5844139 V at 27 C
# and the first-timepoint abort at 125 C (the dsubw NaN -- a negative control: the hint must not cure it).
# The #303 bodies carry no `Bvcm`, so the hint drops its one `vcm` entry there (a hint naming an absent
# node is a klt `netlist` error -- see evidence/probe2-nodeset/, the first attempt, measured and kept).
rd2 = hinted(json.load(open(TRACE_RD)), drop=("vcm",))
rd2["netlist"] = "../hot-startup-trace/body-rd.spice"
rd2["corners"]["temperature_c"] = [27, 125]
write("request-probe2b-ns-rd-2ns.json", rd2)

pdk2 = copy.deepcopy(rd2)
pdk2["netlist"] = "../hot-startup-trace/body-c0.spice"
write("request-probe2b-ns-pdk-2ns.json", pdk2)

# Probe 2's first attempt (evidence/probe2-nodeset/): the same two 2 ns controls with the full hint
# (incl. `vcm`) and no engine pin, regenerated byte-for-byte so the receipts' request_sha256 resolve.
for name, body in (("request-probe2-ns-rd-2ns", "body-rd.spice"), ("request-probe2-ns-pdk-2ns", "body-c0.spice")):
    first = hinted(json.load(open(TRACE_RD)))
    first.pop("engine_version")
    first["netlist"] = "../hot-startup-trace/" + body
    first["corners"]["temperature_c"] = [27, 125]
    write(name + ".as-submitted.json", first)

pdk10 = hinted(copy.deepcopy(base))
pick(pdk10, PROBE_CORNERS)
pdk10["corners"]["supply_v"] = {"vct": [0.0, 3.3]}
pdk10["corners"]["temperature_c"] = [-40, 27]
write("request-probe2-ns-pdk-10ns.json", pdk10)

rd10 = copy.deepcopy(pdk10)
rd10["netlist"] = "vco_core_body_rd125.spice"
rd10["corners"]["temperature_c"] = [125]
write("request-probe2-ns-rd-10ns.json", rd10)

# Probe 2's two 10 ns requests as first submitted (no engine pin), for the receipts under
# evidence/probe2-nodeset/; the files above carry the pin every later submission uses.
for name, req in (("request-probe2-ns-pdk-10ns", pdk10), ("request-probe2-ns-rd-10ns", rd10)):
    first = copy.deepcopy(req)
    first.pop("engine_version")
    write(name + ".as-submitted.json", first)

print("nodeset: %d nodes" % len(NS[0]["values"]))
print("wrote request-hot125-rd.json (45 x %d x 1 = %d units)" % (len(VCTRL_10), 45 * len(VCTRL_10)))
print("wrote request-row8-bandcentre-nonhot.json (45 x 1 x 2 = 90 units)")
print("wrote request-probe-{pdk27,rd125}.json (1 unit each, no nodeset)")
print("wrote request-probe2b-ns-{rd,pdk}-2ns.json (2 units each), request-probe2-ns-{pdk,rd}-10ns.json (12, 6); all hinted requests pin engine_version %s" % ENGINE)
