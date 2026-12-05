import inspect
from decimal import Decimal
from pathlib import Path

import pytest

from app import feasibility
from app.feasibility import (
    FeasibilityError,
    break_even_units,
    internal_rate,
    net_present_value,
    sensitivity,
    worksheet,
)


def test_worksheet_replays_caller_inputs():
    result = worksheet(capex="100", opex="40", revenue="180")
    assert result.status == "computed"
    assert result.total_cost == Decimal("140.00")
    assert result.margin == Decimal("40.00")
    assert result.margin_on_revenue == Decimal("0.22222222")
    assert result.margin_on_revenue_code is None
    assert result.market_data == "none"
    assert "guaranteed return" in result.disclaimer
    assert "approval" in result.disclaimer


def test_zero_revenue_keeps_margin_and_abstains_the_ratio():
    result = worksheet(capex="10", opex="5", revenue="0")
    assert result.status == "computed"
    assert result.margin == Decimal("-15.00")
    assert result.margin_on_revenue is None
    assert result.margin_on_revenue_code == "undefined_zero_revenue"


def test_missing_worksheet_input_abstains():
    result = worksheet(capex="10", opex=None, revenue="10")
    assert result.status == "abstained"
    assert result.code == "missing_input"
    assert result.market_data == "none"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("capex", 1.5, "invalid_capex"),
        ("opex", True, "invalid_opex"),
        ("revenue", "NaN", "invalid_revenue"),
        ("revenue", "1e16", "invalid_revenue"),
        ("capex", "not-a-number", "invalid_capex"),
        ("revenue", "Infinity", "invalid_revenue"),
    ],
)
def test_worksheet_rejects_hostile_numbers(field, value, code):
    payload = {"capex": "1", "opex": "1", "revenue": "1", field: value}
    with pytest.raises(FeasibilityError) as exc:
        worksheet(**payload)
    assert exc.value.code == code


def test_break_even_is_fixed_cost_over_contribution():
    result = break_even_units(fixed_cost="1000", contribution_per_unit="25")
    assert result.status == "computed"
    assert result.units == Decimal("40.0000")


@pytest.mark.parametrize(
    ("fixed_cost", "contribution"),
    [("100", "0"), ("100", "-5"), ("-100", "5")],
)
def test_break_even_abstains_when_undefined(fixed_cost, contribution):
    result = break_even_units(fixed_cost=fixed_cost, contribution_per_unit=contribution)
    assert result.status == "abstained"
    assert result.code == "break_even_undefined"


def test_npv_uses_period_zero_undiscounted():
    result = net_present_value(["-100", "60", "60"], "0")
    assert result.status == "computed"
    assert result.present_value == Decimal("20.00")


def test_npv_matches_the_published_formula_at_ten_percent():
    result = net_present_value(["-100", "60", "60"], "0.10")
    assert result.present_value == Decimal("4.13")
    assert result.periods == 3
    assert result.discount_rate == Decimal("0.10")


def test_npv_abstains_on_empty_flows_and_invalid_rate():
    assert net_present_value([], "0.1").code == "missing_cash_flows"
    assert net_present_value(None, "0.1").code == "missing_input"
    assert net_present_value(["10"], None).code == "missing_input"
    assert net_present_value(["10"], "-1").code == "invalid_discount_rate"
    assert net_present_value(["10"], "-1.01").code == "invalid_discount_rate"


def test_npv_rejects_a_float_rate_and_unbounded_flows():
    with pytest.raises(FeasibilityError) as exc:
        net_present_value(["10", "10"], 0.1)
    assert exc.value.code == "invalid_discount_rate"
    with pytest.raises(FeasibilityError) as exc:
        net_present_value(["1"] * (feasibility.MAX_PERIODS + 1), "0")
    assert exc.value.code == "cash_flow_limit"


def test_irr_residual_is_within_one_cent_for_a_single_sign_change():
    result = internal_rate(["-100", "60", "60"])
    assert result.status == "computed"
    assert result.market_data == "none"
    assert abs(result.residual) <= Decimal("0.01")
    replay = net_present_value(["-100", "60", "60"], result.rate)
    assert replay.present_value == result.residual


def test_irr_abstains_when_undefined_or_ambiguous():
    assert internal_rate(["10", "10"]).code == "irr_undefined"
    assert internal_rate(["0", "0"]).code == "irr_undefined"
    assert internal_rate(["-100", "300", "-200"]).code == "irr_ambiguous"


