# Phase 2 pilot qualification gate register

Base commit: `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (`origin/main` at the time this branch was cut).

This register is scaffolding. It does not enroll a live identity provider, attach a malware product, obtain counsel sign-off, or complete an independent security review. Phase 1 synthetic work can finish without these external gates.

| Status | Meaning |
| --- | --- |
| CODE_READY | Harness, checklist, or process-local control exists and is covered by tests in this commit |
| BLOCKED | Named owner must supply evidence this repository does not contain |

`closes_sf_006`, `closes_sf_003`, `closes_g_review`, and `pilot_real_records_allowed()` stay false in code.

## Grandchild status

| ID | Work | Code-ready in this commit | Blocked | Owner |
| --- | --- | --- | --- | --- |
| A / P2-1 | Auth, OIDC, MFA | DevOidc kid `dev-1` is classified `synthetic_dev_oidc`. `scripts/phase2_live_idp_gate.py` refuses to treat that issuer as live. Existing `apps/api/tests/test_dev_oidc.py` still checks the synthetic code flow, `amr`, and `auth_time`. | Live IdP enrollment, `auth_time` from that provider, and provider revocation (SF-006) | repository owner |
| B / P2-2 | Scanner and quarantine | `FakeScanner` covers clean (`pass`), flagged (`fail`), timeout (stay `quarantined`), retry as a new attempt, and wrong-tenant ciphertext (AAD). `get_document_scanner()` remains `None`. An always-pass probe is `REJECTED`. | Named malware product and a scan that is allowed to release bytes (SF-003) | repository owner |
| C / P2-5 | Retention, consent, legal hold | Checklist below. Consent in schema `012` is `passport_export` only. `deletion_implemented()` is false, so `deletion_allowed` is false. | Counsel sign-off, retention schedule, legal hold, deletion, and restore drills | counsel |
| D / P2-3 | Rate limit and incidents | `ProcessLocalLimiter` is tested, including two instances that do not share a budget. Design and incident roles are documented. Invalid window configuration fails closed with 503. | Shared multi-worker or edge limiter, and a staffed incident rota | repository owner |
| E / P2-6 | Bengaluru Urban pilot | Review checklist and `assess_pilot_review`. Self-review and any geography other than Bengaluru Urban are `REJECTED`. | Named independent security review. Real records stay forbidden | independent security reviewer |

## Commands

Synthetic and harness checks (no database):

```text
PYTHONPATH=apps/api:. python -m pytest apps/api/tests/test_phase2_gates.py apps/api/tests/test_scanner_harness.py apps/api/tests/test_rate_limit.py apps/api/tests/test_rate_limit_workers.py apps/api/tests/test_dev_oidc.py apps/api/tests/test_documents.py
```

Gates. Each exits 2 while the external dependency is absent. They print `BLOCKED` and `closes_*=false`.

```text
PYTHONPATH=apps/api:. python scripts/phase2_live_idp_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_scanner_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_review_gate.py
```

Live IdP exit 0 requires `scripts/verify_live_keycloak_mfa.py` to verify a non-`dev-1` token and `OYDP_IDP_REVOCATION_OBSERVED=1`. That exit still prints `closes_sf_006=false`. A human updates `docs/engineering/SECURITY_STATUS.md` only after that evidence exists. This commit does not set the variable.

## What this commit does not authorize

- Production or shared-demo authentication
- Release of document bytes
- Deletion, retention expiry, or legal-hold enforcement
- Loading real Bengaluru Urban (or any other) property records
- An independent review, a government integration, title verification, or GA

## Evidence from this worktree

Command, from `C:\Users\WorkstationAdmin\.cursor\worktrees\phase2-pilot-b4c7e1a3`, using `C:\Users\WorkstationAdmin\OYDP\.venv\Scripts\python.exe`:

```text
PYTHONPATH=apps/api:. python -m pytest -q apps/api/tests/test_phase2_gates.py apps/api/tests/test_scanner_harness.py apps/api/tests/test_rate_limit.py apps/api/tests/test_rate_limit_workers.py apps/api/tests/test_dev_oidc.py apps/api/tests/test_documents.py
```

Result: **69 passed, 0 failed, 0 skipped**, 1 existing Starlette/`httpx` deprecation warning, 11.15s. No database.

Each gate script, with `OIDC_ISSUER=http://127.0.0.1:9/realms/oydp` and no token file:

| Script | Exit | Printed |
| --- | --- | --- |
| `scripts/phase2_live_idp_gate.py` | 2 | `live_idp=BLOCKED`, owner `repository owner`, `closes_sf_006=false` |
| `scripts/phase2_scanner_gate.py` | 2 | `real_scanner=BLOCKED`, `closes_sf_003=false` |
| `scripts/phase2_review_gate.py` | 2 | `status=BLOCKED`, `real_records_authorized=false`, `closes_g_review=false` |

The full active suite (`tests/integration`) was not re-run. This change does not add a migration or an API route. `apps/api/app/main.py` only documents the existing process-local throttle.

## Related pages

- `docs/engineering/phases/phase2/RETENTION_CONSENT_LEGAL_HOLD.md`
- `docs/engineering/phases/phase2/RATE_LIMIT_AND_INCIDENTS.md`
- `docs/engineering/phases/phase2/BENGALURU_URBAN_PILOT_REVIEW.md`
- `docs/engineering/KNOWN_GAPS.md` (G-IDP, G-SCAN, G-PRIVACY, G-RATELIMIT, G-REVIEW remain open)
- `docs/implementation/IDENTITY_GATE.md`
