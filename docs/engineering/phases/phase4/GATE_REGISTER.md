# Phase 4 gate register

Baseline: `078e5a605955cb2c2a3ac7675819d63bc96db6a6`.  
Labels: every engine below is `planned`. The E10 arithmetic module is a separate, narrower label recorded in [04-e10-feasibility.md](04-e10-feasibility.md).

A gate closes only when the evidence column names a command that was executed on the commit that claims the closure, with passed and skipped counts. Historical `BUILD_LEDGER.md` counts do not close a Phase 4 gate.

## Predecessor — active PostGIS

| Gate | Required to leave `planned` for E07 or E12 | Status | Evidence on this baseline |
| --- | --- | --- | --- |
| G4-POSTGIS | `T-NEXT-009` (Phase 1 PR2, branch `feat/phase1-pr2-active-postgis-ci`) lands PostGIS in the **active** service: an `infra/db` migration applied by `scripts/migrate.py`, plus executed IDOR and spatial tests on that extension with zero skips | **Not met** | `IMPLEMENTATION_STATUS.md` lists `T-NEXT-009` as **BLOCKED** (no Docker). `infra/db/001_property_identity.sql` runs `CREATE EXTENSION IF NOT EXISTS pgcrypto` and no PostGIS statement. `database-security.yml` uses `postgres:16`. `checks.yml` and `scripts/bootstrap_db.py` enable PostGIS for the frozen `oydp/` schema and root `migrations/` only. That job is not active-API acceptance and is not E07. |

E07 stays `planned` until G4-POSTGIS is met and the E07 exits in [01-e07-spatialledger-gis.md](01-e07-spatialledger-gis.md) are met. Meeting G4-POSTGIS alone does not ship E07.

## Phase gates

| Gate | What closure requires | Status | Evidence |
| --- | --- | --- | --- |
| G4-E07 | Parcel or layer read with CRS, source, date, accuracy limit, and tenant RLS | **Not met** | No GIS route in `apps/api`. Engines page: planned, no workflow. `TRACEABILITY.md`: not implemented |
| G4-E08 | Range reproduced from stored licensed or manual inputs. Asking prices and completed sales are different fields. Sparse input returns a warning and no single “value”. No guaranteed value | **Not met** | No valuation route or table |
| G4-E09 | Stored concepts from user-entered dimensions, labeled as requiring a licensed architect. No approval flag | **Not met** | No studio route or table |
| G4-E10 | Persisted worksheet replays stored inputs through the published formulas. No model-produced money. No market series | **Not met** for the engine. **Partial** for formulas | `apps/api/app/feasibility.py` is not mounted and stores nothing. See the verification block below |
| G4-E12 | Two or more dated geometries on an E07 layer. A historical version cannot be read as the current legal boundary | **Not met** | Hard-depends on G4-E07 |
| G4-GEO | Jurisdiction guard for Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad, with source limits still shown inside coverage | **Not met** | No coverage check exists on a spatial write |
| G4-NO-GOV | No Bhoomi, e-Aasthi, K-RERA, or Bhu Bharati client, and a regression test that keeps it that way on the import path | **Open** | This commit adds no government client. Closure waits for the E07 import path and a negative test |
| G4-AUTHZ | Server-side authz, forced RLS, MFA on mutations, cross-tenant negatives on every new route | **Not met** | No new route |
| G4-VERIFY | GIS and financial product tests executed; AI concept output, if any later slice adds it, cites user constraints or abstains | **Not met** for product surfaces | Pure-function tests below are necessary for E10 and do not close this gate |

## Branch verification (does not close an engine gate)

Command executed on this worktree before commit, because this machine’s CPython 3.11 `python311._pth` ignores `PYTHONPATH`. The suite inserts `apps/api` on `sys.path` and runs the same file CI collects under `PYTHONPATH=apps/api:.`:

```text
python -c "import sys; sys.path.insert(0, r'apps/api'); import pytest; raise SystemExit(pytest.main(['-q','apps/api/tests/test_feasibility.py','--tb=line']))"
```

**Result:** 21 passed, 0 failed, 0 skipped.

Not executed on this commit: `apps/api/tests` as a whole, `tests/integration`, OpenAPI check, secret scan, web unit/typecheck/build, `database-security.yml`, `checks.yml`. Those runs were not required to add an unmounted module and markdown. They remain required before any engine exit is claimed.

## Exit criteria for the phase

All of the following are required before Milestone 3 can be checked in `docs/ROADMAP.md`. None are met.

1. G4-POSTGIS is met on the active tree, with the command, commit, passed count, and skipped count written into `docs/engineering/TEST_EVIDENCE.md`.
2. G4-E07, G4-GEO, G4-AUTHZ, and G4-NO-GOV are met together. E07 is still `planned` if any one of them is open.
3. G4-E12 is met only after G4-E07. The twin response states that the geometry is dated and is not a current legal boundary.
4. G4-E08 is met without a guaranteed-value string and without treating asking prices as completed sales.
5. G4-E09 is met with the architect-required notice on every concept payload. No status value means approval.
6. G4-E10 is met by a persisted, replayable worksheet. The pure functions staying green does not check the roadmap box.
7. G4-VERIFY is a fresh active-suite run with zero skips on each new surface, plus web checks when a screen ships.
8. `ENGINE_REGISTER`, `/engines`, `TRACEABILITY.md`, and this register move in the same change, and only to a label the run supports.
9. No public deploy, title claim, official integration, or independent-review claim is attached to the phase.
