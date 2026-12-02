#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Write and verify the ERC evidence records produced by layout/erc.sh."""
import argparse
import json
import sys


def read_json(path):
    with open(path) as fh:
        return json.load(fh)


def verdict_summary(env):
    return {
        "erc_status": env.get("erc_status"),
        "finding_count": env.get("erc_finding_count"),
        "rules": sorted({f.get("rule") for f in env.get("erc_findings") or []}),
        "supply_islands": {n["name"]: n["matched_islands"] for n in env.get("nets") or []},
    }


def control_record(out, intact, broken, gds, spec):
    intact_v = verdict_summary(read_json(intact))
    broken_env = read_json(broken)
    broken_v = verdict_summary(broken_env)
    names_zero = any(
        finding.get("rule") in ("erc.missing_tie", "erc.unconnected_net")
        and finding.get("net") == "0"
        for finding in broken_env.get("erc_findings") or []
    )
    rejected = (
        broken_v["erc_status"] == "violations"
        and intact_v["erc_status"] == "clean"
        and names_zero
    )
    rec = {
        "schema_version": 1,
        "file": gds,
        "spec": spec,
        "invocation": "klt erc <file> layout/erc/vco-erc-spec.json "
                      "--top vco --deck sg13g2 --format json",
        "negative_control": {
            "script": "layout/scripts/break_ring.py",
            "break": "deletes one of the guard ring's four SG13_dev/ptap1 bars",
            "observed": "severs the ring's substrate tie from every `0` label: "
                        "erc.missing_tie (the taps are no longer wired to `0`) "
                        "and the unlabelled-conductor remainder fire together.  "
                        "Since the TopMetal2 ground landing (#427) the second "
                        "`0` label sits on the landing and survives the "
                        "deletion, so `0` still resolves to one labelled island "
                        "and erc.unconnected_net no longer fires (it did before "
                        "#427, when the deleted bar carried the only `0` label)",
        },
        "committed_layout": intact_v,
        "negative_control_verdict": broken_v,
        "rejected": rejected,
        "evidence": (
            "the supply verdict is VERIFIED: clean on the committed layout, "
            "rejected (violations, findings naming `0`) on the negative control"
            if rejected else
            "FAILED CONTROL: the negative control did not move the verdict, so "
            "the committed run's clean verdict is indistinguishable from a "
            "check that cannot fail -- do not cite this evidence"
        ),
    }
    with open(out, "w") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("  control: committed=%s control=%s rejected=%s"
          % (intact_v["erc_status"], broken_v["erc_status"], rejected))


def assert_verdict(env_path, control_path):
    env = read_json(env_path)
    ctl = read_json(control_path)
    bad = []

    def want(cond, msg):
        if not cond:
            bad.append(msg)

    want(env.get("erc_status") == "clean",
         "committed envelope erc_status is %r, expected 'clean'" % env.get("erc_status"))
    want(env.get("erc_finding_count") == 0,
         "committed envelope carries %r erc findings, expected 0"
         % env.get("erc_finding_count"))
    for n in env.get("nets") or []:
        want(n.get("matched_islands") == 1,
             "supply %r resolves to %r islands, expected exactly 1"
             % (n.get("name"), n.get("matched_islands")))
        want(n.get("unlabelled_islands") == n.get("unlabelled_allowed_islands"),
             "supply %r: unlabelled islands %r exceed the declared carve-out %r"
             % (n.get("name"), n.get("unlabelled_islands"),
                n.get("unlabelled_allowed_islands")))
    cov = env.get("erc_coverage") or {}
    want(not (cov.get("skipped") or []),
         "erc_coverage.skipped is non-empty: %r" % (cov.get("skipped"),))
    wac = cov.get("well_assertion_coverage") or []
    want(wac and all(e.get("uncovered_tap_fraction") == 0.0 for e in wac),
         "well_assertion_coverage is missing or does not span every drawn tap")
    ctl_ok = ctl.get("rejected") is True
    want(ctl_ok, "the negative control was not rejected: rejected=%r" % ctl.get("rejected"))

    for msg in bad:
        print("ERC VERDICT DRIFT: %s" % msg, file=sys.stderr)
    return 1 if bad else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    control = commands.add_parser("control-record", help="record the broken-ring control verdict")
    for field in ("out", "intact", "broken", "gds", "spec"):
        control.add_argument(field)
    control.set_defaults(run=control_record)

    verdict = commands.add_parser("assert-verdict", help="check the envelope and control for drift")
    verdict.add_argument("env_path", metavar="env")
    verdict.add_argument("control_path", metavar="control")
    verdict.set_defaults(run=assert_verdict)

    args = vars(parser.parse_args())
    run = args.pop("run")
    return run(**args)


if __name__ == "__main__":
    raise SystemExit(main())
