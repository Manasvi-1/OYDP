# Phase 4 — Spatial and financial decision support

**Status of this directory:** engine packages and one pure-function module. No GIS, valuation, concept, feasibility, or twin route, screen, or migration was added. E07, E08, E09, E10, and E12 stay `planned`.

**Refreshed against:** `origin/main` `afb5aef2e798155e0472222972ad10a038118d49` (merge of PR #49; includes merged PR #48).  
**First package commit:** `1a5abc191339c875ee6a4dfc52b8d4746619aa66`, written against `078e5a605955cb2c2a3ac7675819d63bc96db6a6`.  
**Active API:** `0.20.0` (`apps/api/openapi.json`).  
**Migrations present:** `infra/db/001` through `infra/db/023_property_dedup_candidates.sql`. Active `001` enables `pgcrypto` only. No `infra/db` file enables PostGIS or declares a `geometry` or `geography` column.  
**Migrations not in this tree:** `024` and later. Uncommitted work on any other branch or worktree is not Phase 4 acceptance.

**Controlling scope:** `docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt`.  
**Steering plan:** `docs/engineering/BUILD_PLAN.md` § Phase 4.  
**Gate table:** [GATE_REGISTER.md](GATE_REGISTER.md).

**Maturity labels used here:** `planned`, `executable implementation`. The arithmetic module is `executable implementation` of caller-supplied formulas only. It is not `integration-tested` as a product workflow. Nothing in Phase 4 is `production-hardened` or `independently reviewed`.

## What Phase 4 is

Milestone 3 in `docs/ROADMAP.md`. The blueprint GA contracts for E07, E08, E09, E10, and E12 stay launch commitments. These packages define the first bounded slices and the exits that must be true before a slice can leave `planned`.

A markdown file does not meet an exit. The `/engines` page on this commit still says each of these engines is planned and that no workflow is implemented. That sentence stays true after this branch.

## Dependency order

Technical hard dependencies cannot be waived.

| Order | Package | Current label | Phase exit on this commit |
| --- | --- | --- | --- |
| 0 | Phase 1 active PostGIS (`T-NEXT-009`, merged PR #48) | **CI-proving** on `3c6ec76` | Not an E07 exit. Extension plus tenant and checksum proof only. Product geometry migration is not met. |
| 1 | [E07 SpatialLedger GIS](01-e07-spatialledger-gis.md) | `planned` | Not met |
| 2 | [E12 Time-versioned spatial twin](05-e12-spatial-twin.md) | `planned` | Not met. Hard-depends on E07. |
| — | [E08 Valuation](02-e08-valuation-market.md) | `planned` | Not met. First slice does not hard-depend on PostGIS. |
| — | [E09 Concept studio](03-e09-concept-studio.md) | `planned` | Not met. User-entered dimensions only. |
| — | [E10 Feasibility](04-e10-feasibility.md) | Engine `planned`. Pure functions `executable implementation` | Engine exit not met. |

```text
T-NEXT-009 CI-proving (PR #48, postgis/postgis:16-3.4)
  extension on disposable databases + checksum replay + oydp_app tenant denial
  NOT a geometry migration and NOT E07
    -> still open: infra/db geometry migration + spatial tests (G4-POSTGIS-SCHEMA)
         -> E07 parcel or layer read (CRS, source, date, accuracy, tenant)
              -> E12 dated versions of that geometry
E08 licensed or manual comparables (asking kept off the sale range)
E09 concept dimensions with an architect-required notice
E10 persisted worksheet that replays apps/api/app/feasibility.py
```

E08, E09, and the E10 worksheet may be implemented once their own exits are met. They do not unlock E07.

## PostGIS dependency

| Fact | State on `afb5aef` |
| --- | --- |
| Active CI image | `postgis/postgis:16-3.4` in `.github/workflows/database-security.yml` |
| What that lane proves | `scripts/active_postgis_ci.py` creates the PostGIS 3.4 extension on disposable `oydp_postgis_proof` and `oydp_security_test`, and refuses any other major version. On the proof database it applies `infra/db` through `scripts/migrate.py`, replays with an empty apply, checks checksums, and proves `oydp_app` cross-tenant read, update, delete, and insert denial. It leaves `oydp_security_test` unmigrated so pytest can apply `infra/db` itself, then runs `apps/api/tests` and `tests/integration`. |
| Evidence | [Run 47291868961](https://github.com/Manasvi-1/OYDP/actions/runs/47291868961) on `3c6ec76c7b8f5ea920662847de3af6faa39c1611`: 294 cases, 0 skipped, 0 failed. `3c6ec76` is an ancestor of `afb5aef`. |
| Label | **CI-proving**. Not production acceptance, not an independent review, and not E07. |
| Still absent | No PostGIS statement and no geometry column in `infra/db`. No spatial product tests. E07 and E12 stay `planned`. |
| Does not count | Reference `.github/workflows/checks.yml` (`postgis/postgis:17-3.5`, schema `oydp`, role `oydp_runtime`). `scripts/bootstrap_db.py` on that frozen tree. Playwright in `web.yml`, which still uses `postgres:16`. The 294 identity and tenant cases. |

`G4-POSTGIS-SCHEMA` remains the hard predecessor for E07 and E12. `G4-POSTGIS-CI` being CI-proving does not satisfy it. A green reference `checks.yml` run does not unlock E07. `scripts/migrate.py` rejects the frozen `oydp/` tree.

## Shared exit rules

A package exit is met only when all of the following are true for that slice:

1. Behavior lives in `apps/api`, `infra/db`, and `apps/web` as the package specifies.
2. New tables use the active tree only (`public` schema, `oydp_app`). The next migration number comes from a fresh `infra/db` inventory. `023` is the latest file on this commit.
3. Server-side authorization on every new operation. Tenant RLS forced. Cross-tenant reads and writes use the existing not-found shape.
4. High-risk mutations require MFA freshness. Negative tests cover missing, stale, and zero-age tokens.
5. Money, geometry validity, coverage, and disclaimer text are decided in deterministic code. Model output does not set a number, a boundary, or an approval.
6. Responses keep `title_verified: false` where that field exists. Geometry history is not a current legal boundary. A concept is not an approval. A range is not a guaranteed value. An IRR is not a promised return.
7. Audit events for new mutations use the existing outbox/ledger pattern in the same transaction.
8. OpenAPI check passes. `docs/ENGINE_REGISTER.md` and `apps/web/app/engines/page.tsx` change only to the label the executed tests support.
9. Active tests were executed with zero skips on the new surface: `PYTHONPATH=apps/api:. python -m pytest apps/api/tests tests/integration`. Web unit, typecheck, and build run when the UI changes.
10. Coverage stays inside Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. Inside that list, every layer still carries source, date, and accuracy limits. No Bhoomi, e-Aasthi, K-RERA, or Bhu Bharati client.

## Explicit non-goals

- Claiming E07 shipped because the active PostGIS 16 CI lane is green, because a reference PostGIS job is green, or because this directory exists.
- Title verification, survey authority, or a government layer.
- Guaranteed valuation, guaranteed IRR, or development approval.
- Scraped asking-price tables presented as sales.
- Automatic property merge.
- Evolving the frozen `oydp/` reference backend.
