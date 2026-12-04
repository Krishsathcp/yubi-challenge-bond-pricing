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
from bond_engine.models.bonds import BondSpec, FloatingRateBond, ZeroCouponBond
from bond_engine.models.enums import CompoundingConvention, DayCountConvention
from bond_engine.models.valuation import ValuationContext

SAMPLE_DIR = Path(
    environ.get("BOND_ENGINE_SAMPLE_DIR", Path(__file__).resolve().parents[3] / "data" / "sample")
)


def apply_yield_overrides(
    context: ValuationContext,
    yield_day_count: DayCountConvention | None,
    yield_compounding: CompoundingConvention | None,
) -> ValuationContext:
    """Apply supplied yield conventions to a validated copy of the context."""
    if yield_day_count is None and yield_compounding is None:
        return context
    overrides = {}
    if yield_day_count is not None:
        overrides["yield_day_count"] = yield_day_count
    if yield_compounding is not None:
        overrides["yield_compounding"] = yield_compounding
    return ValuationContext.model_validate(context.model_dump() | overrides)


def estimated_coupon_periods(bond: BondSpec) -> int:
    """Conservative preflight estimate without building the contractual grid."""
    if isinstance(bond, ZeroCouponBond):
        return 0
    start = bond.dated_date or bond.issue_date
    end = bond.maturity_date
    months = (end.year - start.year) * 12 + end.month - start.month
    step = 12 // bond.coupon_frequency.periods_per_year
    return months // step + 1


def validate_bond_work(bond: BondSpec) -> BondSpec:
    """Bound work on HTTP input before entering schedule and calendar loops."""
    if estimated_coupon_periods(bond) > 1200:
        raise ValueError("The local API supports up to 1,200 estimated coupon periods per bond.")
    if isinstance(bond, FloatingRateBond) and bond.fixing_lag > 366:
        raise ValueError("The local API supports fixing lags up to 366 business days.")
    return bond


def enforce_portfolio_limit(count: int) -> None:
    """Reject portfolios exceeding the synchronous prototype limit."""
    if count > MAX_PORTFOLIO_BONDS:
        raise ApiLimitExceededError(
            "PORTFOLIO_LIMIT_EXCEEDED",
            f"Portfolio size {count} exceeds the synchronous prototype limit of "
            f"{MAX_PORTFOLIO_BONDS} positions.",
            status_code=422,
        )


def enforce_portfolio_work(bonds: tuple[BondSpec, ...], *, detailed: bool) -> None:
    """Limit aggregate schedule work and the size of detailed responses."""
    limit = 100_000 if detailed else 1_000_000
    periods = sum(estimated_coupon_periods(bond) for bond in bonds)
    if periods > limit:
        raise ApiLimitExceededError(
            "PORTFOLIO_WORK_LIMIT_EXCEEDED",
            f"Estimated coupon periods exceed the local API work limit of {limit:,}.",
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
