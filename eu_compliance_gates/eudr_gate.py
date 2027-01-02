#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EUDR wood gate (Regulation (EU) 2023/1115): scope, the Article 9 file and
the China coordinate trap.  Standard library only - no network calls.

Feed it one consignment record (JSON) for a wood product and it checks:

  Scope      CN code against the Annex I wood entries (Chapter 44, ex 47,
             ex 48, ex 9401 wooden seats, ex 9403 wooden furniture,
             ex 9406 10 00) and the application date (Art. 38(2): 30 December
             2026; Art. 38(3): 30 June 2027 for micro or small operators
             established by 31 December 2024, except EUTR Annex products;
             Art. 1(2): products produced before 29 June 2023 are outside).
  Article 9  the ten information points of Art. 9(1)(a)-(h): product
             description and CN code, species with full scientific names,
             quantity in kg net mass, country/region of production, plot
             geolocation, production/harvest date, supplier identity, upstream
             supply chain, legality documents, deforestation-free evidence.
  Geoplot    Art. 9(1)(d) and Art. 2(28): WGS84 (EPSG:4326) with at least six
             decimal digits; a point for a plot of 4 ha or less and a closed
             polygon for a plot of more than 4 ha.  Coordinates from Amap /
             Tencent / WeChat (GCJ-02) or Baidu (BD-09) carry a datum shift of
             hundreds of metres inside mainland China and are flagged, with
             the estimated offset to WGS84 from the public de-facto formulas
             (diagnosis only - never a correction).
  DDS/TARIC  a due diligence statement must be AVAILABLE before the goods are
             placed on the market (Art. 4(2), 4(4)(c)); the customs
             declaration carries TARIC document code C716 with the DDS
             reference number (Art. 26(4)), or C717 with the declaration
             identifier of a micro/small primary operator's simplified
             declaration (Art. 4a).  Exemption codes Y129, Y132, Y133, Y141
             are checked the same way.

Rules and references read on 1 January 2027 against the consolidated text of
Regulation (EU) 2023/1115 (as amended by (EU) 2024/3234, (EU) 2025/2650 and
Delegated Regulation (EU) 2026/2102), IR (EU) 2025/1093 (country risk list),
the EUDR Information System User Guide v3.0 (16 September 2026), the GeoJSON
File Description (17 August 2026) and the TARIC data for Regulation (EU)
2023/1115 (DG TAXUD, Revision 1, 23 September 2026).

This gate covers the Annex I *wood* entries only.  It is an informational
self-check, not legal or customs advice, not a submission to the EU
Information System and not a certification.

Usage:  python -m eu_compliance_gates.eudr_gate examples/eudr/01_sideboard_foshan_hold.json [--json]
        (or the console script:  eudr-gate examples/eudr/01_sideboard_foshan_hold.json)
Exit:   0 = PASS or out of scope, 1 = HOLD, 2 = FAIL, 3 = input error.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import date
from decimal import Decimal

CHECKED_ON = "2027-01-01"
REGULATION = "Regulation (EU) 2023/1115 (EUDR), consolidated 18 September 2026"

APPLIES_FROM = date(2026, 12, 30)     # Art. 38(2)
DEFERRED_FROM = date(2027, 6, 30)     # Art. 38(3) micro/small operators
ESTABLISHED_BY = date(2024, 12, 31)   # Art. 38(3)
PRODUCED_BEFORE = date(2023, 6, 29)   # Art. 1(2), Art. 38(1) - entry into force
FOUR_HA = 4.0                         # Art. 2(28)
MIN_DECIMALS = 6                      # Art. 2(28)

# IR (EU) 2025/1093, Annex - high-risk countries (all others are standard
# unless listed as low risk; China and Vietnam are low risk).
HIGH_RISK = {
    "belarus", "democratic people's republic of korea", "north korea", "dprk",
    "myanmar", "burma", "russian federation", "russia",
}

# Annex I (consolidated 18 Sep 2026) - wood entries
SEAT_CODES = ("94013100", "94014100", "94016100", "94016900", "94018000", "94019190")
FURNITURE_CODES = ("940330", "940340", "940350", "940360", "940391")
PREFAB_CODES = ("94061000",)

# Reg. (EU) No 995/2010 Annex (EUTR) - products for which the Art. 38(3)
# micro/small deferral to 30 June 2027 does NOT apply
EUTR_HEADINGS = {"4401", "4403", "4406", "4407", "4408", "4409", "4410",
                 "4411", "4412", "4413", "4414", "4415", "4416", "4418"}
EUTR_FURNITURE = ("940330", "940340", "940350", "940360", "94039030")

# DG TAXUD TARIC data for Regulation (EU) 2023/1115, Revision 1 (23 Sep 2026)
TARIC_CODES = {
    "C716": "due diligence statement (DDS) reference number",
    "C717": "declaration identifier of the simplified declaration (micro or small primary operators, Art. 4a)",
    "Y129": "goods other than those falling under EUDR (an 'ex' CN code)",
    "Y132": "exemption - relevant products produced before 29 June 2023 (Art. 1(2))",
    "C718": "exemption - product placed on the EU market during the transitional period (Art. 1(2))",
    "Y133": "exemption - used or second-hand products, waste, recovered products and products derived from recovered products",
    "Y141": "exemption - natural person or micro/small operator established by 31 December 2024 (Art. 38(3), until 29 June 2027)",
    "Y142": "exemption - non-commercial C2C consignment",
    "Y187": "exemption - samples, or products for examination, analysis or tests",
    "Y190": "exemption - single-use or reusable packing material and packing containers",
    "Y191": "exemption - medicinal products, items of correspondence and information materials",
    "C720": "reference number provided by the upstream operator to a non-SME downstream operator (re-import, Art. 5(3)(a))",
    "C725": "reference number provided by the upstream operator to an SME downstream operator (re-import, Art. 5(3)(a))",
    "Y196": "exemption - export by a non-SME downstream operator (Art. 2(15b), 26(4))",
    "Y188": "exemption - export by an SME downstream operator (Art. 2(15b), 26(4))",
}

# words that show a harvest-legality document rather than a chain-of-custody
# certificate or a business licence
HARVEST_LEGALITY_HINTS = ("permit", "felling", "forest-right", "forest right",
                          "land-use", "land use", "transport", "harvest", "logging",
                          "cutting")

# --------------------------------------------------------------------------
# 1. Small helpers
# --------------------------------------------------------------------------
def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    s = str(v).strip().replace(",", "")
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _text(v) -> str:
    return str(v).strip() if v is not None else ""


def fmt_cn(d: str) -> str:
    return f"{d[:4]} {d[4:6]} {d[6:8]}" if len(d) == 8 else (
        f"{d[:4]} {d[4:6]}" if len(d) == 6 else d)


def _date(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s).strip()[:10])
    except ValueError:
        return None


