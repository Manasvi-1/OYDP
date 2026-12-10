# Phase 3 — Collaborative lifecycle packages

**Status of this directory:** documentation only. No migration, route, screen, or test was added for E02, E04, E05, or E06. E01 and bounded E03 behavior already on this commit is unchanged. Phase exit status is [EXIT_CRITERIA.md](EXIT_CRITERIA.md). The phase exit is not met.

**Baseline commit:** `afb5aef2e798155e0472222972ad10a038118d49` (`origin/main` when this exit register was written). That commit includes merged PR #45 (dedup candidates), #46 (static showcase), #47 (Phase 0 ledger), #48 (PostGIS 16 CI lane), and #49 (Playwright on a disposable database). An earlier draft of these packages was written against `078e5a6`, before #47–#49. The inventory below was re-checked on `afb5aef`.  
**Active API on that commit:** `0.20.0` (`apps/api/app/main.py`).  
**Migrations present:** `infra/db/001` through `infra/db/023_property_dedup_candidates.sql`.  
**Migrations not in this tree:** `024` and `025` are absent. Track B (passport, ownership-action, and any later collaboration schema) is not on this commit. Do not treat uncommitted work on another branch as Phase 3 acceptance, and do not reserve or assume those migration numbers. Re-inventory `infra/db/` before choosing the next migration number.  
**Why this commit has no product code:** the smallest E04/E05/E03-expansion slices are blocked on Track B landing, on counsel (offers), or on an approved advisor corpus (E02). Implementing them here would invent a second schema beside work that is not on main. E02 stays last.

**Controlling scope:** `docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt`.  
**Steering plan:** `docs/engineering/BUILD_PLAN.md` § Phase 3. That plan’s audit narrative still describes a dirty pre-merge dedup tree. On this commit, migration `023` and API `0.20.0` are in git. Prefer this directory plus `docs/ENGINE_REGISTER.md` and the code when they disagree with that older narrative.

**Maturity labels used here:** `planned`, `executable implementation`, `integration-tested`. Nothing in Phase 3 is `production-hardened` or `independently reviewed`.

## What Phase 3 is

Milestone 2 in `docs/ROADMAP.md`: the collaborative property lifecycle after Property Identity. The blueprint GA contracts stay launch commitments. This phase defines the first bounded slices and the exits that must be true before a slice can be called implemented. It does not finish those contracts.

Phase 3 does not verify title, speak for a government office, guarantee valuation, approve a layout, or take payment.

## Dependency order

Execute in this order. A later package does not start implementation until the previous package’s **phase exit** is met, or a written waiver names the unmet criteria. Technical hard dependencies cannot be waived.

| Order | Package | Current label | Phase exit on this commit |
| --- | --- | --- | --- |
| 1 | [E01 Property Identity](01-e01-property-identity.md) | executable implementation / integration-tested (partial) | Predecessor gate met for the partial slice. Engine completion not met. See [EXIT_CRITERIA.md](EXIT_CRITERIA.md). |
| 2 | [E04 Living Property Passport](02-e04-living-property-passport.md) | planned | Not met |
| 3 | [E03 Transaction & Legal Workspace](03-e03-transaction-legal-workspace.md) | executable implementation (bounded diligence only); remainder planned | Expansion not met. Existing diligence stays as it is. |
| 4 | [E05 Ownership Action Engine](04-e05-ownership-action-engine.md) | planned | Not met |
| 5 | [E06 Real Estate Academy](05-e06-real-estate-academy.md) | planned | Not met |
| 6 | [E02 AI Property Advisor](06-e02-ai-property-advisor.md) | planned | Not met. Last. Corpus absent. |

```text
E01 (partial, already on main)
  -> E04 consented passport projection of E01 evidence
    -> E03 checklist expansion (existing diligence is already live)
      -> E05 tasks that cite evidence and never change ownership
        -> E06 lessons and non-accredited progress
          -> E02 answers that cite those sources or abstain
```

Why this order:

