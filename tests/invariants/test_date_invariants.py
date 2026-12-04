from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bond_engine.calendars import WEEKENDS_ONLY
from bond_engine.conventions import ReferencePeriod, add_months, is_end_of_month, year_fraction
from bond_engine.models.enums import BusinessDayConvention as BDC
from bond_engine.models.enums import CouponFrequency
from bond_engine.models.enums import DayCountConvention as DC

pytestmark = pytest.mark.invariants
_DATES = st.dates(min_value=date(1901, 1, 1), max_value=date(2099, 12, 31))
_ICMA_START, _ICMA_END = date(2024, 1, 15), date(2025, 1, 15)


@given(_DATES, _DATES, _DATES, st.sampled_from((DC.ACT_360, DC.ACT_365F, DC.ACT_ACT_ISDA)))
def test_actual_conventions_additivity(first, second, third, convention):
    start, split, end = sorted((first, second, third))
    whole = year_fraction(start, end, convention)
    pieces = year_fraction(start, split, convention) + year_fraction(split, end, convention)
    assert abs(whole - pieces) <= Decimal("1e-24")


@given(st.dates(min_value=_ICMA_START, max_value=_ICMA_END))
def test_icma_additivity_with_same_partition(split):
    middle = date(2024, 7, 15)
    kwargs = {
        "reference_periods": (
            ReferencePeriod(_ICMA_START, middle),
            ReferencePeriod(middle, _ICMA_END),
        ),
        "coupon_frequency": CouponFrequency.SEMIANNUAL,
    }
    parts = year_fraction(_ICMA_START, split, DC.ACT_ACT_ICMA, **kwargs) + year_fraction(
        split, _ICMA_END, DC.ACT_ACT_ICMA, **kwargs
    )
    assert abs(parts - Decimal(1)) <= Decimal("1e-27")


@given(_DATES, st.sampled_from(list(BDC)))
def test_adjustment_properties(value, convention):
    adjusted = WEEKENDS_ONLY.adjust(value, convention)
    assert WEEKENDS_ONLY.adjust(adjusted, convention) == adjusted
    if convention is not BDC.UNADJUSTED:
        assert WEEKENDS_ONLY.is_business_day(adjusted)
    if convention is BDC.FOLLOWING:
        assert adjusted >= value
    if convention is BDC.PRECEDING:
        assert adjusted <= value


@given(_DATES, st.integers(min_value=-120, max_value=120))
def test_end_of_month_preservation(value, offset):
    from bond_engine.conventions import last_calendar_day

    anchor = last_calendar_day(value.year, value.month)
    shifted = add_months(anchor, offset, preserve_end_of_month=True)
    assert is_end_of_month(shifted)
    assert add_months(shifted, -offset, preserve_end_of_month=True) == anchor
