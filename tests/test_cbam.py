#!/usr/bin/env python3
"""Boundary tests for eu_compliance_gates.cbam - standard library unittest only.

Run:  python3 -m unittest discover -s tests -v
      python3 -m pytest tests -q
"""
import json
import os
import sys
import unittest
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from eu_compliance_gates import cbam as g  # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples", "cbam")


def rec(destination="eu", imports=(), **kw):
    base = {"importer": "test", "destination": destination, "imports": list(imports),
            "authorised_cbam_declarant": "yes",
            "supplier_data": {"direct": "yes", "indirect": "yes", "precursor": "yes",
                              "precursor_mass": "yes", "verified": "yes", "operator": "yes"}}
    base.update(kw)
    return base


def imp(d, cn, market="eu", mass=None, value=None):
    r = {"date": d, "market": market, "cn": cn}
    if mass is not None:
        r["net_mass_t"] = mass
    if value is not None:
        r["customs_value_gbp"] = value
    return r


class TestClassify(unittest.TestCase):
    def test_steel(self):
        c = g.classify("7318 15 90")
        self.assertEqual((c["sector"], c["in_eu"], c["in_uk"]), ("iron_steel", True, True))

    def test_aluminium(self):
        c = g.classify("7604 29 90")
        self.assertEqual((c["sector"], c["in_eu"], c["in_uk"]), ("aluminium", True, True))

    def test_cement_and_hydrogen(self):
        self.assertEqual(g.classify("2523 10 00")["sector"], "cement")
        self.assertEqual(g.classify("2804 10 00")["sector"], "hydrogen")

    def test_electricity_eu_only(self):
        c = g.classify("2716 00 00")
        self.assertEqual((c["sector"], c["in_eu"], c["in_uk"]), ("electricity", True, False))

    def test_exclusions(self):
        for cn in ("7204 49 90", "7202 30 00", "7202 21 00", "3105 60 00"):
            c = g.classify(cn)
            self.assertTrue(c["excluded"], cn)
            self.assertIsNone(c["sector"], cn)
            self.assertFalse(c["in_eu"], cn)

    def test_not_cbam(self):
        for cn in ("8471 30 00", "7602 00 00", "7312 10 00", "3901 10 00"):
            c = g.classify(cn)
            self.assertIsNone(c["sector"], cn)
            self.assertFalse(c["excluded"], cn)

    def test_fertiliser_3105_and_kaolin(self):
        self.assertEqual(g.classify("3105 30 00")["sector"], "fertilisers")
        self.assertEqual(g.classify("2507 00 80")["sector"], "cement")


class TestEuThreshold(unittest.TestCase):
    def test_boundary_50_00_is_exempt(self):
        r = g.run(rec(imports=[imp("2026-03-01", "7318 15 90", mass=50.0)]))
        self.assertFalse(r["eu"]["in_scope"])
        self.assertEqual(r["eu"]["reason"], "below_50")
        self.assertEqual(r["verdict"], "out")

    def test_boundary_50_01_is_in_scope(self):
        r = g.run(rec(imports=[imp("2026-03-01", "7318 15 90", mass=50.01)]))
        self.assertTrue(r["eu"]["in_scope"])
        self.assertEqual(r["eu"]["reason"], "over_50")

    def test_all_cn_codes_aggregate(self):
        r = g.run(rec(imports=[imp("2026-03-01", "7318 15 90", mass=30.0),
                               imp("2026-08-01", "7604 29 90", mass=20.01)]))
        self.assertEqual(r["eu"]["net_mass_t"], 50.01)
        self.assertTrue(r["eu"]["in_scope"])

    def test_non_cbam_goods_not_counted(self):
        r = g.run(rec(imports=[imp("2026-03-01", "8471 30 00", mass=100.0),
                               imp("2026-08-01", "7604 29 90", mass=10.0)]))
        self.assertEqual(r["eu"]["net_mass_t"], 10.0)
        self.assertFalse(r["eu"]["in_scope"])

    def test_electricity_no_de_minimis(self):
        r = g.run(rec(imports=[imp("2026-03-01", "2716 00 00", mass=10.0)]))
        self.assertTrue(r["eu"]["in_scope"])
        self.assertEqual(r["eu"]["reason"], "no_de_minimis")

    def test_hydrogen_no_de_minimis(self):
        r = g.run(rec(imports=[imp("2026-03-01", "2804 10 00", mass=1.0)]))
        self.assertTrue(r["eu"]["in_scope"])
        self.assertEqual(r["eu"]["reason"], "no_de_minimis")

    def test_other_year_not_counted(self):
        r = g.run(rec(imports=[imp("2025-12-20", "7318 15 90", mass=60.0),
                               imp("2026-01-05", "7318 15 90", mass=10.0)], eu_year=2026))
        self.assertFalse(r["eu"]["in_scope"])
        self.assertEqual(r["eu"]["net_mass_t"], 10.0)


