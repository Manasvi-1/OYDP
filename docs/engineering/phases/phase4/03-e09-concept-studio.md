# E09 — AI Layout & Architecture Concept Studio

**Phase position:** independent of PostGIS for the first slice.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** rectangular or polygon dimensions, user-entered constraints, plot-grid or massing alternatives, PDF summaries, and a reviewer request.  
**Phase-4 slice (P4-3):** store user-entered dimensions and constraints, return one rectangular grid computed from those numbers, and label it as a concept that needs a licensed architect. Not an approval and not a generated building design.

No studio table or route exists on this commit. The engines page says no layout workflow is implemented. This package does not add an image model.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| E01 property read | Hard | A concept belongs to a property the caller can already read |
| E07 survey geometry | Not required | Dimensions are typed by the user. The payload must not say they came from a survey |
| Licensed architect workflow | Notice only | The product does not check a professional license and does not issue an approval |
| E02 advisor | Not required | The first grid is arithmetic. A later narrative, if any, has to cite the stored constraints or abstain |

## First slice (when implementation starts)

1. **Input:** width, depth, unit, and a constraint string. Polygon rings can wait. Zero or negative dimensions are rejected.
2. **Grid:** footprint area and a simple bay count from a caller-supplied bay size. Missing bay size abstains the bay count and still stores the footprint. No default site coverage, setback, or FSI is filled in.
3. **Notice** on every read: concept only; a licensed architect has to review it; OYDP does not approve the design and does not represent a planning authority.
4. **Reviewer request** creates an audited task addressed to a member of the same tenant. The task status cannot be `approved`. Allowed statuses are `open` and `closed`.
5. PDF and massing images stay out of this slice.

Web: a property section with the form, the numbers, and the notice. No gallery of sample plans.

## Exit criteria

None are met now.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | Footprint equals the stored width times depth after unit conversion | A missing dimension stores nothing and returns no plan |
| E2 | Bay count abstains when bay size is absent | The handler does not substitute a default bay |
| E3 | Every concept payload includes the architect notice | A response without that notice fails the contract test |
| E4 | No approval status is writable | `approved`, `sanctioned`, and `noc_granted` are rejected |
| E5 | Same-tenant RLS and fresh MFA on create | Cross-tenant and stale MFA → denied |
| E6 | Constraint text is stored and echoed as data, not executed | HTML in the constraint is not rendered as markup by the API |
| E7 | Active suite executed with zero skips | A mock image response does not count |

## Security

- Dimensions use `Decimal`. Floats are rejected.
- Constraint text is bounded (length cap in the migration check) and treated as untrusted display data.
- The grid function has no network access. Adding a model later does not let the model change the stored numbers.

## Explicitly deferred

| GA item | Why it is not in the first exit |
| --- | --- |
| Polygon massing and PDF | Need the notice, storage, and authz path first |
| AI alternatives | No grounded prompt contract. Abstention rules would have to be tested before any model call |
| Authority submission | Out of product scope |

## Non-goals

- Approved plans, sanctioned drawings, or occupancy certificates.
- Scraped floor plans.
- Implied compliance with building rules.
