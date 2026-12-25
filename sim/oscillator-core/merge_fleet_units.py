#!/usr/bin/env python3
"""Merge fleet klt sim reports into one per-unit CSV (issue #50). Read-only on every input.

Usage: merge_fleet_units.py BASE.csv OUT.csv [--expect N] [--base-tag TAG:ENGINE:WINDOW]
                         REPORT.json:TAG:ENGINE:WINDOW[:RAIL] ...
       (BASE "EMPTY" starts with no rows)

A unit is keyed by (process, Vctrl, temperature, rail); a unit present in a later REPORT replaces the same
key's row (BASE first, then each REPORT in order); every other row is carried unchanged. The first eight
columns ARE merge_remeasure.py's layout and number formatting, so a row carried from BASE is byte-identical
to it; the columns appended after them (rail, common-mode swing, supply current, tail average, engine,
window, source) are filled only where a retained report carries them.

The tail cycle minimum and maximum (vtail_min_V, vtail_max_V; issue #634, row 7 compliance) are two further
columns after `source`. They are written only when at least one row carries a value, so a merge of reports
made without those measurements reproduces its earlier CSV byte for byte; in a mixed merge the rows without
them are blank.

  TAG      short provenance token written to the row's `source` column
  ENGINE   engine identity token written to `engine` (e.g. "46", "47+nodeset")
  WINDOW   amplitude/current measurement window of that report, e.g. "5-10" (ns)
  RAIL     the VSUP the report's body carried, in volts (default 3.3)

--base-tag labels the rows carried from BASE (its report was never retained: no supply current, no engine
identity beyond what the record states). When a report replaces a BASE/earlier row that was already `pass`,
the relative change of the ten-period time is tracked and the maximum reported (a repeat check, not a
variance estimate: one `.ic`, no seeds).
Prints replaced / fixed / still-error counts and exits 1 unless exactly --expect rows were written.
"""
import csv, json, sys


def load(path):
    return json.load(open(path))


def vkey(text):
    """The Vctrl component of a unit key, lossless for the 10-point axis (1.65 must not collapse to 1.6)."""
    return "%.3f" % float(text)


def row_from_report(c, rail):
    m = {x["name"]: x.get("value") for x in c["measurements"]}
    t = m.get("t_10_periods")
    ok = c["status"] == "pass" and t
    v = lambda k: repr(m[k]) if ok and m.get(k) is not None else ""
    return [c["process"], repr(float(c["supply_v"]["vct"])), str(c["temperature_c"]),
            "pass" if ok else "error", "%g" % t if ok else "", repr(10 / t / 1e9) if ok else "",
            repr(m["vdiff_max"] - m["vdiff_min"]) if ok else "",
            ";".join(d.get("code", "") for d in c["diagnostics"]), "%.3f" % rail,
            repr(m["vcm_max"] - m["vcm_min"]) if ok and m.get("vcm_max") is not None else "",
            v("isup_avg"), v("vtail_avg")], [v("vtail_min"), v("vtail_max")], t if ok else None


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    base_path, out_path, rest = argv[1], argv[2], argv[3:]
    expect, base_tag = None, ("", "", "")
    while rest and rest[0].startswith("--"):
        if rest[0] == "--expect" and len(rest) > 1:
            expect, rest = int(rest[1]), rest[2:]
        elif rest[0] == "--base-tag" and len(rest) > 1:
            parts = rest[1].split(":")
            if len(parts) != 3:
                sys.exit("merge_fleet_units.py: --base-tag wants TAG:ENGINE:WINDOW")
            base_tag, rest = tuple(parts), rest[2:]
        else:
            sys.exit(__doc__)
    # The first eight columns ARE merge_remeasure.py's layout, in its order; the rest are appended.
    cols = ["process", "vct_V", "temp_C", "status", "t_10_periods_s", "f_osc_GHz_from_10_periods",
            "vdiff_pp_V", "diagnostic_codes", "vsup_v", "vcm_pp_V", "isup_avg_A", "vtail_avg_V",
            "engine", "window_ns", "source"]
    rows, tail, order = {}, {}, []
    if base_path != "EMPTY":
        for r in csv.DictReader(open(base_path)):
            k = (r["process"], vkey(r["vct_V"]), r["temp_C"], "3.300")
            rows[k] = [r[h] for h in cols[:8]] + ["3.300", "", "", "", base_tag[1], base_tag[2], base_tag[0]]
            tail[k] = [r.get("vtail_min_V") or "", r.get("vtail_max_V") or ""]
            order.append(k)
    n_base = len(order)
    stats = []
    for spec in rest:
        parts = spec.split(":")
        if len(parts) not in (4, 5):
            sys.exit("merge_fleet_units.py: bad REPORT spec %r" % spec)
        path, tag, engine, window = parts[:4]
        rail = float(parts[4]) if len(parts) == 5 else 3.3
        rep, rep_n, fixed, maxrel = load(path), 0, 0, 0.0
        for c in rep["corners"]:
            k = (c["process"], vkey(c["supply_v"]["vct"]), str(c["temperature_c"]), "%.3f" % rail)
            new, new_tail, t = row_from_report(c, rail)
            new += [engine, window, tag]
            old = rows.get(k)
            if old is not None and old[3] == "pass" and t:
                maxrel = max(maxrel, abs(t / float(old[4]) - 1.0))
            if old is not None and old[3] != "pass" and new[3] == "pass":
                fixed += 1
            if k not in rows:
                order.append(k)
            rows[k], tail[k] = new, new_tail
            rep_n += 1
        still = sum(1 for c in rep["corners"] if c["status"] != "pass")
        stats.append("%s: units=%d fixed_by_remeasure=%d still_error=%d max_rel_t_change_on_prev_pass=%.3g"
                     % (tag, rep_n, fixed, still, maxrel))
    with open(out_path, "w") as f:
        w = csv.writer(f, lineterminator="\n")
        has_tail = any(any(tail[k]) for k in order)
        w.writerow(cols + (["vtail_min_V", "vtail_max_V"] if has_tail else []))
        for k in order:
            w.writerow(rows[k] + (tail[k] if has_tail else []))
    print("base rows=%d out rows=%d" % (n_base, len(order)))
    for s in stats:
        print(s)
    if len(order) != len(set(order)):
        sys.exit("merge_fleet_units.py: duplicate keys")
    if expect is not None and len(order) != expect:
        sys.exit("merge_fleet_units.py: wrote %d rows, expected %d" % (len(order), expect))


if __name__ == "__main__":
    main(sys.argv)
