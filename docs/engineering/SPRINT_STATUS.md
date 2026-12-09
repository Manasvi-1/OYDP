# Sprint status

**Sprint focus:** BB-01 documentation baseline after Phase 1 synthetic engineering close on `origin/main` @ `2d0d2b0` (post-#63). Active OpenAPI **0.22.0**; schema **001–025**.  
**Date:** 2026-12-09. Docs refresh; tests were not re-run in this session.

## Goals

| Goal | State |
| --- | --- |
| Wire Next.js CSP middleware (AUD / presentation) | Done (PR #38) |
| Close OpenAPI AUD-001 drift | Done (`export_active_openapi.py --check`) |
| Migration 020 audit/source/assertion gates | Done |
| Active PostGIS 16 CI lane | **CI-proving** (`T-NEXT-009`, PR #48). Not production acceptance |
| Playwright browser CI | Done (PR #49); adjacent to synthetic walkthrough |
| Synthetic Bengaluru Urban walkthrough | Done on schema 025 (PRs #57/#63) |
| Membership-revoke session posture | Done (PR #41). Live IdP revocation still blocked |
| Evidence conflict dispositions + UI | Done (PRs #43/#59) |
| Property dedup candidates (no auto-merge) | Done (PR #45) |
| E04 passport versions / E05 ownership tasks | Partial on main (PR #60, migration 024) |
| E03 collaboration invitations / evidence requests | Partial on main (PR #62, migration 025) |
| Next.js 15.5.29 | Done (PR #42) |
| BB-01 doc drift (README/plan/readiness/traceability/walkthrough exit) | This branch |
| Live Keycloak verification | Blocked |
| GA readiness | Not in sprint — gates open |

## In flight

- Docs branch `docs/bb01-baseline-drift` records the BB-01 decision and aligns narrative docs with main. It does not change runtime.

## Carry-over

- Automatic property merge (out of scope until designed).
- Production PostGIS acceptance, production scanner, live IdP, external audit archive, privacy ops, independent review.
- Broader graph depth, high-risk browser/route coverage, and full E03 case/offer workflows.
- Engines E02 and E06–E13 remain planned; E03–E05 stay partial and non-title.
- Four regions stay commitments: Bengaluru Urban, Bengaluru Rural, other Karnataka districts, Hyderabad.
