"""Implied yield, risk metrics, and yield/curve scenario routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from bond_engine.analytics import DEFAULT_SHOCKS, YieldRequest, analyze_bond
from bond_engine.api.schemas import AnalyticsRequestPayload, AnalyticsResponse
from bond_engine.api.serialization import serialize_value
from bond_engine.api.services import resolve_context, resolve_market_store
from bond_engine.api.transport import FinancialRoute
from bond_engine.models.valuation import ValuationContext

router = APIRouter(route_class=FinancialRoute, tags=["analytics"])


def _evaluate_analytics(payload: AnalyticsRequestPayload) -> AnalyticsResponse:
    store = resolve_market_store(payload.market)
    context = resolve_context(payload.context)
    overrides: dict[str, Any] = {}
    if payload.yield_day_count is not None:
        overrides["yield_day_count"] = payload.yield_day_count
    if payload.yield_compounding is not None:
        overrides["yield_compounding"] = payload.yield_compounding
    if overrides:
        context = ValuationContext.model_validate(context.model_dump() | overrides)

    request = (
        YieldRequest(
            target_price=payload.target_price,
            quote_basis=payload.quote_basis,
            price_type=payload.price_type,
        )
        if payload.target_price is not None
        else None
    )
    shocks = tuple(payload.shocks_bps) if payload.shocks_bps is not None else DEFAULT_SHOCKS

    result = analyze_bond(
        payload.bond,
        store,
        context,
        request=request,
        compounding_frequency=payload.compounding_frequency,
        shocks=shocks,
    )
    serialized = serialize_value(result)
    serialized["base_price"].pop("present_values", None)
    serialized["base_price"].pop("accruals", None)
    return AnalyticsResponse(yield_assumption=result.yield_assumption, result=serialized)


@router.post("/analytics", response_model=AnalyticsResponse)
def analyze_single_bond(payload: AnalyticsRequestPayload) -> AnalyticsResponse:
    """Solve implied yield and compute duration, convexity, DV01, curve PV01, and scenarios."""
    return _evaluate_analytics(payload)


@router.post("/scenarios", response_model=AnalyticsResponse)
def run_bond_scenarios(payload: AnalyticsRequestPayload) -> AnalyticsResponse:
    """Run exact yield and discount-only market-curve shock scenarios for a bond."""
    return _evaluate_analytics(payload)
