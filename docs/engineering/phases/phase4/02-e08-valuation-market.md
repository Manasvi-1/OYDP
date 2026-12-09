# E08 — Property Valuation & Market Intelligence

**Phase position:** independent of the E07 chain for the first slice.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** licensed or manual comparables, area normalization, filtered matching, range calculation, and a sparse-data warning.  
**Phase-4 slice (P4-2):** research notes the caller types or attaches under a license reference, plus a range that replays only the completed-sale notes they stored. Not a valuation certificate.

No comparable table, range route, or market feed exists on this commit. The engines page says no valuation workflow is implemented. This package does not add a price book.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 property read | Hard | Notes hang off a property the caller can already read |
| G4-POSTGIS-CI and G4-POSTGIS-SCHEMA | Not required for this slice | Area can be a caller-entered number with a unit. A later slice may cite an E07 feature. It must not invent one. CI-proving PostGIS is not a comparable |
| Licensed feed contract | Blocks any automated comparable pull | The first slice is manual entry and licensed documents the tenant already holds |
| E10 formulas | Not required | A sale range is not an IRR |

## First slice (when implementation starts)

1. **Note** fields: amount, currency, area, area unit, observation date, source label, optional license reference, and `price_kind` of `asking` or `completed_sale`.
2. **Range** reads only `completed_sale` notes for that property in that tenant. `asking` notes are returned in a separate list and are excluded from the min, max, and count.
3. **Sparse warning** when fewer than three completed sales are stored. The payload then has the count and the warning, and it has no midpoint field.
4. **Three or more** completed sales return min, max, and count computed from the stored amounts. The notice says the range is a replay of those notes, not a guaranteed value and not an appraisal.
5. Area normalization, if implemented in the same slice, converts units with stated factors (square metre, square foot). It does not look up a price per unit.

Web: a property section with two lists (asking, completed) and the range notice. Empty state is an empty list, not a sample sale.

## Exit criteria

None are met now.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | Asking and completed sales are different stored kinds | A request that asks for a value built from asking prices is rejected |
| E2 | Fewer than three completed sales yields a warning and no midpoint | A client cannot send `midpoint` or `guaranteed_value` |
| E3 | Replaying the same stored notes yields the same min, max, and count | Hidden constants or a model call fail the replay test |
| E4 | Same-tenant, property-scoped RLS | Cross-tenant note ids → not found |
| E5 | Mutations require fresh MFA and an audit row | Reader and stale MFA → denied, no note written |
| E6 | Copy cannot say guaranteed value, official valuation, or investment return | Review of OpenAPI descriptions and the web notice |
| E7 | Active suite executed with zero skips | Skipped database cases do not count |

## Security

- Amounts are `numeric` in PostgreSQL and `Decimal` in Python. Float JSON is rejected.
- License reference is an opaque string the tenant supplies. The API does not call a data vendor.
- Notes are tenant data. They are not evidence that a claim became verified, and they do not change `title_verified`.

## Explicitly deferred

| GA item | Why it is not in the first exit |
| --- | --- |
| Filtered matching across a market | Needs a licensed corpus and a published match rule. No corpus is in the repo |
| Automated portal prices | No redistribution rights recorded |
| Linking area to E07 geometry | Waits on the E07 exit |

## Non-goals

- A single “market value”.
- Seeded Bengaluru or Hyderabad prices.
- Using asking prices as completed sales.
