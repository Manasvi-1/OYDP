# E12 — Time-Versioned Spatial Digital Twin

**Phase position:** after E07.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** basic block-model geometry, two or more dated versions, a history slider, and per-version source attribution.  
**Phase-4 slice (P4-5):** two or more dated versions of one E07 feature, each with its own source line. A version is history. It is not a current legal boundary.

No twin table or route exists on `afb5aef`. The engines page says no digital-twin workflow is implemented. This package does not add geometry. E07 has not shipped. G4-POSTGIS-CI is CI-proving only, and G4-POSTGIS-SCHEMA is not met.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E07 exits E1–E9 | Hard | A version points at an E07 feature. There is no second geometry store |
| G4-POSTGIS-SCHEMA | Hard, through E07 | Versions are PostGIS rows created by an active-tree migration. The CI-proving extension on a disposable database is not a version store |
| E08–E10 | Not required | Money and concepts are not a spatial history |
| “Current survey” feed | Forbidden | The product does not decide which version is the legal boundary |

## First slice (when E07’s exit is met)

1. **Version** row: feature id, `observed_on` date, source name, source date, accuracy limit, geometry. At least two versions can be stored for one feature. Insert does not update an older version.
2. **Read** of one version returns `as_of`, the attribution, and the notice: this geometry is dated history and is not a current legal boundary.
3. **List** returns versions ordered by `observed_on` for the history control. The list does not mark one row `official` or `current_title`.
4. **Latest** is allowed as “newest `observed_on` in this tenant”, with the same notice. Newest is not a legal status.
5. Cross-tenant and cross-property reads use the E07 not-found behavior.

Web: a control that chooses a version and shows that version’s notice. It does not animate a boundary into an official map.

## Exit criteria

None are met now. E07’s unmet exit blocks all of them.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | An E07 feature id is required | A version without a same-tenant feature is rejected |
| E2 | Older versions are immutable | Update or delete by `oydp_app` is denied |
| E3 | Every version payload includes the dated-history notice | A payload with `legal_boundary: true` is rejected |
| E4 | Two versions of one feature round-trip with different dates and sources | A single undated geometry does not satisfy the blueprint line this slice covers |
| E5 | RLS matches E07 | Another tenant’s version id → not found |
| E6 | OpenAPI, ENGINE_REGISTER, and `/engines` stay free of “live legal boundary” | That phrase fails review |
| E7 | Active suite executed with zero skips after E07’s suite is already green | A twin test that mocks PostGIS does not count |

## Security

- Same SRID allow-list and parameterized geometry writes as E07.
- Version inserts are MFA-gated mutations with an audit row in the same transaction.
- The read model is a `SELECT` of stored versions. A model does not choose which date is authoritative.

## Explicitly deferred

| GA item | Why it is not in the first exit |
| --- | --- |
| Block-model solids and visual diff | Need dated polygons with attribution first |
| Playback across E08 or E10 time series | Those engines have their own exits |

## Non-goals

- A current legal boundary, a survey certificate, or a government basemap.
- Implementing E12 before E07.
- Calling the reference PostGIS schema a digital twin.
