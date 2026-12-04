"""Deterministic, Decimal-safe JSON and CSV ingestion for bonds and market data."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal, DecimalException
from functools import partial
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from bond_engine.market_data.models import CurveNode, FixingObservation, MarketSnapshot
from bond_engine.models.bonds import BondSpec
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import InputParsingError
from bond_engine.models.valuation import ValuationContext

_BOND_ADAPTER: TypeAdapter[BondSpec] = TypeAdapter(BondSpec)

_BOND_CSV_COLUMNS = frozenset(
    {
        "bond_id",
        "bond_type",
        "currency",
        "face_value",
        "issue_date",
        "maturity_date",
        "redemption_factor",
        "day_count",
        "business_day",
        "calendar_id",
        "settlement_lag",
        "end_of_month",
        "stub_convention",
        "dated_date",
        "first_coupon_date",
        "penultimate_coupon_date",
        "coupon_rate",
        "coupon_frequency",
        "reference_index",
        "spread",
        "reset_frequency",
        "fixing_lag",
        "fixing_calendar_id",
        "reset_convention",
        "floor_rate",
        "cap_rate",
    }
)

_BOND_CSV_REQUIRED = frozenset(
    {
        "bond_id",
        "bond_type",
        "currency",
        "face_value",
        "issue_date",
        "maturity_date",
        "day_count",
        "business_day",
        "calendar_id",
        "settlement_lag",
        "coupon_frequency",
    }
)

_CURVE_NODE_CSV_COLUMNS = frozenset({"curve_id", "node_date", "value"})
_FIXING_CSV_COLUMNS = frozenset({"index_name", "fixing_date", "rate"})


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON numeric constant {token!r} is not permitted.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _loads_decimal_json(raw_text: str, *, source: str) -> Any:
    try:
        return json.loads(
            raw_text,
            parse_float=partial(Decimal, context=working_context()),
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except (ValueError, DecimalException) as exc:
        raise InputParsingError(
            f"Malformed JSON in {source}: {exc}",
            context={"file": source},
            cause=exc,
        ) from exc


def _read_utf8_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputParsingError(
            f"Unable to read input file '{path}': {exc}",
            context={"file": str(path)},
            cause=exc,
        ) from exc


def load_decimal_json(path: Path) -> Any:
    """Load strict UTF-8 JSON, preserving Decimal literals and rejecting duplicate keys."""
    return _loads_decimal_json(_read_utf8_file(path), source=str(path))


def _format_validation_error(
    exc: ValidationError,
    *,
    source: str,
    record: int | None = None,
) -> InputParsingError:
    first = exc.errors()[0]
    loc = ".".join(str(part) for part in first.get("loc", ())) or "<root>"
    msg = first.get("msg", str(exc))
    ctx: dict[str, Any] = {"file": source, "field": loc}
    if record is not None:
        ctx["record"] = record
    return InputParsingError(
        f"Validation error in {source} at '{loc}': {msg}",
        context=ctx,
        cause=exc,
    )


def parse_bond_json(raw_text: str, *, source: str = "<json>") -> BondSpec:
    """Parse a single bond JSON document into a validated BondSpec."""
    payload = _loads_decimal_json(raw_text, source=source)
    if not isinstance(payload, dict):
        raise InputParsingError(
            f"Expected JSON object for bond in {source}.",
            context={"file": source},
        )
    try:
        return _BOND_ADAPTER.validate_python(payload)
    except ValidationError as exc:
        raise _format_validation_error(exc, source=source) from exc


def load_bond_json(path: str | Path) -> BondSpec:
    """Load and validate a single bond JSON file."""
    file_path = Path(path)
    return parse_bond_json(_read_utf8_file(file_path), source=str(file_path))


def parse_bonds_json(raw_text: str, *, source: str = "<json>") -> tuple[BondSpec, ...]:
    """Parse a JSON array (or {'bonds': [...]}) into an ordered tuple of BondSpec."""
    payload = _loads_decimal_json(raw_text, source=source)
    if isinstance(payload, dict):
        allowed_keys = {"schema_version", "provenance", "bonds"}
        unknown = set(payload.keys()) - allowed_keys
        if unknown:
            raise InputParsingError(
                f"Unknown top-level keys in {source}: {sorted(unknown)}.",
                context={"file": source, "field": ",".join(sorted(unknown))},
            )
        if "bonds" not in payload:
            raise InputParsingError(
                f"Missing required 'bonds' array in {source}.",
                context={"file": source, "field": "bonds"},
            )
        items = payload["bonds"]
    else:
        items = payload

    if not isinstance(items, list):
        raise InputParsingError(
            f"Expected JSON array of bonds in {source}.",
            context={"file": source},
        )

    parsed: list[BondSpec] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise InputParsingError(
                f"Expected JSON object for bond record {idx} in {source}.",
                context={"file": source, "record": idx},
            )
        try:
            parsed.append(_BOND_ADAPTER.validate_python(item))
        except ValidationError as exc:
            raise _format_validation_error(exc, source=source, record=idx) from exc
    return tuple(parsed)


def load_bonds_json(path: str | Path) -> tuple[BondSpec, ...]:
    """Load and validate a JSON file containing a collection of bonds."""
    file_path = Path(path)
    return parse_bonds_json(_read_utf8_file(file_path), source=str(file_path))


def parse_market_snapshot_json(raw_text: str, *, source: str = "<json>") -> MarketSnapshot:
    """Parse a JSON market-data snapshot into an immutable MarketSnapshot."""
    payload = _loads_decimal_json(raw_text, source=source)
    if not isinstance(payload, dict):
        raise InputParsingError(
            f"Expected JSON object for MarketSnapshot in {source}.",
            context={"file": source},
        )
    try:
        return MarketSnapshot.model_validate(payload)
    except ValidationError as exc:
        raise _format_validation_error(exc, source=source) from exc


def load_market_snapshot_json(path: str | Path) -> MarketSnapshot:
    """Load and validate a JSON MarketSnapshot file."""
    file_path = Path(path)
    return parse_market_snapshot_json(_read_utf8_file(file_path), source=str(file_path))


def parse_valuation_context_json(raw_text: str, *, source: str = "<json>") -> ValuationContext:
    """Parse a JSON valuation context into an immutable ValuationContext."""
    payload = _loads_decimal_json(raw_text, source=source)
    if not isinstance(payload, dict):
        raise InputParsingError(
            f"Expected JSON object for ValuationContext in {source}.",
            context={"file": source},
        )
    try:
        return ValuationContext.model_validate(payload)
    except ValidationError as exc:
        raise _format_validation_error(exc, source=source) from exc


def load_valuation_context_json(path: str | Path) -> ValuationContext:
    """Load and validate a JSON ValuationContext file."""
    file_path = Path(path)
    return parse_valuation_context_json(_read_utf8_file(file_path), source=str(file_path))


def _parse_csv_rows(
    raw_text: str,
    *,
    source: str,
    allowed_columns: frozenset[str],
    required_columns: frozenset[str],
) -> list[dict[str, str]]:
    try:
        reader = csv.reader(io.StringIO(raw_text), strict=True)
        header = next(reader, None)
        records = [row for row in reader if row]
    except csv.Error as exc:
        raise InputParsingError(
            f"Malformed CSV in {source}: {exc}",
            context={"file": source},
            cause=exc,
        ) from exc
    if header is None:
        raise InputParsingError(
            f"CSV input {source} is empty or missing a header row.",
            context={"file": source},
        )
    fieldnames = [name.strip() for name in header]
    if len(fieldnames) != len(set(fieldnames)):
        raise InputParsingError(
            f"Duplicate column names in CSV header of {source}.",
            context={"file": source},
        )
    col_set = set(fieldnames)
    unknown = col_set - allowed_columns
    if unknown:
        raise InputParsingError(
            f"Unknown CSV columns in {source}: {sorted(unknown)}.",
            context={"file": source, "field": ",".join(sorted(unknown))},
        )
    missing = required_columns - col_set
    if missing:
        raise InputParsingError(
            f"Missing required CSV columns in {source}: {sorted(missing)}.",
            context={"file": source, "field": ",".join(sorted(missing))},
        )

    rows: list[dict[str, str]] = []
    for row_num, raw_row in enumerate(records, start=1):
        if len(raw_row) != len(fieldnames):
            raise InputParsingError(
                f"Malformed CSV row {row_num} in {source}: column count mismatch.",
                context={"file": source, "record": row_num},
            )
        cleaned = dict(zip(fieldnames, (value.strip() for value in raw_row), strict=True))
        rows.append(cleaned)
    return rows


def _parse_csv_bool(value: str, *, field: str, source: str, row_num: int) -> bool:
    lowered = value.lower()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    raise InputParsingError(
        f"Invalid boolean '{value}' for '{field}' at row {row_num} in {source}.",
        context={"file": source, "record": row_num, "field": field},
    )


def parse_bonds_csv(raw_text: str, *, source: str = "<csv>") -> tuple[BondSpec, ...]:
    """Parse a CSV table of bonds into an ordered tuple of validated BondSpec."""
    rows = _parse_csv_rows(
        raw_text,
        source=source,
        allowed_columns=_BOND_CSV_COLUMNS,
        required_columns=_BOND_CSV_REQUIRED,
    )
    bonds: list[BondSpec] = []
    for row_num, row in enumerate(rows, start=1):
        payload: dict[str, Any] = {}
        for key, val in row.items():
            if val == "":
                continue
            if key == "end_of_month":
                payload[key] = _parse_csv_bool(val, field=key, source=source, row_num=row_num)
            elif key in {"settlement_lag", "fixing_lag"}:
                try:
                    payload[key] = int(val)
                except ValueError as exc:
                    raise InputParsingError(
                        f"Invalid integer '{val}' for '{key}' at row {row_num} in {source}.",
                        context={"file": source, "record": row_num, "field": key},
                        cause=exc,
                    ) from exc
            else:
                payload[key] = val
        try:
            bonds.append(_BOND_ADAPTER.validate_python(payload))
        except ValidationError as exc:
            raise _format_validation_error(exc, source=source, record=row_num) from exc
    return tuple(bonds)


def load_bonds_csv(path: str | Path) -> tuple[BondSpec, ...]:
    """Load and validate a CSV file of bond term sheets."""
    file_path = Path(path)
    return parse_bonds_csv(_read_utf8_file(file_path), source=str(file_path))


def parse_curve_nodes_csv(
    raw_text: str,
    *,
    source: str = "<csv>",
) -> dict[str, tuple[CurveNode, ...]]:
    """Parse CSV curve nodes grouped by curve_id while preserving row order."""
    rows = _parse_csv_rows(
        raw_text,
        source=source,
        allowed_columns=_CURVE_NODE_CSV_COLUMNS,
        required_columns=_CURVE_NODE_CSV_COLUMNS,
    )
    grouped: dict[str, list[CurveNode]] = {}
    for row_num, row in enumerate(rows, start=1):
        curve_id = row["curve_id"]
        if not curve_id:
            raise InputParsingError(
                f"Empty curve_id at row {row_num} in {source}.",
                context={"file": source, "record": row_num, "field": "curve_id"},
            )
        try:
            node = CurveNode(node_date=row["node_date"], value=row["value"])  # type: ignore[arg-type]
        except ValidationError as exc:
            raise _format_validation_error(exc, source=source, record=row_num) from exc
        grouped.setdefault(curve_id, []).append(node)
    return {cid: tuple(nodes) for cid, nodes in grouped.items()}


def load_curve_nodes_csv(path: str | Path) -> dict[str, tuple[CurveNode, ...]]:
    """Load and validate CSV curve nodes grouped by curve_id."""
    file_path = Path(path)
    return parse_curve_nodes_csv(_read_utf8_file(file_path), source=str(file_path))


def parse_fixings_csv(raw_text: str, *, source: str = "<csv>") -> tuple[FixingObservation, ...]:
    """Parse CSV historical fixings into an ordered tuple of FixingObservation."""
    rows = _parse_csv_rows(
        raw_text,
        source=source,
        allowed_columns=_FIXING_CSV_COLUMNS,
        required_columns=_FIXING_CSV_COLUMNS,
    )
    observations: list[FixingObservation] = []
    for row_num, row in enumerate(rows, start=1):
        try:
            observations.append(
                FixingObservation(
                    index_name=row["index_name"],
                    fixing_date=row["fixing_date"],  # type: ignore[arg-type]
                    rate=row["rate"],  # type: ignore[arg-type]
                )
            )
        except ValidationError as exc:
            raise _format_validation_error(exc, source=source, record=row_num) from exc
    return tuple(observations)


def load_fixings_csv(path: str | Path) -> tuple[FixingObservation, ...]:
    """Load and validate a CSV file of historical reference-rate fixings."""
    file_path = Path(path)
    return parse_fixings_csv(_read_utf8_file(file_path), source=str(file_path))
