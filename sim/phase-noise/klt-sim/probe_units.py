#!/usr/bin/env python3
"""Per-unit facts of a probe_hot125.sh run, read from what the fleet returned (issue #629).
It reports what the reports and logs say; it estimates nothing.

  probe_units.py sizes DIR [DIR...]
      One CSV line per returned unit (a subdirectory holding corner.json): directory, unit,
      status, the charge it injected (dqd, dqt, read from its corner.cir), bytes of the ngspice
      raw file, of klt's JSON export of it and of the ngspice log, file count, total bytes.
  probe_units.py failures DIR [DIR...]
      For every unit that did not pass: the log lines that tell which failure it is (a NaN, a
      timestep or operating-point failure, a homotopy note, a measurement that produced no
      value), or a line saying the log shows none of them.
  probe_units.py table PROBE_OUTDIR
      The comparison the record prints, one CSV line per ISF arm of OUTDIR/arms.txt: units
      passed, the status of its two port-noise units, the reducer's status, row and numbers.
"""
import csv
import json
import re
import sys
from pathlib import Path

SIGNATURES = re.compile(
    r"nan|timestep too small|transient op|temperature limiting|stepping|singular_matrix|"
    r"no such vector|didn't converge|convergence|error|warning|inoise_\d+ =|trouble with",
    re.IGNORECASE)


def units(directory):
    """[(path, slug, report entry or {})] of one member's returned units, in slug order. A unit
    is a subdirectory holding corner.cir; corner.json (and so a status) is batch-returned only."""
    directory = Path(directory)
    report = {}
    if (directory / "report.json").is_file():
        for c in json.loads((directory / "report.json").read_text()).get("corners") or []:
            report[c.get("corner_id", "")] = c
    by_slug = {}
    for c in report.values():
        for key in ("readable_slug", "artifact_slug", "slug"):
            if c.get(key):
                by_slug[c[key]] = c
    out = []
    for d in sorted(p for p in directory.iterdir() if p.is_dir() and (p / "corner.cir").is_file()):
        try:
            cj = json.loads((d / "corner.json").read_text())
        except (OSError, ValueError):
            cj = {}
        slug = cj.get("readable_slug", d.name)
        lone = [c for c in report.values() if c.get("status")] if len(report) == 1 else []
        out.append((d, d.name, by_slug.get(slug) or report.get(cj.get("corner_id", ""))
                    or (lone[0] if lone else {})))
    return out


def charges(deck):
    dqd, dqt = "?", "?"
    if deck.is_file():
        mdqd = re.search(r"^alterparam dqd=(\S+)", deck.read_text(), re.M)
        mdqt = re.search(r"^alterparam dqt=(\S+)", deck.read_text(), re.M)
        if mdqd and mdqt:
            dqd, dqt = mdqd.group(1), mdqt.group(1)
    return dqd, dqt


def size(path):
    return path.stat().st_size if path.is_file() else 0


def sizes(dirs):
    print("directory,unit,status,dqd_c,dqt_c,raw_bytes,waveform_json_bytes,ngspice_log_bytes,"
          "files,total_bytes")
    for d in dirs:
        for path, slug, entry in units(d):
            raw = [p for p in path.rglob("*") if p.is_file() and p.name.endswith(".raw")]
            dqd, dqt = charges(path / "corner.cir")
            files = [p for p in path.rglob("*") if p.is_file()]
            print(",".join(map(str, [
                Path(d).name, slug, entry.get("status", "?"), dqd, dqt,
                sum(size(p) for p in raw), size(path / "waveform.raw.json"),
                size(path / "ngspice.log"), len(files), sum(size(p) for p in files)])))


def failures(dirs):
    for d in dirs:
        for path, slug, entry in units(d):
            status = entry.get("status", "?")
            if status == "pass":
                continue
            log = path / "ngspice.log"
            print(f"## {Path(d).name}/{slug}: {status}")
            shown = 0
            if log.is_file():
                for n, line in enumerate(log.read_text(errors="replace").splitlines(), 1):
                    if SIGNATURES.search(line):
                        print(f"{n}: {line}")
                        shown += 1
            if not shown:
                last = log.read_text(errors="replace").splitlines()[-1:] if log.is_file() else []
                print(f"the log shows no failure signature line (last line: {last})")


def arm_units(probe, arm):
    """"<passed>/<returned>" and the statuses of an arm's units, from its member report: the
    fleet's under run/, else the local single-unit runs' merged one under local/."""
    rep = next((p for p in (probe / "run" / arm / "report.json", probe / "local" / arm / "report.json")
                if p.is_file()), probe / "run" / arm / "report.json")
    if not rep.is_file():
        return "not returned", {}
    try:
        corners = json.loads(rep.read_text()).get("corners") or []
    except ValueError:
        return "unreadable report", {}
    st = {}
    for c in corners:
        name = re.sub(r"^.*?/", "", c.get("corner_id", "")).split("/")[0]
        name = f"vct={name}"
        st[name] = c.get("status", "?")
    passed = sum(1 for c in corners if c.get("status") == "pass")
    return f"{passed}/{len(corners)}", st


