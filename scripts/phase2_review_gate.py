#!/usr/bin/env python3
"""Phase 2 independent-review gate for a Bengaluru Urban pilot.

No review file in this repository authorizes real records. Source rights and
jurisdiction polygons are BLOCKED. The named reviewer is UNASSIGNED.
``pilot_real_records_allowed`` is false. This revision exits 2.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'apps' / 'api'
for entry in (str(ROOT), str(API)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from app.phase2_gates import assess_bengaluru_sources, assess_pilot_review, pilot_real_records_allowed


def main() -> int:
    decision = assess_pilot_review(None)
    sources = assess_bengaluru_sources()
    allowed = pilot_real_records_allowed()
    print(f"gate={decision['gate']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print(f"named_person={decision['named_person']}")
    print(f"geography_gate={decision['geography_gate']}")
    print(f"source_rights={sources['source_rights']}")
    print(f"jurisdiction_polygons={sources['jurisdiction_polygons']}")
    print(f"real_records_authorized={str(allowed).lower()}")
    print(f"pilot_real_records_allowed={str(allowed).lower()}")
    print('closes_g_review=false')
    print(decision['reason'])
    return 2


if __name__ == '__main__':
    sys.exit(main())
