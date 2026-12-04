"""Validation, cash-flow generation, single-bond pricing, and batch pricing routes."""

from __future__ import annotations

from collections import Counter
from time import perf_counter_ns
from typing import Any

from fastapi import APIRouter
from pydantic import TypeAdapter

from bond_engine.api.schemas import (
    BatchRequestPayload,
    BatchResponse,
    CashFlowsRequest,
    CashFlowsResponse,
    PriceRequestPayload,
    PriceResponse,
    RequestBond,
    ValidateRequest,
    ValidateResponse,
)
from bond_engine.api.serialization import serialize_value
from bond_engine.api.services import (
    enforce_portfolio_limit,
    enforce_portfolio_work,
    resolve_context,
    resolve_market_store,
)
from bond_engine.api.transport import FinancialRoute
from bond_engine.batch import ExecutionPath, price_batch
from bond_engine.market_data.access import MarketDataStore
from bond_engine.market_data.ingestion import parse_bonds_csv
from bond_engine.models.bonds import BondSpec, FloatingRateBond
from bond_engine.models.exceptions import InvalidMarketDataError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond, price_from_yield
from bond_engine.schedules import generate_cash_flows

router = APIRouter(route_class=FinancialRoute, tags=["pricing"])
_request_bond = TypeAdapter(RequestBond)


def _resolve_bonds_input(
    bonds: list[BondSpec] | None,
    bonds_csv: str | None,
) -> tuple[BondSpec, ...]:
    if bonds is not None and bonds_csv is not None:
        raise InvalidMarketDataError(
            "Provide either 'bonds' or 'bonds_csv', not both.",
            context={"field": "bonds"},
        )
    if bonds_csv is not None:
        parsed = parse_bonds_csv(bonds_csv, source="<api-csv>")
        enforce_portfolio_limit(len(parsed))
        return tuple(_request_bond.validate_python(bond) for bond in parsed)
    if bonds is not None:
        enforce_portfolio_limit(len(bonds))
        return tuple(bonds)
    raise InvalidMarketDataError(
        "Provide 'bonds' or 'bonds_csv'.",
        context={"field": "bonds"},
    )


@router.post("/validate", response_model=ValidateResponse)
def validate_inputs(payload: ValidateRequest) -> ValidateResponse:
    """Validate bond term sheets, market snapshots, and valuation contexts."""
    if (
        payload.bonds is None
        and payload.bonds_csv is None
        and payload.market is None
        and payload.context is None
    ):
        raise InvalidMarketDataError(
            "Provide at least one of bonds, bonds_csv, market, or context.",
            context={"field": "bonds"},
        )

    bonds: tuple[BondSpec, ...] | None = None
    if payload.bonds is not None or payload.bonds_csv is not None:
        bonds = _resolve_bonds_input(payload.bonds, payload.bonds_csv)

    store = MarketDataStore(payload.market) if payload.market is not None else None
    if payload.context is not None and store is not None:
        store.validate_context(payload.context)

    cross_check: str | None = None
    if bonds is not None and store is not None:
        for bond in bonds:
            store.get_discount_curve(bond.currency)
            if isinstance(bond, FloatingRateBond):
                store.get_projection_curve(bond.reference_index, expected_currency=bond.currency)
        cross_check = "all bond currencies and FRN indices resolved in snapshot"

    by_type = dict(sorted(Counter(b.bond_type.value for b in bonds).items())) if bonds else None
    currencies = sorted({b.currency for b in bonds}) if bonds else None
    return ValidateResponse(
        valid=True,
        bonds_count=len(bonds) if bonds is not None else None,
        by_type=by_type,
        currencies=currencies,
        snapshot_id=store.snapshot.snapshot_id if store else None,
        valuation_date=payload.context.valuation_date.isoformat() if payload.context else None,
        settlement_date=payload.context.settlement_date.isoformat() if payload.context else None,
        cross_check=cross_check,
    )


@router.post("/cashflows", response_model=CashFlowsResponse)
def compute_cashflows(payload: CashFlowsRequest) -> CashFlowsResponse:
    """Generate undiscounted contractual cash flows with settlement filtering."""
    store = resolve_market_store(payload.market)
    context = resolve_context(payload.context)
    flows = generate_cash_flows(payload.bond, market=store, context=context)
    return CashFlowsResponse(
        bond_id=payload.bond.bond_id,
        currency=payload.bond.currency,
        settlement_date=context.settlement_date.isoformat(),
        eligible_count=len(flows),
        cash_flows=serialize_value(flows),
    )


