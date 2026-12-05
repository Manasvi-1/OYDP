# E03 — Transaction & Legal Workspace

**Phase position:** 3 of 6. After E04’s phase exit.  
**Label:** bounded diligence is `executable implementation` (partial) and `integration-tested` in CI history. The rest of the workspace is `planned`.  
**Phase-3 expansion:** `NOT_STARTED`.  
**Blueprint GA contract:** create a case, invite participants, request evidence, comment and reply, manage offers and legal-review outcomes, export an event history.  
**This phase does not include** offers, payments, escrow, or legal conclusions. Those stay planned until counsel writes the rules (`B-COUNSEL`). Current exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md). Track B is not on `afb5aef`, so the expansion stays a contract.

## What already exists (do not rebuild)

| Piece | Where | What it is |
| --- | --- | --- |
| Requests and notes | `infra/db/014_diligence_requests.sql` | Untrusted text. Status is only `open` or `closed`. Closing is a workspace flag, not a legal result |
| Routes | `POST/GET /v1/properties/{id}/requests`, notes, `.../close` | Open and close: creator with owner or editor role and MFA. Notes: a caller who can already read the property, while the request is open |
| Web | `/diligence` and the property diligence tab | Same bounds |
| Tests | `tests/integration/test_z_diligence.py` | Includes cross-tenant not-found |
| Audit | `record_diligence_audit` | `diligence.opened`, `diligence.noted`, `diligence.closed` |

`docs/implementation/TRACEABILITY.md` still says E03 is not implemented. The migration and routes above are the source of truth. `docs/implementation/DILIGENCE_REQUESTS.md` matches the code.

There is no case entity, no participant invite distinct from property grants, no checklist, no offer, and no legal-review outcome.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 grants, MFA, RLS, audit | Hard | The expansion rides the same property boundary |
| Existing `014` diligence | Hard | New checklist state hangs off a property the caller can already read. Do not replace request/note tables with a parallel product |
| E04 passport version id | Hard for one checklist item only | “Attach consented passport version” waits until E04 exit E1–E6. Other checklist items may cite E01 evidence ids and can be built in the same slice once E04 has exited, because the phase order says E04 first |
| Counsel on offers and legal effect | Hard for GA items that are **out of this phase** | Absence of counsel is why those items are excluded, not a reason to stub them |

## First expansion slice

A **checklist** on a property the caller can already read. Items are deterministic states, not free-text status:

`needed` → `attached` → `waived_by_creator` and a terminal `withdrawn`.

- `attached` points at an E01 document id, an E01 evidence-packet export id is not stored today so the pointer is a document id or, after E04, a passport version id. The pointer is a reference. It does not mark the evidence verified.
- `waived_by_creator` records the creator’s statement that the item is skipped. It is not a legal waiver opinion.
- Templates are seed rows of item titles (for example “sale deed copy”, “tax receipt”, “encumbrance narrative”). Template text is a prompt for humans. It is not a determination that the document is required by law.
- Invites, if included, add a same-tenant property read grant plus membership in an explicit checklist-reader set. They do not create accounts, email magic links, or cross-tenant access. If invite delivery needs a mail provider that is not configured, store the grant and show the participant in the app. Do not pretend mail was sent.
- Event history is the existing audit stream filtered to diligence and checklist event types. Export of that history is a JSON list for a reader of the property, with a notice that it is not a legal docket.

Web: extend the diligence surface. Do not add an offers tab.

## Exit criteria

Existing diligence stays green. Expansion exits are **not met**.

| # | Exit | Negative |
| --- | --- | --- |
| C1 | `014` open/note/close behavior and tests still pass unchanged in meaning | A note on a closed request is still not found. Another tenant is still not found |
| C2 | Checklist transitions are the four states above, enforced in the database | Any other status, including `approved`, `offer_accepted`, or `title_clear`, is rejected |
| C3 | Mutations require fresh MFA and the creator or an explicit editor grant | Reader cannot attach or waive. Stale MFA writes nothing |
| C4 | Attachment target is same-tenant, same-property, and visible to the caller | Foreign document id and other-tenant passport id → not found |
| C5 | Attaching evidence does not change claim `verification_status`, conflict resolution, or `title_effect` | Response includes no title flag that can be true |
| C6 | Audit event per transition, same transaction | Denied transition has no success audit |
| C7 | Register and `/engines` remain partial: diligence plus checklist. Offers and legal conclusions still planned | Page must not say the legal workspace is complete |
| C8 | OpenAPI check, migration static privilege tests, active API suite executed, web tests if UI changes | Zero skips on the new integration module |

## Security

- New tables: RLS forced, `tenant_id` + `property_id` composite foreign keys matching `014`.
- Checklist body and template text are untrusted. Render as text in the web app. No HTML from the client.
- Idempotent attach: one live attachment per item. Replacing an attachment is a new event, not an in-place rewrite of history.
- No payment amount column. If a later counsel-approved design needs money, that is a new phase with deterministic code, not a nullable field snuck into this slice.

## Out of this phase

| GA item | Disposition |
| --- | --- |
| Offers and counter-offers | Planned. Not this exit |
| Payments, escrow, brokerage | Planned. Out of product until a finance design exists |
| Legal-review outcomes that assert rights | Planned. Professional reviews already exist on E01 and have `title_effect = none`. Do not overload them |
| Court or sub-registrar filing | Out of product |

## Non-goals

- A conclusion that diligence “passed”.
- Using checklist completion as a condition that verifies title or merges properties.
- Reading migration `024` or `025` as the checklist schema.
