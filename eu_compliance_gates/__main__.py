"""One entry point for the three gates.

    python -m eu_compliance_gates machinery-2813 "EN 280-1:2022"
    python -m eu_compliance_gates cbam examples/cbam/03_uk_alu_trigger_52k.json
    python -m eu_compliance_gates eudr examples/eudr/01_sideboard_foshan_hold.json

Each gate also has its own module entry point and console script:

    python -m eu_compliance_gates.machinery_2813 ...   |  machinery-2813-gate ...
    python -m eu_compliance_gates.cbam ...             |  cbam-gate ...
    python -m eu_compliance_gates.eudr_gate ...        |  eudr-gate ...
"""
from __future__ import annotations

import sys

from . import __version__

USAGE = """eu-compliance-gates {version}

usage: python -m eu_compliance_gates <gate> [gate options]

gates:
  machinery-2813   Classify supplier DoC standards against Decision (EU) 2026/2813
                   (unrestricted / restricted / not_listed; exit 0 PASS, 1 HOLD)
  cbam             EU 50 t vs UK GBP 50,000 CBAM threshold and supplier-data gate
                   (exit 0 GREEN/out of scope, 1 AMBER, 2 RED)
  eudr             EUDR wood gate: Annex I scope, Article 9 file, GCJ-02/BD-09 datum
                   check, 4 ha point/polygon and TARIC C716/C717 (exit 0 PASS/out of
                   scope, 1 HOLD, 2 FAIL)

run `python -m eu_compliance_gates <gate> --help` for the gate's own options.
""".format(version=__version__)

ALIASES = {
    "machinery-2813": "machinery-2813",
    "machinery_2813": "machinery-2813",
    "machinery": "machinery-2813",
    "2813": "machinery-2813",
    "cbam": "cbam",
    "eudr": "eudr",
    "eudr-gate": "eudr",
    "eudr_gate": "eudr",
}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    if argv[0] in ("-V", "--version"):
        print("eu-compliance-gates " + __version__)
        return 0
    gate = ALIASES.get(argv[0])
    if gate is None:
        print("unknown gate: %r\n\n%s" % (argv[0], USAGE), file=sys.stderr)
        return 2
    if gate == "machinery-2813":
        from . import machinery_2813 as mod
    elif gate == "cbam":
        from . import cbam as mod
    else:
        from . import eudr_gate as mod
    return mod.main(argv[1:])


if __name__ == "__main__":
    sys.exit(main())
