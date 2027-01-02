"""eu-compliance-gates - three dependency-free command line gates for EU/UK
product-compliance paperwork.

* :mod:`eu_compliance_gates.machinery_2813` - classify the harmonised standards
  an EU declaration of conformity cites against the Annex to Commission
  Implementing Decision (EU) 2026/2813 (Machinery Regulation (EU) 2023/1230).
* :mod:`eu_compliance_gates.cbam` - EU CBAM 50-tonne / UK CBAM GBP 50,000
  threshold and supplier-data gate.
* :mod:`eu_compliance_gates.eudr_gate` - EUDR wood gate (Regulation (EU)
  2023/1115): Annex I scope and application date, the Article 9 information
  file, the China coordinate trap (GCJ-02 / BD-09 datum shift, six decimal
  digits, the 4 ha point-or-polygon rule) and the TARIC C716 / C717 reference.

All modules run on the Python standard library alone (Python 3.9+) and make
no network calls.  They are informational self-checks, not legal, customs,
tax or conformity-assessment advice.
"""
from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
