"""Known-answer tests for sim/bn-substrate-tank/{make_requests,analyze}.py.

Both scripts run all their work at import time (no main guard), so they are
exercised as subprocesses in isolated mode (python3 -I), never imported.
The tests only read the committed inputs and write under a temp dir; they do
not touch sim/ results.
"""
import csv
import json
import math
import os
import tempfile
import unittest

from _loader import ROOT, run_script

MAKE = "sim/bn-substrate-tank/make_requests.py"
ANALYZE = "sim/bn-substrate-tank/analyze.py"
COMMITTED_DECKS = "sim/bn-substrate-tank/records/20261023-185723-940760a-5e2155d9/decks"


def read_json(*parts):
    with open(os.path.join(*parts)) as fh:
        return json.load(fh)


class MakeRequestsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = cls._tmp.name
        cls.proc = run_script(MAKE, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_exits_clean(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.assertIn("ok " + self.out, self.proc.stdout)

    def test_variant_and_point_inventory(self):
        self.assertEqual(
            sorted(os.listdir(self.out)),
            ["bn-sub", "bn-tank"])
        for v, n in (("bn-tank", 5), ("bn-sub", 5)):
            self.assertEqual(len(os.listdir(os.path.join(self.out, v))), n, v)
        self.assertEqual(
            sorted(os.listdir(os.path.join(self.out, "bn-tank"))),
            ["ff_v1.5", "ss_v1.5", "tt_v0.0", "tt_v1.5", "tt_v3.3"])

    def test_cell_values_known_answer(self):
        # Values are the committed varactor record rows (mos small, 27 C),
        # selected through V_rec = 3.3 - Vctrl (see make_requests.py).
        for vc, c, q in ((1.5, 5.63033e-15, 83.9788),    # V_rec 1.8
                         (0.0, 5.56899e-15, 84.9210),    # V_rec 3.3
                         (3.3, 1.04522e-14, 44.7882)):   # V_rec 0.0
            cell = read_json(self.out, "bn-tank", "tt_v%s" % vc, "cell.json")
            self.assertEqual(cell["c_cell_f"], c)
            self.assertEqual(cell["q5"], q)
            self.assertAlmostEqual(cell["r_cell_ohm"],
                                   1.0 / (2 * math.pi * 5e9 * c * q), delta=1e-9)

    def test_bn_connection_is_the_only_variable(self):
        def deck(v):
            with open(os.path.join(self.out, v, "tt_v1.5", "tank.spice")) as fh:
                return fh.read()
        tank, sub = deck("bn-tank"), deck("bn-sub")
        self.assertIn("XCVP1 VCTRL OUTP OUTP svar", tank)
        self.assertIn("XCVN16 VCTRL OUTN OUTN svar", tank)
        self.assertIn("XCVP1 VCTRL OUTP 0 svar", sub)
        self.assertIn("XCVN16 VCTRL OUTN 0 svar", sub)
        self.assertEqual(tank.count("\nXCV"), 32)
        self.assertEqual(sub.count("\nXCV"), 32)
        self.assertNotIn(" tnom", tank)

    def test_dsubw_overlay_and_tnom_retired(self):
        # Issue #95: every new deck carries the upstream-corrected card
        # (vj 0.1 -> 0.3357, IHP-Open-PDK PR #1102) and nothing else changed;
        # the tnom workaround variants are no longer generated.
        v030 = (".model dsubw d is = 2.45E-17 jsw = 5.959E-10 n = 4 ns = 1.029 cjo = 1.444E-15 "
                "vj = 0.1 m = 0.1052 cjp = 1.117E-09 php = 0.457 mjsw = 0.2595 fc = 0.95 cta = 1E-06")
        for v in ("bn-tank", "bn-sub"):
            with open(os.path.join(self.out, v, "tt_v1.5", "tank.spice")) as fh:
                deck = fh.read()
            cards = [ln for ln in deck.splitlines() if ln.startswith(".model dsubw")]
            self.assertEqual(cards, [v030.replace("vj = 0.1 ", "vj = 0.3357 ")])
            self.assertNotIn("tnom", [t for ln in cards for t in ln.split()])
            self.assertIn("0243d867c6b7493526b141d2e4d74afa027e5b8e", deck)
            cell = read_json(self.out, v, "tt_v1.5", "cell.json")
            self.assertNotIn("dsubw_tnom", cell)
            self.assertEqual(cell["dsubw_overlay"]["upstream_pull_request"],
                             "IHP-GmbH/IHP-Open-PDK#1102")
            self.assertEqual(cell["dsubw_overlay"]["v030_card"], v030)
        self.assertFalse(os.path.exists(os.path.join(self.out, "bn-sub-tnom125")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "bn-sub-tnom85")))

    def test_request_shape(self):
        req = read_json(self.out, "bn-tank", "tt_v1.5", "request.json")
        self.assertEqual(req["engine"], "ngspice")
        self.assertEqual(req["netlist"], "tank.spice")
        self.assertEqual(req["corners"]["temperature_c"], [-40, 27, 125])
        self.assertEqual([c["name"] for c in req["corners"]["process"]],
                         ["cap_typ", "cap_bcs", "cap_wcs"])
        self.assertEqual([m["name"] for m in req["measurements"]],
                         ["zpk", "f0", "f_p45", "f_m45"])

    def test_missing_outdir_argument_fails(self):
        p = run_script(MAKE)
        self.assertNotEqual(p.returncode, 0)

    def test_default_output_matches_committed_record_byte_for_byte(self):
        # All 30 files (tank.spice, request.json, cell.json across 2 variants x
        # 5 points) must match the committed baseline record byte for byte.
        ref_dir = os.path.join(ROOT, COMMITTED_DECKS)
        expected_files = sorted(os.listdir(ref_dir))
        self.assertEqual(len(expected_files), 30)
        checked = []
        for variant in ("bn-sub", "bn-tank"):
            for point in ("ff_v1.5", "ss_v1.5", "tt_v0.0", "tt_v1.5", "tt_v3.3"):
                for gen_name, ref_suffix in (("tank.spice", ".spice"),
                                             ("request.json", ".request.json"),
                                             ("cell.json", ".cell.json")):
                    ref_name = "%s__%s%s" % (variant, point, ref_suffix)
                    with open(os.path.join(self.out, variant, point, gen_name), "rb") as fh:
                        got = fh.read()
                    with open(os.path.join(ref_dir, ref_name), "rb") as fh:
                        want = fh.read()
                    self.assertEqual(got, want, ref_name)
                    checked.append(ref_name)
        self.assertEqual(sorted(checked), expected_files)


class CandidateSizingTests(unittest.TestCase):
    """Issue #93: explicit sizing, baseline defaults preserved, bn always 0."""

    def _gen(self, *extra):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = run_script(MAKE, tmp.name, *extra)
        return tmp.name, p

    def test_candidate_sizing(self):
        out, p = self._gen("--cells", "14", "--mim-um", "1.14", "--candidate", "c14")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(os.listdir(out), ["c14"])
        with open(os.path.join(out, "c14", "tt_v1.5", "tank.spice")) as fh:
            deck = fh.read()
        self.assertIn("cap_cmim w=1.14e-6 l=1.14e-6", deck)
        self.assertEqual(deck.count("\nXCVP"), 14)
        self.assertEqual(deck.count("\nXCVN"), 14)
        # every varactor cell's bn is the substrate
        for ln in deck.splitlines():
            if ln.startswith("XCV"):
                self.assertTrue(ln.endswith(" 0 svar"), ln)
        cell = read_json(out, "c14", "tt_v1.5", "cell.json")
        self.assertEqual((cell["cells_per_side"], cell["mim_side_um"]), (14, 1.14))

    def test_defaults_unchanged(self):
        out, p = self._gen()
        with open(os.path.join(out, "bn-sub", "tt_v1.5", "tank.spice")) as fh:
            deck = fh.read()
        self.assertIn("cap_cmim w=3.65e-6 l=3.65e-6", deck)
        self.assertEqual(deck.count("\nXCV"), 32)

    def test_illegal_or_unnamed_sizing_rejected(self):
        self.assertNotEqual(self._gen("--cells", "14")[1].returncode, 0)
        self.assertNotEqual(self._gen("--mim-um", "1.0", "--candidate", "x")[1].returncode, 0)
        self.assertNotEqual(self._gen("--candidate", "a__b")[1].returncode, 0)


class ArgumentContainmentTests(unittest.TestCase):
    """Issue #209: bad arguments fail before any write, in or outside outdir."""

    def _run(self, *extra):
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        out = os.path.join(parent.name, "out")
        os.mkdir(out)
        p = run_script(MAKE, out, *extra)
        return parent.name, out, p

    def _rejected(self, *extra):
        parent, out, p = self._run(*extra)
        self.assertNotEqual(p.returncode, 0, extra)
        self.assertEqual(os.listdir(out), [], extra)
        self.assertEqual(os.listdir(parent), ["out"], extra)
        self.assertTrue(p.stderr.strip(), extra)

    def test_nonfinite_or_small_mim_rejected(self):
        for v in ("nan", "inf", "-inf", "1.0", "1.139"):
            self._rejected("--mim-um", v, "--candidate", "x")

    def test_bad_candidate_names_rejected(self):
        for name in ("", "/abs", "/tmp/escape", "..", ".", "../up", "a/b", "a\\b",
                     "a__b", ".hidden", "-x", "a b", "x" * 65):
            self._rejected("--candidate", name)

    def test_legal_candidate_writes_only_inside_outdir(self):
        parent, out, p = self._run("--cells", "15", "--mim-um", "2.5",
                                   "--candidate", "Cand-1.v2_x")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(os.listdir(parent), ["out"])
        self.assertEqual(os.listdir(out), ["Cand-1.v2_x"])

    def test_default_generation_without_option(self):
        parent, out, p = self._run()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(os.listdir(out)), ["bn-sub", "bn-tank"])
        self.assertEqual(os.listdir(parent), ["out"])


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh)


