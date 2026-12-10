# Implementation status

Controlling product scope: `docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt`. Supporting: `docs/ENGINE_REGISTER.md`, `docs/ROADMAP.md`, `docs/implementation/*`.

Status labels: `NOT_STARTED` | `IN_PROGRESS` | `IMPLEMENTED` | `TESTED` | `VERIFIED` | `BLOCKED` | `DEFERRED`.  
Evidence labels for surfaces: planned / UI prototype / static mockup / placeholder / generated source / executable implementation / integration-tested / production-hardened / independently reviewed.

Updated: 2026-12-04. Evidence SHA: `origin/main` `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (PR #46). Dedup merge: `3d1e97af010a3b34cd7f803a9769b5e429044806` (PR #45). This refresh did not re-run tests.

## Surface status

| Surface | Evidence label | Task status | Notes |
| --- | --- | --- | --- |
| E01 Property Identity API | executable implementation / integration-tested (partial) | VERIFIED (CI on #45/#46; jobs passed, counts not re-read) | API 0.20.0 on this SHA. Local 161/118 counts are the 2026-11-26 session, not re-run 2026-12-04 |
| Tenant RLS + membership | integration-tested (CI `postgres:16`) | VERIFIED in active DB CI on #45/#46 | Not re-run here. PostGIS IDOR remains T-NEXT-009 BLOCKED |
| OIDC JWKS validation | executable implementation | TESTED (units, historical) | Live IdP BLOCKED |
| MFA freshness + SF-008 | executable implementation | TESTED (units + route gates, historical) | Live emission BLOCKED |
| Cross-tenant IDOR matrix | integration-tested (active CI `postgres:16`; earlier native PG @ fc25eed) | VERIFIED in CI history | T-NEXT-009 PostGIS path still BLOCKED. Not re-run here |
| Documents quarantine/encryption | executable implementation | TESTED (units); CI history for ACL | Scanner BLOCKED |
| Audit outbox/ledger | executable implementation | VERIFIED in CI history | External WORM DEFERRED |
| E03 diligence (bounded) | executable implementation (partial) | TESTED in CI history | Not offers/legal conclusions |
| `apps/web` authenticated workspace | executable implementation (partial) | TESTED (web CI on #45/#46; local history) | PR #5 merged workspace heritage. Not re-run here |
| `/showcase` | static mockup | IMPLEMENTED | PR #46 standalone HTML. No API client. Not an engine |
| E04 passport / E05 ownership actions | executable implementation (partial) | TESTED | `024`/`026` on main (PR #60/#70). Not title or ownership transfer |
| E02, E06–E13 | planned | NOT_STARTED | Launch commitments; not started on this SHA |
| Root reference backend | frozen | DEFERRED (do not evolve) | Green reference CI is not active-API acceptance |

## Task register

| Task ID | Phase | Priority | Description | Dependencies | Engines | Files / surfaces | DB | API | FE | Security | Tests | Acceptance | Status | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-AUDIT-001 | 0 | P0 | Repository audit + engineering ledger docs | None | All (governance) | `docs/engineering/*` | n/a | n/a | n/a | Honest labels | Doc review | Docs exist, claims match git/CI | IMPLEMENTED | This session |
| T-SEC-008 | 0 | P0 | Restore SF-008 MFA zero-age production guard onto interview branch | Merge `origin/main` | E01 | `apps/api/app/auth.py`, `main.py`, `test_auth.py` | n/a | Y | n/a | Config fail-closed | unit | Zero age rejected without `OYDP_OIDC_DEV_HTTP=1` | TESTED | Merge `ed7b5b7` + 126 unit pass |
| T-SEC-007 | 0 | P0 | Restore cross-tenant IDOR suite on interview branch | Merge `origin/main` | E01 | `tests/integration/test_z_cross_tenant_idor.py` | Y | Y | n/a | IDOR denials | integration CI | Suite present; CI history 223@fc25eed | VERIFIED local+CI | 8/8 local + CI |
| T-NEXT-001 | 0 | P0 | Local disposable PG full active suite | Portable PG or Docker | E01 | `apps/api/tests` + `tests/integration` | Y | Y | n/a | RLS/IDOR | integration | 238 pass 0 skip | VERIFIED | Portable PG 16.15 @ 55432 |
| T-E01-GRAPH-1 | 1 | P1 | Optional claim→source citation | T-NEXT-001 | E01 | `015_claim_source_attribution.sql`, `main.py` | Y | Y | optional | MFA + withdrawn gate | unit+integration | Claims stay unverified; withdrawn/foreign denied | VERIFIED | PR #25 |
| T-NEXT-004 | 1 | P1 | Document↔claim/source attribution | 015 | E01 | `016_document_attribution.sql`, attribution route | Y | Y | optional | MFA + RLS | unit+integration | Links set; scan/verification unchanged | VERIFIED | PR #27 @ 82df32e |
| T-NEXT-005 | 1 | P1 | Document↔identifier + export attribution refs | 016 | E01 | `017_document_identifier_attribution.sql`, attribution/export | Y | Y | optional | MFA + RLS | unit+integration | Current identifier only; export refs; title_verified false | VERIFIED | PR #28 @ 116bde9 |
| T-NEXT-006 | 1 | P1 | Review↔claim attribution | 015/012 | E01 | `018_review_claim_attribution.sql`, review route/export | Y | Y | optional | MFA + RLS | unit+integration | Unverified claim only; title_effect none | VERIFIED | PR #29 @ c432b0d |
| T-NEXT-007 | 1 | P1 | Review↔document/identifier attribution | 018 | E01 | `019_review_document_identifier_attribution.sql`, review route/export | Y | Y | optional | MFA + RLS | unit+integration | Same-property doc; current identifier; title_effect none | VERIFIED | PR #31 @ 55312ef |
| T-NEXT-008 | 1 | P2 | Read-only evidence-graph projection | 019 | E01 | `GET .../evidence-graph` in `main.py` | n/a | Y | optional | authz/RLS | unit+integration | title_verified false; no writes | VERIFIED | PR #33 @ 5e63072 |
| T-NEXT-009 | 0 | P1 | Active PostGIS 16 CI lane (`apps/api` + `infra/db`) | GHA `postgis/postgis:16-3.4` | E01 | `database-security.yml`; `scripts/active_postgis_ci.py` | Y | n/a | n/a | `oydp_app` tenant R/W denial; checksum replay | integration + JUnit zero-skip guard | Green Active database security | CI-proving | Run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) on `3c6ec76`: job pass; artifact `database.xml` **294** cases, 0 skipped, 0 failed. Not production acceptance. |
| T-NEXT-010 | 1 | P1 | Evidence conflict signals + export cited sources | T-NEXT-008 | E01 | `GET .../evidence-conflicts`; export `sources` | n/a | Y | optional | authz/RLS | unit+integration | Unresolved only; title_verified false | VERIFIED | PR #35 @ 0199033 |
| T-NEXT-011 | 1 | P2 | Web wiring to graph/conflicts | T-NEXT-010 | E01 | `apps/web` property page + contract | n/a | n/a | Y | session proxy | web unit | Read-only surfaces; no title claims | VERIFIED | PR #37 @ f350a99 |
| T-NEXT-012 | 1 | P2 | Web attribution write/display (claim/review/document) | T-NEXT-011 | E01 | `apps/web` property actions + notices | n/a | n/a | Y | session proxy + MFA writes | web unit | No title claims; bounce notices | TESTED | PR #38 branch; 48 web tests |
| T-SEC-009 | 0 | P1 | HTTP route MFA gates without MFA dependency override | SF-008 | E01 | `apps/api/tests/test_mfa_route_gates.py` | stub authz only | Y | n/a | Negative MFA/auth_time | unit | pwd-only / missing / stale / zero-age → 403/503 | TESTED | 10/10 passed |
| T-WEB-022 | 0 | P1 | Keep OIDC session cookies on callback NextResponse | Web OIDC | E01 | `apps/web` callback/auth | n/a | n/a | Y | Session cookie handoff | web CI / e2e scripts | Sign-in reaches `/connect` on loopback | TESTED (CI) | PR #22 |
| T-SEC-003 | 1 | P2 | Production malware scanner adapter | Scanner infra | E01 | `documents.py` | Y | Y | Y | Fail-closed until pass | integration | Real adapter + CI | BLOCKED | SF-003 |
| T-SEC-006 | 0 | P2 | Live IdP enrollment + provider token revocation | Docker/IdP | E01 | Keycloak/OIDC | Y | Y | Y | Live tokens | live script | Provider issues `auth_time` and revokes tokens | BLOCKED | SF-006; no Docker. Application posture is T-SEC-011 |
| T-SEC-011 | 0 | P1 | Membership-revoke session posture without a live IdP | Membership + MFA | E01 | `021_membership_session_posture.sql`, revoke/session routes | Y | Y | n/a | Owner MFA, RLS, fail-closed membership, stale `iat` | unit + integration | Revoked member cannot act; stale `iat` 401; grants cascade; no IdP revoke | VERIFIED | PR #41 @ 32b348a |
| T-E01-DISP-1 | 1 | P1 | Human evidence-conflict dispositions (non-title) | T-NEXT-010 | E01 | `022_evidence_conflict_disposition.sql`, disposition routes + web graph UI | Y | Y | Y | MFA + writer + RLS | unit+integration+web | noted/kept_unresolved only; signals stay unresolved; title_effect none | VERIFIED | PR #43/#44 on main |
| T-E01-DEDUP-1 | 1 | P1 | Property dedup candidates (no auto-merge) | T-E01-DISP-1 | E01 | `023_property_dedup_candidates.sql`, dedup routes + `/dedup` web | Y | Y | Y | MFA + writer + RLS + IDOR | unit+integration+web | generate/compare/review only; properties_merged false; title_effect none | VERIFIED | PR #45 @ 3d1e97a. CI jobs pass. Local 161/118/web 54 are 2026-11-26 and were not re-run |
| T-WEB-SHOWCASE | 1 | P3 | Static concept page at `/showcase` | None | None (disclosure art only) | `apps/web/public/showcase/index.html`, CSP exclusion | n/a | n/a | static file | CSP skipped on `/showcase` only | web CI middleware test on #46 | Must stay a static mockup; no engine claim | IMPLEMENTED | PR #46 @ 078e5a6. Label: static mockup |
| T-E01-GRAPH | 1 | P2 | Complete evidence graph beyond current identifiers/reviews/export | E01 slice | E01 | API + DB | Y | Y | Y | Provenance | integration | Graph journeys | NOT_STARTED | ENGINE_REGISTER Partial |
| T-E03-FULL | 2 | P3 | Full transaction/legal workspace | E01/E03 diligence | E03 | TBD | Y | Y | Y | Deterministic policy | e2e | Offers/payments out of scope until designed | NOT_STARTED | Diligence only today |
| T-E02…E13 | 2–4 | P3 | Remaining engines as bounded launches | Foundation | E02–E13 | TBD | Y | Y | Y | Per-engine | e2e | No silent drop | NOT_STARTED | ROADMAP |
| T-GA-GATES | 5 | P0 (later) | External security, legal, privacy, ops, commercial gates | All | All | — | — | — | — | Independent review | multi | Signed release decision | NOT_STARTED | PRODUCTION_READINESS |

## Next eligible task after this session

See `BUILD_LEDGER.md` and `docs/ENGINE_REGISTER.md`. **T-NEXT-009** is **CI-proving** on `3c6ec76` via Active database security run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) (294 cases, 0 skipped, 0 failed). That is not production acceptance, independent review, or E07. **T-E01-DEDUP-1** is on main. **`/showcase` is a static mockup**. **E04 and E05 are partial on main** (`024`/`026`, including E05.2). **T-SEC-006** remains BLOCKED (live IdP). Do not fake scanner pass or GA. Automatic property merge remains out of scope.
