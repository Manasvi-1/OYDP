# Test evidence

Only executed results are recorded. Skipped suites are named. Passing tests are not production approval.

## 2026-12-05 — Phase 1 synthetic Bengaluru Urban walkthrough

Branch start: `origin/main` @ `078e5a605955cb2c2a3ac7675819d63bc96db6a6`, rebased onto `afb5aef2e798155e0472222972ad10a038118d49`. Interpreter: `C:\Users\WorkstationAdmin\OYDP\.venv` Python 3.11.9. Portable PostgreSQL **16.15** @ `127.0.0.1:55432`. Database `oydp_walkthrough_test` dropped and recreated before the integration regression. Docker not used. Web not modified. Script SHA-256 `d588914c19ae9c7056c41fb1d4a9fe0d25a948cce67a9bddca13ee65760f3483`. Counts below were executed at `078e5a6` and were not re-run on `afb5aef` in that session.

```text
PYTHONPATH=apps/api;. .\.venv\Scripts\python.exe -m pytest -q apps/api/tests
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_walkthrough_test
PYTHONPATH=apps/api;. .\.venv\Scripts\python.exe -m pytest -q tests/integration
.\.venv\Scripts\python.exe scripts/export_active_openapi.py --check
.\.venv\Scripts\python.exe scripts/secret_scan_light.py
.\.venv\Scripts\python.exe -m compileall -q apps/api/app scripts tools/dev_oidc.py
OYDP_WALKTHROUGH_ALLOW=yes TEST_DATABASE_URL=... RUNTIME_DATABASE_PASSWORD set
.\.venv\Scripts\python.exe scripts/phase1_synthetic_walkthrough.py
```

**Result:** API units **167 passed**, 0 failed, 0 skipped, 1 Starlette/`httpx` deprecation warning. Fresh-database integration **119 passed**, 0 failed, 0 skipped, 1 warning (75.15s). OpenAPI contract matches. `SECRET_SCAN_HITS 0`. Compile exit 0. CLI walkthrough **passed**, 23/23 steps, ceiling `023_property_dedup_candidates.sql`. npm test/typecheck/build not run. This walkthrough did not run PostGIS. Playwright browser CI is the adjacent lane from PR #49, not this script. Live IdP not run.

## 2026-12-04 — Playwright CI on a dedicated disposable database

