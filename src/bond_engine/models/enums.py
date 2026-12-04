"""Explicit typed financial enumerations with stable serialized values."""

from __future__ import annotations

from enum import StrEnum


class BondType(StrEnum):
    """Supported bond instrument classifications."""

    FIXED_RATE = "FIXED_RATE"
    ZERO_COUPON = "ZERO_COUPON"
    FLOATING_RATE = "FLOATING_RATE"


class DayCountConvention(StrEnum):
    """Supported contractual day-count fraction conventions."""

    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"
    THIRTY_U_360 = "30U/360"
    THIRTY_E_360 = "30E/360"


class BusinessDayConvention(StrEnum):
    """Supported business-day date-adjustment conventions."""

    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"
    MODIFIED_PRECEDING = "MODIFIED_PRECEDING"


class CouponFrequency(StrEnum):
    """Contractual coupon or reset payment frequency."""

    ANNUAL = "ANNUAL"
    SEMIANNUAL = "SEMIANNUAL"
    QUARTERLY = "QUARTERLY"
    MONTHLY = "MONTHLY"
    ZERO = "ZERO"

    @property
    def periods_per_year(self) -> int:
        """Return integer payment periods per year (0 for ZERO)."""
        return _FREQUENCY_PERIODS[self]


_FREQUENCY_PERIODS: dict[CouponFrequency, int] = {
    CouponFrequency.ANNUAL: 1,
    CouponFrequency.SEMIANNUAL: 2,
    CouponFrequency.QUARTERLY: 4,
    CouponFrequency.MONTHLY: 12,
    CouponFrequency.ZERO: 0,
}


class StubConvention(StrEnum):
    """Irregular coupon stub period placement conventions."""

    NONE = "NONE"
    SHORT_FRONT = "SHORT_FRONT"
    LONG_FRONT = "LONG_FRONT"
    SHORT_BACK = "SHORT_BACK"
    LONG_BACK = "LONG_BACK"


class CompoundingConvention(StrEnum):
    """Interest-rate compounding conventions."""

    SIMPLE = "SIMPLE"
    PERIODIC = "PERIODIC"
    CONTINUOUS = "CONTINUOUS"


class InterpolationPolicy(StrEnum):
    """Curve interpolation policies."""

    LINEAR_ZERO = "LINEAR_ZERO"
    LOG_LINEAR_DF = "LOG_LINEAR_DF"
    PIECEWISE_CONSTANT_FORWARD = "PIECEWISE_CONSTANT_FORWARD"


class ExtrapolationPolicy(StrEnum):
    """Curve extrapolation policies beyond terminal node dates."""

    NONE = "NONE"
    FLAT_ZERO = "FLAT_ZERO"
    LINEAR_ZERO = "LINEAR_ZERO"


class CurveValueType(StrEnum):
    """Explicit representation of values stored on a yield/discount curve."""

    DISCOUNT_FACTOR = "DISCOUNT_FACTOR"
    ZERO_RATE = "ZERO_RATE"
    FORWARD_RATE = "FORWARD_RATE"


class RoundingMode(StrEnum):
    """Output rounding policies aligned with Python Decimal rounding."""

    HALF_UP = "HALF_UP"
    HALF_EVEN = "HALF_EVEN"


class DemandSourceType(StrEnum):
    """Provenance classification for price-demand observations."""

    OBSERVED = "observed"
    SIMULATED = "simulated"
    SYNTHETIC = "synthetic"
    ASSUMED = "assumed"
