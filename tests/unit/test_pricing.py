from decimal import ROUND_DOWN, Decimal, Inexact, localcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bond_engine.calendars import HolidayCalendar
from bond_engine.market_data import MarketDataStore, MarketSnapshot
from bond_engine.models.bonds import FixedRateBond, FloatingRateBond, ZeroCouponBond
from bond_engine.models.exceptions import (
    CurrencyMismatchError,
    InvalidDateRangeError,
    InvalidMarketDataError,
    MissingHistoricalFixingError,
    MissingMarketCurveError,
    NumericalDomainError,
    UnsupportedConventionError,
    UnsupportedInterpolationError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingStatus, price_bond, price_from_yield

BASE = dict(
    bond_id="TEST",
    currency="USD",
    face_value="1000",
    issue_date="2021-01-01",
    maturity_date="2023-01-01",
    day_count="ACT/ACT ICMA",
    calendar_id="WEEKENDS_ONLY",
    business_day="UNADJUSTED",
    settlement_lag=0,
)


def fixed(**changes):
    return FixedRateBond(**(BASE | dict(coupon_rate="0.05", coupon_frequency="ANNUAL") | changes))


def zero(**changes):
    return ZeroCouponBond(**(BASE | {"maturity_date": "2022-01-01"} | changes))


def context(settlement="2021-01-01", **changes):
    return ValuationContext(
        **(
            dict(
                valuation_date=settlement,
                settlement_date=settlement,
                snapshot_id="TEST",
                yield_day_count="ACT/365F",
                yield_compounding="PERIODIC",
            )
            | changes
        )
    )


def almost(actual, expected):
    assert abs(actual - Decimal(expected)) <= Decimal("1e-22")


@pytest.mark.unit
@pytest.mark.parametrize(
    "yield_,factor,expected",
    [
        ("0", "1", "1000"),
        ("0.25", "1", "800"),
        ("-0.2", "1", "1250"),
        ("0.25", "1.05", "840"),
        ("-0.9999999999999999999999999999", "1", "1E31"),
    ],
)
def test_one_year_zero_with_negative_yield_and_non_par_redemption(yield_, factor, expected):
    result = price_from_yield(
        zero(redemption_factor=factor), Decimal(yield_), context(), compounding_frequency=1
    )
    almost(result.dirty_monetary_price, expected)
    assert result.clean_monetary_price == result.dirty_monetary_price
    assert result.accrued_interest == 0


@pytest.mark.unit
@pytest.mark.parametrize("rate,relation", [("0.03", -1), ("0.05", 0), ("0.07", 1)])
def test_two_year_annual_formula_and_par_premium_discount(rate, relation):
    result = price_from_yield(
        fixed(coupon_rate=rate), Decimal("0.05"), context(), compounding_frequency=1
    )
    coupon = Decimal(rate) * 1000
    expected = coupon / Decimal("1.05") + (1000 + coupon) / Decimal("1.1025")
    almost(result.dirty_monetary_price, expected)
    if relation == 0:
        almost(result.dirty_per_100, 100)
    else:
        assert (result.dirty_per_100 - 100) * relation > 0


@pytest.mark.unit
def test_semiannual_par_with_matching_years_and_monetary_reconciliation():
    bond = fixed(coupon_frequency="SEMIANNUAL")
    ctx = context(yield_day_count="30E/360")
    result = price_from_yield(bond, Decimal("0.05"), ctx, compounding_frequency=2)
    almost(result.dirty_per_100, 100)
    assert result.dirty_monetary_price == sum(row.present_value for row in result.present_values)
    assert result.eligible_cash_flow_count == 5


@pytest.mark.unit
@pytest.mark.parametrize(
    "compounding,expected", [("SIMPLE", "800"), ("CONTINUOUS", "778.80078307140486824517026698")]
)
def test_other_explicit_yield_modes(compounding, expected):
    result = price_from_yield(zero(), Decimal("0.25"), context(yield_compounding=compounding))
    almost(result.dirty_monetary_price, expected)


@pytest.mark.unit
def test_market_prices_from_settlement_and_curve_currency():
    curve = dict(
        curve_id="D",
        currency="USD",
        as_of_date="2021-01-01",
        value_type="DISCOUNT_FACTOR",
        day_count="ACT/365F",
        compounding="CONTINUOUS",
        interpolation="LOG_LINEAR_DF",
        extrapolation="NONE",
        nodes=[
            {"node_date": "2021-07-01", "value": "0.95"},
            {"node_date": "2022-01-01", "value": "0.855"},
        ],
    )
    store = market(discount_curves=[curve])
    result = price_bond(zero(), store, context("2021-07-01"))
    assert result.dirty_monetary_price == 900
    assert result.present_values[0].settlement_discount_factor == Decimal("0.95")
    with pytest.raises(CurrencyMismatchError):
        price_bond(zero(currency="EUR"), store, context(), discount_curve_id="D")
    with pytest.raises(UnsupportedInterpolationError):
        price_bond(zero(maturity_date="2023-01-01"), store, context())
    with pytest.raises(InvalidMarketDataError):
        price_bond(zero(), store, context(snapshot_id="OTHER"))
    with pytest.raises(MissingMarketCurveError):
        price_bond(zero(), market(), context())


def market(**changes):
    return MarketDataStore(
        MarketSnapshot(
            **(dict(snapshot_id="TEST", as_of_date="2021-01-01", provenance="unit") | changes)
        )
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "terms,settlement,expected",
    [
        ({"day_count": "30E/360"}, "2021-07-01", "25"),
        (
            {
                "issue_date": "2024-04-15",
                "maturity_date": "2025-07-15",
                "coupon_frequency": "SEMIANNUAL",
                "stub_convention": "LONG_FRONT",
            },
            "2024-07-15",
            "12.50",
        ),
        (
            {
                "issue_date": "2024-04-15",
                "maturity_date": "2025-01-15",
                "coupon_frequency": "SEMIANNUAL",
                "stub_convention": "SHORT_FRONT",
            },
            "2024-05-15",
            "4.120879120879120879120879121",
        ),
        (
            {
                "issue_date": "2024-01-15",
                "maturity_date": "2024-10-15",
                "coupon_frequency": "SEMIANNUAL",
                "stub_convention": "SHORT_BACK",
            },
            "2024-08-15",
            "4.211956521739130434782608696",
        ),
        (
            {
                "issue_date": "2023-07-15",
                "maturity_date": "2024-10-15",
                "coupon_frequency": "SEMIANNUAL",
                "stub_convention": "LONG_BACK",
            },
            "2024-07-15",
            "25",
        ),
    ],
)
def test_hand_calculated_partial_accrual(terms, settlement, expected):
    result = price_from_yield(
        fixed(**terms), Decimal(0), context(settlement), compounding_frequency=1
    )
    almost(result.accrued_interest, expected)
    almost(result.clean_monetary_price + result.accrued_interest, result.dirty_monetary_price)


@pytest.mark.unit
@pytest.mark.parametrize(
    "roll,settlement,accrued,status",
    [
        ("FOLLOWING", "2022-01-01", "50", PricingStatus.ACTIVE),
        ("FOLLOWING", "2022-01-02", "50", PricingStatus.ACTIVE),
        ("FOLLOWING", "2022-01-03", "0", PricingStatus.INACTIVE),
        ("PRECEDING", "2021-12-31", "0", PricingStatus.INACTIVE),
        ("UNADJUSTED", "2022-01-01", "0", PricingStatus.INACTIVE),
    ],
)
def test_adjusted_maturity_entitlement(roll, settlement, accrued, status):
    result = price_from_yield(
        fixed(maturity_date="2022-01-01", business_day=roll),
        Decimal(0),
        context(settlement),
        compounding_frequency=1,
    )
    assert result.status is status
    assert result.accrued_interest == Decimal(accrued)
    assert result.dirty_monetary_price == (1050 if status is PricingStatus.ACTIVE else 0)


@pytest.mark.unit
def test_delayed_nonfinal_coupon_and_new_accrual_are_separate():
    result = price_from_yield(
        fixed(business_day="FOLLOWING"), Decimal(0), context("2022-01-02"), compounding_frequency=1
    )
    assert len(result.accruals) == 2
    assert result.accruals[0].amount == 50
    almost(result.accruals[1].amount, Decimal(50) / 365)


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "value,frequency,changes,error",
    [
        ("NaN", 1, {}, NumericalDomainError),
        ("Infinity", 1, {}, NumericalDomainError),
        ("-1", 1, {}, NumericalDomainError),
        ("0.1", None, {}, NumericalDomainError),
        ("-1", None, {"yield_compounding": "SIMPLE"}, NumericalDomainError),
        ("0", 1, {"yield_day_count": "ACT/ACT ICMA"}, UnsupportedConventionError),
        ("0", 1, {"rounding_policy": {"working_precision": 40}}, UnsupportedConventionError),
        (
            "0",
            1,
            {"valuation_date": "2020-01-01", "settlement_date": "2020-01-01"},
            InvalidDateRangeError,
        ),
    ],
)
def test_bad_yield_and_settlement_requests(value, frequency, changes, error):
    with pytest.raises(error):
        price_from_yield(
            zero(), Decimal(value), context(**changes), compounding_frequency=frequency
        )


