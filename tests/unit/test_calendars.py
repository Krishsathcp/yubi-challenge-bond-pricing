from dataclasses import FrozenInstanceError
from datetime import date, timedelta

import pytest

from bond_engine.calendars import (
    CALENDARS,
    HolidayCalendar,
    calculate_settlement_date,
    get_calendar,
)
from bond_engine.models.enums import BusinessDayConvention as BDC
from bond_engine.models.exceptions import CalendarError, InvalidDateRangeError

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "convention,expected",
    [
        (BDC.UNADJUSTED, date(2024, 8, 31)),
        (BDC.FOLLOWING, date(2024, 9, 4)),
        (BDC.MODIFIED_FOLLOWING, date(2024, 8, 30)),
        (BDC.PRECEDING, date(2024, 8, 30)),
        (BDC.MODIFIED_PRECEDING, date(2024, 8, 30)),
    ],
)
def test_roll_across_weekend_and_consecutive_holidays(convention, expected):
    calendar = HolidayCalendar("example", holidays={date(2024, 9, 2), date(2024, 9, 3)})
    assert calendar.adjust(date(2024, 8, 31), convention) == expected
    assert calendar.last_business_day(2024, 8) == date(2024, 8, 30)
    assert not calendar.is_holiday(date(2024, 8, 31))
    assert calendar.is_holiday(date(2024, 9, 2))


def test_modified_preceding_month_crossing_with_friday_saturday_weekend():
    calendar = HolidayCalendar("custom", weekend={4, 5})
    assert calendar.adjust(date(2024, 6, 1), BDC.PRECEDING) == date(2024, 5, 30)
    assert calendar.adjust(date(2024, 6, 1), BDC.MODIFIED_PRECEDING) == date(2024, 6, 2)


@pytest.mark.parametrize(
    "start,lag,expected",
    [
        (date(2026, 12, 31), 0, date(2026, 12, 31)),
        (date(2026, 12, 31), 1, date(2027, 1, 4)),
        (date(2026, 12, 31), 2, date(2027, 1, 5)),
        (date(2027, 1, 2), 0, date(2027, 1, 4)),
        (date(2027, 1, 2), 1, date(2027, 1, 4)),
        (date(2024, 2, 28), 1, date(2024, 2, 29)),
    ],
)
def test_settlement_rolls_year_end_and_leap_day(start, lag, expected):
    assert calculate_settlement_date(start, lag, get_calendar("SYNTH_EUR")) == expected


def test_backward_advance_and_negative_settlement_rejection():
    calendar = get_calendar("SYNTH_USD")
    assert calendar.advance(date(2027, 1, 4), -2) == date(2026, 12, 30)
    with pytest.raises(InvalidDateRangeError):
        calculate_settlement_date(date(2027, 1, 4), -1, calendar)


def test_registry_and_calendar_immutability():
    source = {date(2024, 11, 11)}
    calendar = HolidayCalendar("custom", holidays=source)
    source.clear()
    assert calendar.is_holiday(date(2024, 11, 11))
    with pytest.raises(FrozenInstanceError):
        calendar.calendar_id = "changed"
    with pytest.raises(TypeError):
        CALENDARS["changed"] = calendar
    with pytest.raises(CalendarError, match="Unknown calendar"):
        get_calendar("TARGET")


def test_coverage_and_date_overflow():
    finite_calendar = get_calendar("SYNTH_EUR")
    with pytest.raises(CalendarError, match="coverage"):
        finite_calendar.is_business_day(date(2022, 12, 31))
    with pytest.raises(CalendarError, match="coverage"):
        finite_calendar.adjust(date(2033, 12, 31), BDC.FOLLOWING)
    assert finite_calendar.adjust(date.min, BDC.UNADJUSTED) == date.min
    calendar = get_calendar("WEEKENDS_ONLY")
    for start, offset in [(date.min, -1), (date.max, 1), (date(2024, 1, 1), 10**12)]:
        with pytest.raises(CalendarError, match="range"):
            calendar.advance(start, offset)


def test_pathological_calendar_has_bounded_search():
    with pytest.raises(CalendarError, match="non-weekend"):
        HolidayCalendar("all weekends", weekend=set(range(7)))
    start = date(2024, 1, 1)
    end = date(2024, 1, 31)
    calendar = HolidayCalendar(
        "closed month",
        holidays={start + timedelta(days=n) for n in range(31)},
        valid_from=start,
        valid_through=end,
    )
    with pytest.raises(CalendarError, match="coverage"):
        calendar.last_business_day(2024, 1)
