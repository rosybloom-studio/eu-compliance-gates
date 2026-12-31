#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for eu_compliance_gates.machinery_2813 (standard library unittest only).

    python3 -m unittest discover -s tests -v
    python3 -m pytest tests -q
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from eu_compliance_gates import machinery_2813 as g  # noqa: E402

MODULE = "eu_compliance_gates.machinery_2813"
ENV = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))
ANNEX = g.Annex(g.parse_annex_data(g.ANNEX_DATA))


def pt_keys(res):
    return [p["point"] for p in res["points"]]


class AnnexDataTests(unittest.TestCase):
    def test_counts(self):
        st = ANNEX.stats()
        self.assertEqual(st["total"], 793)
        self.assertEqual(st["A"], 1)
        self.assertEqual(st["B"], 93)
        self.assertEqual(st["C"], 699)
        self.assertEqual(st["restricted"], 553)
        self.assertEqual(st["unrestricted"], 240)
        self.assertEqual(st["general_principles"], 120)
        self.assertEqual(st["withdrawn"], 59)
        self.assertEqual(st["restricted"] + st["unrestricted"], st["total"])

    def test_numbered_references_are_792(self):
        # Part One is the single A-type row (not numbered); Part Two 93 + Part Three 699
        self.assertEqual(ANNEX.stats()["B"] + ANNEX.stats()["C"], 792)

    def test_point_counts(self):
        counts = ANNEX.point_counts()
        self.assertEqual(sum(counts.values()), 2281)
        self.assertEqual(len(counts), 31)
        self.assertEqual(counts["1.1.9"], 388)
        self.assertEqual(counts["1.2.1"], 354)
        self.assertEqual(counts["1.2.6"], 236)
        self.assertEqual(counts["3.2.2"], 70)
        self.assertEqual(counts["3.6.3.1"], 58)
        self.assertEqual(counts["3.5.4"], 48)

    def test_every_point_has_title_and_ask(self):
        for key in ANNEX.point_counts():
            self.assertIn(key, g.EHSR_TITLES, key)
            self.assertTrue(g.EHSR_TITLES[key])
            self.assertIn(key, g.EHSR_ASK, key)
            self.assertTrue(g.EHSR_ASK[key])

    def test_no_unused_titles(self):
        counts = ANNEX.point_counts()
        for key in g.EHSR_TITLES:
            self.assertIn(key, counts, key)
        for key in g.EHSR_ASK:
            self.assertIn(key, counts, key)

    def test_restricted_flag_matches_points_or_general_principles(self):
        for e in ANNEX.entries:
            self.assertEqual(e.restricted, bool(e.points) or e.general_principles, e.label)

    def test_part_numbers_are_sequential(self):
        for part in ("B", "C"):
            nums = [e.number for e in ANNEX.entries if e.part == part]
            self.assertEqual(nums, list(range(1, len(nums) + 1)))

    def test_rows_with_only_general_principles(self):
        gp_only = [e.designation for e in ANNEX.entries if e.restricted and not e.points]
        self.assertEqual(gp_only, ["EN IEC 60204-11:2019", "EN ISO 28881:2022"])

    def test_known_rows(self):
        self.assertEqual(ANNEX.entries[0].designation, "EN ISO 12100:2010")
        self.assertEqual(ANNEX.entries[0].part, "A")
        c11 = [e for e in ANNEX.entries if e.part == "C" and e.number == 11][0]
        self.assertEqual(c11.designation, "EN 280-1:2022")
        self.assertEqual(c11.points, ("1.1.9", "1.2.1", "3.5.4"))
        b84 = [e for e in ANNEX.entries if e.part == "B" and e.number == 84][0]
        self.assertEqual(b84.designation, "EN 60204-1:2018")
        self.assertEqual(b84.points, ("1.1.9", "1.2.1", "1.2.6"))
        c666 = [e for e in ANNEX.entries if e.part == "C" and e.number == 666][0]
        self.assertEqual(c666.refs, ("EN 62841-2-11:2016", "EN 62841-2-11:2016/A1:2020",
                                     "EN 62841-2-11:2016/A11:2024"))
        self.assertEqual(c666.points, ("1.1.2", "1.1.9", "1.2.6"))
        self.assertIsNone(c666.withdrawn)

    def test_duplicate_base_designations_are_the_four_known_pairs(self):
        seen = {}
        for e in ANNEX.entries:
            seen.setdefault(e.designation, []).append(e)
        dups = {k: len(v) for k, v in seen.items() if len(v) > 1}
        self.assertEqual(dups, {
            "EN IEC 62061:2021": 2,
            "EN ISO 4254-7:2017": 2,
            "EN 62841-2-11:2016": 2,
            "EN 62841-3-12:2019": 2,
        })

    def test_withdrawal_dates(self):
        wd = {}
        for e in ANNEX.entries:
            if e.withdrawn:
                wd[e.withdrawn] = wd.get(e.withdrawn, 0) + 1
        self.assertEqual(wd, {"2028-03-07": 37, "2027-09-13": 11, "2028-07-20": 9, "2028-09-07": 2})

    def test_table_rejects_bad_line(self):
        with self.assertRaises(ValueError):
            g.parse_annex_data("Z|EN 1:2000|||")
        with self.assertRaises(ValueError):
            g.parse_annex_data("B|EN 1:2000|")


