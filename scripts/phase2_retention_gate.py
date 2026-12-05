#!/usr/bin/env python3
"""Phase 2 retention and counsel gate.

The checklist harness is present. Counsel has not signed. Deletion is not
implemented. This revision exits 2 and does not authorize a purge, a hold
release, or real records.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'apps' / 'api'
for entry in (str(ROOT), str(API)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from app.phase2_gates import retention_counsel_status


def main() -> int:
    decision = retention_counsel_status()
    print(f"gate={decision['gate']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print(f"named_person={decision['named_person']}")
    print(f"harness={decision['harness']}")
    print(f"deletion_implemented={str(decision['deletion_implemented']).lower()}")
    print(f"counsel_signed={str(decision['counsel_signed']).lower()}")
    print('closes_g_privacy=false')
    print(f"pilot_real_records_allowed={str(decision['pilot_real_records_allowed']).lower()}")
    print(decision['reason'])
    return 2


if __name__ == '__main__':
    sys.exit(main())