def report(f0, fp45, fm45, zpk, process="cap_typ", temp=27, status="pass"):
    ms = [{"name": "f0", "value": f0}, {"name": "f_p45", "value": fp45},
          {"name": "f_m45", "value": fm45}, {"name": "zpk", "value": zpk}]
    return {"corners": [{"process": process, "temperature_c": temp,
                         "status": status, "measurements": ms}],
            "environment": {"remote": {"job_id": "job-1"}}}


def add_point(rec, variant, mos, vctrl, rpt):
    name = "%s__%s_v%s" % (variant, mos, vctrl)
    write_json(os.path.join(rec, "reports", name + ".json"), rpt)
    write_json(os.path.join(rec, "decks", name + ".cell.json"),
               {"mos": mos, "vctrl": vctrl})


def multi_report(corners, job="job-1"):
    """corners: list of (process, temp, f0, fp45, fm45, zpk[, status])."""
    out = []
    for c in corners:
        process, temp, f0, fp, fm, zpk = c[:6]
        ms = [{"name": "f0", "value": f0}, {"name": "f_p45", "value": fp},
              {"name": "f_m45", "value": fm}, {"name": "zpk", "value": zpk}]
        out.append({"process": process, "temperature_c": temp,
                    "status": c[6] if len(c) > 6 else "pass", "measurements": ms})
    return {"corners": out, "environment": {"remote": {"job_id": job}}}


