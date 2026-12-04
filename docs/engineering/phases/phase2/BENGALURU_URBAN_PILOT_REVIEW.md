# Bengaluru Urban pilot review

Gate P2-6 / G-REVIEW. Real property records stay forbidden. `app.phase2_gates.pilot_real_records_allowed` returns false in this revision. `scripts/phase2_review_gate.py` exits 2.

Owner: **independent security reviewer**. The implementing repository owner cannot check these boxes and call the review done.

This pilot geography is **Bengaluru Urban** only. A pass here does not cover Bengaluru Rural, other Karnataka districts, or Hyderabad. OYDP is not a government authority. The review must not be written up as title verification, official registry integration, a guaranteed valuation, or development approval.

## Stop rule

Do not load, import, or demo real land records, real party names, or real document bytes until every row below has evidence from someone who is not the author of the change under review.

Synthetic DevOidc sessions, generated PDF/PNG/JPEG fixtures, and disposable database tenants are allowed for engineering tests. They are not this pilot.

## Independent review gate

`assess_pilot_review` rejects:

- a missing record (`BLOCKED`)
- reviewer name or affiliation in {self, oydp, repository owner, ci, dev, author}, or an affiliation that contains `oydp` (`REJECTED`)
- `geography` other than `Bengaluru Urban`, including Bengaluru Rural and Hyderabad (`REJECTED`)
- a record that omits reviewer, affiliation, date, scope, or `findings_acknowledged: true` (`BLOCKED`)

A structurally complete record still leaves `real_records_authorized` false and `closes_g_review` false. Authorizing records requires a later change that cites the written review. Do not flip the predicate in the same commit that adds the feature being reviewed.

## Checklist

| # | Evidence required before any real Bengaluru Urban record | Status |
| --- | --- | --- |
| 1 | Named reviewer, affiliation outside OYDP, date, and the commit range reviewed | BLOCKED |
| 2 | Findings written by that reviewer, including residuals they accept | BLOCKED |
| 3 | Remediation tracked for every finding they did not accept | BLOCKED |
| 4 | Live IdP gate no longer BLOCKED, or the reviewer explicitly accepts SF-006 as a pilot residual. DevOidc is not that acceptance | BLOCKED |
| 5 | Real scanner gate no longer BLOCKED, or the reviewer accepts fail-closed quarantine with no content download. A CI `FakeScanner` is not that acceptance | BLOCKED |
| 6 | Counsel checklist `RETENTION_CONSENT_LEGAL_HOLD.md` signed for the record classes the pilot will hold | BLOCKED |
| 7 | Threat model row for the pilot data set, including who can read documents and audit | BLOCKED |
| 8 | Cross-tenant negative tests re-run on the build that will hold the records | BLOCKED |
| 9 | No production claim in the pilot script, UI, or export packet | BLOCKED |
| 10 | Geography statement in the pilot instructions: Bengaluru Urban only | BLOCKED |
| 11 | Incident roles in `RATE_LIMIT_AND_INCIDENTS.md` named as people, not only roles, for the pilot window | BLOCKED |
| 12 | A decision that the pilot is still private and pre-production | BLOCKED |

## After the review exists

1. Store the review outside the git history if it contains sensitive findings. Commit a short pointer: reviewer affiliation, date, commit SHA, and where the full text is kept.
2. Update `docs/engineering/SECURITY_STATUS.md` only to match that document. Do not mark G-REVIEW closed from this checklist.
3. Only then propose a change that can return true from `pilot_real_records_allowed`, limited to Bengaluru Urban tenants created for the pilot.
