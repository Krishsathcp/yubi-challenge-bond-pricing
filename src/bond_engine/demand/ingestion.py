"""Load independent demand inputs without changing market snapshot schemas."""

from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from bond_engine.demand.models import DemandModelParameters, DemandSeries
from bond_engine.market_data.ingestion import load_decimal_json
from bond_engine.models.exceptions import InputParsingError


def load_demand_series(path: Path) -> tuple[DemandSeries, ...]:
    payload = load_decimal_json(path)
    try:
        series = TypeAdapter(tuple[DemandSeries, ...]).validate_python(payload)
    except ValidationError as exc:
        raise InputParsingError(f"Invalid demand observations in {path}: {exc}") from exc
    ids = {entry.scope.source_id for entry in series}
    if not series or len(ids) != len(series):
        raise InputParsingError("Demand series require nonempty, unique source IDs.")
    return series


def load_demand_models(path: Path) -> tuple[DemandModelParameters, ...]:
    payload = load_decimal_json(path)
    try:
        models = TypeAdapter(tuple[DemandModelParameters, ...]).validate_python(payload)
    except ValidationError as exc:
        raise InputParsingError(f"Invalid demand models in {path}: {exc}") from exc
    if not models or len({model.scope.source_id for model in models}) != len(models):
        raise InputParsingError("Demand models require nonempty, unique source IDs.")
    return models
