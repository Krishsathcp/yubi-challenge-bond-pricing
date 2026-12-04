"""Immutable demand inputs with explicit series and provenance metadata."""

from enum import StrEnum

from pydantic import Field, model_validator

from bond_engine.market_data.models import DemandObservation as PriceQuantity
from bond_engine.models.enums import DemandSourceType
from bond_engine.models.types import (
    CurrencyCode,
    FiniteDecimal,
    ImmutableModel,
    NonEmptyStr,
    PositiveDecimal,
    StrictDate,
)


class PriceBasis(StrEnum):
    CLEAN_PER_100 = "CLEAN_PER_100"
    CLEAN_MONETARY = "CLEAN_MONETARY"


class QuantityUnit(StrEnum):
    BOND_UNITS = "BOND_UNITS"
    FACE_NOTIONAL = "FACE_NOTIONAL"


class DemandScope(ImmutableModel):
    bond_id: NonEmptyStr
    currency: CurrencyCode
    price_basis: PriceBasis = PriceBasis.CLEAN_PER_100
    quantity_unit: QuantityUnit
    investor_segment: NonEmptyStr
    regime: NonEmptyStr
    source_type: DemandSourceType
    source_id: NonEmptyStr


class DemandObservation(PriceQuantity):
    observation_id: NonEmptyStr
    observation_date: StrictDate


class DemandSeries(ImmutableModel):
    scope: DemandScope
    observations: tuple[DemandObservation, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_series(self) -> "DemandSeries":
        if self.scope.source_type not in (DemandSourceType.OBSERVED, DemandSourceType.SYNTHETIC):
            raise ValueError("Calibration observations require observed or synthetic provenance.")
        ids = {row.observation_id for row in self.observations}
        content = {(row.observation_date, row.price, row.quantity) for row in self.observations}
        if len(ids) != len(self.observations) or len(content) != len(self.observations):
            raise ValueError(
                "Duplicate demand observation ID or identical date, price and quantity."
            )
        return self


class DemandModelParameters(ImmutableModel):
    scope: DemandScope
    baseline_price: PositiveDecimal
    baseline_quantity: PositiveDecimal
    elasticity: FiniteDecimal
    effective_date: StrictDate | None = None

    @model_validator(mode="after")
    def validate_assumption(self) -> "DemandModelParameters":
        if self.scope.source_type not in (DemandSourceType.ASSUMED, DemandSourceType.SYNTHETIC):
            raise ValueError("Supplied model parameters require assumed or synthetic provenance.")
        return self
