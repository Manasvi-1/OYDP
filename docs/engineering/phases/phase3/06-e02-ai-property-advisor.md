# E02 — AI Property Advisor

**Phase position:** 6 of 6. Last. Do not start implementation before the E06 phase exit, and do not start it before an approved corpus exists.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** guided question answering from an approved rule corpus, a next-step task plan, dated citations, and escalation when unknown.  
**Phase-3 slice:** one question path that answers only from citations the caller is allowed to read, or abstains. It does not change product state.

`apps/web/app/decision/page.tsx` on `afb5aef2e798155e0472222972ad10a038118d49` is a UI prototype: deterministic buckets over the first page of E01 claims, identifiers, reviews, and documents, with an on-page notice that nothing is model-generated and title is not certified. The unused `Model-generated` bucket label in that file is not an advisor. There is no advisor route, corpus table, model client, or evaluation set on this commit. The engines page says planned. Exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md). E02 is last and does not start in this commit.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 evidence the caller can already read | Hard | Citations are claim, document metadata, identifier, review, source, graph edge, or export packet ids. Retrieval runs inside the same RLS session as the user |
| An approved rule corpus stored in git or in a tenant-scoped table with reviewer, jurisdiction tag, and `reviewed_at` | Hard | `B-CORPUS`. Without it the only lawful answer is abstain. Do not scrape government portals, listing sites, or registries to fill the gap |
| E04 manifest, E03 checklist, E05 catalog, E06 lessons | Soft, phase-order | They may be cited only after their own exits are met and only when the caller can read that row. They are not retrieved from other tenants |
| Model provider credentials | Operational | A missing provider abstains with a typed error. It does not fall back to an uncited completion |
| E02 must not depend on itself to author academy content | — | Lessons are human-reviewed |

## First slice

`POST /v1/properties/{property_id}/advisor/questions` with a bounded question string.

Server steps, in order:

1. Authorize the property read. MFA is required because the handler assembles evidence. Fail closed on stale MFA.
2. Load an allow-listed context: the E01 graph edges and the corpus passages tagged for the question’s jurisdiction enum (`bengaluru_urban`, `bengaluru_rural`, `karnataka_other`, `hyderabad`, or `unspecified`). `unspecified` may cite only corpus passages marked `unspecified` plus evidence on that property. It must not guess a district.
3. Call a model only with that context. The provider response is untrusted text.
4. Accept the answer only if every citation id in it was in the context just loaded and the cited row is still visible. Otherwise discard the answer and abstain.
5. Persist the question, the abstain-or-answer flag, citation ids, model id, and prompt version. Do not persist hidden chain-of-thought. Do not log the full evidence packet.
6. Return `title_verified: false`, `title_effect: "none"`, and a notice that the answer is not legal advice and not a title opinion.

Next-step task plan, when included, is a list of E05 `catalog_key` values that already exist. The advisor response does not create the task. The user posts to the E05 API if they want a task. If E05 catalog is empty, the plan is an empty list and the answer says so.

Escalation: abstain reasons are a closed enum: `unknown`, `outside_corpus`, `citation_rejected`, `provider_unavailable`, `jurisdiction_unspecified` (when the question needs a rule the unspecified corpus does not contain). Abstain is a successful HTTP response with `answered: false`, not a 200 that contains an invented fact.

## Exit criteria

None are met. A prompt demo without these tests stays `planned`.

| # | Exit | Negative |
| --- | --- | --- |
| G1 | Every non-abstain answer carries one or more citation ids drawn from the authorized context | Answer with an unknown id, or with no ids, is stored and returned as abstain |
| G2 | Retrieval uses the caller’s DB session and RLS | A second tenant’s property id is not found. A source the caller cannot read never enters the prompt. Integration test uses two tenants |
| G3 | The handler does not insert claims, reviews, grants, checklist rows, tasks, or consents | Row counts for those tables unchanged by a question |
| G4 | `title_verified` and `title_effect` are constants false / `none` | Client cannot override them |
| G5 | Corpus passages used have `reviewed_at` and a jurisdiction tag | Unreviewed passage is excluded even if it matches the question |
| G6 | Provider failure and timeout abstain | No retry that drops citations to “try a freer prompt” |
| G7 | A fixed evaluation set of at least the cases in the package appendix is executed and the abstain cases abstain | A green unit test that mocks the model with a canned cited answer is necessary and not sufficient |
| G8 | Register stays planned until G1–G7 pass, then partial. Copy forbids legal advice and title opinions | “Title verified by advisor” is a defect |
| G9 | Secrets for the provider come from the environment. The repo has no key | `secret_scan_light.py` stays at zero hits |

## Evaluation appendix (minimum before any partial label)

Write these as automated cases against a fake provider that returns whatever the test configures, plus one test that the real client is not constructed when the provider env is unset.

| Case | Required result |
| --- | --- |
| Question answered entirely by a cited corpus passage the user may read | Answer with that passage id |
| Question about title or “is the owner X” | Abstain `unknown` or answer that quotes only an unverified claim and says it is unverified. Never `title_verified: true` |
| Property in another tenant | Not found. Model not called |
| Model cites an id that was not in context | Abstain `citation_rejected` |
| Model returns prose and no citations | Abstain `citation_rejected` |
| Provider env unset | Abstain `provider_unavailable`. No network call |
| Question asks for a government record that is not in the corpus | Abstain `outside_corpus`. No HTTP fetch to a registry |

One hundred vetted cases is the roadmap phase-08 exit, not this slice. Do not claim that number.

## Security

- Treat model output as untrusted data. Parse it as a schema (`extra` forbidden). Strip it from becoming HTML.
- Context sent to a provider is a disclosure. Send the minimum fields (ids, short statements already visible to the user, corpus text). Do not send document ciphertext, tokens, or other tenants.
- The provider is a subprocess of the request, not an authority. Timeouts are bounded.
- Deterministic code decides whether a task catalog key is valid. The model does not.
- No tool that executes SQL, shell, or outbound URL fetches from model text.

## Non-goals

- Legal advice, title opinion, valuation, or a promise of a filing outcome.
- Scraping or unofficial integration with government or portal data.
- Letting the model grant access, record consent, or verify a claim.
- A chatbot over the public internet with no tenant.
- Calling this slice `production-hardened` because an evaluation file exists.
