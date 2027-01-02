#!/usr/bin/env python3
"""Boundary tests for eu_compliance_gates.eudr_gate - standard library unittest only.

Run:  python3 -m unittest discover -s tests -v
      python3 -m pytest tests -q
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from eu_compliance_gates import eudr_gate as g  # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples", "eudr")
MODULE = "eu_compliance_gates.eudr_gate"
ENV = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))

# A valid 8.55 ha polygon (GeoJSON [lng, lat], six decimals, closed)
POLY = [[Decimal("108.500000"), Decimal("22.500000")],
        [Decimal("108.503000"), Decimal("22.500000")],
        [Decimal("108.503000"), Decimal("22.502500")],
        [Decimal("108.500000"), Decimal("22.502500")],
        [Decimal("108.500000"), Decimal("22.500000")]]


def base_record():
    return {
        "operator": "Test Importer (fictional)",
        "placing_on_market": "2027-01-12",
        "micro_small_operator": False,
        "product": {
            "description": "Rubberwood dining table",
            "cn": "9403 60 10",
            "net_mass_kg": 1850,
            "pieces": 20,
            "mixed_fibre": False,
            "species": [{"common": "rubberwood", "scientific": "Hevea brasiliensis", "share": 1.0}],
        },
        "production": {"country": "China", "region": "Guangxi",
                       "product_date": "2026-12", "harvest_date": "2026-12"},
        "supplier": {"name": "Test Timber Co (fictional)", "address": "Guigang, Guangxi, China",
                     "email": "export@test-timber.example"},
        "upstream": [{"name": "Test Cooperative (fictional)", "address": "Guigang, Guangxi, China",
                      "email": "plots@test-forest.example", "country": "China"}],
        "plots": [{"id": "PLOT-01", "kind": "harvest_plot", "source": "gps", "area_ha": 8.6,
                   "geometry": {"type": "Polygon", "coordinates": [POLY]}}],
        "legality_documents": ["Felling permit (sample) 2026-11", "Timber transport note (sample) 2026-11"],
        "deforestation_free_evidence": ["GIS check report (sample) 2026-12-20"],
        "deforestation_found": False,
        "dds": {"status": "available", "reference": "DDS-2027-TEST-0001",
                "simplified_declaration": False},
        "customs": {"declaration_lodged": True, "taric_document_code": "C716",
                    "reference_quoted": "DDS-2027-TEST-0001"},
    }


def run(rec):
    return g.run(rec)


def ids(report, sev=None):
    return [f["id"] for f in report["findings"] if sev is None or f["sev"] == sev]


def finding(report, fid):
    for f in report["findings"]:
        if f["id"] == fid:
            return f
    return None


class TestClassify(unittest.TestCase):
    def test_chapter_44(self):
        for cn in ("4403 49 85", "4407 29 00", "4411 14 00", "4412 33 00", "4421 99 00", "4402 11 00"):
            c = g.classify(cn)
            self.assertTrue(c["in_annex"], cn)
            self.assertTrue(c["full"], cn)
            self.assertIn("Chapter 44", c["group"], cn)

    def test_wooden_furniture_and_seats(self):
        for cn in ("9403 60 10", "9403 60 90", "9403 30 90", "9403 91 90",
                   "9401 61 00", "9401 69 00", "9401 91 90", "9406 10 00"):
            self.assertTrue(g.classify(cn)["in_annex"], cn)

    def test_pulp_and_paper(self):
        self.assertTrue(g.classify("4703 21 00")["in_annex"])
        self.assertTrue(g.classify("4819 10 00")["in_annex"])

    def test_not_wood_annex_i(self):
        for cn in ("8471 30 00", "3901 10 00", "9403 20 80", "9401 99 00", "9401 10 00"):
            c = g.classify(cn)
            self.assertFalse(c["in_annex"], cn)

    def test_partial_code_is_not_full(self):
        c = g.classify("9403 60")
        self.assertTrue(c["in_annex"])
        self.assertFalse(c["full"])
        c4 = g.classify("9403")
        self.assertTrue(c4["in_annex"])
        self.assertFalse(c4["full"])

    def test_eutr_annex_flag(self):
        self.assertTrue(g.classify("9403 60 90")["eutr"])
        self.assertTrue(g.classify("4411 14 00")["eutr"])
        self.assertTrue(g.classify("4819 10 00")["eutr"])
        # 9403 90 30 is in the EUTR Annex but not in the EUDR Annex I list (ex 9403 91)
        self.assertFalse(g.classify("9403 90 30")["in_annex"])
        # EUDR-only wood entries - not in the EUTR Annex
        self.assertFalse(g.classify("4402 11 00")["eutr"])
        self.assertFalse(g.classify("4417 13 00")["eutr"])
        self.assertFalse(g.classify("4419 90 00")["eutr"])
        self.assertFalse(g.classify("9401 61 00")["eutr"])
        self.assertFalse(g.classify("9406 10 00")["eutr"])


class TestDatumMath(unittest.TestCase):
    def test_out_of_china(self):
        self.assertTrue(g.out_of_china(2.3522, 48.8566))     # Paris
        self.assertFalse(g.out_of_china(113.1216, 23.0215))  # Foshan
        self.assertFalse(g.out_of_china(108.5, 22.5))        # Guangxi

    def test_round_trips(self):
        lng, lat = 113.1216, 23.0215
        w = g.gcj02_to_wgs84(*g.wgs84_to_gcj02(lng, lat))
        self.assertAlmostEqual(w[0], lng, places=7)
        self.assertAlmostEqual(w[1], lat, places=7)
        b = g.bd09_to_wgs84(*g.wgs84_to_bd09(lng, lat))
        self.assertAlmostEqual(b[0], lng, places=6)
        self.assertAlmostEqual(b[1], lat, places=6)

    def test_foshan_gcj_offset_is_about_629_m(self):
        lng, lat = 113.1216, 23.0215
        w = g.gcj02_to_wgs84(lng, lat)
        dist = g.haversine(lng, lat, w[0], w[1])
        self.assertGreater(dist, 600)
        self.assertLess(dist, 660)

    def test_bd09_offset_is_larger(self):
        lng, lat = 113.1216, 23.0215
        w = g.bd09_to_wgs84(lng, lat)
        dist = g.haversine(lng, lat, w[0], w[1])
        self.assertGreater(dist, 1100)
        self.assertLess(dist, 1400)

    def test_no_shift_outside_china(self):
        self.assertEqual(g.wgs84_to_gcj02(2.3522, 48.8566), (2.3522, 48.8566))
        self.assertEqual(g.gcj02_to_wgs84(2.3522, 48.8566), (2.3522, 48.8566))

    def test_polygon_area_example_is_8_55_ha(self):
        verts = [{"lat": 22.5, "lng": 108.5}, {"lat": 22.5, "lng": 108.503},
                 {"lat": 22.5025, "lng": 108.503}, {"lat": 22.5025, "lng": 108.5}]
        area = g.polygon_area_ha(verts)
        self.assertGreater(area, 8.4)
        self.assertLess(area, 8.7)

    def test_self_intersection(self):
        square = [{"lat": 22.5, "lng": 108.5}, {"lat": 22.5, "lng": 108.503},
                  {"lat": 22.5025, "lng": 108.503}, {"lat": 22.5025, "lng": 108.5}]
        self.assertEqual(g.self_intersections(square), [])
        bow = [{"lat": 22.5, "lng": 108.5}, {"lat": 22.502, "lng": 108.503},
               {"lat": 22.5, "lng": 108.503}, {"lat": 22.502, "lng": 108.5}]
        self.assertGreater(len(g.self_intersections(bow)), 0)


class TestParseGeometry(unittest.TestCase):
    def test_geojson_point_decimals_kept_with_decimal(self):
        obj = json.loads('{"type":"Point","coordinates":[113.420000,22.310000]}', parse_float=Decimal)
        p = g.parse_geometry(obj)
        self.assertTrue(p["ok"])
        self.assertEqual(p["kind"], "point")
        v = p["vertices"][0]
        self.assertEqual((v["lng"], v["lat"]), (113.42, 22.31))
        self.assertEqual((v["dec_lng"], v["dec_lat"]), (6, 6))

    def test_float_loses_trailing_zeros(self):
        p = g.parse_geometry({"type": "Point", "coordinates": [113.42, 22.31]})
        v = p["vertices"][0]
        self.assertEqual((v["dec_lng"], v["dec_lat"]), (2, 2))

    def test_text_latlng_default(self):
        p = g.parse_geometry("22.31, 113.42")
        v = p["vertices"][0]
        self.assertEqual((v["lat"], v["lng"]), (22.31, 113.42))
        self.assertEqual((v["dec_lat"], v["dec_lng"]), (2, 2))

    def test_text_auto_swaps_longitude_first(self):
        p = g.parse_geometry("113.420000, 22.310000")
        v = p["vertices"][0]
        self.assertEqual((v["lat"], v["lng"]), (22.31, 113.42))
        self.assertEqual((v["dec_lng"], v["dec_lat"]), (6, 6))

    def test_text_polygon_vertices(self):
        txt = "22.500000, 108.500000\n22.500000, 108.503000\n22.502500, 108.503000\n" \
              "22.502500, 108.500000\n22.500000, 108.500000"
        p = g.parse_geometry(txt)
        self.assertEqual(p["kind"], "polygon")
        self.assertEqual(len(p["vertices"]), 5)
        self.assertEqual(p["vertices"][0]["dec_lat"], 6)

    def test_empty_and_garbage(self):
        self.assertFalse(g.parse_geometry(None)["ok"])
        self.assertFalse(g.parse_geometry("")["ok"])
        self.assertFalse(g.parse_geometry("no coordinate here")["ok"])
        self.assertFalse(g.parse_geometry({"type": "LineString", "coordinates": []})["ok"])


class TestScopeAndTiming(unittest.TestCase):
    def test_base_record_passes(self):
        r = run(base_record())
        self.assertEqual(r["verdict"], "pass", [f["title"] for f in r["findings"] if f["sev"] != "pass"])
        self.assertEqual(r["counts"]["red"], 0)
        self.assertEqual(r["counts"]["amber"], 0)
        self.assertEqual(r["taric_expected"], "C716")

    def test_application_date_boundary(self):
        rec = base_record()
        rec["placing_on_market"] = "2026-12-29"
        r = run(rec)
        self.assertEqual(r["verdict"], "out")
        self.assertFalse(r["in_scope"])
        self.assertIn("BEFORE 2026-12-30", r["verdict_label"])
        rec["placing_on_market"] = "2026-12-30"
        self.assertTrue(run(rec)["in_scope"])

    def test_micro_small_deferral_for_eudr_only_product(self):
        rec = base_record()
        rec["product"]["cn"] = "4419 90 00"   # EUDR-only wood entry (not EUTR Annex)
        rec["product"]["description"] = "Wooden tableware"
        rec["micro_small_operator"] = True
        rec["established_on"] = "2024-12-31"
        rec["placing_on_market"] = "2027-06-29"
        r = run(rec)
        self.assertEqual(r["verdict"], "out")
        self.assertEqual(r["application_date"], "2027-06-30")
        rec["placing_on_market"] = "2027-06-30"
        r = run(rec)
        self.assertTrue(r["in_scope"])
        self.assertTrue(r["deferred"])
        self.assertEqual(r["taric_expected"], "Y141")

    def test_micro_small_deferral_does_not_apply_to_eutr_annex_product(self):
        rec = base_record()   # CN 9403 60 10 is in the EUTR Annex
        rec["micro_small_operator"] = True
        rec["established_on"] = "2024-12-31"
        r = run(rec)
        self.assertTrue(r["in_scope"])
        self.assertFalse(r["deferred"])
        self.assertEqual(r["application_date"], "2026-12-30")

    def test_micro_small_established_after_cutoff_not_deferred(self):
        rec = base_record()
        rec["product"]["cn"] = "4419 90 00"
        rec["micro_small_operator"] = True
        rec["established_on"] = "2025-01-01"
        rec["placing_on_market"] = "2027-01-12"
        r = run(rec)
        self.assertTrue(r["in_scope"])
        self.assertFalse(r["deferred"])
        self.assertEqual(r["application_date"], "2026-12-30")

    def test_produced_before_29_june_2023_out_of_scope(self):
        rec = base_record()
        rec["production"]["product_date"] = "2023-06"
        r = run(rec)
        self.assertEqual(r["verdict"], "out")
        self.assertIn("PRODUCED BEFORE 29 JUNE 2023", r["verdict_label"])
        self.assertEqual(r["taric_expected"], "Y132")
        rec["production"]["product_date"] = "2023-07"
        self.assertTrue(run(rec)["in_scope"])

    def test_excluded_flags(self):
        for flag, word in (("bamboo_or_rattan", "BAMBOO"), ("second_hand", "SECOND-HAND"),
                           ("waste", "WASTE")):
            rec = base_record()
            rec["product"][flag] = True
            r = run(rec)
            self.assertEqual(r["verdict"], "out", flag)
            self.assertIn(word, r["verdict_label"], flag)

    def test_not_annex_product_out_of_scope(self):
        rec = base_record()
        rec["product"]["cn"] = "8471 30 00"
        r = run(rec)
        self.assertEqual(r["verdict"], "out")
        self.assertIn("NOT AN ANNEX I WOOD PRODUCT", r["verdict_label"])
        self.assertEqual(r["taric_expected"], "Y129")

    def test_partial_cn_is_hold_not_out(self):
        rec = base_record()
        rec["product"]["cn"] = "9403 60"
        r = run(rec)
        self.assertTrue(r["in_scope"])
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("scope.cn", ids(r, "amber"))

    def test_placing_on_market_required(self):
        rec = base_record()
        del rec["placing_on_market"]
        with self.assertRaises(ValueError):
            run(rec)


class TestPlotGate(unittest.TestCase):
    def _with_plot(self, **plot):
        rec = base_record()
        base = {"id": "P-1", "kind": "harvest_plot", "source": "gps", "area_ha": 2.4,
                "geometry": {"type": "Point", "coordinates": [Decimal("108.345000"), Decimal("22.817000")]}}
        base.update(plot)
        rec["plots"] = [base]
        return rec

    def test_point_4_ha_is_pass(self):
        r = run(self._with_plot(area_ha=4.0))
        self.assertEqual(r["verdict"], "pass", [f["title"] for f in r["findings"] if f["sev"] != "pass"])

    def test_point_over_4_ha_is_fail(self):
        r = run(self._with_plot(area_ha=4.01))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.P-1.area", ids(r, "red"))

    def test_point_without_area_is_hold(self):
        r = run(self._with_plot(area_ha=None))
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("plot.P-1.area", ids(r, "amber"))

    def test_point_area_zero_is_hold(self):
        r = run(self._with_plot(area_ha=0))
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("plot.P-1.area", ids(r, "amber"))

    def test_unknown_source_inside_china_is_hold(self):
        r = run(self._with_plot(source="unknown"))
        self.assertEqual(r["verdict"], "hold")
        f = finding(r, "plot.P-1.datum")
        self.assertEqual(f["sev"], "amber")
        plot = r["plots"][0]
        self.assertTrue(plot["in_gcj02_zone"])
        self.assertGreater(plot["to_wgs84_if_gcj_m"], 100)
        self.assertGreater(plot["to_wgs84_if_bd09_m"], plot["to_wgs84_if_gcj_m"])

    def test_amap_source_is_fail(self):
        r = run(self._with_plot(source="amap"))
        self.assertEqual(r["verdict"], "fail")
        f = finding(r, "plot.P-1.datum")
        self.assertEqual(f["sev"], "red")
        self.assertIn("GCJ-02", f["title"])
        self.assertIn("about", f["title"])

    def test_baidu_source_is_fail(self):
        r = run(self._with_plot(source="baidu"))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("BD-09", finding(r, "plot.P-1.datum")["title"])

    def test_wechat_and_tencent_alias_to_gcj(self):
        for src in ("wechat", "tencent", "高德"):
            r = run(self._with_plot(source=src))
            self.assertEqual(r["plots"][0]["source"], "gcj02", src)
            self.assertEqual(r["verdict"], "fail", src)

    def test_screenshot_is_fail(self):
        r = run(self._with_plot(source="screenshot"))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("screenshot", finding(r, "plot.P-1.datum")["title"])

    def test_unknown_source_outside_china_passes(self):
        rec = self._with_plot(source="unknown", area_ha=2.0,
                              geometry={"type": "Point", "coordinates": [Decimal("2.352200"), Decimal("48.856600")]})
        r = run(rec)
        self.assertEqual(r["verdict"], "pass", [f["title"] for f in r["findings"] if f["sev"] != "pass"])
        self.assertFalse(r["plots"][0]["in_gcj02_zone"])

    def test_factory_pin_is_fail(self):
        r = run(self._with_plot(kind="factory"))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.P-1.kind", ids(r, "red"))

    def test_unknown_kind_is_hold(self):
        r = run(self._with_plot(kind="unknown"))
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("plot.P-1.kind", ids(r, "amber"))

    def test_fewer_than_six_decimals_is_fail(self):
        r = run(self._with_plot(geometry="22.31, 113.42"))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.P-1.decimals", ids(r, "red"))

    def test_out_of_range_is_fail(self):
        r = run(self._with_plot(geometry="95.000000, 113.420000"))
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.P-1.range", ids(r, "red"))

    def test_no_plot_is_hold(self):
        rec = base_record()
        rec["plots"] = []
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.5", ids(r, "amber"))

    def test_polygon_closed_pass(self):
        r = run(base_record())
        self.assertEqual(r["plots"][0]["computed_area_ha"], 8.55)
        self.assertTrue(r["plots"][0]["closed"])
        self.assertEqual(r["verdict"], "pass")

    def test_polygon_not_closed_is_fail(self):
        rec = base_record()
        ring = copy.deepcopy(POLY[:-1])
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.PLOT-01.closure", ids(r, "red"))

    def test_polygon_too_few_vertices_is_fail(self):
        rec = base_record()
        ring = [[Decimal("108.500000"), Decimal("22.500000")],
                [Decimal("108.503000"), Decimal("22.500000")],
                [Decimal("108.500000"), Decimal("22.500000")]]
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.PLOT-01.ring", ids(r, "red"))

    def test_polygon_self_intersecting_is_fail(self):
        rec = base_record()
        ring = [[Decimal("108.500000"), Decimal("22.500000")],
                [Decimal("108.503000"), Decimal("22.502000")],
                [Decimal("108.503000"), Decimal("22.500000")],
                [Decimal("108.500000"), Decimal("22.502000")],
                [Decimal("108.500000"), Decimal("22.500000")]]
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.PLOT-01.self_intersect", ids(r, "red"))

    def test_polygon_duplicate_after_truncation_is_fail(self):
        rec = base_record()
        ring = [[Decimal("108.500000"), Decimal("22.500000")],
                [Decimal("108.500001"), Decimal("22.500001")],
                [Decimal("108.503000"), Decimal("22.500000")],
                [Decimal("108.503000"), Decimal("22.502500")],
                [Decimal("108.500000"), Decimal("22.500000")]]
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        r = run(rec)
        # vertices #1 and #2 truncate to the same six-decimal value only if equal after truncation
        # (108.500000, 22.500000) vs (108.500001, 22.500001) -> int(x*1e6) differs, so build a true dup
        ring2 = [[Decimal("108.500000"), Decimal("22.500000")],
                 [Decimal("108.500000"), Decimal("22.500000")],
                 [Decimal("108.503000"), Decimal("22.500000")],
                 [Decimal("108.503000"), Decimal("22.502500")],
                 [Decimal("108.500000"), Decimal("22.500000")]]
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring2]}
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("plot.PLOT-01.duplicate", ids(r, "red"))

    def test_polygon_declared_area_mismatch_is_hold(self):
        rec = base_record()
        rec["plots"][0]["area_ha"] = 20.0
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("plot.PLOT-01.area", ids(r, "amber"))

    def test_small_valid_polygon_is_pass(self):
        rec = base_record()
        # ~0.55 ha square: 0.0025 deg lat x 0.0023 deg lng
        ring = [[Decimal("108.500000"), Decimal("22.500000")],
                [Decimal("108.502300"), Decimal("22.500000")],
                [Decimal("108.502300"), Decimal("22.500800")],
                [Decimal("108.500000"), Decimal("22.500800")],
                [Decimal("108.500000"), Decimal("22.500000")]]
        rec["plots"][0]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        rec["plots"][0]["area_ha"] = None
        r = run(rec)
        self.assertEqual(r["verdict"], "pass", [f["title"] for f in r["findings"] if f["sev"] != "pass"])
        self.assertLess(r["plots"][0]["computed_area_ha"], 4.0)

    def test_geojson_point_text_order_option(self):
        rec = self._with_plot(geometry="113.420000, 22.310000", order="latlng")
        r = run(rec)
        self.assertEqual(r["plots"][0]["centroid"], [113.42, 22.31])


class TestArticle9AndTaric(unittest.TestCase):
    def test_species_genus_only_is_hold(self):
        rec = base_record()
        rec["product"]["species"] = [{"common": "eucalyptus", "scientific": "Eucalyptus", "share": 1.0}]
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.2", ids(r, "amber"))

    def test_species_placeholder_is_hold(self):
        rec = base_record()
        rec["product"]["species"] = [{"common": "mixed wood", "scientific": "spp.", "share": 1.0}]
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.2", ids(r, "amber"))

    def test_mixed_fibre_requires_shares(self):
        rec = base_record()
        rec["product"]["mixed_fibre"] = True
        rec["product"]["species"] = [
            {"common": "eucalyptus", "scientific": "Eucalyptus grandis", "share": None},
            {"common": "rubberwood", "scientific": "Hevea brasiliensis", "share": 0.4},
        ]
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.2.share", ids(r, "amber"))

    def test_mixed_fibre_shares_must_add_up(self):
        rec = base_record()
        rec["product"]["mixed_fibre"] = True
        rec["product"]["species"] = [
            {"common": "eucalyptus", "scientific": "Eucalyptus grandis", "share": 0.3},
            {"common": "rubberwood", "scientific": "Hevea brasiliensis", "share": 0.3},
        ]
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.2.share", ids(r, "amber"))

    def test_legality_chain_of_custody_only_is_hold(self):
        rec = base_record()
        rec["legality_documents"] = ["Business licence (sample)", "FSC chain-of-custody certificate (sample)"]
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.9", ids(r, "amber"))

    def test_legality_missing_is_hold(self):
        rec = base_record()
        rec["legality_documents"] = []
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.9", ids(r, "amber"))

    def test_deforestation_found_is_fail(self):
        rec = base_record()
        rec["deforestation_found"] = True
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("a9.10", ids(r, "red"))

    def test_harvest_date_missing_is_hold(self):
        rec = base_record()
        rec["production"]["harvest_date"] = ""
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("a9.6", ids(r, "amber"))

    def test_high_risk_country_note(self):
        rec = base_record()
        rec["production"]["country"] = "Myanmar"
        r = run(rec)
        f = finding(r, "a9.4.risk")
        self.assertIsNotNone(f)
        self.assertEqual(f["sev"], "note")

    def test_dds_not_available_is_hold(self):
        rec = base_record()
        rec["dds"]["status"] = "submitted"
        rec["customs"]["declaration_lodged"] = False
        rec["customs"]["reference_quoted"] = ""
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("dds.status", ids(r, "amber"))

    def test_dds_available_without_reference_is_hold(self):
        rec = base_record()
        rec["dds"]["reference"] = ""
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("dds.status", ids(r, "amber"))

    def test_dds_reference_mismatch_is_fail(self):
        rec = base_record()
        rec["customs"]["reference_quoted"] = "DDS-OTHER"
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("taric.reference", ids(r, "red"))

    def test_dds_reference_not_quoted_is_hold(self):
        rec = base_record()
        rec["customs"]["reference_quoted"] = ""
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("taric.reference", ids(r, "amber"))

    def test_wrong_taric_code_c717_for_a_dds_is_fail(self):
        rec = base_record()
        rec["customs"]["taric_document_code"] = "C717"
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        f = finding(r, "taric.code")
        self.assertEqual(f["sev"], "red")
        self.assertIn("C716", f["title"])

    def test_unknown_taric_code_is_fail(self):
        rec = base_record()
        rec["customs"]["taric_document_code"] = "C999"
        r = run(rec)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("taric.code", ids(r, "red"))

    def test_taric_code_missing_when_lodged_is_hold(self):
        rec = base_record()
        rec["customs"]["taric_document_code"] = ""
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("taric.code", ids(r, "amber"))

    def test_taric_code_missing_when_not_lodged_is_note(self):
        rec = base_record()
        rec["customs"] = {"declaration_lodged": False, "taric_document_code": "", "reference_quoted": ""}
        r = run(rec)
        self.assertEqual(r["verdict"], "pass")
        f = finding(r, "taric.code")
        self.assertEqual(f["sev"], "note")
        self.assertIn("C716", f["title"])

    def test_simplified_declaration_expects_c717(self):
        rec = base_record()
        rec["dds"] = {"status": "available", "reference": "", "simplified_declaration": True,
                      "declaration_identifier": "SD-2027-TEST-01"}
        rec["customs"] = {"declaration_lodged": True, "taric_document_code": "C717",
                          "reference_quoted": ""}
        r = run(rec)
        self.assertEqual(r["verdict"], "pass", [f["title"] for f in r["findings"] if f["sev"] != "pass"])
        self.assertEqual(r["taric_expected"], "C717")
        # the same consignment with C716 is a fail
        rec["customs"]["taric_document_code"] = "C716"
        r2 = run(rec)
        self.assertEqual(r2["verdict"], "fail")
        self.assertIn("taric.code", ids(r2, "red"))

    def test_simplified_without_identifier_is_hold(self):
        rec = base_record()
        rec["dds"] = {"status": "available", "reference": "", "simplified_declaration": True,
                      "declaration_identifier": ""}
        rec["customs"] = {"declaration_lodged": False, "taric_document_code": "C717",
                          "reference_quoted": ""}
        r = run(rec)
        self.assertEqual(r["verdict"], "hold")
        self.assertIn("dds.status", ids(r, "amber"))

    def test_out_of_scope_exemption_taric_codes(self):
        rec = base_record()
        rec["production"]["product_date"] = "2021-05"
        r = run(rec)
        self.assertEqual(r["taric_expected"], "Y132")
        self.assertEqual(r["verdict"], "out")
        rec2 = base_record()
        rec2["micro_small_operator"] = True
        rec2["established_on"] = "2024-06-01"
        rec2["product"]["cn"] = "4419 90 00"
        rec2["placing_on_market"] = "2027-03-01"
        r2 = run(rec2)
        self.assertEqual(r2["verdict"], "out")
        self.assertEqual(r2["taric_expected"], "Y141")

    def test_json_report_is_serialisable(self):
        r = run(base_record())
        s = json.dumps(r, ensure_ascii=False)
        self.assertIn("PASS - ARTICLE 9 FILE READY FOR A DDS", s)


class TestCli(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, "-m", MODULE, *args], capture_output=True,
                              text=True, timeout=60, cwd=ROOT, env=ENV)

    def test_exit_codes_by_example(self):
        for name, code, word in (("01_sideboard_foshan_hold", 1, "HOLD"),
                                 ("02_amap_factory_pin_fail", 2, "FAIL"),
                                 ("03_gps_polygon_guangxi_pass", 0, "PASS")):
            p = self._run(os.path.join("examples", "eudr", name + ".json"))
            self.assertEqual(p.returncode, code, name + p.stderr)
            self.assertIn("VERDICT  " + word, p.stdout, name)

    def test_json_flag(self):
        p = self._run(os.path.join("examples", "eudr", "03_gps_polygon_guangxi_pass.json"), "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        j = json.loads(p.stdout)
        self.assertEqual(j["tool"], "eu-compliance-gates eudr")
        self.assertEqual(j["verdict"], "pass")
        self.assertEqual(j["checked_on"], "2027-01-01")

    def test_missing_file_is_exit_3(self):
        p = self._run("no-such-file.json")
        self.assertEqual(p.returncode, 3)
        self.assertIn("input error", p.stderr)

    def test_bad_record_is_exit_3(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            json.dump({"operator": "x"}, fh)
            path = fh.name
        try:
            p = self._run(path)
            self.assertEqual(p.returncode, 3)
            self.assertIn("placing_on_market", p.stderr)
        finally:
            os.unlink(path)

    def test_help(self):
        p = self._run("--help")
        self.assertEqual(p.returncode, 0)
        self.assertIn("usage", p.stdout.lower())


if __name__ == "__main__":
    unittest.main()
