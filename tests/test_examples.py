"""The fictional examples under examples/ must reproduce the committed outputs."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")
ENV = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))

MACHINERY_EXIT = {
    "01_clean_lifting_table": 0,
    "02_mewp_restricted": 1,
    "03_handheld_tool_amendments": 1,
    "04_mixed_unlisted_superseded": 1,
}
CBAM_EXIT = {
    "01_eu_steel_310t_unauthorised": 2,
    "02_eu_alu_31t_below_50": 0,
    "03_uk_alu_trigger_52k": 0,
    "04_both_cement_4000t": 1,
}
EUDR_EXIT = {
    "01_sideboard_foshan_hold": 1,
    "02_amap_factory_pin_fail": 2,
    "03_gps_polygon_guangxi_pass": 0,
}


def run(module, *args):
    return subprocess.run([sys.executable, "-m", module, *args], capture_output=True,
                          text=True, timeout=60, cwd=ROOT, env=ENV)


class ExampleOutputTests(unittest.TestCase):
    def test_machinery_examples(self):
        for name, code in MACHINERY_EXIT.items():
            with self.subTest(name=name):
                p = run("eu_compliance_gates.machinery_2813", "--file",
                        os.path.join("examples", "machinery-2813", name + ".txt"))
                self.assertEqual(p.returncode, code, p.stderr)
                with open(os.path.join(EXAMPLES, "expected", "machinery-2813", name + ".txt"),
                          encoding="utf-8") as fh:
                    self.assertEqual(p.stdout, fh.read())

    def test_cbam_examples(self):
        for name, code in CBAM_EXIT.items():
            with self.subTest(name=name):
                p = run("eu_compliance_gates.cbam",
                        os.path.join("examples", "cbam", name + ".json"))
                self.assertEqual(p.returncode, code, p.stderr)
                with open(os.path.join(EXAMPLES, "expected", "cbam", name + ".txt"),
                          encoding="utf-8") as fh:
                    self.assertEqual(p.stdout, fh.read())

    def test_eudr_examples(self):
        for name, code in EUDR_EXIT.items():
            with self.subTest(name=name):
                p = run("eu_compliance_gates.eudr_gate",
                        os.path.join("examples", "eudr", name + ".json"))
                self.assertEqual(p.returncode, code, p.stderr)
                with open(os.path.join(EXAMPLES, "expected", "eudr", name + ".txt"),
                          encoding="utf-8") as fh:
                    self.assertEqual(p.stdout, fh.read())


if __name__ == "__main__":
    unittest.main()
