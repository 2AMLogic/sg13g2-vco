"""Known-answer tests for sim/tank-screen/dr006_screen.py (DR-006 amendment,
issue #534).  The script is run as a `python3 -I` subprocess; expected values
here are the issue's two reference checks and the design/README.md figures,
none of which is read from the script.
"""
import json
import unittest

from _loader import run_script

SCREEN = "sim/tank-screen/dr006_screen.py"


class Dr006ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = run_script(SCREEN, "--selfcheck")
        assert proc.returncode == 0, proc.stderr
        cls.sc = json.loads(proc.stdout)

    def test_labelled_not_evidence(self):
        self.assertIn("NOT EVIDENCE", self.sc["label"])

    def test_reference_check_1_substrate_small_cell_ratio(self):
        # 18.99 / 14.07 ~ 1.350 (issue #534 test plan; design/README.md:526)
        eff = self.sc["small_cell_effective_ff"]
        self.assertAlmostEqual(eff["vctrl3p3"], 18.99, delta=0.01)
        self.assertAlmostEqual(eff["vctrl0"], 14.07, delta=0.01)
        self.assertAlmostEqual(self.sc["small_cell_ratio_tank_calibrated"], 1.350, delta=0.001)

    def test_reference_check_2_historical_bank_fixed_c(self):
        # 8 x 10.4522 fF = 83.62 fF at Cmax; at F/V = 0.227 that allows 18.98 fF,
        # below the 20.57 fF baseline MIM
        self.assertAlmostEqual(self.sc["historical_bank_cmax_ff"], 83.62, delta=0.01)
        self.assertAlmostEqual(self.sc["f_allowed_at_clear_ff"], 18.98, delta=0.01)
        self.assertAlmostEqual(self.sc["baseline_mim_ff"], 20.57, delta=0.01)
        self.assertLess(self.sc["f_allowed_at_clear_ff"], self.sc["baseline_mim_ff"])

    def test_card_j_reproduces_tank_calibrated_junction(self):
        # design/README.md: 16 cells x ~8.4 fF; the A/B record implies 8.50-8.54 fF
        for v in self.sc["j_tank_implied_ff"].values():
            self.assertAlmostEqual(self.sc["j_card_ff"], 8.4, delta=0.1)
            self.assertAlmostEqual(self.sc["j_card_ff"] / v, 1.0, delta=0.02)
        self.assertAlmostEqual(self.sc["small_cell_ratio_card"],
                               self.sc["small_cell_ratio_tank_calibrated"], delta=0.001)

    def test_no_original_geometry_passes(self):
        self.assertEqual(sorted(self.sc["verdicts"]), ["mos_large", "mos_mid", "mos_small", "mos_xlarge"])
        for dev, status in self.sc["verdicts"].items():
            self.assertEqual(status, "ruled out", dev)
            self.assertTrue(self.sc["fails"][dev], dev)

    def test_small_cell_fails_the_device_ratio(self):
        self.assertIn("device ratio", self.sc["fails"]["mos_small"])
        self.assertNotIn("row 5 Q", self.sc["fails"]["mos_small"])

    def test_larger_cells_fail_row_5_not_the_ratio(self):
        for dev in ("mos_mid", "mos_large", "mos_xlarge"):
            self.assertIn("row 5 Q", self.sc["fails"][dev])
            self.assertNotIn("device ratio", self.sc["fails"][dev])

    def test_small_cell_best_in_band_ratio_below_row_2(self):
        # Even at F = 0 the p11 L(f) dispersion holds the small cell under 1.15;
        # the constant-L ceiling sqrt(1.350) = 1.162 is not realised in band.
        best = self.sc["max_realised_ratio_in_band"]["mos_small"]
        self.assertGreater(best, 1.11)
        self.assertLess(best, 1.15)


if __name__ == "__main__":
    unittest.main()
