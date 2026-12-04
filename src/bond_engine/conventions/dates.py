"""Gregorian calendar arithmetic for contractual, unadjusted dates."""

from calendar import isleap, monthrange
from datetime import date

from bond_engine.models.exceptions import InvalidDateRangeError


def is_leap_year(year: int) -> bool:
    """Return whether a representable Gregorian year has 366 days."""
    days_in_month(year, 1)
    return isleap(year)


def days_in_month(year: int, month: int) -> int:
    """Return the day count of a Gregorian calendar month."""
    if not date.min.year <= year <= date.max.year or not 1 <= month <= 12:
        raise InvalidDateRangeError("Year or month is outside the Gregorian date range.")
    return monthrange(year, month)[1]


def last_calendar_day(year: int, month: int) -> date:
    """Return the last calendar date of a month, regardless of holidays."""
    return date(year, month, days_in_month(year, month))


def is_end_of_month(value: date) -> bool:
    return value.day == days_in_month(value.year, value.month)


def add_months(anchor: date, months: int, *, preserve_end_of_month: bool = False) -> date:
    """Shift directly from an anchor, clipping its day if the target month is shorter."""
    if type(months) is not int:
        raise InvalidDateRangeError("Month offset must be an integer.")
    year, month_index = divmod(anchor.year * 12 + anchor.month - 1 + months, 12)
    month = month_index + 1
    last = days_in_month(year, month)
    day = last if preserve_end_of_month and is_end_of_month(anchor) else min(anchor.day, last)
    return date(year, month, day)


def calendar_days(start: date, end: date) -> int:
    """Return signed elapsed calendar days, measured from start to end."""
    return end.toordinal() - start.toordinal()
