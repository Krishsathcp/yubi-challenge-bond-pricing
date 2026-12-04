"""Structured financial exception hierarchy for bond_engine."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any


class BondEngineError(Exception):
    """Base exception for all domain, market-data, ingestion, and numerical errors."""

    def __init__(
        self,
        message: str,
        *,
        context: Mapping[str, Any] | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.context: Mapping[str, Any] = MappingProxyType(dict(context or {}))
        if cause is not None:
            self.__cause__ = cause

    def __str__(self) -> str:
        if not self.context:
            return self.message
        details = ", ".join(f"{k}={v!r}" for k, v in self.context.items())
        return f"{self.message} [{details}]"


class InvalidBondTermsError(BondEngineError):
    """Raised when contractual bond term-sheet fields are invalid or inconsistent."""


class UnsupportedConventionError(BondEngineError):
    """Raised when a convention or contractual feature combination is unsupported."""


class InvalidDateRangeError(BondEngineError):
    """Raised when date ordering, valuation/settlement dates, or fixing dates are invalid."""


class CalendarError(InvalidDateRangeError):
    """Raised when a calendar is invalid, unknown, or cannot cover an operation."""


class InvalidMarketDataError(BondEngineError):
    """Raised when market curves, nodes, or historical fixings fail validation."""


class MissingMarketCurveError(BondEngineError):
    """Raised when a required discount or projection curve is absent from a snapshot."""


class MissingHistoricalFixingError(BondEngineError):
    """Raised when a required historical reference-rate fixing is missing."""


class UnsupportedInterpolationError(BondEngineError):
    """Raised when a curve interpolation or extrapolation policy is unsupported."""


class InputParsingError(BondEngineError):
    """Raised when JSON or CSV input parsing or schema validation fails."""


class CurrencyMismatchError(BondEngineError):
    """Raised when instrument, curve, or valuation currencies do not match."""


class NumericalDomainError(BondEngineError):
    """Raised when numeric inputs violate finite or positive domain constraints."""
