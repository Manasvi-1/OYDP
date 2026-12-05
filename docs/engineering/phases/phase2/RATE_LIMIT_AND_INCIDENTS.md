# Rate limit and incident ownership

Phase 2 design for G-RATELIMIT / P2-3. The limiter in `apps/api/app/rate_limit.py` is process-local. It is not an edge or multi-worker control, and it is not a DDoS claim. Accountable role: **repository owner**. Named person: **UNASSIGNED**. `scripts/phase2_rate_limit_gate.py` prints the process-local harness as READY and the gate as BLOCKED, then exits 2.

## Current control

| Item | Behavior |
| --- | --- |
| Where | HTTP middleware `abuse_throttle` in `apps/api/app/main.py` |
| Methods | `POST`, `PUT`, `PATCH`, `DELETE`. `GET /healthz` is not charged |
| Key | SHA-256 prefix of the `Authorization` value, or client host if that header is empty, plus method and path |
| Window | `OYDP_RATE_LIMIT_WINDOW_SECONDS` (default 60). Values below 1 fail closed with 503 |
| Budget | `OYDP_RATE_LIMIT_MAX` (default 120) per key per window. Same fail-closed rule |
| Disable | `OYDP_RATE_LIMIT=0` |
| Storage | `ProcessLocalLimiter` deque in the API process, guarded by a thread lock |
| Over budget | 429 `Too many requests` |

Tests: `apps/api/tests/test_rate_limit.py` and `apps/api/tests/test_rate_limit_workers.py`.

Two `ProcessLocalLimiter` instances do not share buckets. Two worker processes are two instances, so the effective budget is about `workers × OYDP_RATE_LIMIT_MAX`. That test is the evidence for the gap. It is not a fix.

## Multi-worker design (not built)

Build this only with tests against the chosen backend. Do not add a client, a dependency, or a success path in this repository until those tests run.

1. Preferred placement is a single counter in front of the workers (gateway or reverse proxy), using the same caller key. The API process limiter can stay as a second, smaller local cap.
2. Alternative placement is a shared store keyed by the same caller key, with one increment and a TTL equal to the window. Redis is an acceptable store when operations provides it. The application database is a poor store: limit checks would add load and couple abuse control to tenant data.
3. If the shared store is unreachable, fail closed with 503 `Invalid rate limit configuration` or a dedicated unavailable response. Do not fall open to unlimited traffic.
4. Keep `OYDP_RATE_LIMIT=0` as an explicit local-dev switch. Do not make it the default.
5. Publish the worker count next to the budget in the runbook so the effective limit is `workers × max` only while the shared store is absent.

No shared backend is configured in this commit.

## Monitoring

No metrics pipeline, alert route, or dashboard is attached to the limiter. A 429 in one process is not an incident signal across workers. Monitoring stays BLOCKED until operations names the sink and the person who reads it. Do not treat a log line in a unit test as that sink.

## Incident ownership

No on-call rota is staffed. The role is accountable for the next step. A role name is not a named person and is not a completed drill. Every named person below is UNASSIGNED.

| Incident | Accountable role | Named person | First code fact | Status |
| --- | --- | --- | --- | --- |
| Identity provider unreachable, or a live token still accepted after membership revoke | repository owner | UNASSIGNED | Application not-before checks are not provider revocation (SF-006). Gate: `scripts/phase2_live_idp_gate.py` | BLOCKED |
| Scanner timeout, quarantine growth, or a request to mark files clean by hand | repository owner | UNASSIGNED | Absent, timeout, and unexpected scanner results stay quarantined. Content download requires `scan_state=pass` | Harness READY fail-closed; product scanner BLOCKED |
| Suspected cross-tenant document read | repository owner | UNASSIGNED | Ciphertext AAD includes tenant, property, and document ids. Wrong-tenant open fails in the harness | Harness READY for the crypto gate; pilot records BLOCKED |
| Privacy deletion, retention, or legal hold | counsel, with repository owner for the change | UNASSIGNED | `deletion_allowed` is false. Checklist: `RETENTION_CONSENT_LEGAL_HOLD.md` | BLOCKED |
| Rate-limit bypass under more than one worker | repository owner | UNASSIGNED | Separate limiter instances do not share a budget | Harness READY; shared limiter and monitoring BLOCKED |
| Suspected vulnerability report | repository owner | UNASSIGNED | Private report path in `docs/security/README.md` | Process described; no staffed SOC; BLOCKED |

## Adding a tighter limit later

Change the limiter only together with tests that show: under-budget requests pass, the next request is 429, a bad configuration is 503, `GET /healthz` stays unmetered, and two workers either share one counter or the runbook states the multiplied budget. A design paragraph alone is not that change.
