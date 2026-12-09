# Release readiness

**Verdict: NOT ready for GA / production release.**

Updated: 2026-12-09 (BB-01). Synthetic Phase 1 engineering milestone is closed; release gates below remain open. See [`DECISION_LOG.md`](DECISION_LOG.md).

## Gate checklist

| Gate | State | Evidence |
| --- | --- | --- |
| Functional vertical slice (E01 partial + bounded E03–E05) | Partial pass | Active API **0.22.0** (`apps/api/openapi.json`) + web workspace through migration **025** (graph/conflicts/dispositions/dedup candidates, diligence + collaboration invitations/evidence requests, passport versions, non-title ownership tasks, membership-session checks). Not all blueprint journeys |
| Phase 1 synthetic engineering milestone | Pass (engineering only) | [`PHASE1_EXIT.md`](PHASE1_EXIT.md); walkthrough on schema 025; PRs #48/#49/#57/#63. Not production acceptance |
| All 13 engine end-to-end workflows | FAIL | E02 and E06–E13 planned; E03–E05 partial only |
| Live IdP enrollment | FAIL / BLOCKED | SF-006. Application session posture is not provider revocation |
| MFA freshness in production IdP tokens | FAIL / BLOCKED | Code ready; live unverified |
| Document malware scanning | FAIL / BLOCKED | SF-003 |
| Tenant isolation continuous verification | Partial | PostGIS CI-proving (#48); production PostGIS acceptance open |
| Independent security review | FAIL | None |
| Privacy / deletion / restore | FAIL | Not implemented |
| External immutable audit | FAIL | App ledger only |
| Legal / data rights approvals | FAIL | Pending |
| Ops SLOs / restore drills | FAIL | Pending |
| Commercial / paid pilot validation | FAIL | Pending |
| Signed cross-functional release decision | FAIL | Pending |

## What may be demonstrated

Private pre-alpha Property Identity workspace on loopback with synthetic or local-dev identity, with honest unverified claim labeling and fail-closed document quarantine. Interview demo scripts under `docs/interview/` describe that posture.

## What must not be claimed

- Production-hardened or independently reviewed
- Government affiliation, title verification, guaranteed valuation/returns/approvals
- Complete 13-engine product
- Live Keycloak enrollment completed on machines without a running provider
