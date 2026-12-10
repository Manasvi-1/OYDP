"""Deterministic annual development cash-flow worksheets in INR."""
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Money = Annotated[int, Field(strict=True, ge=0, le=10**12)]
BasisPoints = Annotated[int, Field(strict=True, ge=0, le=10_000)]
BASIS = Decimal(10_000)
IRRStatus = Literal['calculated', 'no_sign_change', 'multiple_sign_changes', 'outside_range']


class FeasibilityYear(BaseModel):
    model_config = ConfigDict(extra='forbid')
    capital_paise: Money
    operating_paise: Money
    revenue_paise: Money


class FeasibilityWorksheet(BaseModel):
    model_config = ConfigDict(extra='forbid')
    initial_capital_paise: Money
    years: list[FeasibilityYear] = Field(min_length=1, max_length=30)
    discount_bps: BasisPoints
    sensitivity_bps: BasisPoints


class FeasibilityResult(BaseModel):
    net_cash_flow_paise: list[int]
    cumulative_cash_flow_paise: list[int]
    profit_paise: int
    npv_paise: int
    margin_pct: Decimal | None
    irr_pct: Decimal | None
    irr_status: IRRStatus
    break_even_year: int | None


class FeasibilityReport(BaseModel):
    currency: Literal['INR'] = 'INR'
    base: FeasibilityResult
    downside: FeasibilityResult
    upside: FeasibilityResult


def _present_value(flows: list[int], rate: Decimal) -> Decimal:
    # Horner evaluation avoids an independently rounded power for each period.
    value = Decimal(flows[-1])
    for flow in reversed(flows[:-1]):
        value = Decimal(flow) + value / (1 + rate)
    return value


def _irr(flows: list[int]) -> tuple[Decimal | None, IRRStatus]:
    signs = [flow > 0 for flow in flows if flow]
    changes = sum(before != after for before, after in zip(signs, signs[1:]))
    if changes == 0:
        return None, 'no_sign_change'
    if changes > 1:
        return None, 'multiple_sign_changes'
    # These bounds limit the published annual IRR range to -99.99%–100,000%.
    lower, upper = Decimal('-0.9999'), Decimal(1000)
    low_value, high_value = _present_value(flows, lower), _present_value(flows, upper)
    if low_value == 0:
        return lower * 100, 'calculated'
    if high_value == 0:
        return upper * 100, 'calculated'
    if (low_value > 0) == (high_value > 0):
        return None, 'outside_range'
    for _ in range(56):
        midpoint = (lower + upper) / 2
        value = _present_value(flows, midpoint)
        if value == 0:
            return midpoint * 100, 'calculated'
        if (value > 0) == (low_value > 0):
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) * 50, 'calculated'


def _calculate(
    worksheet: FeasibilityWorksheet, revenue_factor: Decimal, cost_factor: Decimal,
) -> FeasibilityResult:
    flows = [-round(worksheet.initial_capital_paise * cost_factor)]
    revenue = 0
    for period in worksheet.years:
        receipt = round(period.revenue_paise * revenue_factor)
        capital = round(period.capital_paise * cost_factor)
        operating = round(period.operating_paise * cost_factor)
        revenue += receipt
        flows.append(receipt - capital - operating)

    total = 0
    cumulative = []
    for flow in flows:
        total += flow
        cumulative.append(total)

    # Count recovery after a deficit. A project that never goes negative starts at break-even.
    first_deficit = next((year for year, balance in enumerate(cumulative) if balance < 0), None)
    break_even = 0 if first_deficit is None else next(
        (year for year in range(first_deficit + 1, len(cumulative)) if cumulative[year] >= 0),
        None,
    )
    margin = round(Decimal(total) * 100 / revenue, 4) if revenue else None
    irr, irr_status = _irr(flows)
    return FeasibilityResult(
        net_cash_flow_paise=flows,
        cumulative_cash_flow_paise=cumulative,
        profit_paise=total,
        npv_paise=round(_present_value(flows, Decimal(worksheet.discount_bps) / BASIS)),
        margin_pct=margin,
        irr_pct=round(irr, 4) + Decimal(0) if irr is not None else None,
        irr_status=irr_status,
        break_even_year=break_even,
    )


def calculate_feasibility(worksheet: FeasibilityWorksheet) -> FeasibilityReport:
    """Evaluate the submitted worksheet without reading or writing property records."""
    with localcontext(prec=48, rounding=ROUND_HALF_EVEN):
        shift = Decimal(worksheet.sensitivity_bps) / BASIS
        return FeasibilityReport(
            base=_calculate(worksheet, Decimal(1), Decimal(1)),
            downside=_calculate(worksheet, 1 - shift, 1 + shift),
            upside=_calculate(worksheet, 1 + shift, 1 - shift),
        )
