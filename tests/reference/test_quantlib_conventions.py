"""Differential checks using the matching QuantLib 1.44 convention semantics."""

from datetime import date
from decimal import Decimal
from itertools import pairwise

import pytest

from bond_engine.calendars import HolidayCalendar
from bond_engine.conventions import ReferencePeriod, year_fraction
from bond_engine.models.enums import BusinessDayConvention as BDC
from bond_engine.models.enums import CouponFrequency
from bond_engine.models.enums import DayCountConvention as DC

ql = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference
TOLERANCE = Decimal("1e-14")


def qdate(value):
    return ql.Date(value.day, value.month, value.year)


@pytest.mark.parametrize(
    "convention,oracle,eom",
    [
        (DC.ACT_360, ql.Actual360(False), False),
        (DC.ACT_365F, ql.Actual365Fixed(ql.Actual365Fixed.Standard), False),
        (DC.ACT_ACT_ISDA, ql.ActualActual(ql.ActualActual.ISDA), False),
        (DC.THIRTY_U_360, ql.Thirty360(ql.Thirty360.USA), True),
        (DC.THIRTY_U_360, ql.Thirty360(ql.Thirty360.BondBasis), False),
        (DC.THIRTY_E_360, ql.Thirty360(ql.Thirty360.European), False),
    ],
)
@pytest.mark.parametrize(
    "start,end",
    [
        (date(2023, 12, 31), date(2025, 1, 2)),
        (date(2023, 2, 28), date(2024, 2, 29)),
        (date(2024, 2, 29), date(2024, 3, 31)),
        (date(2024, 2, 28), date(2024, 3, 31)),
        (date(2024, 1, 29), date(2024, 3, 31)),
        (date(2024, 1, 31), date(2024, 2, 29)),
        (date(2024, 2, 29), date(2024, 2, 29)),
    ],
)
def test_day_count_matches_quantlib(convention, oracle, eom, start, end):
    expected = Decimal(str(oracle.yearFraction(qdate(start), qdate(end))))
    actual = year_fraction(start, end, convention, end_of_month=eom)
    assert abs(actual - expected) <= TOLERANCE


@pytest.mark.parametrize(
    "contract_dates,regular,reference_dates,accrual_index",
    [
        (("2024-01-15", "2024-07-15", "2025-01-15"), (True, True), ("2024-01-15", "2024-07-15"), 0),
        (
            ("2024-04-15", "2024-07-15", "2025-01-15"),
            (False, True),
            ("2024-01-15", "2024-07-15"),
            0,
        ),
        (
            ("2024-04-15", "2025-01-15", "2025-07-15"),
            (False, True),
            ("2024-01-15", "2024-07-15", "2025-01-15"),
            0,
        ),
        (
            ("2024-01-15", "2024-07-15", "2024-10-15"),
            (True, False),
            ("2024-07-15", "2025-01-15"),
            1,
        ),
        (
            ("2023-07-15", "2024-01-15", "2024-10-15"),
            (True, False),
            ("2024-01-15", "2024-07-15", "2025-01-15"),
            1,
        ),
    ],
)
def test_schedule_aware_isma_matches_explicit_icma(
    contract_dates, regular, reference_dates, accrual_index
):
    dates = [date.fromisoformat(value) for value in contract_dates]
    reference_boundaries = [date.fromisoformat(value) for value in reference_dates]
    periods = tuple(ReferencePeriod(start, end) for start, end in pairwise(reference_boundaries))
    schedule = ql.Schedule(
        [qdate(value) for value in dates],
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.Period(6, ql.Months),
        ql.DateGeneration.Forward,
        False,
        list(regular),
    )
    oracle = ql.ActualActual(ql.ActualActual.ISMA, schedule)
    start, end = dates[accrual_index : accrual_index + 2]
    actual = year_fraction(
        start,
        end,
        DC.ACT_ACT_ICMA,
        reference_periods=periods,
        coupon_frequency=CouponFrequency.SEMIANNUAL,
    )
    assert abs(actual - Decimal(str(oracle.yearFraction(qdate(start), qdate(end))))) <= TOLERANCE


@pytest.fixture
def matching_calendars():
    holidays = frozenset({date(2024, 9, 1), date(2024, 9, 2), date(2025, 1, 1)})
    custom = HolidayCalendar("reference", weekend=frozenset({4, 5}), holidays=holidays)
    oracle = ql.BespokeCalendar("reference")
    oracle.addWeekend(ql.Friday)
    oracle.addWeekend(ql.Saturday)
    for holiday in sorted(holidays):
        oracle.addHoliday(qdate(holiday))
    return custom, oracle


@pytest.mark.parametrize(
    "convention,ql_convention",
    [
        (BDC.UNADJUSTED, ql.Unadjusted),
        (BDC.FOLLOWING, ql.Following),
        (BDC.MODIFIED_FOLLOWING, ql.ModifiedFollowing),
        (BDC.PRECEDING, ql.Preceding),
        (BDC.MODIFIED_PRECEDING, ql.ModifiedPreceding),
    ],
)
@pytest.mark.parametrize("value", [date(2024, 8, 31), date(2024, 6, 1), date(2025, 1, 1)])
def test_business_day_adjustments_match_equivalent_bespoke_calendar(
    matching_calendars,
    convention,
    ql_convention,
    value,
):
    custom, oracle = matching_calendars
    assert qdate(custom.adjust(value, convention)) == oracle.adjust(qdate(value), ql_convention)


@pytest.mark.parametrize("offset", [-3, -1, 0, 1, 3])
def test_advancement_matches_equivalent_bespoke_calendar(matching_calendars, offset):
    custom, oracle = matching_calendars
    value = date(2024, 8, 31)
    assert qdate(custom.advance(value, offset)) == oracle.advance(
        qdate(value), offset, ql.Days, ql.Following
    )
