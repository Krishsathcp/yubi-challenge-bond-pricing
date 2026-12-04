"""Discounting formulas evaluated under the caller's explicit working context."""

from decimal import Decimal

from bond_engine.models.enums import CompoundingConvention
from bond_engine.models.exceptions import NumericalDomainError


def time_discount(
    rate: Decimal, time: Decimal, convention: CompoundingConvention, frequency: int | None
) -> Decimal:
    """Evaluate a time-based discount factor under an explicit Decimal context."""
    if convention is CompoundingConvention.CONTINUOUS:
        factor = (-rate * time).exp()
    elif convention is CompoundingConvention.SIMPLE:
        denominator = rate.fma(time, Decimal(1))
        if denominator <= 0:
            raise NumericalDomainError("Simple compounding requires 1 + rate * time > 0.")
        factor = 1 / denominator
    else:
        if type(frequency) is not int or frequency <= 0:
            raise NumericalDomainError(
                "Periodic compounding requires a positive integer frequency."
            )
        if rate <= -frequency:
            raise NumericalDomainError("Periodic compounding requires rate > -frequency.")
        # Add before dividing to retain significant digits near the negative-yield boundary.
        base = (frequency + rate) / frequency
        factor = base ** (-frequency * time)
    if not factor.is_finite() or factor <= 0:
        raise NumericalDomainError("Discount factor must be finite and strictly positive.")
    return factor