def add_request(rec, variant, mos, vctrl, processes, temps):
    name = "%s__%s_v%s" % (variant, mos, vctrl)
    write_json(os.path.join(rec, "decks", name + ".request.json"),
               {"corners": {"process": [{"name": p, "sections": [p]} for p in processes],
                            "temperature_c": list(temps)}})


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.rec = self._tmp.name

    def _populate(self):
        # Q = f0 / (f_m45 - f_p45): 5e9 / (5.5e9 - 4.5e9) = 5.0 ; new: 6.0
        for vc, f0 in ((0.0, 6e9), (3.3, 4e9)):
            add_point(self.rec, "bn-tank", "tt", vc,
                      report(f0, f0 - 0.5e9, f0 + 0.5e9, 100.0))
            add_point(self.rec, "bn-sub", "tt", vc,
                      report(f0 * 1.1, f0 * 1.1 - 0.5e9, f0 * 1.1 + 0.5e9, 150.0))

    def test_known_answer_outputs(self):
        self._populate()
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("4 rows; 2 paired deltas", p.stdout)

        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertEqual(len(rows), 4)
        base = [r for r in rows if r["variant"] == "bn-tank" and r["vctrl_v"] == "0.0"][0]
        self.assertEqual(base["status"], "ok")
        self.assertEqual(base["f0_ghz"], "6.0")
        self.assertEqual(base["q_phase45"], "6.0")   # 6e9 / 1e9
        self.assertEqual(base["job"], "job-1")

        delta = read_csv(os.path.join(self.rec, "tank-ab-delta.csv"))
        self.assertEqual(len(delta), 2)
        d0 = [r for r in delta if r["vctrl_v"] == "0.0"][0]
        self.assertEqual(d0["df0_pct"], "10.0")
        self.assertEqual(d0["zpk_ratio"], "1.5")
        self.assertEqual(d0["q_old"], "6.0")
        self.assertEqual(d0["q_new"], "6.6")         # 6.6e9 / 1e9
        self.assertEqual(d0["dq_pct"], "10.0")

        tun = read_csv(os.path.join(self.rec, "tank-ab-tuning.csv"))
        self.assertEqual(len(tun), 2)                # bn-tank and bn-sub
        t = [r for r in tun if r["variant"] == "bn-tank"][0]
        self.assertEqual(t["f0_vctrl0_ghz"], "6.0")
        self.assertEqual(t["f0_vctrl3p3_ghz"], "4.0")
        self.assertEqual(t["fmax_over_fmin"], "1.5")

    def test_failed_corner_is_flagged_not_dropped(self):
        self._populate()
        bad = report(5e9, 4.5e9, 5.5e9, 100.0, status="fail")
        add_point(self.rec, "bn-sub", "ss", 1.5, bad)
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        flagged = [r for r in rows if r["mos"] == "ss"]
        self.assertEqual(len(flagged), 1)
        self.assertTrue(flagged[0]["status"].startswith("NO-VALUE"))
        self.assertEqual(flagged[0]["f0_ghz"], "")

    def test_unparseable_report_is_no_report(self):
        self._populate()
        os.makedirs(os.path.join(self.rec, "reports"), exist_ok=True)
        with open(os.path.join(self.rec, "reports", "bn-sub__tt_v1.5.json"), "w") as fh:
            fh.write("{ not json")
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertIn("NO-REPORT", [r["status"] for r in rows])

    # ---- issue #166: validation, coverage, exit status ----

    def _one(self, f0, fp, fm, zpk, variant="bn-sub"):
        self._populate()
        add_point(self.rec, variant, "ss", 1.5, report(f0, fp, fm, zpk))
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = [r for r in read_csv(os.path.join(self.rec, "tank-ab.csv")) if r["mos"] == "ss"]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_invalid_values_are_flagged_with_blank_derived(self):
        cases = {
            "nan": (float("nan"), 4.5e9, 5.5e9, 100.0),
            "inf": (5e9, 4.5e9, float("inf"), 100.0),
            "bool": (True, 4.5e9, 5.5e9, 100.0),
            "string": ("5e9", 4.5e9, 5.5e9, 100.0),
            "zero f0": (0, 4.5e9, 5.5e9, 100.0),
            "negative zpk": (5e9, 4.5e9, 5.5e9, -1.0),
            "zero bandwidth": (5e9, 5e9, 5e9, 100.0),
            "negative bandwidth": (5e9, 5.5e9, 4.5e9, 100.0),
            "f0 outside": (6e9, 4.5e9, 5.5e9, 100.0),
        }
        for label, args in cases.items():
            with self.subTest(label):
                self.setUp()
                r = self._one(*args)
                self.assertTrue(r["status"].startswith("NO-VALUE ("), r["status"])
                self.assertGreater(len(r["status"]), len("NO-VALUE ()"))
                for k in ("f0_ghz", "q_phase45"):
                    self.assertEqual(r[k], "")
                self.assertNotIn("nan", r["zpk_ohm"].lower() + "x")
                self.assertNotIn("inf", r["zpk_ohm"].lower())
                for fn in ("tank-ab.csv", "tank-ab-delta.csv", "tank-ab-tuning.csv"):
                    with open(os.path.join(self.rec, fn)) as fh:
                        txt = fh.read().lower()
                    self.assertNotIn("nan", txt)
                    self.assertNotIn("inf", txt)

    def test_zero_baseline_never_raises(self):
        # baseline f0 tiny enough to round to 0.0 GHz; its pair must be skipped
        self._populate()
        add_point(self.rec, "bn-tank", "tt", 1.5, report(1.0, 0.5, 1.5, 100.0))
        add_point(self.rec, "bn-sub", "tt", 1.5, report(5e9, 4.5e9, 5.5e9, 100.0))
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        delta = read_csv(os.path.join(self.rec, "tank-ab-delta.csv"))
        self.assertEqual(len(delta), 2)    # the vctrl 1.5 pair was omitted
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertIn("DELTA-SKIPPED", [c["outcome"] for c in cov])

    def test_legacy_record_is_coverage_unchecked(self):
        self._populate()
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual({c["outcome"] for c in cov}, {"COVERAGE-UNCHECKED"})
        self.assertEqual(len(cov), 4)
        self.assertIn("COVERAGE-UNCHECKED", p.stderr)

    def test_valid_request_report_pair_is_complete(self):
        procs, temps = ["cap_typ", "cap_bcs"], [27, 125]
        corners = [(pr, t, 5e9, 4.5e9, 5.5e9, 100.0) for pr in procs for t in temps]
        add_point(self.rec, "bn-tank", "tt", 1.5, multi_report(corners))
        add_request(self.rec, "bn-tank", "tt", 1.5, procs, temps)
        p = run_script(ANALYZE, self.rec, "--strict")
        self.assertEqual(p.returncode, 0, p.stderr)
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual([c["outcome"] for c in cov], ["ok"] * 4)
        self.assertEqual(len(read_csv(os.path.join(self.rec, "tank-ab.csv"))), 4)

    def test_partial_duplicate_and_unexpected_corners(self):
        procs, temps = ["cap_typ", "cap_bcs"], [27, 125]
        good = (5e9, 4.5e9, 5.5e9, 100.0)
        corners = [("cap_typ", 27) + good,
                   ("cap_bcs", 27) + good, ("cap_bcs", 27) + good,   # duplicate
                   ("cap_wcs", 27) + good]                           # unexpected
        add_point(self.rec, "bn-tank", "tt", 1.5, multi_report(corners))
        add_request(self.rec, "bn-tank", "tt", 1.5, procs, temps)
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)       # default: gaps do not fail
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        out = sorted((c["process"], c["temp_c"], c["outcome"]) for c in cov)
        self.assertEqual(out.count(("cap_bcs", "27", "DUPLICATE-CORNER")), 2)
        self.assertIn(("cap_wcs", "27", "UNEXPECTED-CORNER"), out)
        self.assertIn(("cap_typ", "27", "ok"), out)
        self.assertIn(("cap_typ", "125", "MISSING-CORNER"), out)
        self.assertIn(("cap_bcs", "125", "MISSING-CORNER"), out)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertEqual(sum(r["status"] == "ok" for r in rows), 1)

    def test_empty_corners_reports_all_missing_and_strict_exit(self):
        add_point(self.rec, "bn-tank", "tt", 1.5, {"corners": []})
        add_request(self.rec, "bn-tank", "tt", 1.5, ["cap_typ"], [27, 125])
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual([c["outcome"] for c in cov], ["MISSING-CORNER"] * 2)
        self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_absent_report_with_request_is_no_report(self):
        add_request(self.rec, "bn-sub", "tt", 1.5, ["cap_typ"], [27, 125])
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual([c["outcome"] for c in cov], ["NO-REPORT"] * 2)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertEqual([r["status"] for r in rows], ["NO-REPORT"])

    def test_malformed_corner_and_missing_cell_do_not_stop_others(self):
        good = {"process": "cap_typ", "temperature_c": 27, "status": "pass",
                "measurements": [{"name": "f0", "value": 5e9}, {"name": "f_p45", "value": 4.5e9},
                                 {"name": "f_m45", "value": 5.5e9}, {"name": "zpk", "value": 1.0}]}
        rpt = {"corners": [{"process": "cap_bcs"}, "junk", good]}   # no status/measurements
        add_point(self.rec, "bn-tank", "tt", 1.5, rpt)
        # a second point whose cell.json is missing
        write_json(os.path.join(self.rec, "reports", "bn-tank__tt_v0.0.json"),
                   {"corners": [good]})
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(r["status"] == "ok" for r in rows), 1)
        self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_model_failure_is_not_a_strict_gap(self):
        procs = ["cap_typ"]
        bad = multi_report([("cap_typ", 125, 5e9, 4.5e9, 5.5e9, 1.0, "fail")])
        add_point(self.rec, "bn-sub", "tt", 1.5, bad)
        add_request(self.rec, "bn-sub", "tt", 1.5, procs, [125])
        p = run_script(ANALYZE, self.rec, "--strict")
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertTrue(rows[0]["status"].startswith("NO-VALUE"))
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual(cov[0]["outcome"], "NO-VALUE")

    # ---- PR #168 review: unhashable process, bad temperature, bad request ----

    GOOD = (5e9, 4.5e9, 5.5e9, 100.0)

    def _assert_no_nonfinite(self):
        for fn in ("tank-ab.csv", "tank-ab-delta.csv", "tank-ab-tuning.csv",
                   "tank-ab-coverage.csv"):
            with open(os.path.join(self.rec, fn)) as fh:
                txt = fh.read().lower()
            self.assertNotIn("nan", txt, fn)
            self.assertNotIn("inf", txt, fn)

    def test_unhashable_process_flags_only_its_row(self):
        corners = [(["x"], 27) + self.GOOD, ({"a": 1}, 27) + self.GOOD,
                   ("cap_typ", 27) + self.GOOD]
        add_point(self.rec, "bn-tank", "tt", 1.5, multi_report(corners))
        for with_request in (False, True):
            with self.subTest(request=with_request):
                if with_request:
                    add_request(self.rec, "bn-tank", "tt", 1.5, ["cap_typ"], [27])
                p = run_script(ANALYZE, self.rec)
                self.assertEqual(p.returncode, 0, p.stderr)
                rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
                self.assertEqual(len(rows), 3)
                self.assertEqual([r["status"] for r in rows if r["status"] == "ok"], ["ok"])
                bad = [r for r in rows if r["status"] != "ok"]
                for r in bad:
                    self.assertIn("process not a string", r["status"])
                    self.assertEqual(r["mim"], "")
                    self.assertEqual(r["f0_ghz"], "")
                cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
                self.assertEqual([c["outcome"] for c in cov].count("INVALID"), 2)
                if with_request:
                    self.assertIn(("cap_typ", "27", "ok"),
                                  [(c["process"], c["temp_c"], c["outcome"]) for c in cov])
                self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_bad_temperature_is_invalid_never_ok(self):
        for label, temp in (("nan", float("nan")), ("inf", float("inf")),
                            ("-inf", float("-inf")), ("string", "27"),
                            ("bool", True), ("null", None), ("list", [27])):
            for with_request in (False, True):
                with self.subTest(temp=label, request=with_request):
                    self.setUp()
                    corners = [("cap_typ", temp) + self.GOOD, ("cap_bcs", 27) + self.GOOD]
                    add_point(self.rec, "bn-tank", "tt", 1.5, multi_report(corners))
                    if with_request:
                        add_request(self.rec, "bn-tank", "tt", 1.5,
                                    ["cap_typ", "cap_bcs"], [27])
                    p = run_script(ANALYZE, self.rec)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
                    self.assertEqual(len(rows), 2)
                    bad = [r for r in rows if r["mim"] != "cap_bcs"]
                    self.assertEqual(len(bad), 1)
                    self.assertIn("temperature not a finite number", bad[0]["status"])
                    self.assertEqual(bad[0]["temp_c"], "")
                    self.assertEqual(bad[0]["f0_ghz"], "")
                    good = [r for r in rows if r["mim"] == "cap_bcs"]
                    self.assertEqual(good[0]["status"], "ok")
                    cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
                    outs = [(c["process"], c["outcome"]) for c in cov]
                    self.assertIn(("cap_typ", "INVALID"), outs)
                    if with_request:
                        self.assertIn(("cap_typ", "MISSING-CORNER"), outs)
                        self.assertIn(("cap_bcs", "ok"), outs)
                    self._assert_no_nonfinite()
                    self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_unreadable_request_is_distinct_from_legacy(self):
        name = "bn-tank__tt_v1.5"
        bad_requests = {
            "not json": "{ nope",
            "no corners": json.dumps({"netlist": "tank.spice"}),
            "nan temp": '{"corners": {"process": [{"name": "cap_typ"}], "temperature_c": [NaN]}}',
            "string temp": json.dumps({"corners": {"process": [{"name": "cap_typ"}],
                                                   "temperature_c": ["27"]}}),
            "list process": json.dumps({"corners": {"process": [{"name": ["cap_typ"]}],
                                                    "temperature_c": [27]}}),
        }
        for label, body in bad_requests.items():
            for with_report in (True, False):
                with self.subTest(label, report=with_report):
                    self.setUp()
                    if with_report:
                        add_point(self.rec, "bn-tank", "tt", 1.5,
                                  multi_report([("cap_typ", 27) + self.GOOD]))
                    os.makedirs(os.path.join(self.rec, "decks"), exist_ok=True)
                    with open(os.path.join(self.rec, "decks", name + ".request.json"), "w") as fh:
                        fh.write(body)
                    p = run_script(ANALYZE, self.rec)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
                    outs = [c["outcome"] for c in cov]
                    self.assertIn("REQUEST-UNREADABLE", outs)
                    self.assertNotIn("COVERAGE-UNCHECKED", outs)
                    det = [c["detail"] for c in cov if c["outcome"] == "REQUEST-UNREADABLE"]
                    self.assertTrue(det[0].startswith("request unreadable"), det)
                    self.assertIn("REQUEST-UNREADABLE", p.stderr)
                    if with_report:
                        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
                        self.assertEqual([r["status"] for r in rows], ["ok"])
                    self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_corner_error_row_is_isolated_and_minimal(self):
        # Issue #502: a corner whose reduction raises (unhashable measurement
        # name) is one NO-VALUE (error: <Type>) row carrying the unit identity
        # only -- blank mim/temp_c/derived/job -- and never stops its sibling;
        # it is one INVALID coverage gap.  This row contract is unchanged by
        # moving the reduction into ../tools/record_inventory.py.
        bad = {"process": "cap_typ", "temperature_c": 27, "status": "pass",
               "measurements": [{"name": ["f0"], "value": 5e9}]}
        rpt = multi_report([("cap_bcs", 27) + self.GOOD])
        rpt["corners"].insert(0, bad)
        add_point(self.rec, "bn-tank", "tt", 1.5, rpt)
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = read_csv(os.path.join(self.rec, "tank-ab.csv"))
        self.assertEqual(rows, [
            {"variant": "bn-tank", "mos": "tt", "vctrl_v": "1.5", "mim": "", "temp_c": "",
             "status": "NO-VALUE (error: TypeError)", "f0_ghz": "", "zpk_ohm": "",
             "q_phase45": "", "job": ""},
            {"variant": "bn-tank", "mos": "tt", "vctrl_v": "1.5", "mim": "cap_bcs", "temp_c": "27",
             "status": "ok", "f0_ghz": "5.0", "zpk_ohm": "100.0", "q_phase45": "5.0",
             "job": "job-1"}])
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual([(c["outcome"], c["detail"]) for c in cov],
                         [("INVALID", "error: TypeError"),
                          ("COVERAGE-UNCHECKED", "no decks/bn-tank__tt_v1.5.request.json")])
        self.assertEqual(run_script(ANALYZE, self.rec, "--strict").returncode, 2)

    def test_no_arguments_fails(self):
        self.assertNotEqual(run_script(ANALYZE).returncode, 0)

    def _assert_empty_inventory(self):
        p = run_script(ANALYZE, self.rec)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("EMPTY-INVENTORY", p.stderr)
        cov = read_csv(os.path.join(self.rec, "tank-ab-coverage.csv"))
        self.assertEqual([c["outcome"] for c in cov], ["EMPTY-INVENTORY"])
        s = run_script(ANALYZE, self.rec, "--strict")
        self.assertEqual(s.returncode, 2, s.stderr)
        self.assertIn("EMPTY-INVENTORY", s.stderr)

    def test_empty_directory_is_gap(self):
        self._assert_empty_inventory()

    def test_unrelated_files_only_is_gap(self):
        for rel in ("notes.txt", os.path.join("reports", "readme.txt"),
                    os.path.join("decks", "x.cir"), os.path.join("decks", "other.json")):
            path = os.path.join(self.rec, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("unrelated")
        self._assert_empty_inventory()


if __name__ == "__main__":
    unittest.main()
