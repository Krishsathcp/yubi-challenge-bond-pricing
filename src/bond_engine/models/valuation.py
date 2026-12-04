"""Immutable valuation context and rounding policy models."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from bond_engine.models.enums import CompoundingConvention, DayCountConvention, RoundingMode
from bond_engine.models.types import ImmutableModel, NonEmptyStr, StrictDate


class RoundingPolicy(ImmutableModel):
    """Explicit final-output rounding and internal Decimal working precision."""

    working_precision: int = Field(default=28, ge=18, le=100)
    price_decimal_places: int = Field(default=6, ge=0, le=18)
    rate_decimal_places: int = Field(default=8, ge=0, le=18)
    amount_decimal_places: int = Field(default=4, ge=0, le=18)
    rounding_mode: RoundingMode = RoundingMode.HALF_UP


class ValuationContext(ImmutableModel):
    """Explicit deterministic context governing a valuation run."""

    valuation_date: StrictDate
    settlement_date: StrictDate
    snapshot_id: NonEmptyStr
    snapshot_version: NonEmptyStr | None = None
    yield_compounding: CompoundingConvention = CompoundingConvention.PERIODIC
    yield_day_count: DayCountConvention | None = None
    rounding_policy: RoundingPolicy = Field(default_factory=RoundingPolicy)
    price_quote_basis: Literal["PER_100", "TOTAL_MONETARY"] = "PER_100"

    @model_validator(mode="after")
    def _validate_dates(self) -> ValuationContext:
        if self.settlement_date < self.valuation_date:
            raise ValueError(
                f"settlement_date ({self.settlement_date}) cannot precede "
                f"valuation_date ({self.valuation_date})."
            )
        return self
