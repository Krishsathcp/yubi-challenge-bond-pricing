"""Explicit calendar identifiers for examples and weekends-only use."""

from datetime import date
from types import MappingProxyType

from bond_engine.calendars.holidays import HolidayCalendar
from bond_engine.models.exceptions import CalendarError

WEEKENDS_ONLY = HolidayCalendar("WEEKENDS_ONLY")


def _synthetic(calendar_id: str, days: tuple[tuple[int, int], ...]) -> HolidayCalendar:
    return HolidayCalendar(
        calendar_id,
        holidays=frozenset(
            date(year, month, day) for year in range(2023, 2034) for month, day in days
        ),
        valid_from=date(2023, 1, 1),
        valid_through=date(2033, 12, 31),
    )


CALENDARS = MappingProxyType(
    {
        "WEEKENDS_ONLY": WEEKENDS_ONLY,
        "SYNTH_INR": _synthetic("SYNTH_INR", ((1, 1), (1, 26), (8, 15), (10, 2))),
        "SYNTH_USD": _synthetic("SYNTH_USD", ((1, 1), (7, 4), (12, 25))),
        "SYNTH_EUR": _synthetic("SYNTH_EUR", ((1, 1), (5, 1), (12, 25), (12, 26))),
    }
)


def get_calendar(calendar_id: str) -> HolidayCalendar:
    """Return a named immutable calendar or fail on an unknown ID."""
    try:
        return CALENDARS[calendar_id]
    except KeyError as exc:
        raise CalendarError(
            "Unknown calendar identifier.", context={"calendar_id": calendar_id}
        ) from exc
