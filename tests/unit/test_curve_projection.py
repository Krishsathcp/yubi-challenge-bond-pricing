from datetime import date
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext

import pytest

from bond_engine.market_data import (
    InterestRateCurve,
    ProjectionCurveBinding,
    discount_factor,
    project_reference_rate,
)
from bond_engine.models.exceptions import (
    InvalidDateRangeError,
    InvalidMarketDataError,
    NumericalDomainError,
    UnsupportedInterpolationError,
)

pytestmark = pytest.mark.unit


def _curve(**changes):
    defaults = dict(
        curve_id="TEST",
        currency="USD",
        as_of_date="2021-01-01",
        value_type="DISCOUNT_FACTOR",
        day_count="ACT/365F",
        compounding="CONTINUOUS",
        interpolation="LOG_LINEAR_DF",
        extrapolation="NONE",
        nodes=[{"node_date": "2023-01-01", "value": "0.81"}],
    )
    return InterestRateCurve(**(defaults | changes))


def test_log_linear_implicit_anchor_exact_node_and_flat_zero():
    curve = _curve(extrapolation="FLAT_ZERO")
    assert discount_factor(curve, date(2021, 1, 1)) == 1
    assert discount_factor(curve, date(2023, 1, 1)) == Decimal("0.81")
    assert discount_factor(curve, date(2022, 1, 1)) == Decimal("0.9")
    assert abs(discount_factor(curve, date(2024, 1, 1)) - Decimal("0.729")) < Decimal("1e-26")
    with pytest.raises(InvalidDateRangeError):
        discount_factor(curve, date(2020, 12, 31))
    with pytest.raises(UnsupportedInterpolationError):
        discount_factor(_curve(), date(2024, 1, 1))


@pytest.mark.parametrize(
    "compounding,frequency,rate,expected",
    [
        ("SIMPLE", None, "0.25", "0.8"),
        ("SIMPLE", None, "-0.2", "1.25"),
        ("PERIODIC", 2, "0.5", "0.64"),
        ("CONTINUOUS", None, "0", "1"),
    ],
)
def test_zero_rate_conversion_and_replay(compounding, frequency, rate, expected):
    curve = _curve(
        value_type="ZERO_RATE",
        interpolation="LINEAR_ZERO",
        compounding=compounding,
        compounding_frequency=frequency,
        nodes=[{"node_date": "2022-01-01", "value": rate}],
    )
    with localcontext(prec=2, rounding=ROUND_DOWN) as hostile:
        hostile.traps[Inexact] = True
        actual = discount_factor(curve, date(2022, 1, 1))
    assert abs(actual - Decimal(expected)) < Decimal("1e-26")


def test_linear_zero_interpolation_and_pre_first_policy():
    curve = _curve(
        value_type="ZERO_RATE",
        interpolation="LINEAR_ZERO",
        compounding="SIMPLE",
        nodes=[
            {"node_date": "2022-01-01", "value": "0.01"},
            {"node_date": "2024-01-01", "value": "0.03"},
        ],
    )
    assert discount_factor(curve, date(2023, 1, 1)) == Decimal(1) / Decimal("1.04")
    with pytest.raises(UnsupportedInterpolationError):
        discount_factor(curve, date(2021, 6, 1))
    flat = InterestRateCurve.model_validate(curve.model_dump() | {"extrapolation": "FLAT_ZERO"})
    assert discount_factor(flat, date(2021, 6, 1)) < 1
    linear = InterestRateCurve.model_validate(curve.model_dump() | {"extrapolation": "LINEAR_ZERO"})
    assert discount_factor(linear, date(2025, 1, 1)) < discount_factor(flat, date(2025, 1, 1))


@pytest.mark.parametrize(
    "compounding,frequency,rate,error",
    [
        ("SIMPLE", None, "-1", NumericalDomainError),
        ("PERIODIC", 2, "-2", NumericalDomainError),
        ("PERIODIC", None, "0.1", InvalidMarketDataError),
    ],
)
def test_invalid_compounding_domain_is_explicit(compounding, frequency, rate, error):
    curve = _curve(
        value_type="ZERO_RATE",
        interpolation="LINEAR_ZERO",
        compounding=compounding,
        compounding_frequency=frequency,
        nodes=[{"node_date": "2022-01-01", "value": rate}],
    )
    with pytest.raises(error):
        discount_factor(curve, date(2022, 1, 1))


def test_projected_forward_uses_index_basis_and_exact_node_ratio():
    start, end = date(2021, 1, 1), date(2022, 1, 1)
    curve = _curve(nodes=[{"node_date": end, "value": "0.8"}])
    binding = ProjectionCurveBinding(index_name="TEST", curve=curve, index_day_count="ACT/360")
    assert abs(project_reference_rate(binding, start, end) - Decimal(90) / Decimal(365)) < Decimal(
        "1e-26"
    )
    with pytest.raises(InvalidMarketDataError, match="index basis"):
        project_reference_rate(ProjectionCurveBinding(index_name="TEST", curve=curve), start, end)


def test_forward_quotes_are_start_dated_and_tenor_specific():
    curve = _curve(
        value_type="FORWARD_RATE",
        interpolation="PIECEWISE_CONSTANT_FORWARD",
        compounding="SIMPLE",
        forward_tenor_months=3,
        nodes=[
            {"node_date": "2021-01-01", "value": "-0.01"},
            {"node_date": "2021-04-01", "value": "0.02"},
        ],
    )
    binding = ProjectionCurveBinding(index_name="TEST", curve=curve, index_day_count="ACT/360")
    assert project_reference_rate(binding, date(2021, 3, 1), date(2021, 6, 1)) == Decimal("-0.01")
    assert project_reference_rate(binding, date(2021, 4, 1), date(2021, 7, 1)) == Decimal("0.02")
    with pytest.raises(InvalidMarketDataError, match="tenor"):
        project_reference_rate(binding, date(2021, 4, 1), date(2021, 8, 1))
    with pytest.raises(UnsupportedInterpolationError, match="outside"):
        project_reference_rate(binding, date(2021, 5, 1), date(2021, 8, 1))
    with pytest.raises(UnsupportedInterpolationError):
        discount_factor(curve, date(2021, 4, 1))
