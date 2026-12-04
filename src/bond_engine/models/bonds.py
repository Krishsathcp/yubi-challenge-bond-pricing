"""Immutable contractual bond domain models and discriminated union."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import (
    BondType,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    StubConvention,
)
from bond_engine.models.types import (
    CurrencyCode,
    FiniteDecimal,
    ImmutableModel,
    NonEmptyStr,
    NonNegativeDecimal,
    PositiveDecimal,
    StrictDate,
)


class BaseBond(ImmutableModel):
    """Shared contractual terms common to all supported bond instruments."""

    bond_id: NonEmptyStr
    currency: CurrencyCode
    face_value: PositiveDecimal
    issue_date: StrictDate
    maturity_date: StrictDate
    redemption_factor: PositiveDecimal = Decimal("1")
    day_count: DayCountConvention
    business_day: BusinessDayConvention
    calendar_id: NonEmptyStr
    settlement_lag: int = Field(ge=0)
    end_of_month: bool = False
    stub_convention: StubConvention = StubConvention.NONE
    dated_date: StrictDate | None = None
    first_coupon_date: StrictDate | None = None
    penultimate_coupon_date: StrictDate | None = None

    @property
    def redemption_amount(self) -> Decimal:
        """Total monetary redemption amount at maturity."""
        return working_context().multiply(self.face_value, self.redemption_factor)

    @model_validator(mode="after")
    def _validate_common_dates(self) -> BaseBond:
        if self.issue_date >= self.maturity_date:
            raise ValueError(
                f"issue_date ({self.issue_date}) must strictly precede "
                f"maturity_date ({self.maturity_date})."
            )

        anchor_start = self.dated_date if self.dated_date is not None else self.issue_date
        if self.dated_date is not None and not (
            self.issue_date <= self.dated_date < self.maturity_date
        ):
            raise ValueError(
                f"dated_date ({self.dated_date}) must satisfy "
                f"issue_date ({self.issue_date}) <= dated_date "
                f"< maturity_date ({self.maturity_date})."
            )

        if self.first_coupon_date is not None and not (
            anchor_start < self.first_coupon_date <= self.maturity_date
        ):
            raise ValueError(
                f"first_coupon_date ({self.first_coupon_date}) must satisfy "
                f"anchor_start ({anchor_start}) < first_coupon_date "
                f"<= maturity_date ({self.maturity_date})."
            )

        if self.penultimate_coupon_date is not None and not (
            anchor_start < self.penultimate_coupon_date < self.maturity_date
        ):
            raise ValueError(
                f"penultimate_coupon_date ({self.penultimate_coupon_date}) must satisfy "
                f"anchor_start ({anchor_start}) < penultimate_coupon_date "
                f"< maturity_date ({self.maturity_date})."
            )

        if (
            self.first_coupon_date is not None
            and self.penultimate_coupon_date is not None
            and self.first_coupon_date > self.penultimate_coupon_date
        ):
            raise ValueError(
                f"first_coupon_date ({self.first_coupon_date}) cannot be after "
                f"penultimate_coupon_date ({self.penultimate_coupon_date})."
            )
        return self


class FixedRateBond(BaseBond):
    """Contractual specification for a fixed-rate coupon bond."""

    bond_type: Literal[BondType.FIXED_RATE] = BondType.FIXED_RATE
    coupon_rate: NonNegativeDecimal
    coupon_frequency: CouponFrequency

    @model_validator(mode="after")
    def _validate_fixed_terms(self) -> FixedRateBond:
        if self.coupon_frequency == CouponFrequency.ZERO:
            raise ValueError("FixedRateBond requires a periodic coupon_frequency (not ZERO).")
        return self


class ZeroCouponBond(BaseBond):
    """Contractual specification for a zero-coupon bond."""

    bond_type: Literal[BondType.ZERO_COUPON] = BondType.ZERO_COUPON
    coupon_frequency: Literal[CouponFrequency.ZERO] = CouponFrequency.ZERO

    @model_validator(mode="after")
    def _validate_zero_coupon_terms(self) -> ZeroCouponBond:
        if self.stub_convention != StubConvention.NONE:
            raise ValueError("ZeroCouponBond cannot have a stub_convention other than NONE.")
        if self.first_coupon_date is not None or self.penultimate_coupon_date is not None:
            raise ValueError(
                "ZeroCouponBond cannot define first_coupon_date or penultimate_coupon_date."
            )
        return self


class FloatingRateBond(BaseBond):
    """Contractual specification for a floating-rate bond (FRN)."""

    bond_type: Literal[BondType.FLOATING_RATE] = BondType.FLOATING_RATE
    coupon_frequency: CouponFrequency
    reference_index: NonEmptyStr
    spread: FiniteDecimal
    reset_frequency: CouponFrequency
    fixing_lag: int = Field(ge=0)
    fixing_calendar_id: NonEmptyStr
    reset_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    floor_rate: FiniteDecimal | None = None
    cap_rate: FiniteDecimal | None = None

    @model_validator(mode="after")
    def _validate_floating_terms(self) -> FloatingRateBond:
        if self.coupon_frequency == CouponFrequency.ZERO:
            raise ValueError("FloatingRateBond requires a periodic coupon_frequency (not ZERO).")
        if self.reset_frequency == CouponFrequency.ZERO:
            raise ValueError("FloatingRateBond requires a periodic reset_frequency (not ZERO).")
        if self.reset_frequency != self.coupon_frequency:
            raise ValueError("FloatingRateBond requires one reset per coupon period.")
        if (
            self.floor_rate is not None
            and self.cap_rate is not None
            and self.floor_rate > self.cap_rate
        ):
            raise ValueError(
                f"floor_rate ({self.floor_rate}) cannot exceed cap_rate ({self.cap_rate})."
            )
        return self


BondSpec = Annotated[
    FixedRateBond | ZeroCouponBond | FloatingRateBond,
    Field(discriminator="bond_type"),
]
