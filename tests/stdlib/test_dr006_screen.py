"""Known-answer tests for sim/tank-screen/dr006_screen.py (DR-006 amendment,
issue #534).  Exercise the CLI against committed records and inject
missing samples and hypothetical devices to check the qualification gate.
"""
import json
import unittest
from unittest.mock import patch

from _loader import load_module, run_script

SCREEN = "sim/tank-screen/dr006_screen.py"


class Dr006ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = run_script(SCREEN, "--selfcheck")
        assert proc.returncode == 0, proc.stderr
        cls.sc = json.loads(proc.stdout)
        cls.screen = load_module("dr006_screen", SCREEN)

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
        ratio = self.sc["geoms"]["mos_small"]["nominal_ratio"]
        self.assertAlmostEqual(ratio, self.sc["small_cell_ratio_tank_calibrated"], delta=0.001)
        self.assertAlmostEqual(self.sc["substrate_bank_cmax_ff"], 151.93, delta=0.02)

    def test_four_geometries_have_no_witness(self):
        geoms = self.sc["geoms"]
        self.assertEqual(set(geoms), {"mos_small", "mos_mid", "mos_large", "mos_xlarge"})
        for dev, g in geoms.items():
            self.assertIsNone(g["witness"], dev)
            self.assertEqual(g["status"], "no qualifying bank in screen", dev)
        self.assertLess(geoms["mos_small"]["nominal_ratio"], 1.427)
        mid = geoms["mos_mid"]
        self.assertGreater(mid["worst_ratio"][0], 1.427)
        self.assertGreater(mid["share_needed"], 0.59)
        self.assertLess(mid["share_allowed"], 0.20)

    def test_lossy_cells_use_operating_frequency_and_differential_count(self):
        # Dense TT/27 C core record: 80.8404 / 119.004 fF at 5 GHz.
        g = self.sc["geoms"]["mos_large"]
        c3, c0 = g["cell_ff"]
        self.assertAlmostEqual(c3 - c0, 80.8404 - 119.004, places=4)
        self.assertAlmostEqual(g["nominal_ratio"], 0.744, places=3)
        b = g["cases"]["baseline"]
        self.assertEqual(b["n_side"], 1)
        self.assertAlmostEqual(b["v_3p3_ff"], 55.48, delta=0.01)
        self.assertAlmostEqual(b["v_0_ff"], 74.56, delta=0.01)
        self.assertGreater(b["f_vctrl3p3"], b["f_vctrl0"])
        self.assertAlmostEqual(b["centre"] / 1e9, 4.94, delta=0.01)
        self.assertLess(b["loaded_q"], 1.0)
        x = self.sc["geoms"]["mos_xlarge"]["cases"]["baseline"]
        self.assertAlmostEqual(x["v_3p3_ff"] / b["v_3p3_ff"], 4, places=4)

    def test_sampled_small_cell_maximum_is_diagnostic(self):
        best = self.sc["geoms"]["mos_small"]["best_sampled"]
        self.assertEqual((best["n_side"], best["fixed_ff"]), (14, 0))
        self.assertAlmostEqual(best["ratio"], 1.124, delta=0.001)

    def test_diode_loss_at_required_share(self):
        for d in self.sc["diodes"].values():
            self.assertLess(d["q_best"], 0.45)
            self.assertLess(d["share_allowed"], 0.028)
            self.assertGreater(d["share_needed"], 0.66)

    def test_missing_either_bias_leaves_qualification_open(self):
        screen = self.screen
        for bias in (0.0, 3.3):
            with self.subTest(bias=bias):
                rec = screen.load_varactor()
                del rec["small", "ss", "27", bias]
                g = screen.screen_geometry(rec, "mos_small", screen.p11_port())
                self.assertEqual(g["missing"], [["ss", "27", bias]])
                self.assertEqual(g["status"], "open: incomplete endpoints")
                self.assertIsNone(g["witness"])

    def test_mid_q_eight_does_not_combine_passes_from_different_banks(self):
        screen = self.screen
        rec = screen.load_varactor()
        for corner in screen.CORNERS:
            rec["mid", *corner, 0.0]["q5"] = 8
        g = screen.screen_geometry(rec, "mos_mid", screen.p11_port())
        self.assertGreater(g["worst_ratio"][0], 1.427)
        self.assertGreater(g["cases"]["minimum_mim"]["ratio"], 1.15)
        self.assertTrue(all(row["loaded_q"] < 6 for row in g["cases"].values()))
        self.assertIsNone(g["witness"])

    def test_witness_identifies_one_implementable_bank_at_all_corners(self):
        screen = self.screen
        weak_corner = None

        def measured_endpoint(rec, dev, corner, bias, frequencies, curves):
            q = 2 if corner == weak_corner else 100
            cap = (30 if bias == 0 else 12) * 1e-15
            return [screen.core_y(f, cap, q) for f in frequencies]

        with patch.object(screen, "endpoint", measured_endpoint):
            port = screen.p11_port()
            witness = screen.screen_geometry({}, "mos_mid", port)["witness"]
            self.assertIsNotNone(witness)
            self.assertGreater(witness["fixed_ff"], 0)
            self.assertEqual(len(witness["corners"]), 10)
            for b in witness["corners"].values():
                self.assertEqual((b["n_side"], b["fixed_ff"]), (witness["n_side"], witness["fixed_ff"]))
                self.assertTrue(4.5e9 <= b["centre"] <= 5.5e9)
                self.assertGreaterEqual(b["ratio"], 1.15)
                self.assertGreaterEqual(b["tank_c_ratio"], 1.3225)
                self.assertGreaterEqual(b["loaded_q"], 6)
            weak_corner = ("ss", "-40")
            self.assertIsNone(screen.screen_geometry({}, "mos_mid", port)["witness"])


if __name__ == "__main__":
    unittest.main()
