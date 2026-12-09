# Phase 1 engineering exit

Phase 1 covers the synthetic private Property Identity and Evidence Graph journey on the active API and schema through migration 025. Production qualification and real-record pilot acceptance have separate evidence requirements.

**Status (2026-12-09, BB-01):** The **synthetic engineering milestone is closed** on `main` after PR #63. **Release / pilot gates remain open.** See [`DECISION_LOG.md`](DECISION_LOG.md) (2026-12-09 BB-01).

## Engineering scope

- **P1-1 Evidence lineage.** The read-only graph includes existing claim, document, and review citations, identifier replacements and conflicts, and property correction links. It uses the existing property read policy and tenant-scoped queries. The response projects IDs and relationship types and keeps title verification false.
- **P1-2 Conflict workspace.** Identifier conflicts show the prior identifier next to the unresolved signal. Withdrawn citations and recorded dispositions remain visible, and disposition history preserves the unresolved state.
- **P1-3 MFA.** The synthetic API journey exercises correction, export, and scan denials with a valid owner token lacking MFA. The same token retains authorized read access.
- **P1-4 Web coverage.** The document tab requests a scan with the signed-in session. The API enforces property write access and MFA. An unavailable scanner leaves the document quarantined; download requires a passing scan.
- **P1-5 PostGIS CI.** The active database-security lane uses the PostGIS 16 service, replays migration checksums, and tests tenant isolation with the runtime role. Prior CI proof is recorded in the walkthrough reference. Production PostGIS acceptance requires evidence from the production environment.

## Verification

Run the active API and PostgreSQL integration suites with the active Python path and a disposable database. Run the Next.js unit tests, type checker, and browser harness. The [synthetic walkthrough reference](PHASE1_PR4_SYNTHETIC_WALKTHROUGH.md) records the commands, boundaries, and earlier schema 023 evidence.

## Release boundary

The synthetic journey uses a local development identity provider and disposable data. Live identity and MFA, production scanning, production PostGIS, external audit storage, privacy operations, and independent security review remain open for pilot qualification. All 13 blueprint engines remain launch commitments.
