"""Economic price elasticity of demand routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from bond_engine.api.schemas import (
    DemandArcRequest,
    DemandEvaluateRequest,
    DemandEvaluationResponse,
    DemandFitRequest,
    DemandFitResponse,
    DemandPortfolioRequest,
    DemandPortfolioResponse,
)
from bond_engine.api.serialization import serialize_value
from bond_engine.api.services import (
    enforce_portfolio_limit,
    enforce_portfolio_work,
    get_sample_bonds,
    get_sample_demand_models,
    get_sample_demand_series,
    resolve_context,
    resolve_market_store,
)
from bond_engine.api.transport import FinancialRoute
from bond_engine.demand import (
    arc_elasticity,
    bond_demand_scenarios,
    evaluate_demand,
    fit_log_log,
    price_scenarios,
)
from bond_engine.demand.estimation import ArcElasticity
from bond_engine.demand.evaluation import DEFAULT_PRICE_SHOCKS
from bond_engine.models.exceptions import InvalidMarketDataError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond

router = APIRouter(route_class=FinancialRoute, prefix="/demand", tags=["demand"])


@router.post("/evaluate", response_model=DemandEvaluationResponse)
def evaluate_constant_demand(payload: DemandEvaluateRequest) -> dict[str, Any]:
    """Evaluate constant-elasticity demand at a price and optional percentage shocks."""
    base = evaluate_demand(
        payload.model,
        payload.price,
        face_value=payload.face_value,
    )
    result: dict[str, Any] = {"estimate": serialize_value(base)}
    if payload.shocks is not None:
        rows = price_scenarios(
            payload.model,
            payload.price,
            face_value=payload.face_value,
            shocks=tuple(payload.shocks),
        )
        result["scenarios"] = serialize_value(rows)
    return result


@router.post("/arc", response_model=ArcElasticity)
def compute_arc_elasticity(payload: DemandArcRequest) -> dict[str, Any]:
    """Compute midpoint arc elasticity between two observations in a series."""
    arc = arc_elasticity(
        payload.series,
        payload.first_id,
        payload.second_id,
        as_of=payload.as_of,
    )
    return serialize_value(arc)


@router.post("/fit", response_model=DemandFitResponse)
def fit_log_log_demand(payload: DemandFitRequest) -> dict[str, Any]:
    """Fit a centered log-log OLS demand curve and optionally predict at a target price."""
    fitted = fit_log_log(payload.series, as_of=payload.as_of)
    response: dict[str, Any] = {"fit": serialize_value(fitted)}
    if payload.predict_price is not None:
        pred = evaluate_demand(fitted, payload.predict_price)
        response["prediction"] = serialize_value(pred)
    return response


@router.post("/portfolio", response_model=DemandPortfolioResponse)
def evaluate_portfolio_demand(payload: DemandPortfolioRequest) -> dict[str, Any]:
    """Evaluate integrated bond pricing and demand scenarios across a portfolio."""
    bonds = tuple(payload.bonds) if payload.bonds is not None else get_sample_bonds()
    enforce_portfolio_limit(len(bonds))
    enforce_portfolio_work(bonds, detailed=True)
    store = resolve_market_store(payload.market)
    context = resolve_context(payload.context)

    overrides: dict[str, Any] = {}
    if payload.yield_day_count is not None:
        overrides["yield_day_count"] = payload.yield_day_count
    if payload.yield_compounding is not None:
        overrides["yield_compounding"] = payload.yield_compounding
    if overrides:
        context = ValuationContext.model_validate(context.model_dump() | overrides)

    models = (
        list(payload.models)
        if payload.models is not None
        else ([] if payload.bonds is not None else list(get_sample_demand_models()))
    )
    series_list = (
        list(payload.observations)
        if payload.observations is not None
        else ([] if payload.bonds is not None else list(get_sample_demand_series()))
    )
    if payload.fit_series_ids:
        by_source = {s.scope.source_id: s for s in series_list}
        for sid in payload.fit_series_ids:
            if sid not in by_source:
                raise InvalidMarketDataError(
                    f"Demand observation series '{sid}' not found.",
                    context={"field": "fit_series_ids"},
                )
            fitted = fit_log_log(by_source[sid], as_of=context.valuation_date)
            models.append(fitted)

    by_bond = {model.scope.bond_id: model for model in models}
    if len(by_bond) != len(models):
        raise InvalidMarketDataError(
            "At most one demand model may be supplied per bond_id.",
            context={"field": "models"},
        )
    bond_ids = {b.bond_id for b in bonds}
    extraneous = set(by_bond) - bond_ids
    if extraneous:
        raise InvalidMarketDataError(
            f"Demand models reference unknown bonds: {sorted(extraneous)}.",
            context={"field": "models"},
        )

    def _run_all() -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "context": context,
            "compounding_frequency": payload.compounding_frequency,
            "price_shocks": DEFAULT_PRICE_SHOCKS,
            "convert_price": payload.convert_price,
        }
        if payload.rate_shocks_bps is not None:
            kwargs["rate_shocks"] = tuple(payload.rate_shocks_bps)
        for bond in bonds:
            priced = price_bond(bond, store, context)
            res = bond_demand_scenarios(priced, by_bond.get(bond.bond_id), **kwargs)
            row = serialize_value(res)
            row["pricing"].pop("present_values", None)
            row["pricing"].pop("accruals", None)
            out.append(row)
        return out

    rows = _run_all()
    return {
        "snapshot_id": store.snapshot.snapshot_id,
        "valuation_date": context.valuation_date.isoformat(),
        "settlement_date": context.settlement_date.isoformat(),
        "count": len(rows),
        "bonds": rows,
    }