@pytest.mark.invariants
@given(st.integers(-500, 500), st.integers(1, 200), st.integers(1, 10))
def test_monotonicity_scaling_and_caller_context(bp, move, scale):
    low = Decimal(bp).scaleb(-4)
    high = Decimal(bp + move).scaleb(-4)
    bond = fixed()
    result = price_from_yield(bond, low, context(), compounding_frequency=1)
    later = price_from_yield(bond, high, context(), compounding_frequency=1)
    scaled = price_from_yield(
        fixed(face_value=str(1000 * scale)), low, context(), compounding_frequency=1
    )
    assert result.dirty_per_100 > later.dirty_per_100
    almost(scaled.dirty_per_100, result.dirty_per_100)
    almost(scaled.dirty_monetary_price, scale * result.dirty_monetary_price)
    with localcontext(prec=2, rounding=ROUND_DOWN) as hostile:
        hostile.traps[Inexact] = True
        assert price_from_yield(bond, low, context(), compounding_frequency=1) == result


@pytest.mark.adversarial
@pytest.mark.parametrize("face", ["1e-100", "1e100"])
def test_extreme_notionals_and_long_maturity(face):
    result = price_from_yield(
        zero(face_value=face, maturity_date="2101-01-01"),
        Decimal(0),
        context(),
        compounding_frequency=1,
    )
    assert result.dirty_per_100 == 100


