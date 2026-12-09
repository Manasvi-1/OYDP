# Sprint status

**Sprint focus (historical 2026-12-04):** Phase 0 ledger matched clean `origin/main` @ `078e5a6`. Dedup (PR #45) and `/showcase` (PR #46) were on main.  
**Current tip:** `origin/main` includes E04/E05 partial slices through PR #60/#70 (`024`–`026`). Prefer `docs/ENGINE_REGISTER.md` over this dated sprint note.  
**Date:** 2026-12-09 docs sync. Tests for this refresh were not re-run here.

## Goals

| Goal | State |
| --- | --- |
| Wire Next.js CSP middleware (AUD / presentation) | Done (PR #38) |
| Close OpenAPI AUD-001 drift | Done (`export_active_openapi.py --check`) |
| Migration 020 audit/source/assertion gates | Implemented; portable PG **250 passed** |
| T-NEXT-011 web graph/conflicts | **VERIFIED** on main (PR #37) |
| T-NEXT-012 web attribution write/display | Done on PR #38 branch (API already had PUT) |
| Withdrawn-source conflicts for docs/reviews | Done (API 0.17.0) |
| Process-local rate limit + docs exposure posture | Done (honest non-distributed) |
| Active PostGIS 16 CI lane | **CI-proving** (`T-NEXT-009`). Run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) on `3c6ec76`: 294 cases, 0 skipped, 0 failed. Not production acceptance. |
| Membership-revoke session posture | Done on main (PR #41). Live IdP revocation still blocked |
| Evidence conflict dispositions | VERIFIED on main (PR #43/#44) |
| Property dedup candidates (no auto-merge) | On main (PR #45, API 0.20.0, migration 023). CI jobs passed. Local 161/118/web 54 not re-run |
| `/showcase` | On main (PR #46). Evidence label **static mockup**. Not an engine |
| E04 Living Property Passport / E05 Ownership Action Engine | **Partial** on current main (`024`/`026`). Historical sprint treated them as Planned |
| Live Keycloak verification | Blocked |
| Next.js 15.5.29 (PR #42) | MERGEABLE, separate dependency. Not folded into the ledger PR |
| GA readiness | Not in sprint — gates open |

## In flight

- This docs branch records main. It does not change runtime.
- PR #42 remains open for a separate dependency review.
- PR #39 and PR #40 are stale and CONFLICTING. Supersede and close them. #39's OpenTelemetry 1.45.2 bump is already on main (`27fc8cd`). #40's close must leave T-NEXT-009 open.

## Carry-over

- Automatic property merge (out of scope until designed).
- T-NEXT-009 is CI-proving only — not production acceptance.
- Scanner adapter, live IdP, independent review, distributed rate limiting.
- Engines E02 and E06–E13 still planned. E03/E04/E05 are partial on main.
- Four regions stay commitments: Bengaluru Urban, Bengaluru Rural, other Karnataka districts, Hyderabad.
- `apps/web/README.md` still says API 0.19.0. `BUILD_PLAN.md` still describes pre-#45 main.
