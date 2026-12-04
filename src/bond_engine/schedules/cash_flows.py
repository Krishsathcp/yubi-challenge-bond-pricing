"""Dated contractual cash flows and settlement eligibility."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException
from enum import StrEnum

from bond_engine.calendars import get_calendar
from bond_engine.market_data.access import MarketDataStore
from bond_engine.market_data.curves import project_reference_rate
from bond_engine.models.bonds import BondSpec, FixedRateBond, FloatingRateBond
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import (
    InvalidDateRangeError,
    InvalidMarketDataError,
    MissingHistoricalFixingError,
    NumericalDomainError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.schedules.coupons import (
    CalendarLookup,
    CouponPeriod,
    CouponSchedule,
    generate_coupon_schedule,
)


class CashFlowType(StrEnum):
    COUPON = "COUPON"
    PRINCIPAL = "PRINCIPAL"


class RateProvenance(StrEnum):
    OBSERVED = "OBSERVED"
    PROJECTED = "PROJECTED"


@dataclass(frozen=True, slots=True)
class CashFlow:
    bond_id: str
    currency: str
    flow_type: CashFlowType
    amount: Decimal
    contractual_date: date
    payment_date: date
    period: CouponPeriod | None = None
    coupon_rate: Decimal | None = None
    reference_rate: Decimal | None = None
    spread: Decimal | None = None
    rate_provenance: RateProvenance | None = None
    projection_curve_id: str | None = None


ReferenceRateLookup = Callable[
    [FloatingRateBond, CouponPeriod, MarketDataStore], tuple[Decimal, RateProvenance, str | None]
]


def _reference_rate(
    bond: FloatingRateBond, period: CouponPeriod, market: MarketDataStore
) -> tuple[Decimal, RateProvenance, str | None]:
    fixing = period.fixing_date
    assert (
        fixing is not None and period.reset_date is not None and period.projection_end is not None
    )
    as_of = market.snapshot.as_of_date
    if fixing <= as_of:
        try:
            return market.get_fixing(bond.reference_index, fixing), RateProvenance.OBSERVED, None
        except MissingHistoricalFixingError:
            if fixing < as_of:
                raise
    binding = market.get_projection_binding(bond.reference_index, expected_currency=bond.currency)
    rate = project_reference_rate(binding, period.reset_date, period.projection_end)
    return rate, RateProvenance.PROJECTED, binding.curve.curve_id


def coupon_amount(face: Decimal, rate: Decimal, fraction: Decimal) -> Decimal:
    """Round the product to working precision after multiplying all three terms."""
    policy = working_context()
    exact = policy.copy()
    exact.prec = sum(len(value.as_tuple().digits) for value in (face, rate, fraction))
    try:
        return policy.plus(exact.multiply(exact.multiply(face, rate), fraction))
    except DecimalException as exc:
        raise NumericalDomainError(
            "Coupon amount exceeds the supported arithmetic domain."
        ) from exc


def _coupon(
    bond: FixedRateBond | FloatingRateBond,
    period: CouponPeriod,
    market: MarketDataStore | None,
    rate_lookup: ReferenceRateLookup,
) -> CashFlow:
    reference = spread = provenance = curve_id = None
    if isinstance(bond, FixedRateBond):
        rate = bond.coupon_rate
    else:
        if market is None:
            raise InvalidMarketDataError("Floating coupons require an explicit market snapshot.")
        reference, provenance, curve_id = rate_lookup(bond, period, market)
        spread = bond.spread
        try:
            rate = working_context().add(reference, spread)
        except DecimalException as exc:
            raise NumericalDomainError(
                "Coupon rate exceeds the supported arithmetic domain."
            ) from exc
        if bond.floor_rate is not None:
            rate = max(rate, bond.floor_rate)
        if bond.cap_rate is not None:
            rate = min(rate, bond.cap_rate)
    return CashFlow(
        bond_id=bond.bond_id,
        currency=bond.currency,
        flow_type=CashFlowType.COUPON,
        amount=coupon_amount(bond.face_value, rate, period.year_fraction),
        contractual_date=period.accrual_end,
        payment_date=period.payment_date,
        period=period,
        coupon_rate=rate,
        reference_rate=reference,
        spread=spread,
        rate_provenance=provenance,
        projection_curve_id=curve_id,
    )


def generate_cash_flows(
    bond: BondSpec,
    *,
    market: MarketDataStore | None = None,
    context: ValuationContext | None = None,
    calendar_lookup: CalendarLookup = get_calendar,
) -> tuple[CashFlow, ...]:
    """Generate full obligations, or payments strictly after an explicit settlement."""
    settlement = context.settlement_date if context is not None else None
    if settlement is not None and settlement < bond.issue_date:
        raise InvalidDateRangeError(
            "Settlement before issue is outside the supported entitlement policy."
        )
    if market is not None and context is not None:
        market.validate_context(context)
    schedule = generate_coupon_schedule(bond, calendar_lookup=calendar_lookup)
    return _cash_flows_for_schedule(bond, schedule, settlement, market)


def _cash_flows_for_schedule(
    bond: BondSpec,
    schedule: CouponSchedule,
    settlement: date | None,
    market: MarketDataStore | None,
    rate_lookup: ReferenceRateLookup = _reference_rate,
) -> tuple[CashFlow, ...]:
    """Construct the same eligible obligations from an already validated schedule."""
    flows = []
    if isinstance(bond, (FixedRateBond, FloatingRateBond)):
        flows.extend(
            _coupon(bond, period, market, rate_lookup)
            for period in schedule.periods
            if settlement is None or period.payment_date > settlement
        )
    if settlement is None or schedule.redemption_payment_date > settlement:
        try:
            redemption = bond.redemption_amount
        except DecimalException as exc:
            raise NumericalDomainError(
                "Redemption amount exceeds the supported arithmetic domain."
            ) from exc
        flows.append(
            CashFlow(
                bond.bond_id,
                bond.currency,
                CashFlowType.PRINCIPAL,
                redemption,
                bond.maturity_date,
                schedule.redemption_payment_date,
            )
        )
    return tuple(
        sorted(flows, key=lambda flow: (flow.payment_date, flow.contractual_date, flow.flow_type))
    )
