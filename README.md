# eu-compliance-gates

Three dependency-free command-line gates — **3 of 3 gates** (`machinery-2813`, `cbam`, `eudr`) — for the paperwork that sits in front of an EU/UK import. Feed each one the documents you already have — a supplier's EU declaration of conformity, an import ledger, or one consignment of wood — and get a short, deterministic answer with the exact provision behind it.

Python standard library only (3.9+). No network calls. No install needed to run from a clone.

| Gate | Question it answers | Instrument it reads | Rules / data as of |
| --- | --- | --- | --- |
| **`machinery-2813`** | Does each harmonised standard cited on an EU declaration of conformity confer a presumption of conformity under the Machinery Regulation — or is it *restricted* for named EHSR points, or *not listed* at all? | Commission Implementing Decision (EU) 2026/2813, OJ L, 2026/2813, 31.12.2026 (applies from 20 January 2027); Regulation (EU) 2023/1230 | 31 Dec 2026 |
| **`cbam`** | Is an importer over the **EU 50-tonne** or **UK GBP 50,000** CBAM threshold — and does the supplier evidence cover the ten points a declaration needs? | Regulation (EU) 2023/956 as amended (Art. 2a, 4–8, 20–22; Annexes I, II, IV, VI, VII); IR (EU) 2025/2546, 2025/2621; UK Finance Act 2026 Part 5, Sch. 16–17; SI 2026/802, 2026/809, 2026/830, 2026/995; HMRC CBAM rates Q1 2027 (17 Dec 2026) | 31 Dec 2026 |
| **`eudr`** | Is this wood product in Annex I and inside the EUDR application date — and does the Article 9 file hold: WGS84 coordinates with six decimal digits from the right datum (not a GCJ-02 / BD-09 map pin), a point for ≤ 4 ha or a closed polygon above it, the ten Article 9 points, an AVAILABLE DDS and TARIC code C716 / C717? | Regulation (EU) 2023/1115 (EUDR) as amended — Annex I wood entries, Art. 1(2), 2(14), 2(28), 3, 4, 4a, 9, 26(4), 38; IR (EU) 2025/1093 (country risk); EUDR Information System User Guide v3.0 (16 Sep 2026); GeoJSON File Description (17 Aug 2026); DG TAXUD TARIC data Rev. 1 (23 Sep 2026) | 1 Jan 2027 |

> All three tools are informational self-checks. They are **not** legal, tax or customs advice, **not** a conformity assessment, **not** an accredited CBAM verification and **not** a submission to the EUDR Information System.

---

## Quick start

```bash
git clone https://github.com/rosybloom-studio/eu-compliance-gates.git
cd eu-compliance-gates        # nothing to install: standard library only

# 1) Machinery Regulation harmonised-standards gate
python -m eu_compliance_gates machinery-2813 "EN ISO 12100:2010" "EN 280-1:2022"
python -m eu_compliance_gates machinery-2813 --file examples/machinery-2813/02_mewp_restricted.txt

# 2) EU / UK CBAM threshold + supplier-data gate
python -m eu_compliance_gates cbam examples/cbam/03_uk_alu_trigger_52k.json
python -m eu_compliance_gates cbam examples/cbam/01_eu_steel_310t_unauthorised.json --json

# 3) EUDR wood gate (Regulation (EU) 2023/1115)
python -m eu_compliance_gates eudr examples/eudr/02_amap_factory_pin_fail.json
python -m eu_compliance_gates eudr examples/eudr/03_gps_polygon_guangxi_pass.json --json
```

Or install it and use the three console scripts:

```bash
pip install .            # or: pip install -e .
machinery-2813-gate "EN 1570-1:2024"
cbam-gate examples/cbam/02_eu_alu_31t_below_50.json
eudr-gate examples/eudr/01_sideboard_foshan_hold.json
```

Each gate also runs on its own:

```bash
python -m eu_compliance_gates.machinery_2813 "EN 280-1:2022"
python -m eu_compliance_gates.cbam examples/cbam/04_both_cement_4000t.json
python -m eu_compliance_gates.eudr_gate examples/eudr/01_sideboard_foshan_hold.json
```

---

## Gate 1 — `machinery-2813`

**What it checks.** Commission Implementing Decision (EU) 2026/2813 publishes the harmonised standards for machinery drafted in support of Regulation (EU) 2023/1230. Its Annex lists **793 references**: 1 A-type, 93 B-type, 699 C-type. Of the 792 numbered references, **553 of 792 (69.8%) carry a restriction** — a paragraph saying the standard *does not confer a presumption of conformity* for named essential health and safety requirements (EHSR) of Annex III. The reference stays listed; this is not a withdrawal.

Given the standards cited in a supplier's EU declaration of conformity (or the declaration text itself), the gate returns one verdict per citation:

