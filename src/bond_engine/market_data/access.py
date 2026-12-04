"""Deterministic offline lookup interfaces over an immutable MarketSnapshot."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from bond_engine.market_data.models import InterestRateCurve, MarketSnapshot, ProjectionCurveBinding
from bond_engine.models.exceptions import (
    CurrencyMismatchError,
    InvalidDateRangeError,
    InvalidMarketDataError,
    MissingHistoricalFixingError,
    MissingMarketCurveError,
)
from bond_engine.models.valuation import ValuationContext


class MarketDataStore:
    """Read-only, deterministic lookup adapter over a validated MarketSnapshot."""

    def __init__(self, snapshot: MarketSnapshot) -> None:
        self._snapshot = snapshot
        self._discount_by_currency: Mapping[str, InterestRateCurve] = MappingProxyType(
            {curve.currency: curve for curve in snapshot.discount_curves}
        )
        self._discount_by_id: Mapping[str, InterestRateCurve] = MappingProxyType(
            {curve.curve_id: curve for curve in snapshot.discount_curves}
        )
        self._projection_by_index: Mapping[str, ProjectionCurveBinding] = MappingProxyType(
            {binding.index_name: binding for binding in snapshot.projection_curves}
        )
        self._fixings: Mapping[tuple[str, date], Decimal] = MappingProxyType(
            {(obs.index_name, obs.fixing_date): obs.rate for obs in snapshot.fixings}
        )
        self._metadata: Mapping[str, str] = MappingProxyType(
            {
                "snapshot_id": snapshot.snapshot_id,
                "schema_version": snapshot.schema_version,
                "as_of_date": snapshot.as_of_date.isoformat(),
                "provenance": snapshot.provenance,
            }
        )

    @property
    def snapshot(self) -> MarketSnapshot:
        """Return the underlying immutable MarketSnapshot."""
        return self._snapshot

    def get_metadata(self) -> Mapping[str, str]:
        """Return immutable snapshot metadata."""
        return self._metadata

    def validate_context(self, context: ValuationContext) -> None:
        """Check snapshot identity, optional schema version, and look-ahead."""
        snapshot = self.snapshot
        if context.snapshot_id != snapshot.snapshot_id:
            raise InvalidMarketDataError(
                f"Context snapshot_id '{context.snapshot_id}' does not match "
                f"market snapshot_id '{snapshot.snapshot_id}'.",
                context={
                    "context_snapshot_id": context.snapshot_id,
                    "market_snapshot_id": snapshot.snapshot_id,
                },
            )
        if (
            context.snapshot_version is not None
            and context.snapshot_version != snapshot.schema_version
        ):
            raise InvalidMarketDataError(
                f"Context snapshot_version '{context.snapshot_version}' does not match "
                f"market schema_version '{snapshot.schema_version}'.",
                context={
                    "context_snapshot_version": context.snapshot_version,
                    "market_schema_version": snapshot.schema_version,
                },
            )
        if snapshot.as_of_date > context.valuation_date:
            raise InvalidDateRangeError(
                "Market snapshot as_of_date is after valuation_date.",
                context={
                    "snapshot_as_of_date": snapshot.as_of_date.isoformat(),
                    "valuation_date": context.valuation_date.isoformat(),
                },
            )

    def get_discount_curve(
        self,
        currency: str,
        *,
        curve_id: str | None = None,
    ) -> InterestRateCurve:
        """Look up a discount curve by currency (and optional curve_id) without fallback."""
        if curve_id is not None:
            curve = self._discount_by_id.get(curve_id)
            if curve is None:
                raise MissingMarketCurveError(
                    f"Discount curve '{curve_id}' not found in snapshot "
                    f"'{self._snapshot.snapshot_id}'.",
                    context={"snapshot_id": self._snapshot.snapshot_id, "curve_id": curve_id},
                )
            if curve.currency != currency:
                raise CurrencyMismatchError(
                    f"Discount curve '{curve_id}' has currency '{curve.currency}', "
                    f"expected '{currency}'.",
                    context={
                        "curve_id": curve_id,
                        "curve_currency": curve.currency,
                        "expected_currency": currency,
                    },
                )
            return curve

        curve = self._discount_by_currency.get(currency)
        if curve is None:
            raise MissingMarketCurveError(
                f"No discount curve for currency '{currency}' in snapshot "
                f"'{self._snapshot.snapshot_id}'.",
                context={"snapshot_id": self._snapshot.snapshot_id, "currency": currency},
            )
        return curve

    def get_projection_curve(
        self,
        index_name: str,
        *,
        expected_currency: str | None = None,
    ) -> InterestRateCurve:
        """Look up a forward projection curve by reference index name."""
        return self.get_projection_binding(index_name, expected_currency=expected_currency).curve

    def get_projection_binding(
        self, index_name: str, *, expected_currency: str | None = None
    ) -> ProjectionCurveBinding:
        """Look up the curve together with its explicit index quotation basis."""
        binding = self._projection_by_index.get(index_name)
        if binding is None:
            raise MissingMarketCurveError(
                f"No projection curve for index '{index_name}' in snapshot "
                f"'{self._snapshot.snapshot_id}'.",
                context={"snapshot_id": self._snapshot.snapshot_id, "index_name": index_name},
            )
        curve = binding.curve
        if expected_currency is not None and curve.currency != expected_currency:
            raise CurrencyMismatchError(
                f"Projection curve '{curve.curve_id}' for index '{index_name}' has currency "
                f"'{curve.currency}', expected '{expected_currency}'.",
                context={
                    "index_name": index_name,
                    "curve_currency": curve.currency,
                    "expected_currency": expected_currency,
                },
            )
        return binding

    def get_fixing(self, index_name: str, fixing_date: date) -> Decimal:
        """Look up a historical fixing observation; never substitutes projected rates."""
        if fixing_date > self._snapshot.as_of_date:
            raise InvalidDateRangeError(
                f"Fixing date {fixing_date} for index '{index_name}' is after snapshot "
                f"as_of_date {self._snapshot.as_of_date}; historical fixing lookup rejected.",
                context={
                    "index_name": index_name,
                    "fixing_date": fixing_date.isoformat(),
                    "as_of_date": self._snapshot.as_of_date.isoformat(),
                },
            )
        rate = self._fixings.get((index_name, fixing_date))
        if rate is None:
            raise MissingHistoricalFixingError(
                f"Missing historical fixing for index '{index_name}' on {fixing_date} "
                f"in snapshot '{self._snapshot.snapshot_id}'.",
                context={
                    "snapshot_id": self._snapshot.snapshot_id,
                    "index_name": index_name,
                    "fixing_date": fixing_date.isoformat(),
                },
            )
        return rate
