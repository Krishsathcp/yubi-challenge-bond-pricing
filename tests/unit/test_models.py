"""Unit and property-based tests for bond domain models and valuation context."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter, ValidationError

from bond_engine.models import (
    BondSpec,
    BondType,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    FixedRateBond,
    FloatingRateBond,
    StubConvention,
    ValuationContext,
    ZeroCouponBond,
)

_BOND_ADAPTER: TypeAdapter[BondSpec] = TypeAdapter(BondSpec)


def _fixed_bond_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "bond_id": "TEST-FIXED-01",
        "bond_type": BondType.FIXED_RATE,
        "currency": "USD",
        "face_value": Decimal("1000"),
        "issue_date": date(2024, 1, 15),
        "maturity_date": date(2029, 1, 15),
        "coupon_rate": Decimal("0.055"),
        "coupon_frequency": CouponFrequency.SEMIANNUAL,
        "day_count": DayCountConvention.ACT_ACT_ICMA,
        "business_day": BusinessDayConvention.MODIFIED_FOLLOWING,
        "calendar_id": "USNY",
        "settlement_lag": 2,
    }
    base.update(overrides)
    return base


@pytest.mark.unit
def test_valid_bond_constructions_and_discriminated_union() -> None:
    """Fixed-rate, zero-coupon, and floating-rate bonds parse via BondSpec union."""
    fixed = _BOND_ADAPTER.validate_python(_fixed_bond_kwargs())
    assert isinstance(fixed, FixedRateBond)
    assert fixed.redemption_amount == Decimal("1000")

    zero = _BOND_ADAPTER.validate_python(
        {
            "bond_id": "TEST-ZERO-01",
            "bond_type": "ZERO_COUPON",
            "currency": "USD",
            "face_value": "5000",
            "redemption_factor": "1.05",
            "issue_date": "2024-01-01",
            "maturity_date": "2028-01-01",
            "coupon_frequency": "ZERO",
            "day_count": "ACT/365F",
            "business_day": "FOLLOWING",
            "calendar_id": "USNY",
            "settlement_lag": 2,
        }
    )
    assert isinstance(zero, ZeroCouponBond)
    assert zero.redemption_amount == Decimal("5250.00")

    frn = _BOND_ADAPTER.validate_python(
        {
            "bond_id": "TEST-FRN-01",
            "bond_type": "FLOATING_RATE",
            "currency": "INR",
            "face_value": "100000",
            "issue_date": "2025-01-15",
            "maturity_date": "2028-01-15",
            "coupon_frequency": "QUARTERLY",
            "day_count": "ACT/365F",
            "business_day": "MODIFIED_FOLLOWING",
            "calendar_id": "INMU",
            "settlement_lag": 1,
            "reference_index": "SYNTH_MIBOR_3M",
            "spread": "-0.0025",
            "reset_frequency": "QUARTERLY",
            "fixing_lag": 1,
            "fixing_calendar_id": "INMU",
            "floor_rate": "0.01",
            "cap_rate": "0.10",
        }
    )
    assert isinstance(frn, FloatingRateBond)
    assert frn.spread == Decimal("-0.0025")


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_face", [Decimal("0"), Decimal("-100"), "NaN", "Infinity", "-Infinity"]
)
def test_invalid_face_value_rejected(bad_face: object) -> None:
    """Zero, negative, and non-finite face values are rejected."""
    with pytest.raises(ValidationError):
        FixedRateBond(**_fixed_bond_kwargs(face_value=bad_face))


@pytest.mark.unit
def test_unsupported_convention_and_incompatible_fields_rejected() -> None:
    """Unknown conventions and incompatible bond fields fail explicitly."""
    with pytest.raises(ValidationError):
        FixedRateBond(**_fixed_bond_kwargs(day_count="UNKNOWN_CONV"))

    with pytest.raises(ValidationError):
        FixedRateBond(**_fixed_bond_kwargs(coupon_frequency=CouponFrequency.ZERO))

    with pytest.raises(ValidationError):
        ZeroCouponBond(
            bond_id="Z-BAD",
            currency="USD",
            face_value=Decimal("1000"),
            issue_date=date(2024, 1, 1),
            maturity_date=date(2027, 1, 1),
            day_count=DayCountConvention.ACT_365F,
            business_day=BusinessDayConvention.FOLLOWING,
            calendar_id="USNY",
            settlement_lag=2,
            stub_convention=StubConvention.SHORT_FRONT,
        )


@pytest.mark.unit
def test_coupon_date_ordering_and_floor_cap_validation() -> None:
    """Invalid coupon date boundaries and floor > cap combinations are rejected."""
    with pytest.raises(ValidationError):
        FixedRateBond(
            **_fixed_bond_kwargs(
                first_coupon_date=date(2026, 1, 15),
                penultimate_coupon_date=date(2025, 1, 15),
            )
        )

    with pytest.raises(ValidationError):
        FixedRateBond(**_fixed_bond_kwargs(first_coupon_date=date(2023, 12, 1)))

    with pytest.raises(ValidationError):
        FloatingRateBond(
            bond_id="FRN-BAD",
            currency="USD",
            face_value=Decimal("1000"),
            issue_date=date(2025, 1, 1),
            maturity_date=date(2028, 1, 1),
            coupon_frequency=CouponFrequency.QUARTERLY,
            day_count=DayCountConvention.ACT_360,
            business_day=BusinessDayConvention.MODIFIED_FOLLOWING,
            calendar_id="USNY",
            settlement_lag=2,
            reference_index="SYNTH_SOFR_3M",
            spread=Decimal("0.01"),
            reset_frequency=CouponFrequency.QUARTERLY,
            fixing_lag=2,
            fixing_calendar_id="USNY",
            floor_rate=Decimal("0.08"),
            cap_rate=Decimal("0.05"),
        )


@pytest.mark.unit
def test_valuation_context_requires_explicit_dates_and_valid_ordering() -> None:
    """ValuationContext rejects missing dates or settlement_date < valuation_date."""
    ctx = ValuationContext(
        valuation_date=date(2026, 6, 15),
        settlement_date=date(2026, 6, 17),
        snapshot_id="SYNTH-SNAP-1",
    )
    assert ctx.settlement_date >= ctx.valuation_date

    with pytest.raises(ValidationError):
        ValuationContext(
            valuation_date=date(2026, 6, 15),
            settlement_date=date(2026, 6, 14),
            snapshot_id="SYNTH-SNAP-1",
        )

    with pytest.raises(ValidationError):
        ctx.settlement_date = date(2026, 6, 18)  # type: ignore[misc]


@pytest.mark.invariants
@given(
    face=st.decimals(
        min_value=Decimal("1"),
        max_value=Decimal("10000000"),
        allow_nan=False,
        allow_infinity=False,
        places=2,
    ),
    rate=st.decimals(
        min_value=Decimal("0"),
        max_value=Decimal("0.25"),
        allow_nan=False,
        allow_infinity=False,
        places=6,
    ),
    tenor_days=st.integers(min_value=30, max_value=3650),
)
def test_hypothesis_valid_fixed_bond_construction(
    face: Decimal,
    rate: Decimal,
    tenor_days: int,
) -> None:
    """Finite positive face value, non-negative rate, and valid dates build FixedRateBond."""
    issue = date(2025, 1, 1)
    maturity = issue + timedelta(days=tenor_days)
    bond = FixedRateBond(
        **_fixed_bond_kwargs(
            face_value=face, coupon_rate=rate, issue_date=issue, maturity_date=maturity
        )
    )
    assert bond.face_value == face
    assert bond.coupon_rate == rate
    assert bond.issue_date < bond.maturity_date