| Verdict | Meaning |
| --- | --- |
| `unrestricted` | Listed in the Annex without a restriction. |
| `restricted` | Listed, but for the EHSR points shown the standard does not confer a presumption of conformity — evidence those points elsewhere (risk assessment / technical file). |
| `not_listed` | No reference for Regulation (EU) 2023/1230 is published — under Article 20(1) an unlisted standard gives no presumption of conformity. |

For a restricted reference it prints the Annex III points with their official titles (`--explain` adds one line per point on what evidence to look for). It also flags:

- **general-principles restriction** (self-evolving behaviour with varying autonomy; assemblies of machinery controlled as an integral whole) — 120 references, two of them for that alone: EN IEC 60204-11:2019, EN ISO 28881:2022;
- **withdrawal dates** printed in the Annex — 59 references (7 March 2028 ×37, 13 September 2027 ×11, 20 July 2028 ×9, 7 September 2028 ×2);
- **designations listed twice** (four pairs) — only a HOLD-driving ambiguity when the two rows disagree; cite the amendment reference exactly as printed to say which row you rely on;
- **suggested current editions** where a citation is not listed (e.g. `EN ISO 13849-1:2015` → `EN ISO 13849-1:2023`).

The embedded table is the whole Annex: **31 distinct Annex III points across 2,281 mentions**; the top three are 1.1.9 protection against corruption (388 references), 1.2.1 control systems / self-evolving control systems (354) and 1.2.6 failure of the power supply or communication network (236).

### Usage

```text
python -m eu_compliance_gates.machinery_2813 [citations ...] [options]

positional citations   designations ("EN 280-1:2022") or a pasted DoC excerpt
                       (EN / ISO / IEC designations are extracted in order)
--file PATH | -        read a DoC excerpt or standards list from a text file ('-' = stdin)
--json                 machine-readable JSON report
--explain              with each restricted EHSR point, print what evidence to look for
--annex PATH           alternative Annex table (same part|designation|points|flags|withdrawal format)
--stats                print Annex statistics only
```

Exit code: `0` every citation unrestricted (PASS) · `1` HOLD (restricted, not listed or ambiguous) · `2` usage / input error.

### Example

```console
$ python -m eu_compliance_gates.machinery_2813 "EN ISO 12100:2010" "EN 280-1:2022"
Commission Implementing Decision (EU) 2026/2813 - harmonised standards for machinery (Regulation (EU) 2023/1230)
OJ L, 2026/2813, 31.12.2026 - applies from 20 January 2027 - Annex table as of 2026-12-31
Annex: 793 references (1 A-type, 93 B-type, 699 C-type) - 553 restricted, 240 unrestricted, 59 withdrawn

[1] EN ISO 12100:2010
    UNRESTRICTED - A-type - listed as EN ISO 12100:2010
    note: A-type standard: listed without a restriction, but the Annex explanatory note says application of an A-type standard alone does not give a full presumption of conformity.

[2] EN 280-1:2022
    RESTRICTED - C-type No. 11 - listed as EN 280-1:2022
    No presumption of conformity for 3 EHSR points:
      - 1.1.9    Protection against corruption
      - 1.2.1    Safety and reliability of control systems, second paragraph, point (f), and self-evolving control systems, third paragraph, points (a), (b) and (c)
      - 3.5.4    Risk of contact with live overhead power lines of mobile machinery or related products
    -> evidence these points outside the standard (risk assessment / technical file).

Summary: 2 citation(s) - 1 restricted - 1 unrestricted - 0 not listed - 0 ambiguous
GATE: HOLD - restricted or not-listed citation(s) need evidence before you rely on the DoC
$ echo $?
1
```

Four fictional declarations are in [`examples/machinery-2813/`](examples/machinery-2813) with their exact outputs in [`examples/expected/machinery-2813/`](examples/expected/machinery-2813):

| Example | What it shows | Exit |
| --- | --- | ---: |
| `01_clean_lifting_table.txt` | All cited editions listed without restriction | 0 |
| `02_mewp_restricted.txt` | A mobile elevating work platform: EN 280-1, EN 280-2, EN 60204-1, EN ISO 13849-1 each restricted for named points | 1 |
| `03_handheld_tool_amendments.txt` | Hand-held power tool cited with amendment references (`/A1`, `/A11`) | 1 |
| `04_mixed_unlisted_superseded.txt` | A superseded edition, an unlisted designation and a withdrawn edition in one declaration | 1 |

### What stays human

The table tells you what the Official Journal says. It cannot tell you whether the standard was *applied correctly*, whether the technical file actually evidences the restricted points, or whether the particular machine falls within the scope of a C-type standard. Leave those to the risk assessment and, where needed, a notified body.

---

## Gate 2 — `cbam`

**What it checks.** EU CBAM has been in its definitive regime since 1 January 2026 and UK CBAM applies to goods imported on or after **1 January 2027**. The two borders share no threshold, no unit and no test:

