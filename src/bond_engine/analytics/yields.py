"""Implied yields and analytical derivatives for the reference timing model."""

from contextlib import suppress
from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum
from typing import Literal

from bond_engine.conventions import year_fraction
from bond_engine.conventions.compounding import time_discount
from bond_engine.market_data import MarketDataStore
from bond_engine.models.bonds import BondSpec, FixedRateBond
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import BondType, CompoundingConvention, DayCountConvention
from bond_engine.models.exceptions import NumericalDomainError, UnsupportedConventionError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingResult, price_from_yield

BP = Decimal("0.0001")
_ZERO = Decimal(0)


class SolverStatus(StrEnum):
    CONVERGED = "CONVERGED"
    INVALID_TARGET = "INVALID_TARGET"
    INACTIVE = "INACTIVE"
    UNSUPPORTED_CASH_FLOWS = "UNSUPPORTED_CASH_FLOWS"
    NO_BRACKET = "NO_BRACKET"
    NUMERICAL_FAILURE = "NUMERICAL_FAILURE"
    ITERATION_LIMIT = "ITERATION_LIMIT"


@dataclass(frozen=True, slots=True)
class YieldRequest:
    target_price: Decimal
    quote_basis: Literal["PER_100", "TOTAL_MONETARY"] = "PER_100"
    price_type: Literal["CLEAN", "DIRTY"] = "DIRTY"
    max_iterations: int = 512
    max_expansions: int = 512


@dataclass(frozen=True, slots=True)
class YieldResult:
    request: YieldRequest
    status: SolverStatus
    annual_yield: Decimal | None = None
    iterations: int = 0
    bracket_expansions: int = 0
    residual_per_100: Decimal | None = None
    target_dirty_per_100: Decimal | None = None


@dataclass(frozen=True, slots=True)
class YieldRisk:
    dirty_price: Decimal
    macaulay_duration: Decimal | None
    yield_duration: Decimal | None
    convexity: Decimal | None
    dv01_analytic: Decimal
    dv01_central: Decimal | None
    dv01_analytic_per_100: Decimal
    dv01_central_per_100: Decimal | None
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class YieldCashFlows:
    """Frozen monetary obligations, with the same timing model as explicit pricing."""

    base_price: PricingResult
    terms: tuple[tuple[Decimal, Decimal], ...]  # (amount, time in years)
    convention: CompoundingConvention
    day_count: DayCountConvention
    frequency: int | None

    def present_values(self, annual_yield: Decimal) -> tuple[Decimal, ...]:
        if not isinstance(annual_yield, Decimal) or not annual_yield.is_finite():
            raise NumericalDomainError("Yield must be a finite Decimal.")
        with localcontext(working_context()):
            try:
                return tuple(
                    amount * time_discount(annual_yield, time, self.convention, self.frequency)
                    for amount, time in self.terms
                )
            except DecimalException as exc:
                raise NumericalDomainError(
                    "Yield price exceeded Decimal arithmetic limits."
                ) from exc

    def dirty_price(self, annual_yield: Decimal) -> Decimal:
        with localcontext(working_context()):
            try:
                return sum(self.present_values(annual_yield), _ZERO)
            except DecimalException as exc:
                raise NumericalDomainError(
                    "Yield PV sum exceeded Decimal arithmetic limits."
                ) from exc


def _price_and_slope(book: YieldCashFlows, rate: Decimal) -> tuple[Decimal, Decimal | None]:
    """Evaluate the monetary price and its analytical first derivative."""
    values = book.present_values(rate)
    price = sum(values, _ZERO)
    try:
        if book.convention is CompoundingConvention.PERIODIC:
            base = (book.frequency + rate) / book.frequency
            slope = -sum(
                (pv * time / base for (_, time), pv in zip(book.terms, values, strict=True)), _ZERO
            )
        elif book.convention is CompoundingConvention.SIMPLE:
            slope = -sum(
                (
                    pv * time / rate.fma(time, Decimal(1))
                    for (_, time), pv in zip(book.terms, values, strict=True)
                ),
                _ZERO,
            )
        else:
            slope = -sum(
                (pv * time for (_, time), pv in zip(book.terms, values, strict=True)), _ZERO
            )
    except DecimalException:
        return price, None
    return price, slope


def _newton_candidate(
    rate: Decimal, residual: Decimal, slope: Decimal | None, lower: Decimal, upper: Decimal
) -> Decimal | None:
    if slope is None or not slope.is_finite() or slope >= 0:
        return None
    try:
        step = residual / slope
        candidate = rate - step
    except DecimalException:
        return None
    if lower < candidate < upper and candidate != rate and abs(step) <= (upper - lower) / 2:
        return candidate
    return None


