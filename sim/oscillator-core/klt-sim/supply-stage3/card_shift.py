#!/usr/bin/env python3
"""125 C mixed-card reading of rows 1 and 7 swing (supply-stage3/README.md).

Usage: card_shift.py ESCALATION.csv OUT.csv
Reads each 125 C row-1 / row-7-swing comparison as printed, then with the
stage-3 margin moved back by the overlay-shift probe's envelope for its rail.
The six 125 C stage-2 points are already on the ruled card.
"""
import argparse
import csv
import json
import math
from pathlib import Path

# Frequency in GHz and swing in V, from overlay-shift-probe/.
SHIFTS = {
    "2.970": {"row1": 0.0515, "row7_swing": 0.0181},
    "3.630": {"row1": 0.0532, "row7_swing": 0.0233},
}
ROWS = ("row1", "row7_swing")
HOT = "125"


def hot_processes(request, count):
    with request.open() as src:
        corners = json.load(src)["corners"]
    names = [process["name"] for process in corners["process"]]
    if corners["temperature_c"] != [int(HOT)] or len(names) != count or len(set(names)) != count:
        raise ValueError(f"{request.name}: expected {count} distinct process corners at {HOT} C")
    return set(names)


def expected_comparisons():
    """Get the card and envelope shift for every comparison from the tuning requests."""
    stage3 = Path(__file__).resolve().parent
    stage2 = stage3.parent / "supply-stage2-post79"
    expected = {}
    for rail, shifts in SHIFTS.items():
        rail_tag = rail.replace(".", "p")
        ruled = hot_processes(stage2 / f"request-stage2-rail{rail_tag}-hot125-rd.json", 3)
        overlay = hot_processes(stage3 / f"request-stage3-rail{rail_tag}-hot125.json", 42)
        if ruled & overlay:
            raise ValueError(f"{rail} V: stage-2 and stage-3 hot requests overlap")
        for process in ruled | overlay:
            reused = process in ruled
            card = "ruled (stage-2 vertex, not moved)" if reused else "overlay"
            for row, shift in shifts.items():
                expected[process, rail, row] = (card, 0.0 if reused else shift)
    return expected


def status(m1, m2):
    """s2_status of supply_stage2.sh."""
    if not (math.isfinite(m1) and math.isfinite(m2)):
        return "INSUFFICIENT"
    if m1 > 0:
        return "ESCALATION_REQUIRED" if abs(m2 - m1) > m1 else "NO_ESCALATION"
    return "ESCALATION_REQUIRED" if m2 < m1 else "NO_ESCALATION"


def main(src, dst):
    expected = expected_comparisons()
    out = {}
    with open(src, newline="") as f:
        for r in csv.DictReader(f):
            if r["temp_c"] != HOT or r["row"] not in ROWS:
                continue
            key = (r["process"], r["rail_v"], r["row"])
            if key not in expected:
                raise ValueError(f"unexpected {HOT} C comparison {key}")
            if key in out:
                raise ValueError(f"duplicate {HOT} C comparison {key}")
            card, shift = expected[key]
            m1, m2 = float(r["stage1_margin"]), float(r["stage3_margin"])
            moved = m2 - shift
            printed, shifted = status(m1, m2), status(m1, moved)
            if printed != r["status"]:
                raise ValueError(f"{HOT} C comparison {key}: status {r['status']!r}, expected {printed}")
            out[key] = dict(
                process=r["process"], rail_v=r["rail_v"], temp_c=r["temp_c"], row=r["row"],
                card=card,
                stage1_margin=r["stage1_margin"], stage3_margin=r["stage3_margin"],
                envelope_margin=f"{moved:.6g}", status_measured=printed, status_envelope=shifted,
                status_final=printed if printed == shifted else "ESCALATION_REQUIRED",
                card_shift_sensitive=str(printed != shifted))
    missing = expected.keys() - out.keys()
    if missing:
        raise ValueError(f"missing {len(missing)} {HOT} C comparison(s), including {min(missing)}")
    rows = out.values()
    with open(dst, "x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(next(iter(rows))), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for row in ROWS:
        for rail in SHIFTS:
            s = [o for o in rows if o["row"] == row and o["rail_v"] == rail]
            print(row, rail, len(s),
                  "measured_esc", sum(o["status_measured"] == "ESCALATION_REQUIRED" for o in s),
                  "envelope_esc", sum(o["status_envelope"] == "ESCALATION_REQUIRED" for o in s),
                  "disagree", sum(o["card_shift_sensitive"] == "True" for o in s))
            d = [o["process"] for o in s if o["card_shift_sensitive"] == "True"]
            if d:
                print("  ", d)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("escalation_csv")
    parser.add_argument("output_csv")
    args = parser.parse_args()
    try:
        main(args.escalation_csv, args.output_csv)
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"card_shift: {exc}\n")