Branch: `feat/phase1-pr3-playwright-ci` from `origin/main` @ `078e5a605955cb2c2a3ac7675819d63bc96db6a6`. Portable PostgreSQL 16.15 @ `127.0.0.1:55432`, database `oydp_pr3_web_e2e`. That database is not `oydp_security_test`. Docker was not used. Loopback DevOidc only. Synthetic subjects `alice` and `mallory`.

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests/test_web_e2e_database_guard.py
cd apps/web && npm test && npm run typecheck
OYDP_WEB_E2E_ALLOW=yes TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_pr3_web_e2e python scripts/run_web_e2e.py
python scripts/secret_scan_light.py
```

**Result:** database-name guard **8 passed**, 0 failed, 0 skipped. `npm test` **56 passed**, 0 failed, 0 skipped. `npm run typecheck` exit 0. Playwright **5 passed** (`e2e/security.spec.mjs`, `e2e/journey.spec.mjs`), 0 failed, 0 skipped, about 21s after the Next production build. `e2e/workspace.spec.mjs` was not invoked: it targets the retired single-page client and `scripts/web_e2e_api.py` JWKS substitution. `secret_scan_light.py` → `SECRET_SCAN_HITS 0`. Re-prove the disposable Playwright job on GitHub after the RefreshForm fix. Live IdP was not run. Not production approval.

## 2026-12-04 — Active PostGIS 16 CI lane (contract tests only)

Branch: `feat/phase1-pr2-active-postgis-ci` from `origin/main` @ `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (merged PR #48). Interpreter: `C:\Users\WorkstationAdmin\OYDP\.venv`. Docker CLI is not on PATH, so `scripts/active_postgis_ci.py` and `tests/integration` were not executed locally.

```text
$env:PYTHONPATH = 'apps/api;.'
python -m pytest -q apps/api/tests --junitxml=test-results/api-units.xml
python scripts/check_test_report.py test-results/api-units.xml
python scripts/secret_scan_light.py
```

**Result:** API units **176 passed**, 0 failed, 0 skipped, 1 Starlette/`httpx` deprecation warning. JUnit guard: `Acceptance report verified: 176 cases; zero skips/failures`. `SECRET_SCAN_HITS 0`. PostGIS proof and `tests/integration` were not executed on this workstation (no Docker CLI).

### GitHub evidence (same branch, commit `3c6ec76`)

[Active database security run 47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) passed in 47s. Downloaded artifact `database-security-results/database.xml`: **294** cases, 0 skipped, 0 failed. The proof step (`scripts/active_postgis_ci.py`) succeeded before pytest. **T-NEXT-009 = CI-proving** on that commit. Not production acceptance.

## 2026-12-04 — Phase 0 docs refresh (no suites executed)

Branch `docs/phase0-build-ledger-refresh` from clean `origin/main` @ `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (merged PR #47). Documentation only in that session.

**Not executed in Phase 0:** local pytest/npm/OpenAPI/secret scan/PostGIS/live IdP/scanner. **Looked up:** `gh pr checks` pass for PR #45 and #46 on the four jobs (active DB then used `postgres:16`). `/showcase` remains a **static mockup**.

## 2026-11-26 — Disposition web UI

Branch: `feat/evidence-conflict-disposition` (PR #43) continuing from API tip `c8690df`. Working directory `apps/web` after `npm ci`.

```text
npm test
npm run typecheck
npm run build
```

**Result:** `npm test` → **52 passed**, 0 failed, 0 skipped. `npm run typecheck` → exit 0. `npm run build` → exit 0 (Next.js 15.5.28). API/DB pytest not re-run (no API/DB change in this web slice). PostGIS / live IdP not run.

## 2026-11-26 — Evidence conflict disposition (migration 022)

Branch: `feat/evidence-conflict-disposition` from `origin/main` @ `32b348a`. System Python 3.11 with `sys.path` insert for `apps/api` (this interpreter's `python311._pth` ignores `PYTHONPATH`). Portable PostgreSQL **16.15** @ `127.0.0.1:55432`. Fresh database `oydp_disposition_test`. Docker not used. Web not modified.

```text
python -c "...pytest.main(['-q','apps/api/tests','tests/integration'])"
# with TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_disposition_test
python scripts/export_active_openapi.py --check
python scripts/secret_scan_light.py
```

**Result:** Combined active suite **273 passed**, 0 failed, 0 skipped, 1 Starlette/`httpx` deprecation warning. OpenAPI contract matches. `SECRET_SCAN_HITS 0`. npm test/typecheck/build not run. PostGIS / T-NEXT-009 not run. Live IdP not run.

## 2026-11-17 — Membership session posture (migration 021)

Branch: `feat/membership-session-posture` from `origin/main` @ `d960308`. Interpreter: repo `.venv` (system `python` is isolated by `python311._pth` and ignores `PYTHONPATH`). Portable PostgreSQL **16.15** @ `127.0.0.1:55432`. Fresh database `oydp_membership_session_test`. Docker not used. Web not modified.

```text
PYTHONPATH=apps/api;. .\.venv\Scripts\python.exe -m pytest -q apps/api/tests
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_membership_session_test
PYTHONPATH=apps/api;. .\.venv\Scripts\python.exe -m pytest -q tests/integration
.\.venv\Scripts\python.exe scripts/export_active_openapi.py --check
.\.venv\Scripts\python.exe scripts/secret_scan_light.py
```

**Result:** API units **152 passed**, 0 failed, 0 skipped, 1 Starlette/`httpx` deprecation warning. Integration **116 passed**, 0 failed, 0 skipped, 1 warning. OpenAPI contract matches. `SECRET_SCAN_HITS 0`. npm test, typecheck, and web build were not run. PostGIS / T-NEXT-009 not run. Live IdP not run.

## 2026-11-12 — PR #38 portable PG acceptance (migration 020)

Branch: `security/web-csp-and-repo-presentation` @ `d91c12a` (+ ledger update). Portable PG 16.15 @ `127.0.0.1:55432`, DB `oydp_security_test` recreated. Docker CLI absent.

```text
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/oydp_security_test
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database-local.xml
python scripts/check_test_report.py test-results/database-local.xml
python scripts/export_active_openapi.py --check
python scripts/secret_scan_light.py
```

**Result:** **250 passed**, 0 skipped, 0 failed; guard verified; OpenAPI matches; `SECRET_SCAN_HITS 0`. PostGIS / T-NEXT-009 still blocked.

## 2026-11-11 — T-NEXT-004 document attribution

Branch: `feat/document-attribution`. Portable PG 16.15 @ `127.0.0.1:55432`, DB `oydp_security_test` recreated.

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database-local.xml
python scripts/check_test_report.py test-results/database-local.xml
```

**Result:** **240 passed**, 0 skipped, 0 failed; guard verified; OpenAPI matches; secret scan 0 hits.

## 2026-11-11 — T-NEXT-001 local disposable PostgreSQL (portable 16.15)

**Environment:** Portable PostgreSQL 16.15 at `%LOCALAPPDATA%\Temp\oydp-pg` listening on `127.0.0.1:55432` (trust). Database `oydp_security_test` dropped/recreated before each full run. Docker CLI not on PATH; Docker Desktop engine pipe unavailable. System PostgreSQL 17 on 5432 not used (password unknown). Active migrations use `pgcrypto` only — PostGIS not required for this suite (same as CI `postgres:16`).

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database-local.xml
python scripts/check_test_report.py test-results/database-local.xml
```

**Baseline on main `5685dc1`:** 238 passed, 0 skipped, 0 failed; guard verified.  
**IDOR only:** `tests/integration/test_z_cross_tenant_idor.py` → 8 passed.  
**After claim→source (`feat/claim-source-attribution`):** 238 passed, 0 skipped, 0 failed; guard verified; OpenAPI check matches; `secret_scan_light` → 0 hits.

## 2026-11-11 — Document route MFA follow-on

Branch: `security/document-route-mfa-gates` @ post-`328edc6`.

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests
```

**Result:** 131 passed, 0 failed, 0 skipped (adds `test_document_route_mfa_gates.py`, 5 cases).

## 2026-11-11 — This session (Windows workstation)

Environment: Python `.venv`, `PYTHONPATH` with `;` separators (`apps/api` + repo root). No Docker. `TEST_DATABASE_URL` unset.

### Active API unit suite

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests
```

**Result:** 126 passed, 0 failed, 0 skipped, 1 warning (Starlette TestClient/`httpx` deprecation).  
Includes new `test_mfa_route_gates.py` (10 passed). Later follow-on raised suite to 131 — see above.

### Reference foundation (separate discovery)

```text
PYTHONPATH=. python -m pytest -q tests/test_api.py tests/test_database.py tests/test_foundation.py
```

**Result:** 50 passed, 37 skipped, 13 subtests passed, 1 warning.  
Skips: native PostGIS/database cases without local DB — **not counted as pass**.

### OpenAPI + secret scan

```text
python scripts/export_active_openapi.py --check
→ Active OpenAPI contract matches

python scripts/secret_scan_light.py
→ SECRET_SCAN_HITS 0
```

### Active integration (not executed)

```text
PYTHONPATH=apps/api;. python -m pytest -q apps/api/tests tests/integration
```

**Blocker:** Docker unavailable; `TEST_DATABASE_URL` unset. IDOR suite file is present after merge but **not re-verified locally**.

### CI snapshot (PR #22 prior head `0c496a3`)

| Workflow | Conclusion |
| --- | --- |
| Active API smoke | SUCCESS |
| Active database security | SUCCESS |
| Reference foundation checks | SUCCESS |
| web workspace | SUCCESS |

Post-push CI for merge+new tests must be re-checked before merge.

### Historical CI cited (not re-run here)

- IDOR / DB acceptance: 223 passed @ `fc25eed` (SF-007 register).
- Earlier registers in `docs/implementation/VERIFICATION_REGISTER.md`.
