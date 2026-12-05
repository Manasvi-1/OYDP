# Engine register

All 13 remain GA commitments. Only the domain foundations listed below exist in this package. “Planned” means no implemented engine workflow.

| ID | Engine | State |
|---|---|---|
| E01 | Property Identity & Evidence Graph | Partial. Private create/read/share, unverified claims (optional live source citation), audited correction, delegated write, quarantined documents with optional claim/source/identifier attribution (web write UI on PR #38), versioned identifiers, rights-unknown sources, reviews that are not title (optional source/claim/document/identifier citation), creator-consent export with cited sources, a read-only evidence-graph projection, unresolved evidence-conflict signals including withdrawn-source citations, append-only human dispositions (`noted` / `kept_unresolved`) that never verify claims or clear conflict status, and same-tenant property dedup **candidates** with human review that never auto-merges. No title verification, no automatic property merge, and no complete evidence graph. |
| E02 | AI Property Advisor | Planned |
| E03 | Transaction & Legal Workspace | Bounded diligence requests and notes on a property the caller can already read. Not offers, payments, or legal conclusions. The rest of the workspace is planned |
| E04 | Living Property Passport | Planned |
| E05 | Ownership Action Engine | Planned |
| E06 | Real Estate Academy | Planned |
| E07 | SpatialLedger GIS Intelligence | Planned |
| E08 | Property Valuation & Market Intelligence | Planned |
| E09 | Layout & Architecture Concept Studio | Planned |
| E10 | Development & Business Feasibility | Planned. `apps/api/app/feasibility.py` evaluates caller-supplied capex, opex, revenue, break-even, NPV, IRR, and shocks. It is not mounted, stores nothing, and is not a feasibility workflow |
| E11 | Marketplace & Professional Network | Planned |
| E12 | Time-Versioned Spatial Digital Twin | Planned |
| E13 | Institutional API & Evidence Attestations | Planned |

Shared authorization includes authenticated API context, tenant RLS, property grants, creator-managed sharing/revocation, and atomic audit outbox records. Document delivery remains a domain policy only. No engine is declared complete. No public deployment, official integration, legal title certification or paid pilot is implied.

Truth for `origin/main` @ `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (2026-12-04):

- **E04** and **E05** are **Planned**. This SHA has no passport or collaboration migration (`infra/db` ends at `023_property_dedup_candidates.sql`). Uncommitted work on other branches is not part of this register.
- `/showcase` (`apps/web/public/showcase/index.html`, PR #46) is a **static mockup**. It has no Property Identity API client. It does not move any engine out of Planned or Partial.
- Coverage commitments remain Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. All 13 engines stay bounded launch commitments.

Phase 4 refresh against `origin/main` `afb5aef2e798155e0472222972ad10a038118d49`: **E07, E08, E09, E10, and E12 stay Planned.** `T-NEXT-009` on that main is CI-proving (PR #48, PostGIS 16 image, tenant and checksum proof). It is not SpatialLedger. The E10 row names an unmounted arithmetic module only.