def _first_month(s):
    """Earliest date in a 'YYYY-MM' / 'YYYY-MM-DD' / range string."""
    if not s:
        return None
    m = re.search(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(s))
    if not m:
        return None
    y = int(m.group(1))
    mo = int(m.group(2) or 1)
    d = int(m.group(3) or 1)
    try:
        return date(y, mo, d)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# 2. CN classification - Annex I wood entries (consolidated 18 Sep 2026)
# --------------------------------------------------------------------------
def classify(cn) -> dict:
    d = _digits(cn)
    r = {"cn": d, "group": None, "in_annex": False, "full": len(d) == 8,
         "eutr": False, "why": ""}
    if len(d) < 4:
        return r

    def match(codes):
        return any(c == d or c.startswith(d) or d.startswith(c) for c in codes)

    if d[:2] == "44" and 4401 <= int(d[:4]) <= 4421:
        r["group"] = "Wood - Chapter 44 (ex 4401 to ex 4421)"
        r["in_annex"] = True
    elif d[:2] == "47":
        r["group"] = "Pulp of wood (ex 47)"
        r["in_annex"] = True
    elif d[:2] == "48":
        r["group"] = "Paper and paperboard (ex 48)"
        r["in_annex"] = True
    elif match(SEAT_CODES):
        r["group"] = "Wooden seats (ex 9401 31 00, 9401 41 00, 9401 61 00, 9401 69 00, 9401 80 00, 9401 91 90)"
        r["in_annex"] = True
    elif match(FURNITURE_CODES):
        r["group"] = "Wooden furniture (ex 9403 30, 9403 40, 9403 50, 9403 60, 9403 91)"
        r["in_annex"] = True
    elif match(PREFAB_CODES):
        r["group"] = "Prefabricated buildings of wood (ex 9406 10 00)"
        r["in_annex"] = True

    if r["in_annex"]:
        if d[:4] in EUTR_HEADINGS or d[:2] in ("47", "48") or match(EUTR_FURNITURE):
            r["eutr"] = True
    return r


# --------------------------------------------------------------------------
# 3. Dates and scope
# --------------------------------------------------------------------------
def application_date(micro_small: bool, established, cls: dict) -> dict:
    """Art. 38(2) vs Art. 38(3): 30 Dec 2026, or 30 Jun 2027 if deferred."""
    out = {"date": APPLIES_FROM, "deferred": False, "eutr_exception": False,
           "basis": "Art. 38(2)"}
    if micro_small and established is not None and established <= ESTABLISHED_BY:
        if cls.get("eutr"):
            out["eutr_exception"] = True
            out["basis"] = "Art. 38(3); Reg. (EU) No 995/2010 Annex"
        else:
            out["date"] = DEFERRED_FROM
            out["deferred"] = True
            out["basis"] = "Art. 38(3)"
    return out


# --------------------------------------------------------------------------
# 4. Datum maths - public de-facto GCJ-02 / BD-09 formulas (diagnosis only)
# --------------------------------------------------------------------------
PI = 3.141592653589793
AXIS_A = 6378245.0
EE = 0.00669342162296594323
X_PI = 3.14159265358979324 * 3000.0 / 180.0
R_EARTH = 6371008.8


def out_of_china(lng: float, lat: float) -> bool:
    """True outside the mainland-China zone where the GCJ-02 shift applies."""
    return lng < 72.004 or lng > 137.8347 or lat < 0.8293 or lat > 55.8271


def _transform_lat(x: float, y: float) -> float:
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * PI) + 20.0 * math.sin(2.0 * x * PI)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * PI) + 40.0 * math.sin(y / 3.0 * PI)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * PI) + 320.0 * math.sin(y * PI / 30.0)) * 2.0 / 3.0
    return r


def _transform_lng(x: float, y: float) -> float:
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * PI) + 20.0 * math.sin(2.0 * x * PI)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * PI) + 40.0 * math.sin(x / 3.0 * PI)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * PI) + 300.0 * math.sin(x / 30.0 * PI)) * 2.0 / 3.0
    return r


def wgs84_to_gcj02(lng: float, lat: float):
    if out_of_china(lng, lat):
        return lng, lat
    d_lat = _transform_lat(lng - 105.0, lat - 35.0)
    d_lng = _transform_lng(lng - 105.0, lat - 35.0)
    rad_lat = lat / 180.0 * PI
    magic = math.sin(rad_lat)
    magic = 1 - EE * magic * magic
    sqrt_magic = math.sqrt(magic)
    d_lat = (d_lat * 180.0) / ((AXIS_A * (1 - EE)) / (magic * sqrt_magic) * PI)
    d_lng = (d_lng * 180.0) / (AXIS_A / sqrt_magic * math.cos(rad_lat) * PI)
    return lng + d_lng, lat + d_lat


def gcj02_to_wgs84(lng: float, lat: float):
    if out_of_china(lng, lat):
        return lng, lat
    w_lng, w_lat = lng, lat
    for _ in range(30):
        g_lng, g_lat = wgs84_to_gcj02(w_lng, w_lat)
        d_lng, d_lat = g_lng - lng, g_lat - lat
        w_lng -= d_lng
        w_lat -= d_lat
        if abs(d_lng) < 1e-11 and abs(d_lat) < 1e-11:
            break
    return w_lng, w_lat


def gcj02_to_bd09(lng: float, lat: float):
    z = math.sqrt(lng * lng + lat * lat) + 0.00002 * math.sin(lat * X_PI)
    t = math.atan2(lat, lng) + 0.000003 * math.cos(lng * X_PI)
    return z * math.cos(t) + 0.0065, z * math.sin(t) + 0.006


def bd09_to_gcj02(lng: float, lat: float):
    x, y = lng - 0.0065, lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * X_PI)
    t = math.atan2(y, x) - 0.000003 * math.cos(x * X_PI)
    g_lng, g_lat = z * math.cos(t), z * math.sin(t)
    for _ in range(20):
        b_lng, b_lat = gcj02_to_bd09(g_lng, g_lat)
        d_lng, d_lat = b_lng - lng, b_lat - lat
        g_lng -= d_lng
        g_lat -= d_lat
        if abs(d_lng) < 1e-12 and abs(d_lat) < 1e-12:
            break
    return g_lng, g_lat


def bd09_to_wgs84(lng: float, lat: float):
    g_lng, g_lat = bd09_to_gcj02(lng, lat)
    return gcj02_to_wgs84(g_lng, g_lat)


def wgs84_to_bd09(lng: float, lat: float):
    g_lng, g_lat = wgs84_to_gcj02(lng, lat)
    return gcj02_to_bd09(g_lng, g_lat)


