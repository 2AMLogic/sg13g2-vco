#!/usr/bin/env python3
"""125 C mixed-card reading of rows 1 and 7 swing (supply-stage3/README.md).

Usage: shift_envelope.py ESCALATION.csv OUT.csv
Reads each 125 C row-1 / row-7-swing comparison as printed, then with the
stage-3 margin moved back by the overlay-shift probe's envelope for its rail.
The 18 stage-2 vertices are already on the ruled card and are not moved.
"""
import csv
import sys

# (frequency GHz, swing V) per rail, from overlay-shift-probe/
SHIFT = {"2.970": (0.0515, 0.0181), "3.630": (0.0532, 0.0233)}
VERTICES = {"tt_typ_typ", "tt_bcs_bcs", "tt_wcs_wcs"}


def status(m1, m2):
    """s2_status of supply_stage2.sh."""
    if m1 != m1 or m2 != m2:
        return "INSUFFICIENT"
    if m1 > 0:
        return "ESCALATION_REQUIRED" if abs(m2 - m1) > m1 else "NO_ESCALATION"
    return "ESCALATION_REQUIRED" if m2 < m1 else "NO_ESCALATION"


def main(src, dst):
    out = []
    with open(src) as f:
        for r in csv.DictReader(f):
            if r["temp_c"] != "125" or r["row"] not in ("row1", "row7_swing"):
                continue
            reused = r["process"] in VERTICES
            shift = 0.0 if reused else SHIFT[r["rail_v"]][0 if r["row"] == "row1" else 1]
            m1, m2 = float(r["stage1_margin"]), float(r["stage3_margin"])
            moved = m2 - shift
            printed, shifted = status(m1, m2), status(m1, moved)
            assert printed == r["status"], r
            out.append(dict(
                process=r["process"], rail_v=r["rail_v"], temp_c=r["temp_c"], row=r["row"],
                card="ruled (stage-2 vertex, not moved)" if reused else "overlay",
                stage1_margin=r["stage1_margin"], stage3_margin=r["stage3_margin"],
                envelope_margin=f"{moved:.6g}", status_measured=printed, status_envelope=shifted,
                status_final=printed if printed == shifted else "ESCALATION_REQUIRED",
                card_shift_sensitive=str(printed != shifted)))
    with open(dst, "x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    for row in ("row1", "row7_swing"):
        for rail in SHIFT:
            s = [o for o in out if o["row"] == row and o["rail_v"] == rail]
            print(row, rail, len(s),
                  "measured_esc", sum(o["status_measured"] == "ESCALATION_REQUIRED" for o in s),
                  "envelope_esc", sum(o["status_envelope"] == "ESCALATION_REQUIRED" for o in s),
                  "disagree", sum(o["card_shift_sensitive"] == "True" for o in s))
            d = [o["process"] for o in s if o["card_shift_sensitive"] == "True"]
            if d:
                print("  ", d)


main(*sys.argv[1:])
