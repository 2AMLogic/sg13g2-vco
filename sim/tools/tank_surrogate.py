"""Shared surrogate passive-tank deck, request, and cell metadata builder
for the tank A/B benches (issues #79, #95, #420, and #494).

Both sim/bn-substrate-tank/make_requests.py and
sim/tank-stub-load/make_requests.py build standalone AC requests around the
same passive-tank surrogate so their records can be read together:

  - EM-fitted spiral inductors XL1/XL2 (inlined from
    sim/inductor-model/sg13g2_inductor_em.spice)
  - MIM capacitor XC1 (cap_cmim, default 3.65x3.65 um)
  - Varactor array (default 16 cells/side) whose OSDI MOS core is replaced by
    a lumped series R-C from the committed varactor characterization record
    (sim/varactor-characterization/records/20260927-081226-f88eb89.csv,
    mos small, 27 C, V_rec = 3.3 - Vctrl), wrapped in the PDK subcircuit's
    verbatim dsubw/rsubw parasitics with the issue #95 vj overlay from
    sim/tools/svaricap_overlay.py
  - Differential 1 A AC current probe and standard 9-corner (3 cap process x
    3 temperature) AC sweep request

Both consumers run under `python3 -I` (isolated mode), so they load this
module by path with importlib.util -- the same pattern as record_inventory.py
and svaricap_overlay.py.
"""
import importlib.util
import json
import math
import os

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(_TOOLS_DIR, "..", ".."))

_spec = importlib.util.spec_from_file_location(
    "svaricap_overlay", os.path.join(_TOOLS_DIR, "svaricap_overlay.py"))
overlay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(overlay)
DSUBW_CARD = overlay.overlaid_card()   # raises if the inline v0.3.0 text is not the expected card

VARACTOR_CSV_REL = "sim/varactor-characterization/records/20260927-081226-f88eb89.csv"
VARACTOR_SOURCE = VARACTOR_CSV_REL + " mos small 27C"
IND_SPICE_REL = "sim/inductor-model/sg13g2_inductor_em.spice"

# (c_5ghz_f, q_5ghz) at 27 C from the varactor record, key (mos corner, V_rec).
# The record's control voltage V_rec is applied to the WELL with the gates at
# 0 V.  In the netlist the gates sit at Vctrl and the well at 3.3 V, so
# V_rec = 3.3 - Vctrl: Vctrl 0.0 -> V_rec 3.3 ; 1.5 -> 1.8 ; 3.3 -> 0.0.
ROWS = {}
with open(os.path.join(REPO, VARACTOR_CSV_REL)) as _fh:
    for _ln in _fh.read().splitlines()[1:]:
        _f = _ln.split(",")
        if _f[0] == "mos" and _f[1] == "small" and _f[3] == "27":
            ROWS[(_f[2], round(float(_f[4]), 2))] = (float(_f[8]), float(_f[12]))

W5 = 2 * math.pi * 5e9
VCTRL_TO_VREC = {0.0: 3.3, 1.5: 1.8, 3.3: 0.0}
# (mos corner, Vctrl) set: tt at three Vctrl; ss/ff at band-centre Vctrl 1.5.
POINTS = [("tt", 0.0), ("tt", 1.5), ("tt", 3.3), ("ss", 1.5), ("ff", 1.5)]
DEFAULT_TEMPS = (-40, 27, 125)

with open(os.path.join(REPO, IND_SPICE_REL)) as _fh:
    IND = _fh.read()


