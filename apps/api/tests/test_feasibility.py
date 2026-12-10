from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.feasibility import FeasibilityWorksheet, calculate_feasibility


def worksheet(first_cost=10000, receipts=(7000, 7000), costs=1000, discount=1000, shift=1000):
    return FeasibilityWorksheet(
        initial_capital_paise=first_cost,
        years=[{'capital_paise': 0, 'operating_paise': costs, 'revenue_paise': receipt}
               for receipt in receipts],
        discount_bps=discount,
        sensitivity_bps=shift,
    )


def test_cash_flows_and_financial_metrics_match_reference_values():
    report = calculate_feasibility(worksheet())
    assert report.currency == 'INR'
    assert report.base.net_cash_flow_paise == [-10000, 6000, 6000]
    assert report.base.cumulative_cash_flow_paise == [-10000, -4000, 2000]
    assert report.base.profit_paise == 2000
    assert report.base.break_even_year == 2
    assert report.base.npv_paise == 413
    assert report.base.margin_pct == Decimal('14.2857')
    assert report.base.irr_pct == Decimal('13.0662')
    assert report.base.irr_status == 'calculated'
    assert report.downside.net_cash_flow_paise == [-11000, 5200, 5200]
    assert report.downside.break_even_year is None
    assert report.upside.net_cash_flow_paise == [-9000, 6800, 6800]
    assert report.upside.npv_paise > report.base.npv_paise > report.downside.npv_paise


@pytest.mark.parametrize(
    'inputs, status, IRR, break_even',
    [
        ({'receipts': (0, 0)}, 'no_sign_change', None, None),
        ({'first_cost': 0, 'receipts': (1000,), 'costs': 0}, 'no_sign_change', None, 0),
        ({'receipts': (22000, 0)}, 'multiple_sign_changes', None, 1),
        ({'first_cost': 10000, 'receipts': (5000,), 'costs': 0}, 'calculated', -50, None),
        ({'first_cost': 1, 'receipts': (1_000_000,), 'costs': 0}, 'outside_range', None, 1),
    ],
)
def test_handles_cash_flows_without_a_supported_unique_irr(inputs, status, IRR, break_even):
    result = calculate_feasibility(worksheet(**inputs)).base
    assert result.irr_status == status
    assert result.irr_pct == IRR
    assert result.break_even_year == break_even


@pytest.mark.parametrize(
    'update',
    [
        {'initial_capital_paise': -1},
        {'initial_capital_paise': True},
        {'initial_capital_paise': '10000'},
        {'discount_bps': 10001},
        {'sensitivity_bps': 0.5},
        {'years': []},
        {'years': [{'capital_paise': 1, 'operating_paise': 0, 'revenue_paise': 2}] * 31},
        {'years': [{'capital_paise': 1, 'operating_paise': 0, 'revenue_paise': 10**12 + 1}]},
        {'currency': 'USD'},
    ],
)
def test_rejects_unbounded_or_ambiguous_inputs(update):
    with pytest.raises(ValidationError):
        FeasibilityWorksheet.model_validate(worksheet().model_dump() | update)
