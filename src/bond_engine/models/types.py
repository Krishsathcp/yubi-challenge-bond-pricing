"""Shared Pydantic-validated primitive types for financial precision and strictness."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict

from bond_engine.models.decimal_policy import working_context

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_finite_decimal(value: Any) -> Decimal:
    """Parse Decimal, int, or decimal string without intermediate binary float conversion."""
    if isinstance(value, bool):
        raise ValueError("Boolean value is not valid for a financial Decimal field.")
    if isinstance(value, float):
        raise ValueError(
            "Binary float is rejected for financial Decimal fields to prevent precision loss; "
            "pass a Decimal, int, or decimal string."
        )
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("Empty string is not a valid Decimal.")
        try:
            dec = Decimal(stripped, context=working_context())
        except InvalidOperation as exc:
            raise ValueError(f"Invalid Decimal literal: {value!r}") from exc
    else:
        raise ValueError(f"Unsupported type for Decimal field: {type(value).__name__}")

    if not dec.is_finite():
        raise ValueError(f"Decimal value must be finite (got {dec!r}).")
    return dec


def _require_positive_decimal(value: Decimal) -> Decimal:
    if value <= Decimal("0"):
        raise ValueError(f"Value must be strictly positive (got {value}).")
    return value


def _require_non_negative_decimal(value: Decimal) -> Decimal:
    if value < Decimal("0"):
        raise ValueError(f"Value must be non-negative (got {value}).")
    return value


def _parse_strict_date(value: Any) -> date:
    """Parse a strict calendar date (datetime.date or YYYY-MM-DD string)."""
    if isinstance(value, datetime):
        raise ValueError("datetime is not valid for a date-only field; pass a date or YYYY-MM-DD.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not _ISO_DATE_RE.match(stripped):
            raise ValueError(f"Date string must use strict ISO format YYYY-MM-DD (got {value!r}).")
        try:
            return date.fromisoformat(stripped)
        except ValueError as exc:
            raise ValueError(f"Invalid calendar date: {value!r}") from exc
    raise ValueError(f"Unsupported type for date field: {type(value).__name__}")


def _parse_currency_code(value: Any) -> str:
    """Validate a 3-letter uppercase ISO-style currency code."""
    if not isinstance(value, str):
        raise ValueError(f"Currency must be a string (got {type(value).__name__}).")
    cleaned = value.strip()
    if not _CURRENCY_RE.match(cleaned):
        raise ValueError(
            "Currency must be a 3-letter uppercase ISO code such as 'INR' or 'USD' "
            f"(got {value!r})."
        )
    return cleaned


def _parse_non_empty_str(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Expected string (got {type(value).__name__}).")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("String value must not be empty or whitespace.")
    return cleaned


FiniteDecimal = Annotated[Decimal, BeforeValidator(_parse_finite_decimal)]
PositiveDecimal = Annotated[FiniteDecimal, AfterValidator(_require_positive_decimal)]
NonNegativeDecimal = Annotated[FiniteDecimal, AfterValidator(_require_non_negative_decimal)]
StrictDate = Annotated[date, BeforeValidator(_parse_strict_date)]
CurrencyCode = Annotated[str, BeforeValidator(_parse_currency_code)]
NonEmptyStr = Annotated[str, BeforeValidator(_parse_non_empty_str)]


class ImmutableModel(BaseModel):
    """Base Pydantic model enforcing immutability and strict field checking."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
        arbitrary_types_allowed=False,
    )