def render_deck(header_lines, c, r, vc, *, bn_to_tank=False, ncells=16,
                mim_str="3.65e-6", extra_elements=""):
    header = header_lines if isinstance(header_lines, str) else "\n".join(header_lines)
    cells = []
    for side, node in (("P", "OUTP"), ("N", "OUTN")):
        bn_node = node if bn_to_tank else "0"
        for i in range(1, ncells + 1):
            # subckt pins: G W bn
            cells.append(f"XCV{side}{i} VCTRL {node} {bn_node} svar")
    extra = extra_elements
    if extra and not extra.endswith("\n"):
        extra += "\n"
    return f"""{header}
{IND}
* PDK svaricap well parasitics, verbatim from sg13g2_svaricaphv_mod.lib,
* around a lumped R-C standing in for the OSDI MOS core (see make_requests.py)
* OVERLAID card (issue #95): v0.3.0 text with only vj 0.1 -> 0.3357 (IHP-Open-PDK
* PR #1102, merge 0243d867c6b7493526b141d2e4d74afa027e5b8e); v0.3.0 is NaN above ~52 C
{DSUBW_CARD}
.subckt svar G W bn
.param l=0.3e-6 w=3.74e-6 Nx=1 Ny=1
.param rsubw0=0.2596 rsubwf=0.0009212 rsubwexp=0.6952
Rcore W n1 {r:.6g}
Ccore n1 G {c:.6g}
dsubw W1 W dsubw off area = '(((Nx*0.38u)+(Nx*l))+1.11u)*(Ny*(w+0.97u))' pj = '2*((((Nx*0.38u)+(Nx*l))+1.11u)+(Ny*(w+0.97u)))'
rsubw W1 bn r = '(rsubw0/(sqrt(pow(Nx, rsubwexp))))/(w+rsubwf)'
.ends svar
VDD VDD 0 dc 3.3
VCT VCTRL 0 dc {vc}
XL1 VDD OUTP 0 inductor w=8.22e-6 s=3.74e-6 d=141.975e-6 nr_r=4 m=1
XL2 VDD OUTN 0 inductor w=8.22e-6 s=3.74e-6 d=141.975e-6 nr_r=4 m=1
XC1 OUTP OUTN cap_cmim w={mim_str} l={mim_str} m=1
{chr(10).join(cells)}
{extra}* AC probe: 1 A differential current, so v(zd) IS the differential impedance
Iac OUTN OUTP dc 0 ac 1
Ezd ZD 0 OUTP OUTN 1
Rzd ZD 0 1G
"""


def build_request(temps=DEFAULT_TEMPS):
    meas = [
        ("zpk", "ohm", ".meas ac zpk MAX vm(zd) FROM=1g TO=12g"),
        ("f0", "Hz", ".meas ac f0 WHEN vp(zd)=0 FALL=1"),
        ("f_p45", "Hz", ".meas ac f_p45 WHEN vp(zd)=0.78539816 FALL=1"),
        ("f_m45", "Hz", ".meas ac f_m45 WHEN vp(zd)=-0.78539816 FALL=1"),
    ]
    return {
        "netlist": "tank.spice",
        "engine": "ngspice",
        "models": {"pdk": "ihp-sg13g2", "lib": "libs.tech/ngspice/models/cornerCAP.lib"},
        "corners": {
            "process": [{"name": s, "sections": [s]} for s in ("cap_typ", "cap_bcs", "cap_wcs")],
            "temperature_c": list(temps),
        },
        "analysis": {"kind": "ac", "args": "lin 5501 1g 12g"},
        "measurements": [{"name": a, "unit": u, "spice": s} for a, u, s in meas],
        "options": {
            "timeout_s": 900,
            "keep_artifacts": True,
            "ngspice_init": ["set ngbehavior=hsa"],
        },
    }


def emit_unit(out_dir, name, mos, vc, header_lines, *, temps=DEFAULT_TEMPS,
              bn_to_tank=False, ncells=16, mim_um=3.65, mim_str=None,
              extra_elements="", extra_cell=None):
    c, q = ROWS[(mos, VCTRL_TO_VREC[vc])]
    r = 1.0 / (W5 * c * q)
    mim_s = "%ge-6" % mim_um if mim_str is None else mim_str
    d = os.path.join(out_dir, name, f"{mos}_v{vc}")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "tank.spice"), "w") as fh:
        fh.write(render_deck(header_lines, c, r, vc, bn_to_tank=bn_to_tank,
                             ncells=ncells, mim_str=mim_s,
                             extra_elements=extra_elements))
    with open(os.path.join(d, "request.json"), "w") as fh:
        json.dump(build_request(temps), fh, indent=2)
    cell = {
        "variant": name,
        "mos": mos,
        "vctrl": vc,
        "c_cell_f": c,
        "q5": q,
        "r_cell_ohm": r,
        "dsubw_overlay": {
            "change": "vj 0.1 -> 0.3357",
            "tool": "sim/tools/svaricap_overlay.py",
            "upstream_issue": "IHP-GmbH/IHP-Open-PDK#1098",
            "upstream_pull_request": "IHP-GmbH/IHP-Open-PDK#1102",
            "upstream_merge_commit": overlay.UPSTREAM["merge_commit"],
            "v030_card": overlay.V030_DSUBW_CARD,
            "card": DSUBW_CARD,
        },
        "cells_per_side": ncells,
        "mim_side_um": mim_um,
    }
    if extra_cell:
        cell.update(extra_cell)
    cell["source"] = VARACTOR_SOURCE
    with open(os.path.join(d, "cell.json"), "w") as fh:
        json.dump(cell, fh, indent=2)