def haversine(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    p1, p2 = lat1 * PI / 180.0, lat2 * PI / 180.0
    dp, dl = (lat2 - lat1) * PI / 180.0, (lng2 - lng1) * PI / 180.0
    s = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH * math.asin(min(1.0, math.sqrt(s)))


def bearing(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    p1, p2 = lat1 * PI / 180.0, lat2 * PI / 180.0
    dl = (lng2 - lng1) * PI / 180.0
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.atan2(y, x) * 180.0 / PI + 360.0) % 360.0


def m_per_deg(lat_deg: float) -> dict:
    p = lat_deg * PI / 180.0
    return {"lat": 111132.92 - 559.82 * math.cos(2 * p) + 1.175 * math.cos(4 * p),
            "lng": 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p) + 0.118 * math.cos(5 * p)}


def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


def _seg_cross(a, b, c, d):
    c1 = _cross(b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1])
    c2 = _cross(b[0] - a[0], b[1] - a[1], d[0] - a[0], d[1] - a[1])
    c3 = _cross(d[0] - c[0], d[1] - c[1], a[0] - c[0], a[1] - c[1])
    c4 = _cross(d[0] - c[0], d[1] - c[1], b[0] - c[0], b[1] - c[1])
    return ((c1 > 0 and c2 < 0) or (c1 < 0 and c2 > 0)) and ((c3 > 0 and c4 < 0) or (c3 < 0 and c4 > 0))


def polygon_area_ha(unique) -> float:
    """Planar shoelace area in hectares at the ring's mean latitude."""
    n = len(unique)
    if n < 3:
        return 0.0
    lat0 = sum(p["lat"] for p in unique) / n
    mpd = m_per_deg(lat0)
    lng0, la0 = unique[0]["lng"], unique[0]["lat"]
    pts = [((p["lng"] - lng0) * mpd["lng"], (p["lat"] - la0) * mpd["lat"]) for p in unique]
    total = 0.0
    for j in range(n):
        a, b = pts[j], pts[(j + 1) % n]
        total += a[0] * b[1] - b[0] * a[1]
    return abs(total) / 2.0 / 10000.0


def self_intersections(unique) -> list:
    n = len(unique)
    out = []
    if n < 4:
        return out
    lat0 = sum(p["lat"] for p in unique) / n
    mpd = m_per_deg(lat0)
    lng0, la0 = unique[0]["lng"], unique[0]["lat"]
    pts = [((p["lng"] - lng0) * mpd["lng"], (p["lat"] - la0) * mpd["lat"]) for p in unique]
    for i in range(n):
        i2 = (i + 1) % n
        for j in range(i + 1, n):
            j2 = (j + 1) % n
            if j == i or j == i2 or j2 == i:
                continue
            if _seg_cross(pts[i], pts[i2], pts[j], pts[j2]):
                out.append([i + 1, i2 + 1, j + 1, j2 + 1])
    return out


# --------------------------------------------------------------------------
# 5. Coordinate input: GeoJSON object or 'lat, lng' text
# --------------------------------------------------------------------------
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_PAIR_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:[,;\t]\s*|\s+)\s*(-?\d+(?:\.\d+)?)")


def _dec_places(v) -> int:
    if isinstance(v, bool):
        return 0
    if isinstance(v, Decimal):
        exp = v.as_tuple().exponent
        return 0 if not isinstance(exp, int) or exp >= 0 else -exp
    if isinstance(v, int):
        return 0
    if isinstance(v, float):
        s = repr(v)
        if "e" in s or "E" in s:
            s = ("%.12f" % v).rstrip("0").rstrip(".")
        return len(s.split(".")[1]) if "." in s else 0
    if isinstance(v, str):
        m = _NUM_RE.search(v)
        tok = m.group(0) if m else ""
        return len(tok.split(".")[1]) if "." in tok else 0
    return 0


def _vertex(lng, lat, dec_lng=None, dec_lat=None) -> dict:
    return {"lat": float(lat), "lng": float(lng),
            "dec_lat": dec_lat if dec_lat is not None else _dec_places(lat),
            "dec_lng": dec_lng if dec_lng is not None else _dec_places(lng)}


def _extract_geojson(obj, notes):
    node = obj
    if isinstance(node, dict) and node.get("type") == "FeatureCollection" and node.get("features"):
        notes.append("FeatureCollection: the first feature is checked.")
        node = node["features"][0]
    if isinstance(node, dict) and node.get("type") == "Feature":
        node = node.get("geometry")
    if not isinstance(node, dict):
        return None, None
    typ = node.get("type")
    coords = node.get("coordinates")
    if typ == "Point" and isinstance(coords, (list, tuple)) and len(coords) >= 2:
        return "point", [coords]
    if typ == "Polygon" and isinstance(coords, (list, tuple)) and coords and coords[0]:
        return "polygon", list(coords[0])
    if typ == "MultiPolygon" and isinstance(coords, (list, tuple)) and coords and coords[0] and coords[0][0]:
        notes.append("MultiPolygon: the first polygon is checked.")
        return "polygon", list(coords[0][0])
    return None, None


def parse_geometry(geom, order="latlng") -> dict:
    """Parse a GeoJSON geometry (Point/Polygon) or 'lat, lng' text (one point or
    one vertex per line).  GeoJSON coordinates are [longitude, latitude]."""
    res = {"ok": False, "kind": None, "vertices": [], "notes": [], "error": ""}
    if geom is None or geom == "":
        res["error"] = "no coordinate"
        return res
    notes = res["notes"]

    if isinstance(geom, dict):
        kind, pairs = _extract_geojson(geom, notes)
        if not pairs:
            res["error"] = "geometry type not recognised (use GeoJSON Point or Polygon)"
            return res
        verts = []
        for p in pairs:
            if not isinstance(p, (list, tuple)) or len(p) < 2:
                res["error"] = "coordinate pair unreadable"
                return res
            verts.append(_vertex(p[0], p[1], _dec_places(p[0]), _dec_places(p[1])))
        res.update(ok=True, kind=kind, vertices=verts)
        return res

    if isinstance(geom, (list, tuple)):
        pairs = []
        for p in geom:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                if order == "lnglat":
                    pairs.append((p[1], p[0], "lat", "lng"))
                else:
                    pairs.append((p[0], p[1], "lat", "lng"))
            else:
                res["error"] = "coordinate list unreadable"
                return res
        if not pairs:
            res["error"] = "no coordinate"
            return res
        verts = []
        for a, b, _, _ in pairs:
            if order == "lnglat":
                verts.append(_vertex(a, b))
            else:
                verts.append(_vertex(b, a))
        res.update(ok=True, kind="point" if len(verts) == 1 else "polygon", vertices=verts)
        return res

    text = str(geom).strip()
    found = []
    for m in _PAIR_RE.finditer(text):
        a, b = m.group(1), m.group(2)
        if order == "lnglat":
            lng, lat = float(a), float(b)
        else:
            lat, lng = float(a), float(b)
        found.append((lat, lng, a, b))
    if not found:
        res["error"] = "no coordinate pair found"
        return res
    # auto-correct order when a value above 90 can only be a longitude
    f_lat, f_lng = found[0][0], found[0][1]
    if order == "latlng" and abs(f_lat) > 90 and abs(f_lng) <= 90:
        found = [(lng, lat, b, a) for lat, lng, a, b in found]
        notes.append("The first number is above 90 - read longitude-first.")
    elif order == "lnglat" and abs(f_lng) <= 90 and abs(f_lat) > 90:
        found = [(lng, lat, b, a) for lat, lng, a, b in found]
        notes.append("The second number is above 90 - read latitude-first.")
    verts = []
    for lat, lng, lat_tok, lng_tok in found:
        verts.append(_vertex(lng, lat, _dec_places(lng_tok), _dec_places(lat_tok)))
    res.update(ok=True, kind="point" if len(verts) == 1 else "polygon", vertices=verts)
    return res


