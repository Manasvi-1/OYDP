# Requirements traceability

Source hierarchy: controlled blueprint extract → 13-engine specification → architecture/roadmap → code/migrations/tests. Design text alone never proves completion.

Companion: `docs/implementation/TRACEABILITY.md`. This file is the engineering ledger view; refreshed 2026-12-09 (BB-01) for E03–E05 partial slices and OpenAPI **0.22.0**.

| Requirement | Implementation | Tests / evidence | Status |
| --- | --- | --- | --- |
| Modular monolith, 13 engines retained as commitments | `docs/ENGINE_REGISTER.md`; web Engines page disclosure | Doc + UI honesty | E01/E03–E05 partial; E02/E06–E13 NOT_STARTED |
| Property identity private create/read | `apps/api` properties routes; `infra/db/001`,`006` | unit + CI integration | TESTED / CI VERIFIED |
| Tenant membership from DB, not client | `authorized_db` + `tenant_memberships` | CI RLS/integration | CI VERIFIED |
| PostgreSQL RLS / `oydp_app` | `infra/db/*`; `scripts/migrate.py` | CI database-security | CI-proving on PostGIS 16 run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) |
| Active PostGIS 16 lane | `database-security.yml`; `scripts/active_postgis_ci.py` | Checksum replay, `oydp_app` tenant R/W denial, JUnit zero-skip guard | **CI-proving** on `3c6ec76`: 294 cases, 0 skipped, 0 failed. Not production acceptance. Reference `checks.yml` stays separate |
| Read/write grants, revoke, expiry | SECURITY DEFINER grant functions | CI integration | CI VERIFIED |
| Unverified attributed claims | claim routes + `007` | CI + OpenAPI `unverified` const | TESTED / CI |
| MFA on high-risk mutations | `require_mfa` + route Depends | `test_auth.py`, `test_mfa_route_gates.py` | TESTED |
| MFA freshness `auth_time` | `auth.py` default 900s | unit + route gates | TESTED |
| Reject freshness-disable outside loopback | SF-008 `assert_mfa_configuration` | unit + route 503 | TESTED |
| Cross-tenant IDOR non-disclosure | `test_z_cross_tenant_idor.py` | CI Active database security | CI VERIFIED; local BLOCKED |
| Document quarantine + encryption | `documents.py`, `010` | unit + CI | TESTED / CI |
| Malware scanner before download | fail-closed gate; adapter None | unit asserts scanner None | BLOCKED (prod scanner) |
| Consent-gated export | consents + export authorize | CI history | CI VERIFIED |
| Audit outbox / append ledger | `013`, audit routes | CI | CI VERIFIED; external WORM NOT_STARTED |
| Diligence requests/notes | `014`, request routes | CI | TESTED (bounded E03) |
| Collaboration invitations + evidence requests | `025`, PR #62 | CI history | TESTED (partial E03); not legal verification |
| Passport versions (non-title) | `024`, PR #60 | CI history | TESTED (partial E04) |
| Ownership-action tasks (non-transfer) | `024`, PR #60 | CI history | TESTED (partial E05) |
| Phase 1 synthetic engineering milestone | walkthrough + `PHASE1_EXIT.md` | PRs #57/#63; BB-01 decision | CLOSED (engineering only); release gates open |
| Authenticated web workspace | `apps/web` | web CI; e2e scripts | partial TESTED |
| Loopback OIDC cookie handoff | callback `NextResponse` cookies | PR #22 web CI | TESTED (CI) |
| No title / government / valuation claims | OpenAPI consts; notices | contract tests | TESTED |
| Human conflict dispositions stay non-title | `022_evidence_conflict_disposition.sql`; disposition routes | unit + portable PG integration + IDOR + MFA gates | TESTED |
| Membership revoke session not-before (no live IdP) | `021`; revoke/session routes | unit + portable PG integration | VERIFIED (PR #41) |
| Active vs reference backend separation | `test_canonical_authority.py`; migrate reject | unit | TESTED |
| E02 AI advisor | — | — | NOT_STARTED |
| E06–E13 product workflows | — | — | NOT_STARTED |
| Full E03 case/offer/threaded-review/export | beyond `014`/`025` | — | NOT_STARTED |
| Live managed IdP enrollment | realm file + verify script | script exits BLOCKED without Docker | BLOCKED |
| Privacy deletion/export/restore GA | — | — | NOT_STARTED |
| Independent security review | — | — | NOT_STARTED |
