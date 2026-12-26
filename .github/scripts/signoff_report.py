#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render, validate and compare the signoff verdict of record."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


# This archived native DRC envelope records a producer-local deck path. Its
# cited deck hash and layout hash belong to the record. What happens to be
# installed at the same absolute path on a grading host does not (#11337).
NATIVE_DRC = Path("layout/drc/vco-drc-ihp.json")

TRAILER_RE = re.compile(
    r"(?m)^Allow-Signoff-Regression:[ \t]*([0-9]+(?:[ \t]*,[ \t]*[0-9]+)*)"
    r"[ \t]*:[ \t]*(\S.*)$"
)


def die(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def load_json(path, what):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        die(f"{what} is not valid JSON ({e})")


def load_direction_report(path, what):
    report = load_json(path, what)
    if not isinstance(report, dict) or not isinstance(report.get("items"), list):
        die(f"{what} has no items array")
    if not isinstance(report.get("t1_met_count"), int):
        die(f"{what} has no integer t1_met_count")
    return report


def t1_index(report, what):
    # Only tier=="T1" rows carry an integer id; T2-T4 summary rows have
    # id null and are never gated (they cannot collide on None here).
    index = {}
    for item in report["items"]:
        if not isinstance(item, dict) or item.get("tier") != "T1":
            continue
        iid = item.get("id")
        if isinstance(iid, bool) or not isinstance(iid, int):
            die(f"{what} has a T1 item without an integer id: {item.get('title')!r}")
        index[iid] = item
    return index


def klt_json_bytes(report):
    return (json.dumps(report, indent=2) + "\n").encode()


def clone_only_render(raw):
    """Use the PDK-free reading for the native DRC citation's live comparison."""
    disclosures = []

    def collect_citation(obj):
        # A citation can also appear under an unmet item's detail.cited_evidence.
        if (
            obj.get("kind") == "drc"
            and obj.get("file") == str(NATIVE_DRC)
            and "deck_drift" in obj
        ):
            disclosures.append(obj["deck_drift"])
        return obj

    report = json.loads(raw, object_hook=collect_citation)
    if not disclosures:
        return raw
    envelope = load_json(NATIVE_DRC, "native DRC envelope")
    deck = envelope.get("deck")
    if envelope.get("engine") != "klayout" or not isinstance(deck, str):
        return raw
    if not Path(deck).is_absolute():
        return raw

    # Only these two JSON values may change. Fail on a serializer change
    # instead of silently reformatting the rest of the pinned CLI's bytes.
    if klt_json_bytes(report) != raw:
        die("unexpected klt JSON formatting for the native DRC citation")
    for drift in disclosures:
        state = drift["state"]
        running = drift["running_deck_content_hash"]
        if state == "unverifiable" and running is None:
            continue
        expected = "current" if running == drift["cited_deck_content_hash"] else "stale"
        if (
            not isinstance(running, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", running)
            or state != expected
        ):
            die("unexpected native DRC deck_drift from klt")
        drift.update(state="unverifiable", running_deck_content_hash=None)
    return klt_json_bytes(report)


def cmd_render(klt):
    command = (klt or ["klt"]) + [
        "signoff", "--manifest", "signoff/manifest.json",
        "--tiers-doc", "signoff/design-evidence-tiers.md", "--format", "json",
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE)
    raw = result.stdout
    if result.returncode in (0, 3):
        try:
            raw = clone_only_render(raw)
        except (ValueError, KeyError, TypeError) as err:
            die(f"invalid klt render: {err}")
    sys.stdout.buffer.write(raw)
    return result.returncode


def cmd_validate_base(report_path):
    load_direction_report(report_path, "merge-base report")
    return 0


def cmd_validate_payload(report_path, require_release_pin=None):
    report = load_json(report_path, "report")
    if not isinstance(report, dict):
        die("report is not a JSON object")
    if "error" in report:
        die(f"report is a klt error envelope: {report.get('error')}")
    if report.get("schema_version") != 1:
        die("unexpected report schema_version")
    if report.get("block") != "sg13g2-vco":
        die("report does not grade this block")
    if report.get("kind") != "analog":
        die("report does not grade kind=analog")
    if report.get("t1_item_count") != 11:
        die("report does not render the 11-item checklist")

    if require_release_pin is not None:
        # Build-identity gate (#368): klt_pin_resolve's ambient-match branch admits
        # any klt whose --version string equals the pin, and a version string match
        # is not a build match. These checks read what the build *is* — a clean
        # release at the pinned tag — so a dev build that reports the pinned version
        # cannot land a drifted record here.
        pin = require_release_pin
        build = report.get("build")
        if not isinstance(build, dict):
            die(f"report has no build block (got {type(build).__name__})")
        if build.get("is_release") is not True:
            die(
                f"render is not a release build: is_release={build.get('is_release')!r} "
                f"(expected True, pin {pin})"
            )
        if build.get("dirty") is not False:
            die(
                f"render comes from a dirty build: dirty={build.get('dirty')!r} "
                f"(expected False, pin {pin})"
            )
        if build.get("git_tag") != f"v{pin}":
            die(
                f"render was not built at the pinned tag: git_tag={build.get('git_tag')!r} "
                f"(expected v{pin})"
            )
    return 0


def cmd_summary(report_path):
    report = load_json(report_path, "report")
    if not isinstance(report, dict):
        die("report is not a JSON object")
    for key in ("t1_met_count", "t1_item_count", "tier"):
        if key not in report:
            die(f"report is missing required summary field: {key}")
    print(
        f"OK: signoff/t1-report.json matches the fresh klt render "
        f"(T1: {report['t1_met_count']}/{report['t1_item_count']} items met; "
        f"tier: {report['tier']})"
    )
    return 0


def cmd_check_direction(base_path, head_path, log_path, mb_short):
    base = load_direction_report(base_path, "merge-base report")
    head = load_direction_report(head_path, "head report")
    base_t1 = t1_index(base, "merge-base report")
    head_t1 = t1_index(head, "head report")

    regressed = []
    for iid in sorted(base_t1):
        if base_t1[iid].get("status") != "met":
            continue
        hit = head_t1.get(iid)
        head_status = hit.get("status") if isinstance(hit, dict) else None
        if head_status != "met":
            reason = hit.get("reason") if isinstance(hit, dict) else None
            regressed.append((iid, base_t1[iid].get("title"), head_status, reason))

    base_met = base["t1_met_count"]
    head_met = head["t1_met_count"]

    try:
        with open(log_path) as f:
            log = f.read()
    except OSError as e:
        die(f"cannot read the merge-base..HEAD commit log ({e})")

    allowed = set()
    for match in TRAILER_RE.finditer(log):
        for token in match.group(1).split(","):
            token = token.strip()
            if token:
                allowed.add(int(token))

    regressed_ids = sorted(iid for iid, _, _, _ in regressed)
    unlisted = [iid for iid in regressed_ids if iid not in allowed]
    # The count rule is defensive: a met item that vanished from the report
    # entirely is already in `regressed`, so an unexplained drop means the
    # report itself changed shape (item list or count arithmetic).
    count_drop_unexplained = head_met < base_met and (
        not regressed or head_met < base_met - len(regressed)
    )

    if unlisted or count_drop_unexplained:
        print(f"FAIL: T1 regression vs the merge-base report {mb_short}", file=sys.stderr)
        for iid, title, head_status, reason in regressed:
            suffix = f" ({reason})" if reason else ""
            shown = head_status if head_status is not None else "missing"
            print(f"  item {iid} ({title}): met -> {shown}{suffix}", file=sys.stderr)
        if count_drop_unexplained and not regressed:
            print(
                f"  t1_met_count dropped {base_met} -> {head_met} "
                "with no met -> non-met T1 item transition",
                file=sys.stderr,
            )
        else:
            print(f"  t1_met_count: {base_met} -> {head_met}", file=sys.stderr)
        print(
            "A deliberate T1 regression must carry, on a commit in merge-base..HEAD:",
            file=sys.stderr,
        )
        print(
            "  Allow-Signoff-Regression: <id[,id...]>: <non-empty reason>",
            file=sys.stderr,
        )
        print(
            "(every regressed item id listed; a trailer with an empty reason allows nothing)",
            file=sys.stderr,
        )
        return 1

    if regressed:
        ids = ", ".join(str(iid) for iid in regressed_ids)
        print(
            f"OK (opt-out): T1 item(s) {ids} went met -> non-met vs merge-base "
            f"{mb_short}, allowed by Allow-Signoff-Regression trailer(s) in "
            f"merge-base..HEAD (t1_met_count {base_met} -> {head_met})"
        )
    else:
        print(
            f"OK: no T1 met-item regression vs merge-base {mb_short} "
            f"(t1_met_count {base_met} -> {head_met})"
        )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    p_render = commands.add_parser("render", help="render the clone-only record at the selected klt pin")
    p_render.add_argument("klt", nargs=argparse.REMAINDER, help="klt executable or uvx command")
    p_render.set_defaults(run=cmd_render)

    p_base = commands.add_parser("validate-base", help="validate merge-base report shape")
    p_base.add_argument("report_path", metavar="report")
    p_base.set_defaults(run=cmd_validate_base)

    p_payload = commands.add_parser(
        "validate-payload", help="validate freshly rendered signoff report payload"
    )
    p_payload.add_argument("report_path", metavar="report")
    p_payload.add_argument(
        "--require-release-pin",
        dest="require_release_pin",
        default=None,
        metavar="PIN",
        help="also require clean release build identity at v<PIN>",
    )
    p_payload.set_defaults(run=cmd_validate_payload)

    p_summary = commands.add_parser(
        "summary", help="print the OK summary line for signoff/t1-report.json"
    )
    p_summary.add_argument("report_path", metavar="report")
    p_summary.set_defaults(run=cmd_summary)

    p_dir = commands.add_parser(
        "check-direction", help="check T1 met-item direction against merge-base"
    )
    p_dir.add_argument("base_path", metavar="base")
    p_dir.add_argument("head_path", metavar="head")
    p_dir.add_argument("log_path", metavar="commit_log")
    p_dir.add_argument("mb_short", metavar="mb_short")
    p_dir.set_defaults(run=cmd_check_direction)

    args = vars(parser.parse_args())
    run = args.pop("run")
    return run(**args)


if __name__ == "__main__":
    raise SystemExit(main())
