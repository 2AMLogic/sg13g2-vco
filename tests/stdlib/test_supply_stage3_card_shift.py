"""Regressions for the mixed-card supply-cross record (issue #595)."""
import csv
import tempfile
import unittest
from pathlib import Path

from _loader import ROOT, run_script

SCRIPT = "sim/oscillator-core/klt-sim/supply-stage3/card_shift.py"
RECORDS = Path(ROOT) / "sim/oscillator-core/records"
RECORD = "20261230-164647-c8734a40-41b84142-supply-stage3"
ESCALATION = RECORDS / f"{RECORD}-escalation.csv"
CARD_SHIFT = RECORDS / f"{RECORD}-card-shift.csv"


class CardShiftTests(unittest.TestCase):
    def test_committed_result_preserves_stage2_margins_and_shifts_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "card-shift.csv"
            result = run_script(SCRIPT, str(ESCALATION), str(output))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), CARD_SHIFT.read_bytes())
            with output.open(newline="") as src:
                rows = list(csv.DictReader(src))

        self.assertEqual(len(rows), 180)
        low_rail_swing = {
            r["process"]: r for r in rows
            if r["rail_v"] == "2.970" and r["row"] == "row7_swing"
        }
        for process, margin in (("ss_wcs_wcs", "-0.0317"), ("ff_bcs_bcs", "-0.0241")):
            with self.subTest(process=process):
                row = low_rail_swing[process]
                self.assertTrue(row["card"].startswith("ruled"))
                self.assertEqual(row["stage3_margin"], margin)
                self.assertEqual(row["envelope_margin"], margin)
        for process, margin in (("tt_wcs_wcs", "-0.0417"), ("tt_bcs_bcs", "-0.026")):
            with self.subTest(process=process):
                row = low_rail_swing[process]
                self.assertEqual(row["card"], "overlay")
                self.assertEqual(row["envelope_margin"], margin)

    def test_incomplete_or_invalid_identity_sets_produce_no_output(self):
        with ESCALATION.open(newline="") as src:
            reader = csv.DictReader(src)
            header = reader.fieldnames
            rows = list(reader)

        def hot_high_rail_swing(process):
            return next(
                i for i, row in enumerate(rows)
                if (row["process"], row["temp_c"], row["rail_v"], row["row"])
                == (process, "125", "3.630", "row7_swing")
            )

        point = hot_high_rail_swing("tt_typ_bcs")
        duplicate = rows[hot_high_rail_swing("tt_typ_typ")]
        unexpected = dict(rows[point], process="unknown")
        for error, replacement in (
            ("duplicate", [duplicate]),
            ("unexpected", [unexpected]),
            ("missing", []),
        ):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "escalation.csv"
                output = Path(tmp) / "card-shift.csv"
                with source.open("w", newline="") as dst:
                    writer = csv.DictWriter(dst, fieldnames=header)
                    writer.writeheader()
                    writer.writerows(rows[:point] + replacement + rows[point + 1:])
                result = run_script(SCRIPT, str(source), str(output))
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(error, result.stderr)
                self.assertFalse(output.exists())
