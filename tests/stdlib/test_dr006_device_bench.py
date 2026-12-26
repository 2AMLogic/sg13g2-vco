"""Known-answer tests for the DR-006 device bench (issue #637): the decks and requests
sim/varactor-characterization/klt-sim/dr006-device-bench/gen_requests.py writes, and
reduce_bench.py's arithmetic on synthetic reports. No simulator, PDK, klt or network.
"""
import csv
import json
import math
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from pathlib import Path

from _loader import ROOT, load_module, run_script

BENCH = "sim/varactor-characterization/klt-sim/dr006-device-bench"
GEN = BENCH + "/gen_requests.py"
REDUCE = BENCH + "/reduce_bench.py"
STAGE3_OVERLAY = "sim/oscillator-core/klt-sim/supply-stage3/svar_overlay.spice"
REF_NETWORK = "sim/testbench-common/ref-network.inc"
RAIL = 3.3


class GenRequestsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_module("dr006_gen_requests", GEN)
        cls.overlay = load_module("svaricap_overlay", "sim/tools/svaricap_overlay.py")
        cls.check = load_module("stage3_check_decks", "sim/oscillator-core/klt-sim/supply-stage3/check_decks.py")

    def read(self, name):
        with open(os.path.join(ROOT, BENCH, name)) as f:
            return f.read()

    def request(self, name):
        return json.loads(self.read("request-%s.json" % name))

    def test_committed_files_are_what_the_generator_writes(self):
        proc = run_script(GEN, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PASS 6 files", proc.stdout)

    def test_generator_refuses_a_drifted_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in self.gen.outputs():
                shutil.copy(os.path.join(ROOT, BENCH, name), tmp)
            with open(os.path.join(tmp, "body-tied.spice"), "a") as f:
                f.write("* a hand edit\n")
            proc = run_script(GEN, "--out", tmp, "--check")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAIL body-tied.spice", proc.stdout)

    def test_overlay_is_stage3_file_on_the_sanctioned_card(self):
        self.assertEqual(self.read("svar_overlay.spice"), Path(ROOT, STAGE3_OVERLAY).read_text())
        cards = [l for l in self.read("svar_overlay.spice").split("\n") if l.startswith(".model dsubw")]
        self.assertEqual(cards, [self.overlay.overlaid_card()])
        self.assertIn("vj = 0.3357", cards[0])
        self.assertNotIn("tnom", cards[0])

    def test_both_decks_pass_the_stage3_overlay_check(self):
        for connection in self.gen.CONNECTIONS:
            ok, reasons, summary = self.check.check(os.path.join(ROOT, BENCH, "body-%s.spice" % connection),
                                                    self.overlay.overlaid_card())
            self.assertTrue(ok, reasons)
            self.assertEqual(summary, "6 on svar_loc")
            self.assertNotIn("sg13_hv_svaricap", self.read("body-%s.spice" % connection))

    def test_cells_are_the_dr006_screen_tables(self):
        screen = load_module("dr006_screen_tables", "sim/tank-screen/dr006_screen.py")
        want = {"small": screen.GEOM["mos_small"]}
        want.update((k.lower(), v) for k, v in screen.PROBES.items())
        names = [c[0] for c in self.gen.CELLS]
        self.assertEqual(names[0], "small")
        self.assertEqual(sorted(names[1:]), sorted(k for k in want if k != "small"))
        for key, w, l, nx, ny in self.gen.CELLS:
            g = want[key]
            self.assertEqual((w, l, nx, ny), (g["w"], g["l"], g["Nx"], g["Ny"]), key)

    def test_requests(self):
        grid = self.gen.ac_grid()
        swept = {c: [] for c in self.gen.CONNECTIONS}
        for name, connection, biases in self.gen.REQUESTS:
            req = self.request(name)
            swept[connection] += biases
            self.assertEqual(req["netlist"], "body-%s.spice" % connection)
            self.assertEqual(req["corners"]["supply_v"], {"vct": biases})
            self.assertEqual(req["corners"]["temperature_c"], [27])
            self.assertEqual([p["name"] for p in req["corners"]["process"]], ["mos_tt"])
            self.assertEqual(req["analysis"], {"kind": "ac", "args": self.gen.AC_ARGS})
            self.assertNotIn("engine_version", req)
            self.assertNotIn("nodeset", req["options"])   # an exact operating point as a hint did not help
            self.assertEqual(req["options"]["osdi_preload"], ["$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice/osdi/mosvar.osdi"])
            names = [m["name"] for m in req["measurements"]]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(len(names), 2 * len(self.gen.FREQS_HZ) * (len(self.gen.CELLS) + 1))
            for m in req["measurements"]:
                at = float(m["spice"].split("AT=")[1])
                self.assertTrue(m["spice"].startswith(".meas ac %s FIND v" % m["name"]))
                self.assertIn(at, grid, m["spice"])
                self.assertEqual(m["unit"], "ohm")
        self.assertEqual(swept["tied"], self.gen.BIASES)
        self.assertEqual(sorted(swept["substrate"]), self.gen.BIASES)
        self.assertEqual(len(swept["substrate"]), len(set(swept["substrate"])))   # the two requests do not overlap
        # the bias set is the committed nine points made symmetric about 1.65 V, so J pairs at every bias
        committed = [0.0, 0.3, 0.6, 0.9, 1.2, 1.8, 2.4, 3.0, 3.3]
        self.assertTrue(set(committed) <= set(self.gen.BIASES))
        self.assertEqual(sorted(round(RAIL - v, 6) for v in self.gen.BIASES), self.gen.BIASES)
        self.assertIn(1.65, self.gen.BIASES)     # the band centre: the one bias at which a unit per connection pairs

    def test_every_job_fits_the_fleet_ceiling(self):
        # klt bounds a job by timeout_s x units + 120 s and the fleet kills a job at 3600 s; the substrate
        # corner timeout is more than twice the longest observed solve (211 s) and the tied one 120 s
        for name, connection, biases in self.gen.REQUESTS:
            bound = self.gen.job_bound_s(name, connection, biases)
            self.assertLessEqual(bound, self.gen.FLEET_JOB_CEILING_S, name)
            self.assertGreaterEqual(self.gen.TIMEOUT_S[connection], 2 * 211 if connection == "substrate" else 30)
        self.assertGreater(self.gen.TIMEOUT_S["substrate"] * len(self.gen.BIASES) + 120, self.gen.FLEET_JOB_CEILING_S)

    def test_bodies_wire_the_two_connections(self):
        cards = []
        on = False
        with open(os.path.join(ROOT, REF_NETWORK)) as f:
            for line in f:
                line = line.rstrip("\n")
                if line == "* @@ref-network:cards@@":
                    on = True
                    continue
                if on and line.startswith("* @@ref-network:"):
                    break
                if on and line.strip() and not line.startswith("*"):
                    cards.append(line)
        for connection in self.gen.CONNECTIONS:
            text = self.read("body-%s.spice" % connection)
            self.assertEqual(text.count(".include svar_overlay.spice"), 1)
            self.assertEqual(text.count("Vct vct 0 dc 0 ac 0"), 1)
            self.assertEqual(text.split("\n")[-5:-1], cards)
            self.assertEqual(text.count("\nIin_"), len(self.gen.CELLS))
            self.assertEqual(text.count("\nLh_"), len(self.gen.CELLS))
            self.assertEqual((text.count("Vwbias wbias 0 dc 3.3 ac 0") == 1), connection == "substrate")
            for key, w, l, nx, _ in self.gen.CELLS:
                inst = [x for x in text.split("\n") if x.startswith("Xdut_%s " % key)]
                self.assertEqual(len(inst), 1)
                pins = inst[0].split()[1:5]
                tail = inst[0].split()[5:]
                if connection == "substrate":   # gates on vct, well on the hot node, bn on the substrate
                    self.assertEqual(pins, ["vct", "h_" + key, "vct", "0"])
                else:                           # gates on the hot node, well and bn on the source
                    self.assertEqual(pins, ["h_" + key, "vct", "h_" + key, "vct"])
                self.assertEqual(tail, ["svar_loc", "w=%se-6" % ("%g" % (w * 1e6)), "l=%se-6" % ("%g" % (l * 1e6)), "Nx=%d" % nx])
                self.assertIn("\nIin_%s 0 h_%s dc 0 ac 1\n" % (key, key), text)


# Exercise the actual shell entry points without a simulator, fleet reservation or broker.
FAKE_KLT = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if args == ["--version"]:
    print("klt", os.environ["BENCH_PIN"])
elif "--dry-run" in args:
    sys.exit(17)
elif args[:3] == ["sim", "--backend", "local"]:
    print("fixture: osdi_preload file not found", file=sys.stderr)
    sys.exit(23)
elif "--batch-set" in args:
    run = Path(args[args.index("-o") + 1])
    members = []
    for request in map(Path, args[2:args.index("--max-in-flight")]):
        assert request.parent == run.parent / "inputs"
        name = request.stem.removeprefix("request-")
        member = run / ("member-" + name)
        member.mkdir()
        members.append(dict(request=str(request), dir=str(member), job_ids=[name]))
        if name != "tied":
            (member / "report.json").write_bytes(Path(os.environ["BENCH_REPORTS"], name + ".json").read_bytes())
    (run / "set-manifest.json").write_text(json.dumps(dict(requests=members[::-1])))
    print("{}")
elif "--attach" in args:
    job = args[args.index("--attach") + 1]
    request = Path(args[args.index("-o") - 1])
    out = Path(args[args.index("-o") + 1])
    assert out.name == "member-" + job and request.parent == out.parent.parent / "inputs"
    if job == "tied":
        print(Path(os.environ["BENCH_REPORTS"], job + ".json").read_text())
    else:
        print("{}")  # collection must still pick up the original successful report
elif args[:2] == ["artifact", "put"]:
    if "--manifest" in args:
        assert Path(args[-1]).is_file()
        Path(args[args.index("--manifest") + 1]).write_text('{"fixture": true}')
else:
    sys.exit(2)
"""


class ReduceBenchTests(unittest.TestCase):
    """A complete synthetic record whose admittances are designed, so every reduced quantity has a closed form."""

    @classmethod
    def setUpClass(cls):
        cls.gen = load_module("dr006_gen_requests_reduce", GEN)
        cls.reduce = load_module("dr006_reduce_bench", REDUCE)
        cls.reduce.log = lambda message: None
        # per cell: C_min, C_max of the core (oscillator 0 V and 3.3 V), its conductance, and a series R-J branch.
        # Chosen so that small and p1 clear 1.427 with their junction and p2-p5 do not.
        cls.cells = {key: ((10 + 2 * i) * 1e-15, (18 + 3 * i) * 1e-15, 1e-6 * (i + 1), 300.0 / (i + 1), (8 + i) * 1e-15)
                     for i, key in enumerate(c[0] for c in cls.gen.CELLS)}

    def core_y(self, key, vctrl, f):
        cmin, cmax, g, _, _ = self.cells[key]
        c = cmin + (cmax - cmin) * vctrl / RAIL
        return complex(g, 2 * math.pi * f * c)

    def junction_y(self, key, f):
        _, _, _, r, j = self.cells[key]
        return 1 / (r + 1 / (1j * 2 * math.pi * f * j))

    def y(self, connection, key, source, f):
        if key == self.reduce.REF:
            return 1 / self.reduce.z_reference(f, 2.0, 1e-9, 100e-15)
        vctrl = source if connection == "substrate" else RAIL - source
        y = self.core_y(key, vctrl, f)
        return y + self.junction_y(key, f) if connection == "substrate" else y

    def report(self, name, connection, sources, deck_sha, overlay_sha):
        corners = []
        for source in sources:
            measurements = []
            for key in [c[0] for c in self.gen.CELLS] + [self.reduce.REF]:
                for f in self.gen.FREQS_HZ:
                    z = 1 / self.y(connection, key, source, f)
                    for part, value in (("re", z.real), ("im", z.imag)):
                        measurements.append({"name": "z%s_%s_%s" % (part, key, self.gen.ftag(f)), "unit": "ohm",
                                             "value": value, "status": "pass"})
            corners.append({"corner_id": "mos_tt/%.3fV/27C" % source, "status": "pass",
                            "supply_v": {"vct": source}, "process": "mos_tt", "temperature_c": 27, "measurements": measurements})
        return {"status": "pass", "corner_count": len(corners), "passed": len(corners), "failed": 0, "errored": 0,
                "environment": {"backend": {"resolved": "batch"}, "engine_host": "worker",
                                "remote": {"job_id": name, "provider": "aws-batch-fleet"},
                                "netlist_sha256": deck_sha, "netlist_closure": [
                    {"path": f"body-{connection}.spice", "sha256": deck_sha}, {"path": "svar_overlay.spice", "sha256": overlay_sha}]},
                "corners": corners}

    def connection_of(self, name):
        return next(c for n, c, _ in self.gen.REQUESTS if n == name)

    def record(self, tmp, mutate=None, probe=None, label=""):
        """A synthetic record dir: the bench's decks, and the designed reports unless `mutate` changes them."""
        record = os.path.join(tmp, self.id().rsplit(".", 1)[1] + label)
        decks, reports_dir = os.path.join(record, "decks"), os.path.join(record, "reports")
        os.makedirs(decks)
        os.makedirs(reports_dir)
        shutil.copy(os.path.join(ROOT, BENCH, "svar_overlay.spice"), decks)
        overlay_sha = self.reduce.sha256(os.path.join(decks, "svar_overlay.spice"))
        reports = {}
        for name, connection, biases in self.gen.REQUESTS:
            shutil.copy(Path(ROOT, BENCH, f"request-{name}.json"), decks)
            deck_path = shutil.copy(Path(ROOT, BENCH, f"body-{connection}.spice"), decks)
            deck_sha = self.reduce.sha256(deck_path)
            reports[name] = self.report(name, connection, biases, deck_sha, overlay_sha)
        if mutate:
            mutate(reports)
        fleet = Path(record, "fleet")
        fleet.mkdir()
        (fleet / "set-manifest.json").write_text(json.dumps({"requests": [
            {"request": f"/submit/inputs/request-{name}.json", "dir": f"/submit/run/request-{name}",
             "job_id": name, "job_ids": [name]} for name in reports
        ]}))
        for name, rep in reports.items():
            if rep is not None:
                with open(os.path.join(reports_dir, name + ".json"), "w") as f:
                    json.dump(rep, f)
        if probe:
            probe_dir = os.path.join(tmp, "work", "probe")
            os.makedirs(probe_dir)
            for name in probe:
                connection = self.connection_of(name)
                deck_sha = self.reduce.sha256(Path(decks, f"body-{connection}.spice"))
                rep = self.report(name, connection, [1.65], deck_sha, overlay_sha)
                rep["environment"].update(engine_host="local", engine_version="47", backend={"resolved": "local"},
                                          osdi_preload=[{"sha256": "1" * 64}])
                del rep["environment"]["remote"]
                os.mkdir(os.path.join(probe_dir, name))
                with open(os.path.join(probe_dir, name, "report.json"), "w") as f:
                    json.dump(rep, f)
        return record

    def rows(self, record, name):
        with open(os.path.join(record, name)) as f:
            return list(csv.DictReader(f))

    def test_complete_record_reduces_to_the_designed_quantities(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp)
            self.assertEqual(self.reduce.main(record), 0)
            junction, endpoints = self.rows(record, "junction.csv"), self.rows(record, "endpoints.csv")
            self.assertEqual(len(junction), len(self.gen.CELLS) * len(self.gen.BIASES))
            for row in junction:
                key, vctrl = row["cell"], float(row["vctrl_v"])
                _, _, _, r, j = self.cells[key]
                w = 2 * math.pi * self.reduce.F_EVAL_HZ
                yj = 1 / (r + 1 / (1j * w * j))          # the series R-J branch the measurement sees
                self.assertAlmostEqual(float(row["j_f"]) / (yj.imag / w), 1.0, places=9)
                self.assertAlmostEqual(float(row["g_j_s"]), yj.real, delta=1e-18)
                self.assertAlmostEqual(float(row["q_j"]), yj.imag / yj.real, places=9)
                self.assertAlmostEqual(float(row["c_sub_f"]), (self.core_y(key, vctrl, self.reduce.F_EVAL_HZ)
                                                                + self.junction_y(key, self.reduce.F_EVAL_HZ)).imag / w, delta=1e-20)
                self.assertAlmostEqual(float(row["c_tied_f"]), self.core_y(key, RAIL - float(row["tied_source_v"]),
                                                                         self.reduce.F_EVAL_HZ).imag / w, delta=1e-20)
            for row in endpoints:
                key = row["cell"]
                cmin, cmax, _, r, j = self.cells[key]
                w = 2 * math.pi * self.reduce.F_EVAL_HZ
                j_eff = (1 / (r + 1 / (1j * w * j))).imag / w
                self.assertAlmostEqual(float(row["c_sub_3p3_f"]), cmax + j_eff, delta=1e-20)
                self.assertAlmostEqual(float(row["c_sub_0_f"]), cmin + j_eff, delta=1e-20)
                self.assertAlmostEqual(float(row["r_eff"]), (cmax + j_eff) / (cmin + j_eff), places=12)
                self.assertAlmostEqual(float(row["r_int"]), cmax / cmin, places=12)
                want = "meets" if (cmax + j_eff) / (cmin + j_eff) >= 1.427 else "misses"
                self.assertEqual(row["verdict"], want)
                self.assertEqual(row["missing_points"], "0")
                g = self.cells[key][2] + (1 / (r + 1 / (1j * w * j))).real
                self.assertAlmostEqual(float(row["q_sub_3p3"]), w * (cmax + j_eff) / g, places=9)
            self.assertEqual(self.rows(record, "missing.csv"), [])
            known = self.rows(record, "known-answer.csv")
            self.assertEqual(len(known), len(self.gen.BIASES) * 2 * len(self.gen.FREQS_HZ))
            self.assertTrue(all(float(k["g_err_pct_of_y"]) < 1e-6 and float(k["b_err_pct_of_y"]) < 1e-6 for k in known))
            integrity = self.rows(record, "report-integrity.csv")
            self.assertEqual([i["check"] for i in integrity], ["match"] * 2 * len(self.gen.REQUESTS))
            self.assertNotIn("local-probe", os.listdir(record))
            with open(os.path.join(record, "summary.md")) as f:
                text = f.read()
            self.assertIn("Missing or failed points: 0.", text)
            self.assertNotIn("Local pre-flight probe", text)

    def test_threshold_is_the_directed_ratio_at_1_427(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp)
            self.reduce.main(record)
            verdicts = {r["cell"]: r["verdict"] for r in self.rows(record, "endpoints.csv")}
            # the junction dilutes every core ratio: r_eff < r_int, so a cell with r_int above 1.427 can still miss
            self.assertEqual(verdicts["small"], "meets")
            self.assertEqual(verdicts["p1"], "meets")
            self.assertEqual({verdicts[k] for k in ("p2", "p3", "p4", "p5")}, {"misses"})
            for row in self.rows(record, "endpoints.csv"):
                self.assertLess(float(row["r_eff"]), float(row["r_int"]))

    def missing_unit(self, reports):
        reports["substrate-b"]["corners"] = [c for c in reports["substrate-b"]["corners"] if abs(c["supply_v"]["vct"] - 1.8) > 1e-9]
        bad = next(m for m in reports["substrate-a"]["corners"][0]["measurements"] if m["name"] == "zim_p3_5g")
        bad.update(status="failed", value=float("nan"))

    def test_a_missing_point_is_listed_and_its_cells_stay_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, self.missing_unit)
            self.assertEqual(self.reduce.main(record), 1)
            missing = self.rows(record, "missing.csv")
            unit = [m for m in missing if m["request"] == "substrate-b"]
            self.assertEqual(len(unit), 7 * 14)
            self.assertEqual({m["source_v"] for m in unit}, {"1.8"})
            self.assertEqual({m["connection"] for m in unit}, {"substrate"})
            self.assertEqual({m["cell"] for m in unit}, set(self.cells) | {"ref"})
            scalar, = [m for m in missing if m["request"] == "substrate-a"]
            self.assertEqual((scalar["cell"], scalar["source_v"], scalar["f_ghz"], scalar["reason"]),
                             ("p3", "0.0", "5.00", "measurement zim_p3_5g failed"))
            verdicts = {r["cell"]: (r["verdict"], r["missing_points"]) for r in self.rows(record, "endpoints.csv")}
            # J pairs every cell with the dropped unit, so every cell is open; p3 also has the failed scalar
            self.assertEqual(verdicts["small"], ("open", "14"))
            self.assertEqual(verdicts["p3"], ("open", "15"))
            self.assertTrue(all(v[0] == "open" for v in verdicts.values()))
            with open(os.path.join(record, "summary.md")) as f:
                self.assertIn("Missing or failed points: 99.", f.read())

    def test_no_report_leaves_every_cell_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, lambda reports: reports.__setitem__("substrate-a", None))
            self.assertEqual(self.reduce.main(record), 1)
            missing = self.rows(record, "missing.csv")
            self.assertEqual(len(missing), 7 * 7 * 14)
            self.assertEqual(missing[0]["reason"], "report missing: no reports/substrate-a.json")
            self.assertTrue(all(r["verdict"] == "open" and r["r_eff"] == "" for r in self.rows(record, "endpoints.csv")))
            checks = [i["check"] for i in self.rows(record, "report-integrity.csv")]
            self.assertEqual(checks, ["no report", "match", "match", "match", "match"])

    def test_wrong_reference_fails_the_known_answer(self):
        def perturb(reports):
            corner = reports["substrate-b"]["corners"][-1]
            m = next(m for m in corner["measurements"] if m["name"] == "zim_ref_5g")
            m["value"] *= 2
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, perturb)
            self.assertEqual(self.reduce.main(record), 1)
            bad = [k for k in self.rows(record, "known-answer.csv")
                   if max(float(k["g_err_pct_of_y"]), float(k["b_err_pct_of_y"])) > 0.1]
            self.assertEqual([(k["connection"], k["source_v"], k["f_ghz"]) for k in bad], [("substrate", "3.3", "5.00")])
            self.assertEqual(self.rows(record, "missing.csv")[0]["reason"], "known-answer reference outside tolerance")
            self.assertEqual({r["verdict"] for r in self.rows(record, "endpoints.csv")}, {"open"})
            admittance = self.rows(record, "admittance.csv")
            unverified = [r for r in admittance if r["status"] == "open"]
            self.assertEqual({r["cell"] for r in unverified}, set(self.cells) | {"ref"})
            self.assertEqual({(r["connection"], r["source_v"], float(r["f_hz"])) for r in unverified},
                             {("substrate", "3.3", 5e9)})
            self.assertTrue(all(r["z_im_ohm"] and r["c_f"] for r in unverified))
            junction = self.rows(record, "junction.csv")
            self.assertEqual({r["vctrl_v"] for r in junction if r["status"] == "open"}, {"3.3"})
            self.assertTrue(all(r["j_f"] for r in junction))

    def test_external_closure_requires_both_digests_and_top_level_netlist(self):
        def external(reports):
            for report in reports.values():
                # klt 0.9.2 sim_staging.netlist_closure for a snapshot outside the checkout.
                for entry in report["environment"]["netlist_closure"]:
                    entry.update(path=None, scope="external")
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, external)
            self.assertEqual(self.reduce.main(record), 0)
            self.assertEqual({r["check"] for r in self.rows(record, "report-integrity.csv")}, {"match"})
            path = Path(record, "reports", "tied.json")
            report = json.loads(path.read_text())
            env = report["environment"]
            original = env["netlist_closure"][1]["sha256"]
            env["netlist_closure"][1]["sha256"] = env["netlist_sha256"]
            path.write_text(json.dumps(report))
            self.assertEqual(self.reduce.main(record), 1)
            env["netlist_closure"][1]["sha256"] = original
            env["netlist_sha256"] = "0" * 64
            path.write_text(json.dumps(report))
            self.assertEqual(self.reduce.main(record), 1)
            self.assertEqual({r["verdict"] for r in self.rows(record, "endpoints.csv")}, {"open"})

    def test_fleet_reports_require_batch_backend_and_submitted_job(self):
        for backend, job, reason in (
            ("local", "substrate-a", "report backend is not batch"),
            ("batch", "substrate-b", "report job ID does not match submitted job"),
            ("batch", None, "report job ID does not match submitted job"),
        ):
            with self.subTest(backend=backend, job=job), tempfile.TemporaryDirectory() as tmp:
                def mutate(reports):
                    reports["substrate-a"]["environment"].update(backend={"resolved": backend}, remote={"job_id": job})
                record = self.record(tmp, mutate)
                self.assertEqual(self.reduce.main(record), 1)
                self.assertEqual({r["reason"] for r in self.rows(record, "missing.csv")}, {reason})
                self.assertEqual({r["verdict"] for r in self.rows(record, "endpoints.csv")}, {"open"})
                self.assertFalse(any(r["connection"] == "substrate" and float(r["source_v"]) <= 1.65
                                     for r in self.rows(record, "admittance.csv")))
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp)
            Path(record, "fleet", "set-manifest.json").unlink()
            self.assertEqual(self.reduce.main(record), 1)
            self.assertEqual({r["reason"] for r in self.rows(record, "missing.csv")},
                             {"no unique submitted job in fleet manifest"})
            self.assertEqual(self.rows(record, "admittance.csv"), [])

    def test_report_of_another_deck_is_a_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, lambda reports: reports["tied"]["environment"].__setitem__("netlist_sha256", "0" * 64))
            self.assertEqual(self.reduce.main(record), 1)
            self.assertEqual({r["verdict"] for r in self.rows(record, "endpoints.csv")}, {"open"})
            checks = [i["check"] for i in self.rows(record, "report-integrity.csv")]
            self.assertEqual(checks, ["match", "match", "match", "match", "MISMATCH", "match"])

    def test_no_reports_names_every_coordinate_and_keeps_csv_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, lambda reports: reports.update(dict.fromkeys(reports)))
            self.assertEqual(self.reduce.main(record), 1)
            missing = self.rows(record, "missing.csv")
            coords = {(m["cell"], m["connection"], float(m["source_v"]), float(m["f_ghz"])) for m in missing}
            self.assertEqual(len(coords), len(missing))
            self.assertEqual(coords, {(cell, c, v, f / 1e9) for cell in [*self.cells, "ref"]
                                      for c in self.gen.CONNECTIONS for v in self.gen.BIASES for f in self.gen.FREQS_HZ})
            for row in self.rows(record, "junction.csv"):
                self.assertNotIn(None, row)
                self.assertEqual(row["status"], "open")
            self.assertEqual({r["missing_points"] for r in self.rows(record, "endpoints.csv")}, {"364"})

    def test_invalid_evidence_blocks_classification(self):
        def missing_ref(report):
            measurements = report["corners"][0]["measurements"]
            measurements[:] = [m for m in measurements if m["name"] != "zim_ref_5g"]

        for mutate in (lambda r: r["corners"][0].update(temperature_c=125),
                       lambda r: r["corners"][0].update(process="mos_ff"),
                       lambda r: r["environment"]["netlist_closure"][1].update(sha256="0" * 64),
                       missing_ref):
            with self.subTest(mutate=mutate), tempfile.TemporaryDirectory() as tmp:
                record = self.record(tmp, lambda reports: mutate(reports["substrate-a"]))
                self.assertEqual(self.reduce.main(record), 1)
                self.assertEqual({r["verdict"] for r in self.rows(record, "endpoints.csv")}, {"open"})

    def test_undefined_quantities_preserve_other_measurements(self):
        def zero(reports):
            for m in reports["substrate-a"]["corners"][0]["measurements"]:
                if m["name"] in {"zre_small_5g", "zim_p1_5g", "zre_p2_5g", "zim_p2_5g"}:
                    m["value"] = 0
            for m in reports["tied"]["corners"][-1]["measurements"]:
                if m["name"] == "zim_p3_5g":
                    m["value"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, zero)
            self.assertEqual(self.reduce.main(record), 1)
            endpoints = {r["cell"]: r for r in self.rows(record, "endpoints.csv")}
            self.assertEqual(endpoints["small"]["q_sub_0"], "")
            self.assertGreater(float(endpoints["small"]["c_sub_0_f"]), 0)
            self.assertEqual(endpoints["p1"]["r_eff"], "")
            self.assertEqual(float(endpoints["p1"]["c_sub_0_f"]), 0)
            self.assertEqual(endpoints["p2"]["c_sub_0_f"], "")
            self.assertEqual(endpoints["p3"]["r_int"], "")
            self.assertEqual({k for k, r in endpoints.items() if r["verdict"] == "open"}, {"small", "p1", "p2", "p3"})
            self.assertEqual({r["cell"] for r in self.rows(record, "missing.csv")}, {"small", "p1", "p2", "p3"})

    def test_submit_attach_collect_with_manifest_and_frozen_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "checkout")
            bench = root / BENCH
            shutil.copytree(Path(ROOT, BENCH), bench)
            for rel in (".github", "sim/lib.sh", "sim/testbench-common", "sim/tank-screen", "sim/tools",
                        "sim/oscillator-core", "sim/store-evidence.sh"):
                (root / rel).symlink_to(Path(ROOT, rel))
            records = bench.parents[1] / "records"
            records.mkdir()
            ref = Path(self.reduce.TIED_RECORD)
            (records / ref.name).symlink_to(ref)
            fixture = Path(self.record(tmp, probe=["substrate-a", "tied"]))
            work = Path(tmp, "work")
            fake = Path(tmp, "klt")
            fake.write_text(FAKE_KLT)
            fake.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                       BENCH_PIN=Path(ROOT, ".github/klt-version").read_text().strip(),
                       BENCH_REPORTS=str(fixture / "reports"), KLT_ARTIFACT_BROKER="fixture")
            def run(step):
                return subprocess.run([str(bench / "run_bench.sh"), step, str(work)],
                                      cwd=root, env=env, capture_output=True, text=True)

            self.assertEqual(run("check").returncode, 17)
            result = run("submit")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(run("submit").returncode, 0)
            # The checkout can change between dispatch, attach and collect.
            (bench / "body-substrate.spice").write_text("* later checkout")
            (bench / "request-tied.json").write_text("{}")
            result = run("attach")
            self.assertEqual(result.returncode, 0, result.stderr)
            del env["KLT_ARTIFACT_BROKER"]
            result = run("collect")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("KLT_ARTIFACT_BROKER is unset", result.stderr)
            self.assertFalse(any(path.is_dir() for path in records.iterdir()))
            self.assertFalse((root / "manifests").exists())
            env["KLT_ARTIFACT_BROKER"] = "fixture"
            result = run("collect")
            self.assertEqual(result.returncode, 0, result.stderr)
            record, = [path for path in records.iterdir() if path.is_dir()]
            self.assertEqual(len(self.rows(record, "admittance.csv")), 26 * 7 * 14)
            self.assertEqual(self.rows(record, "endpoints.csv")[0]["verdict"], "meets")
            for filename in self.gen.outputs():
                self.assertEqual((record / "decks" / filename).read_bytes(), Path(ROOT, BENCH, filename).read_bytes())
            self.assertFalse(list((record / "local-probe").glob("*.json")))
            self.assertEqual(len(self.rows(record, "local-probe/junction.csv")), 6)
            self.assertTrue(list((root / "manifests/artifacts").glob("*.manifest.json")))
            with tarfile.open(work / ("collect-" + record.name) / "local-probe.out.tar.gz") as archive:
                self.assertIn("./tied/report.json", archive.getnames())

            # A failed optional probe (or old empty JSON from that failure) needs no artifact upload.
            (work / "probe").rename(work / "valid-probe")
            for filename in self.gen.outputs():
                shutil.copy(record / "decks" / filename, bench / filename)
            del env["KLT_ARTIFACT_BROKER"]
            env["PDK_ROOT"] = str(work / "missing-pdk")
            result = run("probe")
            self.assertEqual(result.returncode, 23, result.stderr)
            for name, stale in (("substrate-a", ""), ("tied", "{broken")):
                probe = work / "probe" / name
                self.assertIn("osdi_preload file not found", (probe / "stderr.log").read_text())
                self.assertFalse((probe / "report.json").exists())
                (probe / "report.json").write_text(stale)
            result = run("collect")
            self.assertEqual(result.returncode, 0, result.stderr)
            replay, = [p for p in records.iterdir() if p.is_dir() and p != record]
            self.assertFalse((replay / "local-probe").exists())
            for filename in ("admittance.csv", "junction.csv", "endpoints.csv"):
                self.assertEqual((record / filename).read_bytes(), (replay / filename).read_bytes())

    def test_deck_pair_must_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp)
            with open(os.path.join(record, "decks", "body-tied.spice"), "a") as f:
                f.write("Xdut_extra h vct h vct svar_loc w=3.74e-6 l=0.3e-6 Nx=1\n")
            with self.assertRaises(SystemExit):
                self.reduce.main(record)

    def test_local_probe_is_tabulated_apart_and_changes_no_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = self.record(tmp)
            self.assertEqual(self.reduce.main(plain), 0)
            probed = self.record(tmp, probe=["substrate-a", "tied"], label="-probe")
            self.assertEqual(self.reduce.main(probed, Path(tmp, "work", "probe")), 0)
            for name in ("endpoints.csv", "junction.csv", "admittance.csv", "missing.csv"):
                self.assertEqual(self.rows(plain, name), self.rows(probed, name), name)
            junction = self.rows(probed, os.path.join(self.reduce.PROBE, "junction.csv"))
            self.assertEqual(sorted(j["cell"] for j in junction), sorted(c[0] for c in self.gen.CELLS))
            for row in junction:
                _, _, _, r, j = self.cells[row["cell"]]
                w = 2 * math.pi * self.reduce.F_EVAL_HZ
                self.assertAlmostEqual(float(row["j_f"]) / ((1 / (r + 1 / (1j * w * j))).imag / w), 1.0, places=9)
            provenance = self.rows(probed, os.path.join(self.reduce.PROBE, "provenance.csv"))
            self.assertEqual([p["engine_host"] for p in provenance], ["local", "local"])
            with open(os.path.join(probed, "summary.md")) as f:
                self.assertIn("## Local pre-flight probe (this host's engine; not fleet evidence; nothing above uses it)", f.read())
            self.assertNotIn("Local pre-flight probe", Path(plain, "summary.md").read_text())

    def test_unreadable_probe_preserves_the_other_connection_and_fleet_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self.record(tmp, probe=["substrate-a", "tied"])
            probe = Path(tmp, "work", "probe")
            (probe / "substrate-a" / "report.json").write_text("{}")
            self.assertEqual(self.reduce.main(record, probe), 0)
            self.assertEqual(len(self.rows(record, "admittance.csv")), 2548)
            local = self.rows(record, "local-probe/admittance.csv")
            self.assertEqual(len(local), 7 * 14)
            self.assertEqual({point["connection"] for point in local}, {"tied"})
            self.assertEqual(self.rows(record, "local-probe/junction.csv"), [])


if __name__ == "__main__":
    unittest.main()