| | EU CBAM | UK CBAM |
| --- | --- | --- |
| Threshold | **50 tonnes of net mass**, all Annex I CN codes aggregated, per importer, per calendar year (Reg. (EU) 2023/956 Art. 2a(1), Annex VII) | **GBP 50,000 of customs value** — rolling 12-month look-back tested on the 1st of each month, or a 30-day forward expectation (Finance Act 2026 Sch. 17 para 2(2)) |
| Edge | 50.00 t exempt · 50.01 t puts the whole year in scope (Art. 2a(2)) | GBP 49,999.99 no trigger · GBP 50,000 triggers; the earlier test date starts liability |
| No exemption | Electricity and hydrogen (Art. 2a(4)) | — the threshold is value, not mass |
| Origin split | — | Goods **originating in the EU, EEA or Switzerland** are not charged and are **left out of the GBP 50,000 test** — draft Finance Bill legislation published 23 November 2026, after the UK–EU ETS link political declaration of 20 November 2026; not yet enacted, retrospective to 1 January 2027 once enacted. Optional `origin` field on each import row (EU / EEA / CH left out; anything else or omitted counts) |
| Goods | Iron & steel, aluminium, cement, fertilisers, hydrogen, electricity | Same sectors **minus electricity**; scrap excluded |

Given an importer record — import dates, CN codes, net mass, customs value, destination (`eu` / `uk` / `both`) — plus the supplier-data status, the gate returns one verdict:

| Verdict | Exit | Meaning |
| --- | ---: | --- |
| `GREEN` | 0 | In scope and the evidence points are covered. |
| `AMBER` | 1 | In scope; gaps to close (listed under `gaps`). |
| `RED` | 2 | In scope with a hard defect — e.g. not an authorised CBAM declarant, or a contradiction in the evidence. |
| `out` | 0 | Out of scope: below the threshold, not a CBAM good, or an excepted good. |

The gate is **ten points plus the authorised-declarant flag**:

