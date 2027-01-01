# eu-compliance-gates

Two dependency-free command-line gates for the paperwork that sits in front of an EU/UK import. Feed each one the documents you already have — a supplier's EU declaration of conformity, or an import ledger — and get a short, deterministic answer with the exact provision behind it.

Python standard library only (3.9+). No network calls. No install needed to run from a clone.

| Gate | Question it answers | Instrument it reads | Rules / data as of |
| --- | --- | --- | --- |
| **`machinery-2813`** | Does each harmonised standard cited on an EU declaration of conformity confer a presumption of conformity under the Machinery Regulation — or is it *restricted* for named EHSR points, or *not listed* at all? | Commission Implementing Decision (EU) 2026/2813, OJ L, 2026/2813, 31.12.2026 (applies from 20 January 2027); Regulation (EU) 2023/1230 | 31 Dec 2026 |
| **`cbam`** | Is an importer over the **EU 50-tonne** or **UK GBP 50,000** CBAM threshold — and does the supplier evidence cover the ten points a declaration needs? | Regulation (EU) 2023/956 as amended (Art. 2a, 4–8, 20–22; Annexes I, II, IV, VI, VII); IR (EU) 2025/2546, 2025/2621; UK Finance Act 2026 Part 5, Sch. 16–17; SI 2026/802, 2026/809, 2026/830, 2026/995; HMRC CBAM rates Q1 2027 (17 Dec 2026) | 31 Dec 2026 |

> Both tools are informational self-checks. They are **not** legal, tax or customs advice, **not** a conformity assessment and **not** an accredited CBAM verification.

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
```

Or install it and use the two console scripts:

```bash
pip install .            # or: pip install -e .
machinery-2813-gate "EN 1570-1:2024"
cbam-gate examples/cbam/02_eu_alu_31t_below_50.json
```

Each gate also runs on its own:

```bash
python -m eu_compliance_gates.machinery_2813 "EN 280-1:2022"
python -m eu_compliance_gates.cbam examples/cbam/04_both_cement_4000t.json
```

---

## Gate 1 — `machinery-2813`

**What it checks.** Commission Implementing Decision (EU) 2026/2813 publishes the harmonised standards for machinery drafted in support of Regulation (EU) 2023/1230. Its Annex lists **793 references**: 1 A-type, 93 B-type, 699 C-type. Of the 792 numbered references, **553 carry a restriction** (69.8%) — a paragraph saying the standard *does not confer a presumption of conformity* for named essential health and safety requirements (EHSR) of Annex III. The reference stays listed; this is not a withdrawal.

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
| 3 | UK GBP 50,000 test — monthly rolling 12-month look-back and 30-day forward test; trigger date and register-by date | Sch. 17 para 2(2); SI 2026/830 |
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
  authorised_cbam_declarant "yes" | "no" | "unsure"
  imports[]                 { "date", "market" ("eu"|"uk"), "cn", "net_mass_t", "customs_value_gbp" }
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

Four fictional importer records are in [`examples/cbam/`](examples/cbam) with their exact outputs in [`examples/expected/cbam/`](examples/expected/cbam):

| Example | Verdict | Exit |
| --- | --- | ---: |
| `01_eu_steel_310t_unauthorised.json` | RED — 310 t of steel in 2026, importer not an authorised CBAM declarant | 2 |
| `02_eu_alu_31t_below_50.json` | OUT OF SCOPE — 31 t of aluminium, below the EU 50 t line | 0 |
| `03_uk_alu_trigger_52k.json` | GREEN — UK rolling test triggered on 1 Feb 2027 (GBP 52,000) | 0 |
| `04_both_cement_4000t.json` | AMBER — 4,000 t cement across both borders, supplier gaps | 1 |

### What stays human

The gate does not price a declaration, does not verify an emissions figure, and does not tell you whether a particular installation is covered. The 30-day forward test is an input (`expect_next_30d_gbp`), not a forecast. Default values and rates change; the dates and citations above are a snapshot.

---

## Data provenance

- **`machinery_2813` table** — extracted from the English Official Journal issue XHTML of Decision (EU) 2026/2813 (Publications Office Cellar, `oj/L_202602813`, 31 December 2026): 793 rows in the format `part|designation[;amendment…]|EHSR points|flags|withdrawal date`. Row order is the item number within each Part. Flags: `x` restricted, `g` restricted for the general principles.
- **`cbam` rules** — Regulation (EU) 2023/956 (consolidated 20 October 2025, as amended by Regulation (EU) 2025/2083), IR (EU) 2025/2546 and 2025/2621; UK Finance Act 2026 Part 5, Sch. 16–17, and SI 2026/802, 2026/809, 2026/830, 2026/995; HMRC CBAM rates for Q1 2027 published 17 December 2026.
- Where the two legal texts are read directly:
  - EUR-Lex — Decision (EU) 2026/2813: <https://eur-lex.europa.eu/eli/dec_impl/2026/2813/oj/eng>
  - EUR-Lex — Regulation (EU) 2023/956: <https://eur-lex.europa.eu/eli/reg/2023/956/oj/eng>
  - HMRC — rates for the Carbon Border Adjustment Mechanism: <https://www.gov.uk/guidance/rates-for-the-carbon-border-adjustment-mechanism-cbam>

Snapshots carry a date in their output (`table_as_of` / `checked_on`: 2026-12-31). A new Decision or a new rate is a new snapshot — please do not hand-edit the Annex table.

## Tests

```bash
python -m unittest discover -s tests -v     # standard library only
python -m pytest -q                          # if pytest is installed
```

108 tests: 65 for the machinery gate (Annex counts, canonicalisation, amendments, duplicate rows, withdrawal dates, extraction, gate/CLI behaviour), 32 boundary tests for the CBAM gate (50.00 vs 50.01 t, GBP 49,999.99 vs 50,000, rolling-window roll-off, forward test, electricity not a UK good, indirect scoring per sector, contradictions), 9 for the dispatcher, and 2 snapshot tests that re-run every example and compare it with `examples/expected/`.

## Repository layout

```text
eu-compliance-gates/
├── eu_compliance_gates/
│   ├── __init__.py
│   ├── __main__.py          python -m eu_compliance_gates <gate>
│   ├── machinery_2813.py    Decision (EU) 2026/2813 gate (Annex table embedded)
│   └── cbam.py              EU 50 t / UK GBP 50,000 CBAM gate
├── examples/
│   ├── machinery-2813/      4 fictional declarations (text)
│   ├── cbam/                4 fictional importer records (JSON)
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

Built and maintained by **RosyBloom Studio**. The same two checks exist as free, no-signup browser tools:

- EU Machinery declaration check — <https://rosybloomstudio.com/machinery-doc-checker/>
- EU / UK CBAM threshold and evidence check — <https://rosybloomstudio.com/cbam-checker/>

No affiliation with the European Union, the European Commission, HMRC or any conformity assessment body.

Background write-ups for the two gates:

- EU Machinery 2027 harmonised standards are out: why ~550 of 792 entries carry restrictions (and a Python check) — <https://dev.to/rosybloomstudio/eu-machinery-2027-harmonised-standards-are-out-why-550-of-792-entries-carry-restrictions-and-a-2lc6>
- EU CBAM 50 t vs UK CBAM GBP 50,000, live 1 Jan 2027: a small Python threshold and supplier-data gate — <https://dev.to/rosybloomstudio/eu-cbam-50-t-vs-uk-cbam-ps50000-live-1-jan-2027-a-small-python-threshold-supplier-data-gate-1o1a>
