# Phase 3 exit criteria

**Baseline:** `afb5aef2e798155e0472222972ad10a038118d49` (`origin/main`).  
**API:** `0.20.0`. **Migrations on this commit:** `infra/db/001` through `023_property_dedup_candidates.sql`.  
**Phase exit:** not met. This file is the status board. It is not an implementation.  
**Track B:** not on this commit. Passport, ownership-action, invitation, and any schema past `023` stay off this branch. `024` and `025` are not in `infra/db/` here. Do not cite them as landed.

Labels below use only `planned`, `executable implementation`, and `integration-tested`. Nothing in Phase 3 is `production-hardened` or `independently reviewed`.

This commit did not re-run the active suite. Rows marked met cite behavior that is in git on the baseline, plus evidence already recorded in `docs/engineering/BUILD_LEDGER.md` and `docs/ENGINE_REGISTER.md`. A future implementation commit must execute the commands in [How an exit is met](#how-an-exit-is-met) and replace “historical” with that run’s counts.

## How an exit is met

A new Phase 3 slice is met only when all four evidence kinds exist on the same commit, and the shared rules in [README.md](README.md) hold.

| # | Evidence | Met when |
| --- | --- | --- |
| Q1 | OpenAPI | `python scripts/export_active_openapi.py --check` passes. The new operations are in `apps/api/openapi.json`. |
| Q2 | Tenant negatives | `PYTHONPATH=apps/api:. python -m pytest apps/api/tests tests/integration` was executed. The new module has zero skips. Cross-tenant reads and writes use the property API’s not-found shape. Stale, missing, and zero-age MFA fail closed on high-risk mutations. |
| Q3 | Browser journey | A Playwright spec under `apps/web/e2e/` exercises the slice’s main path and one denial (signed-out or wrong tenant). `npm test`, `npm run typecheck`, and `npm run build` were executed when UI changed. |
| Q4 | Scope boundary | The package file in this directory matches the code: what the slice does, what it refuses, and the maturity label on `docs/ENGINE_REGISTER.md` and `apps/web/app/engines/page.tsx`. |

A markdown table with status “not met” does not satisfy Q1–Q4.

## Phase board

| Order | Engine | Label on baseline | Phase exit | Blocker if still open |
| --- | --- | --- | --- | --- |
| 1 | E01 Property Identity | executable implementation / integration-tested (partial) | Predecessor gate met. Completion not met. | Graph depth, scanner, live IdP, privacy, external audit sink, independent review, production PostGIS acceptance |
| 2 | E04 Living Property Passport | planned | Not met | Track B not on main. No passport table. `G-PRIVACY` blocks deletion. Scanner absent |
| 3 | E03 Transaction & Legal Workspace | executable implementation for bounded diligence only | Expansion not met. Diligence predecessor met | Checklist not built. Offers and legal conclusions wait on counsel |
| 4 | E05 Ownership Action Engine | planned | Not met | Track B not on main. No task table. No outbound notifier |
| 5 | E06 Real Estate Academy | planned | Not met | No reviewed lesson bundle. Five-track contract not started |
| 6 | E02 AI Property Advisor | planned | Not met. Last | No approved corpus. Must not start before E06’s phase exit |

E07–E13 are outside this phase. The static `/showcase` page does not move any row.

## Evidence already on the baseline

These are predecessor facts for later packages. They are not a Phase 3 completion claim.

| Surface | Where | Exit use |
| --- | --- | --- |
| Property create/read/share, corrections, writers | `infra/db/001`, `006`, `008`, `009`; property routes | E01 A1, A6 |
| Unverified claims and source citation | `007`, `015` | E01 A2. `verification_status` stays `unverified` |
| Quarantine and attribution | `010`, `016`, `017` | E01 A4. Scanner adapter is absent. Content download stays closed |
| Identifiers, sources, reviews | `012`, `018`, `019` | Reviews keep `title_effect = none` |
| Evidence graph, conflicts, dispositions | graph routes, `022` | `title_verified` false. Dispositions are `noted` or `kept_unresolved` |
| Dedup candidates | `023` | Human review. `properties_merged` false |
| Consent and evidence export | `passport_export`, `POST .../exports` | E01 A3. The packet is not an E04 passport |
| Audit outbox | `013` | Same-transaction ledger. Not an external WORM store |
| Membership not-before | `021` | Application session posture. Not live IdP revocation |
| Diligence requests | `014` | E03 predecessor only. Status is `open` or `closed` |
| Paged property list | `GET /v1/properties` | Cursor page of properties the caller created or can read. Not full-text search |
| Jurisdiction string | `properties.jurisdiction`, correction history | Caller-supplied text, length 1–100. Not a verified district and not the four-value coverage enum |
| Playwright | `apps/web/e2e/journey.spec.mjs`, `security.spec.mjs`, `workspace.spec.mjs` (PR #49) | Browser evidence for sign-in, create/claim/quarantine/diligence/audit/engines, dedup tenant and MFA denial, CSP nonce, grant/revoke. Not a journey for E04, E05, E06, or E02 |
| PostGIS CI | `BUILD_LEDGER.md` run 47291868961 on `3c6ec76` | `T-NEXT-009` = CI-proving (294 cases, 0 skipped, 0 failed). Not production acceptance. Not E07 |

`docs/implementation/TRACEABILITY.md` still lags E03. `014_diligence_requests.sql` and `docs/implementation/DILIGENCE_REQUESTS.md` win.

## E01 — predecessor met, completion open

Road-plan items for E01, scored on the baseline. Package detail: [01-e01-property-identity.md](01-e01-property-identity.md).

| ID | Criterion | Status | Evidence or gap |
| --- | --- | --- | --- |
| X01-A | Tenant isolation for create and read, with a cross-tenant denial | Met (historical) | Integration suite on main. Playwright `workspace.spec.mjs` covers grant/revoke plus tenant and MFA denial. This commit did not re-execute it |
| X01-B | Claims stay unverified assertions | Met (in code) | No route sets `verification_status` to a verified value |
| X01-C | Provenance the caller can cite | Met for the partial slice | Sources, claim-source citation, document and identifier attribution, review citations |
| X01-D | Correction history | Met for label and jurisdiction text | `GET /v1/properties/{id}/corrections` returns prior label and jurisdiction. It does not prove the jurisdiction |
| X01-E | Withdrawn-source conflicts and human dispositions | Met for the partial slice | Conflicts can cite a withdrawn source. Dispositions do not clear conflict status |
| X01-F | Dedup without merge | Met for candidates | `023`. Review cannot merge properties |
| X01-G | Export consent, MFA, `title_verified: false`, no document bytes | Met (in code) | `POST .../exports` |
| X01-H | Jurisdiction is an attested string, not a coverage enum and not a geocode | Met as a limit | Free string on create and correct. A four-value enum is an E05 catalog concern, not a silent E01 migration |
| X01-I | Search beyond the granted property page | Not met | `GET /v1/properties` is a cursor page. There is no query language, no full-text index, and no cross-property evidence search |
| X01-J | Q1–Q4 for any new E01 route | Not applicable yet | No new E01 route is in this commit |
| X01-K | Engine completion (graph journeys past current citation edges, scanner, live IdP, privacy, external audit sink, independent review, production PostGIS) | Not met | See package gate B1–B7. CI-proving PostGIS does not close B2 |

E04 may start only against X01-A through X01-H. X01-I and X01-K are not predecessors for the text passport slice.

## E04 — not met

Package: [02-e04-living-property-passport.md](02-e04-living-property-passport.md). Depends on E01 X01-A–H. Track B is not on main, so no table was added.

| ID | Criterion | Status |
| --- | --- | --- |
| X04-A | Issue a version that references evidence ids, under creator role, fresh MFA, and live `passport_export` consent | Not met. No version table |
| X04-B | Selective share of one version inside the same tenant, without a new write grant | Not met |
| X04-C | Signed manifest is an application hash of the canonical manifest. `title_verified` cannot be true. Hash is not a government seal | Not met |
| X04-D | Document ciphertext stays out of the manifest while scan state is not a real `pass` | Not met as a passport rule. E01 content download already fails closed |
| X04-E | Revoke consent blocks further issue. Prior versions remain until a deletion design exists | Not met |
| X04-F | Deletion workflow and a truthful deletion status | Not met. `G-PRIVACY` has no retention, legal hold, or restore drill. The first slice must not claim erase-on-request |
| X04-G | Q1–Q4, including a browser issue/revoke path and a cross-tenant not-found | Not met |
| X04-H | `/engines` says partial only after X04-A–E and X04-G pass, and the copy refuses “official passport” | Not met. Page says planned |

## E03 — diligence predecessor met, expansion not met

Package: [03-e03-transaction-legal-workspace.md](03-e03-transaction-legal-workspace.md).

| ID | Criterion | Status |
| --- | --- | --- |
| X03-A | Open, note, and close a diligence request. Note on a closed request is not found. Other tenant is not found | Met for the bounded API (historical). Playwright journey includes diligence. Closing is a workspace flag, not a legal result |
| X03-B | Case entity distinct from a diligence request | Not met |
| X03-C | Checklist state machine `needed` → `attached` → `waived_by_creator`, plus `withdrawn`. Any other status, including `approved`, `offer_accepted`, and `title_clear`, is rejected in the database | Not met |
| X03-D | Invalid transition tests executed | Not met. There is no machine to reject yet |
| X03-E | Attachment cites a same-property document id or, after E04 exits, a passport version id, and does not change claim verification or `title_effect` | Not met |
| X03-F | Offers, offer states, payments, escrow | Out of this phase. Counsel has not written the rules (`B-COUNSEL`) |
| X03-G | Professional outcome that asserts rights | Out of this phase. E01 reviews already exist and keep `title_effect = none`. Do not overload them |
| X03-H | Q1–Q4 for the checklist | Not met |
| X03-I | `/engines` stays partial: diligence, not a finished legal workspace | Met as copy on the baseline. Must be re-checked when a checklist ships |

## E05 — not met

Package: [04-e05-ownership-action-engine.md](04-e05-ownership-action-engine.md). After the E03 expansion exit. A task does not change ownership.

| ID | Criterion | Status |
| --- | --- | --- |
| X05-A | Inbox of `proposed` → `accepted` → `completed`, or `dismissed` from `proposed` or `accepted` | Not met |
| X05-B | Suggested tasks use a code catalog. Coverage label is only `bengaluru_urban`, `bengaluru_rural`, `karnataka_other`, or `hyderabad`. The label is an attestation, not proof of location and not a statement that a filing is legally required | Not met |
| X05-C | Jurisdiction strings outside that enum are rejected. No geocoding call | Not met |
| X05-D | Complete may cite a same-property document. Citation does not scan, verify, merge, or transfer title | Not met |
| X05-E | Reminders | Not met. No background sender. A later job must re-check membership and state before any send |
| X05-F | Opt-out / opt-in | Not met. Design default is in-app opt-in off. No SMS, email, or WhatsApp status |
| X05-G | Rejected states include `filed`, `registered`, `title_transferred`, and `legally_required` | Not met |
| X05-H | Q1–Q4 | Not met |
| X05-I | Completing a task does not write grants or `created_by` | Not met as a test. There is no task writer to lock yet |

## E06 — not met

Package: [05-e06-real-estate-academy.md](05-e06-real-estate-academy.md). After E05. Before E02.

| ID | Criterion | Status |
| --- | --- | --- |
| X06-A | One reviewed track (`lifecycle-intro`) with lessons whose `reviewed_at` is the commit that added them | Not met |
| X06-B | Server-scored quiz. Client `passed: true` is rejected | Not met |
| X06-C | Progress is per subject inside the tenant. The learner route does not return another subject’s progress | Not met |
| X06-D | Five introductory tracks | Not met. The GA count stays a commitment. The first exit is one track |
| X06-E | Synthetic deal exercise reads no customer `properties` row and creates none | Not met |
| X06-F | Completion record constant: “OYDP Academy completion record. Not a government, university, or professional licence.” Client cannot set the title text | Not met |
| X06-G | Q1–Q4, including an IDOR test on progress | Not met |
| X06-H | “Accredited”, “bar”, or “government certificate” copy | Absent today, and forbidden when content lands |

## E02 — not met, last

Package: [06-e02-ai-property-advisor.md](06-e02-ai-property-advisor.md). Do not start implementation before the E06 phase exit and an approved corpus. The decision page is a UI prototype over E01 payloads. It is not this engine.

| ID | Criterion | Status |
| --- | --- | --- |
| X02-A | Approved corpus: reviewer, jurisdiction tag, `reviewed_at`. No scrape of portals, listings, or registries | Not met. `B-CORPUS` |
| X02-B | Non-abstain answers carry citation ids from the caller’s RLS context | Not met |
| X02-C | Abstain enum: `unknown`, `outside_corpus`, `citation_rejected`, `provider_unavailable`, `jurisdiction_unspecified` | Not met |
| X02-D | Evaluation set in the package appendix executed, including the title question and the other-tenant case | Not met. A mocked happy path is not sufficient |
| X02-E | Handler does not insert claims, reviews, grants, tasks, checklist rows, or consents | Not met as a test. No handler exists |
| X02-F | `title_verified: false` and `title_effect: "none"` are constants | Not met for an advisor payload. E01 exports already use those constants |
| X02-G | Provider secrets only from the environment. Unset provider abstains and does not call the network | Not met |
| X02-H | Q1–Q4. Register stays planned until X02-A–G pass, then partial | Not met |
| X02-I | One hundred vetted cases | Roadmap phase-08 exit. Out of this slice even after the first advisor path exists |

## What this commit refused to build

| Candidate slice | Why it stayed out |
| --- | --- |
| E04 version + manifest | Track B is not on main. A new passport migration here would collide with uncommitted collaboration work and would have to pick a number after `023` without that inventory being stable across branches |
| E05 task inbox | Same collision. The package also waits on the E03 expansion exit |
| E03 checklist | Phase order waits on E04 for the passport-version attachment. Offers stay out without counsel. Bounded diligence already has routes; this commit does not rebuild them |
| E06 one track | Phase order waits on E05, and no reviewed lesson text was approved in this change |
| E02 question route | Last. Corpus absent. A prompt demo would not meet X02-A–D |
| E01 full-text search | Not required for the E04 predecessor gate. A search index is a product change with its own tenant tests, not a docs-only side effect |
| Migrations `024` / `025` | Not on `origin/main`. Not assumed. Not created |

## Exit statement

Phase 3 is **not complete** on `afb5aef`. E01’s partial predecessor gate and E03’s bounded diligence are the only rows with code. E04, E05, E06, and E02 are `planned`. No title is verified. No engine is independently reviewed. The next implementation commit re-inventories `infra/db/`, names the migration it actually adds, and fills Q1–Q4 for that slice only.
