# Phase 2 pilot qualification gate register

Base: `origin/main` `afb5aef2e798155e0472222972ad10a038118d49` (merge of PR #49). Harnesses from open PR #51 (`c16f2ed`, branch `docs/phase2-pilot-qualification-gates`) are carried onto this main and strengthened here. PR #51 was conflicting on `docs/engineering/KNOWN_GAPS.md` and is not merged. This page does not merge it and does not approve a pilot.

This register is scaffolding. It does not enroll a live identity provider, attach a malware product, obtain counsel sign-off, or complete an independent security review. Phase 1 synthetic work can finish without these external gates.

| Word | Meaning in this register |
| --- | --- |
| READY | A fail-closed harness or process-local control exists and is covered by tests in this revision |
| BLOCKED | The pilot gate is not satisfied. A named person must supply evidence this repository does not contain |
| UNASSIGNED | No person has accepted the accountable role |
| OPERATOR_ATTESTED | Caller-supplied inputs covered every IdP dimension. Still not closure, and not used as a success exit by the gate script |

`closes_sf_006`, `closes_sf_003`, `closes_g_review`, `closes_g_privacy`, and `pilot_real_records_allowed()` stay false in code. Do not mark a grandchild gate CLOSED from a harness result. There is no success exit (exit 0) on the Phase 2 gate scripts in this revision. `OYDP_IDP_REVOCATION_OBSERVED` is ignored.

## Owner assignment

Accountable roles are fixed. Named people are not. A manifest or a review-shaped dict does not fill the named-person column.

| ID | Grandchild | Accountable role | Named person | Harness | Gate status |
| --- | --- | --- | --- | --- | --- |
| idp-mfa | IdP/MFA | repository owner | UNASSIGNED | READY | BLOCKED |
| scanner | Scanner | repository owner | UNASSIGNED | READY | BLOCKED |
| retention-counsel | Retention/counsel | counsel | UNASSIGNED | READY | BLOCKED |
| rate-limit-ops | Rate-limit/ops | repository owner | UNASSIGNED | READY | BLOCKED |
| bengaluru-urban-review | Bengaluru Urban + security review | independent security reviewer | UNASSIGNED | READY | BLOCKED |

## Grandchild evidence still required

| ID | What the harness already checks | What stays blocked |
| --- | --- | --- |
| idp-mfa / P2-1 | DevOidc kid `dev-1` is `synthetic_dev_oidc`. Partial live inputs, including revocation without enrollment, signing-key rotation, and stale-session rejection, stay `BLOCKED`. A full input set can print `OPERATOR_ATTESTED` and still leaves SF-006 open. In-repository evidence files are rejected. | Live enrollment, MFA `amr` and `auth_time` from that provider, provider revocation, signing-key rotation, and stale-session rejection |
| scanner / P2-2 | `FakeScanner` covers clean, flagged, timeout, retry, and wrong-tenant ciphertext. An always-pass probe is `REJECTED`. `storage_key_rotation_holds` shows a new 32-byte key does not open the previous seal. `get_document_scanner()` is still none. | A named malware product, and an operated storage-key rotation |
| retention-counsel / P2-5 | `deletion_implemented()` and `counsel_signed()` are false, so deletion stays denied. `scripts/phase2_retention_gate.py` exits 2. | Counsel decision and tested workflows for retention, consent, legal hold, deletion, export, and restore |
| rate-limit-ops / P2-3 | `ProcessLocalLimiter` tests show two instances do not share a budget. Invalid window configuration fails closed with 503. | A shared multi-worker or edge limiter, monitoring, and a named incident owner |
| bengaluru-urban-review / P2-6 | `assess_pilot_review` rejects a missing record, self-review, and any geography other than Bengaluru Urban. Source rights and jurisdiction polygons are separate BLOCKED facts. A structurally complete record still forbids real records. | Source rights, an authoritative jurisdiction polygon, and a named independent review |

## Exit C

Exit C is **BLOCKED**. Named reviewers have not approved a scoped Bengaluru Urban pilot. `assess_exit_c()` reports that, and `pilot_real_records_allowed()` is false.

Blockers:

1. Live IdP enrollment, MFA claims, provider revocation, signing-key rotation, and stale-session rejection have no named evidence.
2. No malware product is configured. Storage-key rotation has not been operated.
3. Counsel has not signed retention, consent, legal hold, deletion, export, or restore.
4. Rate limiting is process-local. Monitoring and a named incident owner are absent.
5. Bengaluru Urban source rights, jurisdiction polygons, and an independent security review are absent.
6. No named reviewer has approved a scoped pilot, so real records stay forbidden.

The synthetic Phase 1 milestone does not close Exit C.

## Commands

Harness tests, no database:

```text
PYTHONPATH=apps/api:. python -m pytest apps/api/tests/test_phase2_gates.py apps/api/tests/test_scanner_harness.py apps/api/tests/test_rate_limit.py apps/api/tests/test_rate_limit_workers.py apps/api/tests/test_dev_oidc.py apps/api/tests/test_documents.py
```

Gates. Each exits 2. They print `BLOCKED`, `UNASSIGNED`, and `pilot_real_records_allowed=false`.

```text
PYTHONPATH=apps/api:. python scripts/phase2_live_idp_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_scanner_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_retention_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_rate_limit_gate.py
PYTHONPATH=apps/api:. python scripts/phase2_review_gate.py
```

## What this revision does not authorize

- Production or shared-demo authentication
- Release of document bytes by a real scanner
- Deletion, retention expiry, legal-hold enforcement, or a restore drill
- Loading real Bengaluru Urban (or any other) property records
- An independent review, a government integration, title verification, or GA
- Treating PR #51, this branch, or a green harness run as pilot approval

## Evidence from this worktree

Command, from `C:\Users\WorkstationAdmin\.cursor\worktrees\phase2-trackc-9f3c2a81`, using `C:\Users\WorkstationAdmin\OYDP\.venv\Scripts\python.exe` (Python 3.11.9):

```text
PYTHONPATH=apps/api:. python -m pytest -q apps/api/tests/test_phase2_gates.py apps/api/tests/test_scanner_harness.py apps/api/tests/test_rate_limit.py apps/api/tests/test_rate_limit_workers.py apps/api/tests/test_dev_oidc.py apps/api/tests/test_documents.py
python scripts/secret_scan_light.py
```

Result: focused harness file **75 passed, 0 failed, 0 skipped**, 1 existing Starlette/`httpx` deprecation warning, 9.43s. The same interpreter then ran the active API unit folder:

```text
PYTHONPATH=apps/api:. python -m pytest -q apps/api/tests
```

Result: **215 passed, 0 failed, 0 skipped**, same deprecation warning, 14.22s. No database. `secret_scan_light.py` printed `SECRET_SCAN_HITS 0`.

Each gate script, with `OIDC_ISSUER=http://127.0.0.1:9/realms/oydp`, `OYDP_IDP_REVOCATION_OBSERVED=1`, and no token file:

| Script | Exit | Printed |
| --- | --- | --- |
| `scripts/phase2_live_idp_gate.py` | 2 | `live_idp=BLOCKED`, `named_person=UNASSIGNED`, `idp_manifest=absent`, `revocation_env_ignored=true`, `closes_sf_006=false`, `pilot_real_records_allowed=false` |
| `scripts/phase2_scanner_gate.py` | 2 | `real_scanner=BLOCKED`, `storage_key_rotation=BLOCKED`, `key_rotation_harness=READY`, `closes_sf_003=false` |
| `scripts/phase2_retention_gate.py` | 2 | `status=BLOCKED`, `counsel_signed=false`, `closes_g_privacy=false`, harness `READY` |
| `scripts/phase2_rate_limit_gate.py` | 2 | `status=BLOCKED`, `shared_limiter=BLOCKED`, `monitoring=BLOCKED`, `incident_rota=BLOCKED`, process-local harness `READY` |
| `scripts/phase2_review_gate.py` | 2 | `status=BLOCKED`, `source_rights=BLOCKED`, `jurisdiction_polygons=BLOCKED`, `real_records_authorized=false`, `closes_g_review=false` |

The full active suite (`tests/integration`) was not re-run. This change does not add a migration or an API route. `apps/api/app/main.py` only documents the existing process-local throttle. No live IdP, malware product, counsel, or independent reviewer was contacted.

## Related pages

- `docs/engineering/phases/phase2/README.md`
- `docs/engineering/phases/phase2/RETENTION_CONSENT_LEGAL_HOLD.md`
- `docs/engineering/phases/phase2/RATE_LIMIT_AND_INCIDENTS.md`
- `docs/engineering/phases/phase2/BENGALURU_URBAN_PILOT_REVIEW.md`
- `docs/engineering/KNOWN_GAPS.md` (G-IDP, G-SCAN, G-PRIVACY, G-RATELIMIT, G-REVIEW remain open)
- `docs/implementation/IDENTITY_GATE.md`