def test_sensitivity_recomputes_from_a_caller_shock_without_mutating_inputs():
    flows = ["-100", "60", "60"]
    result = sensitivity(
        cash_flows=flows,
        discount_rate="0.10",
        shocks=({"index": 1, "relative": "0.10"},),
    )
    assert flows == ["-100", "60", "60"]
    assert result.status == "computed"
    assert result.base_present_value == Decimal("4.13")
    assert result.cases[0].index == 1
    assert result.cases[0].relative == Decimal("0.10")
    assert result.cases[0].present_value == Decimal("9.59")
    assert result.market_data == "none"


def test_sensitivity_rejects_market_labels_and_mixed_shocks():
    with pytest.raises(FeasibilityError) as exc:
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": 1, "relative": "0.1", "market": "bengaluru"},),
        )
    assert exc.value.code == "invalid_shock"
    with pytest.raises(FeasibilityError):
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": 1, "absolute": "5", "relative": "0.1"},),
        )
    assert sensitivity(cash_flows=["-100", "60"], discount_rate="0.1", shocks=[]).code == "missing_shocks"


def test_money_uses_half_even_before_the_formula():
    result = worksheet(capex="1.005", opex="0", revenue="1.015")
    assert result.status == "computed"
    assert result.capex == Decimal("1.00")
    assert result.revenue == Decimal("1.02")
    assert result.margin == Decimal("0.02")
    assert result.market_data == "none"


def test_break_even_missing_input_abstains():
    result = break_even_units(fixed_cost=None, contribution_per_unit="1")
    assert result.status == "abstained"
    assert result.code == "missing_input"
    assert result.market_data == "none"
    assert "guaranteed return" in result.disclaimer


def test_break_even_zero_fixed_cost_is_zero_units():
    result = break_even_units(fixed_cost="0", contribution_per_unit="25")
    assert result.status == "computed"
    assert result.units == Decimal("0.0000")


def test_irr_abstains_when_the_root_is_outside_the_search_range():
    result = internal_rate(["-1", "100"])
    assert result.status == "abstained"
    assert result.code == "irr_not_in_range"
    assert result.market_data == "none"


def test_sensitivity_absolute_shock_replays_the_same_formula():
    flows = ["-100", "60", "60"]
    result = sensitivity(
        cash_flows=flows,
        discount_rate="0.10",
        shocks=({"index": 2, "absolute": "10"},),
    )
    assert flows == ["-100", "60", "60"]
    assert result.status == "computed"
    assert result.cases[0].absolute == Decimal("10.00")
    assert result.cases[0].relative is None
    assert result.market_data == "none"
    replay = net_present_value(["-100", "60", "70"], "0.10")
    assert result.cases[0].present_value == replay.present_value


def test_sensitivity_rejects_bounds_without_substituting_a_series():
    with pytest.raises(FeasibilityError) as exc:
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": 5, "absolute": "1"},),
        )
    assert exc.value.code == "invalid_shock"
    with pytest.raises(FeasibilityError) as exc:
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": True, "absolute": "1"},),
        )
    assert exc.value.code == "invalid_shock"
    with pytest.raises(FeasibilityError) as exc:
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": 1, "relative": "10.01"},),
        )
    assert exc.value.code == "invalid_shock"
    with pytest.raises(FeasibilityError) as exc:
        sensitivity(
            cash_flows=["-100", "60"],
            discount_rate="0.1",
            shocks=({"index": 1, "absolute": "1"},) * (feasibility.MAX_SHOCKS + 1),
        )
    assert exc.value.code == "shock_limit"


def test_cash_flows_reject_a_bare_string_or_bytes():
    with pytest.raises(FeasibilityError) as exc:
        net_present_value("100,60", "0.1")
    assert exc.value.code == "invalid_cash_flows"
    with pytest.raises(FeasibilityError) as exc:
        net_present_value(b"100", "0.1")
    assert exc.value.code == "invalid_cash_flows"


def test_module_has_no_market_table_and_is_not_mounted():
    source = inspect.getsource(feasibility).lower()
    for banned in (
        "bengaluru",
        "bangalore",
        "hyderabad",
        "karnataka",
        "per_sqft",
        "asking_price",
        "default_irr",
        "wacc",
    ):
        assert banned not in source
    assert feasibility.MARKET_DATA == "none"
    assert "margin = revenue - capex - opex" in feasibility.FORMULAS
    main = Path(__file__).resolve().parents[1] / "app" / "main.py"
    assert "feasibility" not in main.read_text(encoding="utf-8")
