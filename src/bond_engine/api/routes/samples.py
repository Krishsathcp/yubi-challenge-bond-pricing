"""Sample synthetic dataset endpoints for immediate dashboard and API demonstration."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from bond_engine.api.schemas import SampleBondsResponse, SamplesResponse
from bond_engine.api.serialization import serialize_value
from bond_engine.api.services import (
    get_sample_bonds,
    get_sample_demand_models,
    get_sample_demand_series,
    get_sample_market_snapshot,
    get_sample_valuation_context,
)
from bond_engine.market_data import MarketSnapshot
from bond_engine.models.valuation import ValuationContext

router = APIRouter(prefix="/samples", tags=["samples"])


@router.get("", response_model=SamplesResponse)
async def get_all_samples() -> dict[str, Any]:
    """Return the complete synthetic sample bundle (bonds, market, context, demand)."""
    return {
        "provenance": "synthetic-phase2-sample-do-not-use-for-live-trading",
        "bonds": serialize_value(get_sample_bonds()),
        "market": serialize_value(get_sample_market_snapshot()),
        "context": serialize_value(get_sample_valuation_context()),
        "demand_models": serialize_value(get_sample_demand_models()),
        "demand_observations": serialize_value(get_sample_demand_series()),
    }


@router.get("/bonds", response_model=SampleBondsResponse)
async def get_sample_bonds_endpoint() -> dict[str, Any]:
    """Return the 10 synthetic sample bond specifications."""
    bonds = get_sample_bonds()
    return {
        "provenance": "synthetic-phase2-sample-do-not-use-for-live-trading",
        "count": len(bonds),
        "bonds": serialize_value(bonds),
    }


@router.get("/market", response_model=MarketSnapshot)
async def get_sample_market_endpoint() -> dict[str, Any]:
    """Return the synthetic sample market-data snapshot."""
    return serialize_value(get_sample_market_snapshot())


@router.get("/context", response_model=ValuationContext)
async def get_sample_context_endpoint() -> dict[str, Any]:
    """Return the sample valuation context."""
    return serialize_value(get_sample_valuation_context())
