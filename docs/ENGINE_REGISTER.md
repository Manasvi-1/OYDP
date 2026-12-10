# Engine register

All 13 remain GA commitments. Only the domain foundations listed below exist in this package. “Planned” means no implemented engine workflow.

| ID | Engine | State |
|---|---|---|
| E01 | Property Identity & Evidence Graph | Partial. Private create/read/share, unverified claims (optional live source citation), audited correction with creator-gated **correction requests** (delegate request, creator approve/reject), delegated write, quarantined documents with optional claim/source/identifier attribution (web write UI on PR #38), versioned identifiers with **jurisdiction tags** and tenant-scoped **candidate search** (caller-supplied jurisdiction; automatic geo scope blocked pending BB-06), rights-unknown sources, reviews that are not title (optional source/claim/document/identifier citation), creator-consent export with cited sources, a read-only evidence-graph projection with identifier version and conflict relationships, correction history links, and correction-request edges, unresolved evidence-conflict signals including withdrawn-source citations and structured **evidence_states** (including open correction requests), append-only human dispositions (`noted` / `kept_unresolved`) that never verify claims or clear conflict status, and same-tenant property dedup **candidates** with human review that never auto-merges. Web: `/search` and identity-tab correction requests. No title verification, no automatic property merge, and no complete evidence graph. |
| E02 | AI Property Advisor | Partial. Reviewed rule versions, dated citation retrieval, next-step checklists and abstention. Live corpus approval and regional rollout evidence remain pending. |
| E03 | Transaction & Legal Workspace | Partial (integration-tested slice). Bounded transaction cases with visibility-scoped participants, threaded comments, professional review requests, versioned workspace-intent-only offers with advisory-lock concurrency, case-history export gated on `case_history_export` consent, plus diligence and collaboration from 025. Not binding contracts, payments, title, or legal verification |
| E04 | Living Property Passport | Partial. Consent-gated append-only evidence snapshots (`passport_export`). Not a title certificate and `legal_ownership_asserted` is forced false |
| E05 | Ownership Action Engine | Partial. User-defined workspace tasks with complete/cancel, plus E05.2 published versioned rule suggestions keyed to jurisdiction/effective dates. Suggested tasks require exact acknowledgment and retain source-context snapshots. `ownership_changed` is forced false, `legal_effect` stays `none`, and `mandatory_claim` stays false. No ownership transfer |
| E06 | Real Estate Academy | Planned |
| E07 | SpatialLedger GIS Intelligence | Private spatial workspace. Property pins, proximity map, authorized overlay import, CRS, dated source and accuracy metadata, and bounded jurisdiction matches. Independent GIS verification and local data rights remain pending. |
| E08 | Property Valuation & Market Intelligence | Executable worksheet. Authorized observations, area normalization, filtered comparables and indicative ranges with sparse-sample abstention. A licensed feed and independent valuation acceptance remain pending. |
| E09 | Layout & Architecture Concept Studio | Planned |
| E10 | Development & Business Feasibility | Executable worksheet. Authenticated annual INR capital, operating cost and revenue scenarios with break-even, margin, NPV, IRR and sensitivity. Independent finance acceptance remains pending. |
| E11 | Marketplace & Professional Network | Planned |
| E12 | Time-Versioned Spatial Digital Twin | Planned |
| E13 | Institutional API & Evidence Attestations | Planned |

Shared authorization includes authenticated API context, tenant RLS, property grants, creator-managed sharing/revocation, and atomic audit outbox records. Document delivery remains a domain policy only. No engine is declared complete. No public deployment, official integration, legal title certification or paid pilot is implied.

Truth for current `main` (E03/E04/E05 partial slices):

- **E04** and **E05** are partial via `infra/db/024_passport_and_ownership_actions.sql` plus E05.2 `infra/db/026_ownership_action_rule_suggestions.sql`. Passport versions snapshot evidence ids after live export consent and never assert title or legal ownership. Ownership-action tasks are workspace tracking only. Published rule versions can suggest tasks after acknowledgment of source context; they never claim mandatory legal filings or transfer ownership.
- **E03** collaboration remains in `025`; the transaction legal workspace launch slice is `027_transaction_legal_workspace.sql` (cases, participants, versioned workspace-intent offers). Not binding contracts, payments, title, or legal verification. No ownership-transfer helper.
- `/showcase` (`apps/web/public/showcase/index.html`, PR #46) is a **static mockup**. It has no Property Identity API client. It does not move any engine out of Planned or Partial.
- Coverage commitments remain Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. All 13 engines stay bounded launch commitments.
