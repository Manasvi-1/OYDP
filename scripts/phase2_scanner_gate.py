#!/usr/bin/env python3
"""Phase 2 real-scanner gate.

The production dependency returns no scanner. CI uses FakeScanner only inside
tests. This process exits 2 until a product adapter exists. It does not close
SF-003.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'apps' / 'api'
for entry in (str(ROOT), str(API)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from app.documents import get_document_scanner
from app.scanner_harness import probe_scanner


def main() -> int:
    decision = probe_scanner(get_document_scanner())
    print(f"gate={decision['gate']}")
    print(f"real_scanner={decision['real_scanner']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print('closes_sf_003=false')
    print(decision['reason'])
    if decision['real_scanner'] != 'BLOCKED':
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
