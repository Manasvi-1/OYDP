# E11 — Marketplace & Professional Network

**Engine state:** `planned` / `NOT_STARTED`.  
**This package:** acceptance boundary and a withdrawal/abuse test plan. It is not an API, a migration, or a passed test.

Blueprint bounded GA capability (master blueprint §04, engine specification Engine 11): consent-based listings, buyer questions, owner-approved enquiries, professional profiles, and a moderation queue. Historical GA minimum in the v1 blueprint adds a voluntary property **summary**, documented seller permission, restricted evidence kept off the public surface, reporting, moderation, and anti-spam. Eligibility of a professional is a recorded status with a stated basis, not a government license check, unless a later reviewed source says otherwise.

Sensitive boundaries already named in the data-flow extract: seller impersonation, doxxing, harassment, document leaks, spam.

Active disclosure, unchanged by this package: `apps/web/app/engines/page.tsx` — “No marketplace workflow is implemented.”

## Separate authorization

Implementing E11, deploying it, charging for listings or professional placement, and merging any E11 branch to `main` are separate decisions. This package authorizes none of them.

## Current evidence

Searched at `origin/main` @ `afb5aef2e798155e0472222972ad10a038118d49` on 2026-12-05 (refresh of the `078e5a6` search in PR #54):

- No marketplace, listing, enquiry, question, profile, or moderation symbols under `apps/api`.
- No matching migration under `infra/db`.
- Consent writes accept only `purpose = passport_export`. That purpose gates E01 export. It is not permission to list a property or to release an enquiry.
- Document bytes stay quarantined until a scanner marks `pass`. The scanner is unset and fail-closed. A listing API must not return document bytes, storage keys, or pre-signed download URLs.
- Property `jurisdiction` is free text. A listing must not infer Bengaluru, a planning authority, or a survey number from that string.
- Claims stay unverified. Reviews have no title effect. Conflict dispositions do not clear conflicts. Dedup review does not merge properties. None of those states may appear on a listing as “verified”, “cleared”, or “sold”.
- Mutation rate limiting is process-local. It is not the anti-spam control this engine needs at GA.
- `/showcase` describes a future marketplace in static HTML. That page is a UI prototype / visual mockup.
- Playwright’s engines step opens the engines page. The E11 row there still says “No marketplace workflow is implemented.” A green job `disposable playwright e2e` ([47390576445](https://github.com/Manasvi-1/OYDP/actions/runs/47390576445)) does not execute E11-W-01 through E11-W-22.
- No listing migration was added. `infra/db` still ends at `023`.

`docs/ROADMAP.md` Milestone 4 still has E11 unchecked. `docs/implementation/TRACEABILITY.md` still says marketplace is not implemented. Both match the code.

## Dependencies before any listing can be called real

| Dependency | Why it blocks a truthful E11 slice | State at baseline |
| --- | --- | --- |
| Distinct owner consent purpose | Listing consent must be explicit, revocable, and narrower than export consent | Only `passport_export` exists |
| E01 read grant for the owner | A member who cannot read the property cannot list it | Implemented for properties, not for listings |
| Quarantine boundary | Restricted evidence never travels through a listing or enquiry payload | Implemented for documents; no listing projection exists |
| MFA on publish, withdraw, approve, moderate, and profile eligibility changes | High-risk writes | MFA helper exists; no E11 routes use it |
| Tenant RLS + IDOR negatives | Cross-tenant listing read is a data leak | Pattern exists on E01; no E11 tables |
| Append-only audit | Withdrawal, abuse reports, and moderation decisions must be reconstructable | In-database ledger only; not external WORM |
| Distributed abuse throttle | Spam and enquiry flooding | Not implemented |
| Coverage matrix row for the property’s region | Copy must not state an official source the region has not confirmed | All four regions unconfirmed |
| Moderation capacity | A queue with no reviewer is not moderation | No queue, no role |

E02–E10 and E12 are not prerequisites for a redacted summary listing. They are prerequisites for any listing sentence that mentions advisor guidance, legal conclusions, GIS, value, layout approval, feasibility, or a twin. Those sentences are out of scope until those engines exist and are allowed by the coverage matrix.

## Product rules for a later slice

Future routes, if built in `apps/api`, stay inside the modular monolith. Historical blueprint examples (`/v1/listings`, `/v1/enquiries`) are names from a design document, not a contract shipped here. Suggested shape, still unimplemented:

- Owner publishes a **summary** listing only after a live listing-consent row whose purpose is not `passport_export`.
- Consent records the property, the field allow-list, the audience (private invite, professional directory, or broader discovery), and an expiry.
- Buyer questions are untrusted text. They do not trigger tools, scrapers, or model calls.
- An enquiry is invisible to the buyer-side recipient until the owner approves that enquiry. Approval is a write, MFA-gated, audited, and idempotent.
- Professional profiles store display name, role label, eligibility status (`unknown`, `self-declared`, `reviewed`), and referral disclosure. `reviewed` requires a named human reviewer and a date. It is not “government verified”.
- Moderation can hide a listing, reject a question, or record an abuse report. It cannot verify title, complete a sale, or change claim verification.
- Withdrawal by the owner hides the listing without waiting for a moderator. Withdrawal does not delete the audit trail.
- Listing price text, if ever collected, is an ask. It is not a completed sale price and not a valuation from E08.

Migrations, if later approved, are new files under `infra/db` only, after `023`, with checksum discipline. Do not add them to root `migrations/`.

## Withdrawal and abuse test plan

**Execution status: NOT_RUN.** No test file was added. A future implementation must add these as automated tests under `apps/api/tests` and `tests/integration`, plus web tests if a UI is added. Passing some other suite does not satisfy this plan.

Shared fixture for every case: two tenants (A and B), each with an owner and a second member; tenant A has a private property, an unverified claim, a quarantined document, and a live `passport_export` consent. OIDC subjects are strings. Database role is the restricted app role, with RLS forced.

| ID | Case | Action | Required result |
| --- | --- | --- | --- |
| E11-W-01 | Consent is purpose-specific | Publish using only `passport_export` | Denied. No listing row. |
| E11-W-02 | Owner consent required | Tenant A non-owner, even with property read, publishes | Denied. Seller impersonation fails closed. |
| E11-W-03 | Cross-tenant publish | Tenant B owner posts a listing for tenant A’s property | Denied. No row visible in B. |
| E11-W-04 | Field allow-list | Publish with consent that allows label and jurisdiction only | Response and any later read omit claims, document ids, storage keys, review text, and graph payloads. |
| E11-W-05 | Document leak | Reader requests the listing and any enquiry thread | No ciphertext, plaintext, or download URL for the quarantined object. Scan state is irrelevant because bytes are out of scope. |
| E11-W-06 | Unverified stay unverified | Listing projection | No `title_verified`, no “cleared conflict”, no “merged”, no “sold”. |
| E11-W-07 | Question before approval | Buyer in tenant A files a question | Stored as untrusted text. Not delivered as an approved enquiry. No tool side effect. |
| E11-W-08 | Owner approval | Owner approves one enquiry | Recipient can read that enquiry only. A second unapproved enquiry stays hidden. MFA required on the approve call. |
| E11-W-09 | Approval after withdrawal | Owner withdraws, then a stale approve request is replayed | Approve denied. Enquiry is not exposed. Audit shows withdraw before the denied approve. |
| E11-W-10 | Withdrawal hides discovery | Owner withdraws a live listing | Subsequent list/search/profile links omit it. Owner can still see the withdrawn record and its audit. |
| E11-W-11 | Withdrawal is owner-scoped | Moderator or other member withdraws without an owner grant | Denied, unless a later written policy creates a distinct moderator-hide action. Moderator-hide must not be stored as owner withdrawal. |
| E11-W-12 | Consent revoke | Owner revokes listing consent without a separate withdraw call | Listing becomes hidden on the next read. Equivalent safety to withdrawal. |
| E11-W-13 | Abuse report does not grant access | Member reports harassment on a listing they cannot read | Report is accepted or denied by an explicit rule, but the response body contains no private evidence, no document bytes, and no extra grant. |
| E11-W-14 | Abuse queue | A valid report from a reader who can see the summary | Moderation queue shows the report. The listing stays up until a moderator hide or an owner withdrawal. No automatic title or fraud conviction. |
| E11-W-15 | Harassment text | Question body contains another member’s contact data or an instruction to a model | Stored or rejected as content policy. Not executed. Not copied into a public profile field. |
| E11-W-16 | Spam | Same subject repeats questions or enquiry creates past the chosen limit | Further writes rejected. Limit must be defined for more than one API process; a single-process memory counter is not an acceptance result. |
| E11-W-17 | Cross-tenant read | Tenant B lists, gets, questions, approves, reports, or moderates tenant A’s listing id | Denied. Id guessed or leaked still fails. |
| E11-W-18 | Revoked membership | Owner revokes the buyer’s membership, then the buyer reads the approved enquiry | Denied using membership not-before rules. Application not-before is not provider revocation; the live-IdP case stays a Phase 2 residual until SF-006 is closed. |
| E11-W-19 | Moderator least privilege | Moderator account reads a property the listing allow-list excluded | Denied. Moderation of the summary does not expand field consent. |
| E11-W-20 | Audit integrity | Withdraw, report, hide, and denied approve | Each produces an append-only audit record the acting member cannot update or delete through the app role. |
| E11-W-21 | Ask versus sale | Client sends a completed-sale flag or an E08 value | Rejected or ignored. Response does not state a market value or a completed transaction. |
| E11-W-22 | Region copy | Listing jurisdiction is the string “Bengaluru Urban” with no coverage row confirmed | Response does not claim a corporation, planning authority, Bhoomi, or RERA integration. |

Negative authorization is mandatory. A test that only checks the happy path does not satisfy E11-W-02, E11-W-03, E11-W-17, or E11-W-19.

## Explicit exclusions

- Public deployment of listings.
- Paid placement, lead fees, or a paid pilot.
- Scraping NoBroker, Magicbricks, or any government portal (blueprint sources S15, S16, S03–S09 are citations, not integrations).
- Publishing document bytes, full evidence graphs, or partner-key material.
- Auto-merge, title verification, legal conclusions, or “verified professional” badges without a recorded review.
- Using the showcase page as the marketplace UI.
- Marking this plan `integration-tested` before the cases above have been executed and the counts recorded.
