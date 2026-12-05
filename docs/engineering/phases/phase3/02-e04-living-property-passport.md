# E04 — Living Property Passport

**Phase position:** 2 of 6. After the E01 predecessor gate. Before E03 expansion.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** encrypt uploaded records, record dated events, maintain metadata, selective sharing, export a signed manifest, and a deletion workflow.  
**Phase-3 slice:** a versioned, consent-gated projection of evidence already stored for one property. Not the full GA contract.

No passport table, route, or screen exists on `afb5aef2e798155e0472222972ad10a038118d49`. The engines page says planned. Exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md). Track B is not on this commit, so this package stays a contract. `purpose = passport_export` on `property_consents` is an E01 naming hook for `POST /v1/properties/{id}/exports`. That packet is not a passport: it has no version, no selective share distinct from property grants, no signed manifest, and no deletion path. `title_verified` is the constant `false`.

Do not describe uncommitted migration `024` or `025` as this slice. They are not in this tree.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 predecessor gate A1–A7 | Hard | Passport contents are E01 rows the caller can already read |
| Live `passport_export` consent and MFA export | Hard | Reuse it. Do not invent a second consent purpose in the first slice |
| Quarantine fail-closed | Hard | Manifest may list document metadata. It must not attach ciphertext or plaintext while scan state is not a real `pass` |
| E03 expansion | Not required | A passport does not need a diligence case |
| Deletion / retention design | Blocks the GA deletion item only | First slice ships without a delete-the-record claim |

## First slice (when implementation starts)

One property, one tenant, creator-managed:

1. **Issue** a passport version that snapshots references (not copies of ciphertext) to the current evidence packet: claims, identifiers, reviews, document metadata, cited sources. Each claim stays `unverified`. Each review stays `title_effect = none`.
2. **Manifest** lists those ids, the E01 export notice, `title_verified: false`, the consent id that authorized it, and the version number. The first slice treats the blueprint’s “signed manifest” as a hash of that canonical manifest, stored with the version and computed in application code from the rows just read. That hash is not a government seal or a certificate authority.
3. **Events** append issue, reissue, and revoke. They do not edit prior versions.
4. **Selective share** grants read of one version to a subject who already has, or is simultaneously given, a property read grant in the same tenant. Share does not cross tenants and does not grant write or export consent.
5. **Revoke** of `passport_export` consent blocks further issue and export. Existing version rows remain as historical evidence until a real deletion design exists. Say that in the API notice.

Web: one property tab that shows the latest version, the manifest notice, and issue/revoke actions through the existing server-action proxy. The engines page stays “partial” only after this slice is tested. It does not say “official passport”.

## Exit criteria

All must be true in code and in an executed test run. None are met now.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | Issue requires creator role, fresh MFA, and live unrevoked `passport_export` consent | Missing consent, revoked consent, reader, stale MFA → denied. No version row written |
| E2 | Manifest `title_verified` cannot be true; claims stay unverified | A client field attempting `title_verified: true` is rejected (`extra` forbidden) |
| E3 | Version is immutable after insert; reissue creates a new version | Update/delete of a version by `oydp_app` is denied |
| E4 | Share is same-tenant and property-scoped | Other tenant and unknown property → not found. No existence leak |
| E5 | Document content is absent from the manifest and from any passport download | Direct content route still uses the scan gate |
| E6 | Audit event in the same transaction as issue, share, and revoke | Failed authz writes no audit success |
| E7 | OpenAPI, ENGINE_REGISTER, and `/engines` say partial, not complete | Copy that says official, government, or title passport fails review |
| E8 | Migration lives under `infra/db/` as the next free number after a fresh inventory, with privilege and RLS static tests | Root `migrations/` untouched. `024`/`025` not assumed |
| E9 | Active API suite and, if UI ships, web unit + typecheck + build were executed on that commit | A skipped integration module does not count |

## Security

- RLS forced on every new passport table. Policies key off `app.tenant_id` and a readable property.
- Parameterized SQL only. Manifest hash input is the stored ids and timestamps, not a client-supplied blob.
- Rate-limit issue/share with the existing mutation throttle. Do not claim that throttle is edge-wide.
- Safe errors: no consent ids from another tenant, no stack traces, no ciphertext lengths that distinguish hidden documents beyond the metadata already visible to a reader.
- Encryption of uploads stays in E01 document quarantine. This slice does not add a second crypto path.

## Explicitly deferred

| GA item | Why it is not in the first exit |
| --- | --- |
| Deletion workflow | `G-PRIVACY` has no retention or legal-hold rules. Shipping erase-on-request without that design would lie about recoverability |
| Full lifetime vault of every future engine | E05/E03 events can be cited in a later version once those packages exit |
| External signature / PKI | In-app hash is the first honest “signed manifest” |
| Scanner pass | Blocked. Metadata only |

## Non-goals

- Official passport, title deed, encumbrance certificate, or registry extract.
- Copying document bytes into the passport row.
- Letting a model decide consent or version contents.
- Auto-merge of duplicate properties into one passport.