| # | Point | Key provision |
| ---: | --- | --- |
| 0 | EU authorised CBAM declarant (checked when EU goods are in scope) | Art. 4, 5 |
| 1 | CN code — 8 digits, sector, Annex I good / excepted / not a CBAM good | Annex I |
| 2 | EU 50-tonne test — net mass, calendar year, all codes aggregated; no de minimis for electricity or hydrogen | Art. 2a |
| 3 | UK GBP 50,000 test — monthly rolling 12-month look-back and 30-day forward test; EU/EEA/CH-origin goods left out (draft legislation, 23 Nov 2026); trigger date and register-by date | Sch. 17 para 2(2); SI 2026/830 |
| 4 | Direct emissions (installation operator's own figure) | Art. 7(2)(a) |
| 5 | Indirect emissions — charged for cement, fertilisers and electricity only (EU) | Art. 7(1), Annex II |
| 6 | Precursors included in the figure | Art. 3(22) |
| 7 | Verified emissions report by an accredited verifier | Art. 8, Annex VI |
| 8 | Precursor mass (tonnes per tonne of good) | Annex IV points 2–3 |
| 9 | Default-value mark-up avoided (EU +10% 2026 → +20% 2027 → +30% 2028+; UK +10%) | IR 2025/2621 Annex I |
| 10 | Operator identity, production route and monitoring plan | Art. 7(5), Annex V |

Points 4–10 are scored only when the importer is in scope; below the line they are reported as notes, never as amber. UK CBAM charges direct emissions only, so the gate never asks a UK-only importer for indirect emissions.

### Usage

```text
python -m eu_compliance_gates.cbam RECORD.json [--json]

RECORD.json fields:
  importer                  name (report label only)
  destination               "eu" | "uk" | "both"
  eu_year                   calendar year for the EU 50 t test (default: latest import year)
  as_of                     ISO date of the UK forward test (default: latest UK import date)
  expect_next_30d_gbp       expected UK customs value over the next 30 days (forward test)
  expect_next_30d_exempt_gbp  optional: the part of that expectation originating in the EU, EEA or Switzerland (left out)
  authorised_cbam_declarant "yes" | "no" | "unsure"
  imports[]                 { "date", "market" ("eu"|"uk"), "cn", "net_mass_t", "customs_value_gbp", optional "origin": "EU" | "EEA" | "CH" (exempt, draft legislation 23 Nov 2026) or any other value / omitted (counts) }
  supplier_data             { "direct", "indirect", "precursor", "precursor_mass", "verified", "operator" }
                            each "yes" | "no" | "unsure"
  primary_cn                optional: the CN code the 10-point gate is scored on
                            (default: the largest in-scope line)
```

Exit code: `0` GREEN or out of scope · `1` AMBER · `2` RED · `3` input error. `--json` prints the full report including every finding and its legal reference.

### Example

```console
$ python -m eu_compliance_gates.cbam examples/cbam/03_uk_alu_trigger_52k.json
VERDICT  GREEN - EVIDENCE READY
Importer  Example Metals Ltd (fictional)  |  destination UK  |  as of 2027-12-01
Primary   CN 7604 29 90 - Aluminium - largest line; the gate is per good

  EU 50 t    not a destination
  UK GBP 50k trigger 2027-02-01 - GBP 52,000 (backward test) >= GBP 50,000 -> register by 2028-01-31 (Sch. 17 para 2(2))
  Notes      EU: 50 t = net mass, all CN codes, per calendar year, no de minimis for electricity or hydrogen  |  UK: GBP = customs value, 12-month rolling + 30-day forward test; records 6 years from 1 Jan 2027 (SI 2026/802)

  [PASS ] CN 7604 29 90 - Aluminium - Annex I good   (Annex I)
  [NOTE ] UK only - the EU 50-tonne threshold is not assessed   (Art. 2a)
  [PASS ] Over GBP 50,000 - UK registration triggered 2027-02-01 (GBP 52,000, backward test); register by 2028-01-31   (Sch. 17 para 2(2); SI 2026/830)
  [PASS ] Direct emissions - installation operator's own figure held   (Art. 7(2)(a), Annex IV)
  [NOTE ] Indirect (electricity) emissions are not counted for aluminium - Annex II (direct only)   (Art. 7(1), Annex II)
  [PASS ] Precursors included - upstream goods and their emissions are in the figure   (Art. 3(22))
  [PASS ] Verified emissions report - accredited verifier   (Art. 8, Annex VI; IR 2025/2546)
  [PASS ] Precursor mass stated - tonnes per tonne of good   (Annex IV points 2-3)
  [PASS ] Actual-value route - the default-value mark-up is avoided   (Art. 7(2)(a))
  [PASS ] Operator identity, production route and monitoring plan held   (Art. 7(5), Annex V)

  8 PASS | 0 AMBER | 0 RED | 2 NOTE
  Not tax, customs or legal advice; not an accredited CBAM verifier.
```

Five fictional importer records are in [`examples/cbam/`](examples/cbam) with their exact outputs in [`examples/expected/cbam/`](examples/expected/cbam):

| Example | Verdict | Exit |
| --- | --- | ---: |
| `01_eu_steel_310t_unauthorised.json` | RED — 310 t of steel in 2026, importer not an authorised CBAM declarant | 2 |
| `02_eu_alu_31t_below_50.json` | OUT OF SCOPE — 31 t of aluminium, below the EU 50 t line | 0 |
| `03_uk_alu_trigger_52k.json` | GREEN — UK rolling test triggered on 1 Feb 2027 (GBP 52,000) | 0 |
| `04_both_cement_4000t.json` | AMBER — 4,000 t cement across both borders, supplier gaps | 1 |
| `05_uk_eu_origin_steel_80k.json` | OUT OF SCOPE — GBP 80,000 of steel, GBP 60,000 of it EU-origin and left out; GBP 20,000 counts, below GBP 50,000 | 0 |

### What stays human

The gate does not price a declaration, does not verify an emissions figure, and does not tell you whether a particular installation is covered. The 30-day forward test is an input (`expect_next_30d_gbp`), not a forecast. Default values and rates change; the dates and citations above are a snapshot.

---

## Gate 3 — `eudr`

**What it checks.** Regulation (EU) 2023/1115 on deforestation-free products (EUDR) applies from **30 December 2026** (Art. 38(2)) — the same date EUTR is repealed, and the date by which a due diligence statement (DDS) must be AVAILABLE in the EU Information System before the goods are placed on the market (Art. 4(2), 4(4)(c)). The gate covers the **Annex I wood entries**: Chapter 44 (ex 4401 to ex 4421), ex 47 (pulp of wood), ex 48 (paper and paperboard), wooden seats (ex 9401 31 00, 9401 41 00, 9401 61 00, 9401 69 00, 9401 80 00, 9401 91 90), wooden furniture (ex 9403 30, 9403 40, 9403 50, 9403 60, 9403 91) and prefabricated buildings of wood (ex 9406 10 00).

Given one consignment record — product and CN code, production dates and place, supplier and upstream chain, plot geometry, evidence and DDS / customs status — the gate returns one verdict:

| Verdict | Exit | Meaning |
| --- | ---: | --- |
| `PASS` | 0 | In scope; every Article 9 point, the geolocation checks and the DDS / TARIC reference pass. |
| `HOLD` | 1 | In scope; gaps to close before a DDS can be drafted (listed under `gaps`). |
| `FAIL` | 2 | In scope with a hard defect — e.g. a GCJ-02 / BD-09 pin, a factory pin, fewer than six decimals, a point over 4 ha, an invalid polygon, missing deforestation-free status, or the wrong TARIC code. |
| `out` | 0 | Out of scope: not an Annex I wood product, a bamboo/rattan or used/second-hand or waste product, produced before 29 June 2023, or placed on the market before the application date. |

**Scope and dates.** The application date is 30 December 2026 (Art. 38(2)), or 30 June 2027 for a natural person or micro/small operator established by 31 December 2024 — except products covered by the EUTR Annex, for which the deferral does not apply (Art. 38(3); Regulation (EU) No 995/2010 Annex: 9403 30, 9403 40, 9403 50 00, 9403 60, 9403 90 30 and most of Chapter 44 / 47 / 48). Products produced before 29 June 2023 are outside EUDR (Art. 1(2)); bamboo and rattan are outside Annex I (footnote 4); used and second-hand products and waste are excluded.

**The ten Article 9 points** (`Article 9(1)(a)–(h)`):

| # | Point | Rule |
| ---: | --- | --- |
| 1 | Product description, trade name and type + 8-digit CN code | Art. 9(1)(a) |
| 2 | Species — common name and full scientific name (binomial); fibre share for mixed-fibre products (MDF, particleboard, plywood, joinery, furniture) | Art. 9(1)(a) |
| 3 | Quantity — kilograms of net mass (and pieces where applicable) | Art. 9(1)(b) |
| 4 | Country and region of production — where the wood was harvested; high-risk country flagged (IR (EU) 2025/1093: Belarus, DPRK, Myanmar, Russia) | Art. 9(1)(c) |
| 5 | Geolocation of every plot — WGS84, ≥ 6 decimals, point ≤ 4 ha, polygon > 4 ha (below) | Art. 9(1)(d); Art. 2(28) |
| 6 | Production and harvest date or time range | Art. 9(1)(d) |
| 7 | Supplier name, postal address and email | Art. 9(1)(e) |
| 8 | Upstream supply chain — board mill, sawmill, forest: name, address, email, country | Art. 9(1)(e), (d) |
| 9 | Legality documents — felling permit, forest-right or land-use certificate, timber transport note; a chain-of-custody certificate or business licence alone is not enough | Art. 9(1)(h); Art. 2(40) |
| 10 | Deforestation-free and no forest-degradation evidence since 31 December 2020 | Art. 9(1)(g); Art. 2(13) |

**The China coordinate trap (plot check, per plot).** EUDR geolocation must be WGS84 (EPSG:4326), decimal degrees, **at least six decimal digits** — and for a plot of **more than 4 hectares** a point is not enough: Art. 2(28) requires a polygon of the perimeter. The gate checks:

- **Datum.** Amap / Gaode, Tencent and WeChat store **GCJ-02**; Baidu Maps stores **BD-09** (GCJ-02 plus a second offset). Inside mainland China the shift is hundreds of metres (measured 19.84–709.42 m, mean 387.61 m across 100,000 points; at the Foshan example 22.31, 113.42 it is about 636 m). A source declared as Amap/Tencent/WeChat/Baidu is a **FAIL**; a source not stated inside the GCJ-02 zone is a **HOLD** with the estimated offset (~ m) to WGS84 at that point; a GPS/BeiDou/RTK/survey export (WGS84) passes; a map share link or screenshot is not a source file (FAIL). The offset is computed from the public de-facto formulas for **diagnosis only — never as a correction**: the only fix is the supplier's original WGS84 source file (GeoJSON, GPX, KML, SHP or Excel). Outside the zone (e.g. France) no shift applies.
- **Six decimal digits** on every latitude/longitude value (Art. 2(28)) — fewer is a FAIL. GeoJSON numbers keep their trailing zeros when the record is read with `Decimal`.
- **Point or polygon.** A point must state the area: missing area is a HOLD (the IS Area field is mandatory and defaults to 4 ha); a point with area above 4 ha is a FAIL (polygon required). A polygon must be closed (first = last), have at least three distinct vertices, no duplicate after six-decimal truncation, no crossing edges; its shoelace area is compared with the declared area (a difference over 10% is a HOLD). `kind` must be `harvest_plot` — a `factory`, `warehouse` or `office` pin is a FAIL (a factory address is not a production place, Art. 2(14)).
- **Coordinates** are read as GeoJSON `Point` / `Polygon` (`[longitude, latitude]`) or as `lat, lng` text (one vertex per line; order option `latlng` or `lnglat`; a first value above 90° is auto-read as a longitude).

**DDS and TARIC reference codes (DG TAXUD TARIC data, Revision 1, 23 September 2026).** The DDS must be **AVAILABLE** with a reference number (Art. 4(2), 4(7)); the customs declaration carries **C716** with the DDS reference number (Art. 26(4)) — or **C717** with the declaration identifier of a micro/small primary operator's one-time simplified declaration (Art. 4a(2)). The gate computes the expected code from the consignment's status and checks the declared code:

| Code | Use |
| --- | --- |
| `C716` | Due diligence statement — the DDS reference number |
| `C717` | Declaration identifier of the simplified declaration (micro or small primary operators, Art. 4a) |
| `Y129` | Goods other than those falling under EUDR (an “ex” CN code) |
| `Y132` | Relevant products produced before 29 June 2023 (Art. 1(2)) |
| `Y133` | Used or second-hand products, waste, recovered products |
| `Y141` | Micro/small operator established by 31 December 2024 (Art. 38(3), until 29 June 2027) |

A wrong code (e.g. C717 for a full DDS), an unknown code, or a DDS reference quoted to customs that does not match the AVAILABLE DDS is a **FAIL**; no code on a lodged declaration is a **HOLD**; no code before the declaration is lodged is a **NOTE**.

### Usage

```text
python -m eu_compliance_gates.eudr_gate RECORD.json [--json]

RECORD.json fields:
  operator                  report label only
  placing_on_market         ISO date of release for free circulation (required)
  micro_small_operator      true | false; established_on: ISO date (Art. 38(3) deferral)
  product                   { description, cn, net_mass_kg, pieces, mixed_fibre,
                              species: [{ common, scientific, share }] }
  production                { country, region, product_date, harvest_date }
  supplier                  { name, address, email }
  upstream[]                { name, address, email, country }
  plots[]                   { id, kind (harvest_plot|factory|unknown),
                              source (gps|gnss|beidou|rtk|wgs84|amap|tencent|wechat|baidu|screenshot|unknown),
                              area_ha, order (latlng|lnglat),
                              geometry: GeoJSON Point/Polygon or "lat, lng" text }
  legality_documents[]      e.g. "Felling permit 2026-11", "Timber transport note"
  deforestation_free_evidence[]  verifiable evidence items
  deforestation_found       true | false
  dds                       { status (available|submitted|draft|none), reference,
                              simplified_declaration, declaration_identifier }
  customs                   { declaration_lodged, taric_document_code, reference_quoted }
```

Exit code: `0` PASS or out of scope · `1` HOLD · `2` FAIL · `3` input error. `--json` prints the full report including every finding, its provision, and the per-plot centroid and estimated GCJ-02 / BD-09 offsets.

### Example

```console
$ python -m eu_compliance_gates.eudr_gate examples/eudr/02_amap_factory_pin_fail.json
VERDICT  FAIL - FIX THE DEFECT BEFORE YOU FILE
Operator  Sample Importer B.V. (fictional)  |  CN 9403 60 90  |  placing on the market 2027-01-05
Scope     Annex I wood product - in scope from 2026-12-30 (Art. 38(2))
Rule      Regulation (EU) 2023/1115 (EUDR), consolidated 18 September 2026 - checked 2027-01-01

  [PASS ] CN 9403 60 90 - Wooden furniture (ex 9403 30, 9403 40, 9403 50, 9403 60, 9403 91) - Annex I wood product   (Annex I - Wood entries)
  [PASS ] placing on the market 2027-01-05 - on or after the application date 2026-12-30 (Art. 38(2))   (Art. 38(2))
  [PASS ] Product description - Wooden sideboard cabinet, MDF body with solid rubberwood legs   (Art. 9(1)(a))
  [HOLD ] Scientific name missing or not a full binomial for: eucalyptus (no scientific name); pine (no scientific name); rubberwood (no scientific name) - genera and trade names cannot go into the DDS   (Art. 9(1)(a))
  [HOLD ] Mixed-fibre product - fibre share missing for: eucalyptus, pine, rubberwood; list each species with its share   (Art. 9(1)(a))
  [PASS ] Quantity - 4,280 kg net mass (96 pcs)   (Art. 9(1)(b))
  [PASS ] Country of production - China (Guangdong)   (Art. 9(1)(c))
  [FAIL ] Plot G-01: fewer than six decimal digits (2 at vertex #1) - Art. 2(28) requires at least six   (Art. 2(28))
  [FAIL ] Plot G-01: source is Amap / Tencent / WeChat (GCJ-02), not WGS84 - WGS84 point is about 636 m away (bearing 298 deg NW); re-request the supplier's WGS84 source file   (Art. 9(1)(d); Art. 2(28))
  [FAIL ] Plot G-01: this is the factory, not the harvest plot - a factory, warehouse or office is not a production place (Art. 9(1)(d), Art. 2(14)); ask for the plot where the wood was produced   (Art. 9(1)(d); Art. 2(14))
  [HOLD ] Plot G-01: plot area missing - the IS Area field is mandatory for a point and defaults to 4 ha when left blank; enter the area in hectares   (Art. 2(28); IS User Guide v3.0)
  [HOLD ] Harvest date missing - Art. 9(1)(d) asks for the date or time range of production of the wood   (Art. 9(1)(d))
  [PASS ] Supplier - Sample Wood Furniture Co., Ltd. (fictional), with postal address and email   (Art. 9(1)(e))
  [HOLD ] Upstream supplier details incomplete - Sample Board Mill (fictional) (email); Sample Sawmill (fictional) (address, email)   (Art. 9(1)(e), (d))
  [HOLD ] No harvest-legality document among: Business licence (sample); Board mill FSC chain-of-custody certificate (sample) - a chain-of-custody certificate or business licence is not by itself evidence of harvest legality; add the felling permit, forest-right / land-use certificate and timber transport note   (Art. 9(1)(h); Art. 2(40))
  [HOLD ] No verifiable deforestation-free evidence - a statement that the wood is legal or from plantations is not evidence   (Art. 9(1)(g); Art. 2(13))
  [HOLD ] DDS is not AVAILABLE (status: none) - the operator must not place the product on the market without a DDS submitted in the Information System   (Art. 4(2), 4(4)(c))
  [NOTE ] When the customs declaration is lodged, enter TARIC document code C716 (due diligence statement (DDS) reference number)   (Art. 26(4); DG TAXUD TARIC data, Rev. 1 (23 Sep 2026))

  6 PASS | 8 HOLD | 3 FAIL | 1 NOTE
  Close these before filing: a9.2, a9.2.share, plot.G-01.decimals, plot.G-01.datum, plot.G-01.kind, plot.G-01.area, a9.6, a9.8, a9.9, a9.10, dds.status
  Informational self-check only - not legal or customs advice, not a submission to the EUDR Information System.
```

Three fictional consignment records are in [`examples/eudr/`](examples/eudr) with their exact outputs in [`examples/expected/eudr/`](examples/expected/eudr):

| Example | Verdict | Exit |
| --- | --- | ---: |
| `01_sideboard_foshan_hold.json` | HOLD — sideboard CN 9403 60 90 from Foshan: plot still missing, species without scientific names, no permit or deforestation-free evidence, no DDS | 1 |
| `02_amap_factory_pin_fail.json` | FAIL — the same file with an Amap screenshot pin on the factory (22.31, 113.42, 2 decimals, no area): GCJ-02 shift about 636 m | 2 |
| `03_gps_polygon_guangxi_pass.json` | PASS — confirmed harvest plot, GPS/BeiDou closed polygon of 8.55 ha in WGS84 with six decimals, all ten Article 9 points held, DDS AVAILABLE with reference under C716 | 0 |

### What stays human

The gate checks the format, the datum and the internal consistency of the file. It cannot verify that the polygon is the right plot on the ground, that the felling permit is genuine, that the satellite check is sound, or whether the product description points to the right CN subheading (for a sideboard, 9403 60 10 or 9403 60 90 — confirm with the customs broker). The GCJ-02 / BD-09 offset is an estimate for diagnosis, not a conversion: ask the supplier for the original WGS84 source file (GPS, BeiDou, RTK or survey export). A DDS entered on a placeholder or invented coordinate would be a false declaration. Leave the risk assessment (Art. 10) and the decision to place the goods on the market to the operator.

---

## Data provenance

- **`machinery_2813` table** — extracted from the English Official Journal issue XHTML of Decision (EU) 2026/2813 (Publications Office Cellar, `oj/L_202602813`, 31 December 2026): 793 rows in the format `part|designation[;amendment…]|EHSR points|flags|withdrawal date`. Row order is the item number within each Part. Flags: `x` restricted, `g` restricted for the general principles.
- **`cbam` rules** — Regulation (EU) 2023/956 (consolidated 20 October 2025, as amended by Regulation (EU) 2025/2083), IR (EU) 2025/2546 and 2025/2621; UK Finance Act 2026 Part 5, Sch. 16–17, and SI 2026/802, 2026/809, 2026/830, 2026/995; HMRC CBAM rates for Q1 2027 published 17 December 2026; HMRC guidance on imported CBAM goods that do not count towards the registration threshold (updated 9 December 2026); HMRC draft legislation of 23 November 2026 on the EU, EEA and Swiss-origin exemption (not yet enacted); HMRC CBAM policy summary updated 17 December 2026.
- **`eudr` rules** — Regulation (EU) 2023/1115 (consolidated 18 September 2026, as amended by (EU) 2024/3234, (EU) 2025/2650 and Delegated Regulation (EU) 2026/2102): Annex I wood entries, Art. 1(2), 2(13), 2(14), 2(28), 3, 4, 4a, 9, 26(4), 38; Regulation (EU) No 995/2010 Annex (EUTR); IR (EU) 2025/1093 (country risk list); EUDR Information System User Guide v3.0 (16 September 2026); GeoJSON File Description (17 August 2026); DG TAXUD TARIC data for Regulation (EU) 2023/1115, Revision 1 (23 September 2026) — document codes C716, C717, Y129, Y132, C718, Y133, Y141, Y142, Y187, Y190, Y191, C720, C725, Y196, Y188. The GCJ-02 / BD-09 maths follows the public de-facto formulas (wandergis/coordtransform) for diagnosis only; the shift is measured at 19.84–709.42 m (mean 387.61 m across 100,000 points).
- Where the legal texts are read directly:
  - EUR-Lex — Decision (EU) 2026/2813: <https://eur-lex.europa.eu/eli/dec_impl/2026/2813/oj/eng>
  - EUR-Lex — Regulation (EU) 2023/956: <https://eur-lex.europa.eu/eli/reg/2023/956/oj/eng>
  - EUR-Lex — Regulation (EU) 2023/1115: <https://eur-lex.europa.eu/eli/reg/2023/1115/oj>
  - HMRC — rates for the Carbon Border Adjustment Mechanism: <https://www.gov.uk/guidance/rates-for-the-carbon-border-adjustment-mechanism-cbam>
  - EUDR Information System User Guide and GeoJSON File Description: <https://webgate.ec.europa.eu/imsoc-guide/tracesnt-help/Content/en/documents-certificates/eudr-information-system-user-guide.html> · <https://eudr.webcloud.ec.europa.eu/tracesnt/help/eudr-documentation/operator/geojson-description.html>

Snapshots carry a date in their output (`table_as_of` / `checked_on`: 2026-12-31). A new Decision or a new rate is a new snapshot — please do not hand-edit the Annex table.

## Tests

```bash
python -m unittest discover -s tests -v     # standard library only
python -m pytest -q                          # if pytest is installed
```

201 tests: 65 for the machinery gate (Annex counts, canonicalisation, amendments, duplicate rows, withdrawal dates, extraction, gate/CLI behaviour), 42 boundary tests for the CBAM gate (50.00 vs 50.01 t, GBP 49,999.99 vs 50,000, rolling-window roll-off, forward test, electricity not a UK good, indirect scoring per sector, contradictions, UK origin split — EU/EEA/CH-origin goods left out of the GBP 50,000 test), 78 for the EUDR gate (Annex I wood classification and the EUTR flag, datum round-trips and the ~629 m Foshan GCJ-02 offset, geometry parsing with Decimal tokens, six-decimal precision, the 4 ha point-or-polygon rule, closed / duplicate / self-intersecting rings, Amap / Baidu / unknown-source detection, factory pin, the ten Article 9 points, species binomials and fibre shares, legality documents, DDS status, TARIC C716/C717 and exemption codes, CLI exit codes), 13 for the dispatcher, and 3 snapshot tests that re-run every example and compare it with `examples/expected/`.

## Repository layout

```text
eu-compliance-gates/
├── eu_compliance_gates/
│   ├── __init__.py
│   ├── __main__.py          python -m eu_compliance_gates <gate>
│   ├── machinery_2813.py    Decision (EU) 2026/2813 gate (Annex table embedded)
│   ├── cbam.py              EU 50 t / UK GBP 50,000 CBAM gate
│   └── eudr_gate.py         EUDR wood gate: Annex I scope, Article 9, GCJ-02/BD-09, 4 ha, C716/C717
├── examples/
│   ├── machinery-2813/      4 fictional declarations (text)
│   ├── cbam/                5 fictional importer records (JSON)
│   ├── eudr/                3 fictional wood consignment records (JSON)
│   └── expected/            the exact output of each example
├── tests/                   unittest suites (also run under pytest)
├── conftest.py              makes the repo importable under pytest without installing
├── pyproject.toml
├── LICENSE                  MIT
└── README.md
```

## Contributing

Issues and pull requests are welcome. For anything that changes a classification, please cite the paragraph of the Official Journal (or the section of the Act / SI / HMRC notice) it rests on, and add a test that fails before the change. Data snapshots and rule changes are reviewed by date.

## Licence and third-party material

The code is released under the [MIT License](LICENSE). The Annex table embedded in `machinery_2813.py` is a factual extraction of Commission Implementing Decision (EU) 2026/2813, an EU legal act published in the Official Journal (reusable under Commission Decision 2011/833/EU on the reuse of Commission documents). The UK legal references are quoted by citation only.

## About

Built and maintained by **RosyBloom Studio**. The same three checks exist as free, no-signup browser tools:

- EU Machinery declaration check — <https://rosybloomstudio.com/machinery-doc-checker/>
- EU / UK CBAM threshold and evidence check — <https://rosybloomstudio.com/cbam-checker/>
- EUDR coordinate trap checker (GCJ-02 ↔ WGS84, 6 decimals, 4 ha point or polygon) — <https://rosybloomstudio.com/eudr-coord-checker/>

No affiliation with the European Union, the European Commission, HMRC or any conformity assessment body.

Background write-ups for the three gates:

- EU Machinery 2027 harmonised standards are out: why ~550 of 792 entries carry restrictions (and a Python check) — <https://dev.to/rosybloomstudio/eu-machinery-2027-harmonised-standards-are-out-why-550-of-792-entries-carry-restrictions-and-a-2lc6>
- EU CBAM 50 t vs UK CBAM GBP 50,000, live 1 Jan 2027: a small Python threshold and supplier-data gate — <https://dev.to/rosybloomstudio/eu-cbam-50-t-vs-uk-cbam-ps50000-live-1-jan-2027-a-small-python-threshold-supplier-data-gate-1o1a>
- EUDR from 30 December 2026: why Chinese supplier GPS coordinates fail validation (GCJ-02 vs WGS84) — <https://dev.to/rosybloomstudio/eudr-from-30-december-2026-why-chinese-supplier-gps-coordinates-fail-validation-gcj-02-vs-wgs84-33h2>
- EU Machinery 2027, EU/UK CBAM, EUDR: three worked examples, three gates, one six-question decision flow — <https://dev.to/rosybloomstudio/eu-machinery-2027-euuk-cbam-eudr-three-worked-examples-three-gates-one-six-question-decision-33ej>
