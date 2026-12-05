# E07 — SpatialLedger GIS Intelligence

**Phase position:** 1 of the spatial chain. After a product geometry migration. Before E12. The CI-proving PostGIS lane is not this position.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** map view, geotagged property lookup, authorized overlay import, proximity, CRS, source and date metadata.  
**Phase-4 slice (P4-1):** one tenant-scoped parcel or layer read that stores CRS, source, source date, and an accuracy limit. Not the full GA contract.

No GIS table, geometry column, or product route exists on `afb5aef2e798155e0472222972ad10a038118d49`. `docs/ENGINE_REGISTER.md` says planned. `apps/web/app/engines/page.tsx` says planned and that no GIS workflow is implemented. `docs/implementation/TRACEABILITY.md` says not implemented.

`T-NEXT-009` is **CI-proving** on that main (PR #48, run 47291868961, `3c6ec76`, 294 cases, 0 skipped). The workflow image is `postgis/postgis:16-3.4`. The proof script creates the extension on disposable databases. `infra/db` still has no PostGIS statement and no geometry column. That lane is migration, checksum, and tenant proof for the active service. It is not SpatialLedger.

This package does not ship E07.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| G4-POSTGIS-CI / `T-NEXT-009` / merged PR #48 | Predecessor, not sufficient | CI-proving on `postgis/postgis:16-3.4`. It does not store a parcel or a layer | 
| G4-POSTGIS-SCHEMA | Hard | The first slice needs an `infra/db` geometry migration applied by `scripts/migrate.py`, plus spatial tests with zero skips. Reference `checks.yml` and `scripts/bootstrap_db.py` do not provide that |
| E01 property read | Hard | A feature is attached to a property the caller can already read, or to a tenant layer with the same RLS context |
| E08, E09, E10 | Not required | Those first slices do not unlock a map |
| Government portal credentials | Forbidden | Authorized overlay means a file or feed the tenant has rights to store, with source metadata. It does not mean scraping Bhoomi, e-Aasthi, K-RERA, or Bhu Bharati |

`T-NEXT-009` is recorded against E01 in `IMPLEMENTATION_STATUS.md` as **CI-proving**. That label is tenant and migration proof on a PostGIS image. It does not implement SpatialLedger and it does not check the E07 roadmap box.

## First slice (when G4-POSTGIS-SCHEMA is met and implementation starts)

One tenant, one property the caller can read:

1. **Layer** row: name, EPSG CRS, source name, source date, accuracy limit text, jurisdiction.
2. **Feature** row: PostGIS geometry in that CRS, belonging to the layer and the tenant. Invalid geometry is rejected. The client does not choose the tenant.
3. **Read** returns those fields together. A layer with a missing source, date, CRS, or accuracy limit is not readable.
4. **Jurisdiction** must be one of Bengaluru Urban, Bengaluru Rural, another Karnataka district, or Hyderabad. Regions outside that list are rejected. Regions inside the list still show the source limits. Coverage is not a government endorsement.
5. **Import** accepts an uploaded vector the tenant already holds. Bytes stay untrusted. The first slice stores metadata and geometry after validation. It does not call an external survey API.

Web: a property section that lists layers and the attribution line. The engines page stays planned until the exits below have an executed run, and then moves only as far as that run supports.

## Exit criteria

All must be true in code and in an executed test run. None are met now.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | G4-POSTGIS-SCHEMA is met and cited. G4-POSTGIS-CI staying CI-proving is not enough | A `CREATE EXTENSION` outside `infra/db`, a reference `oydp` migration, and the 294 tenant and identity cases do not count |
| E2 | Read payload includes CRS, source, source date, and accuracy limit | A row missing any of those is not returned as a map feature |
| E3 | Geometry is tenant-scoped and property-scoped | Other tenant and unknown property → not found |
| E4 | Jurisdiction guard matches the coverage list | A jurisdiction outside the list is rejected. A covered jurisdiction still carries source limits |
| E5 | No government HTTP client in the import path | A test fails if the import module calls those hosts |
| E6 | `title_verified` stays false. The layer is not a survey certificate | A client field attempting to mark the boundary official is rejected |
| E7 | RLS forced. `oydp_app` is not the table owner. Privileges covered by a static migration test | Root `migrations/` untouched |
| E8 | OpenAPI, ENGINE_REGISTER, `/engines`, and the gate register updated together | Copy that says official GIS or title survey fails review |
| E9 | Active API suite executed with zero skips on the new surface | A skipped PostGIS case does not count |

## Security

- Parameterized SQL only. GeoJSON is validated and then written as a bound geometry, not concatenated SQL.
- SRID is an allow-list, not a free integer from the client that PostGIS will silently cast.
- Rate-limit imports with the existing mutation throttle. That throttle is process-local today. Do not claim edge-wide protection.
- Errors do not echo another tenant’s layer names.

## Explicitly deferred

| GA item | Why it is not in the first exit |
| --- | --- |
| Proximity and map styling | Need a stored, attributed layer first |
| Live registry overlay | No data-rights review for those portals |
| E12 history | Separate package. Depends on this slice |

## Non-goals

- Shipping E07 because the active PostGIS 16 CI lane is green, or because the reference PostGIS container is green.
- Unofficial survey scrapes.
- Treating a drawn polygon as a legal boundary.
