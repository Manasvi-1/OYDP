# E05 — Ownership Action Engine

**Phase position:** 4 of 6. After the E03 expansion exit.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** jurisdiction-bound suggested and manual tasks, owners, due dates, completion evidence, and opted-in notification messages.  
**Phase-3 slice:** an inbox of unverified tasks on a property. Completing a task records evidence. It does not change who owns the property.

No action table, route, or screen exists on `afb5aef2e798155e0472222972ad10a038118d49`. The engines page says no ownership-action workflow is implemented. Migrations `024` and `025` are not in `infra/db/` on this commit and are not this design. Exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md). Track B is not on main, so this package stays a contract.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 property, grants, audit, MFA, RLS | Hard | Every task is tenant- and property-scoped. Assignee must be a member |
| E01 documents as completion evidence | Hard | A completion pointer cites a same-property document metadata id or an explicit “no document” reason. Citation does not scan or verify the file |
| E03 checklist | Phase-order predecessor | A task may optionally cite a checklist item id once C2–C6 exist. The inbox must also work with no checklist link |
| E04 passport | Not required | Do not block tasks on a passport version |
| Notification provider | Blocks outbound send only | Opt-in stores a preference and an in-app message row. It does not call SMS, email, or WhatsApp until a provider and a template review exist |

## First slice

Tasks are requests for a human to do something. Suggested tasks come from a fixed catalog keyed by a coverage label the user selects. Manual tasks are free text from a creator or editor.

Coverage labels, and only these, match the product geography: `bengaluru_urban`, `bengaluru_rural`, `karnataka_other`, `hyderabad`. The label is a classification the user attests. It is not proof the property sits in that district, and it is not a statement that a filing is legally required.

Fields:

- `origin`: `suggested` or `manual`
- `catalog_key`: required for suggested, null for manual. Catalog keys are code constants, not model output
- `title`, `detail`: untrusted text, length-capped
- `assignee_subject`: a same-tenant member, or null until assigned
- `due_on`: a date, or null
- `state`: `proposed` → `accepted` → `completed`, or `dismissed` from `proposed` or `accepted`
- `completion_document_id`: optional, same property, set only on `completed`
- `title_effect`: constant `none` if the field is exposed at all

Dismiss and complete append events. They do not delete the task. No state writes `properties.created_by` or any grant.

Opt-in: a subject sets `notify_in_app = true` for themself. When a task is assigned to them, insert an in-app message row. If the flag is false, insert nothing. Do not invent a sent-email status.

## Exit criteria

None are met.

| # | Exit | Negative |
| --- | --- | --- |
| D1 | Create and assign require fresh MFA and a writer role on that property | Reader and cross-tenant caller get not found or forbidden, matching existing property errors, and no row |
| D2 | State machine is only the states above | `filed`, `registered`, `title_transferred`, `legally_required` are rejected |
| D3 | Complete with a document id requires that document on the same property and does not change scan state or claim verification | Foreign document → not found. Claim row unchanged |
| D4 | Suggested catalog cannot be extended by the client | Unknown `catalog_key` → 422 |
| D5 | Coverage label is one of the four enums | Any other jurisdiction string → 422. No geocoding call |
| D6 | Opt-in is per subject, default off | Another subject cannot turn notifications on for someone else. No outbound provider call in this slice |
| D7 | Audit on create, assign, accept, dismiss, complete | Denied calls do not write a success event |
| D8 | Register and `/engines` move to partial only after D1–D7 are tested. Copy says tasks are not a legal-obligation determination | “Filing completed with the sub-registrar” is a doc defect |
| D9 | Migration number chosen after inventory; RLS static test; active suite executed | `024`/`025` not assumed |

## Security

- Assignee changes are authorization changes for who is asked to act, not for who can read the property. Accepting a task does not grant write.
- Due dates are data. A reminder job, if added later, must re-check the assignee is still a member and the task is still `accepted`. This slice has no background sender.
- Catalog text is maintained in code review, not in a prompt.
- Deterministic code owns state transitions. An advisor (E02) may later suggest a catalog key; the API that creates the task is the catalog allow-list, not the model.

## Non-goals

- Changing ownership, grants, or `created_by` when a task completes.
- Submitting forms to a government portal.
- Stating that a task is legally mandatory.
- Payments, stamp duty calculation, or penalties.
- Merging properties or clearing evidence conflicts.
