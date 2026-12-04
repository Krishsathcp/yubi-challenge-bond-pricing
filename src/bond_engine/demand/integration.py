"""Map existing bond prices and exact reprices to modeled demand."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from bond_engine.analytics import (
    DEFAULT_SHOCKS,
    YieldRequest,
    discount_curve_risk,
    prepare_yield,
    solve_implied_yield,
    yield_scenarios,
)
from bond_engine.demand.estimation import ElasticityEstimate
from bond_engine.demand.evaluation import (
    DEFAULT_PRICE_SHOCKS,
    DemandEstimate,
    DemandModel,
    DemandScenarioResult,
    evaluate_demand,
    evaluate_scenario,
    price_scenarios,
)
from bond_engine.demand.models import PriceBasis
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import (
    BondEngineError,
    InvalidDateRangeError,
    UnsupportedConventionError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingResult, PricingStatus


@dataclass(frozen=True, slots=True)
class BondDemandResult:
    pricing: PricingResult
    status: str
    estimate: DemandEstimate | None = None
    price_scenarios: tuple[DemandScenarioResult, ...] = ()
    rate_scenarios: tuple[DemandScenarioResult, ...] = ()
    diagnostics: tuple[str, ...] = ()
    rate_assumption: str | None = None


def _compatible(result: PricingResult, model: DemandModel, convert: bool) -> None:
    if result.status is not PricingStatus.ACTIVE:
        raise UnsupportedConventionError("Demand evaluation requires an active bond.")
    if (result.bond_id, result.currency) != (model.scope.bond_id, model.scope.currency):
        raise UnsupportedConventionError(
            "Pricing and demand must match bond identifier and currency."
        )
    dated = (
        model.latest_observation_date
        if isinstance(model, ElasticityEstimate)
        else model.effective_date
    )
    if dated is not None and dated > result.valuation_date:
        raise InvalidDateRangeError("Demand information is dated after the pricing valuation date.")
    if model.scope.price_basis is not PriceBasis.CLEAN_PER_100 and not convert:
        raise UnsupportedConventionError(
            "Monetary demand quotations require explicit conversion approval."
        )


def demand_at_bond_price(
    result: PricingResult,
    model: DemandModel,
    *,
    convert_price: bool = False,
) -> DemandEstimate:
    _compatible(result, model, convert_price)
    price = (
        result.clean_per_100
        if model.scope.price_basis is PriceBasis.CLEAN_PER_100
        else result.clean_monetary_price
    )
    return evaluate_demand(model, price, face_value=result.face_value)


def bond_demand_scenarios(
    result: PricingResult,
    model: DemandModel | None,
    *,
    context: ValuationContext | None = None,
    compounding_frequency: int | None = None,
    price_shocks: Sequence[Decimal] = DEFAULT_PRICE_SHOCKS,
    rate_shocks: Sequence[Decimal] = DEFAULT_SHOCKS,
    convert_price: bool = False,
) -> BondDemandResult:
    if result.status is not PricingStatus.ACTIVE:
        return BondDemandResult(result, "INACTIVE_BOND")
    if model is None:
        return BondDemandResult(result, "NO_MODEL")
    try:
        estimate = demand_at_bond_price(result, model, convert_price=convert_price)
        price_rows = price_scenarios(
            model, estimate.price, price_shocks, face_value=result.face_value
        )
    except BondEngineError as exc:
        return BondDemandResult(result, "UNAVAILABLE", diagnostics=(str(exc),))
    rate_rows = []
    diagnostics = []
    assumption = None
    if rate_shocks:
        assumption = "Demand responds through exact bond repricing. Coupon amounts are frozen."
        try:
            curve = discount_curve_risk(result, rate_shocks).scenarios
        except BondEngineError as exc:
            curve = ()
            diagnostics.append(f"Discount shocks unavailable: {exc}")
        yield_rows = ()
        if context is not None:
            try:
                book = prepare_yield(result, context, compounding_frequency=compounding_frequency)
                solved = solve_implied_yield(book, YieldRequest(result.dirty_per_100))
                if solved.annual_yield is None:
                    diagnostics.append(f"Yield shocks unavailable: {solved.status}.")
                else:
                    yield_rows = yield_scenarios(book, solved.annual_yield, rate_shocks)
            except BondEngineError as exc:
                diagnostics.append(f"Yield shocks unavailable: {exc}")
        with localcontext(working_context()):
            for row in (*yield_rows, *curve):
                if row.clean_price is None:
                    rate_rows.append(
                        DemandScenarioResult(
                            row.shock_type, row.shock_bps, estimate, error=row.error
                        )
                    )
                    continue
                scenario_price = row.clean_price
                if model.scope.price_basis is PriceBasis.CLEAN_PER_100:
                    assert row.dirty_price is not None
                    # Match pricing's per-100 clean construction, including its rounding order.
                    scenario_price = (
                        row.dirty_price.scaleb(2) / result.face_value - result.accrued_per_100
                    )
                if row.shock_bps == 0:
                    scenario_price = estimate.price
                rate_rows.append(
                    evaluate_scenario(
                        model,
                        estimate,
                        scenario_price,
                        row.shock_bps,
                        row.shock_type,
                        face_value=result.face_value,
                    )
                )
    return BondDemandResult(
        result,
        "AVAILABLE",
        estimate,
        price_rows,
        tuple(rate_rows),
        tuple(diagnostics),
        assumption,
    )
