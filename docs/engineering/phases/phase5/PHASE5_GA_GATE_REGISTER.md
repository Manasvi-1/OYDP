# Phase 5 — network access and GA qualification register

**Status of this phase:** `NOT_STARTED` for product behavior.  
**Evidence label of E11, E13, coverage confirmation, and the eight GA gates:** `planned`.  
**Evidence label of this file:** steering register. A written register is not an implementation, a test run, an approval, or a release.

Baseline inspected: `origin/main` @ `afb5aef2e798155e0472222972ad10a038118d49` (`Merge pull request #49 from Manasvi-1/feat/phase1-pr3-playwright-ci`). Active stack remains `apps/api` + `infra/db` (public schema, role `oydp_app`). Root `oydp/` and `migrations/` stay the frozen PR #1 reference backend. All 13 engines remain bounded launch commitments. `infra/db` on this commit ends at `023_property_dedup_candidates.sql`. Uncommitted passport and collaboration files on other worktrees are not part of this baseline.

Refresh date: 2026-12-05. This file replaces the evidence date in the earlier register (PR #54, commit `700aa43`, baseline `078e5a605955cb2c2a3ac7675819d63bc96db6a6`). Product conclusions are unchanged: every gate stays **open**, and all four regions stay **unconfirmed**.

No active-suite command was re-executed in this worktree for this document. Remote GitHub Actions on `afb5aef` concluded success and are cited below. Those runs are not GA approval. Counts in `docs/engineering/BUILD_LEDGER.md` are evidence only for the commits they name.

## Separate authorization — not granted here

Public deployment, paid services (including a paid pilot, licensed data purchase, scanner, or any other paid dependency), and merging this branch to `main` each require a **separate, explicit human authorization**. This register does not grant any of them. A pull request that publishes this register for review is not merge authorization, not a deploy, and not permission to spend money.

`/apply-worktree` is a local merge-back into a working tree. It is not authorization to merge to `main`.

## Streams in this phase

| Stream | Package | Product state at baseline | Gate state |
| --- | --- | --- | --- |
| E11 Marketplace & Professional Network | [e11-marketplace/PACKAGE.md](e11-marketplace/PACKAGE.md) | `planned`. Engines page: “No marketplace workflow is implemented.” No listing, question, enquiry, profile, or moderation routes. | Open. Withdrawal and abuse tests are specified and **not run**. |
| E13 Institutional API & Evidence Attestations | [e13-institutional-api/PACKAGE.md](e13-institutional-api/PACKAGE.md) | `planned`. Engines page: “No institutional attestation product surface is implemented.” No partner keys, field grants, or signed digests. | Open. Key rotation and revocation tests are specified and **not run**. |
| Coverage confirmation | [coverage-confirmation/COVERAGE_CONFIRMATION_MATRIX.md](coverage-confirmation/COVERAGE_CONFIRMATION_MATRIX.md) | Unconfirmed for all four launch regions. Jurisdiction is free text (1–100 characters). | Open. No region may be treated as GA-confirmed. |
| Eight blueprint gates | [gates/EIGHT_BLUEPRINT_GATES.md](gates/EIGHT_BLUEPRINT_GATES.md) | All eight unchecked in `docs/ROADMAP.md` Milestone 5 and failed or pending in `docs/engineering/RELEASE_READINESS.md`. | Open. No role has signed. |

Controlling scope: blueprint §03 (four-region policy), §04 E11/E13 bounded GA capability, §07 eight release gates (`docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt`). Supporting: 13-engine specification (E11 publishes only a redacted consent-approved subset; E13 never leaves field-level partner grants), roadmap Milestones 4–5, and data-flow boundaries for seller impersonation, document leaks, spam, mass extraction, cross-partner bypass, and stale revoked keys.

`apps/web/public/showcase/index.html` is a static concept mockup served at `/showcase`. Its E11/E13 copy is not product evidence. Do not treat “verified professionals”, disclosure badges, or attestation wording on that page as implemented behavior.

## What is actually on this baseline

| Surface | Label | Where |
| --- | --- | --- |
| E01 property identity, unverified claims, grants, corrections, documents, identifiers, sources, reviews, evidence graph, conflicts, dispositions, dedup candidates | executable implementation; integration-tested only to the extent recorded in prior CI and ledger notes — **partial** | `apps/api/app/main.py`, `infra/db/001`–`023`, OpenAPI `0.20.0` |
| E03 diligence requests and notes | executable implementation, bounded | `infra/db/014_diligence_requests.sql` |
| E02, E04–E13 | planned | `docs/ENGINE_REGISTER.md`; `apps/web/app/engines/page.tsx` |
| Creator consent | executable, single purpose `passport_export` | `apps/api/app/main.py` `ConsentCreate.purpose` |
| OIDC RS256, MFA freshness, tenant RLS, cross-tenant IDOR suite | executable; live IdP enrollment not done | `apps/api/app/auth.py`, `docs/engineering/SECURITY_STATUS.md` SF-006 |
| Document quarantine | executable and fail-closed; scanner adapter absent | `apps/api/app/documents.py` |
| Audit outbox / in-database ledger | executable; not an external write-once store | `infra/db/013_audit_outbox.sql` |
| Rate limit | process-local only | `apps/api/app/rate_limit.py` |
| Pagination helper | executable for current property-style lists; not a partner API | `apps/api/app/pagination.py` |
| Active PostGIS 16 CI lane (T-NEXT-009) | CI-proving. Not production acceptance, not E07, not a polygon authority | Job `apps/api + infra/db on PostGIS 16` succeeded on this commit in run [47390576411](https://github.com/Manasvi-1/OYDP/actions/runs/47390576411). Counted artifact remains ledger run [47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) on `3c6ec76`: 294 cases, 0 skipped, 0 failed. No `geometry` or `geography` column in `infra/db`. |
| Playwright property workspace | executable browser path for the private E01 workspace plus bounded diligence, Dev sign-in | `apps/web/e2e/journey.spec.mjs`, `workspace.spec.mjs`, `security.spec.mjs`. Job `disposable playwright e2e` succeeded on this commit in run [47390576445](https://github.com/Manasvi-1/OYDP/actions/runs/47390576445). Not a live IdP and not thirteen journeys. |

Also green on `afb5aef`, and also not GA evidence: Active API smoke [47390576347](https://github.com/Manasvi-1/OYDP/actions/runs/47390576347) and reference foundation checks [47390576401](https://github.com/Manasvi-1/OYDP/actions/runs/47390576401). This register did not download JUnit from those four `afb5aef` runs, so it does not invent new pass counts for them.

Doc skew on the same commit, recorded so it is not used as GA proof:

- `docs/implementation/TRACEABILITY.md` still marks E03 as not implemented. `docs/ENGINE_REGISTER.md` records bounded diligence. Believe the register plus `014` until traceability is corrected in a later change.
- `docs/engineering/RELEASE_READINESS.md` (2026-11-12) still cites API 0.19.0. This tree’s OpenAPI version is `0.20.0` and includes migration `023`. The readiness **verdict** (not ready for GA) still matches the code.
- `docs/ENGINE_REGISTER.md` still stamps its truth line at `078e5a6`. E11 and E13 rows on that file remain Planned, which matches this commit. The stamp was not advanced by PRs #47–#49.
- `docs/engineering/IMPLEMENTATION_STATUS.md` still has older rows that call T-NEXT-009 BLOCKED. The 2026-12-04 ledger entry and the green PostGIS job on this commit are the current label: **CI-proving**. That label is not production acceptance.

## What blocks GA

GA stays closed until every item below is true **and** the three separate authorizations above are explicitly given. None of these are true on this baseline.

1. **Thirteen real customer journeys** do not exist. Playwright on this commit exercises one private E01 workspace path plus bounded diligence under development sign-in. E01 remains a partial private evidence workspace. E03 is diligence only. E02 and E04–E13 have no product workflow.
2. **Legal and data-rights review** is not signed. Blueprint sources S03–S16 are citations, not acquired redistribution rights. Evidence-source `rights_status` stays unknown.
3. **External security review** does not exist (G-REVIEW / roadmap security gate). Automated tests are not that review.
4. **Privacy proof** is absent: no deletion, retention, legal hold, or restore workflow (G-PRIVACY). The only live consent purpose is `passport_export`.
5. **AI and calculator evaluations** have no product to evaluate. E02 and E07–E10 are planned. `/decision` is a thin UI prototype over E01 reads, not an advisor or a calculator.
6. **Operational and recovery evidence** is absent: no SLO, backup, restore drill, on-call record, or external immutable audit sink (G-WORM). A database superuser can disable ledger triggers.
7. **Independent paid demand and unit economics** are not evidenced. Fundraising notes already refuse to adopt the blueprint’s inconsistent crore figures as a market. No paid pilot is authorized by this register.
8. **Dated approvals** from engineering, security, legal, operations, and product are blank. See the unsigned table in the eight-gate package.

Foundation items that also block any shared or public use of a future marketplace or partner API:

- Live identity provider and provider-side token revocation (SF-006).
- Malware scanner still fail-closed with no adapter (SF-003). Listings must not become a bypass around quarantine.
- T-NEXT-009 is **CI-proving** only. Production PostGIS acceptance is still unauthorized. Coverage confirmation still requires polygon-aware jurisdiction. This tree has no geometry column and no authority selector. A green PostGIS job does not confirm Bengaluru Urban, Bengaluru Rural, other Karnataka districts, or Hyderabad.
- Process-local rate limits are not an anti-spam or anti-extraction control for GA.

## Relationship to Phases 0–4

Phases are defined in `docs/engineering/BUILD_PLAN.md` §§4–6. Later phases assume earlier acceptance. This register does not close, reopen, or rewrite Phase 0–4 packages. It only states what `afb5aef` shows.

| Phase | Build-plan intent | Observed at this baseline | Effect on Phase 5 |
| --- | --- | --- | --- |
| 0 — stabilize baseline | Honest main, CI gates, no fake GA | Ledger refresh (#47), PostGIS CI lane (#48), and Playwright CI (#49) are on this commit. Live IdP, scanner, production PostGIS acceptance, and independent review are not. | Phase 0 is not a closed GA prerequisite. Phase 5 must not start from a claim that the baseline is production-hardened. |
| 1 — E01 depth | Read-only graph, no title, no auto-merge | Graph, conflicts, dispositions (`noted` / `kept_unresolved`), and dedup **candidates** exist. A Dev-sign-in Playwright path covers create, claim, quarantine, diligence, audit, engines, cross-tenant denial, and MFA denial. Complete graph, title verification, automatic merge, and thirteen journeys do not. | E11 may publish only a redacted subset of this evidence. It must not treat a claim, review, conflict disposition, dedup flag, or a green Playwright job as verification or as a completed sale. |
| 2 — security foundation | Close implementable gaps; leave external blockers honest | OIDC validation, MFA gates, RLS, IDOR tests, quarantine, and in-database audit exist. SF-003, SF-004, SF-006, G-PRIVACY, G-REVIEW, and G-RATELIMIT stay open. Playwright uses development sign-in. | E11 abuse controls and E13 key revocation cannot be marked passed by pointing at these partial controls or at CI success on `afb5aef`. |
| 3 — collaborative lifecycle | Real bounded slices for E03 expansion, E04, E05, E02, E06 | Only bounded E03 diligence is implemented. Passport consent is a purpose string on E01 export, not an E04 product. | Owner-consented listings need a **new** consent purpose. Reusing `passport_export` would publish or share for the wrong reason. |
| 4 — spatial and financial support | E07–E10 and E12 with coverage limits and no government-API claims | Those five engines are planned. The database job runs on a PostGIS 16 image. Jurisdiction is still a 1–100 character string. No polygon or approved district is stored. | The coverage matrix stays unconfirmed. Marketplace copy and partner payloads must not invent GIS, valuation, layout approval, feasibility, or twin facts from Phase 4 engines that are not built. |

Phase 5 tickets in the build plan (P5-1 marketplace, P5-2 institutional API, P5-3 GA gates) remain unbuilt. The build plan’s own exclusion still applies: no public deploy, paid pilot, or production-ready badge without signed gates.

## Acceptance for a future implementation (not met)

A later change may move E11 or E13 off `planned` only when all of the following are true:

1. Behavior lives in `apps/api`, new `infra/db` migrations after `023`, and `apps/web` only where a human surface is required.
2. Server-side authorization, tenant RLS, and cross-tenant negatives cover every new table and route.
3. High-risk writes require MFA. Partner keys are not a bypass of member MFA on owner or moderator actions.
4. OpenAPI `--check`, secret scan, and the active pytest command were **executed** on that commit. This register does not record those results.
5. Engine register, engines page, and roadmap checkboxes change only to the label the new evidence supports. `production-hardened` and `independently reviewed` stay unavailable until external evidence exists.
6. The eight gates and the coverage matrix are updated from new evidence, still without invented signatures.

## Non-goals of this commit

- No schema, route, UI, or test code for E11 or E13.
- No region flag turned on.
- No signature, reviewer name, approval date, or “ready” stamp.
- No edit to `feat/passport-and-ownership-actions` or to any other dirty branch.
- No merge to `main`.
