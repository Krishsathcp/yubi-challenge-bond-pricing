from datetime import date
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext

import pytest

from bond_engine.conventions import (
    ReferencePeriod,
    add_months,
    calendar_days,
    days_in_month,
    is_end_of_month,
    is_leap_year,
    last_calendar_day,
    year_fraction,
)
from bond_engine.models.enums import CouponFrequency
from bond_engine.models.enums import DayCountConvention as DC
from bond_engine.models.exceptions import InvalidDateRangeError, UnsupportedConventionError

pytestmark = pytest.mark.unit


def test_gregorian_dates_and_contractual_anchors():
    assert not is_leap_year(1900)
    assert is_leap_year(2000)
    assert days_in_month(2023, 2) == 28
    february = last_calendar_day(2024, 2)
    assert february == date(2024, 2, 29)
    assert add_months(february, -3, preserve_end_of_month=True) == date(2023, 11, 30)
    assert add_months(february, 1) == date(2024, 3, 29)
    assert add_months(february, 1, preserve_end_of_month=True) == date(2024, 3, 31)
    assert is_end_of_month(add_months(february, -12, preserve_end_of_month=True))
    anchor = date(2024, 1, 31)
    assert add_months(anchor, 1) == february
    assert add_months(anchor, 2) == date(2024, 3, 31)
    assert calendar_days(date(2025, 1, 1), date(2024, 12, 31)) == -1


@pytest.mark.parametrize("anchor,offset", [(date.min, -1), (date.max, 1)])
def test_month_shift_overflow(anchor, offset):
    with pytest.raises(InvalidDateRangeError):
        add_months(anchor, offset)


@pytest.mark.parametrize(
    "convention,start,end,expected",
    [
        (DC.ACT_360, date(2024, 2, 28), date(2024, 3, 2), "0.008333333333333333333333333333"),
        (DC.ACT_360, date(2023, 1, 1), date(2024, 1, 1), "1.013888888888888888888888889"),
        (DC.ACT_365F, date(2024, 2, 29), date(2025, 2, 28), "1"),
        (DC.ACT_365F, date(2023, 1, 1), date(2025, 1, 1), "2.002739726027397260273972603"),
        (DC.ACT_ACT_ISDA, date(2024, 1, 1), date(2024, 7, 2), "0.5"),
        (DC.ACT_ACT_ISDA, date(2023, 12, 31), date(2025, 1, 2), "1.005479452054794520547945205"),
        (DC.ACT_ACT_ISDA, date(2024, 12, 31), date(2025, 1, 1), "0.002732240437158469945355191257"),
        (DC.ACT_ACT_ISDA, date(9998, 1, 1), date(9999, 1, 1), "1"),
        (DC.THIRTY_U_360, date(2024, 1, 31), date(2024, 7, 31), "0.5"),
        (DC.THIRTY_E_360, date(2024, 1, 29), date(2024, 7, 31), "0.5027777777777777777777777778"),
    ],
)
def test_hand_calculated_year_fractions(convention, start, end, expected):
    assert year_fraction(start, end, convention) == Decimal(expected)


@pytest.mark.parametrize("convention", list(DC))
def test_zero_and_reversed_intervals(convention):
    start, end = date(2024, 1, 15), date(2024, 7, 15)
    kwargs = {
        "reference_periods": (ReferencePeriod(start, end),),
        "coupon_frequency": CouponFrequency.SEMIANNUAL,
    }
    assert year_fraction(start, start, convention, **kwargs) == 0
    with pytest.raises(InvalidDateRangeError):
        year_fraction(end, start, convention, **kwargs)


def test_us_february_rule_and_adjustment_order():
    start, end = date(2024, 2, 29), date(2024, 8, 31)
    assert year_fraction(start, end, DC.THIRTY_U_360, end_of_month=True) == Decimal("0.5")
    assert year_fraction(start, end, DC.THIRTY_U_360) == Decimal("0.5055555555555555555555555556")
    assert year_fraction(start, end, DC.THIRTY_E_360) == Decimal("0.5027777777777777777777777778")
    assert year_fraction(start, date(2025, 2, 28), DC.THIRTY_U_360, end_of_month=True) == 1


JAN, JUL, NEXT = date(2024, 1, 15), date(2024, 7, 15), date(2025, 1, 15)
PARTITION = (ReferencePeriod(JAN, JUL), ReferencePeriod(JUL, NEXT))


@pytest.mark.parametrize(
    "start,end,expected",
    [
        (JAN, JUL, "0.5"),
        (date(2024, 4, 15), JUL, "0.25"),  # 91/364, short first
        (date(2024, 4, 15), NEXT, "0.75"),  # 91/364 + 184/368, long first
        (JUL, date(2024, 10, 15), "0.25"),  # 92/368, short final
        (JAN, date(2024, 10, 15), "0.75"),  # 182/364 + 92/368, long final
    ],
)
def test_icma_regular_and_stub_examples(start, end, expected):
    assert year_fraction(
        start,
        end,
        DC.ACT_ACT_ICMA,
        reference_periods=PARTITION,
        coupon_frequency=CouponFrequency.SEMIANNUAL,
    ) == Decimal(expected)


@pytest.mark.parametrize(
    "periods",
    [
        (),
        PARTITION[:1],
        PARTITION[::-1],
        (PARTITION[0], PARTITION[0]),
        (PARTITION[0], ReferencePeriod(date(2024, 8, 15), date(2025, 2, 15))),
        (ReferencePeriod(JAN, NEXT),),
    ],
)
def test_icma_rejects_missing_coverage_gap_overlap_order_and_wrong_tenor(periods):
    with pytest.raises(InvalidDateRangeError):
        year_fraction(
            JAN,
            NEXT,
            DC.ACT_ACT_ICMA,
            reference_periods=periods,
            coupon_frequency=CouponFrequency.SEMIANNUAL,
        )


@pytest.mark.parametrize("frequency", [None, CouponFrequency.ZERO])
def test_icma_rejects_invalid_frequency(frequency):
    with pytest.raises(UnsupportedConventionError):
        year_fraction(
            JAN, NEXT, DC.ACT_ACT_ICMA, reference_periods=PARTITION, coupon_frequency=frequency
        )


def test_year_fraction_replay_under_hostile_decimal_context():
    with localcontext(prec=2, rounding=ROUND_DOWN, Emin=-1, Emax=1) as context:
        context.traps[Inexact] = True
        assert year_fraction(JAN, JUL, DC.ACT_365F) == Decimal("0.4986301369863013698630136986")


def test_unknown_day_count_fails():
    with pytest.raises(UnsupportedConventionError):
        year_fraction(JAN, JUL, "ACT/364")
