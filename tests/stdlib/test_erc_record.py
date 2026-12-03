"""Offline CLI tests for the ERC control record and verdict gate."""
import json
import tempfile
import unittest
from pathlib import Path

from _loader import ROOT, run_script


SCRIPT = "layout/scripts/erc_record.py"
EVIDENCE = Path(ROOT) / "layout/erc"
INTACT = EVIDENCE / "vco-erc.json"
CONTROL = EVIDENCE / "vco-erc-control.json"


class ErcRecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_committed_verdict(self):
        proc = run_script(SCRIPT, "assert-verdict", INTACT, CONTROL)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual((proc.stdout, proc.stderr), ("", ""))

    def test_verdict_drift(self):
        tap_error = "well_assertion_coverage is missing or does not span every drawn tap"
        cases = [
            (INTACT, ("erc_status",), "violations",
             "committed envelope erc_status is 'violations', expected 'clean'"),
            (INTACT, ("erc_finding_count",), 1,
             "committed envelope carries 1 erc findings, expected 0"),
            (INTACT, ("nets", 0, "matched_islands"), 2,
             "supply 'VDD' resolves to 2 islands, expected exactly 1"),
            (INTACT, ("nets", 1, "unlabelled_islands"), 5,
             "supply '0': unlabelled islands 5 exceed the declared carve-out 4"),
            (INTACT, ("erc_coverage", "skipped"), ["erc.missing_tie"],
             "erc_coverage.skipped is non-empty: ['erc.missing_tie']"),
            (INTACT, ("erc_coverage", "well_assertion_coverage"), [], tap_error),
            (INTACT, ("erc_coverage", "well_assertion_coverage"), [{}], tap_error),
            (INTACT, ("erc_coverage", "well_assertion_coverage"),
             [{"uncovered_tap_fraction": 0.0}, {"uncovered_tap_fraction": 0.5}], tap_error),
            (CONTROL, ("rejected",), False, "the negative control was not rejected: rejected=False"),
            (CONTROL, ("rejected",), 1, "the negative control was not rejected: rejected=1"),
        ]
        for source, keys, value, message in cases:
            with self.subTest(keys=keys, value=value):
                data = json.loads(source.read_bytes())
                parent = data
                for key in keys[:-1]:
                    parent = parent[key]
                parent[keys[-1]] = value
                scratch = self.tmp / source.name
                scratch.write_text(json.dumps(data))
                env = scratch if source == INTACT else INTACT
                control = scratch if source == CONTROL else CONTROL
                proc = run_script(SCRIPT, "assert-verdict", env, control)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertEqual(proc.stdout, "")
                self.assertEqual(proc.stderr, f"ERC VERDICT DRIFT: {message}\n")

    def write_control(self, broken, intact=INTACT):
        report = self.tmp / "broken.json"
        report.write_text(json.dumps(broken))
        out = self.tmp / CONTROL.name
        proc = run_script(SCRIPT, "control-record", out, intact, report,
                          "layout/vco.gds", "layout/erc/vco-erc-spec.json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        return out, proc.stdout

    def test_reproduces_committed_control(self):
        broken = {
            "erc_status": "violations",
            "erc_finding_count": 3,
            "erc_findings": [{"rule": "erc.unlabelled_conductor"},
                             {"rule": "erc.missing_tie", "net": "0"},
                             {"rule": "erc.unlabelled_conductor"}],
            "nets": [{"name": "0", "matched_islands": 1},
                     {"name": "VDD", "matched_islands": 1}],
        }
        out, stdout = self.write_control(broken)
        self.assertEqual(out.read_bytes(), CONTROL.read_bytes())
        self.assertEqual(stdout, "  control: committed=clean control=violations rejected=True\n")

    def test_control_rejection(self):
        cases = [
            ("clean", "violations", "erc.unconnected_net", "0", True),
            ("clean", "clean", "erc.missing_tie", "0", False),
            ("violations", "violations", "erc.missing_tie", "0", False),
            ("clean", "violations", "erc.missing_tie", "VDD", False),
            ("clean", "violations", "erc.unlabelled_conductor", "0", False),
        ]
        intact = self.tmp / "intact.json"
        for base, status, rule, net, rejected in cases:
            with self.subTest(base=base, status=status, rule=rule, net=net):
                intact.write_text(json.dumps({"erc_status": base}))
                broken = {"erc_status": status, "erc_findings": [{"rule": rule, "net": net}]}
                out, stdout = self.write_control(broken, intact)
                record = json.loads(out.read_bytes())
                self.assertIs(record["rejected"], rejected)
                if not rejected:
                    self.assertTrue(record["evidence"].startswith("FAILED CONTROL:"))
                self.assertEqual(stdout, f"  control: committed={base} control={status} "
                                         f"rejected={rejected}\n")


if __name__ == "__main__":
    unittest.main()
