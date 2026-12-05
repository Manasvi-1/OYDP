# Retention, consent, and legal hold

Phase 2 checklist for G-PRIVACY / P2-5. Nothing on this page is a legal opinion. Counsel has not signed it. Accountable role for sign-off: **counsel**. Named person: **UNASSIGNED**. Engineering role for the missing workflows: **repository owner**, also UNASSIGNED as a person. `scripts/phase2_retention_gate.py` exits 2. `counsel_signed()` is false.

Deletion is not implemented. `app.phase2_gates.deletion_implemented` returns false, and `deletion_allowed` stays false while that is true, while a legal hold is active, or while counsel has not signed.

## What the schema already does

Source: `infra/db/012_trusted_evidence.sql` and `POST/DELETE /v1/properties/{id}/consents`.

| Control | Current behavior |
| --- | --- |
| Purpose | Only `passport_export` |
| Who may grant or revoke | Property creator, and only while that creator's membership can still write |
| MFA | `require_mfa` on grant, revoke, and export |
| Tenant isolation | `FORCE ROW LEVEL SECURITY` on `property_consents` |
| Live consent | At most one unrevoked row per property and purpose |
| Export | Refused without that live creator consent. The packet says it is not a title certificate |
| Audit | Consent grant and revoke are ledger event types |

That consent is a product switch for one export. It is not a retention schedule, a deletion right, or a legal hold.

## Checklist

Each row stays open until counsel records the decision and engineering has a tested workflow. Do not check a row in this file as a substitute for that evidence.

| # | Question counsel must answer | Engineering consequence | Status |
| --- | --- | --- | --- |
| 1 | Which record classes exist (account, property, document ciphertext, audit, export)? | Separate retention per class. Do not invent one global TTL | BLOCKED |
| 2 | What is the retention period for each class, and which clock starts it? | A column or policy table plus tests. Not present | BLOCKED |
| 3 | Can a person withdraw `passport_export` and also demand deletion? | Revoke already stops a new export. Deletion does not exist | BLOCKED |
| 4 | What is copied into an export packet, and is that copy under the same hold? | Export is computed on read today. No stored packet archive was added here | BLOCKED |
| 5 | Who may place a legal hold, and which classes does it freeze? | Hold must fail closed: no deletion, no silent purge | BLOCKED |
| 6 | Does a hold outlive membership revoke and tenant offboarding? | Needs a tested rule. Not specified | BLOCKED |
| 7 | How is a hold released, and who signs the release? | Dual control. Not implemented | BLOCKED |
| 8 | What does restore mean after backup, and who may run it? | Restore drill is unbuilt. A database backup is not a drill | BLOCKED |
| 9 | Which geographies does the policy cover? | This pilot page does not extend a policy from Bengaluru Urban to Bengaluru Rural, other Karnataka districts, or Hyderabad | BLOCKED |
| 10 | May synthetic fixtures and real records share a tenant? | Real records stay forbidden until `docs/engineering/phases/phase2/BENGALURU_URBAN_PILOT_REVIEW.md` is signed | BLOCKED |

## Fail-closed rule until those rows close

- Do not add a deletion route that returns success.
- Do not add a job that purges rows because a timestamp elapsed.
- Do not treat `revoked_at` on `passport_export` as erasure of claims, documents, or audit.
- A legal hold, once it exists, denies deletion even if counsel has signed a deletion request.
- Audit rows are not a substitute for an external immutable sink (G-WORM stays open).

## Evidence still required

1. Written counsel decision naming the record classes, periods, hold authority, and geography.
2. Migrations and negative tests: cross-tenant delete denied, hold blocks purge, revoked consent blocks export, unauthorized restore denied.
3. A restore drill log with the database version, the operator role, and the result. Not this commit.
