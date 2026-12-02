"""Offline CLI tests for the DRC evidence writers and verdict gate."""
import hashlib
import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from _loader import ROOT, run_script


SCRIPT = "layout/scripts/drc_record.py"
EVIDENCE = Path(ROOT) / "layout/drc"
ARTEFACT = "nwell.enclosing.pactiv.1"


def write_json(path, data):
    path.write_text(json.dumps(data))


@contextmanager
def changed_json(path, keys, value):
    """Change one field (or the whole report) for a single CLI invocation."""
    original = path.read_bytes()
    if keys:
        data = json.loads(original)
        parent = data
        for key in keys[:-1]:
            parent = parent[key]
        parent[keys[-1]] = value
    else:
        data = value
    write_json(path, data)
    try:
        yield
    finally:
        path.write_bytes(original)


class RecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_command(self, *args, expected_rc=0):
        proc = run_script(SCRIPT, *args)
        self.assertEqual(proc.returncode, expected_rc, proc.stdout + proc.stderr)
        return proc.stdout


class VerdictTests(RecordTest):
    def test_committed_verdict(self):
        stdout = self.run_command("assert-verdict", EVIDENCE)
        self.assertIn("unchanged from layout/PROVENANCE.md sections 12-13", stdout)
        self.assertIn("status=clean, 0 violation(s), coverage known", stdout)

    def test_rejects_drift(self):
        cases = [
            ("vco-drc.json", ("rule_counts", "unexpected"), 1, "beyond the known"),
            ("vco-drc.json", ("rule_counts", ARTEFACT), 65, "count moved from 64 to 65"),
            ("vco-ring-check.json", ("layers",), [{"discriminating": False}],
             "no ring-check layer is discriminating"),
            ("vco-ring-check.json", ("layers", 0, "committed_layout", "status"),
             "broken", "guard ring is broken on layer"),
            ("vco-cnt-c-control.json", ("control_stream_with_activ_mask_joined", "rule_counts"),
             {}, "the Cnt.c control stream reports"),
            ("vco-drc-ihp.json", ("violation_count",), 1, "native deck reports 1 violation"),
            ("vco-drc-ihp.json", ("coverage_assertion", "observed"), 0,
             "coverage assertion is not the reviewed"),
            ("vco-drc-ihp-assertion.json", ("negative_controls", 2, "keeps_conservative_verdict"),
             False, "negative control is not discriminating"),
        ]
        shutil.copytree(EVIDENCE, self.tmp, dirs_exist_ok=True)
        for filename, keys, value, reason in cases:
            with self.subTest(filename=filename, keys=keys):
                with changed_json(self.tmp / filename, keys, value):
                    stdout = self.run_command("assert-verdict", self.tmp, expected_rc=1)
                self.assertIn("== DRIFT", stdout)
                self.assertIn(reason, stdout)


class ControlWriterTests(RecordTest):
    def test_ring_checks(self):
        out = self.tmp / "vco-ring-check.json"
        args = ("ring-check", out, self.tmp, "layout/vco.gds",
                "[-80.0,-106.0,105.0,-16.0]", "1,0", "14,0", "8,0")
        continuous = {"status": "continuous", "violation_count": 0}
        for layer, count in ((1, 37), (14, 72), (8, 57)):
            write_json(self.tmp / f"ring-{layer}-0-intact.json", continuous)
            write_json(self.tmp / f"ring-{layer}-0-broken.json",
                       {"status": "broken", "violation_count": count})
        self.run_command(*args)
        self.assertEqual(out.read_bytes(), (EVIDENCE / out.name).read_bytes())

        write_json(self.tmp / "ring-1-0-broken.json", continuous)
        write_json(self.tmp / "ring-14-0-intact.json", {"status": "broken", "violation_count": 2})
        stdout = self.run_command(*args)
        layers = json.loads(out.read_text())["layers"]
        self.assertFalse(layers[0]["discriminating"])
        self.assertTrue(layers[0]["evidence"].startswith("NOT evidence"))
        self.assertTrue(layers[1]["discriminating"])
        self.assertTrue(layers[1]["evidence"].startswith("FAILED"))
        self.assertIn("discriminating=False", stdout)

    def test_cnt_c_control(self):
        out = self.tmp / "vco-cnt-c-control.json"
        overlay = self.tmp / "overlay-drc.json"
        args = ("cnt-c-control", out, EVIDENCE / "vco-drc.json", overlay, "layout/vco.gds")
        write_json(overlay, {"status": "violations", "violation_count": 64,
                             "rule_counts": {ARTEFACT: 64}})
        self.run_command(*args)
        self.assertEqual(out.read_bytes(), (EVIDENCE / out.name).read_bytes())

        clean = {"status": "clean", "violation_count": 0, "rule_counts": {}}
        write_json(overlay, clean)
        self.assertIn("activ_mask term=clean(0)", self.run_command(*args))
        record = json.loads(out.read_text())
        self.assertEqual(record["control_stream_with_activ_mask_joined"], clean)
        self.assertIn("from 64 violation(s) to clean", record["conclusion"])