# --------------------------------------------------------------------------
# 6. Plot analysis (Art. 9(1)(d), Art. 2(28))
# --------------------------------------------------------------------------
SOURCE_MAP = {
    "gps": "wgs84", "gnss": "wgs84", "beidou": "wgs84", "rtk": "wgs84",
    "drone": "wgs84", "survey": "wgs84", "wgs84": "wgs84", "epsg:4326": "wgs84",
    "amap": "gcj02", "gaode": "gcj02", "高德": "gcj02", "tencent": "gcj02",
    "腾讯": "gcj02", "wechat": "gcj02", "微信": "gcj02", "gcj": "gcj02",
    "gcj-02": "gcj02", "gcj02": "gcj02",
    "baidu": "bd09", "百度": "bd09", "bd09": "bd09", "bd-09": "bd09",
    "screenshot": "map_file", "link": "map_file", "map_link": "map_file",
    "share_link": "map_file",
}


def normalize_source(src) -> str:
    s = _text(src).lower()
    if not s or s in ("unknown", "other", "?", "n/a", "none"):
        return "unknown"
    return SOURCE_MAP.get(s, "unknown")


def _compass(b: float) -> str:
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return dirs[int(round(((b % 360) + 360) % 360 / 45.0)) % 8]


def _same_vertex(a, b) -> bool:
    return abs(a["lat"] - b["lat"]) < 1e-9 and abs(a["lng"] - b["lng"]) < 1e-9


def _ring_centroid(verts) -> dict:
    pts = verts[:-1] if len(verts) > 1 and _same_vertex(verts[0], verts[-1]) else verts
    return {"lat": sum(p["lat"] for p in pts) / len(pts),
            "lng": sum(p["lng"] for p in pts) / len(pts)}