class CanonicalTests(unittest.TestCase):
    def test_upper_and_spaces(self):
        self.assertEqual(g.canonical("en 280-1:2022"), "EN280-1:2022")
        self.assertEqual(g.canonical("  EN   ISO   12100:2010 "), "ENISO12100:2010")

    def test_dashes_and_trailing_punctuation(self):
        self.assertEqual(g.canonical("EN 280-1:2022 –"), "EN280-1:2022")
        self.assertEqual(g.canonical("EN 280-1:2022."), "EN280-1:2022")
        self.assertEqual(g.canonical("EN 280-1:2022;"), "EN280-1:2022")
        self.assertEqual(g.canonical("EN\u00a0280\u20131:2022"), "EN280-1:2022")

    def test_strip_amendment(self):
        self.assertEqual(g.strip_amendment("EN62841-2-11:2016/A11:2024"), "EN62841-2-11:2016")
        self.assertEqual(g.strip_amendment("EN62841-2-9:2015/AC:2016-10"), "EN62841-2-9:2015")
        self.assertEqual(g.strip_amendment("ENISO3745:2012/A1:2017"), "ENISO3745:2012")
        self.assertEqual(g.strip_amendment("EN62841-2-11:2016"), "EN62841-2-11:2016")


class ClassifyTests(unittest.TestCase):
    def c(self, cited):
        return g.classify(cited, ANNEX)

    def test_a_type_unrestricted_with_note(self):
        r = self.c("EN ISO 12100:2010")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["part"], "A")
        self.assertIsNone(r["entry"]["number"])
        self.assertTrue(any("A-type" in n for n in r["notes"]))

    def test_c_type_unrestricted(self):
        r = self.c("EN 1570-1:2024")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["number"], 118)
        self.assertEqual(pt_keys(r), [])
        self.assertEqual(r["notes"], [])

    def test_restricted_mewp(self):
        r = self.c("EN 280-1:2022")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(pt_keys(r), ["1.1.9", "1.2.1", "3.5.4"])
        self.assertFalse(r["general_principles"])
        self.assertEqual(r["points"][2]["title"], "Risk of contact with live overhead power lines of mobile machinery or related products")

    def test_restricted_electrical_standard(self):
        r = self.c("EN 60204-1:2018")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(pt_keys(r), ["1.1.9", "1.2.1", "1.2.6"])

    def test_general_principles_flag_with_points(self):
        r = self.c("EN ISO 13849-1:2023")
        self.assertEqual(r["verdict"], "restricted")
        self.assertTrue(r["general_principles"])
        self.assertEqual(pt_keys(r), ["1.1.2", "1.2.1", "1.2.6", "3.3", "3.3.5"])

    def test_general_principles_only_entry(self):
        r = self.c("EN IEC 60204-11:2019")
        self.assertEqual(r["verdict"], "restricted")
        self.assertTrue(r["general_principles"])
        self.assertEqual(pt_keys(r), [])

    def test_withdrawn_unrestricted(self):
        r = self.c("EN ISO 13855:2010")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["withdrawal"], "2028-03-07")
        self.assertTrue(any("Withdrawn" in n for n in r["notes"]))

    def test_case_and_spacing_variants(self):
        for cited in ("en 280-1:2022", "EN  280-1:2022", "EN 280-1:2022.", "EN 280-1:2022 –", "EN\u00a0280-1:2022"):
            r = self.c(cited)
            self.assertEqual(r["verdict"], "restricted", cited)
            self.assertEqual(r["entry"]["designation"], "EN 280-1:2022")

    def test_amendment_exact_match(self):
        r = self.c("EN 62841-2-11:2016/A11:2024")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(r["entry"]["number"], 666)
        self.assertEqual(pt_keys(r), ["1.1.2", "1.1.9", "1.2.6"])
        self.assertEqual(r["notes"], [])

    def test_older_amendment_prefers_current_row(self):
        r = self.c("EN 62841-2-11:2016/A1:2020")
        self.assertEqual(r["entry"]["number"], 666)
        self.assertTrue(any("twice" in n for n in r["notes"]))

    def test_duplicate_base_prefers_current_row(self):
        r = self.c("EN IEC 62061:2021")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(r["entry"]["number"], 92)
        self.assertEqual(pt_keys(r), ["1.1.2", "1.1.9", "1.2.1", "1.2.6"])
        self.assertTrue(any("No. 91" in n for n in r["notes"]))

    def test_current_amendment_no_note(self):
        r = self.c("EN IEC 62061:2021/A1:2024")
        self.assertEqual(r["entry"]["number"], 92)
        self.assertEqual(r["notes"], [])

    def test_duplicate_base_resolves_to_unrestricted_current_row(self):
        r = self.c("EN 62841-3-12:2019")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["number"], 686)
        self.assertTrue(any("No. 685" in n for n in r["notes"]))

    def test_duplicate_iso_4254(self):
        r = self.c("EN ISO 4254-7:2017")
        self.assertEqual(r["entry"]["number"], 179)
        self.assertEqual(pt_keys(r), ["1.1.9"])

    def test_loose_prefix_lookup(self):
        r = self.c("IEC 62061:2021")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(r["entry"]["number"], 92)
        r = self.c("ISO 12100:2010")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["part"], "A")

    def test_short_plus_designation(self):
        r = self.c("EN 547-1:1996")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(r["entry"]["number"], 1)
        self.assertEqual(pt_keys(r), ["1.6.2"])

    def test_not_listed_without_suggestion(self):
        r = self.c("EN 9999:2030")
        self.assertEqual(r["verdict"], "not_listed")
        self.assertIsNone(r["entry"])
        self.assertEqual(r["suggestions"], [])
        self.assertTrue(any("Article 20(1)" in n for n in r["notes"]))

    def test_not_listed_suggests_listed_edition(self):
        r = self.c("EN ISO 13849-1:2015")
        self.assertEqual(r["verdict"], "not_listed")
        self.assertEqual([s["designation"] for s in r["suggestions"]], ["EN ISO 13849-1:2023"])
        self.assertEqual(r["suggestions"][0]["verdict"], "restricted")

    def test_not_listed_year_less_suggests(self):
        r = self.c("EN 280-1")
        self.assertEqual(r["verdict"], "not_listed")
        self.assertEqual(r["suggestions"][0]["designation"], "EN 280-1:2022")

    def test_typographic_variants_in_the_annex(self):
        r = self.c("EN 1501-5:2021")          # ANNEX prints "Restrictions" without a colon
        self.assertEqual(r["verdict"], "restricted")
        self.assertIn("1.1.7", pt_keys(r))
        r = self.c("EN 15997:2011")            # ANNEX prints "Restriction:" (singular)
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(pt_keys(r), ["1.1.9", "1.3.1", "3.2.2", "3.4.1"])
        r = self.c("EN ISO 8437-3:2021")       # amendment + "Restrictions:" in one paragraph
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(pt_keys(r), ["2.2.1.1", "3.6.3.1"])
        r = self.c("EN 12525:2000+A2:2010")    # one restriction point in a plain paragraph "1.7.4.2 (l) ..."
        self.assertEqual(r["verdict"], "restricted")
        self.assertIn("1.7.4.2", pt_keys(r))

    def test_amendment_with_trailing_semicolon_in_annex(self):
        r = self.c("EN 13155:2020+A1:2025")
        self.assertEqual(r["verdict"], "restricted")
        self.assertEqual(r["entry"]["refs"], ["EN 13155:2020+A1:2025", "EN 13155:2020+A1:2025/AC:2026"])
        self.assertEqual(pt_keys(r), ["1.1.2", "4.1.2.3"])

    def test_row_whose_designation_and_title_share_a_paragraph(self):
        r = self.c("EN 15056:2026")
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertEqual(r["entry"]["designation"], "EN 15056:2026")
        self.assertEqual(r["entry"]["number"], 442)