class TestUkThreshold(unittest.TestCase):
    def test_boundary_50000_triggers(self):
        r = g.run(rec(destination="uk", as_of="2027-02-01",
                      imports=[imp("2027-01-12", "7604 29 90", market="uk", value=50000)]))
        self.assertTrue(r["uk"]["in_scope"])
        self.assertEqual(r["uk"]["trigger_date"], "2027-02-01")
        self.assertEqual(r["uk"]["basis"], "backward")

    def test_boundary_49999_99_no_trigger(self):
        r = g.run(rec(destination="uk", as_of="2027-02-01",
                      imports=[imp("2027-01-12", "7604 29 90", market="uk", value=49999.99)]))
        self.assertFalse(r["uk"]["in_scope"])
        self.assertEqual(r["verdict"], "out")

    def test_values_aggregate_and_roll_off(self):
        # 2027-01: 30k, 2028-01: 30k -> window at 2028-02-01 is [2027-02-01, 2028-02-01) = 30k
        r = g.run(rec(destination="uk", as_of="2028-02-01",
                      imports=[imp("2027-01-10", "7604 29 90", market="uk", value=30000),
                               imp("2028-01-10", "7604 29 90", market="uk", value=30000)]))
        self.assertFalse(r["uk"]["in_scope"])

    def test_trigger_is_the_first_month_start_after_crossing(self):
        r = g.run(rec(destination="uk", as_of="2027-12-01",
                      imports=[imp("2027-03-15", "7604 29 90", market="uk", value=30000),
                               imp("2027-07-04", "7604 29 90", market="uk", value=25000)]))
        self.assertEqual(r["uk"]["trigger_date"], "2027-08-01")
        self.assertEqual(r["uk"]["register_by"], "2028-01-31")   # SI 2026/830

    def test_forward_test_wins_when_earlier(self):
        r = g.run(rec(destination="uk", as_of="2027-03-01", expect_next_30d_gbp=60000,
                      imports=[imp("2027-01-20", "7604 29 90", market="uk", value=40000),
                               imp("2027-03-10", "7604 29 90", market="uk", value=40000)]))
        self.assertEqual(r["uk"]["trigger_date"], "2027-03-01")
        self.assertEqual(r["uk"]["basis"], "forward")

    def test_eu_mass_does_not_count_for_uk(self):
        r = g.run(rec(destination="uk", as_of="2027-02-01",
                      imports=[imp("2027-01-12", "7604 29 90", market="eu", mass=500.0)]))
        self.assertFalse(r["uk"]["in_scope"])

    def test_electricity_is_not_a_uk_good(self):
        r = g.run(rec(destination="uk", as_of="2027-02-01",
                      imports=[imp("2027-01-12", "2716 00 00", market="uk", value=90000)]))
        self.assertEqual(r["verdict"], "out")
        self.assertEqual(r["verdict_label"], "OUT OF SCOPE - NOT A UK CBAM GOOD")