@router.post("/price", response_model=PriceResponse)
def price_single_bond(payload: PriceRequestPayload) -> PriceResponse:
    """Price a single bond using market curves or an explicit annualized yield."""
    context = resolve_context(payload.context)
    overrides: dict[str, Any] = {}
    if payload.yield_day_count is not None:
        overrides["yield_day_count"] = payload.yield_day_count
    if payload.yield_compounding is not None:
        overrides["yield_compounding"] = payload.yield_compounding
    if overrides:
        context = ValuationContext.model_validate(context.model_dump() | overrides)
    if payload.annual_yield is None and any(
        value is not None
        for value in (
            payload.yield_day_count,
            payload.yield_compounding,
            payload.compounding_frequency,
        )
    ):
        raise InvalidMarketDataError("Explicit yield conventions require annual_yield.")
    if payload.annual_yield is not None and payload.discount_curve_id is not None:
        raise InvalidMarketDataError("Explicit yield cannot select a discount curve.")
    if payload.annual_yield is None:
        store = resolve_market_store(payload.market)
        result = price_bond(
            payload.bond,
            store,
            context,
            discount_curve_id=payload.discount_curve_id,
        )
    else:
        store = (
            MarketDataStore(payload.market)
            if payload.market is not None
            else (
                resolve_market_store(None) if isinstance(payload.bond, FloatingRateBond) else None
            )
        )
        result = price_from_yield(
            payload.bond,
            payload.annual_yield,
            context,
            market=store,
            compounding_frequency=payload.compounding_frequency,
        )

    serialized = serialize_value(result)
    if not payload.include_details:
        serialized.pop("present_values", None)
        serialized.pop("accruals", None)
    return PriceResponse(
        pricing_implemented=True,
        execution_path="DECIMAL_REFERENCE",
        result=serialized,
    )


@router.post("/batch", response_model=BatchResponse)
def price_batch_portfolio(payload: BatchRequestPayload) -> BatchResponse:
    """Price an ordered portfolio using reference, optimized, or auto batch execution."""
    bonds = _resolve_bonds_input(payload.bonds, payload.bonds_csv)
    enforce_portfolio_work(bonds, detailed=payload.include_details)
    context = resolve_context(payload.context)
    store = (
        resolve_market_store(payload.market)
        if payload.annual_yield is None
        or payload.market is not None
        or any(isinstance(b, FloatingRateBond) for b in bonds)
        else None
    )

    start_ns = perf_counter_ns()
    report = price_batch(
        bonds,
        store,
        context,
        mode=payload.mode,
        chunk_size=payload.chunk_size,
        include_details=payload.include_details,
        error_policy=payload.error_policy,
        annual_yield=payload.annual_yield,
        compounding_frequency=payload.compounding_frequency,
    )
    elapsed_ms = (perf_counter_ns() - start_ns) / 1_000_000.0
    elapsed_s = elapsed_ms / 1000.0 if elapsed_ms > 0 else 1e-9

    path_counts = Counter(row.path.value for row in report.rows)
    fallback_reasons = Counter(row.fallback_reason for row in report.rows if row.fallback_reason)
    failed_count = path_counts.get(ExecutionPath.ERROR.value, 0)
    total = len(report.rows)
    succeeded_count = total - failed_count
    serialized_rows: list[dict[str, Any]] = serialize_value(report.rows)

    return BatchResponse(
        requested_mode=report.requested_mode.value,
        method=report.method.value,
        chunk_size=report.chunk_size,
        valuation_date=report.valuation_date.isoformat(),
        settlement_date=report.settlement_date.isoformat(),
        snapshot_id=report.snapshot_id,
        total_positions=total,
        succeeded_positions=succeeded_count,
        failed_positions=failed_count,
        path_counts=dict(path_counts),
        fallback_reasons=dict(fallback_reasons),
        elapsed_ms=round(elapsed_ms, 3),
        throughput_bonds_per_sec=round(succeeded_count / elapsed_s, 2),
        rows=serialized_rows,
        schedule_cache=serialize_value(report.schedule_cache),
        discount_cache=serialize_value(report.discount_cache),
        fixing_projection_cache=serialize_value(report.fixing_projection_cache),
    )
