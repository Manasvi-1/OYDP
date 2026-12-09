# E10 — Development & Business Feasibility

**Phase position:** independent of PostGIS. The worksheet exit is not met.  
**Engine label:** `planned`.  
**Arithmetic label:** `executable implementation` for `apps/api/app/feasibility.py` only. Not `integration-tested`. Not a workflow.  
**Task status:** workflow `NOT_STARTED`. Pure functions are unit-tested on this branch.  
**Blueprint GA contract:** capex, opex, and revenue scenarios, break-even, margin, NPV and IRR from cash-flow inputs, and sensitivity.  
**Phase-4 slice (P4-4):** a persisted worksheet that stores the caller’s inputs and replays the formulas below. This branch contains the formulas and the tests. It does not contain the worksheet.

`docs/ENGINE_REGISTER.md` stays planned and names the module so the file is not mistaken for a hidden engine. `apps/web/app/engines/page.tsx` still says no feasibility workflow is implemented. That is correct. `docs/implementation/TRACEABILITY.md` points at the module and keeps the workflow planned.

## What the module does

`apps/api/app/feasibility.py` is not imported by `apps/api/app/main.py`. It does not read a database, a file of prices, or the network. `MARKET_DATA` is `none`.

Money inputs are strings, integers, or `Decimal`. `float`, `bool`, non-finite values, and magnitudes above `1e15` raise `FeasibilityError`. Money is quantized to `0.01` with half-even rounding before the formula runs. Missing inputs abstain with `missing_input`. They are not filled from a market series.

| Function | Formula | Abstains when |
| --- | --- | --- |
| `worksheet` | `margin = revenue - capex - opex`; `margin_on_revenue = margin / revenue` | Any input missing. Ratio abstains when revenue is zero; the margin is still returned |
| `break_even_units` | `fixed_cost / contribution_per_unit` | Fixed cost is negative or contribution is not positive |
| `net_present_value` | `sum_t cash_flow_t / (1 + discount_rate) ** t` (period 0 undiscounted) | No cash flows, or discount rate `<= -1` |
| `internal_rate` | Rate inside `[-0.9, 10]` whose NPV is zero | No sign change, more than one sign change, or no root in range |
| `sensitivity` | Recompute NPV after one absolute or one relative shock on one period | Shock list missing. Extra keys, including a market name, are rejected |

Every computed and abstained object carries the disclaimer: caller-supplied arithmetic only; not a valuation, not a guaranteed return, not a promised IRR, and not project or government approval.

Caps: 360 cash-flow periods, 32 shocks. Those caps are abuse limits, not a business rule for a real project.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| This module’s unit tests | Hard for the later worksheet | The route replays these functions. It does not reimplement them and it does not call a model |
| E01 property read, MFA, RLS, audit | Hard for the worksheet | Inputs are tenant data attached to a property |
| G4-POSTGIS-CI and G4-POSTGIS-SCHEMA | Not required | No geometry in this slice. CI-proving PostGIS does not change this package |
| A market data license | Forbidden for defaults | Prices, rents, absorption, and discount rates are caller fields. Empty fields abstain |

## First slice still to build

1. Store the input JSON the caller sent, the formula ids from `FORMULAS`, and the result object, in one transaction.
2. Replay reads the stored inputs and returns a new result. A test changes no code and asserts byte-stable numbers for a fixed input.
3. The API schema rejects `guaranteed_return`, `approved`, and any market-table body.
4. Fresh MFA on write. Readers in the same tenant can read. Other tenants get not-found.
5. The engines page stays planned until that slice’s tests have been executed.

## Exit criteria

Engine exits are not met. The module tests below were executed and do not close them.

| # | Exit | Negative that must fail closed |
| --- | --- | --- |
| E1 | Worksheet row stores inputs and formula version | A result without stored inputs cannot be saved |
| E2 | Replay matches `worksheet`, `break_even_units`, `net_present_value`, `internal_rate`, and `sensitivity` | A second implementation or a model number fails the test |
| E3 | Ambiguous or undefined IRR stays an abstention in the API | The handler does not pick a root |
| E4 | RLS, MFA, audit | Cross-tenant, reader, stale MFA → denied |
| E5 | OpenAPI and the engines page still refuse guaranteed IRR and project approval | Those phrases as promises fail review |
| E6 | Active suite, including `tests/test_feasibility.py`, executed with zero skips on the new routes | The unit file alone does not meet E6 |

## Verification already run

Local command (this workstation’s Python ignores `PYTHONPATH` because `python311._pth` is present; CI will collect the same file with `PYTHONPATH=apps/api:.`):

```text
python -c "import sys; sys.path.insert(0, r'apps/api'); import pytest; raise SystemExit(pytest.main(['-q','apps/api/tests/test_feasibility.py','--tb=line']))"
```

**Result on the Phase 4 refresh:** 29 passed, 0 failed, 0 skipped. The first package commit recorded 21 passed for this file.

The tests cover replay of the margin and the 10% NPV (`4.13` for cash flows `-100, 60, 60`), half-even quantization (`1.005` to `1.00`, `1.015` to `1.02`), zero-revenue ratio abstention, undefined and zero-fixed-cost break-even, undefined, ambiguous, and out-of-range IRR, relative and absolute shock replay without mutating the input list, rejection of floats, non-finite values, a bare string of cash flows, a `market` key, an out-of-range index, and a shock list above 32. They also assert the module source has no place names or price tables, and that `main.py` does not reference `feasibility`.

## Explicitly deferred

| GA item | Why it is not in this commit |
| --- | --- |
| Scenario storage and sensitivity sets with names | Names would imply market cases. The first stored slice should keep caller labels as opaque strings after the authz path exists |
| PDF board pack | After replay and the disclaimer are on the API |

## Non-goals

- Fake Bengaluru, Karnataka, or Hyderabad prices.
- A default WACC or a default IRR.
- Mounting these functions on a route without the worksheet exits.
