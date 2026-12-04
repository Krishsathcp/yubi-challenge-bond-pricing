"""Engine integration services, sample loaders, and bounded CPU execution."""

from __future__ import annotations

from functools import lru_cache
from os import environ
from pathlib import Path

from bond_engine.api.config import MAX_PORTFOLIO_BONDS
from bond_engine.api.errors import ApiLimitExceededError
from bond_engine.demand import (
    DemandModelParameters,
    DemandSeries,
    load_demand_models,
    load_demand_series,
)
from bond_engine.market_data import (
    MarketDataStore,
    MarketSnapshot,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec
from bond_engine.models.valuation import ValuationContext

SAMPLE_DIR = Path(
    environ.get("BOND_ENGINE_SAMPLE_DIR", Path(__file__).resolve().parents[3] / "data" / "sample")
)


def enforce_portfolio_limit(count: int) -> None:
    """Reject portfolios exceeding the synchronous prototype limit."""
    if count > MAX_PORTFOLIO_BONDS:
        raise ApiLimitExceededError(
            "PORTFOLIO_LIMIT_EXCEEDED",
            f"Portfolio size {count} exceeds the synchronous prototype limit of "
            f"{MAX_PORTFOLIO_BONDS} positions.",
            status_code=422,
        )


@lru_cache(maxsize=1)
def get_sample_bonds() -> tuple[BondSpec, ...]:
    return load_bonds_json(SAMPLE_DIR / "bonds.json")


@lru_cache(maxsize=1)
def get_sample_market_snapshot() -> MarketSnapshot:
    return load_market_snapshot_json(SAMPLE_DIR / "market_snapshot.json")


@lru_cache(maxsize=1)
def get_sample_valuation_context() -> ValuationContext:
    return load_valuation_context_json(SAMPLE_DIR / "valuation_context.json")


@lru_cache(maxsize=1)
def get_sample_demand_models() -> tuple[DemandModelParameters, ...]:
    return load_demand_models(SAMPLE_DIR / "demand_models.json")


@lru_cache(maxsize=1)
def get_sample_demand_series() -> tuple[DemandSeries, ...]:
    return load_demand_series(SAMPLE_DIR / "demand_observations.json")


def resolve_market_store(snapshot: MarketSnapshot | None) -> MarketDataStore:
    return MarketDataStore(snapshot if snapshot is not None else get_sample_market_snapshot())


def resolve_context(context: ValuationContext | None) -> ValuationContext:
    return context if context is not None else get_sample_valuation_context()
