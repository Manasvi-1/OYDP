# E01 — Property Identity & Evidence Graph

**Phase position:** 1 of 6. Predecessor for E04.  
**Label on `afb5aef2e798155e0472222972ad10a038118d49`:** `executable implementation` and `integration-tested` (partial).  
**Phase-3 engine completion:** not met. This package does not close the blueprint graph. Current exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md).

E01 is already the active product. Phase 3 does not rebuild it. Later packages may rely only on the predecessor gate below. They must keep every non-goal intact.

## What is on this commit

Register: `docs/ENGINE_REGISTER.md`. API: `apps/api/app/main.py`, OpenAPI `0.20.0`. Migrations: `infra/db/001`–`023`. Web: authenticated property workspace, including evidence graph, conflict dispositions, and `/dedup`.

| Surface | Evidence | Constraint that later engines inherit |
| --- | --- | --- |
| Private create/read/share, corrections, writers | `001`, `006`, `008`, `009`, property routes | Server-side grants. Cross-tenant is not found. |
| Unverified claims, optional source citation | `007`, `015` | `verification_status` stays `unverified`. |
| Quarantined documents and attribution | `010`, `016`, `017` | Scanner is `None`. Download stays closed until a real `pass`. |
| Identifiers, sources, reviews | `012`, `018`, `019` | `rights_status` unknown. Review `title_effect` is `none`. |
| Read-only evidence graph and conflicts | graph and conflict routes | `title_verified` is false. Conflicts stay unresolved. |
| Human dispositions | `022` | Outcomes only `noted` / `kept_unresolved`. |
| Dedup candidates | `023`, `/v1/dedup-candidates*` | Human review only. `properties_merged` false. No auto-merge. |
| Consent and export | `property_consents.purpose = passport_export`, `POST .../consents`, `POST .../exports` | Creator MFA. Live unrevoked consent. Packet `title_verified: false`. Document ciphertext is not in the packet. |
| Audit | `013` plus per-event helpers | Same-transaction outbox/ledger. Not external WORM. |
| Membership session posture | `021` | Application not-before. Not live IdP revocation. |
| Bounded diligence | `014` | This is E03, not an E01 workflow. |

`docs/implementation/TRACEABILITY.md` is stale on E03. It is not the E01 inventory.

## Predecessor gate (required before E04 implementation)

This gate is **met** on the baseline commit for the partial slice. Meeting it does not make E01 complete.

| # | Criterion | Status |
| --- | --- | --- |
| A1 | A caller can create and read a property only inside their tenant, with tested cross-tenant denial | Met (CI history and integration suite on main) |
| A2 | Claims remain unverified user assertions | Met |
| A3 | Export of an evidence packet requires live `passport_export` consent and MFA, and returns `title_verified: false` | Met |
| A4 | Document bytes are not exported; scan gate fails closed | Met |
| A5 | Reviews, dispositions, and dedup reviews cannot set a title effect or merge properties | Met |
| A6 | Audit rows for those mutations are append-only in the application path | Met |
| A7 | `infra/db/024` and `025` are not required for this gate | Met by absence. Do not invent them to “finish” E01. |

## Engine-completion gate (not a Phase 3 exit)

| # | Criterion | Status |
| --- | --- | --- |
| B1 | Evidence graph covers the blueprint journeys beyond the current citation edges (`T-E01-GRAPH`) | Not met |
| B2 | Production PostGIS acceptance (`T-NEXT-009`) | Not met. The active suite has a CI-proving PostGIS 16 run recorded in `docs/engineering/BUILD_LEDGER.md`. That is not production acceptance and not a spatial product |
| B3 | Production malware scanner (`T-SEC-003`) | Blocked |
| B4 | Live IdP enrollment and provider token revocation (`T-SEC-006`) | Blocked |
| B5 | Deletion, retention, legal hold, restore | Not met (`G-PRIVACY`) |
| B6 | External immutable audit sink | Not met |
| B7 | Independent review | Not met |

E04–E02 must design around B1–B7. They must not document those gaps as closed.

## Phase-3 work allowed on E01

Only additive reads or citations that a later package needs, and only inside that package’s implementation commit:

- Stable identifiers for evidence already stored (claim, document metadata, identifier, review, source, export).
- No new status that verifies a claim, clears a conflict, or merges two properties.
- No change to `title_verified` or `title_effect` constants.

If a later slice needs nothing new from E01, do not touch it.

## Tests already expected to keep passing

```text
PYTHONPATH=apps/api:. python -m pytest apps/api/tests tests/integration
python scripts/export_active_openapi.py --check
python scripts/secret_scan_light.py
```

Any future E01 edit re-runs that set plus the negative auth tests for the route it touches. Historical ledger counts are not a substitute.

## Non-goals

- Title verification or a government identifier lookup.
- Automatic property merge.
- Treating the evidence packet as a living passport (that is E04, and it is planned).
- Rewriting `oydp/` or replaying root `migrations/`.
