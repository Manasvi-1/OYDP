#!/usr/bin/env python3
"""Phase 2 rate-limit and operations gate.

The process-local limiter harness is READY. A shared multi-worker limiter,
monitoring, and a named incident owner are BLOCKED. This revision exits 2.
It is not a DDoS control and it does not authorize real records.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'apps' / 'api'
for entry in (str(ROOT), str(API)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from app.phase2_gates import rate_limit_ops_status


def main() -> int:
    decision = rate_limit_ops_status()
    print(f"gate={decision['gate']}")
    print(f"status={decision['status']}")
    print(f"owner={decision['owner']}")
    print(f"named_person={decision['named_person']}")
    print(f"process_local_harness={decision['process_local_harness']}")
    print(f"shared_limiter={decision['shared_limiter']}")
    print(f"monitoring={decision['monitoring']}")
    print(f"incident_rota={decision['incident_rota']}")
    print(f"pilot_real_records_allowed={str(decision['pilot_real_records_allowed']).lower()}")
    print(decision['reason'])
    return 2


if __name__ == '__main__':
    sys.exit(main())
