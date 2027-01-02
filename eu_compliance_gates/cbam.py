#!/usr/bin/env python3
"""EU CBAM (50 t) vs UK CBAM (GBP 50,000, from 1 Jan 2027):
a small-import threshold and supplier-data gate.  Standard library only.

Rules checked against the primary texts on 2 January 2027:

  EU  Regulation (EU) 2023/956 (consolidated 20 Oct 2025, as amended by
      Reg. (EU) 2025/2083) - Art. 2a, 4, 5, 6(1), 7, 8, 20(1), 21, 22(1)-(2a);
      Annexes I, II, VII.  IR (EU) 2025/2546 (verification);
      IR (EU) 2025/2621 (default-value mark-ups).
  UK  Finance Act 2026 Part 5, Sch. 16-17; SI 2026/802, 2026/809, 2026/830,
      2026/995; HMRC CBAM rates for Q1 2027 (published 17 Dec 2026).

The two borders measure different things:
  EU  50 tonnes of NET MASS, all Annex I CN codes aggregated, per importer,
      per calendar year.  No de minimis for electricity or hydrogen (Art. 2a(4)).
  UK  GBP 50,000 of CUSTOMS VALUE, rolling 12-month look-back tested on the
      1st of each month, or a 30-day forward expectation (Sch. 17 para 2(2)).

UK origin split (draft Finance Bill legislation published 23 Nov 2026; HMRC
  guidance updated 9 Dec 2026; not yet enacted - retrospective to 1 Jan 2027
  once enacted): goods originating in the EU, EEA or Switzerland are not
  charged UK CBAM and are LEFT OUT of the GBP 50,000 registration test.
  Each import row may carry an optional "origin" field; values EU, EEA, CH
  (and the EEA states Iceland, Liechtenstein, Norway) are exempt.  A row
  without "origin", or with any other value (e.g. CN), counts towards the
  threshold.  Origin is the place of production under the UK's non-preferential
  rules of origin, not the port of shipment - goods merely moved through the
  EU still count.  Until the exemption is enacted, keep the origin evidence
  (certificate of origin, mill MTC) and the usual CBAM records.

Informational self-check only - not tax, customs or legal advice; not an
accredited CBAM verifier.

Usage:  python -m eu_compliance_gates.cbam examples/cbam/03_uk_alu_trigger_52k.json [--json]
        (or the console script:  cbam-gate examples/cbam/03_uk_alu_trigger_52k.json)
Exit:   0 = GREEN / out of scope, 1 = AMBER, 2 = RED, 3 = input error.
"""
from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
from datetime import date, timedelta

CHECKED_ON = "2027-01-02"
EU_THRESHOLD_T = 50.0            # Art. 2a(1), Annex VII - 50 tonnes of net mass
UK_THRESHOLD_GBP = 50000.0       # Finance Act 2026 Sch. 17 para 2(2)
UK_START = date(2027, 1, 1)      # UK CBAM applies to goods imported on/after this date
UK_REG_OPENS = date(2028, 1, 1)  # registration opens (SI 2026/830)

# Draft Finance Bill legislation, 23 Nov 2026: goods originating in the EU, EEA or
# Switzerland are not charged UK CBAM and are left out of the GBP 50,000 test.
UK_ORIGIN_EXEMPT = {"EU", "EU27", "EU-27", "EEA", "CH", "SWITZERLAND", "CHE",
                    "IS", "ISLAND", "ICELAND", "LI", "LIECHTENSTEIN", "NO", "NORWAY"}

SECTOR_LABEL = {
    "cement": "Cement", "iron_steel": "Iron & steel", "aluminium": "Aluminium",
    "fertilisers": "Fertilisers", "electricity": "Electricity", "hydrogen": "Hydrogen",
}
# Sectors where the EU charges indirect (electricity) emissions too (Art. 7(1), Annex II)
EU_INDIRECT_CHARGED = {"cement", "fertilisers", "electricity"}
# Sectors where the EU charges direct emissions only (Annex II) - do not ask for a power factor
EU_DIRECT_ONLY = {"iron_steel", "aluminium", "hydrogen"}