def analyze_plot(plot: dict, index: int) -> dict:
    """Analyse one plot; return {'info': {...}, 'findings': [(sev, id, title, ref), ...]}."""
    pid = _text(plot.get("id")) or ("P%d" % index)
    src = normalize_source(plot.get("source"))
    kind = _text(plot.get("kind")).lower() or "unknown"
    area_ha = _num(plot.get("area_ha"))
    geom = plot.get("geometry", plot.get("geolocation", plot.get("coordinates")))
    order = _text(plot.get("order")).lower() or "latlng"
    parsed = parse_geometry(geom, order)

    info = {"id": pid, "kind": kind, "source": src, "shape": None, "vertices": 0,
            "min_decimals": None, "centroid": None, "in_gcj02_zone": None,
            "to_wgs84_if_gcj_m": None, "to_wgs84_if_bd09_m": None,
            "declared_area_ha": area_ha, "computed_area_ha": None, "closed": None}
    out = []

    def add(sev, fid, title, ref):
        out.append((sev, "plot.%s.%s" % (pid, fid), "Plot %s: %s" % (pid, title), ref))

    if not parsed["ok"]:
        add("red", "geometry", "no readable coordinate (%s)" % parsed["error"], "Art. 9(1)(d)")
        return {"info": info, "findings": out}

    verts = parsed["vertices"]
    shape = parsed["kind"]
    info["shape"] = shape
    info["vertices"] = len(verts)

    # range
    in_range = all(-90 <= p["lat"] <= 90 and -180 <= p["lng"] <= 180 for p in verts)
    if not in_range:
        add("red", "range", "coordinate out of range - latitude must be -90..90 and longitude -180..180",
            "Art. 9(1)(d)")
        return {"info": info, "findings": out}

    # decimals (Art. 2(28): at least six decimal digits)
    worst = min(range(len(verts)), key=lambda i: min(verts[i]["dec_lat"], verts[i]["dec_lng"]))
    min_dec = min(min(v["dec_lat"], v["dec_lng"]) for v in verts)
    info["min_decimals"] = min_dec
    if min_dec < MIN_DECIMALS:
        add("red", "decimals",
            "fewer than six decimal digits (%d at vertex #%d) - Art. 2(28) requires at least six"
            % (min_dec, worst + 1), "Art. 2(28)")
    else:
        add("pass", "decimals", "%d decimal digits on every value (at least six)" % min_dec, "Art. 2(28)")

    # datum
    centroid = {"lat": verts[0]["lat"], "lng": verts[0]["lng"]} if shape == "point" else _ring_centroid(verts)
    info["centroid"] = [round(centroid["lng"], 6), round(centroid["lat"], 6)]
    in_china = not out_of_china(centroid["lng"], centroid["lat"])
    info["in_gcj02_zone"] = in_china
    if in_china:
        g_lng, g_lat = gcj02_to_wgs84(centroid["lng"], centroid["lat"])
        b_lng, b_lat = bd09_to_wgs84(centroid["lng"], centroid["lat"])
        d_gcj = haversine(centroid["lng"], centroid["lat"], g_lng, g_lat)
        d_bd = haversine(centroid["lng"], centroid["lat"], b_lng, b_lat)
        brg = bearing(centroid["lng"], centroid["lat"], g_lng, g_lat)
        info["to_wgs84_if_gcj_m"] = round(d_gcj, 1)
        info["to_wgs84_if_bd09_m"] = round(d_bd, 1)
        if src == "gcj02":
            add("red", "datum",
                "source is Amap / Tencent / WeChat (GCJ-02), not WGS84 - WGS84 point is about %d m away (bearing %d deg %s); re-request the supplier's WGS84 source file"
                % (round(d_gcj), round(brg), _compass(brg)), "Art. 9(1)(d); Art. 2(28)")
        elif src == "bd09":
            add("red", "datum",
                "source is Baidu Maps (BD-09), not WGS84 - WGS84 point is about %d m away; re-request the supplier's WGS84 source file"
                % round(d_bd), "Art. 9(1)(d); Art. 2(28)")
        elif src == "map_file":
            add("red", "datum",
                "a map share link or screenshot is not a WGS84 source file - ask for the GPS/BeiDou/RTK export (GeoJSON, GPX, KML, SHP or Excel)",
                "Art. 9(1)(d); Art. 2(28)")
        elif src == "wgs84":
            add("pass", "datum",
                "declared as a GPS / BeiDou / survey export (WGS84) inside the GCJ-02 zone - keep the original export file as evidence",
                "Art. 9(1)(d)")
        else:
            add("amber", "datum",
                "source not stated and the point is inside the GCJ-02 zone - if it came from Amap/Tencent/WeChat the true WGS84 plot is about %d m away, if Baidu about %d m; confirm it is a GPS/BeiDou export"
                % (round(d_gcj), round(d_bd)), "Art. 9(1)(d); Art. 2(28)")
    else:
        if src == "wgs84" or src == "unknown":
            add("pass", "datum", "outside the GCJ-02 zone - no datum shift applies", "Art. 9(1)(d)")
        else:
            add("pass", "datum",
                "outside the GCJ-02 zone - no datum shift applies, but the source is not a GNSS/GPS export; keep the source file",
                "Art. 9(1)(d)")

    # factory vs harvest plot
    if kind == "harvest_plot":
        add("pass", "kind", "confirmed as the harvest / planting plot", "Art. 9(1)(d); Art. 2(14)")
    elif kind in ("factory", "warehouse", "office", "mill", "plant", "showroom"):
        add("red", "kind",
            "this is the %s, not the harvest plot - a factory, warehouse or office is not a production place (Art. 9(1)(d), Art. 2(14)); ask for the plot where the wood was produced"
            % kind, "Art. 9(1)(d); Art. 2(14)")
    else:
        add("amber", "kind",
            "not confirmed as the harvest plot rather than the factory - get the supplier's written confirmation",
            "Art. 9(1)(d); Art. 2(14)")

    # point vs polygon and the 4 ha rule (Art. 2(28))
    if shape == "point":
        if area_ha is None:
            add("amber", "area",
                "plot area missing - the IS Area field is mandatory for a point and defaults to 4 ha when left blank; enter the area in hectares",
                "Art. 2(28); IS User Guide v3.0")
        elif area_ha <= 0:
            add("amber", "area", "area must be above zero (the IS minimum Area value is 0.0001 ha)",
                "Art. 2(28); IS User Guide v3.0")
        elif area_ha > FOUR_HA:
            add("red", "area",
                "plot is %s ha - over 4 ha, a single point is not enough: Art. 2(28) requires a polygon of the perimeter (all boundary vertices, first = last)"
                % _trim(area_ha), "Art. 2(28)")
        else:
            add("pass", "area",
                "single point for a plot of %s ha (4 ha or less) - the right format" % _trim(area_ha),
                "Art. 2(28)")
        return {"info": info, "findings": out}

    # polygon
    closed = len(verts) > 1 and _same_vertex(verts[0], verts[-1])
    info["closed"] = closed
    if not closed:
        add("red", "closure", "ring is not closed - repeat the first vertex as the last position (first = last)",
            "Art. 2(28); IS GeoJSON File Description")
    unique = verts[:-1] if closed else verts
    if len(unique) < 3 or (closed and len(verts) < 4):
        add("red", "ring", "too few positions for a polygon - at least three distinct vertices and a closed ring of four positions",
            "Art. 2(28)")
        return {"info": info, "findings": out}
    keys = [(int(p["lat"] * 1e6), int(p["lng"] * 1e6)) for p in unique]
    dups = []
    for i in range(len(keys)):
        j = (i + 1) % len(keys)
        if keys[i] == keys[j]:
            dups.append("#%d = #%d" % (i + 1, j + 1))
    if dups:
        add("red", "duplicate", "duplicate vertices after truncation to six decimals (%s) - remove the repeated point"
            % ", ".join(dups), "Art. 2(28); IS GeoJSON File Description")
    xs = self_intersections(unique)
    if xs:
        add("red", "self_intersect", "boundary lines cross (%s) - list the vertices in order around the boundary"
            % ", ".join("#%d-%d x #%d-%d" % tuple(x) for x in xs[:4]), "Art. 2(28)")
    area_calc = polygon_area_ha(unique)
    info["computed_area_ha"] = round(area_calc, 2)
    if closed and not dups and not xs and area_calc > 0:
        if area_calc > FOUR_HA:
            add("pass", "polygon",
                "valid polygon enclosing about %.2f ha (over 4 ha) - %d distinct vertices, closed, no crossing edges"
                % (area_calc, len(unique)), "Art. 2(28)")
        else:
            add("pass", "polygon",
                "valid polygon enclosing about %.2f ha (4 ha or less - a point would suffice, the polygon is accepted)"
                % area_calc, "Art. 2(28)")
        if area_ha is not None and area_ha > 0:
            diff = abs(area_calc - area_ha) / max(area_calc, area_ha)
            if diff > 0.10:
                add("amber", "area",
                    "declared area %s ha differs from the boundary (about %.2f ha) - check which is right before filing"
                    % (_trim(area_ha), area_calc), "Art. 2(28)")
    return {"info": info, "findings": out}


def _trim(n: float) -> str:
    v = round(float(n), 4)
    return ("%f" % v).rstrip("0").rstrip(".")


# --------------------------------------------------------------------------
# 7. The gate - scope + 10 Article 9 points + DDS/TARIC
# --------------------------------------------------------------------------
def expected_taric(scope: dict, dds: dict) -> str:
    if scope["out_reason"] == "produced_before":
        return "Y132"
    if scope["out_reason"] in ("second_hand", "waste"):
        return "Y133"
    if scope["out_reason"] in ("bamboo_rattan", "not_annex"):
        return "Y129"
    if scope["deferred"]:
        return "Y141"
    if dds.get("simplified_declaration"):
        return "C717"
    return "C716"


