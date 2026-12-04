# Phase 4 — Spatial and financial decision support

**Status of this directory:** engine packages and one pure-function module. No GIS, valuation, concept, feasibility, or twin route, screen, or migration was added. E07, E08, E09, E10, and E12 stay `planned`.

**Baseline commit:** `078e5a605955cb2c2a3ac7675819d63bc96db6a6` (`origin/main` at package time; PR #46, which includes merged PR #45).  
**Active API on that commit:** `0.20.0` (`apps/api/openapi.json`).  
**Migrations present:** `infra/db/001` through `infra/db/023_property_dedup_candidates.sql`. Active `001` enables `pgcrypto` only.  
**Migrations not in this tree:** `024` and `025`. Uncommitted work on any other branch or worktree is not Phase 4 acceptance.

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
| 0 | Phase 1 active PostGIS (`T-NEXT-009`, branch `feat/phase1-pr2-active-postgis-ci`) | Blocked on this baseline | Not met. This is an E01/infra predecessor, not E07. |
| 1 | [E07 SpatialLedger GIS](01-e07-spatialledger-gis.md) | `planned` | Not met |
| 2 | [E12 Time-versioned spatial twin](05-e12-spatial-twin.md) | `planned` | Not met. Hard-depends on E07. |
| — | [E08 Valuation](02-e08-valuation-market.md) | `planned` | Not met. First slice does not hard-depend on PostGIS. |
| — | [E09 Concept studio](03-e09-concept-studio.md) | `planned` | Not met. User-entered dimensions only. |
| — | [E10 Feasibility](04-e10-feasibility.md) | Engine `planned`. Pure functions `executable implementation` | Engine exit not met. |

```text
T-NEXT-009 / PR2 active PostGIS in infra/db
  -> E07 parcel or layer read (CRS, source, date, accuracy, tenant)
       -> E12 dated versions of that geometry
E08 licensed or manual comparables (asking kept off the sale range)
E09 concept dimensions with an architect-required notice
E10 persisted worksheet that replays apps/api/app/feasibility.py
```

E08, E09, and the E10 worksheet may be implemented once their own exits are met. They do not unlock E07. A green reference `checks.yml` run does not unlock E07. `scripts/bootstrap_db.py` creates PostGIS for the frozen `oydp` schema and root `migrations/`. `scripts/migrate.py` rejects that tree. Active acceptance (`.github/workflows/database-security.yml`) uses `postgres:16`.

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

- Claiming E07 shipped because a reference PostGIS job is green, or because this directory exists.
- Title verification, survey authority, or a government layer.
- Guaranteed valuation, guaranteed IRR, or development approval.
- Scraped asking-price tables presented as sales.
- Automatic property merge.
- Evolving the frozen `oydp/` reference backend.
