# Known gaps

Honest unfinished / blocked / defective items. Prefer fixing security and foundation before engine expansion.

Updated: 2026-12-04. Truth SHA: `origin/main` `078e5a605955cb2c2a3ac7675819d63bc96db6a6`. This refresh did not re-run tests.

Phase 2 pilot qualification is `docs/engineering/phases/phase2/PHASE2_GATE_REGISTER.md`. That register does not close G-IDP, G-SCAN, G-PRIVACY, G-RATELIMIT, or G-REVIEW. Named people are UNASSIGNED. `pilot_real_records_allowed` stays false.

## Blocked on external infrastructure or human action

| ID | Gap | Severity | Blocker | Workaround in product |
| --- | --- | --- | --- | --- |
| G-IDP | Live Keycloak/OIDC enrollment and `auth_time` emission verification | High | Docker/daemon unavailable on audit machine; no production IdP | DevOidc + synthetic JWKS unit tests; realm mapper present |
| G-SCAN | Production malware scanner adapter | Medium | No bundled AV product / paid service authorization | Fail-closed quarantine; download denied until `pass` |
| G-PG-LOCAL | Local disposable PostGIS via Docker on developer machines | Medium | Docker CLI often absent on authoring workstations | Active CI lane `postgis/postgis:16-3.4` is **CI-proving** on run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) (`3c6ec76`, 294 cases, 0 skips). Not production acceptance. Portable PostgreSQL without PostGIS is not that evidence. Reference `postgis/postgis:17-3.5` remains frozen `oydp/` only. |
| G-REVIEW | Independent human/security review | High | Requires named reviewers | Self-review + automated negatives only |
| G-WORM | External immutable audit sink | Medium | Ops/infrastructure | In-DB ledger + outbox (superuser can disable triggers) |
| G-PRIVACY | Deletion, retention, legal hold, restore drills | High | Product/legal design incomplete | Not claimed |

## Code / coverage gaps (implementable without paid services)

| ID | Gap | Severity | Notes |
| --- | --- | --- | --- |
| G-MFA-INT | Many integration fixtures override `require_mfa=True` | Medium | Route-level unit gates added (`test_mfa_route_gates.py`); deepen DB-backed non-override cases when useful |
| G-SESSION | Live IdP token revocation after membership revoke | High (SF-006) | Application not-before checks are implemented (migration 021, API 0.18.0). Provider revocation and live enrollment are not wired. A same-process token issued after `not_before` can still act if membership is restored |
| G-E01-GRAPH | Evidence graph incomplete vs blueprint | Medium | Attribution, graph, conflicts, dispositions, and dedup **candidates** (PR #45, no auto-merge) are on main. Automatic property merge and a complete evidence graph are still open. `/showcase` does not fill this gap |
| G-ENGINES | E02 and E06–E13 not started; E03/E04/E05 partial | Scope | Must remain commitments. `024` passport/ownership tasks, `025` invitations/evidence requests, `026` E05.2 rule suggestions (acknowledgment required; no mandatory-filing claim), and `027` E03 transaction cases/offers. E05.1 inbox polish and E05.3 notifications remain open. |
| G-THREAT-DOC | Threat model row for files was stale | Low | Corrected earlier to reflect quarantine + BLOCKED scanner |
| G-WEB-DEPTH | Web consumes a subset of the API; engines UI is disclosure-only | Medium | Authenticated workspace has graph/conflicts, disposition UI, and `/dedup`. `/showcase` is a **static mockup** (PR #46), not more engine depth. `apps/web/README.md` still says API **0.19.0**; `apps/api` is **0.20.0** |
| G-DOC-STALE | `docs/engineering/BUILD_PLAN.md` still audits pre-#45 `main` | Low | It names tip `b9acf7f` and a dirty dedup branch. This refresh did not rewrite that plan |
| G-RATELIMIT | Process-local mutation throttle only | Medium | Not multi-worker / not edge; do not claim production DDoS protection |
| G-PG-INT | Disposable PG for the active suite | Closed for `postgres:16`; PostGIS CI-proving | Portable PG and earlier `postgres:16` CI remain on record. Active PostGIS evidence is T-NEXT-009 run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) (294 cases, 0 skips). Not production acceptance. |

## Recently closed on this branch line

| ID | Closure | Evidence |
| --- | --- | --- |
| Branch missing SF-008 / IDOR vs main | Merged `origin/main` | Commit `ed7b5b7` |
| HTTP MFA gates without MFA override | Added route tests | 10 passed |
| Interview OIDC cookie loss on callback | PR #22 commits | Web CI SUCCESS |
| Claim→source / document / review attribution + graph projection | PRs #25–#33 | Active API 0.14.0 on main |
| Evidence conflicts + export sources + web graph/conflicts UI | PRs #35–#37 | API 0.15.0; web PR #37 |
| Web CSP middleware unwired (`proxy.js` unused by Next 15) | This branch / PR #38 | `middleware.js` + build manifest matchers |
| Direct audit INSERT + legacy assertions DML + editor-wide source withdraw | This branch | Migration `020` + API 0.16.0 |
| Local non-PostGIS PG acceptance for 020 | This branch | Portable PG 250 passed @ 55432 |
| Application session posture on membership revoke | PR #41 / main | Migration 021; API 0.18.0+. Live IdP revocation still open |
| Human evidence-conflict dispositions (non-title) | `feat/evidence-conflict-disposition` / PR #43 | Migration 022; API 0.19.0; portable PG **273 passed**; web disposition UI wired (52 web tests). Does not clear conflicts or verify claims |
| Property dedup candidates (no auto-merge) | PR #45 merged @ `3d1e97a` | Migration 023; API 0.20.0. Local 2026-11-26 session: **161** unit + **118** integration + web 54. CI jobs on #45 passed. Not re-run 2026-12-04. Never merges properties or asserts title |
| Static concept showcase | PR #46 merged @ `078e5a6` | `/showcase` is a **static mockup** (`public/showcase/index.html`). No API client. CSP middleware skipped for that path only. Not an engine |

## Explicit non-goals this session

Deploy, paid cloud spend, merging when CI is red, force-push, rewriting frozen `oydp/` or root `migrations/`, claiming GA or independent audit, and folding PR #42 into unrelated branches. **T-NEXT-009** is CI-proving on the cited GitHub run only — not production acceptance.