def gate(record: dict, cls: dict, scope: dict) -> dict:
    product = record.get("product") or {}
    production = record.get("production") or {}
    supplier = record.get("supplier") or {}
    dds = record.get("dds") or {}
    customs = record.get("customs") or {}
    findings = []
    counts = {"red": 0, "amber": 0, "pass": 0, "note": 0}
    plot_infos = []

    def add(no, fid, sev, title, ref):
        counts[sev] += 1
        findings.append({"no": no, "id": fid, "sev": sev, "title": title, "ref": ref})

    # ---- scope -----------------------------------------------------------
    cn = cls["cn"]
    if not cn:
        add(0, "scope.cn", "amber", "CN code missing - enter the full 8-digit CN code", "Annex I")
    elif cls["in_annex"] and cls["full"]:
        add(0, "scope.cn", "pass", "CN %s - %s - Annex I wood product" % (fmt_cn(cn), cls["group"]),
            "Annex I - Wood entries")
    elif cls["in_annex"] and not cls["full"]:
        add(0, "scope.cn", "amber", "CN %s - enter the full 8-digit CN code (%s)" % (cn, cls["group"]),
            "Annex I")
    elif len(cn) >= 4:
        add(0, "scope.cn", "note", "CN %s is not an Annex I wood product - out of scope" % fmt_cn(cn),
            "Annex I; TARIC Y129")
    else:
        add(0, "scope.cn", "amber", "CN %s - enter the full 8-digit CN code" % cn, "Annex I")

    if scope["flag_excluded"]:
        add(0, "scope.excluded", "note", scope["flag_excluded"][0] + " - out of scope",
            scope["flag_excluded"][1])
    if scope["produced_before"]:
        add(0, "scope.produced", "note",
            "produced before 29 June 2023 - outside EUDR (TARIC exemption Y132)", "Art. 1(2); Art. 38(1)")
    if not scope["in_scope"]:
        if scope["out_reason"] == "before_application":
            add(0, "scope.date", "note",
                "placing on the market %s is before the application date %s - out of scope"
                % (scope["placing"], scope["application"]), scope["basis"])
        elif scope["out_reason"] == "none":
            add(0, "scope.date", "pass",
                "placing on the market %s - in scope from %s (%s)" % (scope["placing"], scope["application"], scope["basis"]),
                scope["basis"])
    else:
        if scope["deferred"]:
            add(0, "scope.date", "note",
                "micro or small operator established by 31 December 2024 - application deferred to 30 June 2027 (%s); in scope from %s"
                % (scope["basis"], scope["application"]), scope["basis"])
        elif scope["eutr_exception"]:
            add(0, "scope.date", "note",
                "EUTR Annex product - the micro/small deferral to 30 June 2027 does not apply; in scope from 30 December 2026",
                scope["basis"])
        else:
            add(0, "scope.date", "pass",
                "placing on the market %s - on or after the application date %s (%s)"
                % (scope["placing"], scope["application"], scope["basis"]), scope["basis"])

    if not scope["in_scope"]:
        exp = expected_taric(scope, dds)
        add(12, "taric.code", "note",
            "if a customs declaration is lodged, enter TARIC document code %s (%s)" % (exp, TARIC_CODES[exp]),
            "DG TAXUD TARIC data, Rev. 1 (23 Sep 2026)")
        return {"findings": findings, "counts": counts, "plots": plot_infos, "verdict": "out",
                "verdict_label": "OUT OF SCOPE - " + scope["out_label"], "taric_expected": exp}

    # ---- Article 9 - item 1: description & CN ---------------------------
    desc = _text(product.get("description"))
    if desc:
        add(1, "a9.1", "pass", "Product description - %s" % desc, "Art. 9(1)(a)")
    else:
        add(1, "a9.1", "amber", "Product description (trade name and type) missing", "Art. 9(1)(a)")

    # ---- item 2: species ------------------------------------------------
    species = product.get("species") or []
    mixed = bool(product.get("mixed_fibre"))
    if not isinstance(species, list):
        species = []
    bad_names, missing_share = [], []
    for sp in species:
        if isinstance(sp, str):
            sp = {"common": sp}
        common = _text(sp.get("common") or sp.get("name"))
        sci = _text(sp.get("scientific") or sp.get("scientific_name"))
        label = common or sci or "(unnamed)"
        if not re.match(r"^[A-Z][A-Za-z\-]+ [a-z][a-z\-]+(?:\s+[a-z][a-z\-]+)?$", sci) or sci.lower() in ("spp.", "sp."):
            bad_names.append("%s (%s)" % (label, sci or "no scientific name"))
        if mixed and _num(sp.get("share")) is None:
            missing_share.append(label)
    if not species:
        add(2, "a9.2", "amber",
            "Species missing - the common name and full scientific name of every wood species", "Art. 9(1)(a)")
    elif bad_names:
        add(2, "a9.2", "amber",
            "Scientific name missing or not a full binomial for: %s - genera and trade names cannot go into the DDS"
            % "; ".join(bad_names), "Art. 9(1)(a)")
    else:
        add(2, "a9.2", "pass",
            "Species - %d with a common name and full scientific name" % len(species), "Art. 9(1)(a)")
    if species and mixed:
        shares = [_num(sp.get("share")) for sp in species if isinstance(sp, dict)]
        if missing_share:
            add(2, "a9.2.share", "amber",
                "Mixed-fibre product - fibre share missing for: %s; list each species with its share"
                % ", ".join(missing_share), "Art. 9(1)(a)")
        elif shares and all(s is not None for s in shares) and abs(sum(shares) - 1.0) > 0.02:
            add(2, "a9.2.share", "amber",
                "Species shares sum to %.2f - they should total 1.0" % sum(shares), "Art. 9(1)(a)")

    # ---- item 3: quantity ------------------------------------------------
    mass = _num(product.get("net_mass_kg"))
    pieces = _num(product.get("pieces"))
    if mass is not None and mass > 0:
        tail = " (%s pcs)" % _trim(pieces) if pieces else ""
        add(3, "a9.3", "pass", "Quantity - %s kg net mass%s" % ("{:,.0f}".format(mass), tail),
            "Art. 9(1)(b)")
    else:
        add(3, "a9.3", "amber",
            "Net mass (kg) missing - for imports the quantity is expressed in kilograms of net mass",
            "Art. 9(1)(b)")

    # ---- item 4: country / region of production ------------------------
    country = _text(production.get("country"))
    region = _text(production.get("region"))
    if country:
        place = country + (" (%s)" % region if region else "")
        add(4, "a9.4", "pass",
            "Country of production - %s" % place, "Art. 9(1)(c)")
        if country.lower() in HIGH_RISK:
            add(4, "a9.4.risk", "note",
                "High-risk country (IR (EU) 2025/1093) - Art. 13 simplified due diligence is not available; full risk assessment and mitigation (Art. 10, 11)",
                "Art. 10, 11, 13; IR (EU) 2025/1093")
    else:
        add(4, "a9.4", "amber",
            "Country of production missing - where the wood was harvested, not the province of the factory",
            "Art. 9(1)(c)")

    # ---- item 5: geolocation (one plot at a time) -----------------------
    plots = record.get("plots") or []
    if not isinstance(plots, list) or not plots:
        add(5, "a9.5", "amber",
            "No plot geolocation supplied - the harvest plot coordinates are needed for the DDS Production Place section",
            "Art. 9(1)(d); Art. 2(28)")
    else:
        for i, plot in enumerate(plots, 1):
            if not isinstance(plot, dict):
                plot = {"geometry": plot}
            res = analyze_plot(plot, i)
            plot_infos.append(res["info"])
            for sev, fid, title, ref in res["findings"]:
                add(5, fid, sev, title, ref)

    # ---- item 6: production / harvest date ------------------------------
    harvest = _text(production.get("harvest_date"))
    made = _text(production.get("product_date"))
    if harvest and made:
        add(6, "a9.6", "pass", "Dates - produced %s, harvested %s" % (made, harvest), "Art. 9(1)(d)")
    elif made or harvest:
        add(6, "a9.6", "amber",
            "Harvest date missing - Art. 9(1)(d) asks for the date or time range of production of the wood",
            "Art. 9(1)(d)")
    else:
        add(6, "a9.6", "amber",
            "Production and harvest dates missing - give the year/month or a time range", "Art. 9(1)(d)")

    # ---- item 7: supplier ------------------------------------------------
    s_name, s_addr, s_mail = _text(supplier.get("name")), _text(supplier.get("address")), _text(supplier.get("email"))
    miss = [k for k, v in (("name", s_name), ("postal address", s_addr), ("email", s_mail)) if not v]
    if not miss and "@" in s_mail:
        add(7, "a9.7", "pass", "Supplier - %s, with postal address and email" % s_name, "Art. 9(1)(e)")
    else:
        add(7, "a9.7", "amber",
            "Supplier details incomplete - missing: %s" % (", ".join(miss) or "valid email"),
            "Art. 9(1)(e)")

    # ---- item 8: upstream supply chain ----------------------------------
    upstream = record.get("upstream") or []
    if not isinstance(upstream, list):
        upstream = []
    if not upstream:
        add(8, "a9.8", "amber",
            "Upstream supply chain missing - name, postal address, email and country of harvest for each board mill, sawmill or forest",
            "Art. 9(1)(e), (d)")
    else:
        gaps = []
        for j, up in enumerate(upstream, 1):
            if not isinstance(up, dict):
                gaps.append("#%d" % j)
                continue
            fields = [k for k in ("name", "address", "email", "country") if not _text(up.get(k))]
            if fields:
                gaps.append("%s (%s)" % (_text(up.get("name")) or "#%d" % j, ", ".join(fields)))
        if gaps:
            add(8, "a9.8", "amber", "Upstream supplier details incomplete - %s" % "; ".join(gaps),
                "Art. 9(1)(e), (d)")
        else:
            add(8, "a9.8", "pass", "Upstream chain - %d supplier(s) with name, address, email and country"
                % len(upstream), "Art. 9(1)(e), (d)")

    # ---- item 9: legality documents -------------------------------------
    docs = record.get("legality_documents") or []
    if not isinstance(docs, list):
        docs = [docs] if docs else []
    docs = [_text(d) for d in docs if _text(d)]
    if not docs:
        add(9, "a9.9", "amber",
            "Legality documents missing - felling permit, forest-right or land-use certificate, timber transport note",
            "Art. 9(1)(h)")
    else:
        joined = " | ".join(docs).lower()
        if any(h in joined for h in HARVEST_LEGALITY_HINTS):
            add(9, "a9.9", "pass", "Legality documents - %d held (%s)" % (len(docs), "; ".join(docs)),
                "Art. 9(1)(h)")
        else:
            add(9, "a9.9", "amber",
                "No harvest-legality document among: %s - a chain-of-custody certificate or business licence is not by itself evidence of harvest legality; add the felling permit, forest-right / land-use certificate and timber transport note"
                % "; ".join(docs), "Art. 9(1)(h); Art. 2(40)")

    # ---- item 10: deforestation-free evidence ---------------------------
    ev = record.get("deforestation_free_evidence") or []
    if not isinstance(ev, list):
        ev = [ev] if ev else []
    ev = [_text(e) for e in ev if _text(e)]
    if record.get("deforestation_found"):
        add(10, "a9.10", "red",
            "Deforestation or forest degradation on the plot after 31 December 2020 - the plot disqualifies the consignment",
            "Art. 9(1)(d); Art. 3(a); Art. 2(13)")
    elif ev:
        add(10, "a9.10", "pass",
            "Deforestation-free evidence - %d item(s) held" % len(ev), "Art. 9(1)(g)")
    else:
        add(10, "a9.10", "amber",
            "No verifiable deforestation-free evidence - a statement that the wood is legal or from plantations is not evidence",
            "Art. 9(1)(g); Art. 2(13)")

    # ---- 11: due diligence statement ------------------------------------
    status = _text(dds.get("status")).lower() or "none"
    ref = _text(dds.get("reference"))
    simplified = bool(dds.get("simplified_declaration"))
    declaration_id = _text(dds.get("declaration_identifier"))
    if status != "available":
        add(11, "dds.status", "amber",
            "DDS is not AVAILABLE (status: %s) - the operator must not place the product on the market without a DDS submitted in the Information System"
            % status, "Art. 4(2), 4(4)(c)")
    elif simplified:
        if declaration_id:
            add(11, "dds.status", "pass",
                "Simplified declaration identifier %s held (micro or small primary operator, Art. 4a)" % declaration_id,
                "Art. 4a(2), 33")
        else:
            add(11, "dds.status", "amber",
                "Simplified declaration claimed but the declaration identifier is missing", "Art. 4a(2)")
    elif ref:
        add(11, "dds.status", "pass", "DDS AVAILABLE - reference %s" % ref, "Art. 4(2), 4(7)")
    else:
        add(11, "dds.status", "amber",
            "DDS marked AVAILABLE but the reference number is missing", "Art. 4(7), 26(4)")

    # ---- 12: TARIC document code C716 / C717 and the reference ---------
    exp = expected_taric(scope, dds)
    code = _text(customs.get("taric_document_code")).upper()
    lodged = bool(customs.get("declaration_lodged"))
    quoted = _text(customs.get("reference_quoted"))
    if code:
        if code == exp:
            add(12, "taric.code", "pass",
                "TARIC document code %s - %s" % (code, TARIC_CODES[code]),
                "Art. 26(4); DG TAXUD TARIC data, Rev. 1 (23 Sep 2026)")
        elif code in TARIC_CODES:
            add(12, "taric.code", "red",
                "TARIC document code %s is %s - for this consignment the code is %s (%s)"
                % (code, TARIC_CODES[code], exp, TARIC_CODES[exp]),
                "Art. 26(4); DG TAXUD TARIC data, Rev. 1 (23 Sep 2026)")
        else:
            add(12, "taric.code", "red",
                "Unknown TARIC document code '%s' - EUDR uses C716 (DDS reference number) or C717 (simplified declaration identifier), plus the exemption codes Y129, Y132, Y133, Y141"
                % code, "Art. 26(4); DG TAXUD TARIC data, Rev. 1 (23 Sep 2026)")
    else:
        if lodged:
            add(12, "taric.code", "amber",
                "Customs declaration lodged without TARIC document code %s - the reference must be with customs before release (Art. 26(4))"
                % exp, "Art. 26(4)")
        else:
            add(12, "taric.code", "note",
                "When the customs declaration is lodged, enter TARIC document code %s (%s)"
                % (exp, TARIC_CODES[exp]), "Art. 26(4); DG TAXUD TARIC data, Rev. 1 (23 Sep 2026)")
    if exp == "C716":
        if lodged and quoted and ref and quoted != ref:
            add(12, "taric.reference", "red",
                "Reference quoted to customs ('%s') does not match the AVAILABLE DDS reference ('%s')" % (quoted, ref),
                "Art. 26(4)")
        elif lodged and not quoted:
            add(12, "taric.reference", "amber",
                "The DDS reference number is not quoted in the customs declaration - enter it with TARIC code C716",
                "Art. 26(4)")
        elif lodged and quoted:
            add(12, "taric.reference", "pass",
                "DDS reference %s quoted in the customs declaration" % quoted, "Art. 26(4)")

    # ---- verdict ---------------------------------------------------------
    if counts["red"] > 0:
        verdict, label = "fail", "FAIL - FIX THE DEFECT BEFORE YOU FILE"
    elif counts["amber"] > 0:
        verdict, label = "hold", "HOLD - GAPS TO CLOSE BEFORE A DDS IS DRAFTED"
    else:
        verdict, label = "pass", "PASS - ARTICLE 9 FILE READY FOR A DDS"
    return {"findings": findings, "counts": counts, "plots": plot_infos,
            "verdict": verdict, "verdict_label": label, "taric_expected": exp}


