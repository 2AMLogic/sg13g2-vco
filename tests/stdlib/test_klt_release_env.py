"""Offline tests for layout/scripts/klt_release_env.sh (issue #570): the one
home of the klt wheel the committed layout records reproduce under."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _loader import ROOT

HELPER = "layout/scripts/klt_release_env.sh"
BASH = shutil.which("bash") or "/bin/bash"
RECORDS = ("layout/erc/vco-erc.json", "layout/drc/vco-drc.json")
# What the dispatch workers' host `klt --version` prints: a post-tag build.
OTHER = "0.10.1.dev716+g9ebe9d659923"


class KltReleaseEnvTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        # Keep host tools off PATH. The install retry test adds its own uv.
        self.path = self.tmp / "path"
        self.path.mkdir()
        for tool in ("dirname", "head"):
            os.symlink(shutil.which(tool), self.path / tool)
        self.helper = Path(ROOT) / HELPER

    def pin(self):
        script = f"source {shlex.quote(str(self.helper))}; printf '%s' \"$KLT_RECORD_PIN\""
        proc = subprocess.run([BASH, "-c", script], capture_output=True, text=True,
                              env={"PATH": str(self.path)})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def fake_env(self, reported, exit_code=0):
        """A venv whose klt executable only answers `--version`."""
        env = self.tmp / "env"
        (env / "bin").mkdir(parents=True)
        klt = env / "bin" / "klt"
        klt.write_text(f"#!/bin/sh\nprintf '%s\\n' {shlex.quote(reported)}\nexit {exit_code}\n")
        klt.chmod(0o755)
        return env

    def release(self, var, *args, helper=None, release_env=None):
        """Source the helper the way the layout drivers do, call klt_release
        and print <var>; a refusal exits the shell with its status."""
        helper = self.helper if helper is None else helper
        call = " ".join([var, *(shlex.quote(str(a)) for a in args)])
        script = (f"set -euo pipefail\nsource {shlex.quote(str(helper))}\n"
                  f"klt_release {call}\nprintf '%s\\n' \"${{{var}}}\"\n")
        env = {"PATH": str(self.path)}
        if release_env is not None:
            env["KLT_RELEASE_ENV"] = str(release_env)
        return subprocess.run([BASH, "-c", script], capture_output=True, text=True, env=env)

    def refused(self, proc):
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_record_pin_is_the_wheel_the_committed_records_reproduce_under(self):
        pin = self.pin()
        for rel in RECORDS:
            with self.subTest(record=rel):
                provenance = json.loads((Path(ROOT) / rel).read_bytes())["provenance"]
                self.assertEqual(provenance["klt_version"], pin)

    def test_sets_var_to_the_envs_klt(self):
        pin = self.pin()
        env = self.fake_env(f"klt {pin}")
        for var in ("KLT", "klt", "var", "want", "match", "env", "got", "ok"):
            with self.subTest(var=var):
                proc = self.release(var, pin, env)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr),
                                 (0, f"{env}/bin/klt\n", ""))

    def test_retries_failed_wheel_install_without_recreating_venv(self):
        pin = self.pin()
        env = self.tmp / "caller venv"
        # Create a real venv, then simulate an unavailable wheel on the first
        # install. Like uv, the stub refuses to recreate an existing venv.
        uv = self.path / "uv"
        uv.write_text(f"""#!/bin/sh
set -eu
case "$1" in
  venv)
    [ ! -e "$3" ] || exit 2
    exec {shlex.quote(sys.executable)} -I -m venv --without-pip "$3" ;;
  pip)
    [ -x "$0.klt" ] || exit 42
    exec {shlex.quote(shutil.which("cp"))} "$0.klt" "$VIRTUAL_ENV/bin/klt" ;;
  *) exit 1 ;;
esac
""")
        uv.chmod(0o755)
        first = self.release("KLT", pin, release_env=env)
        self.assertEqual(first.returncode, 42, first.stderr)

        caller_file = env / "caller-data"
        caller_file.write_text("keep me")
        shutil.copy(self.fake_env(f"klt {pin}") / "bin/klt", self.path / "uv.klt")
        retry = self.release("KLT", pin, release_env=env)
        self.assertEqual((retry.returncode, retry.stdout, retry.stderr),
                         (0, f"{env}/bin/klt\n", ""))
        self.assertEqual(caller_file.read_text(), "keep me")

    def test_exact_gate_refuses_another_version(self):
        env = self.fake_env(f"klt {OTHER}")
        proc = self.release("KLT", self.pin(), env)
        self.refused(proc)
        self.assertEqual(
            proc.stderr,
            f"error: {env} does not hold the tagged klayout-tools {self.pin()} "
            f"(its `klt --version` reports 'klt {OTHER}')\n")

    def test_exact_gate_refuses_a_prerelease_of_the_pin(self):
        env = self.fake_env(f"klt {self.pin()}.dev709+ge03fad279dba")
        self.refused(self.release("KLT", self.pin(), env))

    def test_prefix_gate_accepts_a_prerelease_of_the_version(self):
        env = self.fake_env(f"klt {self.pin()}.dev709+ge03fad279dba")
        proc = self.release("KLT_LAT", self.pin(), env, "prefix")
        self.assertEqual((proc.returncode, proc.stdout), (0, f"{env}/bin/klt\n"))

    def test_prefix_gate_refuses_another_version(self):
        env = self.fake_env("klt 0.8.1.dev709+ge03fad279dba")
        self.refused(self.release("KLT_LAT", self.pin(), env, "prefix"))

    def test_release_env_names_the_environment(self):
        env = self.fake_env(f"klt {self.pin()}")
        proc = self.release("KLT", self.pin(), release_env=env)
        self.assertEqual((proc.returncode, proc.stdout), (0, f"{env}/bin/klt\n"))

    def test_default_environment_is_the_helpers_layout_build(self):
        # A copy of the helper inside the temp tree: its layout/build/ default
        # resolves there whatever the real checkout holds.
        helper = self.tmp / "tree/layout/scripts/klt_release_env.sh"
        helper.parent.mkdir(parents=True)
        shutil.copyfile(self.helper, helper)
        proc = self.release("KLT", self.pin(), helper=helper)
        self.refused(proc)
        self.assertEqual(proc.stderr, self.no_uv(self.tmp / "tree/layout/build" / f"klt-{self.pin()}"))

    def test_missing_environment_without_uv_exits_1(self):
        env = self.tmp / "missing"
        proc = self.release("KLT", self.pin(), env)
        self.refused(proc)
        self.assertEqual(proc.stderr, self.no_uv(env))

    def no_uv(self, env):
        return (f"error: uv not on PATH, needed to provision klayout-tools=={self.pin()} "
                f"into {env}\n")

    def test_crashing_klt_is_refused_at_the_gate(self):
        # A klt that fails instead of printing a version is the gate's named
        # refusal, not `set -e`/pipefail ending the driver without a word.
        env = self.fake_env("ImportError: boom", exit_code=1)
        proc = self.release("KLT", self.pin(), env)
        self.refused(proc)
        self.assertIn(f"error: {env} does not hold the tagged klayout-tools {self.pin()} "
                      "(its `klt --version` reports 'ImportError: boom')", proc.stderr)

    def test_drivers_have_no_hand_written_provisioning_left(self):
        for name in ("drc.sh", "erc.sh", "lvs.sh"):
            with self.subTest(driver=name):
                text = (Path(ROOT) / "layout" / name).read_text()
                self.assertIn('source "${HERE}/scripts/klt_release_env.sh"', text)
                self.assertNotIn("uv venv", text)
                self.assertNotIn("uv pip install", text)
