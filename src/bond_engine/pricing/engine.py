"""Settlement-date Decimal reference pricing."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum
from time import perf_counter_ns

from bond_engine.calendars import get_calendar
from bond_engine.conventions import year_fraction
from bond_engine.conventions.compounding import time_discount
from bond_engine.market_data import MarketDataStore, discount_factor
from bond_engine.models.bonds import BondSpec
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import BondType, CompoundingConvention, DayCountConvention
from bond_engine.models.exceptions import (
    InvalidMarketDataError,
    NumericalDomainError,
    UnsupportedConventionError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.schedules import CashFlow, generate_cash_flows
from bond_engine.schedules.cash_flows import coupon_amount
from bond_engine.schedules.coupons import CalendarLookup


class PricingMethod(StrEnum):
    MARKET_CURVE = "MARKET_CURVE"
    EXPLICIT_YIELD = "EXPLICIT_YIELD"


class PricingStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


@dataclass(frozen=True, slots=True)
class PricingRequest:
    bond: BondSpec
    context: ValuationContext
    method: PricingMethod
    annual_yield: Decimal | None = None
    compounding_frequency: int | None = None
    discount_curve_id: str | None = None


@dataclass(frozen=True, slots=True)
class PresentValue:
    cash_flow: CashFlow
    payment_discount_factor: Decimal
    settlement_discount_factor: Decimal | None
    effective_discount_factor: Decimal
    present_value: Decimal


@dataclass(frozen=True, slots=True)
class Accrual:
    cash_flow: CashFlow
    earned_through: date
    year_fraction: Decimal
    amount: Decimal


@dataclass(frozen=True, slots=True)
class PricingResult:
    bond_id: str
    bond_type: BondType
    currency: str
    valuation_date: date
    settlement_date: date
    snapshot_id: str | None
    method: PricingMethod
    status: PricingStatus
    discount_curve_id: str | None
    face_value: Decimal
    dirty_monetary_price: Decimal
    clean_monetary_price: Decimal
    accrued_interest: Decimal
    dirty_per_100: Decimal
    clean_per_100: Decimal
    accrued_per_100: Decimal
    eligible_cash_flow_count: int
    present_values: tuple[PresentValue, ...]
    accruals: tuple[Accrual, ...]
    annual_yield: Decimal | None
    yield_day_count: DayCountConvention | None
    yield_compounding: CompoundingConvention | None
    compounding_frequency: int | None
    working_precision: int


def _accruals(bond: BondSpec, settlement: date, flows: tuple[CashFlow, ...]) -> tuple[Accrual, ...]:
    accrued = []
    for flow in flows:
        period = flow.period
        if period is None or settlement <= period.accrual_start:
            continue
        earned_through = min(settlement, period.accrual_end)
        if earned_through == period.accrual_end:
            fraction, amount = period.year_fraction, flow.amount
        else:
            fraction = year_fraction(
                period.accrual_start,
                earned_through,
                bond.day_count,
                reference_periods=period.reference_periods,
                coupon_frequency=period.frequency,
                end_of_month=bond.end_of_month,
            )
            assert flow.coupon_rate is not None
            amount = coupon_amount(bond.face_value, flow.coupon_rate, fraction)
        accrued.append(Accrual(flow, earned_through, fraction, amount))
    return tuple(accrued)


def _validate_request(request: PricingRequest, market: MarketDataStore | None) -> None:
    context = request.context
    if context.rounding_policy.working_precision != working_context().prec:
        raise UnsupportedConventionError(
            "Reference pricing currently requires working_precision=28."
        )
    if request.method is PricingMethod.MARKET_CURVE:
        if market is None:
            raise InvalidMarketDataError("Market-curve pricing requires a market snapshot.")
        if request.annual_yield is not None or request.compounding_frequency is not None:
            raise UnsupportedConventionError("Yield inputs require EXPLICIT_YIELD pricing.")
        return
    if request.method is not PricingMethod.EXPLICIT_YIELD or request.discount_curve_id is not None:
        raise UnsupportedConventionError(
            "Invalid method or discount curve selection for explicit yield."
        )
    rate = request.annual_yield
    if not isinstance(rate, Decimal) or not rate.is_finite():
        raise NumericalDomainError("Explicit yield must be a finite Decimal.")
    if (
        context.yield_day_count is None
        or context.yield_day_count is DayCountConvention.ACT_ACT_ICMA
    ):
        raise UnsupportedConventionError(
            "Explicit yield requires a declared non-ICMA yield day count."
        )
    frequency = request.compounding_frequency
    if context.yield_compounding is CompoundingConvention.PERIODIC:
        time_discount(rate, Decimal(0), context.yield_compounding, frequency)
    elif frequency is not None:
        raise UnsupportedConventionError("Compounding frequency applies to periodic yields only.")


def price(
    request: PricingRequest,
    *,
    market: MarketDataStore | None = None,
    calendar_lookup: CalendarLookup = get_calendar,
    _timings_ns: list[int] | None = None,
) -> PricingResult:
    """Price at settlement using the selected reference method."""
    started = perf_counter_ns() if _timings_ns is not None else 0
    bond, context = request.bond, request.context
    settlement = context.settlement_date
    with localcontext(working_context()) as arithmetic:
        try:
            _validate_request(request, market)
            flows = generate_cash_flows(
                bond, market=market, context=context, calendar_lookup=calendar_lookup
            )
            accruals = _accruals(bond, settlement, flows)
            curve = None
            at_settlement = None
            by_date: dict[date, Decimal] = {}
            market_method = request.method is PricingMethod.MARKET_CURVE
            if flows and market_method:
                assert market is not None
                curve = market.get_discount_curve(bond.currency, curve_id=request.discount_curve_id)
                at_settlement = discount_factor(curve, settlement)
            if _timings_ns is not None:
                prepared = perf_counter_ns()
                _timings_ns[0] += prepared - started
            rows = []
            for flow in flows:
                payment = flow.payment_date
                if payment not in by_date:
                    if curve is not None:
                        by_date[payment] = discount_factor(curve, payment)
                    else:
                        assert (
                            context.yield_day_count is not None and request.annual_yield is not None
                        )
                        time = year_fraction(settlement, payment, context.yield_day_count)
                        by_date[payment] = time_discount(
                            request.annual_yield,
                            time,
                            context.yield_compounding,
                            request.compounding_frequency,
                        )
                factor = by_date[payment]
                effective = factor / at_settlement if at_settlement is not None else factor
                if not effective.is_finite() or effective <= 0:
                    raise NumericalDomainError(
                        "Effective discount factor must be finite and positive."
                    )
                rows.append(
                    PresentValue(flow, factor, at_settlement, effective, flow.amount * effective)
                )
            dirty = sum((row.present_value for row in rows), Decimal(0))
            accrued = sum((entry.amount for entry in accruals), Decimal(0))
            clean = dirty - accrued
            dirty_100 = dirty.scaleb(2) / bond.face_value
            accrued_100 = accrued.scaleb(2) / bond.face_value
            if _timings_ns is not None:
                computed = perf_counter_ns()
                _timings_ns[1] += computed - prepared
            result = PricingResult(
                bond_id=bond.bond_id,
                bond_type=bond.bond_type,
                currency=bond.currency,
                valuation_date=context.valuation_date,
                settlement_date=settlement,
                snapshot_id=market.snapshot.snapshot_id if market is not None else None,
                method=request.method,
                status=PricingStatus.ACTIVE if flows else PricingStatus.INACTIVE,
                discount_curve_id=curve.curve_id if curve is not None else None,
                face_value=bond.face_value,
                dirty_monetary_price=dirty,
                clean_monetary_price=clean,
                accrued_interest=accrued,
                dirty_per_100=dirty_100,
                clean_per_100=dirty_100 - accrued_100,
                accrued_per_100=accrued_100,
                eligible_cash_flow_count=len(rows),
                present_values=tuple(rows),
                accruals=accruals,
                annual_yield=request.annual_yield,
                yield_day_count=None if market_method else context.yield_day_count,
                yield_compounding=None if market_method else context.yield_compounding,
                compounding_frequency=request.compounding_frequency,
                working_precision=arithmetic.prec,
            )
            if _timings_ns is not None:
                _timings_ns[2] += perf_counter_ns() - computed
            return result
        except DecimalException as exc:
            raise NumericalDomainError(
                "Price exceeds the supported Decimal arithmetic domain."
            ) from exc


def price_bond(
    bond: BondSpec,
    market: MarketDataStore,
    context: ValuationContext,
    *,
    discount_curve_id: str | None = None,
    calendar_lookup: CalendarLookup = get_calendar,
    _timings_ns: list[int] | None = None,
) -> PricingResult:
    return price(
        PricingRequest(
            bond, context, PricingMethod.MARKET_CURVE, discount_curve_id=discount_curve_id
        ),
        market=market,
        calendar_lookup=calendar_lookup,
        _timings_ns=_timings_ns,
    )


def price_from_yield(
    bond: BondSpec,
    annual_yield: Decimal,
    context: ValuationContext,
    *,
    compounding_frequency: int | None = None,
    market: MarketDataStore | None = None,
    calendar_lookup: CalendarLookup = get_calendar,
    _timings_ns: list[int] | None = None,
) -> PricingResult:
    return price(
        PricingRequest(
            bond, context, PricingMethod.EXPLICIT_YIELD, annual_yield, compounding_frequency
        ),
        market=market,
        calendar_lookup=calendar_lookup,
        _timings_ns=_timings_ns,
    )
