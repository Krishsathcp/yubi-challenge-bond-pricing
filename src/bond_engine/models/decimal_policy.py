"""Working arithmetic policy independent of the ambient Decimal context."""

from decimal import ROUND_HALF_EVEN, Context, DivisionByZero, InvalidOperation, Overflow, Underflow


def working_context() -> Context:
    """Return a fresh, fully specified 28-significant-digit arithmetic context."""
    return Context(
        prec=28,
        rounding=ROUND_HALF_EVEN,
        Emin=-999999,
        Emax=999999,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow, Underflow],
    )
