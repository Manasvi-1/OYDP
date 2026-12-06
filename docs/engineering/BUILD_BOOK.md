# OYDP build book

**Own Your Dream Property · Engineering baseline · 6 December 2026**

This is the working reference for sequencing, implementing, reviewing and accepting the remaining OYDP build. Product scope comes from the [controlled blueprint](../reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt), especially §§03–07. The [13-engine specification](../reference/02-06_OYDP_Complete_13_Engine_Product_Specification-1-.txt) and [development roadmap](../reference/03-17_OYDP_Complete_Development_Roadmap-1-.txt) provide supporting detail. [AGENTS.md](../../AGENTS.md) and the [master engineering rule](../../.cursor/rules/oydp-master.mdc) govern delivery. Older build plans, PR descriptions and status registers remain historical evidence at their recorded revisions.

## 1. Start here

The audited GitHub `main` revision is [`2d0d2b0f7c6fe48c8525997150159a677475f7c2`](https://github.com/Manasvi-1/OYDP/commit/2d0d2b0f7c6fe48c8525997150159a677475f7c2), the merge of PR #63. The pre-alpha foundation and executable slices of **E01, E03, E04 and E05** are present. **E02 and E06–E13** are planned. All 13 bounded launch journeys and all eight blueprint release gates still require closure. Keep real records, public release and paid operations behind their respective approvals.

**First engineering increment · BB-01.** Reconcile PR overlap against this baseline, assign the remaining gates, and attach current-schema evidence to each existing E01/E03/E04/E05 workflow. Preserve the schema-025 walkthrough from #63 and add missing contract and browser coverage where the acceptance matrix demonstrates a gap. Begin the external owner and data-rights work in parallel. Give every subsequent PR a build-book ticket ID.

Follow the [BB-01 acceptance and PR reconciliation matrix](BB-01_EVIDENCE.md) and [external gate owner and data-rights intake](EXTERNAL_GATE_INTAKE.md) for the current work.

### Reading and updating this book

- **Planned** means a scoped commitment awaiting an executable workflow. **Executable implementation** means the route, state change or read and its authority boundary exist in code. **Integration-tested** applies to the named exercised slice at the stated SHA. A static mockup or UI prototype does not establish engine maturity.
- Use the blueprint for scope, the pinned source tree and migrations for implementation, executed test artifacts for behavior, and written reviewer or owner evidence for approvals. The controlling extract identifies where the original PDF contains figures or layouts. Use the original for decisions that depend on those details. [Reference manifest](../reference/manifest.json)
- A ticket closure entry records owning role and named assignee, base and shipped SHA, migration/contract changes, data sources and licenses, executed command or CI run, result counts and skips, failure or rollback evidence, and reviewer decision. Reopen the relevant gate when code, dependencies, source rights, jurisdiction rules or operating conditions invalidate its evidence.
- Ticket IDs here are planning identifiers. Assign actual people, approve scope and estimate after the prerequisites are known. A pilot, launch region, or release date requires a separate decision.

## 2. Repository and evidence audit

### 2.1 Runtime inventory

- **Active API and data.** FastAPI/Pydantic `apps/api/app` at API version **0.22.0**, checked-in `apps/api/openapi.json`, PostgreSQL public schema, additive checksummed `infra/db/001`–`025`, restricted `oydp_app` role, string OIDC subjects and configured JWKS. The migration/bootstrap scripts separate database owner tasks from restricted runtime requests. The PostGIS CI image and its checks establish infrastructure capability. The E07 parcel/overlay domain still needs implementation. [Active source tree](https://github.com/Manasvi-1/OYDP/tree/2d0d2b0f7c6fe48c8525997150159a677475f7c2/apps/api) · [Migrations](https://github.com/Manasvi-1/OYDP/tree/2d0d2b0f7c6fe48c8525997150159a677475f7c2/infra/db)
- **Web.** `apps/web` is the authenticated Next.js workspace preserved from PR #5, with property details, evidence, activity, diligence and dedup workflows. Server sessions and the server-configured upstream protect credentials. The scan action added by #63 uses the authenticated property path. The engines disclosure page and the standalone `/showcase` static mockup supply no additional engine workflow. The web pipeline exercises actual session/API paths with disposable PostgreSQL and synthetic OIDC. [Web tree](https://github.com/Manasvi-1/OYDP/tree/2d0d2b0f7c6fe48c8525997150159a677475f7c2/apps/web) · [PR #5](https://github.com/Manasvi-1/OYDP/pull/5) · [PR #46](https://github.com/Manasvi-1/OYDP/pull/46)
- **Frozen reference.** Root `oydp/` and root `migrations/` are the separate PR #1 backend with schema `oydp`, role `oydp_runtime` and UUID subjects. Keep tests and startup separate. Evolve the active API only, preserve checksums and add future migrations under `infra/db`. [Reconciliation](../implementation/PR1_RECONCILIATION.md)
- **Local versus remote.** The user's checkout began at `2988928975b5a160fcdbdbfa6372d5bd26b30fdc` on `feat/membership-session-posture`, with two untracked Python helpers. The recorded GitHub main SHA takes precedence for release inventory. Keep local work and the PR #5 lineage intact. The cached `origin/main` initially pointed to `f94d6ea`. GitHub was eight commits ahead at audit time. [GitHub comparison](https://github.com/Manasvi-1/OYDP/compare/f94d6eaa59c0d411c150eac5830b4c8d3296c904...2d0d2b0f7c6fe48c8525997150159a677475f7c2)

### 2.2 Work already on main

- **Identity, privacy and access.** Private property records, unverified claims, audited corrections, expiring/revocable read and writer grants, tenant membership checks and RLS. Tenant owners can revoke memberships and invalidate application sessions using token issuance time. Live IdP provisioning, factor enrollment and provider revocation need external evidence. [Property API](../implementation/PROPERTY_API.md) · [PR #41](https://github.com/Manasvi-1/OYDP/pull/41)
- **Evidence and provenance.** Registered sources with rights state, withdrawal, versioned identifiers, attribution across claims/documents/reviews, evidence graph projection, conflict signals and append-only human dispositions. Noted and kept-unresolved outcomes preserve unresolved conflict state. Same-tenant dedup identifies and reviews candidates while leaving properties separate. Graph depth grew in #63. [Attribution and lineage](../implementation/EVIDENCE_LINEAGE.md) · [Dedup #45](https://github.com/Manasvi-1/OYDP/pull/45) · [Disposition UI #59](https://github.com/Manasvi-1/OYDP/pull/59) · [Phase 1 #63](https://github.com/Manasvi-1/OYDP/pull/63)
- **Files, consent and audit.** Encrypted document content, quarantined upload, authorized metadata and scan request, clean-scan download gate, creator-consented export, append-only in-database audit and delivery outbox. The missing-scanner path returns unavailable and retains quarantine. Production scan, key operations, byte-store lifecycle, privacy workflows and independent archive need their own evidence. [Private documents](../implementation/PRIVATE_DOCUMENTS.md) · [Audit outbox](../implementation/AUDIT_OUTBOX.md)
- **E03 collaboration.** Property-linked diligence notes, scoped participant invitations whose tokens are stored as hashes, and evidence-request create/submit/review/close/cancel. Invitation acceptance uses existing scopes. Professional workspace review and evidence review have a bounded recordkeeping purpose. Full case, offer, threaded review and export workflows remain. [Diligence](../implementation/DILIGENCE_REQUESTS.md) · [PR #62](https://github.com/Manasvi-1/OYDP/pull/62) · [Migration 025](../../infra/db/025_collaboration_invitations_evidence_requests.sql)
- **E04/E05 lifecycle.** Migration 024 adds append-only passport versions after live export consent and manual ownership-action tasks with complete/cancel. Responses preserve non-title, non-transfer semantics. Snapshot versions and manual tasks are a reusable foundation for signing, selective disclosure, jurisdiction-driven suggestions and notifications. [PR #60](https://github.com/Manasvi-1/OYDP/pull/60) · [Migration 024](../../infra/db/024_passport_and_ownership_actions.sql)
- **Engineering verification.** Main contains PostGIS checksum/RLS checks (#48), the browser CI harness (#49), the synthetic Bengaluru Urban flow (#57) and the current-schema refresh (#63). #63 adds correction/export/scan negatives using a valid synthetic non-MFA token, graph relationship context and a browser scan control. This closes the old 023 ceiling defect for the 025 baseline. The walkthrough still enumerates specific E01/diligence steps. Track broader graph depth, high-risk route coverage and lifecycle journeys separately. [Active PostGIS #48](https://github.com/Manasvi-1/OYDP/pull/48) · [Browser #49](https://github.com/Manasvi-1/OYDP/pull/49) · [Walkthrough #57](https://github.com/Manasvi-1/OYDP/pull/57) · [Walkthrough scope](PHASE1_PR4_SYNTHETIC_WALKTHROUGH.md)
- **Later merges included in the audit.** #42 pins Next.js 15.5.29 in the lockfile. #64 extends regression coverage for exact supporting-source selection on withdrawn citations. Integration tests cover passport consent and non-title semantics, ownership completion/cancellation, collaboration lifecycle and invalid invitation tokens. Target further work to the remaining end-to-end browser, authority and operational gaps. [Dependency PR #42](https://github.com/Manasvi-1/OYDP/pull/42) · [Citation PR #64](https://github.com/Manasvi-1/OYDP/pull/64) · [Active integration tests](../../tests/integration)
- **Documentation baseline.** BB-01 refreshes README/version badges, the release ledger and traceability. Earlier plans retain their historical references. Use OpenAPI for the API version, the migration tree for schema and the merge history for engine availability. The [Phase 1 exit record](PHASE1_EXIT.md) scopes the synthetic milestone separately from release gates.

### 2.3 Live open PR reconciliation

The initial audit returned eight open PRs for `Manasvi-1/OYDP`. The [BB-01 reconciliation](BB-01_EVIDENCE.md#pr-reconciliation) adds #66 and records the nine checked heads. Review diffs and rerun the live listing immediately before starting a ticket. Preserve PR #5 and any parallel work. Requests below are proposed dispositions for the owners to apply through normal review.

- [#65](https://github.com/Manasvi-1/OYDP/pull/65) archives fundraising and obsolete setup material. Independent documentation maintenance. Keep direct CI evidence links and verify any overlapping documentation links.
- [#58](https://github.com/Manasvi-1/OYDP/pull/58) and [#51](https://github.com/Manasvi-1/OYDP/pull/51) overlap on Phase 2 qualification. Both touch API wiring, rate limiting, scanner/gate harnesses and associated tests alongside documentation. Reconcile on the owner-gated #58 line. Refresh against current main and verify the full allow/deny matrix before using any harness behavior as evidence. #51 remains a comparison input pending owner disposition.
- [#56](https://github.com/Manasvi-1/OYDP/pull/56) and [#52](https://github.com/Manasvi-1/OYDP/pull/52) overlap on Phase 3. Reuse the proposed exit matrix from #56, updating E03/E04/E05 for 024/025 and #63. Review one reconciled package.
- [#53](https://github.com/Manasvi-1/OYDP/pull/53) contains Phase 4 design packages and an E10 Decimal arithmetic module with unit tests. The module is branch-only and has no mounted API, storage or browser entry. The audit ran its focused tests on a disposable export of current main with just those two PR files overlaid: **29 passed in 0.12 s**. Reconcile that code before building E10 and review formulas and edge cases before integration.
- [#55](https://github.com/Manasvi-1/OYDP/pull/55) and [#54](https://github.com/Manasvi-1/OYDP/pull/54) overlap on E11/E13 and release gates. Use #55 as the reconciliation candidate and pin evidence to the current SHA. Review one package.

### 2.4 Executed verification

**GitHub main, exact audited SHA.** Push workflows succeeded for [active API smoke](https://github.com/Manasvi-1/OYDP/actions/runs/47669540652), [active PostGIS database security](https://github.com/Manasvi-1/OYDP/actions/runs/47669540631), [web workspace and disposable browser](https://github.com/Manasvi-1/OYDP/actions/runs/47669540738) and [frozen reference](https://github.com/Manasvi-1/OYDP/actions/runs/47669540581). The active and reference lanes exercise different roles, schema and code. Review artifacts and named job steps before assigning counts or coverage to a specific endpoint.

**Local audit runs, separate evidence.** On an isolated export of the older `f94d6ea` tree, active API unit suite: 207 passed, 0 failed, 0 skipped; versioned active OpenAPI matched; web script via Node: 60 passed, 0 failed, 0 skipped; reference: 50 passed, 37 skipped (database unavailable), 13 subtests passed. Both Python suites emitted the Starlette TestClient/httpx deprecation warning. Keep all these counts associated with `f94d6ea`. The exact-current-SHA evidence from this audit is recorded below.

**Exact-SHA job and log details.**

- Active API smoke ran 208 tests, matched the generated OpenAPI, compiled Python files, found zero hits in the lightweight secret scan and reported no known vulnerabilities in the locked Python dependencies from that `pip-audit` run. These are scoped automated results. [Job log](https://github.com/Manasvi-1/OYDP/actions/runs/47669540652/job/146145194223)
- Active PostgreSQL/PostGIS 16 ran **333 cases with zero failures and skips** after migration replay and restricted-role tenant proof. Includes the schema-025 synthetic walkthrough test. [Job log](https://github.com/Manasvi-1/OYDP/actions/runs/47669540631/job/146145194275)
- Web ran **61 unit tests with zero failures and skips**, typecheck and the production build. The disposable browser job ran **5 tests**, all passed, from `journey.spec.mjs` and `security.spec.mjs`. `workspace.spec.mjs` targets the retired UI and is explicitly excluded from that harness. Work to extend browser coverage should use the current journey. [Unit and build job](https://github.com/Manasvi-1/OYDP/actions/runs/47669540738/job/146145194679) · [Browser job](https://github.com/Manasvi-1/OYDP/actions/runs/47669540738/job/146145194418)
- Frozen reference CI ran **87 cases with zero failures and skips**, plus 13 subtests reported by pytest. It uses its own schema and role. [Job log](https://github.com/Manasvi-1/OYDP/actions/runs/47669540581/job/146145193982)
- The audit also ran active API unit pytest locally on an isolated export of `2d0d2b0` using Python 3.11: **208 passed**, one Starlette TestClient/httpx deprecation warning, OpenAPI match and `compileall` exit 0. The exact package test list under Node 24 was **61 passed**, zero failed/skipped. Integrated PostGIS, Playwright, dependency audit and full web build evidence above comes from GitHub CI. PR #63 review submissions showed automated quota notices. Independent human review evidence remains an open gate. [PR #63](https://github.com/Manasvi-1/OYDP/pull/63)

## 3. Work order and handoff gates

1. **Baseline and controls.** BB-01 restores a single working status reference, inventories gaps by route and persona, reconciles open PRs, and captures the exact-head regression pack. In parallel, BB-02–BB-08 assign owners and start external infrastructure, data rights and support work. Exit with reviewed contracts and evidence targets for the next increment.
2. **Private evidence and lifecycle.** Finish E01 provenance/search and the existing E03–E05 paths using synthetic data. Build the first case → evidence → permissioned passport → follow-up task browser journey against the real API and disposable database. Start E06 reviewed content independently. E02 consumes approved, published rules and authorized evidence.
3. **Spatial and decision tools.** Build E07 licensed geometry and region resolution first. E12 and E09 can consume approved spatial contracts once versioning and geometry semantics are stable. E08 needs licensed comparable data and E10 needs reviewed deterministic finance formulas. They can proceed on synthetic fixtures while those inputs are sourced.
4. **Network and institutions.** Launch E11 and E13 bounded workflows after field-level consent, revocation, privacy, moderation/signing operations and security evidence are established. Validate partner journeys with synthetic records first.
5. **Release.** Apply the eight-gate ledger and region-by-property-type matrix. Require dated evidence and owners for each proposed availability level. Expansion and public launch require their own decision.

Any engine behind a disabled region/source gate still needs a working bounded journey using approved fixtures and clear user-facing availability. Keep all 13 in the launch exit register.

## 4. Shared foundation backlog

### BB-01 · Current-schema engineering proof

**Owner:** engineering and QA. **Dependencies:** pin live main and all open PR heads. **Build:** map every active API group to actor, scope, tenant policy, browser entry, failure semantics and test artifact. Treat current graph/scan/025 walkthrough as existing. Add the missing E03 invite/evidence-request, E04 snapshot/revocation, E05 task cancellation and applicable UI negative proofs after assessing existing tests. Bring the README, engine register, release ledger and traceability into agreement with the code. **Exit:** documentation links to the exact SHA, migrations replay from empty and upgrade from prior supported revision with checksums intact, full active API/PostGIS and browser workflows green, all skips explained. Independent review remains a separate gate.

### BB-02 · Live IdP and membership lifecycle

**Owner:** identity and security. **Dependencies:** approved IdP configuration and test identities. **Build:** enrollment, role and membership provisioning, fresh MFA step-up, issuer/audience/JWKS management, application and provider session revocation, controlled recovery and access deprovisioning. Record issuer/audience and claim behavior with redacted evidence. **Exit:** live authenticated normal flow plus invalid/expired tokens, wrong issuer/audience, absent/stale MFA, key rotation, lost access after removal and restored membership, provider revocation and paired access/refresh behavior. Use existing server-side tenancy and property grants.

### BB-03 · Production document custody and scanning

**Owner:** platform, security and privacy. **Dependencies:** approved scanner, storage and key design. **Build:** quarantine → scan → release through a restricted adapter that binds results to content digest and version. Define retries, failure states, idempotency, quotas, parser/preview isolation, key rotation and data residency. Keep bytes authorized on every delivery and audit scan decisions. Evaluate lifecycle requirements before moving encrypted content from PostgreSQL to object storage. **Exit:** clean/compliant synthetic fixture can be downloaded by an authorized member after an authentic pass. Timeout, known scanner test fixture, unsupported formats, tampered verdict, stale verdict, wrong tenant, revoked consent and failed key access all retain the correct deny/quarantine behavior.

### BB-04 · Privacy and consent operations

**Owner:** privacy/counsel and engineering. **Dependencies:** approved purposes, retention schedules, rights and legal-hold rules. **Build:** versioned purpose-specific consent and disclosure logs, access/export and deletion requests, verified subject/authority, revocation across download/export/search/index/caches/partner access, retention jobs, hold controls, evidence of deletion and safe restore reconciliation. Define where backup expiry and legally required records apply. **Exit:** drill with seeded records across data stores, queued work, exports and restore. Record deletes, restricted retained metadata, revoked access and notices. Prove cross-tenant requests and concurrent revoke/export fail safely.

### BB-05 · Audit delivery and operational recovery

**Owner:** platform/operations and security. **Dependencies:** approved sink and retention. **Build:** restricted outbox worker, deduplicated delivery, failure/retry/dead-letter handling, independent immutable retention and audit access. Add health/readiness, dashboards, alert routing, quota controls across workers, backup/restore and rollback/run-forward runbooks. Define measured targets for latency, availability, data loss and restoration. **Exit:** alert and reconciliation drill covering sink outage, duplicate delivery and exhausted retries, then a timed restore test that verifies RLS, keys, retention and revocation. Keep database owner and runtime credentials separate. Instrument redacted event IDs and explicit operational ownership.

### BB-06 · Source, coverage and rule registry

**Owner:** data governance, local professionals and product. **Dependencies:** source agreements and reviewed jurisdictions. **Build:** source rights and withdrawal history, access purpose, geography and property-type applicability, published version, effective date, expiry and reviewer. Model surface availability from approved evidence, deterministic geometry and rules. Add versioned rule review and revocation with an advisory abstention contract. **Exit:** eligible and ineligible fixtures for all four coverage rows. Prove unsupported/expired/withdrawn sources and disputed polygons cause bounded output, with approvals and dates attributable to source owners.

### BB-07 · Independent review and supply chain

**Owner:** security and a named reviewer independent of implementation. **Dependencies:** threat model and candidate SHA/environment. **Build:** update the threat model and review auth, tenancy, storage, AI, GIS, finance, public forms, signing, ops and dependencies. Capture secret, dependency/container and license scan outputs and triage each finding. **Exit:** written independent decision at a pinned SHA, reconciled findings, remediation and retests. Record residual risks with named, authorized acceptance. Require review after relevant changes.

### BB-08 · Pilot qualification and commercial evidence

**Owner:** product, legal, support and operations. **Dependencies:** approved pilot cohort, security/privacy/source evidence, and authorization for paid activity where applicable. **Build:** bounded professional pilot playbook with entry/stop criteria, support and incident ownership, records policy, and opt-in feedback. Measure buyer/adviser value, conversion/willingness to pay and unit economics using software subscription/service revenue and attributable delivery cost. **Exit:** documented cohort, reviewed terms, tested support/stop process, partner evidence and finance review. Keep gate harness outcomes and signed external evidence distinct.

## 5. Thirteen engine build packages

Each numbered work item is an implementation ticket under its engine ID. Split each ticket into a reviewable vertical increment with a typed OpenAPI contract, additive SQL where persistence changes, browser acceptance for customer-facing journeys, purpose and geography boundaries, and the shared test and delivery gates in §8. Engineer estimates depend on reviewed fixtures, named owners and data rights.

### E01 · Property Identity & Evidence Graph

**Baseline:** executable private identity, assertions, grants, corrections, citations, unresolved signals, dispositions and dedup candidates. Existing integration covers selected policy, RLS and workflow paths.

1. **E01.1 · Candidate search and jurisdiction.** Add bounded search with normalized jurisdiction-tagged identifiers and paginated candidate results. Reuse 023 for permitted candidate review. Show uncertainty, source dates and ambiguity, including missing or conflicting identifiers. Depend on BB-06 for automatic geographic scope.
2. **E01.2 · Evidence graph and corrections.** Define versioned assertions, provenance edges and correction request/decision lifecycle. Extend the existing graph and audit contract. Expose why evidence is missing, expired or disputed. Keep history and original records through every correction.
3. **E01.3 · Coverage and workspace.** Make the happy path available from the authenticated workspace and cover the missing viewer/writer/reviewer deny paths identified by BB-01.

**Proof:** create → search → attach evidence → compare candidates → request correction → inspect resulting graph. Check visibility under withdrawn sources, expired grants, same-looking identifiers from different authorities, concurrent corrections and other tenants. Preserve unverified assertions, unresolved status and distinct property identities.

### E02 · AI Property Advisor

**Baseline:** planned. **Dependencies:** E01, BB-06 and shared retrieval approval with E06.

1. **E02.1 · Approved corpus and retrieval.** Store reviewed rule versions with dates, locale, authority, geography, source rights and citation anchors. Publish through a reviewer workflow. Retrieve only current approved rules and evidence the caller may access at answer time.
2. **E02.2 · Guided questions and task plan.** Bind question to known jurisdiction and property type, return typed advice with dated citations, deterministic next-step task templates and a clear abstain/escalate state. Add history with access and retention limits. Record rule/model/output metadata for review without leaking private inputs.
3. **E02.3 · Evaluation and rollout.** Build a reviewed corpus of supported and unsupported cases, including the roadmap's 100+ vetted cases per supported jurisdiction target. Set citation accuracy, coverage, abstention and leakage thresholds before expanding access. Test withdrawn rules, stale citations, text that tries to change model instructions, multilingual queries and cross-tenant retrieval attempts.

**Proof:** supported question → cited procedural answer and actionable checklist → outdated or unknown question → abstention and escalation. Professional legal decisions remain attributable to an authorized human.

### E03 · Transaction & Legal Workspace

**Baseline:** executable property diligence, scoped invitations and evidence requests. **Dependencies:** E01, BB-02–04 and counsel-defined role and offer policy.

1. **E03.1 · Case container and participant lifecycle.** Add a property-linked transaction case, role-specific visibility and explicit state transitions. Reuse migration 025 invites and evidence requests when their semantics fit. Record attribution, expiry, replacement and revocation. Add participant and request status to the workspace.
2. **E03.2 · Review and offers.** Add threaded comments and replies, scoped review requests and professional-authored outcomes. Version offers with submit/counter/withdraw/accept rules, validity and concurrency guards. Define legal wording and supported offer effects with counsel. Track any settlement/payment dependency separately from the bounded offer journey.
3. **E03.3 · Case history export.** Produce consent-filtered event history with actor, date, disclosures and evidence references, and wire browser recovery for stale and denied actions.

**Proof:** open case → invite scoped adviser → request/submit evidence → comment/review → manage a versioned offer → export. Test invitation replay/expiry, wrong recipient, concurrent offer changes and participant removal, with role-by-role visibility checks at the API.

### E04 · Living Property Passport

**Baseline:** encrypted document foundation and consent-gated append-only snapshots. **Dependencies:** E01, BB-03, BB-04 and managed signing keys.

1. **E04.1 · Dated record and event history.** Extend passport snapshots into an owner-facing timeline of document metadata and lifecycle events with provenance and version lineage. Preserve scan state and link authorized evidence.
2. **E04.2 · Selective sharing and signed manifest.** Enforce named recipients, field selection, purposes, validity and consent. Sign a deterministic, versioned manifest with key ID, digest, report date and verifiable instructions. Define revocable access and old export handling.
3. **E04.3 · Record lifecycle.** Wire deletion/access requests and hold treatment into passport UI and notifications. Reconcile active links, stored bytes, indices and backup policy.

**Proof:** authorized owner uploads and sees a timeline event → shares a subset → verifier confirms manifest integrity → revocation blocks fresh retrieval → eligible erasure follows policy. Include quarantined bytes, expired grants, tampered digest, unknown signing key and cross-tenant tests. Signed manifests describe OYDP-held evidence.

### E05 · Ownership Action Engine

**Baseline:** executable manual tasks with complete/cancel and no legal effect. **Dependencies:** E01/E04, BB-04 and BB-06.

1. **E05.1 · Task assignments and evidence.** Add assignee, due date/time zone, visible status, completion evidence, audit and a scoped activity inbox. Deterministic role policy controls assignment and completion.
2. **E05.2 · Rule-driven suggestions.** Use published versioned rules keyed to applicability and effective dates. Require acknowledgment and show source context before creating a suggested task.
3. **E05.3 · Opted-in notifications.** Add channel preferences, enqueue/dedupe, delivery state, quiet periods, retry and cancellation on opt-out/revocation. Keep sensitive details out of message previews.

**Proof:** create or accept a region-supported task → assign/due date → opted-in reminder → attach evidence and complete. Test cancelled tasks, stale rules, opt-out, revoked assignee and duplicate processing. Workspace completion records task state only.

### E06 · OYDP Real Estate Academy

**Baseline:** planned. **Dependencies:** approved editorial workflow and BB-06. Content work can begin alongside E01.

1. **E06.1 · Five introductory tracks.** Specify five starter tracks with learning outcomes, source-based versioned lessons, reviewer, locale and release/withdrawal workflow. Use synthetic deal exercises and accessible presentation.
2. **E06.2 · Quiz and progress.** Persist learner progress against lesson versions, deterministic scoring and repeat-attempt rules. Add feedback, resume and a synthetic case exercise within the workspace.
3. **E06.3 · Course completion.** Issue a course-completion certificate tied to the curriculum version and learner eligibility. Provide a narrowly scoped verification path and a correction/reissue workflow.

**Proof:** choose track → finish reviewed lessons and exercise → pass assessment → receive course-completion certificate. Test unsupported locale, withdrawn version, unauthorized progress/certificate reads, certificate tampering and prerequisite failures.

### E07 · SpatialLedger GIS Intelligence

**Baseline:** planned domain; active PostGIS CI exists. **Dependencies:** BB-06, approved geometries and licensed layer rights.

1. **E07.1 · Spatial ingest.** Store property geotags and versioned geometry/overlay revisions with allowed geographies, SRID, source date, positional uncertainty and rights state. Validate coordinate order and ranges, geometry validity, transformations and bounded import limits. Define staging and approval.
2. **E07.2 · Jurisdiction and proximity.** Implement deterministic polygon matching with overlap/boundary/unknown results. Compute proximity with explicit units and reproducible geodesic or approved projected methods. Carry dataset availability and effective date to clients.
3. **E07.3 · Map workspace.** Present access-filtered layers, lookup and proximity with attribution, date and uncertainty. Restrict exports and caches to permissioned data.

**Proof:** import an authorized dated layer → locate permitted property → view jurisdiction and nearby features with reproducible distance. Golden tests cover invalid polygons, CRS mismatches, holes, boundary ambiguity, missing sources and denied layer requests. Spatial results carry source limitations.

### E08 · Property Valuation & Market Intelligence

**Baseline:** planned. **Dependencies:** licensed/manual comparable intake, reviewed methodology and optional E07 spatial filter.

1. **E08.1 · Comparable source and normalization.** Capture rights, provenance, transaction/asking classification, currency, date, area basis, property type and market segment. Normalize area units and reject incomparable bases until inputs support them.
2. **E08.2 · Versioned range calculation.** Use deterministic comparable filters and clearly documented adjustments, outlier treatment and minimum-data thresholds. Show range, observation dates, contributing sample and sparse-data/abstention state. Record method and snapshot versions.
3. **E08.3 · Decision report.** Present rationale, sources, limitations and human-review handoff. Reproduce the report from the same permitted snapshot.

**Proof:** add licensed/manual fixtures → filter and normalize → produce and reproduce a range or sparse-data outcome. Use golden calculations and reviewer-approved comparison sets. Test bad units, duplication, skew, missing area basis, withdrawn data and tenant boundaries.

### E09 · AI Layout & Architecture Concept Studio

**Baseline:** planned. **Dependencies:** E07 geometry semantics, permissioned input and professional review workflow.

1. **E09.1 · Site inputs and constraints.** Accept rectangular dimensions or a validated polygon, units, and explicit user-entered constraints with date/source. Display contradictions and unsupported assumptions before generation.
2. **E09.2 · Concept generation and review.** Produce plot-grid/massing alternatives through deterministic geometry checks. AI-assisted suggestions carry the original user constraints and verification status. Save scenario revisions and add reviewer request with scoped evidence access.
3. **E09.3 · Concept PDF.** Export reproducible geometry and assumptions, source date and clear concept status. Record which scenario/version and constraints the reviewer saw.

**Proof:** enter site and constraints → compare alternatives → export concept PDF → request review. Test invalid/self-intersecting geometries, unit changes, infeasible constraints, tiny or oversized input, denied exports and inaccessible review targets. Display design approval only with separately verified authority evidence.

### E10 · Development & Business Feasibility

**Baseline:** planned product workflow. PR #53 supplies a branch-only arithmetic module and focused tests, recorded in §2.3. **Dependencies:** reviewed financial model and input semantics. E07–E09 provide optional authorized inputs.

1. **E10.1 · Cash-flow worksheet.** Version project costs, revenues, timing, rate assumptions, currency and units. Use deterministic decimal calculations and document cash-flow and rounding conventions.
2. **E10.2 · Metrics and sensitivity.** Compute break-even, margin, NPV and IRR under defined mathematics. Handle zero revenue, no break-even, sign-changing flows with ambiguous/no IRR, missing inputs and invalid discount rates. Produce bounded sensitivity runs.
3. **E10.3 · Reproducible scenario reports.** Compare versions, preserve assumptions and dates, enable authorized export and explain unknown metrics.

**Proof:** enter cash flows → calculate metrics → change a sensitivity variable → reproduce the selected report. Validate with independent golden examples, rounding bounds, recurrence and irregular inputs per the selected method. Advisory scenarios carry assumptions and uncertainty.

### E11 · Marketplace & Professional Network

**Baseline:** planned. **Dependencies:** BB-02, BB-04, BB-06 and named moderation/support.

1. **E11.1 · Listings and professional profiles.** Publish a consent-filtered projection and profile with attributed credential claims and review state. Define disclosures and privacy-safe contact routes. Keep private fields behind existing access policy.
2. **E11.2 · Enquiries and owner approval.** Add buyer questions and enquiry state machine with owner approval and audit. Limit rate, abuse and unwanted outreach. Add moderation review, reports, suspension and appeal path.
3. **E11.3 · Withdrawal and privacy.** Remove expired/revoked listing visibility from lookup, caches and relevant projections. Audit processing with redacted events.

**Proof:** owner consents → moderator approves → buyer asks → owner approves enquiry → owner withdraws listing. Test blocked actors, spam/duplicate handling, identifier enumeration and private field disclosure.

### E12 · Time-Versioned Spatial Digital Twin

**Baseline:** planned. **Dependencies:** E07 and licensed dated layer revisions.

1. **E12.1 · Version model.** Store attributable basic block-model geometry using immutable versions, observation and publication timestamps, CRS, source revision and rights. Define late arrivals/corrections and stable property associations.
2. **E12.2 · History navigation.** Compare at least two dated versions with a slider and per-version source attribution. Explain differences between known changes, gaps and estimate limitations.
3. **E12.3 · Historical authorization.** Apply current permissions and source rights to old versions, exports, cache entries and derived comparisons.

**Proof:** add two permitted versions → select by date → compare → inspect origin and permissions. Test missing periods, duplicates/concurrent ingest, withdrawn layers, inaccessible historical versions and CRS consistency.

### E13 · Institutional API & Evidence Attestations

**Baseline:** planned. **Dependencies:** BB-02/04/05/07, E01 and approved partner agreement/signing model.

1. **E13.1 · Partner identity and field grants.** Add scoped tenant API credentials, secure storage/rotation/revocation and service principals. Enforce explicit purpose, permitted tenant/resource/fields, consent validity and redaction on read. Add quota controls and access audit.
2. **E13.2 · Versioned reads and digest.** Define stable pagination and deterministic serialization for the allowed response. Sign a digest over context, version, time and disclosed content with key version and verifier instructions.
3. **E13.3 · Partner qualification.** Add sandbox credentials and partner onboarding docs. Exercise replay protection, contractual field limits, key rollover, revoke-during-pagination and continuous audit reconciliation.

**Proof:** approved partner reads allowed fields → verifies digest → loses revoked scope on subsequent reads. Deny wrong tenant and excess fields, bound limit/cursor handling and reject tampered responses during verification. Scope the attestation to evidence held by OYDP.

## 6. Geographic acceptance

All four rows remain unconfirmed for real-record launch at this baseline. Approval applies to a specific **region × property type × workflow × source revision**. A product feature may work synthetically while official-source or professional-review coverage stays unavailable. Resolve authority by reviewed boundary and property type, and show unknown/overlap when determination is uncertain.

- **Bengaluru Urban.** First safe target is a resale apartment and owner passport. The synthetic apartment workflow is executable. Require reviewed corporation/planning authority polygons, property-type applicability, source rights and local professional approval, including boundary/disputed examples.
- **Bengaluru Rural.** Start with owner records and adviser workflow, including survey/gram panchayat limits, conversion and planning zone. Plotting scenarios carry concept status. Require reviewed source and authority mappings and disclosure where parcel access or geometry is unavailable.
- **Other Karnataka districts.** Make general software functions eligible with honest availability. Gate legal-answer and officially sourced claims district by district. Require each district's signed source/legal checklist, professional capacity and reviewed test fixtures before a related badge or data-dependent feature is offered.
- **Hyderabad.** Start with localized buyer/seller diligence and owner passport. Build a Telangana-specific rule and source pack, review GHMC/HMDA relevance, and validate Telugu terminology and support. Enforce separate applicability and test cases from Karnataka.

For each enabled row keep the source name/edition, allowed purpose, geometry/date or citation, owner/reviewer, verified property types, known exclusions, applicability uncertainty, support owner and re-review date. Test stale, withdrawn, incomplete and out-of-region sources. Legal and regulatory statements used in the product require current verification and signed regional review.

## 7. Eight release gates

Each gate is open at the audited baseline. The [gate intake](EXTERNAL_GATE_INTAKE.md) assigns accountable roles and records the evidence each named owner must provide. The exit evidence below is required for release. Product, security, legal and operations decide real-record access and the permitted launch envelope in writing.

1. **Thirteen real end-to-end customer journeys and audited source limits.** Product and QA attach fresh browser/API runs for every §5 proof against a release candidate, with correct roles, schema, persistence, authorized recovery paths and regional coverage metadata.
2. **Signed data rights and local legal source review.** Data governance and legal approve actual agreements, purpose and geography limits, source records, retention, attribution and local reviewer capacity. Record that source changes trigger re-review.
3. **External security review and tenant negatives.** Security collects an independent assessment at the candidate SHA and tenant denial evidence across API, DB, documents, browser, background jobs and partner API. Track findings through remediation and retest.
4. **Consent, deletion, export and revocation.** Privacy signs successful representative workflows, concurrent denial checks, downstream deletion and restore reconciliation. Include holds, backups, recipient access and partner revocation.
5. **Grounded AI and finance/GIS accuracy.** Product and domain reviewers sign dated eval sets and thresholds. Include jurisdiction-specific citations and abstention, independent cash-flow and valuation reproductions, and CRS/units/geometry goldens.
6. **Operations, monitoring, backups and timed restores.** Operations demonstrates detection, escalation, independent audit delivery, backup and recovery with valid permissions and integrity. Record service objectives, measured restoration and alert ownership.
7. **Independent paid demand and viable economics.** Product and finance assess authorized paid demand evidence, operating and support cost, margin and cohort feedback. Record risks and stop criteria.
8. **Dated cross-functional approval.** Engineering, security, legal, operations and product sign their distinct decisions on the same candidate, regional matrix, known limitations and evidence bundle. Record exceptions and escalation. Deployment and publishing still require explicit authorization.

## 8. Engineering acceptance and daily workflow

### Contract and design

Use one modular monolith with explicit module ownership of state and service interfaces. Reuse shared tenancy, grants, consent, provenance and audit. Document owner, actors, trust boundary, data model, state transitions, purpose, side effects, errors, audit and rollout behavior before implementation. Define additive migrations and backfill constraints, derive the versioned OpenAPI artifact through the normal exporter and exercise all public entry points. Keep policy and numerical decisions deterministic. For new external services, record timeout/retry, bounded inputs, idempotency, credentials and loss-of-service decisions.

### Verification checklist for each increment

- **Unit/contract:** validation, deterministic computations, state transitions, pagination bounds, typed failures, OpenAPI match, API semantic compatibility and when needed rollback/run-forward behavior.
- **Active database and security:** bootstrap and replay, upgrade from the last supported migration, CHECK/FK integrity, restricted role permissions and forced RLS. Cover actor × object × operation with authorized, signed-out, wrong role, same-tenant unrelated, other tenant, expired/revoked grant, stale MFA and direct API calls. Verify isolation without blanket fixture auth overrides for high-risk paths.
- **Web:** real server-side sessions and API behavior on the normal web entry. Run unit tests, typecheck, production build and Playwright for changed workflows. Include initial, failure, refresh/retry and revoked/unauthorized states. Keep synthetic data and fixtures in explicitly disposable environments.
- **Operational and assurance:** audit lineage and sensitive-log review, dependency/license/secret checks, observability, known limitations and rollout conditions. Run E02/E08–E10 or E07/E12 evaluation fixtures as applicable. Independent review and production environment proof have their own records.

### Reproducible command set

Run from a checkout of the candidate revision. Install locked dependencies per CI. Set `TEST_DATABASE_URL` only to a disposable test database and use dedicated database names for the PostGIS proof, integration tests and browser harness. The browser script resets test data. Use [the database-security workflow](../../.github/workflows/database-security.yml) as the authoritative PostGIS 16 bootstrap and environment recipe, including its separate proof and test databases.

```bash
# Active API, schema and in-repo assurance
export PYTHONPATH=apps/api:.
python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database.xml
python scripts/check_test_report.py test-results/database.xml
python scripts/export_active_openapi.py --check
python -m compileall -q apps/api/app scripts tools/dev_oidc.py
python scripts/secret_scan_light.py

# Web unit tests, typecheck and build. Run in apps/web.
npm ci
npm test
npm run typecheck
npm run build

# Frozen reference. Run separately from repo root with reference DB config.
PYTHONPATH=. python -m pytest -q tests/test_api.py tests/test_database.py tests/test_foundation.py
```

On PowerShell use `$env:PYTHONPATH = 'apps/api;.'` for active code and `$env:PYTHONPATH = '.'` for the reference. Use the documented [walkthrough setup](PHASE1_PR4_SYNTHETIC_WALKTHROUGH.md) and [browser job](../../.github/workflows/web.yml) for explicit local opt-in and safe test database settings. Retain JUnit, Playwright output, migration verification and scan logs for the candidate. For each blocked check record the missing runtime, exact attempted command and available alternative evidence.

### PR and release handoff

1. Verify live main, branch status, open PRs, existing behavior and migration ceiling. Branch from the agreed base and stage only the ticket's work.
2. Implement the smallest real vertical slice, exercising its real permissions and actions. Preserve untracked work, `apps/web`, existing consumers, PR #5 history and the frozen reference.
3. Run every relevant check, resolve introduced failures, then review the complete diff, including schema, authorization, dependency and documentation impact.
4. Commit and push the feature branch. Verify remote SHA and open a draft PR with build-book ticket, contract/migration summary, commands/outcomes, risk, rollback and review requests. Use a subsequent approval for merge, deployment, publishing or spending.
5. Refresh the engine baseline and evidence ledger after merge. Record release scope, SHA, data rights, test evidence and dated approvals as an auditable decision.

### Immediate decisions to assign

- Engineering/QA names an owner for BB-01 and signs the current-schema synthetic milestone scope.
- Security/platform names owners and qualification environments for IdP, scanner, document custody, audit sink and recovery.
- Product/legal names coverage/data-rights leads, identifies the Bengaluru Urban target and assigns an independent security reviewer.
- Product/QA chooses initial cases for each of the 13 launch journeys and maintains their evidence through PR review.