# --------------------------------------------------------------------------
# 8. Run one consignment record
# --------------------------------------------------------------------------
EXCLUSION_FLAGS = (
    ("bamboo_or_rattan", "bamboo and rattan are outside Annex I"),  # footnote 4
    ("second_hand", "used and second-hand products are outside Annex I"),
    ("used", "used and second-hand products are outside Annex I"),
    ("waste", "waste and recovered products are outside Annex I"),
)


def run(record: dict) -> dict:
    if not isinstance(record, dict):
        raise ValueError("record must be a JSON object")
    product = record.get("product") or {}
    production = record.get("production") or {}
    cls = classify(product.get("cn"))

    placing = _date(record.get("placing_on_market"))
    if placing is None:
        raise ValueError("placing_on_market is required (YYYY-MM-DD)")
    micro = bool(record.get("micro_small_operator"))
    established = _date(record.get("established_on"))
    app = application_date(micro, established, cls)
    prod_date = _first_month(production.get("product_date"))
    produced_before = prod_date is not None and prod_date < PRODUCED_BEFORE

    flag_excluded = None
    for key, msg in EXCLUSION_FLAGS:
        if product.get(key):
            flag_excluded = (msg, "Annex I footnote 4" if key == "bamboo_or_rattan" else "Annex I")
            break

    out_reason = None
    if flag_excluded:
        out_reason = "bamboo_rattan" if "bamboo" in flag_excluded[0] else (
            "second_hand" if "second-hand" in flag_excluded[0] else "waste")
    elif cls["in_annex"] and produced_before:
        out_reason = "produced_before"
    elif cls["in_annex"] and placing < app["date"]:
        out_reason = "before_application"
    elif not cls["in_annex"] and len(cls["cn"]) >= 4:
        out_reason = "not_annex"

    in_scope = out_reason is None
    scope = {
        "in_scope": in_scope,
        "out_reason": out_reason,
        "flag_excluded": flag_excluded,
        "produced_before": produced_before,
        "placing": placing.isoformat(),
        "application": app["date"].isoformat(),
        "deferred": app["deferred"],
        "eutr_exception": app["eutr_exception"],
        "basis": app["basis"],
        "out_label": _out_label(out_reason, cls, app, placing),
    }

    g = gate(record, cls, scope)
    return {
        "tool": "eu-compliance-gates eudr",
        "checked_on": CHECKED_ON,
        "regulation": REGULATION,
        "operator": _text(record.get("operator")) or "(unnamed)",
        "cn": fmt_cn(cls["cn"]) if cls["cn"] else "",
        "cn_group": cls["group"],
        "in_scope": in_scope,
        "placing_on_market": placing.isoformat(),
        "application_date": app["date"].isoformat(),
        "deferred": app["deferred"],
        "verdict": g["verdict"],
        "verdict_label": g["verdict_label"],
        "counts": g["counts"],
        "findings": g["findings"],
        "gaps": [f["id"] for f in g["findings"] if f["sev"] in ("amber", "red")],
        "taric_expected": g["taric_expected"],
        "plots": g["plots"],
    }