class ExtractTests(unittest.TestCase):
    def test_extract_from_doc_excerpt(self):
        text = ("EU DECLARATION OF CONFORMITY (fictional)\nHarmonised standards applied:\n"
                "- EN ISO 12100:2010\n- EN 280-1:2022\n- EN 60204-1:2018; EN 62841-2-11:2016/A11:2024\n"
                "Regulation (EU) 2023/1230 applies from 20 January 2027.")
        self.assertEqual(g.extract_citations(text),
                         ["EN ISO 12100:2010", "EN 280-1:2022", "EN 60204-1:2018", "EN 62841-2-11:2016/A11:2024"])

    def test_extract_dedupes_and_keeps_order(self):
        text = "EN 280-1:2022, EN ISO 12100:2010 and en 280-1:2022"
        self.assertEqual(g.extract_citations(text), ["EN 280-1:2022", "EN ISO 12100:2010"])

    def test_extract_iso_iec_without_en(self):
        self.assertEqual(g.extract_citations("IEC 62061:2021 and ISO 12100:2010"),
                         ["IEC 62061:2021", "ISO 12100:2010"])

    def test_extract_ignores_prose_numbers(self):
        self.assertEqual(g.extract_citations("Regulation (EU) 2023/1230, Directive 2006/42/EC, 20 January 2027"), [])

    def test_extract_plus_designation(self):
        self.assertEqual(g.extract_citations("EN 547-1:1996+A1:2008"), ["EN 547-1:1996+A1:2008"])


