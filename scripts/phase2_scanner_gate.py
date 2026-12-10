#!/usr/bin/env python3
"""Phase 2 real-scanner gate.

The production dependency returns no scanner. CI uses FakeScanner only inside
tests. The in-process storage-key rotation harness can be READY. Operated key
rotation and a malware product stay BLOCKED. This revision exits 2. It does
not close SF-003.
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
from app.phase2_gates import pilot_real_records_allowed
from app.scanner_harness import probe_scanner, storage_key_rotation_holds

_SAMPLE = b'%PDF-1.4\n%OYDP-HARNESS-CLEAN\n'


def main() -> int:
    decision = probe_scanner(get_document_scanner())
    rotation = storage_key_rotation_holds(
        b'A' * 32, b'B' * 32, 'tenant-a', 'property-1', 'document-1', 'application/pdf', _SAMPLE,
    )
    print(f"gate={decision['gate']}")
    print(f"real_scanner={decision['real_scanner']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print(f"named_person={decision['named_person']}")
    print('closes_sf_003=false')
    print('storage_key_rotation=BLOCKED')
    print(f"key_rotation_harness={rotation['harness']}")
    print(f"pilot_real_records_allowed={str(pilot_real_records_allowed()).lower()}")
    print(decision['reason'])
    return 2


if __name__ == '__main__':
    sys.exit(main())
