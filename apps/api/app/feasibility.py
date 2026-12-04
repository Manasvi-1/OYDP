"""Caller-supplied feasibility arithmetic.

E10 stays planned. This module is not mounted, stores nothing, and contains
no market series. Money is quantized to 0.01 with half-even rounding before
a formula runs. A computed result is arithmetic on the caller's inputs.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Mapping, Sequence

DISCLAIMER = (
    "Caller-supplied arithmetic only. Not a valuation, not a guaranteed return, "
    "not a promised IRR, and not project or government approval."
)
MARKET_DATA = "none"
FORMULAS = (
    "margin = revenue - capex - opex",
    "margin_on_revenue = margin / revenue",
    "break_even_units = fixed_cost / contribution_per_unit",
    "npv = sum_t cash_flow_t / (1 + discount_rate) ** t",
    "irr = rate where npv is zero when the cash flows change sign once",
)
MAX_PERIODS = 360
MAX_SHOCKS = 32
MAX_ABS = Decimal("1e15")
MONEY_QUANT = Decimal("0.01")
RATE_QUANT = Decimal("0.00000001")
UNIT_QUANT = Decimal("0.0001")
_IRR_LOW = Decimal("-0.9")
_IRR_HIGH = Decimal("10")
_IRR_STEPS = 80


class FeasibilityError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Abstention:
    status: str
    code: str
    disclaimer: str
    market_data: str


@dataclass(frozen=True)
class Worksheet:
    status: str
    capex: Decimal
    opex: Decimal
    revenue: Decimal
    total_cost: Decimal
    margin: Decimal
    margin_on_revenue: Decimal | None
    margin_on_revenue_code: str | None
    disclaimer: str
    market_data: str


@dataclass(frozen=True)
class BreakEven:
    status: str
    fixed_cost: Decimal
    contribution_per_unit: Decimal
    units: Decimal
    disclaimer: str
    market_data: str


@dataclass(frozen=True)
class PresentValue:
    status: str
    present_value: Decimal
    periods: int
    discount_rate: Decimal
    disclaimer: str
    market_data: str


@dataclass(frozen=True)
class InternalRate:
    status: str
    rate: Decimal
    residual: Decimal
    periods: int
    disclaimer: str
    market_data: str


@dataclass(frozen=True)
class ShockCase:
    index: int
    present_value: Decimal
    absolute: Decimal | None
    relative: Decimal | None


@dataclass(frozen=True)
class Sensitivity:
    status: str
    base_present_value: Decimal
    cases: tuple[ShockCase, ...]
    disclaimer: str
    market_data: str


def _abstain(code: str) -> Abstention:
    return Abstention(
        status="abstained",
        code=code,
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_EVEN)


def _parse(value: object, code: str) -> Decimal:
    if value is None or isinstance(value, bool) or isinstance(value, float):
        raise FeasibilityError(code)
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise FeasibilityError(code) from exc
    else:
        raise FeasibilityError(code)
    if not number.is_finite() or abs(number) > MAX_ABS:
        raise FeasibilityError(code)
    return number


def _flows(values: object) -> list[Decimal] | Abstention:
    if values is None:
        return _abstain("missing_input")
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise FeasibilityError("invalid_cash_flows")
    if len(values) == 0:
        return _abstain("missing_cash_flows")
    if len(values) > MAX_PERIODS:
        raise FeasibilityError("cash_flow_limit")
    return [_money(_parse(item, "invalid_cash_flow")) for item in values]


def _npv_raw(flows: Sequence[Decimal], rate: Decimal) -> Decimal:
    total = Decimal(0)
    for period, amount in enumerate(flows):
        total += amount / ((Decimal(1) + rate) ** period)
    return total


def _sign_changes(flows: Sequence[Decimal]) -> int:
    signs = [1 if amount > 0 else -1 for amount in flows if amount != 0]
    return sum(1 for left, right in zip(signs, signs[1:]) if left != right)


def worksheet(*, capex: object, opex: object, revenue: object) -> Worksheet | Abstention:
    if capex is None or opex is None or revenue is None:
        return _abstain("missing_input")
    capital = _money(_parse(capex, "invalid_capex"))
    operating = _money(_parse(opex, "invalid_opex"))
    sales = _money(_parse(revenue, "invalid_revenue"))
    margin = _money(sales - capital - operating)
    if sales == 0:
        ratio: Decimal | None = None
        ratio_code: str | None = "undefined_zero_revenue"
    else:
        ratio = (margin / sales).quantize(RATE_QUANT, rounding=ROUND_HALF_EVEN)
        ratio_code = None
    return Worksheet(
        status="computed",
        capex=capital,
        opex=operating,
        revenue=sales,
        total_cost=_money(capital + operating),
        margin=margin,
        margin_on_revenue=ratio,
        margin_on_revenue_code=ratio_code,
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )


def break_even_units(
    *, fixed_cost: object, contribution_per_unit: object
) -> BreakEven | Abstention:
    if fixed_cost is None or contribution_per_unit is None:
        return _abstain("missing_input")
    fixed = _money(_parse(fixed_cost, "invalid_fixed_cost"))
    contribution = _money(_parse(contribution_per_unit, "invalid_contribution"))
    if fixed < 0 or contribution <= 0:
        return _abstain("break_even_undefined")
    units = (fixed / contribution).quantize(UNIT_QUANT, rounding=ROUND_HALF_EVEN)
    return BreakEven(
        status="computed",
        fixed_cost=fixed,
        contribution_per_unit=contribution,
        units=units,
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )


def net_present_value(
    cash_flows: object, discount_rate: object
) -> PresentValue | Abstention:
    flows = _flows(cash_flows)
    if isinstance(flows, Abstention):
        return flows
    if discount_rate is None:
        return _abstain("missing_input")
    rate = _parse(discount_rate, "invalid_discount_rate")
    if rate <= -1:
        return _abstain("invalid_discount_rate")
    return PresentValue(
        status="computed",
        present_value=_money(_npv_raw(flows, rate)),
        periods=len(flows),
        discount_rate=rate,
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )


def internal_rate(cash_flows: object) -> InternalRate | Abstention:
    flows = _flows(cash_flows)
    if isinstance(flows, Abstention):
        return flows
    changes = _sign_changes(flows)
    if changes == 0:
        return _abstain("irr_undefined")
    if changes > 1:
        return _abstain("irr_ambiguous")
    low = _IRR_LOW
    high = _IRR_HIGH
    low_value = _npv_raw(flows, low)
    high_value = _npv_raw(flows, high)
    if low_value == 0:
        root = low
    elif high_value == 0:
        root = high
    elif low_value * high_value > 0:
        return _abstain("irr_not_in_range")
    else:
        root = (low + high) / 2
        for _ in range(_IRR_STEPS):
            root = (low + high) / 2
            mid_value = _npv_raw(flows, root)
            if mid_value == 0 or high - low <= RATE_QUANT:
                break
            if low_value * mid_value < 0:
                high = root
                high_value = mid_value
            else:
                low = root
                low_value = mid_value
    rate = root.quantize(RATE_QUANT, rounding=ROUND_HALF_EVEN)
    return InternalRate(
        status="computed",
        rate=rate,
        residual=_money(_npv_raw(flows, rate)),
        periods=len(flows),
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )


def sensitivity(
    *,
    cash_flows: object,
    discount_rate: object,
    shocks: object,
) -> Sensitivity | Abstention:
    if shocks is None:
        return _abstain("missing_input")
    if isinstance(shocks, (str, bytes)) or not isinstance(shocks, Sequence):
        raise FeasibilityError("invalid_shocks")
    if len(shocks) == 0:
        return _abstain("missing_shocks")
    if len(shocks) > MAX_SHOCKS:
        raise FeasibilityError("shock_limit")
    base = net_present_value(cash_flows, discount_rate)
    if isinstance(base, Abstention):
        return base
    flows = _flows(cash_flows)
    if isinstance(flows, Abstention):
        return flows
    cases: list[ShockCase] = []
    for shock in shocks:
        if not isinstance(shock, Mapping) or set(shock) - {"index", "absolute", "relative"}:
            raise FeasibilityError("invalid_shock")
        index = shock.get("index")
        if isinstance(index, bool) or not isinstance(index, int):
            raise FeasibilityError("invalid_shock")
        if index < 0 or index >= len(flows):
            raise FeasibilityError("invalid_shock")
        absolute = shock.get("absolute")
        relative = shock.get("relative")
        has_absolute = absolute is not None
        has_relative = relative is not None
        if has_absolute == has_relative:
            raise FeasibilityError("invalid_shock")
        bumped = list(flows)
        parsed_absolute: Decimal | None = None
        parsed_relative: Decimal | None = None
        if has_absolute:
            parsed_absolute = _money(_parse(absolute, "invalid_shock"))
            bumped[index] = _money(bumped[index] + parsed_absolute)
        else:
            parsed_relative = _parse(relative, "invalid_shock")
            if abs(parsed_relative) > Decimal("10"):
                raise FeasibilityError("invalid_shock")
            bumped[index] = _money(bumped[index] * (Decimal(1) + parsed_relative))
        valued = net_present_value(bumped, discount_rate)
        if isinstance(valued, Abstention):
            return valued
        cases.append(
            ShockCase(
                index=index,
                present_value=valued.present_value,
                absolute=parsed_absolute,
                relative=parsed_relative,
            )
        )
    return Sensitivity(
        status="computed",
        base_present_value=base.present_value,
        cases=tuple(cases),
        disclaimer=DISCLAIMER,
        market_data=MARKET_DATA,
    )
