# Phase 1 PR4 — synthetic Bengaluru Urban apartment walkthrough

Repeatable acceptance of the active `apps/api` + `infra/db` path on the schema through migration 025. The apartment, parties, and file are synthetic. This is not a title check, a government record, a survey, or a production approval.

Start ref for this branch: `078e5a605955cb2c2a3ac7675819d63bc96db6a6`.

## What the script does

1. Refuses to start unless `OYDP_WALKTHROUGH_ALLOW=yes` and the database name contains `demo`, `e2e`, `test`, or `walkthrough`.
2. Requires migration 025 and refuses migration files or applied rows newer than 025.
3. Migrates `infra/db`, provisions `oydp_app`, and inserts three memberships with the migration owner. The API has no self-serve enrollment.
4. Signs in `walkthrough-owner`, `walkthrough-reader`, and `walkthrough-outsider` through DevOidc authorization-code + PKCE. The MFA checkbox sets `amr` and `auth_time`. It is not an authenticator and not a live identity provider.
5. Owner creates `[SYNTHETIC] Koramangala apartment 4B` in jurisdiction `Bengaluru Urban` and records an unverified user claim.
6. Owner grants the reader a time-limited read. The reader opens the property.
7. Owner opens a diligence request. The reader replies with a note. The note records the reply.
8. Owner uploads a tiny synthetic PDF. `scan_state` stays `quarantined`. The scanner route returns 503. Content download returns 403 and does not release bytes.
9. Export without consent returns 403. After `passport_export` consent, the packet returns `title_verified: false`, the unverified claim, and quarantined document metadata. The reader cannot export.
10. Owner revokes the reader. The reader then receives 404. The outsider receives 404 on their own tenant and 403 when they present the owner's tenant id. A missing token receives 401.
11. A valid owner token without MFA can read the property. The same token receives 403 at the MFA gate for correction, export, and scan requests.

Stdout is JSON evidence: head commit, SHA-256 of the script, database name only (no URL or password), migration ceiling, step statuses, and coverage limits. Tokens, the storage key, and file bytes are not printed.

## How to run

Use a disposable PostgreSQL database. The script provisions the cluster role `oydp_app`. Do not point it at a shared or production database.

Windows PowerShell:

```powershell
$env:OYDP_WALKTHROUGH_ALLOW = 'yes'
$env:TEST_DATABASE_URL = 'postgresql://postgres@127.0.0.1:55432/oydp_walkthrough_test'
$env:RUNTIME_DATABASE_PASSWORD = '<at-least-24-random-characters>'
$env:PYTHONPATH = 'apps/api;.'
python scripts/phase1_synthetic_walkthrough.py
```

The integration test runs the 26-step journey on schema 025 and checks MFA, access isolation, and the non-title export.

```powershell
$env:TEST_DATABASE_URL = 'postgresql://postgres@127.0.0.1:55432/oydp_walkthrough_test'
$env:PYTHONPATH = 'apps/api;.'
python -m pytest -q apps/api/tests/test_phase1_walkthrough_guards.py tests/integration/test_phase1_synthetic_walkthrough.py
```

Guard tests do not need a database. The integration test skips when `TEST_DATABASE_URL` is unset.

## Coverage limits

| In this run | Not in this run |
| --- | --- |
| Synthetic Bengaluru Urban label on one apartment | Official coverage, registry, survey, khata, or government integration |
| DevOidc loopback tokens with an MFA claim | Live Keycloak/OIDC enrollment, real MFA, or provider revocation |
| Unverified user claim and non-title export notice | Title verification, ownership proof, valuation, or approval |
| Quarantine and blocked download | A malware scanner, a `pass` scan, or a released file |
| Diligence request and note on the main API | Passport versions, ownership actions, invitations, collaboration evidence requests, offers, or payments |
| Cross-tenant 404 and non-member 403 | A claim that every future table has the same denial |
| Active API on schema 025 | This script's run of PostGIS, the Playwright browser journey, engines E02 and E04–E13 |

## Phase 1 milestone exit

**Synthetic engineering milestone: closed (2026-12-09, BB-01).**

The walkthrough covers the synthetic E01 journey and bounded diligence on schema **025**. That closes the Phase 1 **synthetic engineering** exit described in [`PHASE1_EXIT.md`](PHASE1_EXIT.md). It does **not** close release or pilot qualification. Dated decision: [`DECISION_LOG.md`](DECISION_LOG.md) (2026-12-09 BB-01).

**Still open (track separately from the synthetic milestone):**

- Broader evidence-graph depth beyond the current read-only projection
- Broader conflict UX and high-risk browser/route coverage beyond this journey
- Broader database-backed MFA negatives (this journey does use real DevOidc MFA, without overriding `require_mfa`)
- Remaining web surfaces outside the walkthrough and Playwright CI harness
- Production PostGIS acceptance. Main is **CI-proving** via PR #48 (run 47291868961, 294 cases, 0 skipped). That is not production acceptance.
- Playwright browser CI from PR #49 is an adjacent lane. It is not this walkthrough and not production acceptance.
- Live identity provider, production malware scanner, external audit archive, deletion/retention, and independent human review
- Remaining engine work in the engine register (E02, E06–E13; E03–E05 stay partial and non-title)

A passing run means these API calls returned the expected statuses on a disposable database. It is not production approval and it is not an independent security review.

## Historical evidence on schema 023 (2026-12-04)

Recorded before this documentation edit, against the script still hashed below. Head at execution was `078e5a605955cb2c2a3ac7675819d63bc96db6a6`. Portable PostgreSQL 16.15 on `127.0.0.1:55432`, database name `oydp_walkthrough_test`.

| Check | Result |
| --- | --- |
| Script SHA-256 | `d588914c19ae9c7056c41fb1d4a9fe0d25a948cce67a9bddca13ee65760f3483` |
| CLI walkthrough | passed, 23 steps |
| `apps/api/tests` | 167 passed, 0 failed, 0 skipped |
| `tests/integration` on a fresh database | 119 passed, 0 failed, 0 skipped |
| OpenAPI `--check` | match |
| `secret_scan_light.py` | `SECRET_SCAN_HITS 0` |

Historical note: at the 023 evidence date the synthetic milestone was still open. BB-01 (2026-12-09) closes the synthetic engineering milestone on the 025 baseline while leaving release gates open. Playwright on main remains adjacent browser CI, not this walkthrough.