class GateTests(unittest.TestCase):
    def test_pass_when_all_unrestricted(self):
        rep = g.gate(["EN ISO 12100:2010", "EN 1570-1:2024", "EN 1570-2:2016"], ANNEX)
        self.assertEqual(rep["summary"]["gate"], "PASS")
        self.assertEqual(rep["summary"]["exit_code"], 0)
        self.assertEqual(rep["summary"], {"citations": 3, "unrestricted": 3, "restricted": 0,
                                          "not_listed": 0, "ambiguous": 0, "gate": "PASS", "exit_code": 0})

    def test_ambiguous_pair_holds_even_when_the_current_row_is_unrestricted(self):
        r = g.classify("EN 62841-3-12:2019", ANNEX)
        self.assertEqual(r["verdict"], "unrestricted")
        self.assertTrue(r["ambiguous"])
        rep = g.gate(["EN 62841-3-12:2019"], ANNEX)
        self.assertEqual(rep["summary"]["gate"], "HOLD")
        self.assertEqual(rep["summary"]["ambiguous"], 1)

    def test_exact_amendment_is_not_ambiguous(self):
        r = g.classify("EN 62841-2-11:2016/A11:2024", ANNEX)
        self.assertFalse(r["ambiguous"])
        self.assertEqual(g.gate(["EN 62841-2-11:2016/A11:2024"], ANNEX)["summary"]["ambiguous"], 0)

    def test_hold_when_restricted(self):
        rep = g.gate(["EN ISO 12100:2010", "EN 280-1:2022"], ANNEX)
        self.assertEqual(rep["summary"]["gate"], "HOLD")
        self.assertEqual(rep["summary"]["exit_code"], 1)
        self.assertEqual(rep["summary"]["restricted"], 1)

    def test_hold_when_not_listed(self):
        rep = g.gate(["EN 9999:2030"], ANNEX)
        self.assertEqual(rep["summary"]["gate"], "HOLD")
        self.assertEqual(rep["summary"]["not_listed"], 1)

    def test_duplicate_citations_collapsed(self):
        rep = g.gate(["EN 280-1:2022", "en 280-1:2022", "EN 280-1:2022."], ANNEX)
        self.assertEqual(rep["summary"]["citations"], 1)

    def test_empty_citation_list_is_not_a_pass(self):
        rep = g.gate([], ANNEX)
        self.assertEqual(rep["summary"]["gate"], "HOLD")

    def test_report_is_json_serialisable(self):
        rep = g.gate(["EN 280-1:2022", "EN ISO 13855:2015", "EN ISO 12100:2010"], ANNEX)
        blob = json.dumps(rep, ensure_ascii=False)
        self.assertIn('"verdict": "restricted"', blob)
        self.assertEqual(json.loads(blob)["summary"]["citations"], 3)

    def test_render_text_contains_the_key_lines(self):
        rep = g.gate(["EN 280-1:2022", "EN ISO 12100:2010"], ANNEX)
        out = g.render_text(rep)
        self.assertIn("RESTRICTED - C-type No. 11", out)
        self.assertIn("1.1.9", out)
        self.assertIn("UNRESTRICTED - A-type", out)
        self.assertIn("GATE: HOLD", out)
        self.assertIn("553 restricted, 240 unrestricted", out)

    def test_render_text_pass(self):
        out = g.render_text(g.gate(["EN 1570-1:2024"], ANNEX))
        self.assertIn("GATE: PASS", out)

    def test_explain_adds_evidence_lines(self):
        rep = g.gate(["EN 280-1:2022"], ANNEX)
        plain = g.render_text(rep)
        explained = g.render_text(rep, explain=True)
        self.assertNotIn("evidence:", plain)
        self.assertIn("evidence: How safety-related functions resist corruption", explained)

    def test_annex_override_table(self):
        small = g.Annex(g.parse_annex_data("B|EN 1:2000|1.1.9|x|\nC|EN 2:2001|||2027-01-20"))
        self.assertEqual(g.classify("EN 1:2000", small)["verdict"], "restricted")
        self.assertEqual(g.classify("EN 2:2001", small)["verdict"], "unrestricted")
        self.assertEqual(g.classify("EN 280-1:2022", small)["verdict"], "not_listed")