class TestGate(unittest.TestCase):
    def test_red_when_not_authorised_and_in_scope(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7318 15 90", mass=310.0)],
                      authorised_cbam_declarant="no"))
        self.assertEqual(r["verdict"], "red")
        self.assertEqual(r["counts"]["red"], 1)
        self.assertEqual(r["findings"][0]["id"], "authorised")

    def test_not_authorised_below_threshold_is_not_red(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7318 15 90", mass=31.0)],
                      authorised_cbam_declarant="no"))
        self.assertEqual(r["verdict"], "out")
        self.assertEqual(r["counts"]["red"], 0)

    def test_contradiction_verified_without_direct(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7318 15 90", mass=310.0)],
                      supplier_data={"direct": "no", "verified": "yes",
                                     "precursor": "yes", "precursor_mass": "yes", "operator": "yes"}))
        self.assertEqual(r["verdict"], "red")
        direct = [f for f in r["findings"] if f["id"] == "direct"][0]
        self.assertEqual(direct["sev"], "red")

    def test_steel_indirect_is_note_never_amber(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7318 15 90", mass=310.0)],
                      supplier_data={"direct": "yes", "indirect": "no", "precursor": "yes",
                                     "precursor_mass": "yes", "verified": "yes", "operator": "yes"}))
        self.assertEqual(r["verdict"], "green")
        ind = [f for f in r["findings"] if f["id"] == "indirect"][0]
        self.assertEqual(ind["sev"], "note")

    def test_cement_indirect_is_amber_when_missing(self):
        r = g.run(rec(imports=[imp("2026-02-14", "2523 10 00", mass=4000.0)],
                      supplier_data={"direct": "yes", "indirect": "no", "precursor": "yes",
                                     "precursor_mass": "yes", "verified": "yes", "operator": "yes"}))
        self.assertEqual(r["verdict"], "amber")
        self.assertEqual(r["gaps"], ["indirect"])

    def test_uk_only_never_asks_for_indirect(self):
        r = g.run(rec(destination="uk", as_of="2027-02-01",
                      imports=[imp("2027-01-12", "2523 10 00", market="uk", value=80000)],
                      supplier_data={"direct": "yes", "indirect": "no", "precursor": "yes",
                                     "precursor_mass": "yes", "verified": "yes", "operator": "yes"}))
        self.assertEqual(r["verdict"], "green")
        ind = [f for f in r["findings"] if f["id"] == "indirect"][0]
        self.assertEqual(ind["sev"], "note")

    def test_missing_precursor_makes_mass_amber(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7318 15 90", mass=310.0)],
                      supplier_data={"direct": "yes", "precursor": "no",
                                     "precursor_mass": "yes", "verified": "yes", "operator": "yes"}))
        pm = [f for f in r["findings"] if f["id"] == "precursor_mass"][0]
        self.assertEqual(pm["sev"], "amber")
        self.assertIn("precursor_mass", r["gaps"])

    def test_scrap_record_is_out_of_scope(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7204 49 90", mass=900.0)]))
        self.assertEqual(r["verdict"], "out")
        self.assertEqual(r["verdict_label"], "OUT OF SCOPE - EXCEPTED GOOD")
        self.assertIn("excepted", r["findings"][0]["title"])

    def test_never_scored_above_the_line(self):
        r = g.run(rec(imports=[imp("2026-02-14", "7604 29 90", mass=31.0)]))
        self.assertEqual(r["counts"], {"red": 0, "amber": 0, "pass": 1, "note": 9})

    def test_not_a_cbam_good_label(self):
        r = g.run(rec(imports=[imp("2026-02-14", "8471 30 00", mass=120.0)]))
        self.assertEqual(r["verdict"], "out")
        self.assertEqual(r["verdict_label"], "OUT OF SCOPE - NOT A CBAM GOOD")
        self.assertIn("not a CBAM good", r["findings"][0]["title"])


class TestSamples(unittest.TestCase):
    def test_sample_verdicts_and_exit_codes(self):
        import contextlib
        import io
        expect = {
            "01_eu_steel_310t_unauthorised.json": ("red", 2),
            "02_eu_alu_31t_below_50.json": ("out", 0),
            "03_uk_alu_trigger_52k.json": ("green", 0),
            "04_both_cement_4000t.json": ("amber", 1),
        }
        for name, (verdict, code) in expect.items():
            with contextlib.redirect_stdout(io.StringIO()):
                rc = g.main([os.path.join(EXAMPLES, name)])
            self.assertEqual(rc, code, name)
            with open(os.path.join(EXAMPLES, name), encoding="utf-8") as fh:
                r = g.run(json.load(fh))
            self.assertEqual(r["verdict"], verdict, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