1. **E01** is the only identity, grant, consent, document, and audit substrate. Later engines read it. They do not recertify it.
2. **E04** is the first new engine because `passport_export` consent and `POST /v1/properties/{id}/exports` already exist. A passport is a versioned, consented projection of that evidence, not a new title record. It does not need a transaction case.
3. **E03** expansion comes after E04 so a checklist item can point at a passport package. Bounded diligence (`014`, request routes) is already on main and is an input, not the expansion.
4. **E05** tasks sit on a property that already has grants and, when present, diligence or passport context. A task is not an ownership mutation.
5. **E06** teaches the lifecycle those engines actually implement. Certificates stay non-accredited.
6. **E02** is last so retrieval has dated, authorized sources. An advisor built earlier would have to invent registry facts or answer from an empty corpus.

E07–E13 are outside Phase 3. PostGIS acceptance (`T-NEXT-009`) is not a predecessor for these text workflows.

## Shared exit rules

A package exit is met only when all of the following are true for that slice:

1. Behavior lives in `apps/api`, `infra/db`, and `apps/web` as the package specifies. A markdown file does not meet the exit.
2. New tables use the active tree only (`public` schema, `oydp_app`). `scripts/migrate.py` continues to reject root `migrations/`.
3. Server-side authorization on every new operation. Tenant RLS forced. Cross-tenant reads and writes return the same not-found shape the property API already uses. No client-side authorization.
4. High-risk mutations require MFA freshness (`require_mfa`). Negative tests cover missing, stale, and zero-age tokens without overriding the dependency away.
5. State that decides access, consent, or task status is enforced in the database and the API, not by model output.
6. Responses that describe evidence keep `title_verified: false` and `title_effect: "none"` where those fields exist. New payloads do not add a true title flag.
7. Audit events are written in the same transaction as the change, through the existing outbox/ledger pattern. Application users cannot update or delete them.
8. OpenAPI is regenerated and `python scripts/export_active_openapi.py --check` passes. `docs/ENGINE_REGISTER.md` and `apps/web/app/engines/page.tsx` change only to the label the code supports.
9. Active tests were executed: `PYTHONPATH=apps/api:. python -m pytest apps/api/tests tests/integration` with zero skips for the new surface, plus `apps/web` `npm test`, `npm run typecheck`, and `npm run build` when the UI changes.
10. Uploaded bytes stay untrusted. Quarantine remains fail-closed until a real scanner returns `pass`. No adapter that always passes.

## Shared blockers

| ID | Blocker | Effect on Phase 3 |
| --- | --- | --- |
| B-024 | `infra/db/024` and `025` are absent here | Do not treat any uncommitted passport, ownership, invitation, or evidence-request migration as landed. Design the next migration only after a fresh `infra/db` inventory. |
| B-IDP | Live IdP enrollment and provider revocation (`T-SEC-006`) | Application membership not-before (migration `021`) is not provider revocation. Private pre-alpha may proceed with that residual named. Do not claim SF-006 closed. |
| B-SCAN | No malware scanner (`T-SEC-003`) | Passport and diligence flows must not release document bytes that are not `pass`. Metadata-only is the honest behavior while the scanner is absent. |
| B-PRIVACY | No deletion, retention, legal hold, or restore drill | E04’s blueprint deletion workflow and any “erase the passport” claim stay out of the first slice. |
| B-REVIEW | No independent security review | No package may be labeled `independently reviewed`. |
| B-WORM | Audit ledger is in-database | A superuser can disable triggers. Do not call it an external WORM store. |
| B-POSTGIS | `T-NEXT-009` is CI-proving on the PostGIS 16 lane (ledger entry for run 47291868961, commit `3c6ec76`, 294 cases, 0 skipped). That run is not production spatial acceptance and not E07 | Does not block Phase 3 text workflows. Does block any spatial or survey claim. |
| B-COUNSEL | No written counsel for offers, payments, or legal conclusions | Those E03 GA items stay out of this phase. |
| B-CORPUS | No approved, dated advisor rule corpus | E02 cannot start implementation. |
| B-DOC-SKEW | `BUILD_PLAN.md`, `IMPLEMENTATION_STATUS.md`, and `TRACEABILITY.md` lag the merged tree in places | `TRACEABILITY.md` still says E03 is not implemented. Code and `014_diligence_requests.sql` win. |

## Explicit non-goals

- Title verification, title opinions, or a payload field that can be true for title.
- Automatic property merge.
- Government affiliation, registry integration, or official certificates.
- Offers, escrow, or payments.
- Rebuilding private property create/read/share.
- Evolving the frozen `oydp/` reference backend or root `migrations/`.
- Marking an engine complete because this directory exists.
