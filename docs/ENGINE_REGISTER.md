# Engine register

All 13 remain GA commitments. Only the domain foundations listed below exist in this package. “Planned” means no implemented engine workflow.

| ID | Engine | State |
|---|---|---|
| E01 | Property Identity & Evidence Graph | Partial. Private create/read/share, unverified claims (optional live source citation), audited correction with creator-gated **correction requests** (delegate request, creator approve/reject), delegated write, quarantined documents with optional claim/source/identifier attribution (web write UI on PR #38), versioned identifiers with **jurisdiction tags** and tenant-scoped **candidate search** (caller-supplied jurisdiction; automatic geo scope blocked pending BB-06), rights-unknown sources, reviews that are not title (optional source/claim/document/identifier citation), creator-consent export with cited sources, a read-only evidence-graph projection with identifier version and conflict relationships, correction history links, and correction-request edges, unresolved evidence-conflict signals including withdrawn-source citations and structured **evidence_states** (including open correction requests), append-only human dispositions (`noted` / `kept_unresolved`) that never verify claims or clear conflict status, and same-tenant property dedup **candidates** with human review that never auto-merges. Web: `/search` and identity-tab correction requests. No title verification, no automatic property merge, and no complete evidence graph. |
| E02 | AI Property Advisor | Planned |
| E03 | Transaction & Legal Workspace | Partial (integration-tested slice). Bounded transaction cases with visibility-scoped participants, threaded comments, professional review requests, versioned workspace-intent-only offers with advisory-lock concurrency, case-history export gated on `case_history_export` consent, plus diligence and collaboration from 025. Not binding contracts, payments, title, or legal verification |
| E04 | Living Property Passport | Partial (integration-tested slice). Consent-gated append-only versions (`passport_export`), owner timeline with scan-state provenance, selective shares with signed OYDP-held-evidence manifests, revocable retrieval, and lifecycle access/deletion/hold with primary-store erasure of eligible quarantined/failed bytes. Not a title certificate and `legal_ownership_asserted` is forced false |
| E05 | Ownership Action Engine | Partial. Workspace task assignments, due dates, and a scoped inbox, plus E05.2 published versioned rule suggestions keyed to jurisdiction/effective dates. Suggested tasks require exact acknowledgment and retain source-context snapshots. Opted-in ownership-action notifications use privacy-safe previews, quiet periods and delivery states. `ownership_changed` is forced false, `legal_effect` stays `none`, and `mandatory_claim` stays false. No ownership transfer |
| E06 | Real Estate Academy | Partial. Five starter tracks with editorial controls, plus the lifecycle-intro track with reviewed lessons, synthetic exercise, quiz, completion, and non-accredited course-completion certificates with verify/reissue |
| E07 | SpatialLedger GIS Intelligence | Planned |
| E08 | Property Valuation & Market Intelligence | Planned |
| E09 | Layout & Architecture Concept Studio | Planned |
| E10 | Development & Business Feasibility | Executable worksheet. Authenticated annual INR capital, operating cost and revenue scenarios with break-even, margin, NPV, IRR and sensitivity. Independent finance acceptance remains pending. |
| E11 | Marketplace & Professional Network | Planned |
| E12 | Time-Versioned Spatial Digital Twin | Planned |
| E13 | Institutional API & Evidence Attestations | Planned |

Shared authorization includes authenticated API context, tenant RLS, property grants, creator-managed sharing/revocation, and atomic audit outbox records. Document delivery remains a domain policy only. No engine is declared complete. No public deployment, official integration, legal title certification or paid pilot is implied.

Truth for current `main` (E03/E04/E05 partial slices):

- **E04** and **E05** are partial via `infra/db/024_passport_and_ownership_actions.sql` plus E05.1 assignments and scoped inbox (028) and E05.2 `infra/db/026_ownership_action_rule_suggestions.sql`. Passport versions snapshot evidence ids after live export consent and never assert title or legal ownership. Ownership-action tasks are workspace tracking only. Published rule versions can suggest tasks after acknowledgment of source context; they never claim mandatory legal filings or transfer ownership.
- **E03** collaboration remains in `025`; the transaction legal workspace launch slice is `027_transaction_legal_workspace.sql` (cases, participants, versioned workspace-intent offers). Not binding contracts, payments, title, or legal verification. No ownership-transfer helper.
- **E04** is executable through infra/db/024_passport_and_ownership_actions.sql and infra/db/033_passport_timeline_shares_lifecycle.sql: consent-gated append-only versions, owner timeline with scan-state provenance, selective shares with signed OYDP-held-evidence manifests, revocable retrieval, and lifecycle access/deletion/hold with primary-store erasure of eligible quarantined/failed bytes while retaining audit indices. Not a title certificate.
- **E06.1** is partial via additive `infra/db/034_academy_introductory_tracks.sql`: tenant-scoped seed of five starter tracks, source-based lesson versions, synthetic exercises, and owner-gated release/withdrawal. Web surface `/academy/editorial`.
- `/showcase` (`apps/web/public/showcase/index.html`, PR #46) is a **static mockup**. It has no Property Identity API client. It does not move any engine out of Planned or Partial.
- Coverage commitments remain Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. All 13 engines stay bounded launch commitments.
