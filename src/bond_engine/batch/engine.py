"""Request-scoped hybrid batch valuation with a qualified binary64 PV kernel."""

from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum
from itertools import islice
from sys import getsizeof
from time import perf_counter_ns

import numpy as np

from bond_engine.conventions import year_fraction
from bond_engine.market_data import MarketDataStore, discount_factor
from bond_engine.models.bonds import BondSpec, FixedRateBond, FloatingRateBond, ZeroCouponBond
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import (
    BondEngineError,
    InvalidBondTermsError,
    InvalidDateRangeError,
    NumericalDomainError,
    UnsupportedConventionError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import (
    PricingMethod,
    PricingResult,
    PricingStatus,
    price_bond,
    price_from_yield,
)
from bond_engine.pricing.engine import Accrual, PresentValue, _accruals
from bond_engine.schedules import CashFlow, generate_coupon_schedule
from bond_engine.schedules.cash_flows import (
    _cash_flows_for_schedule,
    _reference_rate,
    coupon_amount,
)

_ZERO = Decimal(0)
_BOND_TYPES = (FixedRateBond, ZeroCouponBond, FloatingRateBond)
_NON_SCHEDULE_FIELDS = frozenset(
    {
        "bond_id",
        "face_value",
        "coupon_rate",
        "redemption_factor",
        "spread",
        "floor_rate",
        "cap_rate",
        "reference_index",
    }
)
_SCHEDULE_FIELDS = {
    cls: tuple(name for name in cls.model_fields if name not in _NON_SCHEDULE_FIELDS)
    for cls in _BOND_TYPES
}


class BatchMode(StrEnum):
    AUTO = "auto"
    OPTIMIZED = "optimized"
    REFERENCE = "reference"


class ErrorPolicy(StrEnum):
    FAIL_FAST = "fail-fast"
    COLLECT_ERRORS = "collect-errors"


class ExecutionPath(StrEnum):
    OPTIMIZED = "NUMPY_FLOAT64"
    REFERENCE = "DECIMAL_REFERENCE"
    FALLBACK = "DECIMAL_FALLBACK"
    ERROR = "ERROR"


class BatchPricingError(BondEngineError):
    """A position failed under the fail-fast policy."""


@dataclass(frozen=True, slots=True)
class BatchPrice:
    currency: str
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
    present_values: tuple[PresentValue, ...] | None
    accruals: tuple[Accrual, ...] | None


@dataclass(frozen=True, slots=True)
class BatchRow:
    index: int
    bond_id: str | None
    path: ExecutionPath
    price: BatchPrice | None = None
    fallback_reason: str | None = None
    error_type: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CacheStats:
    hits: int
    misses: int
    entries: int
    capacity: int
    shallow_bytes: int | None = None


@dataclass(frozen=True, slots=True)
class BatchTimings:
    preparation_ns: int
    kernel_ns: int
    materialization_ns: int
    first_chunk_ns: int
    warmed_chunks_ns: int
    peak_kernel_array_bytes_bound: int


@dataclass(frozen=True, slots=True)
class BatchResult:
    requested_mode: BatchMode
    method: PricingMethod
    chunk_size: int
    valuation_date: date
    settlement_date: date
    snapshot_id: str | None
    rows: tuple[BatchRow, ...]
    schedule_cache: CacheStats
    discount_cache: CacheStats
    fixing_projection_cache: CacheStats
    timings: BatchTimings | None = None


class _Cache[K, V]:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.data: OrderedDict[K, V] = OrderedDict()
        self.hits = self.misses = 0

    def get(self, key: K, build: Callable[[], V]) -> V:
        if key in self.data:
            self.hits += 1
            self.data.move_to_end(key)
            return self.data[key]
        self.misses += 1
        value = build()
        self.data[key] = value
        if len(self.data) > self.capacity:
            self.data.popitem(last=False)
        return value

    def stats(self, profile: bool) -> CacheStats:
        footprint = None
        if profile:
            footprint = getsizeof(self.data) + sum(
                getsizeof(key) + getsizeof(value) for key, value in self.data.items()
            )
        return CacheStats(self.hits, self.misses, len(self.data), self.capacity, footprint)


def schedule_signature(bond: BondSpec) -> tuple:
    """All model fields except identifiers and terms that cannot affect schedule dates."""
    return tuple(getattr(bond, field) for field in _SCHEDULE_FIELDS[type(bond)])


@dataclass(slots=True)
class _Prepared:
    flows: tuple[CashFlow, ...]
    accruals: tuple[Accrual, ...]
    curve_id: str | None
    accrued: Decimal
    accrued_100: Decimal
    discounts: list[tuple[Decimal, Decimal, Decimal]]

    @property
    def flow_count(self) -> int:
        return len(self.flows)


@dataclass(frozen=True, slots=True)
class _CompactPlan:
    fractions: tuple[Decimal | None, ...]  # None is principal, never an accrued coupon.
    earned: tuple[Decimal, ...]
    curve_id: str | None
    factors: tuple[float, ...]
    fallback: str | None


@dataclass(slots=True)
class _CompactPrepared:
    flow_count: int
    curve_id: str | None
    accrued: Decimal
    accrued_100: Decimal


def _compact_plan(bond, schedule, market, settlement, discounts):
    terms = sorted(
        (period.payment_date, period.accrual_end, "COUPON", period)
        for period in schedule.periods
        if period.payment_date > settlement
    )
    if schedule.redemption_payment_date > settlement:
        terms.append((schedule.redemption_payment_date, bond.maturity_date, "PRINCIPAL", None))
        terms.sort(key=lambda entry: entry[:3])
    if not terms:
        return _CompactPlan((), (), None, (), None)
    if len(terms) > 256:
        return _CompactPlan((), (), None, (), "LONG_CASH_FLOW_SEGMENT")
    curve = market.get_discount_curve(bond.currency)
    curve_id = curve.curve_id
    at_settlement = discounts.get(
        (curve_id, settlement), lambda: discount_factor(curve, settlement)
    )
    fractions, earned, factors = [], [], []
    for payment, _, _, period in terms:
        factor = discounts.get((curve_id, payment), lambda day=payment: discount_factor(curve, day))
        effective = float(factor / at_settlement)
        if not 1e-100 <= effective <= 1e100:
            return _CompactPlan((), (), curve_id, (), "BINARY64_RANGE")
        factors.append(effective)
        fractions.append(period.year_fraction if period is not None else None)
        if period is None or settlement <= period.accrual_start:
            continue
        through = min(settlement, period.accrual_end)
        earned.append(
            period.year_fraction
            if through == period.accrual_end
            else year_fraction(
                period.accrual_start,
                through,
                bond.day_count,
                reference_periods=period.reference_periods,
                coupon_frequency=period.frequency,
                end_of_month=bond.end_of_month,
            )
        )
    return _CompactPlan(tuple(fractions), tuple(earned), curve_id, tuple(factors), None)


def _prepare_compact(bond, plan):
    face = bond.face_value
    reason = plan.fallback
    if (plan.fractions or reason) and not Decimal("1e-60") <= face <= Decimal("1e60"):
        reason = "EXTREME_NOTIONAL"
    if reason is not None:
        return _CompactPrepared(0, plan.curve_id, _ZERO, _ZERO), (), (), reason

    # Compute the original exact three-factor product once per distinct year fraction.
    # Decimal equality alone can collapse different scales, so keep the exponent in the key.
    coupons = {}

    def coupon(fraction):
        key = fraction.as_tuple()
        if key not in coupons:
            coupons[key] = coupon_amount(face, bond.coupon_rate, fraction)
        return coupons[key]

    amounts = []
    for fraction in plan.fractions:
        if fraction is None:
            try:
                amount = bond.redemption_amount
            except DecimalException as exc:
                raise NumericalDomainError(
                    "Redemption amount exceeds the supported arithmetic domain."
                ) from exc
        else:
            amount = coupon(fraction)
        value = float(amount)
        if amount and not 1e-120 <= value <= 1e120:
            return _CompactPrepared(0, plan.curve_id, _ZERO, _ZERO), (), (), "BINARY64_RANGE"
        amounts.append(value)
    accrued = sum((coupon(fraction) for fraction in plan.earned), _ZERO)
    item = _CompactPrepared(len(amounts), plan.curve_id, accrued, accrued.scaleb(2) / face)
    if accrued and not 1e-120 <= float(accrued) <= 1e120:
        return item, (), (), "BINARY64_RANGE"
    return item, amounts, plan.factors, None


def _from_reference(result: PricingResult, details: bool) -> BatchPrice:
    return BatchPrice(
        result.currency,
        result.status,
        result.discount_curve_id,
        result.face_value,
        result.dirty_monetary_price,
        result.clean_monetary_price,
        result.accrued_interest,
        result.dirty_per_100,
        result.clean_per_100,
        result.accrued_per_100,
        result.eligible_cash_flow_count,
        result.present_values if details else None,
        result.accruals if details else None,
    )


def _qualify(bond: BondSpec, item: _Prepared) -> tuple[list[float], list[float], str | None]:
    if not item.flows:
        return [], [], None
    if not Decimal("1e-60") <= bond.face_value <= Decimal("1e60"):
        return [], [], "EXTREME_NOTIONAL"
    if len(item.flows) > 256:
        return [], [], "LONG_CASH_FLOW_SEGMENT"
    amounts, factors = [], []
    for flow, (_, _, effective) in zip(item.flows, item.discounts, strict=True):
        if flow.amount < 0:
            return [], [], "SIGNED_CASH_FLOWS"
        amount, df = float(flow.amount), float(effective)
        if (flow.amount and not 1e-120 <= amount <= 1e120) or not 1e-100 <= df <= 1e100:
            return [], [], "BINARY64_RANGE"
        amounts.append(amount)
        factors.append(df)
    if item.accrued and not 1e-120 <= float(item.accrued) <= 1e120:
        return [], [], "BINARY64_RANGE"
    return amounts, factors, None


def _optimized(
    bond: BondSpec,
    item: _Prepared | _CompactPrepared,
    pvs: np.ndarray,
    dirty: float,
    details: bool,
) -> BatchPrice:
    # Subtraction and scaling use Decimal to maintain the reference quote conventions.
    amount = Decimal(str(dirty)) if item.flow_count else _ZERO
    dirty_100 = amount.scaleb(2) / bond.face_value
    rows = None
    if isinstance(item, _Prepared) and details:
        rows = tuple(
            PresentValue(flow, *discounts, Decimal(str(float(pv))) if pv else _ZERO)
            for flow, discounts, pv in zip(item.flows, item.discounts, pvs, strict=True)
        )
    return BatchPrice(
        bond.currency,
        PricingStatus.ACTIVE if item.flow_count else PricingStatus.INACTIVE,
        item.curve_id,
        bond.face_value,
        amount,
        amount - item.accrued,
        item.accrued,
        dirty_100,
        dirty_100 - item.accrued_100,
        item.accrued_100,
        item.flow_count,
        rows,
        item.accruals if isinstance(item, _Prepared) and details else None,
    )


def price_batch(
    bonds: Iterable[BondSpec],
    market: MarketDataStore | None,
    context: ValuationContext,
    *,
    mode: BatchMode = BatchMode.AUTO,
    chunk_size: int = 1000,
    include_details: bool = False,
    error_policy: ErrorPolicy = ErrorPolicy.FAIL_FAST,
    annual_yield: Decimal | None = None,
    compounding_frequency: int | None = None,
    profile: bool = False,
) -> BatchResult:
    """Price using built-in calendars. Each position is retained even for duplicate IDs.

    AUTO and OPTIMIZED allow reported Decimal fallback. Explicit yields always use Decimal.
    """
    try:
        mode, error_policy = BatchMode(mode), ErrorPolicy(error_policy)
    except ValueError as exc:
        raise UnsupportedConventionError(str(exc)) from exc
    if type(chunk_size) is not int or chunk_size <= 0:
        raise InvalidBondTermsError("Batch chunk_size must be a positive integer.")
    if annual_yield is None and compounding_frequency is not None:
        raise UnsupportedConventionError("Compounding frequency belongs to explicit yield.")
    if context.rounding_policy.working_precision != 28:
        raise UnsupportedConventionError("Batch pricing requires working_precision=28.")
    if market is not None:
        market.validate_context(context)
    return _run_batch(
        bonds,
        market,
        context,
        mode,
        chunk_size,
        include_details,
        error_policy,
        annual_yield,
        compounding_frequency,
        profile,
    )


def _run_batch(
    bonds,
    market,
    context,
    mode,
    chunk_size,
    details,
    policy,
    annual_yield,
    frequency,
    profile,
) -> BatchResult:
    schedules = _Cache(2048)
    compact_plans = _Cache(256)
    discounts = _Cache(8192)
    rates = _Cache(8192)
    rows = []
    phase_ns = [0, 0, 0]
    first_chunk_ns = warmed_chunks_ns = array_bytes = 0
    portfolio = iter(bonds)
    settlement = context.settlement_date

    def coupon_rate(bond, period, store):
        key = (
            bond.currency,
            bond.reference_index,
            period.fixing_date,
            period.reset_date,
            period.projection_end,
        )
        return rates.get(key, lambda: _reference_rate(bond, period, store))

    def prepare(bond):
        if settlement < bond.issue_date:
            raise InvalidDateRangeError(
                "Settlement before issue is outside the supported entitlement policy."
            )
        signature = schedule_signature(bond)
        schedule = schedules.get(signature, lambda: generate_coupon_schedule(bond))
        if not details and isinstance(bond, (FixedRateBond, ZeroCouponBond)):
            plan = compact_plans.get(
                signature, lambda: _compact_plan(bond, schedule, market, settlement, discounts)
            )
            return _prepare_compact(bond, plan)
        flows = _cash_flows_for_schedule(bond, schedule, settlement, market, coupon_rate)
        accrued_rows = _accruals(bond, settlement, flows)
        accrued = sum((entry.amount for entry in accrued_rows), _ZERO)
        factors = []
        curve_id = None
        if flows:
            curve = market.get_discount_curve(bond.currency)
            curve_id = curve.curve_id
            at_settlement = discounts.get(
                (curve_id, settlement), lambda: discount_factor(curve, settlement)
            )
            for flow in flows:
                payment = flow.payment_date
                factor = discounts.get(
                    (curve_id, payment), lambda day=payment: discount_factor(curve, day)
                )
                factors.append((factor, at_settlement, factor / at_settlement))
        item = _Prepared(
            flows, accrued_rows, curve_id, accrued, accrued.scaleb(2) / bond.face_value, factors
        )
        cash, dfs, reason = _qualify(bond, item)
        return item, cash, dfs, reason

    def error(index, bond, exc, reason=None):
        bond_id = getattr(bond, "bond_id", None)
        name = "NumericalDomainError" if isinstance(exc, DecimalException) else type(exc).__name__
        if policy is ErrorPolicy.FAIL_FAST:
            raise BatchPricingError(
                f"Position {index} ({bond_id}): {name}: {exc}",
                context={"position": index, "bond_id": bond_id, "error_type": name},
            ) from exc
        return BatchRow(
            index,
            bond_id,
            ExecutionPath.ERROR,
            fallback_reason=reason,
            error_type=name,
            error=str(exc),
        )

    def reference(index, bond, reason=None, timings=None):
        try:
            result = (
                price_bond(bond, market, context, _timings_ns=timings)
                if annual_yield is None
                else price_from_yield(
                    bond,
                    annual_yield,
                    context,
                    market=market,
                    compounding_frequency=frequency,
                    _timings_ns=timings,
                )
            )
            path = ExecutionPath.FALLBACK if reason else ExecutionPath.REFERENCE
            started = perf_counter_ns() if timings is not None else 0
            row = BatchRow(index, bond.bond_id, path, _from_reference(result, details), reason)
            if timings is not None:
                timings[2] += perf_counter_ns() - started
            return row
        except (BondEngineError, DecimalException) as exc:
            return error(index, bond, exc, reason)

    while chunk := tuple(islice(portfolio, chunk_size)):
        first = len(rows)
        if mode is BatchMode.REFERENCE or annual_yield is not None or market is None:
            started = perf_counter_ns() if profile else 0
            for index, bond in enumerate(chunk, first):
                if type(bond) not in _BOND_TYPES:
                    rows.append(
                        error(index, bond, InvalidBondTermsError("Expected an immutable BondSpec."))
                    )
                else:
                    reason = (
                        "EXPLICIT_YIELD_REFERENCE_ONLY"
                        if annual_yield is not None and mode is not BatchMode.REFERENCE
                        else None
                    )
                    rows.append(reference(index, bond, reason, phase_ns if profile else None))
            if profile:
                elapsed = perf_counter_ns() - started
                if first == 0:
                    first_chunk_ns = elapsed
                else:
                    warmed_chunks_ns += elapsed
            continue

        start = perf_counter_ns()
        plans = []
        amounts, factors, offsets = [], [], []
        with localcontext(working_context()):
            for index, bond in enumerate(chunk, first):
                try:
                    if type(bond) not in _BOND_TYPES:
                        raise InvalidBondTermsError("Expected an immutable BondSpec.")
                    item, cash, dfs, reason = prepare(bond)
                except (BondEngineError, DecimalException) as exc:
                    # Do not emit later positions before any earlier fallback/rejection.
                    plans.append((index, bond, exc, None, None))
                    continue
                span = None
                if cash:
                    offset = len(amounts)
                    span = (offset, offset + len(cash), len(offsets))
                    offsets.append(offset)
                    amounts.extend(cash)
                    factors.extend(dfs)
                plans.append((index, bond, item, span, reason))
        prepared = perf_counter_ns()
        pvs = np.asarray(amounts, dtype=np.float64) * np.asarray(factors, dtype=np.float64)
        totals = np.add.reduceat(pvs, offsets) if offsets else np.empty(0, dtype=np.float64)
        array_bytes = max(array_bytes, 3 * pvs.nbytes + 2 * totals.nbytes)
        computed = perf_counter_ns()
        with localcontext(working_context()):
            for index, bond, item, span, reason in plans:
                if isinstance(item, Exception):
                    rows.append(error(index, bond, item))
                    continue
                pv_slice = pvs[:0]
                dirty = 0.0
                if span is not None:
                    left, right, position = span
                    dirty = float(totals[position])
                    pv_slice = pvs[left:right]
                    if not np.isfinite(dirty):
                        reason = "BINARY64_RANGE"
                    elif dirty and abs(dirty - float(item.accrued)) < dirty / 4:
                        reason = "CLEAN_CANCELLATION"
                if reason:
                    rows.append(reference(index, bond, reason))
                else:
                    result = _optimized(bond, item, pv_slice, dirty, details)
                    rows.append(BatchRow(index, bond.bond_id, ExecutionPath.OPTIMIZED, result))
        phase_ns[0] += prepared - start
        phase_ns[1] += computed - prepared
        finished = perf_counter_ns()
        phase_ns[2] += finished - computed
        if first == 0:
            first_chunk_ns = finished - start
        else:
            warmed_chunks_ns += finished - start
    method = PricingMethod.MARKET_CURVE if annual_yield is None else PricingMethod.EXPLICIT_YIELD
    return BatchResult(
        mode,
        method,
        chunk_size,
        context.valuation_date,
        settlement,
        market.snapshot.snapshot_id if market else None,
        tuple(rows),
        schedules.stats(profile),
        discounts.stats(profile),
        rates.stats(profile),
        BatchTimings(*phase_ns, first_chunk_ns, warmed_chunks_ns, array_bytes) if profile else None,
    )
