"""Deterministic evaluation of supplied curves and simple period forwards."""

from bisect import bisect_left, bisect_right
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from operator import attrgetter

from bond_engine.conventions import add_months, year_fraction
from bond_engine.conventions.compounding import time_discount
from bond_engine.market_data.models import CurveNode, InterestRateCurve, ProjectionCurveBinding
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import (
    CompoundingConvention,
    CurveValueType,
    DayCountConvention,
    ExtrapolationPolicy,
    InterpolationPolicy,
)
from bond_engine.models.exceptions import (
    InvalidDateRangeError,
    InvalidMarketDataError,
    NumericalDomainError,
    UnsupportedInterpolationError,
)

_NODE_DATE = attrgetter("node_date")
_TIME_BASES = (
    DayCountConvention.ACT_360,
    DayCountConvention.ACT_365F,
    DayCountConvention.ACT_ACT_ISDA,
)


def _time(curve: InterestRateCurve, value: date) -> Decimal:
    if curve.day_count not in _TIME_BASES:
        raise UnsupportedInterpolationError(
            "Curve time requires ACT/360, ACT/365F, or ACT/ACT ISDA."
        )
    return year_fraction(curve.as_of_date, value, curve.day_count)


def _weight(curve: InterestRateCurve, left: CurveNode, right: CurveNode, value: date) -> Decimal:
    left_time = _time(curve, left.node_date)
    return (_time(curve, value) - left_time) / (_time(curve, right.node_date) - left_time)


def _linear_zero(curve: InterestRateCurve, value: date) -> Decimal:
    nodes = curve.nodes
    index = bisect_left(nodes, value, key=_NODE_DATE)
    if index < len(nodes) and nodes[index].node_date == value:
        return nodes[index].value
    if 0 < index < len(nodes):
        left, right = nodes[index - 1 : index + 1]
    elif curve.extrapolation is ExtrapolationPolicy.FLAT_ZERO:
        return nodes[0 if index == 0 else -1].value
    elif curve.extrapolation is ExtrapolationPolicy.LINEAR_ZERO and len(nodes) >= 2:
        left, right = nodes[:2] if index == 0 else nodes[-2:]
    else:
        raise UnsupportedInterpolationError(
            "Zero rate outside nodes under the declared extrapolation."
        )
    return left.value + _weight(curve, left, right, value) * (right.value - left.value)


def _log_linear_df(curve: InterestRateCurve, value: date) -> Decimal:
    nodes = curve.nodes
    index = bisect_left(nodes, value, key=_NODE_DATE)
    if index < len(nodes) and nodes[index].node_date == value:
        return nodes[index].value
    if index == len(nodes):
        last = nodes[-1]
        if (
            curve.extrapolation is not ExtrapolationPolicy.FLAT_ZERO
            or last.node_date == curve.as_of_date
        ):
            raise UnsupportedInterpolationError(
                "Discount factor outside nodes under the declared extrapolation."
            )
        return (last.value.ln() * (_time(curve, value) / _time(curve, last.node_date))).exp()
    left = nodes[index - 1] if index else CurveNode(node_date=curve.as_of_date, value=Decimal(1))
    right = nodes[index]
    log_left = left.value.ln()
    return (log_left + _weight(curve, left, right, value) * (right.value.ln() - log_left)).exp()


def _zero_to_discount(curve: InterestRateCurve, rate: Decimal, time: Decimal) -> Decimal:
    if curve.compounding is CompoundingConvention.PERIODIC and curve.compounding_frequency is None:
        raise InvalidMarketDataError("Periodic zero-rate curves require compounding_frequency.")
    return time_discount(rate, time, curve.compounding, curve.compounding_frequency)


def discount_factor(curve: InterestRateCurve, value: date) -> Decimal:
    """Evaluate an anchor-relative DF on a supported discount-factor or zero-rate curve."""
    if value < curve.as_of_date:
        raise InvalidDateRangeError("Curve evaluation cannot precede its as_of_date.")
    pair = curve.value_type, curve.interpolation
    if pair not in (
        (CurveValueType.DISCOUNT_FACTOR, InterpolationPolicy.LOG_LINEAR_DF),
        (CurveValueType.ZERO_RATE, InterpolationPolicy.LINEAR_ZERO),
    ):
        raise UnsupportedInterpolationError(
            "Unsupported representation or interpolation for discount factors."
        )
    if (
        curve.value_type is CurveValueType.DISCOUNT_FACTOR
        and curve.extrapolation is ExtrapolationPolicy.LINEAR_ZERO
    ):
        raise UnsupportedInterpolationError("DF curves support NONE or FLAT_ZERO extrapolation.")
    with localcontext(working_context()):
        try:
            time = _time(curve, value)
            if value == curve.as_of_date:
                return Decimal(1)
            if curve.value_type is CurveValueType.DISCOUNT_FACTOR:
                result = _log_linear_df(curve, value)
            else:
                result = _zero_to_discount(curve, _linear_zero(curve, value), time)
        except DecimalException as exc:
            raise NumericalDomainError(
                "Discount factor exceeds the supported arithmetic domain."
            ) from exc
        if not result.is_finite() or result <= 0:
            raise NumericalDomainError(
                "Computed discount factor must be strictly positive and finite."
            )
        return result


def _quoted_forward(curve: InterestRateCurve, start: date, end: date) -> Decimal:
    if (
        curve.interpolation is not InterpolationPolicy.PIECEWISE_CONSTANT_FORWARD
        or curve.extrapolation is not ExtrapolationPolicy.NONE
        or curve.compounding is not CompoundingConvention.SIMPLE
    ):
        raise UnsupportedInterpolationError(
            "Quoted forwards require SIMPLE, PIECEWISE_CONSTANT_FORWARD and NONE."
        )
    tenor = curve.forward_tenor_months
    if tenor is None or add_months(start, tenor) != end:
        raise InvalidMarketDataError(
            "Quoted forwards require an exact match to the declared month tenor."
        )
    nodes = curve.nodes
    if start < nodes[0].node_date or start > nodes[-1].node_date:
        raise UnsupportedInterpolationError("Forward start is outside the quoted start-date range.")
    return nodes[bisect_right(nodes, start, key=_NODE_DATE) - 1].value


def project_reference_rate(binding: ProjectionCurveBinding, start: date, end: date) -> Decimal:
    """Project the simple reference-index rate for a strictly positive interval."""
    curve = binding.curve
    if start < curve.as_of_date or end <= start:
        raise InvalidDateRangeError("Projection requires as_of_date <= start < end.")
    if binding.index_day_count not in _TIME_BASES:
        raise InvalidMarketDataError(
            "Projection requires an explicit ACT/360, ACT/365F or ACT/ACT ISDA index basis."
        )
    if curve.value_type is CurveValueType.FORWARD_RATE:
        return _quoted_forward(curve, start, end)
    tau = year_fraction(start, end, binding.index_day_count)
    with localcontext(working_context()):
        try:
            return (discount_factor(curve, start) / discount_factor(curve, end) - 1) / tau
        except DecimalException as exc:
            raise NumericalDomainError(
                "Projected rate exceeds the supported arithmetic domain."
            ) from exc
