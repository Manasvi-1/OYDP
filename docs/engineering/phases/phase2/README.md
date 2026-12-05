# Phase 2 pilot qualification

Track C gate register for a future Bengaluru Urban pilot. This directory does not approve that pilot.

`app.phase2_gates.pilot_real_records_allowed()` is false. Every grandchild gate status is BLOCKED. Every named person is UNASSIGNED. Exit C is BLOCKED: named reviewers have not approved a scoped pilot.

Harness READY means a fail-closed check or process-local control exists in this revision. It does not mean the external dependency is done.

| Page | Grandchild |
| --- | --- |
| `PHASE2_GATE_REGISTER.md` | Owner assignment and Exit C blockers |
| `RETENTION_CONSENT_LEGAL_HOLD.md` | Retention, consent, legal hold, deletion, export, restore |
| `RATE_LIMIT_AND_INCIDENTS.md` | Process-local throttle, shared limiter, monitoring, incident roles |
| `BENGALURU_URBAN_PILOT_REVIEW.md` | Source rights, jurisdiction polygons, independent review |

Gate scripts, each exiting 2 while evidence is absent:

```text
PYTHONPATH=apps/api:. python scripts/phase2_live_idp_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_scanner_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_retention_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_rate_limit_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_review_gate.py
```

Synthetic DevOidc, `FakeScanner`, and an in-process storage-key check are engineering harnesses. They are not a live identity provider, a malware product, counsel, or an independent review.