def prepare_yield(
    result: PricingResult, context: ValuationContext, *, compounding_frequency: int | None = None
) -> YieldCashFlows:
    """Reuse priced obligations, including frozen observed or projected floating coupons."""
    if (result.valuation_date, result.settlement_date) != (
        context.valuation_date,
        context.settlement_date,
    ) or (result.snapshot_id is not None and result.snapshot_id != context.snapshot_id):
        raise UnsupportedConventionError("Yield context must match the priced dates and snapshot.")
    basis, convention = context.yield_day_count, context.yield_compounding
    if basis is None or basis is DayCountConvention.ACT_ACT_ICMA:
        raise UnsupportedConventionError("Yield analytics require a declared non-ICMA yield basis.")
    if (result.working_precision, context.rounding_policy.working_precision) != (28, 28):
        raise UnsupportedConventionError("Reference yield analytics require working_precision=28.")
    if convention is CompoundingConvention.PERIODIC:
        if type(compounding_frequency) is not int or compounding_frequency <= 0:
            raise NumericalDomainError(
                "Periodic compounding requires a positive integer frequency."
            )
    elif compounding_frequency is not None:
        raise UnsupportedConventionError("Compounding frequency applies only to periodic yield.")
    return YieldCashFlows(
        result,
        tuple(
            (
                row.cash_flow.amount,
                year_fraction(result.settlement_date, row.cash_flow.payment_date, basis),
            )
            for row in result.present_values
        ),
        convention,
        basis,
        compounding_frequency,
    )


def solve_implied_yield(book: YieldCashFlows, request: YieldRequest) -> YieldResult:
    """Solve a unique positive-price target with a safeguarded Decimal iteration."""
    if (
        not isinstance(request.target_price, Decimal)
        or not request.target_price.is_finite()
        or request.target_price <= 0
        or request.quote_basis not in ("PER_100", "TOTAL_MONETARY")
        or request.price_type not in ("CLEAN", "DIRTY")
    ):
        return YieldResult(request, SolverStatus.INVALID_TARGET)
    if any(type(n) is not int or n < 0 for n in (request.max_iterations, request.max_expansions)):
        raise NumericalDomainError("Solver limits must be nonnegative integers.")
    if not book.terms:
        return YieldResult(request, SolverStatus.INACTIVE)
    if any(amount < 0 or time <= 0 for amount, time in book.terms) or not any(
        amount > 0 for amount, _ in book.terms
    ):
        return YieldResult(request, SolverStatus.UNSUPPORTED_CASH_FLOWS)
    with localcontext(working_context()):
        try:
            return _solve(book, request)
        except (DecimalException, NumericalDomainError):
            return YieldResult(request, SolverStatus.NUMERICAL_FAILURE)


def _solve(book: YieldCashFlows, request: YieldRequest) -> YieldResult:
    base = book.base_price
    target = request.target_price
    if request.quote_basis == "TOTAL_MONETARY":
        target = target.scaleb(2) / base.face_value
    if request.price_type == "CLEAN":
        target += base.accrued_per_100
    if target <= 0 or not target.is_finite():
        return YieldResult(request, SolverStatus.INVALID_TARGET, target_dirty_per_100=target)

    def residual(rate: Decimal) -> Decimal:
        return book.dirty_price(rate).scaleb(2) / base.face_value - target

    initial = residual(_ZERO)
    if initial == 0:
        return YieldResult(
            request,
            SolverStatus.CONVERGED,
            _ZERO,
            residual_per_100=initial,
            target_dirty_per_100=target,
        )
    limit = simple_max_time = None
    if book.convention is CompoundingConvention.PERIODIC:
        limit = Decimal(-book.frequency)
    elif book.convention is CompoundingConvention.SIMPLE:
        simple_max_time = max(time for _, time in book.terms)
        limit = -1 / simple_max_time
    point, value = _ZERO, initial
    for expansion in range(1, request.max_expansions + 1):
        if initial > 0:
            trial = point * 2 if point else Decimal("0.01")
        elif limit is not None:
            trial = (point + limit) / 2
        else:
            trial = point * 2 if point else Decimal("-0.01")
        if trial in (point, limit) or (
            simple_max_time is not None and trial.fma(simple_max_time, Decimal(1)) <= 0
        ):
            return YieldResult(
                request,
                SolverStatus.NO_BRACKET,
                bracket_expansions=expansion - 1,
                residual_per_100=value,
                target_dirty_per_100=target,
            )
        try:
            trial_value = residual(trial)
        except NumericalDomainError:
            return YieldResult(
                request,
                SolverStatus.NUMERICAL_FAILURE,
                bracket_expansions=expansion,
                residual_per_100=value,
                target_dirty_per_100=target,
            )
        if trial_value == 0:
            return YieldResult(
                request,
                SolverStatus.CONVERGED,
                trial,
                bracket_expansions=expansion,
                residual_per_100=trial_value,
                target_dirty_per_100=target,
            )
        if (trial_value > 0) != (initial > 0):
            lower, upper = sorted((point, trial))
            break
        point, value = trial, trial_value
    else:
        return YieldResult(
            request,
            SolverStatus.NO_BRACKET,
            bracket_expansions=request.max_expansions,
            residual_per_100=value,
            target_dirty_per_100=target,
        )
    tolerance = max(min(Decimal("1e-18"), target * Decimal("1e-10")), target * Decimal("1e-18"))
    mid = (lower + upper) / 2
    for iteration in range(1, request.max_iterations + 1):
        try:
            price, slope = _price_and_slope(book, mid)
            value = price.scaleb(2) / base.face_value - target
        except NumericalDomainError:
            return YieldResult(
                request,
                SolverStatus.NUMERICAL_FAILURE,
                iterations=iteration,
                bracket_expansions=expansion,
                target_dirty_per_100=target,
            )
        if value == 0 or (
            abs(value) <= tolerance and upper - lower <= Decimal("1e-20") * max(1, abs(mid))
        ):
            return YieldResult(
                request, SolverStatus.CONVERGED, mid, iteration, expansion, value, target
            )
        if abs(value) <= tolerance:
            # Certify the original yield-width tolerance around the candidate. Monotonicity
            # makes a one-sided probe sufficient because mid already supplies the other sign.
            width = Decimal("1e-20") * max(1, abs(mid))
            probe = min(upper, mid + width / 2) if value > 0 else max(lower, mid - width / 2)
            try:
                crosses = probe != mid and (
                    (residual(probe) <= 0) if value > 0 else (residual(probe) >= 0)
                )
            except (DecimalException, NumericalDomainError):
                crosses = False
            if crosses:
                return YieldResult(
                    request, SolverStatus.CONVERGED, mid, iteration, expansion, value, target
                )
        if mid in (lower, upper):
            return YieldResult(
                request,
                SolverStatus.NUMERICAL_FAILURE,
                iterations=iteration,
                bracket_expansions=expansion,
                residual_per_100=value,
                target_dirty_per_100=target,
            )
        if value > 0:
            lower = mid
        else:
            upper = mid
        candidate = None
        if slope is not None and iteration % 8:
            with suppress(DecimalException):
                candidate = _newton_candidate(
                    mid, value, slope.scaleb(2) / base.face_value, lower, upper
                )
        # A periodic midpoint guarantees contraction even for a series of poor Newton steps.
        mid = candidate if candidate is not None else (lower + upper) / 2
    return YieldResult(
        request,
        SolverStatus.ITERATION_LIMIT,
        iterations=request.max_iterations,
        bracket_expansions=expansion,
        residual_per_100=value,
        target_dirty_per_100=target,
    )


