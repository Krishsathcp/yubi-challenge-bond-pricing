"""Decimal-safe JSON serialization and request parsing helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from math import isfinite
from typing import Any

from bond_engine.market_data.ingestion import _loads_decimal_json
from bond_engine.models.exceptions import InputParsingError
from bond_engine.models.types import ImmutableModel


def parse_decimal_safe_json(raw_bytes: bytes, *, source: str = "<request>") -> Any:
    """Parse JSON bytes into Python objects, converting JSON floats directly to Decimal."""
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputParsingError(
            "Request body must be valid UTF-8 JSON.",
            context={"file": source},
            cause=exc,
        ) from exc
    try:
        return _loads_decimal_json(text, source=source)
    except RecursionError as exc:
        raise InputParsingError(
            "Request JSON nesting exceeds the parser limit.",
            context={"file": source},
            cause=exc,
        ) from exc


def serialize_value(value: Any) -> Any:
    """Recursively convert engine dataclasses, Pydantic models, and Decimals to JSON-safe types.

    Decimal values are always preserved as exact string representations.
    """
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, float):
        return value if isfinite(value) else None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, ImmutableModel):
        return serialize_value(value.model_dump(mode="python"))
    if is_dataclass(value) and not isinstance(value, type):
        return serialize_value(asdict(value))
    if isinstance(value, Mapping):
        return {str(k): serialize_value(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, Sequence)):
        return [serialize_value(item) for item in value]
    return str(value)
