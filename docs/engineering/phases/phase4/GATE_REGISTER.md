# Phase 4 gate register

Refreshed against `origin/main` `afb5aef2e798155e0472222972ad10a038118d49`. The first package commit was `1a5abc191339c875ee6a4dfc52b8d4746619aa66` on `078e5a605955cb2c2a3ac7675819d63bc96db6a6`.  
Labels: every engine below is `planned`. The E10 arithmetic module is a separate, narrower label recorded in [04-e10-feasibility.md](04-e10-feasibility.md).

A gate closes only when the evidence column names a command that was executed on the commit that claims the closure, with passed and skipped counts. Historical `BUILD_LEDGER.md` counts do not close a Phase 4 gate.

## Predecessor — active PostGIS

| Gate | Required to leave `planned` for E07 or E12 | Status | Evidence on `afb5aef` |
| --- | --- | --- | --- |
| G4-POSTGIS-CI | `T-NEXT-009` (merged PR #48) proves the active service on a PostGIS 16 image: extension present, `infra/db` applied by `scripts/migrate.py`, checksum replay, and `oydp_app` tenant denial, with the active suite at zero skips | **CI-proving** | `.github/workflows/database-security.yml` uses `postgis/postgis:16-3.4`. `scripts/active_postgis_ci.py` creates the extension on disposable databases and refuses any PostGIS other than 3.4 on PostgreSQL 16. [Run 47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) on `3c6ec76c7b8f5ea920662847de3af6faa39c1611`: 294 cases, 0 skipped, 0 failed. That commit is an ancestor of `afb5aef`. This is not production acceptance and not E07. |
| G4-POSTGIS-SCHEMA | An `infra/db` migration applied by `scripts/migrate.py` stores product geometry, and spatial tests of that migration were executed with zero skips | **Not met** | `infra/db/001_property_identity.sql` runs `CREATE EXTENSION IF NOT EXISTS pgcrypto` only. No `infra/db` file contains PostGIS, `geometry`, or `geography`. The CI script's `CREATE EXTENSION` is outside the migration ledger. Reference `checks.yml` (`postgis/postgis:17-3.5`, schema `oydp`) and `scripts/bootstrap_db.py` are the frozen tree. Playwright `web.yml` still uses `postgres:16`. None of those are this gate. |

E07 stays `planned` until G4-POSTGIS-SCHEMA and the E07 exits in [01-e07-spatialledger-gis.md](01-e07-spatialledger-gis.md) are met. G4-POSTGIS-CI does not ship E07. Meeting G4-POSTGIS-SCHEMA alone does not ship E07.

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

**Result on the Phase 4 refresh:** 29 passed, 0 failed, 0 skipped. The earlier package commit recorded 21 passed for the same file. The added cases cover half-even money, a missing break-even input, zero fixed cost, an IRR outside `[-0.9, 10]`, an absolute shock replayed through `net_present_value`, shock index and size limits, and rejection of a bare string or bytes as cash flows. No case introduces a price, a place, or a default rate.

Not executed on this commit: `apps/api/tests` as a whole, `tests/integration`, OpenAPI check, secret scan, web unit/typecheck/build, `database-security.yml`, `checks.yml`. Those runs were not required to add an unmounted module and markdown. They remain required before any engine exit is claimed.

## Exit criteria for the phase

Milestone 3 in `docs/ROADMAP.md` stays unchecked until every item below is met. Item 1 is already true and does not close the phase. Items 2–10 are open.

1. G4-POSTGIS-CI stays **CI-proving**, with the command, commit, passed count, and skipped count in `docs/engineering/TEST_EVIDENCE.md`. That record is run 47291868961 on `3c6ec76`: 294 passed, 0 skipped. It does not check Milestone 3.
2. G4-POSTGIS-SCHEMA is met on the active tree. A `CREATE EXTENSION` that lives only in `scripts/active_postgis_ci.py`, and any migration that runs only on the reference `oydp` schema, do not count.
3. G4-E07, G4-GEO, G4-AUTHZ, and G4-NO-GOV are met together. E07 is still `planned` if any one of them is open.
4. G4-E12 is met only after G4-E07. The twin response states that the geometry is dated and is not a current legal boundary.
5. G4-E08 is met without a guaranteed-value string and without treating asking prices as completed sales.
6. G4-E09 is met with the architect-required notice on every concept payload. No status value means approval.
7. G4-E10 is met by a persisted, replayable worksheet. The pure functions staying green does not check the roadmap box.
8. G4-VERIFY is a fresh active-suite run with zero skips on each new surface, plus web checks when a screen ships.
9. `ENGINE_REGISTER`, `/engines`, `TRACEABILITY.md`, and this register move in the same change, and only to a label the run supports.
10. No public deploy, title claim, official integration, or independent-review claim is attached to the phase.
