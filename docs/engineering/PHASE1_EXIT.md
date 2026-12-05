# Phase 1 exit note

**Verdict: not closed.**

Active service remains `apps/api` + `infra/db`, public schema, role `oydp_app`. Frozen `oydp/` and root `migrations/` were not changed. This note does not claim title, government authority, valuation, development approval, or general availability.

## SHA

| Ref | Commit |
| --- | --- |
| `origin/main` before this walkthrough merge | `afb5aef2e798155e0472222972ad10a038118d49` (PR #49, after #47 and #48) |
| Walkthrough execution base | `078e5a605955cb2c2a3ac7675819d63bc96db6a6` |

The 23-step CLI and the 167/119 pytest counts below were executed at `078e5a6`. They were not re-run on `afb5aef` in that session. GitHub Actions on this pull request is the re-proof against the rebase.

## Commands

Walkthrough session (`PYTHONPATH=apps/api;.`, interpreter `C:\Users\WorkstationAdmin\OYDP\.venv`):

```text
python -m pytest -q apps/api/tests
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_walkthrough_test python -m pytest -q tests/integration
python scripts/export_active_openapi.py --check
python scripts/secret_scan_light.py
python -m compileall -q apps/api/app scripts tools/dev_oidc.py
OYDP_WALKTHROUGH_ALLOW=yes TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_walkthrough_test python scripts/phase1_synthetic_walkthrough.py
```

Adjacent browser CI (PR #49, not this script):

```text
OYDP_WEB_E2E_ALLOW=yes TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_pr3_web_e2e python scripts/run_web_e2e.py
```

PostGIS CI-proving lane (PR #48, not this script):

```text
python scripts/active_postgis_ci.py
python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database.xml
python scripts/check_test_report.py test-results/database.xml
```

## Coverage

| Check | Result | Where |
| --- | --- | --- |
| CLI walkthrough | passed, 23/23 steps, migration ceiling 023 | executed at `078e5a6` on `oydp_walkthrough_test` |
| `apps/api/tests` | 167 passed, 0 failed, 0 skipped | same session, not re-run on `afb5aef` |
| `tests/integration` | 119 passed, 0 failed, 0 skipped | same session, fresh disposable database |
| OpenAPI `--check` | match | same session |
| `secret_scan_light.py` | `SECRET_SCAN_HITS 0` | same session |
| Active PostGIS CI | 294 cases, 0 skipped, 0 failed | PR #48 run 47291868961 on `3c6ec76`. Label: **CI-proving** |
| Playwright | 5 passed locally on `oydp_pr3_web_e2e`; GitHub job is the browser lane | PR #49. Adjacent to this walkthrough |

Script SHA-256: `d588914c19ae9c7056c41fb1d4a9fe0d25a948cce67a9bddca13ee65760f3483`.

In scope: synthetic Bengaluru Urban apartment, DevOidc loopback, unverified claim, grant/revoke, diligence note, quarantined upload with blocked download, consent-gated export with `title_verified` false, cross-tenant denial. Out of scope for the walkthrough script: official records, live identity provider, malware scanner pass, migrations 024 and 025, engines E02 and E04–E13.

This branch also contains `infra/db/024_passport_and_ownership_actions.sql`. The walkthrough ceiling stays `023_property_dedup_candidates.sql`. `assert_migration_ceiling` refuses to start when a later migration file is present, including 025 when that file is in the tree. The 23-step pass in the table above is the historical run on a tree that ended at 023. It was not re-executed on this branch, and it does not cover passport versions, ownership-action tasks, invitations, or diligence evidence requests.

## Playwright

Playwright is adjacent browser CI. PR #49 runs `scripts/run_web_e2e.py` on a dedicated `oydp_web_e2e` database in the web workflow (`ubuntu-24.04`). It does not replace the API walkthrough, and a green browser job does not close Phase 1.

## Blockers

- P1-1 evidence-graph depth beyond the current read-only projection
- P1-2 conflict UX depth
- P1-3 broader database-backed MFA negatives
- P1-4 remaining web surfaces that are still API-only
- P1-5 production PostGIS acceptance (CI-proving only)
- Live identity provider, production scanner, external audit archive, deletion/retention, and independent human review
- Engines E02 and E04–E13 remain planned
