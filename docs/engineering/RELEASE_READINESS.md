# Release readiness

**Verdict: NOT ready for GA / production release.**

Updated 6 December 2026 for audited main `2d0d2b0f7c6fe48c8525997150159a677475f7c2`. See the [eight blueprint gates](BUILD_BOOK.md#7-eight-release-gates), [BB-01 evidence](BB-01_EVIDENCE.md) and [owner and data-rights intake](EXTERNAL_GATE_INTAKE.md).

## Gate checklist

| Gate | State | Evidence |
| --- | --- | --- |
| Executable slices in E01/E03/E04/E05 | Partial | API 0.22.0 with schema 025 and the authenticated web workspace. |
| All 13 engine end-to-end workflows | FAIL | E02 and E06–E13 planned. All thirteen bounded journeys remain open. |
| Live IdP enrollment | FAIL / BLOCKED | SF-006. Application session posture is not provider revocation |
| MFA freshness in production IdP tokens | FAIL / BLOCKED | Code ready; live unverified |
| Document malware scanning | FAIL / BLOCKED | SF-003 |
| Tenant isolation continuous verification | Partial | Exact audited SHA passed PostGIS database security CI. |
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
