"""Exact yield and discount-only market-curve scenario repricing."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum

from bond_engine.analytics.yields import (
    BP,
    YieldCashFlows,
    YieldRequest,
    YieldResult,
    YieldRisk,
    current_yield,
    prepare_yield,
    solve_implied_yield,
    yield_risk,
)
from bond_engine.conventions import year_fraction
from bond_engine.market_data import MarketDataStore
from bond_engine.models.bonds import BondSpec
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import BondType, CompoundingConvention, DayCountConvention
from bond_engine.models.exceptions import NumericalDomainError, UnsupportedConventionError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingMethod, PricingResult, price_bond

DEFAULT_SHOCKS = tuple(Decimal(bps) for bps in (-200, -100, -50, -25, 0, 25, 50, 100, 200))


class ShockType(StrEnum):
    YIELD = "YIELD"
    DISCOUNT_ONLY = "DISCOUNT_ONLY"


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    shock_bps: Decimal
    shock_type: ShockType
    base_dirty: Decimal
    dirty_price: Decimal | None = None
    clean_price: Decimal | None = None
    monetary_change: Decimal | None = None
    percentage_change: Decimal | None = None
    duration_price: Decimal | None = None
    duration_convexity_price: Decimal | None = None
    approximation_error: Decimal | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CurveRisk:
    pv01: Decimal | None
    pv01_per_100: Decimal | None
    scenarios: tuple[ScenarioResult, ...]
    shock_basis: DayCountConvention = DayCountConvention.ACT_365F
    assumption: str = "Parallel continuous zero-rate discount shock. Coupon amounts frozen."
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalyticsResult:
    base_price: PricingResult
    implied_yield: YieldResult
    yield_day_count: DayCountConvention
    yield_compounding: CompoundingConvention
    compounding_frequency: int | None
    current_yield: Decimal | None
    yield_risk: YieldRisk | None
    curve_risk: CurveRisk
    yield_scenarios: tuple[ScenarioResult, ...]
    diagnostics: tuple[str, ...]

    @property
    def yield_assumption(self) -> str:
        if self.base_price.bond_type is BondType.FLOATING_RATE:
            return "PROJECTED_CASH_FLOW_IMPLIED_YIELD"
        return "CONTRACTUAL_CASH_FLOW_IMPLIED_YIELD"


def _reprice(
    base: Decimal,
    accrued: Decimal,
    shocks: Sequence[Decimal],
    method: ShockType,
    evaluate: Callable[[Decimal], Decimal],
    risk: YieldRisk | None = None,
) -> tuple[ScenarioResult, ...]:
    rows = []
    for bps in shocks:
        if not isinstance(bps, Decimal) or not bps.is_finite():
            raise NumericalDomainError("Scenario shocks must be finite Decimal basis points.")
        try:
            shift = bps * BP
            dirty = evaluate(shift) if shift else base
            change = dirty - base
            duration_price = quadratic_price = error = None
            if risk is not None and risk.yield_duration is not None and risk.convexity is not None:
                duration_price = base * (1 - risk.yield_duration * shift)
                quadratic_price = duration_price + base * risk.convexity * shift**2 / 2
                error = quadratic_price - dirty
            rows.append(
                ScenarioResult(
                    bps,
                    method,
                    base,
                    dirty,
                    dirty - accrued,
                    change,
                    change / base * 100 if base else None,
                    duration_price,
                    quadratic_price,
                    error,
                )
            )
        except (DecimalException, NumericalDomainError) as exc:
            rows.append(ScenarioResult(bps, method, base, error=str(exc)))
    return tuple(rows)


def yield_scenarios(
    book: YieldCashFlows,
    annual_yield: Decimal,
    shocks: Sequence[Decimal] = DEFAULT_SHOCKS,
    *,
    risk: YieldRisk | None = None,
) -> tuple[ScenarioResult, ...]:
    with localcontext(working_context()):
        base = book.dirty_price(annual_yield)
        return _reprice(
            base,
            book.base_price.accrued_interest,
            shocks,
            ShockType.YIELD,
            lambda shift: book.dirty_price(annual_yield + shift),
            risk,
        )


def discount_curve_risk(
    result: PricingResult, shocks: Sequence[Decimal] = DEFAULT_SHOCKS
) -> CurveRisk:
    """Shift the market discount function continuously with ACT/365F, holding flows fixed."""
    if result.method is not PricingMethod.MARKET_CURVE:
        raise UnsupportedConventionError("Curve shocks require a market-curve base price.")
    # Subtracting the two ACT/365F anchor times equals this settlement-to-payment fraction.
    terms = tuple(
        (
            row.present_value,
            year_fraction(
                result.settlement_date,
                row.cash_flow.payment_date,
                DayCountConvention.ACT_365F,
            ),
        )
        for row in result.present_values
    )

    def shocked(shift: Decimal) -> Decimal:
        value = Decimal(0)
        for pv, time in terms:
            factor = (-shift * time).exp()
            if not factor.is_finite() or factor <= 0:
                raise NumericalDomainError("Shock factor outside the Decimal domain.")
            value += pv * factor
        return value

    with localcontext(working_context()):
        rows = _reprice(
            result.dirty_monetary_price,
            result.accrued_interest,
            shocks,
            ShockType.DISCOUNT_ONLY,
            shocked,
        )
        if not terms:
            return CurveRisk(None, None, rows, diagnostics=("Bond has no eligible cash flows.",))
        try:
            pv01 = (shocked(-BP) - shocked(BP)) / 2
            return CurveRisk(pv01, pv01.scaleb(2) / result.face_value, rows)
        except (DecimalException, NumericalDomainError):
            return CurveRisk(None, None, rows, diagnostics=("Full 1 bp curve bump unavailable.",))


def analyze_bond(
    bond: BondSpec,
    market: MarketDataStore,
    context: ValuationContext,
    *,
    request: YieldRequest | None = None,
    compounding_frequency: int | None = None,
    shocks: Sequence[Decimal] = DEFAULT_SHOCKS,
) -> AnalyticsResult:
    """Price once and compute implied yield, yield risk, and discount-only risk."""
    base = price_bond(bond, market, context)
    book = prepare_yield(base, context, compounding_frequency=compounding_frequency)
    solved = solve_implied_yield(book, request or YieldRequest(base.dirty_per_100))
    current = current_yield(bond, base)
    diagnostics = []
    risk = None
    scenarios = ()
    if solved.annual_yield is not None:
        try:
            risk = yield_risk(book, solved.annual_yield)
        except (DecimalException, NumericalDomainError):
            diagnostics.append("Yield derivatives exceed the supported Decimal domain.")
        scenarios = yield_scenarios(book, solved.annual_yield, shocks, risk=risk)
    else:
        diagnostics.append(f"Yield risk unavailable: solver status {solved.status}.")
    if current is None:
        diagnostics.append("Current yield unavailable for FRNs or nonpositive clean prices.")
    return AnalyticsResult(
        base,
        solved,
        book.day_count,
        book.convention,
        book.frequency,
        current,
        risk,
        discount_curve_risk(base, shocks),
        scenarios,
        tuple(diagnostics),
    )