IRON73 = {"7301", "7302", "7303", "7304", "7305", "7306", "7307", "7308",
          "7309", "7310", "7311", "7318", "7326"}
ALU76 = {"7601", "7603", "7604", "7605", "7606", "7607", "7608", "7609",
         "7610", "7611", "7612", "7613", "7614", "7616"}
EXCL72 = {"72023000", "72025000", "72027000", "72028000", "72029100",
          "72029200", "72029300", "72029910", "72029930", "72029980"}


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def origin_exempt(origin) -> bool:
    """True if the goods originate in the EU, EEA or Switzerland.

    Draft Finance Bill legislation, 23 Nov 2026 (not yet enacted; retrospective to
    1 Jan 2027 once enacted): such goods are not charged UK CBAM and their value is
    left out of the GBP 50,000 registration test.  Origin = place of production under
    the UK's non-preferential rules of origin, not the port of shipment.
    """
    o = re.sub(r"\s+", " ", str(origin or "").strip()).upper()
    return o in UK_ORIGIN_EXEMPT


def _num(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("\u00a3", "").replace("$", "").replace("EUR", "")
    return float(s) if s else 0.0


def fmt_cn(d: str) -> str:
    return f"{d[:4]} {d[4:6]} {d[6:8]}" if len(d) == 8 else d


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


# --------------------------------------------------------------------------
# 1. CN classification - Annex I, Reg. (EU) 2023/956 (head-level rules);
#    UK Sch. 16 of the Finance Act 2026 = same sectors minus electricity.
# --------------------------------------------------------------------------
def classify(cn) -> dict:
    d = _digits(cn)
    r = {"cn": d, "sector": None, "in_eu": False, "in_uk": False,
         "excluded": False, "why": "", "full": len(d) == 8}
    if len(d) < 4:
        return r
    p2, p4, p6 = d[:2], d[:4], d[:6]
    full = len(d) >= 8
    s8 = d[:8] if full else ""

    def take(sector):
        r["sector"] = sector
        r["in_eu"] = True
        r["in_uk"] = sector != "electricity"      # electricity is EU-only
        return r

    def drop(why):
        r["excluded"] = True
        r["why"] = why
        return r

    if s8 == "25070080" or (not full and p6 == "250700" and len(d) >= 6):
        return take("cement")                      # only calcined kaolinic clays (ex 2507 00 80)
    if p4 == "2523":
        return take("cement")
    if p4 == "2716" and (not full or s8 == "27160000"):
        return take("electricity")
    if s8 == "28080000" or (not full and p6 == "280800" and len(d) >= 6):
        return take("fertilisers")
    if p4 in ("2814", "3102"):
        return take("fertilisers")
    if p4 == "3105":
        if (full and s8 == "31056000") or (not full and p6 == "310560"):
            return drop("3105 60 00 (phosphorus + potassium fertilisers) is excepted from Annex I")
        return take("fertilisers")
    if s8 == "28342100" or (not full and p6 == "283421" and len(d) >= 6):
        return take("fertilisers")
    if s8 == "26011200" or (not full and p6 == "260112" and len(d) >= 6):
        return take("iron_steel")
    if p2 == "72":
        if p4 == "7204":
            return drop("7204 ferrous waste and scrap is excepted from Annex I")
        if full and (s8[:5] == "72022" or s8 in EXCL72):
            return drop("this 7202 ferro-alloy is excepted from Annex I")
        return take("iron_steel")
    if p2 == "73":
        return take("iron_steel") if p4 in IRON73 else r
    if p2 == "76":
        return take("aluminium") if p4 in ALU76 else r
    if s8 == "28041000" or (not full and p6 == "280410" and len(d) >= 6):
        return take("hydrogen")
    return r


# --------------------------------------------------------------------------
# 2. Thresholds
# --------------------------------------------------------------------------
def eu_threshold(rows: list, year: int, tested: bool) -> dict:
    """EU: net mass of all Annex I codes, per importer, per calendar year (Art. 2a)."""
    out = {"tested": tested, "year": year, "net_mass_t": 0.0,
           "threshold_t": EU_THRESHOLD_T, "in_scope": None, "reason": "not_tested",
           "no_de_minimis": []}
    if not tested:
        return out
    mass = 0.0
    hits = 0
    always = []
    for row in rows:
        if row["market"] != "eu" or row["date"].year != year:
            continue
        c = classify(row["cn"])
        if not c["in_eu"]:
            continue
        hits += 1
        mass += row["net_mass_t"]
        if c["sector"] in ("electricity", "hydrogen") and c["sector"] not in always:
            always.append(c["sector"])
    out["net_mass_t"] = round(mass, 3)
    out["no_de_minimis"] = always
    if hits == 0:
        out["in_scope"] = False
        out["reason"] = "no_cbam_goods"
    elif always:                                    # Art. 2a(4): no exemption
        out["in_scope"] = True
        out["reason"] = "no_de_minimis"
    elif mass > EU_THRESHOLD_T:                     # 50.00 t exempt, 50.01 t in scope
        out["in_scope"] = True
        out["reason"] = "over_50"
    else:
        out["in_scope"] = False
        out["reason"] = "below_50"
    return out


def uk_register_by(trigger: date) -> date:
    """Register within 30 days of the trigger; the registry opens 1 Jan 2028 (SI 2026/830)."""
    return max(trigger + timedelta(days=30), UK_REG_OPENS + timedelta(days=30))


def uk_threshold(rows: list, tested: bool, as_of: date | None,
                 expect_next_30d_gbp: float, expect_next_30d_exempt_gbp: float = 0.0) -> dict:
    """UK: GBP 50,000 customs value - monthly rolling 12-month test + 30-day forward test.

    Goods originating in the EU, EEA or Switzerland (row["origin"] in UK_ORIGIN_EXEMPT)
    are left out of the GBP 50,000 registration value - draft Finance Bill legislation,
    23 Nov 2026 (not yet enacted; retrospective to 1 Jan 2027 once enacted).
    """
    fwd_gbp = max(0.0, expect_next_30d_gbp - expect_next_30d_exempt_gbp)
    out = {"tested": tested, "threshold_gbp": UK_THRESHOLD_GBP, "in_scope": None,
           "trigger_date": None, "basis": None, "value_gbp": None,
           "register_by": None, "forward_expected_gbp": expect_next_30d_gbp,
           "forward_exempt_gbp": expect_next_30d_exempt_gbp,
           "forward_counted_gbp": round(fwd_gbp, 2),
           "rolling_12m_latest": None, "exempt_value_gbp": 0.0, "exempt_rows": 0,
           "reason": None}
    if not tested:
        return out
    uk_all = sorted(((r["date"], r["customs_value_gbp"], classify(r["cn"])["sector"],
                      origin_exempt(r.get("origin")))
                     for r in rows
                     if r["market"] == "uk" and classify(r["cn"])["in_uk"]),
                    key=lambda x: x[0])
    # Drop any electricity-only rows: not a UK CBAM good (Sch. 16 has no electricity)
    uk_all = [r for r in uk_all if r[2] != "electricity"]
    if not uk_all:
        out["in_scope"] = False
        out["reason"] = "no_goods"
        return out
    out["exempt_value_gbp"] = round(sum(val for _d, val, _s, ex in uk_all if ex), 2)
    out["exempt_rows"] = sum(1 for _d, _v, _s, ex in uk_all if ex)
    uk_rows = [(d, val, s) for d, val, s, ex in uk_all if not ex]
    if not uk_rows:
        # Every UK CBAM line originates in the EU, EEA or Switzerland.
        out["in_scope"] = False
        out["reason"] = "origin_exempt"
        return out

    anchor = max(as_of or uk_rows[-1][0], uk_rows[-1][0])
    # Backward test: 1st of each month, look back over the preceding 12 months
    test = add_months(date(uk_rows[0][0].year, uk_rows[0][0].month, 1), 1)
    last = date(anchor.year, anchor.month, 1)
    back = None
    latest = None
    while test <= last:
        lo = add_months(test, -12)
        v = sum(val for d, val, _ in uk_rows if lo <= d < test)
        latest = {"date": test.isoformat(), "rolling_12m_gbp": round(v, 2)}
        if back is None and v >= UK_THRESHOLD_GBP:
            back = (test, v)
        test = add_months(test, 1)

    # Forward test: on any day, expect GBP 50,000 or more within the next 30 days
    # (after leaving out any expected EU/EEA/CH-origin value)
    fwd = None
    if fwd_gbp >= UK_THRESHOLD_GBP and as_of is not None:
        fwd = (as_of, fwd_gbp)

    hits = [h for h in (back, fwd) if h]
    out["rolling_12m_latest"] = latest
    if not hits:
        out["in_scope"] = False
        out["reason"] = "below_50"
        return out
    trig, val = min(hits, key=lambda h: h[0])
    out["in_scope"] = True
    out["reason"] = "over_50"
    out["trigger_date"] = trig.isoformat()
    out["value_gbp"] = round(val, 2)
    out["basis"] = "forward" if fwd and trig == fwd[0] else "backward"
    out["register_by"] = uk_register_by(trig).isoformat()
    return out


# --------------------------------------------------------------------------
# 3. Ten-point supplier-data gate + EU authorised declarant flag
# --------------------------------------------------------------------------
def _tri(v) -> str:
    return v if v in ("yes", "no") else "unsure"


def gate(sector: str, cn: str, eu: dict, uk: dict, supplier: dict,
         authorised: str, dest: str) -> dict:
    want_eu = dest in ("eu", "both")
    want_uk = dest in ("uk", "both")
    scope_eu = bool(eu["in_scope"]) if want_eu else False
    scope_uk = bool(uk["in_scope"]) if want_uk else False
    scored = scope_eu or scope_uk          # evidence points 4-10 are scored only in scope

    sd = {k: _tri(supplier.get(k)) for k in
          ("direct", "indirect", "precursor", "precursor_mass", "verified", "operator")}
    findings = []
    counts = {"red": 0, "amber": 0, "pass": 0, "note": 0}

    def add(no, fid, sev, title, ref):
        counts[sev] += 1
        findings.append({"no": no, "id": fid, "sev": sev, "title": title, "ref": ref})

    # 0 - EU authorised CBAM declarant (Art. 4, 5) - only where EU goods are in scope
    if want_eu and scope_eu:
        if authorised == "no":
            add(0, "authorised", "red",
                "Not an authorised CBAM declarant - Annex I goods may be imported into the EU only by one (Art. 4)",
                "Art. 4, 5")
        elif authorised == "yes":
            add(0, "authorised", "pass",
                "Authorised CBAM declarant (EU) - status confirmed", "Art. 4, 5")
        else:
            add(0, "authorised", "amber",
                "Authorised CBAM declarant status not confirmed (EU)", "Art. 4, 5")

    # 1 - CN code
    sec = SECTOR_LABEL.get(sector, sector)
    if not sector:
        cl = classify(cn)
        if cl["excluded"]:
            add(1, "cn", "note", f"CN {fmt_cn(cn)} is excepted from Annex I - no CBAM due ({cl['why']})",
                "Reg. (EU) 2023/956 Annex I")
        else:
            add(1, "cn", "note", f"CN {fmt_cn(cn)} is not a CBAM good - no CBAM due",
                "Reg. (EU) 2023/956 Annex I")
    elif len(_digits(cn)) < 8:
        add(1, "cn", "amber", f"CN {cn} - enter the full 8-digit CN code", "Annex I")
    elif sector == "electricity" and want_uk and not want_eu:
        add(1, "cn", "note", "Electricity (2716 00 00) is an EU CBAM good only - not a UK CBAM good",
            "Finance Act 2026 Sch. 16")
    else:
        add(1, "cn", "pass", f"CN {fmt_cn(cn)} - {sec} - Annex I good", "Annex I")

    # 2 - EU 50 t
    if not want_eu:
        add(2, "eu_threshold", "note", "UK only - the EU 50-tonne threshold is not assessed", "Art. 2a")
    elif not sector:
        add(2, "eu_threshold", "note", "Not applicable - this CN code is not an EU CBAM good", "Art. 2a")
    elif eu["reason"] == "no_de_minimis":
        add(2, "eu_threshold", "pass",
            f"No 50-tonne exemption for {sec.lower()} - in scope at any volume", "Art. 2a(4)")
    elif eu["in_scope"]:
        add(2, "eu_threshold", "pass",
            f"Over 50 tonnes - {eu['net_mass_t']:,.2f} t of {eu['year']} net mass in scope; the whole year counts",
            "Art. 2a(1)-(2), Annex VII")
    else:
        add(2, "eu_threshold", "note",
            f"Below 50 tonnes - EU de minimis exemption applies ({eu['net_mass_t']:,.2f} t of 50 t in {eu['year']})",
            "Art. 2a(1)")

    # 3 - UK GBP 50,000
    if not want_uk:
        add(3, "uk_threshold", "note", "EU only - the UK GBP 50,000 threshold is not assessed",
            "Sch. 17 para 2(2)")
    elif sector == "electricity":
        add(3, "uk_threshold", "note", "Electricity is not a UK CBAM good - no UK threshold test",
            "Finance Act 2026 Sch. 16")
    elif uk["in_scope"]:
        ex = (f"; GBP {uk['exempt_value_gbp']:,.0f} of EU/EEA/CH-origin goods left out of the threshold"
              if uk.get("exempt_value_gbp") else "")
        add(3, "uk_threshold", "pass",
            f"Over GBP 50,000 - UK registration triggered {uk['trigger_date']} "
            f"(GBP {uk['value_gbp']:,.0f}, {uk['basis']} test){ex}; register by {uk['register_by']}",
            "Sch. 17 para 2(2); SI 2026/830")
    elif uk.get("reason") == "origin_exempt":
        add(3, "uk_threshold", "note",
            f"Below GBP 50,000 - GBP {uk['exempt_value_gbp']:,.0f} of EU/EEA/CH-origin goods left out of the UK threshold "
            f"(draft legislation, 23 Nov 2026; not yet enacted - retrospective to 1 Jan 2027 once enacted)",
            "Sch. 17 para 2(2); draft Finance Bill legislation 23 Nov 2026")
    elif uk["rolling_12m_latest"]:
        lt = uk["rolling_12m_latest"]
        ex = (f"; GBP {uk['exempt_value_gbp']:,.0f} of EU/EEA/CH-origin goods left out"
              if uk.get("exempt_value_gbp") else "")
        add(3, "uk_threshold", "note",
            f"Below GBP 50,000 - no UK trigger yet (rolling 12m GBP {lt['rolling_12m_gbp']:,.0f} at {lt['date']}{ex}); re-test on the 1st of each month",
            "Sch. 17 para 2(2)")
    else:
        add(3, "uk_threshold", "note", "Below GBP 50,000 - no UK registration trigger yet",
            "Sch. 17 para 2(2)")

    # 4-10 - evidence points, scored only when in scope
    def out_note(no, fid, name, ref):
        add(no, fid, "note", f"{name} - not scored (out of scope)", ref)

    # 4 direct
    if not scored:
        out_note(4, "direct", "Direct emissions", "Art. 3(21), 7(2)(a)")
    elif sd["direct"] == "no" and sd["verified"] == "yes":
        add(4, "direct", "red",
            "Contradiction - a verified report cannot exist without the operator's direct emissions",
            "Art. 8, Annex VI")
    elif sd["direct"] == "yes":
        add(4, "direct", "pass",
            "Direct emissions - installation operator's own figure held", "Art. 7(2)(a), Annex IV")
    elif sd["direct"] == "no":
        add(4, "direct", "amber",
            "No operator direct-emissions figure - default values will apply", "Art. 7(2)(b)")
    else:
        add(4, "direct", "amber",
            "Direct emissions not confirmed - confirm the figure is the operator's own", "Art. 7(2)(a)")

    # 5 indirect - only where charged
    if not scored:
        out_note(5, "indirect", "Indirect emissions", "Art. 7(1), Annex II")
    elif sector == "electricity":
        add(5, "indirect", "note",
            "Imported electricity - direct and indirect emissions are determined together", "Art. 7(3)")
    elif sector in EU_DIRECT_ONLY:
        add(5, "indirect", "note",
            f"Indirect (electricity) emissions are not counted for {sec.lower()} - Annex II (direct only)",
            "Art. 7(1), Annex II")
    elif not want_eu:
        add(5, "indirect", "note",
            "UK CBAM charges direct emissions only - indirect emissions are not charged", "UK policy summary")
    elif sd["indirect"] == "yes":
        add(5, "indirect", "pass",
            f"Indirect emissions held - the EU charges direct + indirect for {sec.lower()}", "Art. 7(4)")
    else:
        add(5, "indirect", "amber",
            f"Indirect emissions missing - the EU charges direct + indirect for {sec.lower()}", "Art. 7(4)")

    # 6 precursors
    if not scored:
        out_note(6, "precursor", "Precursors", "Art. 3(22), Annex IV")
    elif sector == "electricity":
        add(6, "precursor", "note", "Electricity - no precursor list", "Annex IV")
    elif sd["precursor"] == "yes":
        add(6, "precursor", "pass",
            "Precursors included - upstream goods and their emissions are in the figure", "Art. 3(22)")
    else:
        add(6, "precursor", "amber",
            "Precursors missing or not confirmed - upstream goods are not in the figure", "Art. 3(22), Annex IV")

    # 7 verified report
    if not scored:
        out_note(7, "verified", "Verified 2026 report", "Art. 8, Annex VI")
    elif sd["verified"] == "yes":
        add(7, "verified", "pass",
            "Verified 2026 emissions report - accredited verifier", "Art. 8, Annex VI; IR 2025/2546")
    else:
        add(7, "verified", "amber",
            "No accredited verification for 2026 - you will declare on default values", "Art. 8")

    # 8 precursor mass (t/t)
    if not scored:
        out_note(8, "precursor_mass", "Precursor mass", "Annex IV points 2-3")
    elif sector == "electricity":
        add(8, "precursor_mass", "note", "Electricity - no precursor mass to state", "Annex IV")
    elif sd["precursor"] == "no":
        add(8, "precursor_mass", "amber",
            "Precursor mass not received - ask for tonnes per tonne of good", "Annex IV points 2-3")
    elif sd["precursor_mass"] == "yes":
        add(8, "precursor_mass", "pass",
            "Precursor mass stated - tonnes per tonne of good", "Annex IV points 2-3")
    else:
        add(8, "precursor_mass", "amber",
            "Precursor mass missing - a CO2e number without tonnes cannot be reconciled", "Annex IV points 2-3")

    # 9 default-value mark-up
    if not scored:
        out_note(9, "markup", "Default-value mark-up", "IR 2025/2621 Annex I")
    elif sd["verified"] == "yes":
        add(9, "markup", "pass",
            "Actual-value route - the default-value mark-up is avoided", "Art. 7(2)(a)")
    else:
        add(9, "markup", "amber",
            "Default values would apply - EU mark-up 10% (2026) > 20% (2027) > 30% (2028+); UK +10% (fertiliser 0%)",
            "IR 2025/2621 Annex I; UK Default Values notice")

    # 10 operator identity, route, monitoring plan
    if not scored:
        out_note(10, "operator", "Operator identity & monitoring plan", "Art. 7(5), Annex V")
    elif sd["operator"] == "yes":
        add(10, "operator", "pass",
            "Operator identity, production route and monitoring plan held", "Art. 7(5), Annex V")
    else:
        add(10, "operator", "amber",
            "Operator identity / production route records incomplete - ask the installation operator, not the trader",
            "Annex V; IR 2025/2547")

    # verdict
    if not scored:
        verdict = "out"
        if not sector:
            verdict_label = ("OUT OF SCOPE - EXCEPTED GOOD" if classify(cn)["excluded"]
                             else "OUT OF SCOPE - NOT A CBAM GOOD")
        elif want_uk and not want_eu and sector == "electricity":
            verdict_label = "OUT OF SCOPE - NOT A UK CBAM GOOD"
        elif want_eu and want_uk:
            verdict_label = "OUT OF SCOPE - BELOW BOTH THRESHOLDS"
        elif want_eu:
            verdict_label = "OUT OF SCOPE - BELOW 50 TONNES"
        elif uk.get("reason") == "origin_exempt":
            verdict_label = "OUT OF SCOPE - BELOW GBP 50,000 (EU/EEA/CH ORIGIN LEFT OUT)"
        else:
            verdict_label = "OUT OF SCOPE - BELOW GBP 50,000"
    elif counts["red"] > 0:
        verdict, verdict_label = "red", "RED - FIX BEFORE YOU IMPORT OR FILE"
    elif counts["amber"] > 0:
        verdict, verdict_label = "amber", "AMBER - GAPS TO CLOSE"
    else:
        verdict, verdict_label = "green", "GREEN - EVIDENCE READY"

    gaps = [f["id"] for f in findings if f["sev"] in ("red", "amber") and f["id"] in
            ("direct", "indirect", "precursor", "precursor_mass", "verified", "operator")]
    return {"verdict": verdict, "verdict_label": verdict_label, "counts": counts,
            "findings": findings, "gaps": gaps}


# --------------------------------------------------------------------------
# 4. Run one importer record
# --------------------------------------------------------------------------
def run(record: dict) -> dict:
    dest = record.get("destination", "eu")
    if dest not in ("eu", "uk", "both"):
        raise ValueError("destination must be 'eu', 'uk' or 'both'")
    imports = []
    for row in record.get("imports", []):
        imports.append({
            "date": date.fromisoformat(row["date"]),
            "cn": _digits(row["cn"]),
            "market": row.get("market", "eu"),
            "net_mass_t": _num(row.get("net_mass_t")),
            "customs_value_gbp": _num(row.get("customs_value_gbp")),
            "origin": row.get("origin"),
        })
    year = int(record.get("eu_year") or (max(i["date"].year for i in imports) if imports else 2026))
    as_of = date.fromisoformat(record["as_of"]) if record.get("as_of") else None

    want_eu = dest in ("eu", "both")
    want_uk = dest in ("uk", "both")
    eu = eu_threshold(imports, year, want_eu)
    uk = uk_threshold(imports, want_uk, as_of, _num(record.get("expect_next_30d_gbp")),
                      _num(record.get("expect_next_30d_exempt_gbp")))

    # primary CN: the largest line in scope (mass for EU, value for UK), or an explicit override
    primary = _digits(record.get("primary_cn") or "")
    if not primary:
        def weight(r):
            c = classify(r["cn"])
            if want_eu and c["in_eu"] and r["market"] == "eu" and r["date"].year == year and eu["in_scope"]:
                return r["net_mass_t"] + r["customs_value_gbp"] / 1e6
            if want_uk and c["in_uk"] and r["market"] == "uk" and uk["in_scope"]:
                return r["customs_value_gbp"] / 1e3
            return -1.0
        if imports:
            primary = max(imports, key=weight)["cn"]
    cls = classify(primary)

    authorised = record.get("authorised_cbam_declarant", "unsure")
    g = gate(cls["sector"] or "", primary, eu, uk, record.get("supplier_data", {}),
             authorised, dest)

    return {
        "tool": "eu-compliance-gates cbam", "checked_on": CHECKED_ON,
        "importer": record.get("importer", "(unnamed)"),
        "destination": dest, "as_of": as_of.isoformat() if as_of else None,
        "primary_cn": {"cn": fmt_cn(primary), "sector": cls["sector"],
                       "label": SECTOR_LABEL.get(cls["sector"] or "", "")},
        "eu": eu, "uk": uk,
        "verdict": g["verdict"], "verdict_label": g["verdict_label"],
        "counts": g["counts"], "findings": g["findings"], "gaps": g["gaps"],
    }


# --------------------------------------------------------------------------
# 5. Text rendering
# --------------------------------------------------------------------------
MARKS = {"red": "RED ", "amber": "AMBER", "pass": "PASS ", "note": "NOTE "}


def render(r: dict) -> str:
    out = []
    out.append(f"VERDICT  {r['verdict_label']}")
    out.append(f"Importer  {r['importer']}  |  destination {r['destination'].upper()}"
               + (f"  |  as of {r['as_of']}" if r["as_of"] else ""))
    pc = r["primary_cn"]
    if pc["sector"]:
        tail = " - largest line; the gate is per good" if r["verdict"] != "out" else ""
        out.append(f"Primary   CN {pc['cn']} - {pc['label']}{tail}")
    out.append("")
    eu = r["eu"]
    if not eu["tested"]:
        out.append("  EU 50 t    not a destination")
    elif eu["reason"] == "no_de_minimis":
        out.append(f"  EU 50 t    no de minimis for {', '.join(eu['no_de_minimis'])} - in scope at any volume (Art. 2a(4))")
    elif eu["in_scope"]:
        out.append(f"  EU 50 t    {eu['net_mass_t']:,.2f} t of {eu['year']} net mass > 50 t -> IN SCOPE, whole year (Art. 2a)")
    else:
        out.append(f"  EU 50 t    {eu['net_mass_t']:,.2f} t of {eu['year']} net mass <= 50 t -> exempt (Art. 2a(1))")
    uk = r["uk"]
    if not uk["tested"]:
        out.append("  UK GBP 50k not a destination")
    elif uk["in_scope"]:
        ex = f" (GBP {uk['exempt_value_gbp']:,.0f} EU/EEA/CH-origin left out)" if uk.get("exempt_value_gbp") else ""
        out.append(f"  UK GBP 50k trigger {uk['trigger_date']} - GBP {uk['value_gbp']:,.0f} ({uk['basis']} test){ex} >= GBP 50,000"
                   f" -> register by {uk['register_by']} (Sch. 17 para 2(2))")
    elif uk.get("reason") == "origin_exempt":
        out.append(f"  UK GBP 50k below GBP 50,000 - GBP {uk['exempt_value_gbp']:,.0f} of EU/EEA/CH-origin goods left out"
                   " (draft legislation, 23 Nov 2026) -> no registration trigger; keep origin evidence")
    else:
        lt = uk.get("rolling_12m_latest")
        tail = f" - rolling 12m GBP {lt['rolling_12m_gbp']:,.0f} at {lt['date']}" if lt else ""
        ex = f" (GBP {uk['exempt_value_gbp']:,.0f} EU/EEA/CH-origin left out)" if uk.get("exempt_value_gbp") else ""
        out.append(f"  UK GBP 50k below GBP 50,000{tail}{ex} -> no trigger; re-test on the 1st of each month")
    out.append("  Notes      EU: 50 t = net mass, all CN codes, per calendar year, no de minimis for electricity or hydrogen"
               "  |  UK: GBP = customs value, 12-month rolling + 30-day forward test; records 6 years from 1 Jan 2027 (SI 2026/802)")
    out.append("")
    for f in r["findings"]:
        out.append(f"  [{MARKS[f['sev']]}] {f['title']}   ({f['ref']})")
    c = r["counts"]
    out.append("")
    out.append(f"  {c['pass']} PASS | {c['amber']} AMBER | {c['red']} RED | {c['note']} NOTE")
    if r["gaps"]:
        out.append("  Ask the supplier: " + ", ".join(r["gaps"]))
    out.append("  Not tax, customs or legal advice; not an accredited CBAM verifier.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="EU 50 t / UK GBP 50,000 CBAM threshold and supplier-data gate")
    ap.add_argument("record", help="path to the importer JSON record")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    try:
        with open(args.record, encoding="utf-8") as fh:
            record = json.load(fh)
        report = run(record)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"input error: {exc}", file=sys.stderr)
        return 3
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else render(report))
    return {"green": 0, "out": 0, "amber": 1, "red": 2}[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