class NativeTests(RecordTest):
    def setUp(self):
        super().setUp()
        self.out = self.tmp / "drc"
        self.out.mkdir()
        gds = self.tmp / "input.gds"
        gds.write_bytes(b"synthetic stream")
        input_hash = "sha256:" + hashlib.sha256(gds.read_bytes()).hexdigest()
        deck_sha = "a" * 64
        revision = "b" * 40
        self.args = ("ihp-native", self.out, self.tmp, gds, "2", deck_sha,
                     revision, "0.30.12")
        write_json(self.tmp / "ihp-categories.json", {
            "expected_unique_categories": 2, "categories": ["rule.a", "rule.b"],
            "invocation_modelled": {}, "included_files": 1, "per_file": [],
            "conditional_categories": [], "facts": {},
        })
        write_json(self.tmp / "ihp-record.json", {
            "status": "clean", "violation_count": 0, "rule_counts": {},
            "coverage_assertion": {"kind": "expected_rule_categories",
                                   "expected": 2, "observed": 2, "satisfied": True},
            "coverage": {"known": True, "unknown": [], "nothing_checked": False,
                         "rule_categories": ["rule.b", "rule.a"]},
            "provenance": {"deck": {"content_hash": "sha256:" + deck_sha},
                           "input": {"content_hash": input_hash},
                           "klayout_version": "0.30.12", "klayout_version_mismatch": False,
                           "klt_version": "0.8.0.dev1+g" + revision[:12]},
        })
        for control in ("wrong-count", "gated-group"):
            (self.tmp / f"ihp-ctl-{control}.json").write_text("")
        write_json(self.tmp / "ihp-ctl-wrong-count.err",
                   {"error": {"message": "coverage assertion failed: wrong count"}})
        (self.tmp / "ihp-ctl-gated-group.err").write_text("coverage assertion failed: gated\n")
        write_json(self.tmp / "ihp-ctl-no-assertion.json", {
            "status": "coverage_unknown", "violation_count": 0, "coverage": {"known": False},
        })

    def run_native(self, exits=("0", "1", "1", "4"), expected_rc=0):
        return self.run_command(*self.args, *exits, "test engine", expected_rc=expected_rc)

    def test_clean_record_and_controls(self):
        stdout = self.run_native()
        self.assertIn("assertion 2/2 satisfied; controls discriminating", stdout)
        self.assertEqual((self.out / "vco-drc-ihp.json").read_bytes(),
                         (self.tmp / "ihp-record.json").read_bytes())
        side = json.loads((self.out / "vco-drc-ihp-assertion.json").read_text())
        self.assertEqual(side["verdict"]["coverage_assertion"]["observed"], 2)
        self.assertEqual(side["tools"]["klayout_engine"]["source"], "test engine")
        wrong, gated, conservative = side["negative_controls"]
        for control, why in ((wrong, "wrong count"), (gated, "gated")):
            self.assertTrue(control["discriminating"])
            self.assertFalse(control["report_written"])
            self.assertEqual(control["error"], "coverage assertion failed: " + why)
        self.assertTrue(conservative["keeps_conservative_verdict"])

    def test_run_and_control_exit_codes(self):
        cases = [
            (("3", "1", "1", "4"), "run of record exited 3"),
            (("0", "0", "1", "4"), "negative control --expect-rule-categories"),
            (("0", "1", "3", "4"), "negative control --deck-var no_angle=true"),
            (("0", "1", "1", "0"), "no-assertion control"),
        ]
        for exits, reason in cases:
            with self.subTest(exits=exits):
                self.assertIn(reason, self.run_native(exits, expected_rc=1))
                self.assertEqual(list(self.out.iterdir()), [])

    def test_failure_preserves_previous_evidence(self):
        cases = [
            ("ihp-categories.json", ("expected_unique_categories",), 3, "static deck review"),
            ("ihp-record.json", ("coverage", "rule_categories"), ["rule.a", "rule.c"],
             "declared categories differ"),
            ("ihp-record.json", ("provenance", "input", "content_hash"), "changed", "input hash"),
            ("ihp-record.json", ("provenance", "deck", "content_hash"), "changed", "deck hash"),
            ("ihp-record.json", ("provenance", "klayout_version_mismatch"), True, "engine KLayout"),
            ("ihp-record.json", ("provenance", "klt_version"), "other", "is not revision"),
            ("ihp-record.json", ("coverage_assertion", "satisfied"), False, "coverage_assertion is"),
            ("ihp-record.json", ("coverage", "nothing_checked"), True, "coverage is not known"),
            ("ihp-record.json", ("engine_deck_errors",), ["deck error"], "tolerated deck errors"),
            ("ihp-record.json", ("status",), "coverage_unknown", "not clean"),
            ("ihp-record.json", ("violation_count",), 1, "NEW NATIVE FINDING(S)"),
            ("ihp-ctl-wrong-count.err", ("error", "message"), "unrelated failure",
             "negative control --expect-rule-categories"),
            ("ihp-ctl-gated-group.json", (), {"status": "clean"}, "report written: True"),
            ("ihp-ctl-no-assertion.json", ("coverage", "known"), True, "no-assertion control"),
        ]
        previous = b"previous evidence\n"
        report = self.out / "vco-drc-ihp.json"
        assertion = self.out / "vco-drc-ihp-assertion.json"
        for output in (report, assertion):
            output.write_bytes(previous)
        for filename, keys, value, reason in cases:
            with self.subTest(filename=filename, keys=keys):
                with changed_json(self.tmp / filename, keys, value):
                    stdout = self.run_native(expected_rc=1)
                self.assertIn("NATIVE DRC CONTRACT NOT MET", stdout)
                self.assertIn(reason, stdout)
                self.assertEqual(report.read_bytes(), previous)
                self.assertEqual(assertion.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
