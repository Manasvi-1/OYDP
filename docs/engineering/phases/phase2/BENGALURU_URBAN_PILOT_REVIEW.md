# Bengaluru Urban pilot review

Gate P2-6 / G-REVIEW. Real property records stay forbidden. `app.phase2_gates.pilot_real_records_allowed` returns false in this revision. `scripts/phase2_review_gate.py` exits 2.

Accountable role: **independent security reviewer**. Named person: **UNASSIGNED**. The implementing repository owner cannot check these boxes and call the review done.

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

A structurally complete record still leaves `real_records_authorized` false, `closes_g_review` false, `source_rights` BLOCKED, and `jurisdiction_polygons` BLOCKED. The named person stays UNASSIGNED. Authorizing records requires a later change that cites the written review. Do not flip `pilot_real_records_allowed()` in the same commit that adds the feature being reviewed.

## Source rights and jurisdiction polygons

This repository does not contain a license or other grant to load Bengaluru Urban parcel, survey, or party records. It also does not contain an authoritative jurisdiction polygon. Do not draw or commit stand-in geometry and treat it as the district boundary. A pass on the review-record shape does not create either fact. Both stay BLOCKED until the named reviewer and the data owner record the source and the geometry they actually accept. Bengaluru Rural, other Karnataka districts, and Hyderabad are out of scope for this pilot page.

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
| 13 | Written source rights for every Bengaluru Urban record class the pilot would hold | BLOCKED |
| 14 | Authoritative jurisdiction polygon, with publisher and date. No stand-in geometry | BLOCKED |
| 15 | Named reviewer who is not the author, recorded outside a self-review | BLOCKED |

## After the review exists

1. Store the review outside the git history if it contains sensitive findings. Commit a short pointer: reviewer affiliation, date, commit SHA, and where the full text is kept.
2. Update `docs/engineering/SECURITY_STATUS.md` only to match that document. Do not mark G-REVIEW closed from this checklist.
3. Only then propose a change that can return true from `pilot_real_records_allowed`, limited to Bengaluru Urban tenants created for the pilot.