def implied_yield(
    bond: BondSpec,
    context: ValuationContext,
    request: YieldRequest,
    *,
    market: MarketDataStore | None = None,
    compounding_frequency: int | None = None,
) -> YieldResult:
    result = price_from_yield(
        bond, _ZERO, context, market=market, compounding_frequency=compounding_frequency
    )
    return solve_implied_yield(
        prepare_yield(result, context, compounding_frequency=compounding_frequency), request
    )


def current_yield(bond: BondSpec, result: PricingResult) -> Decimal | None:
    """Annual fixed coupon run rate over clean value when the quote is positive."""
    if result.clean_monetary_price <= 0 or bond.bond_type is BondType.FLOATING_RATE:
        return None
    with localcontext(working_context()):
        return (
            bond.face_value * bond.coupon_rate / result.clean_monetary_price
            if isinstance(bond, FixedRateBond)
            else _ZERO
        )


def yield_risk(book: YieldCashFlows, annual_yield: Decimal) -> YieldRisk:
    """Analytical time-model sensitivities with frozen cash flows."""
    with localcontext(working_context()):
        pvs = book.present_values(annual_yield)
        dirty = sum(pvs, _ZERO)
        timing = first = second = _ZERO
        for (_, time), pv in zip(book.terms, pvs, strict=True):
            timing += time * pv
            if book.convention is CompoundingConvention.SIMPLE:
                base = annual_yield.fma(time, Decimal(1))
                slope, curvature = time / base, 2 * (time / base) ** 2
            elif book.convention is CompoundingConvention.PERIODIC:
                base = (book.frequency + annual_yield) / book.frequency
                slope = time / base
                curvature = time * (time + 1 / Decimal(book.frequency)) / base**2
            else:
                slope, curvature = time, time**2
            first += pv * slope
            second += pv * curvature
        diagnostics = []
        if book.base_price.bond_type is BondType.FLOATING_RATE:
            diagnostics.append("Frozen snapshot coupon amounts, including any projected coupons.")
        normalizable = dirty > 0 and not any(amount < 0 for amount, _ in book.terms)
        if not normalizable:
            diagnostics.append(
                "Normalized timing and risk unavailable for signed or nonpositive PVs."
            )
        central = None
        try:
            central = (
                book.dirty_price(annual_yield - BP) - book.dirty_price(annual_yield + BP)
            ) / 2
        except NumericalDomainError:
            diagnostics.append(
                "Central DV01 unavailable: at least one full 1 bp bump is outside the domain."
            )
        face = book.base_price.face_value
        analytic = first * BP
        return YieldRisk(
            dirty,
            timing / dirty if normalizable else None,
            first / dirty if normalizable else None,
            second / dirty if normalizable else None,
            analytic,
            central,
            analytic.scaleb(2) / face,
            None if central is None else central.scaleb(2) / face,
            tuple(diagnostics),
        )