def table(probe):
    probe = Path(probe)
    print("arm,isf_units_passed,noise_tank,noise_tail,status,l_1mhz_dbc,l_10mhz_dbc,l_1mhz_sd_db,"
          "n_plateau_min,plateau_ripple_max_s,f0_hz,f0_grid_error_pct,job_id,cause")
    for line in (probe / "arms.txt").read_text().splitlines():
        if not line.strip():
            continue
        fields = line.split()
        name, kind, temp, variant = fields[:4]   # a noise arm adds its port as a fifth field
        if kind != "isf":
            continue
        isf, _ = arm_units(probe, name)
        noise = {}
        for p in ("tank", "tail"):
            _, st = arm_units(probe, f"noise-{p}-{temp}c-{variant}")
            noise[p] = "/".join(st.values()) or "not returned"
        row = {k: "" for k in ("status", "l_1mhz_dbc", "l_10mhz_dbc", "l_1mhz_sd_db", "n_plateau_min",
                               "plateau_ripple_max_s", "f0_hz", "job_id", "cause")}
        err = ""
        corners = probe / name / "corners.csv"
        if corners.is_file():
            rows = list(csv.DictReader(corners.open()))
            if len(rows) == 1:
                row.update({k: rows[0].get(k, "") for k in row})
        summary = next((probe / name / "reduce").glob("*/**/*-pilot-summary.csv"), None) \
            if (probe / name / "reduce").is_dir() else None
        if summary is not None:
            for srow in summary.read_text().splitlines():
                if srow.startswith("f0_grid_error_pct,"):
                    err = srow.split(",")[1]
        print(",".join([name, isf, noise["tank"], noise["tail"]] + [row[k] for k in (
            "status", "l_1mhz_dbc", "l_10mhz_dbc", "l_1mhz_sd_db", "n_plateau_min",
            "plateau_ripple_max_s", "f0_hz")] + [err, row["job_id"], row["cause"].replace(",", ";")]))


def single_request(src, dst, dqd, dqt):
    """Write DST: the ISF request SRC with its `corners.params` axis cut to the one (dqd, dqt)
    row named -- a one-unit request, the only kind that may run on a local engine."""
    req = json.loads(Path(src).read_text())
    params = req["corners"]["params"]
    rows = list(zip(params["dqd"], params["dqt"]))
    want = (float(dqd), float(dqt))
    if want not in [(float(a), float(b)) for a, b in rows]:
        sys.exit(f"error: {src} has no unit with dqd={dqd} dqt={dqt} (it has {rows})")
    req["corners"]["params"] = {"dqd": [want[0]], "dqt": [want[1]]}
    Path(dst).write_text(json.dumps(req, indent=1) + "\n")


def rows(src):
    """The (index, dqd, dqt) rows of an ISF request's `corners.params` axis."""
    req = json.loads(Path(src).read_text())
    p = req["corners"]["params"]
    for k, (a, b) in enumerate(zip(p["dqd"], p["dqt"])):
        print(k, repr(a), repr(b))


def merge_reports(directory, reports):
    """Write DIRECTORY/report.json: the one report the batch backend would have returned for
    this arm, merged from the per-unit reports of single-unit runs. Every `corners[]` entry is
    one unit's own, unchanged except that its artifact paths now name the unit directory beside
    the merged report (probe_hot125.sh moves them there). `probe_merge` records the sources."""
    directory = Path(directory)
    merged, sources = None, []
    for r in reports:
        rep = json.loads(Path(r).read_text())
        sources.append(Path(r).name)
        for c in rep.get("corners") or []:
            artifacts = c.get("artifacts") or {}
            for key, p in list(artifacts.items()):
                if p:
                    artifacts[key] = str(directory / Path(p).parent.name / Path(p).name)
        if merged is None:
            merged = {k: v for k, v in rep.items() if k != "corners"}
            merged["corners"] = []
        merged["corners"].extend(rep.get("corners") or [])
    if not merged or not merged["corners"]:
        sys.exit(f"error: no corners in {reports}")
    statuses = [c.get("status") for c in merged["corners"]]
    merged["status"] = ("pass" if all(s == "pass" for s in statuses)
                        else "error" if any(s == "error" for s in statuses) else "failed")
    merged["probe_merge"] = {"backend": "local", "source_reports": sources, "units": len(statuses)}
    (directory / "report.json").write_text(json.dumps(merged, indent=1) + "\n")
    print(f"merged {len(statuses)} unit(s) into {directory / 'report.json'}: {merged['status']}")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "sizes" and args:
        sizes(args)
    elif cmd == "failures" and args:
        failures(args)
    elif cmd == "table" and len(args) == 1:
        table(args[0])
    elif cmd == "single-request" and len(args) == 4:
        single_request(*args)
    elif cmd == "rows" and len(args) == 1:
        rows(args[0])
    elif cmd == "merge-reports" and len(args) >= 2:
        merge_reports(args[0], args[1:])
    else:
        sys.exit(__doc__)


main()
