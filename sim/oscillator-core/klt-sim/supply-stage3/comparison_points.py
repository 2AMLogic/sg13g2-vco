"""Emit the off-nominal comparisons for report_supply_stage2_fleet.sh --stage3."""
import csv
import itertools
import json
import sys
from pathlib import Path


def main(kind, rails, temperatures):
    klt_dir = Path(__file__).resolve().parents[1]
    if kind == "margin":
        # Only the 33 nominal corners with a measured stage-1 ladder have a comparator.
        with (klt_dir / "margin-decks/manifest.tsv").open() as src:
            corners = [(r["mos"], r["cap"], r["hbt"], r["temp_c"])
                       for r in csv.DictReader(src, delimiter="\t") if r["stage"] == "stage1"]
        expected = 33
    elif kind == "tuning":
        base = klt_dir / "remeasure-nonhot-post79/request-remeasure-nonhot-post79.json"
        with base.open() as src:
            processes = json.load(src)["corners"]["process"]
        corners = []
        for p, temp in itertools.product(processes, temperatures):
            mos, cap, hbt = p["name"].split("_")
            corners.append((mos, "cap_" + cap, "hbt_" + hbt, temp))
        expected = 135
    else:
        raise ValueError(f"unknown comparison set {kind!r}")
    if len(corners) != expected or len(set(corners)) != expected or len(set(rails)) != 2:
        raise ValueError(f"invalid stage-3 {kind} comparison set")
    for rail in rails:
        for mos, cap, hbt, temp in corners:
            print(f"{mos}_{cap[4:]}_{hbt[4:]}", rail, temp, mos, cap, hbt)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(), sys.argv[3].split())
