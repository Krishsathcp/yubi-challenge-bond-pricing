"""Contractual coupon periods on anchored Gregorian month grids."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from bond_engine.calendars import HolidayCalendar, get_calendar
from bond_engine.conventions import ReferencePeriod, add_months, year_fraction
from bond_engine.models.bonds import BondSpec, FloatingRateBond, ZeroCouponBond
from bond_engine.models.enums import CouponFrequency, StubConvention
from bond_engine.models.exceptions import CalendarError, InvalidBondTermsError

CalendarLookup = Callable[[str], HolidayCalendar]
_FRONT_STUBS = (StubConvention.SHORT_FRONT, StubConvention.LONG_FRONT)
_LONG_STUBS = (StubConvention.LONG_FRONT, StubConvention.LONG_BACK)


@dataclass(frozen=True, slots=True)
class CouponPeriod:
    sequence: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    reference_periods: tuple[ReferencePeriod, ...]
    frequency: CouponFrequency
    year_fraction: Decimal
    stub: StubConvention
    payment_calendar_id: str
    fixing_calendar_id: str | None = None
    reset_date: date | None = None
    fixing_date: date | None = None
    projection_end: date | None = None

    @property
    def is_regular(self) -> bool:
        return self.stub is StubConvention.NONE


@dataclass(frozen=True, slots=True)
class CouponSchedule:
    bond_id: str
    accrual_anchor: date
    maturity_date: date
    redemption_payment_date: date
    periods: tuple[CouponPeriod, ...]


def _contractual_grid(
    bond: BondSpec, start: date
) -> list[tuple[date, date, tuple[ReferencePeriod, ...], StubConvention]]:
    """Walk from the regular edge to the stub edge, then return chronological periods."""
    front = bond.stub_convention in _FRONT_STUBS
    anchor, limit = (bond.maturity_date, start) if front else (start, bond.maturity_date)
    step = (12 // bond.coupon_frequency.periods_per_year) * (-1 if front else 1)
    periods = []
    previous = anchor
    index = 1
    while previous != limit:
        grid_date = add_months(anchor, index * step, preserve_end_of_month=bond.end_of_month)
        boundary = max(grid_date, limit) if front else min(grid_date, limit)
        ref = ReferencePeriod(*sorted((previous, grid_date)))
        stub = StubConvention.NONE
        left, right = sorted((previous, boundary))
        references = (ref,)
        if grid_date != boundary:
            stub = bond.stub_convention
            if stub is StubConvention.NONE:
                raise InvalidBondTermsError("Schedule has a partial period but declares NONE.")
            if stub in _LONG_STUBS:
                if not periods:
                    raise InvalidBondTermsError(
                        "Long stub requires an adjacent full coupon period."
                    )
                neighbor_start, neighbor_end, neighbor_refs, _ = periods.pop()
                if front:
                    right = neighbor_end
                    references += neighbor_refs
                else:
                    left = neighbor_start
                    references = neighbor_refs + references
        periods.append((left, right, references, stub))
        previous = boundary
        index += 1
    if periods[-1][3] is not bond.stub_convention:
        raise InvalidBondTermsError("Declared stub has no partial period on the contractual grid.")
    if front:
        periods.reverse()
    if bond.first_coupon_date is not None and bond.first_coupon_date != periods[0][1]:
        raise InvalidBondTermsError(
            "Explicit first_coupon_date disagrees with the contractual grid."
        )
    if bond.penultimate_coupon_date is not None and (
        len(periods) < 2 or bond.penultimate_coupon_date != periods[-1][0]
    ):
        raise InvalidBondTermsError(
            "Explicit penultimate_coupon_date disagrees with the contractual grid."
        )
    return periods


def generate_coupon_schedule(
    bond: BondSpec, *, calendar_lookup: CalendarLookup = get_calendar
) -> CouponSchedule:
    """Build unadjusted accruals and independently roll payment and reset dates."""
    payment_calendar = calendar_lookup(bond.calendar_id)
    maturity_payment = payment_calendar.adjust(bond.maturity_date, bond.business_day)
    start = bond.dated_date or bond.issue_date
    if isinstance(bond, ZeroCouponBond):
        return CouponSchedule(bond.bond_id, start, bond.maturity_date, maturity_payment, ())
    fixing_calendar = (
        calendar_lookup(bond.fixing_calendar_id) if isinstance(bond, FloatingRateBond) else None
    )
    periods = []
    for sequence, (left, right, references, stub) in enumerate(_contractual_grid(bond, start), 1):
        reset = fixing = projection_end = None
        if isinstance(bond, FloatingRateBond) and fixing_calendar is not None:
            reset = fixing_calendar.adjust(left, bond.reset_convention)
            projection_end = fixing_calendar.adjust(right, bond.reset_convention)
            if not fixing_calendar.is_business_day(reset) or not fixing_calendar.is_business_day(
                projection_end
            ):
                raise CalendarError(
                    "FRN reset and projection end must be fixing-calendar business days."
                )
            if reset >= projection_end:
                raise InvalidBondTermsError(
                    "Adjusted FRN projection interval must be strictly positive."
                )
            fixing = fixing_calendar.advance(reset, -bond.fixing_lag)
        periods.append(
            CouponPeriod(
                sequence,
                left,
                right,
                payment_calendar.adjust(right, bond.business_day),
                references,
                bond.coupon_frequency,
                year_fraction(
                    left,
                    right,
                    bond.day_count,
                    reference_periods=references,
                    coupon_frequency=bond.coupon_frequency,
                    end_of_month=bond.end_of_month,
                ),
                stub,
                bond.calendar_id,
                fixing_calendar.calendar_id if fixing_calendar else None,
                reset,
                fixing,
                projection_end,
            )
        )
    return CouponSchedule(bond.bond_id, start, bond.maturity_date, maturity_payment, tuple(periods))
