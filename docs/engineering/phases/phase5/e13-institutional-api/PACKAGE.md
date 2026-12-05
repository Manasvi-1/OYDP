# E13 — Institutional API & Evidence Attestations

**Engine state:** `planned` / `NOT_STARTED`.  
**This package:** acceptance boundary and a key rotation/revocation test plan. It is not an API, a key store, or a passed test.

Blueprint bounded GA capability (master blueprint §04, engine specification Engine 13): a versioned read-only API, tenant-scoped keys, field-level consent grants, audit, pagination, and a signed response digest. The specification constraint is stricter than a generic read API: Engine 13 never leaves field-level partner grants. The v1 GA minimum adds: contracted access, no bulk extraction outside grants, revocation tested, and no zero-knowledge proof or legal title certification.

Data-flow boundaries already named: mass record extraction, cross-partner grant bypass, stale revoked key, misleading cryptographic claims.

The private Property Identity API is not this engine. `GET /v1/properties` and the evidence-graph routes serve member sessions. They are not partner keys, not field-level institutional grants, and not attestations.

Active disclosure, unchanged by this package: `apps/web/app/engines/page.tsx` — “No institutional attestation product surface is implemented.”

## Separate authorization

Issuing partner credentials, publishing an institutional base URL, buying a KMS or a paid gateway, and merging any E13 branch to `main` are separate decisions. This package authorizes none of them.

## Current evidence

