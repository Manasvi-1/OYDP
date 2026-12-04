#!/usr/bin/env python3
"""Phase 2 independent-review gate for a Bengaluru Urban pilot.

No review file in this repository authorizes real records. The predicate
``pilot_real_records_allowed`` is false in this revision. Exit 2.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'apps' / 'api'
for entry in (str(ROOT), str(API)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from app.phase2_gates import assess_pilot_review, pilot_real_records_allowed


def main() -> int:
    decision = assess_pilot_review(None)
    allowed = pilot_real_records_allowed()
    print(f"gate={decision['gate']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print(f"geography_gate={decision['geography_gate']}")
    print(f"real_records_authorized={str(allowed).lower()}")
    print('closes_g_review=false')
    print(decision['reason'])
    if allowed:
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
