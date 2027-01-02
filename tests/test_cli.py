"""Tests for the `python -m eu_compliance_gates` dispatcher and package metadata."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import eu_compliance_gates  # noqa: E402

ENV = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))


def run(*args):
    return subprocess.run([sys.executable, "-m", "eu_compliance_gates", *args],
                          capture_output=True, text=True, timeout=60, cwd=ROOT, env=ENV)


class DispatchTests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(eu_compliance_gates.__version__, "0.1.0")
        p = run("--version")
        self.assertEqual(p.returncode, 0)
        self.assertIn("eu-compliance-gates 0.1.0", p.stdout)

    def test_no_args_prints_usage(self):
        p = run()
        self.assertEqual(p.returncode, 0)
        self.assertIn("machinery-2813", p.stdout)
        self.assertIn("cbam", p.stdout)
        self.assertIn("eudr", p.stdout)

    def test_unknown_gate_is_exit_2(self):
        p = run("csrd")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown gate", p.stderr)

    def test_machinery_gate_pass(self):
        p = run("machinery-2813", "EN 1570-1:2024")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("GATE: PASS", p.stdout)

    def test_machinery_gate_hold(self):
        p = run("machinery-2813", "EN 280-1:2022")
        self.assertEqual(p.returncode, 1)
        self.assertIn("RESTRICTED", p.stdout)

    def test_cbam_gate_out_of_scope(self):
        p = run("cbam", os.path.join("examples", "cbam", "02_eu_alu_31t_below_50.json"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("OUT OF SCOPE", p.stdout)

    def test_cbam_gate_red(self):
        p = run("cbam", os.path.join("examples", "cbam", "01_eu_steel_310t_unauthorised.json"))
        self.assertEqual(p.returncode, 2)
        self.assertIn("RED", p.stdout)

    def test_eudr_gate_hold(self):
        p = run("eudr", os.path.join("examples", "eudr", "01_sideboard_foshan_hold.json"))
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("VERDICT  HOLD", p.stdout)

    def test_eudr_gate_fail(self):
        p = run("eudr", os.path.join("examples", "eudr", "02_amap_factory_pin_fail.json"))
        self.assertEqual(p.returncode, 2)
        self.assertIn("VERDICT  FAIL", p.stdout)
        self.assertIn("GCJ-02", p.stdout)

    def test_eudr_gate_pass(self):
        p = run("eudr", os.path.join("examples", "eudr", "03_gps_polygon_guangxi_pass.json"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("VERDICT  PASS", p.stdout)

    def test_eudr_alias(self):
        for alias in ("eudr-gate", "eudr_gate"):
            p = run(alias, os.path.join("examples", "eudr", "03_gps_polygon_guangxi_pass.json"))
            self.assertEqual(p.returncode, 0, alias + p.stderr)

    def test_gate_help_is_forwarded(self):
        for gate in ("machinery-2813", "cbam", "eudr"):
            p = run(gate, "--help")
            self.assertEqual(p.returncode, 0, gate)
            self.assertIn("usage", p.stdout.lower(), gate)

    def test_gate_input_error_code(self):
        for gate in ("cbam", "eudr"):
            p = run(gate, "no-such-file.json")
            self.assertEqual(p.returncode, 3, gate)
            self.assertIn("input error", p.stderr, gate)


if __name__ == "__main__":
    unittest.main()
