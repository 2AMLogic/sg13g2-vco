#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Write and verify the DRC evidence records produced by layout/drc.sh."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path


def read_json(path):
    with open(path) as fh:
        return json.load(fh)


def write_json(path, record):
    with open(path, "w") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")


def ring_check(out, scratch, gds, region, layers):
    rec = {"schema_version": 1, "file": gds, "region_um": json.loads(region),
           "ring_source": "the guard ring's four SG13_dev/ptap1 bars",
           "negative_control": "layout/scripts/break_ring.py deletes one of the "
                               "four ptap1 bars, opening the annulus on one side",
           "layers": []}
    for spec in layers:
        layer, datatype = (int(v) for v in spec.split(","))
        got = {}
        for which in ("intact", "broken"):
            r = read_json(scratch / f"ring-{layer}-{datatype}-{which}.json")
            got[which] = {"status": r["status"],
                          "violation_count": r["violation_count"]}
        discriminating = got["broken"]["status"] == "broken"
        rec["layers"].append({
            "layer": [layer, datatype],
            "committed_layout": got["intact"],
            "negative_control": got["broken"],
            "discriminating": discriminating,
            "evidence": (
                "guard-ring continuity on this layer is VERIFIED: continuous on "
                "the committed layout, broken on the negative control"
                if discriminating and got["intact"]["status"] == "continuous" else
                "NOT evidence: the negative control also passes, so a "
                "`continuous` verdict on this layer can come from non-ring "
                "geometry sharing it inside the clip window"
                if not discriminating else
                "FAILED: the committed layout's ring is not a closed annulus "
                "on this layer"),
        })
    write_json(out, rec)
    for e in rec["layers"]:
        print("  ring %-6s committed=%-10s control=%-10s discriminating=%s"
              % ("%d/%d" % tuple(e["layer"]), e["committed_layout"]["status"],
                 e["negative_control"]["status"], e["discriminating"]))


def cnt_c_control(out, base_drc, overlay_drc, gds):
    base = read_json(base_drc)
    ovl = read_json(overlay_drc)
    rec = {
        "schema_version": 1,
        "question": ("are the activ.enclosing.cont.1 violations in "
                     "layout/drc/vco-drc.json a defect in this layout, or an "
                     "artefact of klt's curated deck approximating IHP's Cnt.c?"),
        "method": ("single-variable control: the same deck (same content_hash), "
                   "same engine and same layout are re-run against a diagnostic "
                   "copy of the stream in which Activ:mask (1/20) has been "
                   "copied onto Activ:drawing (1/0) -- i.e. carrying the "
                   "`.join(activ_mask)` term that IHP's own Cnt.c has and klt's "
                   "approximation drops, and carrying no other change. The "
                   "control stream is scratch (layout/build/drc/), never "
                   "committed: it is an experiment, not a layout."),
        "deck_content_hash": base["provenance"]["deck"]["content_hash"],
        "layout": {"file": gds,
                   "content_hash": base["provenance"]["input"]["content_hash"]},
        "committed_stream": {"status": base["status"],
                             "violation_count": base["violation_count"],
                             "rule_counts": base["rule_counts"]},
        "control_stream_with_activ_mask_joined": {
            "status": ovl["status"], "violation_count": ovl["violation_count"],
            "rule_counts": ovl["rule_counts"]},
    }
    rec["conclusion"] = (
        "the one dropped rule term accounts for every remaining violation and "
        "introduces none of its own: supplying it alone takes the identical deck "
        "from %d violation(s) to %s. The layout satisfies IHP's Cnt.c as written; "
        "klt's approximation of it does not."
        % (base["violation_count"], ovl["status"])
        if ovl["violation_count"] == 0 else
        "INCONCLUSIVE / CHANGED: the control stream still reports %d violation(s) "
        "(%s). The remaining violations are NOT fully explained by the dropped "
        "activ_mask term and must be re-diagnosed before any of them is called a "
        "false positive." % (ovl["violation_count"], ovl["rule_counts"]))
    write_json(out, rec)
    print("  cnt-c-control: committed=%s(%d)  with Cnt.c's activ_mask term=%s(%d)"
          % (base["status"], base["violation_count"],
             ovl["status"], ovl["violation_count"]))


