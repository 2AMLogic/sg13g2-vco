#!/usr/bin/env python3
"""Copy each fleet margin ladder's engine log into the record's corners/ directory (issue #50).

The deck-list run returns every ladder's raw ngspice output as <unit>/stdout.bin (NUL bytes stripped, as
grade_margin_fleet.sh reads it). The local bench keeps that output as corners/<record-id>/<corner-id>.log
(sim/README.md's directory convention); this writes the same files for the fleet run, once: an existing
file is never overwritten (append-only), and a log is copied only if it equals the one already there.

Usage: collect_logs.py EVIDENCE_PARENT MANIFEST.tsv RECORD_ID
"""
import glob, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.normpath(os.path.join(HERE, "..", ".."))


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    ev, manifest, record_id = argv
    dest = os.path.join(EXP, "corners", record_id)
    os.makedirs(dest, exist_ok=True)
    copied = same = 0
    for line in open(manifest).read().splitlines()[1:]:
        corner = line.split("\t")[1]
        unit = [d for d in glob.glob(os.path.join(ev, "*", corner)) if os.path.isdir(d)]
        src = os.path.join(unit[0], "stdout.bin") if unit else None
        if not src or not os.path.isfile(src):
            sys.exit("collect_logs.py: no stdout.bin for %s under %s" % (corner, ev))
        data = open(src, "rb").read().replace(b"\x00", b"")
        out = os.path.join(dest, corner + ".log")
        if os.path.exists(out):
            if open(out, "rb").read() != data:
                sys.exit("collect_logs.py: %s exists with other bytes; corners/ is append-only" % out)
            same += 1
            continue
        open(out, "wb").write(data)
        copied += 1
    print("collect_logs.py: %d written, %d already present and identical, under %s" % (copied, same, dest))


if __name__ == "__main__":
    main(sys.argv[1:])
