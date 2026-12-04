"""Immutable holiday calendars and business-day adjustment."""

from dataclasses import dataclass
from datetime import date

from bond_engine.conventions.dates import last_calendar_day
from bond_engine.models.enums import BusinessDayConvention
from bond_engine.models.exceptions import (
    CalendarError,
    InvalidDateRangeError,
    UnsupportedConventionError,
)


@dataclass(frozen=True, slots=True)
class HolidayCalendar:
    """Weekend weekdays (Monday=0) and explicit holidays within inclusive coverage."""

    calendar_id: str
    weekend: frozenset[int] = frozenset({5, 6})
    holidays: frozenset[date] = frozenset()
    valid_from: date = date.min
    valid_through: date = date.max

    def __post_init__(self) -> None:
        weekend = frozenset(self.weekend)
        holidays = frozenset(self.holidays)
        if not isinstance(self.calendar_id, str) or not self.calendar_id.strip():
            raise CalendarError("Calendar identifier must be nonempty.")
        if any(type(day) is not int or not 0 <= day <= 6 for day in weekend):
            raise CalendarError("Weekend weekdays must be integers from 0 to 6.")
        if len(weekend) == 7:
            raise CalendarError("A calendar must have at least one non-weekend weekday.")
        if (
            type(self.valid_from) is not date
            or type(self.valid_through) is not date
            or self.valid_from > self.valid_through
        ):
            raise CalendarError("Calendar coverage must be an ordered range of dates.")
        if any(
            type(day) is not date or not self.valid_from <= day <= self.valid_through
            for day in holidays
        ):
            raise CalendarError("Every holiday must be a date inside calendar coverage.")
        object.__setattr__(self, "weekend", weekend)
        object.__setattr__(self, "holidays", holidays)

    def _check_coverage(self, value: date) -> None:
        if type(value) is not date or not self.valid_from <= value <= self.valid_through:
            raise CalendarError(
                "Date outside calendar coverage or not a calendar date.",
                context={"calendar_id": self.calendar_id, "date": value},
            )

    def is_holiday(self, value: date) -> bool:
        """Return whether the date is explicitly listed as a holiday."""
        self._check_coverage(value)
        return value in self.holidays

    def is_business_day(self, value: date) -> bool:
        return not self.is_holiday(value) and value.weekday() not in self.weekend

    def _advance(self, value: date, count: int, direction: int) -> date:
        ordinal = value.toordinal()
        limit = (self.valid_through if direction > 0 else self.valid_from).toordinal()
        while count and ordinal != limit:
            ordinal += direction
            value = date.fromordinal(ordinal)
            if self.is_business_day(value):
                count -= 1
        if count:
            raise CalendarError(
                "Business-day search exhausted calendar coverage or the Gregorian date range.",
                context={"calendar_id": self.calendar_id, "boundary": value},
            )
        return value

    def advance(self, value: date, business_days: int) -> date:
        """Count business days strictly after/before the date. Zero applies Following."""
        self._check_coverage(value)
        if type(business_days) is not int:
            raise InvalidDateRangeError("Business-day offset must be an integer.")
        if not business_days:
            return self.adjust(value, BusinessDayConvention.FOLLOWING)
        direction = 1 if business_days > 0 else -1
        boundary = self.valid_through if direction > 0 else self.valid_from
        if abs(business_days) > abs((boundary - value).days):
            raise CalendarError("Business-day offset exceeds the available calendar range.")
        return self._advance(value, abs(business_days), direction)

    def adjust(self, value: date, convention: BusinessDayConvention) -> date:
        """Roll with the requested convention using this calendar's coverage."""
        if not isinstance(convention, BusinessDayConvention):
            raise UnsupportedConventionError("Expected a BusinessDayConvention.")
        if convention is BusinessDayConvention.UNADJUSTED or self.is_business_day(value):
            return value
        forward = convention in (
            BusinessDayConvention.FOLLOWING,
            BusinessDayConvention.MODIFIED_FOLLOWING,
        )
        direction = 1 if forward else -1
        adjusted = self._advance(value, 1, direction)
        if (adjusted.year, adjusted.month) != (value.year, value.month) and convention in (
            BusinessDayConvention.MODIFIED_FOLLOWING,
            BusinessDayConvention.MODIFIED_PRECEDING,
        ):
            return self._advance(value, 1, -direction)
        return adjusted

    def last_business_day(self, year: int, month: int) -> date:
        """Find the last business day in the specified month or raise CalendarError."""
        adjusted = self.adjust(last_calendar_day(year, month), BusinessDayConvention.PRECEDING)
        if (adjusted.year, adjusted.month) != (year, month):
            raise CalendarError("The requested month contains no business day.")
        return adjusted


def calculate_settlement_date(
    valuation_date: date, settlement_lag: int, calendar: HolidayCalendar
) -> date:
    """Derive settlement from an explicit calendar and nonnegative business-day lag."""
    if type(settlement_lag) is not int or settlement_lag < 0:
        raise InvalidDateRangeError("Settlement lag must be a nonnegative integer.")
    return calendar.advance(valuation_date, settlement_lag)