def ihp_native(out, scratch, gds, n, deck_sha, klt_rev, kl_ver,
               rc_record, rc_wrong, rc_gated, rc_none, kl_src):
    fail = []

    def load_report(stem):
        try:
            with open(scratch / f"{stem}.json") as fh:
                txt = fh.read()
            return json.loads(txt) if txt.strip() else None
        except ValueError as e:
            fail.append("%s: stdout is not a JSON report (%s)" % (stem, e))
            return None

    def err_msg(stem):
        with open(scratch / f"{stem}.err") as fh:
            text = fh.read()
        try:
            return json.loads(text)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            return text.strip()

    static = read_json(scratch / "ihp-categories.json")
    if static["expected_unique_categories"] != n:
        fail.append("static deck review now derives %d categories, the reviewed "
                    "constant is %d -- re-review (PROVENANCE.md section 13)"
                    % (static["expected_unique_categories"], n))

    with open(gds, "rb") as fh:
        gds_sha = hashlib.sha256(fh.read()).hexdigest()
    rec = load_report("ihp-record")
    if rc_record != 0 or rec is None:
        fail.append("run of record exited %d (expected 0, clean): %s"
                    % (rc_record,
                       "status %s, NEW NATIVE FINDING(S) %s"
                       % (rec["status"], rec["rule_counts"]) if rec is not None
                       else err_msg("ihp-record")[:600]))
    else:
        cov, prov = rec["coverage"], rec["provenance"]
        declared = set(cov["rule_categories"])
        reviewed = set(static["categories"])
        want = {"kind": "expected_rule_categories", "expected": n,
                "observed": n, "satisfied": True}
        checks = [
            (rec["status"] == "clean", "status is %r, not clean" % rec["status"]),
            (rec["violation_count"] == 0 and rec["rule_counts"] == {},
             "NEW NATIVE FINDING(S): %d %s"
             % (rec["violation_count"], rec["rule_counts"])),
            (rec.get("coverage_assertion") == want,
             "coverage_assertion is %r, expected %r"
             % (rec.get("coverage_assertion"), want)),
            (cov["known"] is True and cov["unknown"] == []
             and not cov["nothing_checked"],
             "coverage is not known: known=%r unknown=%r"
             % (cov["known"], cov["unknown"])),
            (not rec.get("engine_deck_errors"),
             "the run tolerated deck errors: %r" % rec.get("engine_deck_errors")),
            (declared == reviewed,
             "declared categories differ from the static review: +%s -%s"
             % (sorted(declared - reviewed), sorted(reviewed - declared))),
            (prov["deck"]["content_hash"] == "sha256:" + deck_sha,
             "deck hash %s" % prov["deck"]["content_hash"]),
            (prov["input"]["content_hash"] == "sha256:" + gds_sha,
             "input hash %s is not %s's" % (prov["input"]["content_hash"], gds)),
            (prov["klayout_version"] == kl_ver
             and prov.get("klayout_version_mismatch") is False,
             "engine KLayout %r (mismatch=%r)"
             % (prov["klayout_version"], prov.get("klayout_version_mismatch"))),
            # drc.sh checks the revision identity in direct_url.json.
            # Both forms occur for the same pinned commit: a clone made before
            # the v0.8.0 tag existed reports the dev-node form
            # (0.8.0.devNNNN+g<rev>), a clone at the now-tagged commit reports
            # the bare tag (0.8.0).
            (prov["klt_version"] == "0.8.0"
             or prov["klt_version"].endswith("+g" + klt_rev[:12]),
             "klt_version %r is not revision %s" % (prov["klt_version"], klt_rev)),
        ]
        fail += [msg for ok, msg in checks if not ok]

    controls = []
    for stem, rc, what in (
            ("ihp-ctl-wrong-count", rc_wrong,
             "--expect-rule-categories %d (reviewed count + 1)" % (n + 1)),
            ("ihp-ctl-gated-group", rc_gated,
             "--deck-var no_angle=true --expect-rule-categories %d (the 3.2 "
             "angle group gated off, reviewed count kept)" % n)):
        got = load_report(stem)
        msg = err_msg(stem)
        ok = (rc not in (0, 3, 4) and got is None
              and "coverage assertion failed" in msg)
        if not ok:
            fail.append("negative control %s did not fail as required (exit %d, "
                        "report written: %s)" % (what, rc, got is not None))
        controls.append({"control": what, "exit": rc,
                         "report_written": got is not None,
                         "error": msg, "discriminating": ok})
    none = load_report("ihp-ctl-no-assertion")
    ok = (rc_none == 4 and none is not None
          and none["status"] == "coverage_unknown"
          and none["violation_count"] == 0 and none["coverage"]["known"] is False
          and none.get("coverage_assertion") is None)
    if not ok:
        fail.append("no-assertion control did not keep the conservative "
                    "coverage_unknown verdict (exit %d)" % rc_none)
    controls.append({"control": "same invocation without --expect-rule-categories",
                     "exit": rc_none,
                     "status": none and none["status"],
                     "violation_count": none and none["violation_count"],
                     "coverage_known": none and none["coverage"]["known"],
                     "keeps_conservative_verdict": ok})

    if fail:
        print("\n== NATIVE DRC CONTRACT NOT MET -- layout/drc/vco-drc-ihp.json "
              "left untouched")
        for f in fail:
            print("  [FAIL] %s" % f)
        return 1

    side = {
        "schema_version": 1,
        "report": "layout/drc/vco-drc-ihp.json",
        "verdict": {"status": rec["status"],
                    "violation_count": rec["violation_count"],
                    "coverage_known": rec["coverage"]["known"],
                    "coverage_assertion": rec["coverage_assertion"]},
        "tools": {
            "klt": {"package": "klayout-tools",
                    "source": "git+https://github.com/2AMLogic/klayout-tools",
                    "revision": klt_rev,
                    "why": "the merge commit of PR #2803, which added "
                           "--expect-rule-categories; no release carries it yet",
                    "reported_version": rec["provenance"]["klt_version"],
                    "provisioned_by": "layout/scripts/native_drc_env.sh"},
            "klayout_engine": {
                "version": rec["provenance"]["klayout_version"],
                "source": kl_src or (
                    "KLayout's own Ubuntu-24 package klayout_0.30.12-1_amd64.deb "
                    "(sha256 23480767fec91bc9a15e075a9bd6906ba85cd7fdda8b4040dde4"
                    "ffc95c26a742), extracted, not installed, by "
                    "layout/scripts/native_drc_env.sh")},
        },
        "deck": {"pdk_relative_path": "libs.tech/klayout/tech/drc/ihp-sg13g2.drc",
                 "content_hash": "sha256:" + deck_sha},
        "input": {"file": gds, "content_hash": "sha256:" + gds_sha},
        "invocation": ["klt", "drc", gds, "--engine", "klayout", "--deck-file",
                       "$IHP_PDK_ROOT/libs.tech/klayout/tech/drc/ihp-sg13g2.drc",
                       "--deck-var", "threads=2",
                       "--expect-rule-categories", str(n), "--format", "json"],
        "assertion_rationale": {
            "expected_unique_categories": n,
            "derived_from": "the deck SOURCE, not this run: "
                            "layout/scripts/ihp_deck_categories.py enumerates "
                            "every .output(...) name reachable under the "
                            "modelled invocation, expanding each interpolated "
                            "name over the loop domain its own file defines",
            "invocation_modelled": static["invocation_modelled"],
            "included_files": static["included_files"],
            "per_file": static["per_file"],
            "data_dependent_categories": static["conditional_categories"],
            "stream_facts": static["facts"],
            "cross_check": "the run's declared category SET equals the "
                           "statically enumerated set (not only its size)",
            "pinned_to_deck_hash": "sha256:" + deck_sha,
        },
        "negative_controls": controls,
        "limits": [
            "the assertion is a caller's documented claim about which rule "
            "categories this deck declares under this invocation; KLayout creates "
            "a category when a rule's output() is reached, so it shows every "
            "rule's code ran, not that each rule faithfully transcribes the DRM",
            "scope is IHP's PRIMARY runset ihp-sg13g2.drc only; IHP's own "
            "run_drc.py additionally runs rule_decks/density.drc and "
            "rule_decks/sg13g2_maximal.drc by default and antenna.drc on "
            "request -- none of them is covered by this report "
            "(PROVENANCE.md sections 12 and 13)",
            "chip-level density/fill is deferred to chip assembly: the block "
            "ships un-filled and fails the min-global-density rules by design",
            "Seal.l and MIM.gR are data-dependent categories this stream does "
            "not trigger (no EdgeSeal boundary; MIM area far below Mim_gR)",
            "block-level run: sealring, pad, bump and pillar rules are declared "
            "and pass vacuously because the block carries no such structures",
            "DRC only: no LVS claim (issue #62)",
        ],
    }
    shutil.copyfile(scratch / "ihp-record.json", out / "vco-drc-ihp.json")
    write_json(out / "vco-drc-ihp-assertion.json", side)
    print("  ihp-native: status=%s violations=%d assertion %d/%d satisfied; "
          "controls discriminating" % (rec["status"], rec["violation_count"],
                                        n, rec["coverage_assertion"]["observed"]))


