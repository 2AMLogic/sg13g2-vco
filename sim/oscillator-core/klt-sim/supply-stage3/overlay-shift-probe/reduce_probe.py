#!/usr/bin/env python3
"""Reduce the paired card-shift probe's reports (issue #628) to three CSVs beside this file. No simulator.

Usage: reduce_probe.py REPORTS_DIR          (what run_probe.sh wrote: <card>-<vertex>-<rail>/report.json)

  units.csv        one row per unit: the card, the point, and the three quantities the escalation report compares,
                   with the estimator grade_fleet_grid.py uses -- f = 10 / t_10_periods, Vpp = vdiff_max - vdiff_min,
                   P_core = |isup_avg| x rail
  shift.csv        the pairs: for every (vertex, rail, temperature, Vctrl) the stage-1/2 card's values, the
                   overlay's, and overlay - old, in GHz, V, A and mW
  known-answer.csv every older-card unit against the stage-2 fleet report that measured the same unit with the
                   same card (../supply-stage2-post79/evidence/): the largest relative difference over the seven
                   measurements. The local engine must reproduce the fleet's numbers, or the shift measured here
                   would not be the fleet's shift; the script exits 1 if any difference exceeds 1e-6.
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE2_EVIDENCE = os.path.normpath(os.path.join(HERE, "..", "..", "supply-stage2-post79", "evidence"))
RAILS = (2.970, 3.630)
RAIL_OF = {"2p970": 2.970, "3p630": 3.630}
VERTICES = ("SLOW", "TYP", "FAST")
CORNER_OF = {"SLOW": "ss_wcs_wcs", "TYP": "tt_typ_typ", "FAST": "ff_bcs_bcs"}
OLD_CARD = {-40: "pdk", 27: "pdk", 125: "rd125"}
MEASURES = ("t_10_periods", "vdiff_max", "vdiff_min", "vcm_max", "vcm_min", "isup_avg", "vtail_avg")


def units(report_dir):
    """(card, vertex, rail) -> {(temp, vct): {measurement: value}} for one request's report."""
    with open(os.path.join(report_dir, "report.json")) as f:
        report = json.load(f)
    card, vertex, railp = os.path.basename(report_dir).split("-")
    out = {}
    for corner in report["corners"]:
        if corner["status"] != "pass":
            sys.exit("reduce_probe.py: %s unit %s is %s, not pass" % (report_dir, corner["corner_id"], corner["status"]))
        assert (corner["temperature_c"], corner["supply_v"]["vct"]) not in out
        out[(corner["temperature_c"], corner["supply_v"]["vct"])] = {m["name"]: m["value"] for m in corner["measurements"]}
    return card, vertex, RAIL_OF[railp], out


def quantities(m, rail):
    """f [GHz], Vpp [V], I_supply [A], P_core [mW]: grade_fleet_grid.py's own reductions."""
    return 10.0 / m["t_10_periods"] / 1e9, m["vdiff_max"] - m["vdiff_min"], -m["isup_avg"], -m["isup_avg"] * rail * 1e3


def stage2_units():
    """{(corner, rail, temp, vct): {measurement: value}} over the committed stage-2 fleet reports."""
    out = {}
    for name in sorted(os.listdir(STAGE2_EVIDENCE)):
        if not os.path.isfile(os.path.join(STAGE2_EVIDENCE, name, "report.json")):
            continue
        railp = name.split("-rail")[1].split("-")[0]
        with open(os.path.join(STAGE2_EVIDENCE, name, "report.json")) as f:
            for corner in json.load(f)["corners"]:
                key = (corner["process"], RAIL_OF[railp], corner["temperature_c"], corner["supply_v"]["vct"])
                out[key] = {m["name"]: m["value"] for m in corner["measurements"]}
    assert len(out) == 180, len(out)
    return out


def main(reports):
    probe = {}
    for name in sorted(os.listdir(reports)):
        if not os.path.isfile(os.path.join(reports, name, "report.json")):
            continue
        card, vertex, rail, table = units(os.path.join(reports, name))
        for (temp, vct), m in table.items():
            probe[(card, vertex, rail, temp, vct)] = m
    pairs = [(v, r, t, c) for v in VERTICES for r in RAILS for t in (-40, 27, 125) for c in (0.0, 1.65, 3.3)]
    assert len(probe) == 2 * len(pairs) == 108, len(probe)

    with open(os.path.join(HERE, "units.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["card", "vertex", "rail_v", "temp_c", "vct_v", "status", "f_ghz", "vpp_v", "isup_a", "p_core_mw", "t_10_periods_s"])
        for (card, vertex, rail, temp, vct), m in sorted(probe.items()):
            g, vpp, isup, p = quantities(m, rail)
            w.writerow([card, vertex, "%.3f" % rail, temp, "%.2f" % vct, "pass", "%.6f" % g, "%.6f" % vpp, "%.6e" % isup,
                        "%.4f" % p, "%.5e" % m["t_10_periods"]])

    with open(os.path.join(HERE, "shift.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vertex", "rail_v", "temp_c", "vct_v", "old_card", "f_old_ghz", "f_overlay_ghz", "df_mhz", "df_rel",
                    "vpp_old_v", "vpp_overlay_v", "dvpp_mv", "isup_old_a", "isup_overlay_a", "disup_pct", "p_core_old_mw",
                    "p_core_overlay_mw", "dp_core_mw"])
        for vertex, rail, temp, vct in pairs:
            old = quantities(probe[(OLD_CARD[temp], vertex, rail, temp, vct)], rail)
            new = quantities(probe[("overlay", vertex, rail, temp, vct)], rail)
            w.writerow([vertex, "%.3f" % rail, temp, "%.2f" % vct, OLD_CARD[temp]]
                       + ["%.6f" % old[0], "%.6f" % new[0], "%.3f" % ((new[0] - old[0]) * 1e3), "%.2e" % ((new[0] - old[0]) / old[0]),
                          "%.6f" % old[1], "%.6f" % new[1], "%.3f" % ((new[1] - old[1]) * 1e3),
                          "%.6e" % old[2], "%.6e" % new[2], "%.3f" % ((new[2] - old[2]) / old[2] * 100),
                          "%.4f" % old[3], "%.4f" % new[3], "%.4f" % (new[3] - old[3])])

    fleet, worst = stage2_units(), 0.0
    with open(os.path.join(HERE, "known-answer.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["card", "vertex", "rail_v", "temp_c", "vct_v", "max_rel_diff_over_7_measurements"])
        for (card, vertex, rail, temp, vct), m in sorted(probe.items()):
            if card == "overlay":
                continue
            ref = fleet[(CORNER_OF[vertex], rail, temp, vct)]
            diff = max(abs(m[k] - ref[k]) / abs(ref[k]) if ref[k] else float(m[k] != ref[k]) for k in MEASURES)
            worst = max(worst, diff)
            w.writerow([card, vertex, "%.3f" % rail, temp, "%.2f" % vct, "%.1e" % diff])
    print("known answer: %d older-card units reproduce the stage-2 fleet reports, largest relative difference %.1e"
          % (len(pairs), worst))
    return worst > 1e-6


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