def _out_label(reason, cls, app, placing) -> str:
    if reason == "bamboo_rattan":
        return "BAMBOO OR RATTAN (Annex I footnote 4)"
    if reason == "second_hand":
        return "USED OR SECOND-HAND PRODUCT"
    if reason == "waste":
        return "WASTE OR RECOVERED PRODUCT"
    if reason == "produced_before":
        return "PRODUCED BEFORE 29 JUNE 2023 (Art. 1(2))"
    if reason == "before_application":
        return "PLACED ON THE MARKET BEFORE %s" % app["date"].isoformat()
    if reason == "not_annex":
        return "NOT AN ANNEX I WOOD PRODUCT"
    return "OUT OF SCOPE"


# --------------------------------------------------------------------------
# 9. Text rendering
# --------------------------------------------------------------------------
MARKS = {"red": "FAIL ", "amber": "HOLD ", "pass": "PASS ", "note": "NOTE "}


def render(r: dict) -> str:
    out = []
    out.append("VERDICT  %s" % r["verdict_label"])
    head = "Operator  %s" % r["operator"]
    if r["cn"]:
        head += "  |  CN %s" % r["cn"]
    out.append(head + "  |  placing on the market %s" % r["placing_on_market"])
    if r["in_scope"]:
        out.append("Scope     Annex I wood product - in scope from %s (%s)"
                   % (r["application_date"], "Art. 38(3)" if r["deferred"] else "Art. 38(2)"))
    else:
        out.append("Scope     out of scope - %s" % r["verdict_label"].replace("OUT OF SCOPE - ", ""))
    out.append("Rule      %s - checked %s" % (r["regulation"], r["checked_on"]))
    out.append("")
    for f in r["findings"]:
        out.append("  [%s] %s   (%s)" % (MARKS[f["sev"]], f["title"], f["ref"]))
    c = r["counts"]
    out.append("")
    out.append("  %d PASS | %d HOLD | %d FAIL | %d NOTE" % (c["pass"], c["amber"], c["red"], c["note"]))
    if r["gaps"]:
        out.append("  Close these before filing: " + ", ".join(r["gaps"]))
    out.append("  Informational self-check only - not legal or customs advice, not a submission to the EUDR Information System.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="eudr-gate",
        description="EUDR wood gate: scope, Article 9 file and the China coordinate trap (Regulation (EU) 2023/1115).",
    )
    ap.add_argument("record", help="path to the consignment JSON record")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    try:
        with open(args.record, encoding="utf-8") as fh:
            record = json.load(fh, parse_float=Decimal)
        report = run(record)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print("input error: %s" % exc, file=sys.stderr)
        return 3
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else render(report))
    return {"pass": 0, "out": 0, "hold": 1, "fail": 2}[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