def assert_verdict(out):
    drc = read_json(out / "vco-drc.json")
    ring = read_json(out / "vco-ring-check.json")
    cnt = read_json(out / "vco-cnt-c-control.json")
    fail = []

    # 1. The only rule the deck still reports is the one PROVENANCE.md
    #    section 12 demonstrates is a curated-deck artefact (the missing
    #    carve-out behind nwell.enclosing.pactiv.1 diagnosed at commit
    #    70cf6b4, issue #315).  A violation of ANY other rule is a real
    #    layout defect and must fail this script.  The 0.6.0 deck's 8 x
    #    activ.enclosing.cont.1 (the activ_mask approximation of IHP's
    #    Cnt.c) is history kept in this comment only: under the pinned
    #    deck that rule reports zero, so it gets no allowance here.
    EXPECTED_ARTEFACTS = {"nwell.enclosing.pactiv.1": 64}
    other = {k: v for k, v in drc["rule_counts"].items() if k not in EXPECTED_ARTEFACTS}
    if other:
        fail.append("klt drc reports rules beyond the known deck artefacts: %s" % other)

    # 2. ... and every allowlisted artefact is bounded at its exact recorded
    #    count, so the allowlist cannot silently absorb a real violation of
    #    the same rule: under the pinned 0.8.0 deck the surviving artefact
    #    is exactly the 32 SVaricap + 32 SVaricap$1 cells' worth of
    #    nwell.enclosing.pactiv.1 (PROVENANCE.md section 15; the 0.6.0
    #    deck's 8 x activ.enclosing.cont.1 wording of the same artefact
    #    is gone).
    for rule, expected in EXPECTED_ARTEFACTS.items():
        if drc["rule_counts"].get(rule, 0) != expected:
            fail.append("%s count moved from %d to %s"
                        % (rule, expected, drc["rule_counts"].get(rule, 0)))

    # 3. The guard ring is a closed annulus on every layer where the check is
    #    shown to be able to fail.
    if not any(e["discriminating"] for e in ring["layers"]):
        fail.append("no ring-check layer is discriminating -- the guard-ring "
                    "evidence has no negative control and is unsupported")
    for e in ring["layers"]:
        if e["discriminating"] and e["committed_layout"]["status"] != "continuous":
            fail.append("guard ring is %s on layer %s"
                        % (e["committed_layout"]["status"], e["layer"]))

    # 4. The Cnt.c control: joining the deck's dropped activ_mask term must not
    #    change the surviving artefact -- the 64 nwell.enclosing.pactiv.1 hits
    #    are NOT a Cnt.c artefact (that was the 0.6.0 deck's 8 x
    #    activ.enclosing.cont.1), and the standing diagnosis is section 12's
    #    missing carve-out (#315).  If the control ever clears them, or reports
    #    anything beyond the artefact, the diagnosis has moved and must be
    #    re-derived before the verdict is cited.
    ctl = cnt["control_stream_with_activ_mask_joined"]
    if ctl["rule_counts"] != {"nwell.enclosing.pactiv.1": 64}:
        fail.append("the Cnt.c control stream reports %d violation(s) %s -- the "
                    "surviving artefact is no longer explained by section 12's "
                    "diagnosis and must be re-diagnosed"
                    % (ctl["violation_count"], ctl["rule_counts"]))

    # 5. The IHP-native report of record is CLEAN under the reviewed coverage
    #    assertion: zero findings (any finding is a real process-rule violation
    #    in this layout -- that deck implements the process rules, not an
    #    approximation of them), known coverage, and a satisfied assertion whose
    #    expected count is the reviewed one.  The ihp-native command already
    #    refused to commit anything weaker; this re-reads what was committed.
    ihp = read_json(out / "vco-drc-ihp.json")
    side = read_json(out / "vco-drc-ihp-assertion.json")
    ca = ihp.get("coverage_assertion") or {}
    if ihp["violation_count"] != 0:
        fail.append("the IHP-native deck reports %d violation(s) %s"
                    % (ihp["violation_count"], ihp["rule_counts"]))
    if ihp["status"] != "clean":
        fail.append("the IHP-native deck's status is %r, expected clean"
                    % ihp["status"])
    if not (ca.get("satisfied") is True and ca.get("expected") == ca.get("observed")
            == side["assertion_rationale"]["expected_unique_categories"]):
        fail.append("the IHP-native coverage assertion is not the reviewed, "
                    "satisfied one: %r" % ca)
    if not all(c.get("discriminating", c.get("keeps_conservative_verdict"))
               for c in side["negative_controls"]):
        fail.append("an IHP-native negative control is not discriminating")

    if fail:
        print("\n== DRIFT: the committed verdict no longer holds")
        for f in fail:
            print("  [FAIL] %s" % f)
        return 1

    print("\n== verdict (unchanged from layout/PROVENANCE.md sections 12-13)")
    print("  klt drc        : status=%s  %s" % (drc["status"], drc["rule_counts"]))
    print("                   all %d are nwell.enclosing.pactiv.1 rolled up on"
          % drc["violation_count"])
    print("                   the 32 SVaricap + 32 SVaricap$1 cells -- a")
    print("                   curated-deck rule missing its carve-out (section")
    print("                   12, issue #315; vco-cnt-c-control.json shows the")
    print("                   Cnt.c activ_mask term does not clear them), NOT a")
    print("                   layout defect.  NOT a clean report; see section 12.")
    for e in ring["layers"]:
        print("  ring %-6s    : %s" % ("%d/%d" % tuple(e["layer"]),
                                       e["evidence"].split(":")[0]))
    print("  ihp-native    : status=%s, %d violation(s), coverage known, "
          "assertion %d/%d satisfied -- the DRC report of record; its scope "
          "and limits are section 13" % (ihp["status"], ihp["violation_count"],
                                         ca["expected"], ca["observed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    ring = commands.add_parser("ring-check", help="record the per-layer guard-ring controls")
    ring.add_argument("out")
    ring.add_argument("scratch", type=Path)
    ring.add_argument("gds")
    ring.add_argument("region")
    ring.add_argument("layers", metavar="layer,dt", nargs="*")
    ring.set_defaults(run=ring_check)

    cnt = commands.add_parser("cnt-c-control", help="compare the curated deck and overlay results")
    for field in ("out", "base_drc", "overlay_drc", "gds"):
        cnt.add_argument(field)
    cnt.set_defaults(run=cnt_c_control)

    native = commands.add_parser("ihp-native", help="check the native run and record its assertion")
    native.add_argument("out", type=Path)
    native.add_argument("scratch", type=Path)
    native.add_argument("gds")
    native.add_argument("n", metavar="expect_n", type=int)
    for field in ("deck_sha", "klt_rev", "kl_ver"):
        native.add_argument(field)
    for field in ("rc_record", "rc_wrong", "rc_gated", "rc_none"):
        native.add_argument(field, type=int)
    native.add_argument("kl_src")
    native.set_defaults(run=ihp_native)

    verdict = commands.add_parser("assert-verdict", help="check the five records for verdict drift")
    verdict.add_argument("out", type=Path)
    verdict.set_defaults(run=assert_verdict)

    args = vars(parser.parse_args())
    run = args.pop("run")
    return run(**args)


if __name__ == "__main__":
    raise SystemExit(main())
