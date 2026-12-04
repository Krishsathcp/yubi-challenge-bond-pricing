"""Deterministic year fractions over ordered, date-only intervals."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from bond_engine.conventions.dates import calendar_days, is_end_of_month, is_leap_year
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import CouponFrequency, DayCountConvention
from bond_engine.models.exceptions import InvalidDateRangeError, UnsupportedConventionError


@dataclass(frozen=True, slots=True)
class ReferencePeriod:
    """One unadjusted regular or notional ICMA reference coupon period."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if type(self.start) is not date or type(self.end) is not date or self.start >= self.end:
            raise InvalidDateRangeError("Reference period requires strictly increasing dates.")


def _actual_actual_isda(start: date, end: date) -> Fraction:
    start_basis = 366 if is_leap_year(start.year) else 365
    if start.year == end.year:
        return Fraction(calendar_days(start, end), start_basis)
    end_basis = 366 if is_leap_year(end.year) else 365
    return (
        Fraction(calendar_days(start, date(start.year + 1, 1, 1)), start_basis)
        + (end.year - start.year - 1)
        + Fraction(calendar_days(date(end.year, 1, 1), end), end_basis)
    )


def _actual_actual_icma(
    start: date,
    end: date,
    reference_periods: Sequence[ReferencePeriod],
    frequency: CouponFrequency | None,
) -> Fraction:
    if not isinstance(frequency, CouponFrequency) or frequency is CouponFrequency.ZERO:
        raise UnsupportedConventionError("ACT/ACT ICMA requires a periodic CouponFrequency.")
    periods = tuple(reference_periods)
    if not periods or any(not isinstance(period, ReferencePeriod) for period in periods):
        raise InvalidDateRangeError("ACT/ACT ICMA requires explicit ReferencePeriod entries.")
    payments = frequency.periods_per_year
    previous_end = periods[0].start
    fraction = Fraction(0)
    for period in periods:
        if period.start != previous_end:
            raise InvalidDateRangeError("ICMA reference periods must be ordered and contiguous.")
        month_span = (
            (period.end.year - period.start.year) * 12 + period.end.month - period.start.month
        )
        if month_span != 12 // payments:
            raise InvalidDateRangeError(
                "ICMA reference period length conflicts with coupon frequency."
            )
        overlap = calendar_days(max(start, period.start), min(end, period.end))
        if overlap > 0:
            fraction += Fraction(overlap, calendar_days(period.start, period.end) * payments)
        previous_end = period.end
    if start < periods[0].start or end > previous_end:
        raise InvalidDateRangeError(
            "ICMA reference periods must cover the complete accrual interval."
        )
    return fraction


def _thirty_360_days(start: date, end: date, *, european: bool, end_of_month: bool) -> int:
    first, last = start.day, end.day
    if european:
        first, last = min(first, 30), min(last, 30)
    else:
        if end_of_month and start.month == 2 and is_end_of_month(start):
            if end.month == 2 and is_end_of_month(end):
                last = 30
            first = 30
        if last == 31 and first >= 30:
            last = 30
        first = min(first, 30)
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + last - first


def year_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    *,
    reference_periods: Sequence[ReferencePeriod] = (),
    coupon_frequency: CouponFrequency | None = None,
    end_of_month: bool = False,
) -> Decimal:
    """Compute a 28-digit year fraction for [start, end), rejecting reversed intervals.

    ICMA requires explicit coupon metadata. The 30U/360 February adjustments
    apply when end_of_month is true. Equal dates return zero after validation.
    """
    if type(start) is not date or type(end) is not date or start > end:
        raise InvalidDateRangeError("Year fraction requires dates with start <= end.")
    if not isinstance(convention, DayCountConvention):
        raise UnsupportedConventionError("Expected a supported DayCountConvention.")
    if convention is DayCountConvention.ACT_ACT_ICMA:
        fraction = _actual_actual_icma(start, end, reference_periods, coupon_frequency)
    elif start == end:
        return Decimal(0)
    elif convention is DayCountConvention.ACT_ACT_ISDA:
        fraction = _actual_actual_isda(start, end)
    elif convention in (DayCountConvention.THIRTY_U_360, DayCountConvention.THIRTY_E_360):
        fraction = Fraction(
            _thirty_360_days(
                start,
                end,
                european=convention is DayCountConvention.THIRTY_E_360,
                end_of_month=end_of_month,
            ),
            360,
        )
    elif convention in (DayCountConvention.ACT_360, DayCountConvention.ACT_365F):
        denominator = 360 if convention is DayCountConvention.ACT_360 else 365
        fraction = Fraction(calendar_days(start, end), denominator)
    else:
        raise UnsupportedConventionError(f"Unsupported day-count convention {convention!r}.")
    return working_context().divide(Decimal(fraction.numerator), Decimal(fraction.denominator))