@pytest.mark.unit
def test_observed_negative_frn_and_missing_fixings():
    bond = FloatingRateBond(
        **(
            BASE
            | dict(
                maturity_date="2022-01-01",
                coupon_frequency="ANNUAL",
                reset_frequency="ANNUAL",
                reference_index="X",
                fixing_lag=0,
                fixing_calendar_id="WEEKENDS_ONLY",
                day_count="ACT/365F",
                spread="0.01",
            )
        )
    )
    ctx = context("2021-07-02")
    store = market(
        as_of_date="2021-02-01",
        fixings=[
            dict(index_name="X", fixing_date="2021-01-01", rate="-0.03"),
        ],
    )
    result = price_from_yield(bond, Decimal(0), ctx, market=store, compounding_frequency=1)
    assert result.dirty_monetary_price == 980
    almost(result.accrued_interest, -Decimal(20) * 182 / 365)
    assert result.accruals[0].cash_flow.rate_provenance == "OBSERVED"
    with pytest.raises(MissingHistoricalFixingError):
        price_from_yield(
            bond, Decimal(0), ctx, market=market(as_of_date="2021-02-01"), compounding_frequency=1
        )
    with pytest.raises(MissingMarketCurveError):
        price_from_yield(bond, Decimal(0), ctx, market=market(), compounding_frequency=1)


@pytest.mark.unit
def test_coincident_payments_reconcile_without_merging():
    from datetime import date, timedelta

    calendar = HolidayCalendar(
        "TEST", holidays=frozenset(date(2024, 2, 29) + timedelta(days=n) for n in range(32))
    )
    bond = fixed(
        issue_date="2024-01-31",
        maturity_date="2024-03-31",
        coupon_frequency="MONTHLY",
        business_day="FOLLOWING",
        calendar_id="TEST",
    )
    result = price_from_yield(
        bond,
        Decimal(0),
        context("2024-03-31"),
        compounding_frequency=1,
        calendar_lookup=lambda _: calendar,
    )
    assert result.eligible_cash_flow_count == 3
    assert len(result.accruals) == 2
    almost(result.clean_monetary_price, 1000)
