# Engine register

All 13 remain GA commitments. Only the domain foundations listed below exist in this package. “Planned” means no implemented engine workflow.

| ID | Engine | State |
|---|---|---|
| E01 | Property Identity & Evidence Graph | Partial. Private create/read/share, unverified claims (optional live source citation), audited correction with creator-gated **correction requests** (delegate request, creator approve/reject), delegated write, quarantined documents with optional claim/source/identifier attribution (web write UI on PR #38), versioned identifiers with **jurisdiction tags** and tenant-scoped **candidate search** (caller-supplied jurisdiction; automatic geo scope blocked pending BB-06), rights-unknown sources, reviews that are not title (optional source/claim/document/identifier citation), creator-consent export with cited sources, a read-only evidence-graph projection with identifier version and conflict relationships, correction history links, and correction-request edges, unresolved evidence-conflict signals including withdrawn-source citations and structured **evidence_states** (including open correction requests), append-only human dispositions (`noted` / `kept_unresolved`) that never verify claims or clear conflict status, and same-tenant property dedup **candidates** with human review that never auto-merges. Web: `/search` and identity-tab correction requests. No title verification, no automatic property merge, and no complete evidence graph. |
| E02 | AI Property Advisor | Planned |
| E03 | Transaction & Legal Workspace | Partial. Diligence notes plus hashed participant invitations and diligence evidence requests. Acceptance grants existing read/write scopes. Reviews are workspace notes, not legal verification. Offers and payments remain planned |
| E04 | Living Property Passport | Partial. Consent-gated append-only evidence snapshots (`passport_export`). Not a title certificate and `legal_ownership_asserted` is forced false |
| E05 | Ownership Action Engine | Partial. User-defined workspace tasks with complete/cancel. `ownership_changed` is forced false and `legal_effect` stays `none`. No ownership transfer |
| E06 | Real Estate Academy | Planned |
| E07 | SpatialLedger GIS Intelligence | Planned |
| E08 | Property Valuation & Market Intelligence | Planned |
| E09 | Layout & Architecture Concept Studio | Planned |
| E10 | Development & Business Feasibility | Planned |
| E11 | Marketplace & Professional Network | Planned |
| E12 | Time-Versioned Spatial Digital Twin | Planned |
| E13 | Institutional API & Evidence Attestations | Planned |

Shared authorization includes authenticated API context, tenant RLS, property grants, creator-managed sharing/revocation, and atomic audit outbox records. Document delivery remains a domain policy only. No engine is declared complete. No public deployment, official integration, legal title certification or paid pilot is implied.

Truth for this branch (E03 collaboration stacked on the passport/ownership slice; not a description of untouched `origin/main`):

- **E04** and **E05** on this branch are partial via additive `infra/db/024_passport_and_ownership_actions.sql`. Passport versions snapshot evidence ids after live export consent and never assert title or legal ownership. Ownership-action tasks are workspace tracking only. E03 collaboration is additive `infra/db/025_collaboration_invitations_evidence_requests.sql`: hashed invitation tokens, scoped grant on accept, and evidence-request workflow that cannot claim legal verification. No jurisdiction rule pack and no ownership-transfer helper.
- `/showcase` (`apps/web/public/showcase/index.html`, PR #46) is a **static mockup**. It has no Property Identity API client. It does not move any engine out of Planned or Partial.
- Coverage commitments remain Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. All 13 engines stay bounded launch commitments.