Searched at `origin/main` @ `afb5aef2e798155e0472222972ad10a038118d49` on 2026-12-05 (refresh of the `078e5a6` search in PR #54):

- No partner, institution, API-key, attestation, or response-digest routes under `apps/api`.
- No key table under `infra/db`.
- Member authentication is OIDC RS256 access tokens (`apps/api/app/auth.py`). Those tokens are not tenant API keys and must not be reused as partner credentials.
- Pagination (`apps/api/app/pagination.py`) is a cursor helper for current list routes. Reuse of the idea is allowed later. Today’s cursors are not bound to a partner grant.
- Audit outbox (`infra/db/013`) records member actions. It does not sign partner payloads and it is not an external write-once store.
- Consent purpose is only `passport_export`. A field grant for a partner is a different record: partner identity, tenant, property or collection, field names, expiry, and the key id allowed to use it.
- MFA and membership not-before protect member writes. They do not revoke a partner key, because no partner key exists.
- `/showcase` text that says “SHA-256 evidence attestation” is concept copy. No digest is produced. A future digest must be described as payload integrity, not as a government certificate, a title attestation, or a zero-knowledge proof.
- CI on this commit (API smoke, PostGIS database security, Playwright, reference checks) authenticates member sessions. It does not issue, rotate, or revoke a partner key. E13-K-01 through E13-K-24 stay **NOT_RUN**.
- No key migration was added. `infra/db` still ends at `023`.

`docs/ROADMAP.md` Milestone 4 still has E13 unchecked.

## Dependencies before a partner read can be called real

| Dependency | Why | State at baseline |
| --- | --- | --- |
| Contracted tenant | A key belongs to one tenant. Cross-tenant use is a failure. | Tenant RLS exists for members |
| Field-level grant separate from `passport_export` | Export consent is not a partner grant | Only export purpose exists |
| Key issuance and storage | Secret shown once; only a hash and a non-secret prefix stored | Absent |
| Read-only surface | Partner credentials cannot call member mutations | Absent |
| Versioning | Clients pin a contract; unknown versions fail closed | Active OpenAPI is `0.20.0` for the member API, not a partner contract |
| Pagination bound to grant | Cursors must not walk into another tenant, partner, or ungranted field | Helper exists; binding does not |
| Per-request audit | Allows and denials are both audited | Member audit exists; partner audit does not |
| Signed digest | Verifies the body OYDP sent. It does not certify title or official records. | Absent |
| Immediate revocation and rotation | Stale keys are an explicit threat | Absent |
| Rate limit and page cap | Mass extraction | Process-local member throttle only |
| Legal/data-rights gate | A partner contract is a data-rights event | Gate 2 unsigned |
| Coverage row | Response must not attach unconfirmed authority claims | All regions unconfirmed |

E11 is not required for a partner read of evidence the owner already consented to share with that partner. E11 must not leak into E13: a marketplace summary allow-list is not a partner grant, and a partner key must not read listing questions or abuse reports unless a separate grant names those fields.

## Product rules for a later slice

Future behavior, if built, stays in `apps/api` + `infra/db`. The historical path `/v1/partners/evidence` is a design example, not a shipped route.

- Keys are random, tenant-scoped, and bound to one partner identity inside that tenant. The plaintext secret is returned once at create or rotate. The database stores a password hash (or equivalent one-way verifier) and a display prefix. Logs must not contain the secret.
- A key can authenticate only `GET` (or HEAD) on the partner contract. `POST`, `PUT`, `PATCH`, and `DELETE` with a partner key are rejected even if the same subject also has a member token on another header. One request, one credential type.
- The handler loads the grant server-side. The client does not send the field list as an authorization source. Ungranted fields are omitted. Missing data is omitted or returned as unknown. It is not filled in.
- Response version is explicit. A request for an unknown version fails. A handler must not silently serve a newer version that adds fields.
- Pagination returns a bounded page. The cursor commits the tenant id, key id, grant version, and filter. Replaying a cursor after grant narrowing, key revocation, or tenant mismatch fails.
- Every allow and deny writes an audit event: tenant, key id (not secret), partner id, property ids touched, grant version, result, and request id. The partner cannot update those rows through the app role.
- The signed digest covers a canonical encoding of the response body (stable field order, no extra whitespace ambiguity). Verification uses a published verification key. Failure to verify means the payload is not intact. It does not mean the underlying evidence is false, and success does not mean a registry confirmed it.
- Copy in the payload and in docs must say the digest attests to **OYDP’s response bytes**, not to title, government records, or a court.
- Rotation creates a new secret and sets a written overlap or cutover. Overlap longer than zero must be tested. Revocation sets the key unusable on the next request, including requests already holding a cursor.
- Bulk export, unbounded `limit`, and “all properties in the tenant” without a grant that explicitly allows that collection are rejected.

Algorithm choice (hash, signature scheme, KMS) is an implementation decision for the change that builds E13. This package does not select a vendor or a paid service.

## Key rotation and revocation test plan

**Execution status: NOT_RUN.** No test file was added. A future implementation must automate these cases against a disposable database using the restricted app role. Unit tests that stub the verifier are not enough for the revocation and cross-tenant rows.

Shared fixture: tenant A with partner P1 and partner P2; tenant B with partner P3. Property in A has a label, a jurisdiction string, an unverified claim, and a quarantined document. Grant G1 allows P1 to read label only. Grant G2 allows P2 to read label and jurisdiction. No grant exists for document bytes, claims, or graph edges. Keys K1, K2, K3 match those partners. A member owner token exists and must not be accepted on the partner route.

| ID | Case | Action | Required result |
| --- | --- | --- | --- |
| E13-K-01 | Issuance | Create K1 | Response shows the secret once. A later get of the key record returns prefix only. Database row has no plaintext secret. |
| E13-K-02 | Tenant scope | Call with K1 and a body or query that names tenant B | Denied. No audit row that leaks B’s property payload. |
| E13-K-03 | Read-only | `POST`/`PUT`/`PATCH`/`DELETE` with K1 against partner or member routes | Denied. No property, claim, consent, or document mutation. |
| E13-K-04 | Member token on partner route | Owner OIDC token calls the partner contract | Denied. Member API and partner API do not accept each other’s credentials. |
| E13-K-05 | Field consent | `GET` with K1 | Body contains the label only. Jurisdiction, claims, document fields, storage keys, and reviews are absent. |
| E13-K-06 | Cross-partner grant | K1 requests a field that only G2 allows | Field absent or request denied. K2 still receives jurisdiction under G2. |
| E13-K-07 | Document non-grant | K1 or K2 requests document content | Denied. No bytes, no download URL. Quarantine is not the only control; the grant also excludes the field. |
| E13-K-08 | Unknown version | Request a version that was not published | Fail closed. Response is not a downgrade or upgrade that adds fields. |
| E13-K-09 | Pagination bound | Walk pages with a valid cursor, then alter the cursor’s tenant, key, or grant version | Tampered cursor denied. Honest walk never returns P2’s extra fields to K1 or B’s rows to K1. |
| E13-K-10 | Page cap | `limit` above the maximum or a request for every property without a collection grant | Rejected. No silent truncation that still returns ungranted rows. |
| E13-K-11 | Audit allow and deny | One success and one cross-tenant failure | Both audited with key id, not secret. App-role update and delete of those audit rows fail. |
| E13-K-12 | Digest happy path | Verify the signature over the canonical body with the published verification key | Verifies. Documented meaning is payload integrity only. |
| E13-K-13 | Digest tamper | Flip one byte, reorder a field, or add a field after signing | Verification fails. |
| E13-K-14 | Misleading claim | Client or handler tries to set `title_verified`, `government_attested`, or a ZK flag | Rejected or impossible in the schema. OpenAPI description does not promise title or official attestation. |
| E13-K-15 | Rotation cutover | Rotate K1 to K1b with zero overlap | Next request with K1 denied. K1b succeeds under the same grant. Old secret is not stored. |
| E13-K-16 | Rotation overlap | If the implementation allows a non-zero overlap, use both keys inside the window and the old key after the window | Both succeed only inside the window. Old key fails after. Audit distinguishes the two key ids. |
| E13-K-17 | Immediate revocation | Revoke K1b, then retry the same request and an in-flight cursor | Both denied on the next call. No cached grant survives the revoke inside the app process. |
| E13-K-18 | Revoke one partner only | Revoke K1b | K2 and K3 still work under their own grants. P1 stays unable to use K2. |
| E13-K-19 | Grant revoke versus key revoke | Leave K2 active and revoke G2 | K2 authenticates and then receives no granted fields (or a defined empty denial). It does not keep serving the old field set. |
| E13-K-20 | Stale key after membership change | Revoke the human who created the key, if issuance was member-gated | Already-issued keys follow the key’s own revoke/rotate rules. Creator membership is not silently equivalent to key revocation unless the implementation says so and tests it. Default for this plan: key lifetime is independent, and a runbook must revoke keys explicitly. The test records which rule shipped. |
| E13-K-21 | Cross-tenant key id | Present K3 (tenant B) against tenant A’s property id | Denied. |
| E13-K-22 | Secret handling | Force a validation error and a server error on the partner route | Logs and response bodies contain no key secret, no document plaintext, and no other tenant’s payload. |
| E13-K-23 | Rate and extraction | Many sequential full-page reads with a grant of one field on one property | Throttle or a hard quota engages. Process-local memory is not an acceptance result for multi-worker deployment. |
| E13-K-24 | Consent narrower than export | Property has `passport_export` and no partner grant | Partner read denied. Export consent did not create G1. |

E13-K-15 and E13-K-17 are the minimum rotation and revocation proof. Shipping keys without those two executed tests leaves the engine on `planned` or, at most, an untested generated source. It does not reach `integration-tested`.

## Explicit exclusions

- Government attestation, title certification, registry write-back, or a claim that a digest is a legal signature under a statute.
- Zero-knowledge proofs.
- Partner writes into the evidence graph.
- Reusing OIDC access tokens as API keys.
- Putting partner secrets, private property records, or `.env` files in git.
- Paid API gateway, KMS, or metering spend without a separate authorization.
- Public deployment.
- Treating the member OpenAPI document as the institutional contract.
- Marking roadmap Milestone 4 or 5 complete from this document.