class CliTests(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, "-m", MODULE, *args], input=stdin,
                              capture_output=True, text=True, timeout=60,
                              cwd=ROOT, env=ENV)

    def test_cli_exit_0_pass(self):
        p = self.run_cli("EN ISO 12100:2010", "EN 1570-1:2024")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("GATE: PASS", p.stdout)

    def test_cli_exit_1_hold(self):
        p = self.run_cli("EN 280-1:2022")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("RESTRICTED", p.stdout)

    def test_cli_exit_2_without_input(self):
        p = self.run_cli()
        self.assertEqual(p.returncode, 2)

    def test_cli_json(self):
        p = self.run_cli("--json", "EN 280-1:2022")
        self.assertEqual(p.returncode, 1)
        data = json.loads(p.stdout)
        self.assertEqual(data["results"][0]["verdict"], "restricted")
        self.assertEqual(data["summary"]["gate"], "HOLD")

    def test_cli_file_input(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("Harmonised standards: EN 280-1:2022; EN 1570-1:2024\n")
            path = fh.name
        try:
            p = self.run_cli("--file", path)
            self.assertEqual(p.returncode, 1)
            self.assertIn("EN 280-1:2022", p.stdout)
            self.assertIn("EN 1570-1:2024", p.stdout)
        finally:
            os.unlink(path)

    def test_cli_stdin_input(self):
        p = self.run_cli(stdin="EN 1570-1:2024\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("GATE: PASS", p.stdout)

    def test_cli_stats(self):
        p = self.run_cli("--stats")
        self.assertEqual(p.returncode, 0)
        self.assertIn("restricted: 553", p.stdout)
        self.assertIn("1.1.9", p.stdout)

    def test_cli_stats_json(self):
        p = self.run_cli("--stats", "--json")
        data = json.loads(p.stdout)
        self.assertEqual(data["stats"]["total"], 793)
        self.assertEqual(data["point_counts"]["1.1.9"], 388)

    def test_cli_annex_override(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("B|EN 1:2000|1.1.9|x|\n")
            path = fh.name
        try:
            p = self.run_cli("--annex", path, "EN 1:2000")
            self.assertEqual(p.returncode, 1)
            self.assertIn("RESTRICTED", p.stdout)
        finally:
            os.unlink(path)

    def test_cli_annex_missing_file(self):
        p = self.run_cli("--annex", os.path.join(HERE, "no-such-table.txt"), "EN 1:2000")
        self.assertEqual(p.returncode, 2)

    def test_cli_explain(self):
        p = self.run_cli("--explain", "EN 280-1:2022")
        self.assertEqual(p.returncode, 1)
        self.assertIn("evidence:", p.stdout)


if __name__ == "__main__":
    unittest.main()
