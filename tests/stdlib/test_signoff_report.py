"""Offline CLI tests for .github/scripts/signoff_report.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _loader import ROOT, run_script


SCRIPT = ".github/scripts/signoff_report.py"
COMMITTED_REPORT = Path(ROOT) / "signoff/t1-report.json"
PIN_FILE = Path(ROOT) / ".github/klt-version"


def run_script_optimized(rel_path, *args):
    """Run the script with -I -O and PYTHONOPTIMIZE=1 (assertions stripped)."""
    env = dict(os.environ, PYTHONOPTIMIZE="1")
    return subprocess.run(
        [sys.executable, "-I", "-O", os.path.join(ROOT, rel_path)] + list(args),
        capture_output=True, text=True, env=env)


def make_build(pin="0.9.2", **overrides):
    build = {
        "version": pin,
        "package_version": pin,
        "git_commit": "0123456789abcdef0123456789abcdef01234567",
        "git_tag": f"v{pin}",
        "dirty": False,
        "is_release": True,
        "grading_ruleset_id": "sha256:stub",
    }
    build.update(overrides)
    return build


def make_payload(pin=None, **overrides):
    report = {
        "schema_version": 1,
        "block": "sg13g2-vco",
        "kind": "analog",
        "tier": None,
        "t1_item_count": 11,
        "t1_met_count": 5,
        "items": [],
    }
    if pin is not None:
        report["build"] = make_build(pin)
    report.update(overrides)
    return report


def make_direction_report(items, met_count):
    return {
        "items": items,
        "t1_met_count": met_count,
    }


def t1_row(iid, status="met", title=None, reason=None):
    row = {
        "tier": "T1",
        "id": iid,
        "title": title if title is not None else f"Item {iid}",
        "status": status,
    }
    if reason is not None:
        row["reason"] = reason
    return row


class SignoffReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write_json(self, name, payload):
        path = self.tmp / name
        path.write_text(json.dumps(payload))
        return path

    def write_text(self, name, text):
        path = self.tmp / name
        path.write_text(text)
        return path

    # --- validate-base ------------------------------------------------------

    def test_validate_base_accepts_committed_and_boolean_counts(self):
        proc = run_script(SCRIPT, "validate-base", str(COMMITTED_REPORT))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual((proc.stdout, proc.stderr), ("", ""))

        for value in (0, 5, True, False):
            with self.subTest(t1_met_count=value):
                path = self.write_json(
                    f"base_{value}.json", {"items": [], "t1_met_count": value}
                )
                proc = run_script(SCRIPT, "validate-base", str(path))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual((proc.stdout, proc.stderr), ("", ""))

    def test_validate_base_rejects_malformed_reports(self):
        bad_json = self.write_text("bad.json", "{ oops")
        missing = self.tmp / "missing.json"
        cases = [
            ("invalid-json", bad_json, "merge-base report is not valid JSON"),
            ("missing-file", missing, "merge-base report is not valid JSON"),
            ("non-dict", self.write_json("list.json", []), "merge-base report has no items array"),
            ("missing-items", self.write_json("no_items.json", {"t1_met_count": 0}),
             "merge-base report has no items array"),
            ("non-list-items", self.write_json("bad_items.json", {"items": {}, "t1_met_count": 0}),
             "merge-base report has no items array"),
            ("missing-count", self.write_json("no_count.json", {"items": []}),
             "merge-base report has no integer t1_met_count"),
            ("string-count", self.write_json("str_count.json", {"items": [], "t1_met_count": "5"}),
             "merge-base report has no integer t1_met_count"),
            ("float-count", self.write_json("flt_count.json", {"items": [], "t1_met_count": 5.0}),
             "merge-base report has no integer t1_met_count"),
        ]
        for label, path, expected in cases:
            with self.subTest(case=label):
                proc = run_script(SCRIPT, "validate-base", str(path))
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn(expected, proc.stderr)

    # --- validate-payload ---------------------------------------------------

    def test_validate_payload_accepts_committed_report(self):
        pin = PIN_FILE.read_text().strip()
        proc = run_script(SCRIPT, "validate-payload", str(COMMITTED_REPORT))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual((proc.stdout, proc.stderr), ("", ""))

        proc_pin = run_script(
            SCRIPT, "validate-payload", str(COMMITTED_REPORT),
            "--require-release-pin", pin,
        )
        self.assertEqual(proc_pin.returncode, 0, proc_pin.stderr)
        self.assertEqual((proc_pin.stdout, proc_pin.stderr), ("", ""))

    def test_validate_payload_only_checks_release_identity_when_requested(self):
        path = self.write_json("no_build.json", make_payload(pin=None))
        proc = run_script(SCRIPT, "validate-payload", str(path))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        proc_pin = run_script(
            SCRIPT, "validate-payload", str(path), "--require-release-pin", "0.9.2"
        )
        self.assertEqual(proc_pin.returncode, 1)
        self.assertIn("report has no build block (got NoneType)", proc_pin.stderr)

    def test_validate_payload_rejects_bad_payload_fields(self):
        bad_json = self.write_text("bad_payload.json", "not json")
        cases = [
            ("invalid-json", bad_json, "report is not valid JSON"),
            ("non-dict", self.write_json("arr.json", []), "report is not a JSON object"),
            ("error-envelope", self.write_json("err.json", {"error": "manifest unreadable"}),
             "report is a klt error envelope: manifest unreadable"),
            ("bad-schema", self.write_json("schema.json", make_payload(schema_version=2)),
             "unexpected report schema_version"),
            ("bad-block", self.write_json("block.json", make_payload(block="other-block")),
             "report does not grade this block"),
            ("bad-kind", self.write_json("kind.json", make_payload(kind="digital")),
             "report does not grade kind=analog"),
            ("bad-count", self.write_json("count.json", make_payload(t1_item_count=10)),
             "report does not render the 11-item checklist"),
        ]
        for label, path, expected in cases:
            with self.subTest(case=label):
                proc = run_script(SCRIPT, "validate-payload", str(path))
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn(expected, proc.stderr)

    def test_validate_payload_rejects_bad_build_identity(self):
        pin = "0.9.2"
        cases = [
            ("missing-build", make_payload(pin=None), "report has no build block (got NoneType)"),
            ("null-build", make_payload(build=None), "report has no build block (got NoneType)"),
            ("list-build", make_payload(build=[]), "report has no build block (got list)"),
            ("dev-build", make_payload(build=make_build(pin, is_release=False)),
             f"is_release=False (expected True, pin {pin})"),
            ("truthy-non-bool-release", make_payload(build=make_build(pin, is_release=1)),
             f"is_release=1 (expected True, pin {pin})"),
            ("dirty-build", make_payload(build=make_build(pin, dirty=True)),
             f"dirty=True (expected False, pin {pin})"),
            ("falsy-non-bool-dirty", make_payload(build=make_build(pin, dirty=0)),
             f"dirty=0 (expected False, pin {pin})"),
            ("wrong-tag", make_payload(build=make_build(pin, git_tag="v0.9.1")),
             f"git_tag='v0.9.1' (expected v{pin})"),
            ("null-tag", make_payload(build=make_build(pin, git_tag=None)),
             f"git_tag=None (expected v{pin})"),
        ]
        for label, payload, expected in cases:
            with self.subTest(case=label):
                path = self.write_json(f"build_{label}.json", payload)
                proc = run_script(
                    SCRIPT, "validate-payload", str(path), "--require-release-pin", pin
                )
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn(expected, proc.stderr)

    def test_validate_payload_rejects_under_python_optimize(self):
        bad_block = self.write_json("opt_block.json", make_payload(block="wrong-block"))
        proc = run_script_optimized(SCRIPT, "validate-payload", str(bad_block))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("report does not grade this block", proc.stderr)

        bad_build = self.write_json(
            "opt_build.json", make_payload(build=make_build("0.9.2", dirty=True))
        )
        proc_pin = run_script_optimized(
            SCRIPT, "validate-payload", str(bad_build), "--require-release-pin", "0.9.2"
        )
        self.assertEqual(proc_pin.returncode, 1)
        self.assertIn("dirty=True", proc_pin.stderr)

    # --- summary ------------------------------------------------------------

    def test_summary_formats_committed_and_synthetic_reports(self):
        committed = json.loads(COMMITTED_REPORT.read_text())
        expected = (
            "OK: signoff/t1-report.json matches the fresh klt render "
            f"(T1: {committed['t1_met_count']}/{committed['t1_item_count']} "
            f"items met; tier: {committed['tier']})\n"
        )
        proc = run_script(SCRIPT, "summary", str(COMMITTED_REPORT))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, expected)
        self.assertEqual(proc.stderr, "")

        t1_report = self.write_json(
            "tier_t1.json", make_payload(t1_met_count=11, t1_item_count=11, tier="T1")
        )
        proc_t1 = run_script(SCRIPT, "summary", str(t1_report))
        self.assertEqual(proc_t1.returncode, 0, proc_t1.stderr)
        self.assertEqual(
            proc_t1.stdout,
            "OK: signoff/t1-report.json matches the fresh klt render "
            "(T1: 11/11 items met; tier: T1)\n",
        )

    def test_summary_rejects_invalid_or_incomplete_report(self):
        bad = self.write_json("incomplete.json", {"t1_met_count": 5})
        proc = run_script(SCRIPT, "summary", str(bad))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertIn("missing required summary field", proc.stderr)

    # --- check-direction ----------------------------------------------------

    def test_check_direction_accepts_boolean_counts_when_equal(self):
        empty_log = self.write_text("empty.log", "")
        for value in (True, False):
            with self.subTest(t1_met_count=value):
                path = self.write_json(
                    f"bool_count_{value}.json", {"items": [], "t1_met_count": value}
                )
                proc = run_script(
                    SCRIPT, "check-direction", str(path), str(path),
                    str(empty_log), "abc123456789",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(
                    f"OK: no T1 met-item regression vs merge-base abc123456789 "
                    f"(t1_met_count {value} -> {value})",
                    proc.stdout,
                )

    def test_check_direction_rejects_boolean_t1_item_id_on_either_side(self):
        empty_log = self.write_text("empty_bool_id.log", "")
        good = self.write_json(
            "good_dir.json",
            make_direction_report([t1_row(1, "met", "Design sources")], 1),
        )
        for bad_id in (True, False):
            bad_path = self.write_json(
                f"bad_id_{bad_id}.json",
                make_direction_report([t1_row(bad_id, "met", "Bad ID row")], 1),
            )
            with self.subTest(side="base", bad_id=bad_id):
                proc = run_script(
                    SCRIPT, "check-direction", str(bad_path), str(good),
                    str(empty_log), "abc123456789",
                )
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn(
                    "FAIL: merge-base report has a T1 item without an integer id: 'Bad ID row'",
                    proc.stderr,
                )
            with self.subTest(side="head", bad_id=bad_id):
                proc = run_script(
                    SCRIPT, "check-direction", str(good), str(bad_path),
                    str(empty_log), "abc123456789",
                )
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, "")
                self.assertIn(
                    "FAIL: head report has a T1 item without an integer id: 'Bad ID row'",
                    proc.stderr,
                )

    def test_check_direction_ignores_non_t1_rows_and_allows_improvement(self):
        empty_log = self.write_text("empty_imp.log", "")
        base = self.write_json(
            "imp_base.json",
            make_direction_report(
                [
                    t1_row(1, "met", "Design sources"),
                    t1_row(2, "unmet", "Layout", "no_evidence"),
                    {"tier": "T2", "id": None, "title": "T2 summary", "status": "unmet"},
                ],
                1,
            ),
        )
        head = self.write_json(
            "imp_head.json",
            make_direction_report(
                [
                    t1_row(1, "met", "Design sources"),
                    t1_row(2, "met", "Layout"),
                    {"tier": "T2", "id": None, "title": "T2 summary", "status": "unmet"},
                ],
                2,
            ),
        )
        proc = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(empty_log), "deadbeef1234",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout,
            "OK: no T1 met-item regression vs merge-base deadbeef1234 "
            "(t1_met_count 1 -> 2)\n",
        )

    def test_check_direction_swap_regression_and_trailers(self):
        base = self.write_json(
            "swap_base.json",
            make_direction_report(
                [
                    t1_row(2, "unmet", "Layout", "stale_evidence"),
                    t1_row(4, "met", "LVS clean"),
                ],
                1,
            ),
        )
        head = self.write_json(
            "swap_head.json",
            make_direction_report(
                [
                    t1_row(2, "met", "Layout"),
                    t1_row(4, "unmet", "LVS clean", "no_evidence"),
                ],
                1,
            ),
        )
        empty_log = self.write_text("swap_empty.log", "")

        # Without trailer -> fails (also verified under -O).
        for runner in (run_script, run_script_optimized):
            proc = runner(
                SCRIPT, "check-direction", str(base), str(head),
                str(empty_log), "112233445566",
            )
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(proc.stdout, "")
            self.assertIn("FAIL: T1 regression vs the merge-base report 112233445566", proc.stderr)
            self.assertIn("item 4 (LVS clean): met -> unmet (no_evidence)", proc.stderr)
            self.assertIn("t1_met_count: 1 -> 1", proc.stderr)
            self.assertIn(
                "Allow-Signoff-Regression: <id[,id...]>: <non-empty reason>",
                proc.stderr,
            )

        # Wrong item id -> fails.
        wrong_log = self.write_text(
            "swap_wrong.log", "Allow-Signoff-Regression: 5: unrelated item\n"
        )
        proc_wrong = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(wrong_log), "112233445566",
        )
        self.assertEqual(proc_wrong.returncode, 1)

        # Empty reason -> fails.
        for label, text in (
            ("empty", "Allow-Signoff-Regression: 4:\n"),
            ("spaces", "Allow-Signoff-Regression: 4:    \n"),
        ):
            with self.subTest(reason=label):
                log = self.write_text(f"swap_{label}.log", text)
                proc_empty = run_script(
                    SCRIPT, "check-direction", str(base), str(head),
                    str(log), "112233445566",
                )
                self.assertEqual(proc_empty.returncode, 1)

        # Matching trailer -> passes with OK (opt-out).
        ok_log = self.write_text(
            "swap_ok.log",
            "commit subject\n\nAllow-Signoff-Regression: 4: deliberate swap\n",
        )
        proc_ok = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(ok_log), "112233445566",
        )
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
        self.assertEqual(
            proc_ok.stdout,
            "OK (opt-out): T1 item(s) 4 went met -> non-met vs merge-base "
            "112233445566, allowed by Allow-Signoff-Regression trailer(s) in "
            "merge-base..HEAD (t1_met_count 1 -> 1)\n",
        )

    def test_check_direction_two_item_regression_and_missing_item(self):
        base = self.write_json(
            "two_base.json",
            make_direction_report(
                [
                    t1_row(4, "met", "LVS clean"),
                    t1_row(5, "met", "Corner verification"),
                ],
                2,
            ),
        )
        head = self.write_json(
            "two_head.json",
            make_direction_report(
                [
                    t1_row(4, "unmet", "LVS clean", "no_evidence"),
                ],
                0,
            ),
        )
        partial_log = self.write_text(
            "two_partial.log", "Allow-Signoff-Regression: 4: partial cover\n"
        )
        proc_partial = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(partial_log), "aabbccddeeff",
        )
        self.assertEqual(proc_partial.returncode, 1)
        self.assertIn("item 5 (Corner verification): met -> missing", proc_partial.stderr)
        self.assertIn("t1_met_count: 2 -> 0", proc_partial.stderr)

        both_log = self.write_text(
            "two_both.log", "Allow-Signoff-Regression: 4, 5: retiring evidence\n"
        )
        proc_both = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(both_log), "aabbccddeeff",
        )
        self.assertEqual(proc_both.returncode, 0, proc_both.stderr)
        self.assertIn("OK (opt-out): T1 item(s) 4, 5 went met -> non-met", proc_both.stdout)

    def test_check_direction_unexplained_count_drop_and_missing_log(self):
        base = self.write_json(
            "drop_base.json",
            make_direction_report([t1_row(1, "met", "Design sources")], 5),
        )
        head = self.write_json(
            "drop_head.json",
            make_direction_report([t1_row(1, "met", "Design sources")], 4),
        )
        empty_log = self.write_text("drop_empty.log", "")
        proc = run_script(
            SCRIPT, "check-direction", str(base), str(head),
            str(empty_log), "001122334455",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn(
            "t1_met_count dropped 5 -> 4 with no met -> non-met T1 item transition",
            proc.stderr,
        )

        missing_log = self.tmp / "does_not_exist.log"
        proc_missing = run_script(
            SCRIPT, "check-direction", str(base), str(base),
            str(missing_log), "001122334455",
        )
        self.assertEqual(proc_missing.returncode, 1)
        self.assertIn("cannot read the merge-base..HEAD commit log", proc_missing.stderr)


if __name__ == "__main__":
    unittest.main()
