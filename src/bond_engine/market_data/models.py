"""Immutable market-data snapshot, curve, fixing, and demand interface models."""

from __future__ import annotations

from decimal import Decimal

from pydantic import Field, model_validator

from bond_engine.models.enums import (
    CompoundingConvention,
    CurveValueType,
    DayCountConvention,
    DemandSourceType,
    ExtrapolationPolicy,
    InterpolationPolicy,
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


class CurveNode(ImmutableModel):
    """Single dated node on an interest-rate or discount curve."""

    node_date: StrictDate
    value: FiniteDecimal


class InterestRateCurve(ImmutableModel):
    """Immutable, explicitly typed interest-rate curve."""

    curve_id: NonEmptyStr
    currency: CurrencyCode
    as_of_date: StrictDate
    value_type: CurveValueType
    day_count: DayCountConvention
    compounding: CompoundingConvention
    interpolation: InterpolationPolicy
    extrapolation: ExtrapolationPolicy
    nodes: tuple[CurveNode, ...] = Field(min_length=1)
    compounding_frequency: int | None = Field(default=None, gt=0, strict=True)
    forward_tenor_months: int | None = Field(default=None, gt=0, strict=True)

    @model_validator(mode="after")
    def _validate_curve_nodes(self) -> InterestRateCurve:
        prev_date = None
        for idx, node in enumerate(self.nodes):
            if idx == 0 and node.node_date < self.as_of_date:
                raise ValueError(
                    f"First curve node date ({node.node_date}) cannot precede "
                    f"curve as_of_date ({self.as_of_date})."
                )
            if prev_date is not None:
                if node.node_date == prev_date:
                    raise ValueError(f"Duplicate curve node date detected: {node.node_date}.")
                if node.node_date < prev_date:
                    raise ValueError(
                        f"Curve nodes must be strictly increasing: "
                        f"{prev_date} followed by {node.node_date}."
                    )
            prev_date = node.node_date

            if self.value_type == CurveValueType.DISCOUNT_FACTOR and node.value <= Decimal("0"):
                raise ValueError(
                    f"Discount factor at {node.node_date} must be strictly positive "
                    f"(got {node.value})."
                )

        if (
            self.value_type == CurveValueType.DISCOUNT_FACTOR
            and self.nodes[0].node_date == self.as_of_date
            and self.nodes[0].value != Decimal("1")
        ):
            raise ValueError(
                f"Discount factor at anchor as_of_date ({self.as_of_date}) must equal 1 "
                f"(got {self.nodes[0].value})."
            )
        return self


class ProjectionCurveBinding(ImmutableModel):
    """Explicit binding between a floating-rate reference index and its projection curve."""

    index_name: NonEmptyStr
    curve: InterestRateCurve
    index_day_count: DayCountConvention | None = None


class FixingObservation(ImmutableModel):
    """Immutable historical reference-rate fixing observation."""

    index_name: NonEmptyStr
    fixing_date: StrictDate
    rate: FiniteDecimal


class DemandObservation(ImmutableModel):
    """Single price-quantity observation for demand elasticity modeling."""

    price: PositiveDecimal
    quantity: NonNegativeDecimal


class DemandDataset(ImmutableModel):
    """Optional price-demand dataset interface with explicit provenance."""

    dataset_id: NonEmptyStr
    bond_id: NonEmptyStr
    source_type: DemandSourceType
    seed: int | None = None
    observations: tuple[DemandObservation, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_provenance(self) -> DemandDataset:
        if self.source_type == DemandSourceType.SIMULATED and self.seed is None:
            raise ValueError("Simulated DemandDataset must specify an explicit integer seed.")
        return self


class MarketSnapshot(ImmutableModel):
    """Immutable, versioned offline market-data snapshot."""

    snapshot_id: NonEmptyStr
    schema_version: NonEmptyStr = "1.0.0"
    as_of_date: StrictDate
    provenance: NonEmptyStr
    discount_curves: tuple[InterestRateCurve, ...] = ()
    projection_curves: tuple[ProjectionCurveBinding, ...] = ()
    fixings: tuple[FixingObservation, ...] = ()
    demand_datasets: tuple[DemandDataset, ...] = ()

    @model_validator(mode="after")
    def _validate_snapshot_consistency(self) -> MarketSnapshot:
        seen_curve_ids: set[str] = set()
        seen_discount_currencies: set[str] = set()
        for curve in self.discount_curves:
            if curve.value_type == CurveValueType.FORWARD_RATE:
                raise ValueError(f"Discount curve '{curve.curve_id}' must store DFs or zero rates.")
            if curve.as_of_date != self.as_of_date:
                raise ValueError(
                    f"Discount curve '{curve.curve_id}' as_of_date ({curve.as_of_date}) "
                    f"does not match snapshot as_of_date ({self.as_of_date})."
                )
            if curve.curve_id in seen_curve_ids:
                raise ValueError(f"Duplicate curve_id in snapshot: '{curve.curve_id}'.")
            seen_curve_ids.add(curve.curve_id)

            if curve.currency in seen_discount_currencies:
                raise ValueError(
                    f"Duplicate discount curve for currency '{curve.currency}' in snapshot."
                )
            seen_discount_currencies.add(curve.currency)

        seen_indices: set[str] = set()
        for binding in self.projection_curves:
            if binding.index_name in seen_indices:
                raise ValueError(
                    f"Duplicate projection curve binding for index '{binding.index_name}'."
                )
            seen_indices.add(binding.index_name)

            curve = binding.curve
            if curve.as_of_date != self.as_of_date:
                raise ValueError(
                    f"Projection curve '{curve.curve_id}' as_of_date ({curve.as_of_date}) "
                    f"does not match snapshot as_of_date ({self.as_of_date})."
                )
            if curve.curve_id in seen_curve_ids:
                raise ValueError(f"Duplicate curve_id in snapshot: '{curve.curve_id}'.")
            seen_curve_ids.add(curve.curve_id)

        seen_fixings: dict[tuple[str, object], Decimal] = {}
        for obs in self.fixings:
            if obs.fixing_date > self.as_of_date:
                raise ValueError(
                    f"Historical fixing for '{obs.index_name}' on {obs.fixing_date} "
                    f"cannot be after snapshot as_of_date ({self.as_of_date})."
                )
            key = (obs.index_name, obs.fixing_date)
            if key in seen_fixings:
                raise ValueError(
                    f"Duplicate fixing observation for '{obs.index_name}' on {obs.fixing_date}."
                )
            seen_fixings[key] = obs.rate

        return self
