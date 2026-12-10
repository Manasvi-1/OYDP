# Engine register

All 13 remain GA commitments. Only the domain foundations listed below exist in this package. “Planned” means no implemented engine workflow.

| ID | Engine | State |
|---|---|---|
| E01 | Property Identity & Evidence Graph | Partial. Private create/read/share, unverified claims (optional live source citation), audited correction, delegated write, quarantined documents with optional claim/source/identifier attribution (web write UI on PR #38), versioned identifiers, rights-unknown sources, reviews that are not title (optional source/claim/document/identifier citation), creator-consent export with cited sources, a read-only evidence-graph projection with identifier version and conflict relationships and correction history links, unresolved evidence-conflict signals including withdrawn-source citations, append-only human dispositions (`noted` / `kept_unresolved`) that never verify claims or clear conflict status, and same-tenant property dedup **candidates** with human review that never auto-merges. No title verification, no automatic property merge, and no complete evidence graph. |
| E02 | AI Property Advisor | Planned |
| E03 | Transaction & Legal Workspace | Partial (integration-tested slice). Bounded transaction cases with visibility-scoped participants, threaded comments, professional review requests, versioned workspace-intent-only offers with advisory-lock concurrency, case-history export gated on `case_history_export` consent, plus diligence and collaboration from 025. Not binding contracts, payments, title, or legal verification |
| E04 | Living Property Passport | Partial. Consent-gated append-only evidence snapshots (`passport_export`). Not a title certificate and `legal_ownership_asserted` is forced false |
| E05 | Ownership Action Engine | Partial. User-defined workspace tasks with complete/cancel. `ownership_changed` is forced false and `legal_effect` stays `none`. No ownership transfer |
| E06 | Real Estate Academy | Partial. Five introductory tracks (buyer, seller, owner, developer, investor) with learning outcomes, source-dated versioned lessons, reviewer and locale metadata, release/withdrawal workflow, and synthetic deal exercises. Not accredited education; no certificates in this slice |
| E07 | SpatialLedger GIS Intelligence | Planned |
| E08 | Property Valuation & Market Intelligence | Planned |
| E09 | Layout & Architecture Concept Studio | Planned |
| E10 | Development & Business Feasibility | Planned |
| E11 | Marketplace & Professional Network | Planned |
| E12 | Time-Versioned Spatial Digital Twin | Planned |
| E13 | Institutional API & Evidence Attestations | Planned |

Shared authorization includes authenticated API context, tenant RLS, property grants, creator-managed sharing/revocation, and atomic audit outbox records. Document delivery remains a domain policy only. No engine is declared complete. No public deployment, official integration, legal title certification or paid pilot is implied.

Truth for current `main` (E03/E04/E05 partial slices):

- **E04** and **E05** are partial via `infra/db/024_passport_and_ownership_actions.sql` plus E05.2 `infra/db/026_ownership_action_rule_suggestions.sql`. Passport versions snapshot evidence ids after live export consent and never assert title or legal ownership. Ownership-action tasks are workspace tracking only. Published rule versions can suggest tasks after acknowledgment of source context; they never claim mandatory legal filings or transfer ownership.
- **E03** collaboration remains in `025`; the transaction legal workspace launch slice is `027_transaction_legal_workspace.sql` (cases, participants, versioned workspace-intent offers). Not binding contracts, payments, title, or legal verification. No ownership-transfer helper.
- **E06.1** is partial via additive `infra/db/028_academy_introductory_tracks.sql`: tenant-scoped seed of five starter tracks, source-based lesson versions, synthetic exercises, and owner-gated release/withdrawal. Web surface `/academy`. No quizzes, progress ledger, or completion certificates in this slice.
- `/showcase` (`apps/web/public/showcase/index.html`, PR #46) is a **static mockup**. It has no Property Identity API client. It does not move any engine out of Planned or Partial.
- Coverage commitments remain Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. All 13 engines stay bounded launch commitments.
