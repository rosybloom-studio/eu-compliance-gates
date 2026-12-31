# Examples

Every file here is **fictional** — invented products, companies and ledgers, written to exercise one branch of a gate. None is a real supplier, importer or machine.

Run from the repository root:

```bash
python -m eu_compliance_gates machinery-2813 --file examples/machinery-2813/02_mewp_restricted.txt
python -m eu_compliance_gates cbam examples/cbam/03_uk_alu_trigger_52k.json
```

The exact output of each command is stored in `expected/` and checked by `tests/test_examples.py`.

## `machinery-2813/` — declaration-of-conformity excerpts (text)

| File | What it exercises | Exit |
| --- | --- | ---: |
| `01_clean_lifting_table.txt` | Hydraulic scissor lift table; all three cited standards unrestricted | 0 |
| `02_mewp_restricted.txt` | Mobile elevating work platform; EN 280-1, EN 280-2, EN 60204-1 and EN ISO 13849-1 each restricted for named EHSR points | 1 |
| `03_handheld_tool_amendments.txt` | Hand-held reciprocating saw; citations with amendment references (`/A11:2022`, `/A11:2024`, `/A1:2024`) | 1 |
| `04_mixed_unlisted_superseded.txt` | Superseded edition (suggests the current one), unlisted designation `EN 9999:2030`, withdrawn edition `EN ISO 13855:2010` | 1 |

## `cbam/` — importer records (JSON)

| File | Verdict | Exit |
| --- | --- | ---: |
| `01_eu_steel_310t_unauthorised.json` | RED — 310 t of steel in 2026, importer not an authorised CBAM declarant | 2 |
| `02_eu_alu_31t_below_50.json` | OUT OF SCOPE — 31 t of aluminium, below the EU 50 t line | 0 |
| `03_uk_alu_trigger_52k.json` | GREEN — UK rolling test triggered on 1 Feb 2027 (GBP 52,000) | 0 |
| `04_both_cement_4000t.json` | AMBER — 4,000 t cement in the EU and onward UK imports, supplier evidence gaps | 1 |
