"""Equivalent settlement-value comparisons against QuantLib 1.44."""

from datetime import date
from decimal import Decimal

import pytest

from bond_engine.market_data import MarketDataStore, MarketSnapshot
from bond_engine.models.bonds import FixedRateBond, FloatingRateBond, ZeroCouponBond
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond, price_from_yield

ql = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference


def qdate(value):
    return ql.DateParser.parseISO(str(value))


def assert_close(actual, expected):
    expected = Decimal(str(expected))
    assert abs(actual - expected) <= Decimal("1e-9") + Decimal("1e-12") * abs(expected)


def terms(start, end):
    return dict(
        bond_id="REFERENCE",
        currency="USD",
        face_value="100000",
        issue_date=start,
        maturity_date=end,
        day_count="ACT/ACT ICMA",
        calendar_id="WEEKENDS_ONLY",
        business_day="FOLLOWING",
        settlement_lag=0,
        redemption_factor="1.025",
    )


def context(settlement, **changes):
    return ValuationContext(
        **(
            dict(
                valuation_date=settlement,
                settlement_date=settlement,
                snapshot_id="QL",
                yield_day_count="ACT/365F",
                yield_compounding="CONTINUOUS",
            )
            | changes
        )
    )


def curve_data(id_, end, factor, as_of="2023-01-01"):
    return dict(
        curve_id=id_,
        currency="USD",
        as_of_date=as_of,
        value_type="DISCOUNT_FACTOR",
        day_count="ACT/365F",
        compounding="CONTINUOUS",
        interpolation="LOG_LINEAR_DF",
        extrapolation="NONE",
        nodes=[dict(node_date=end, value=factor)],
    )


def snapshot(curve, **extra):
    return MarketDataStore(
        MarketSnapshot(
            snapshot_id="QL",
            as_of_date=curve["as_of_date"],
            provenance="reference",
            discount_curves=[curve],
            **extra,
        )
    )


@pytest.mark.parametrize(
    "settlement,count",
    [
        ("2025-06-14", 3),
        ("2025-06-15", 2),
        ("2025-06-16", 2),
    ],
)
def test_nonflat_zero_curve_on_both_sides_of_coupon_boundary(settlement, count):
    """Exercise zero-node interpolation and ordinary same-day coupon exclusion together."""
    start, maturity = "2024-06-15", "2026-06-15"
    yield_curve_dates = ["2024-01-01", "2025-01-01", "2027-01-01"]
    rates = ["-0.01", "0.03", "0.07"]
    curve = curve_data("NONFLAT-ZERO", maturity, "1", as_of=yield_curve_dates[0]) | {
        "value_type": "ZERO_RATE",
        "interpolation": "LINEAR_ZERO",
        "nodes": [
            dict(node_date=day, value=rate)
            for day, rate in zip(yield_curve_dates, rates, strict=True)
        ],
    }
    bond = FixedRateBond(
        **(terms(start, maturity) | {"day_count": "ACT/365F", "business_day": "UNADJUSTED"}),
        coupon_rate="0.05",
        coupon_frequency="ANNUAL",
    )
    basis = ql.Actual365Fixed()
    oracle_curve = ql.ZeroCurve(
        [qdate(day) for day in yield_curve_dates],
        [float(rate) for rate in rates],
        basis,
        ql.NullCalendar(),
        ql.Linear(),
        ql.Continuous,
        ql.Annual,
    )
    schedule = ql.Schedule(
        qdate(start),
        qdate(maturity),
        ql.Period(1, ql.Years),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Forward,
        False,
    )
    oracle_bond = ql.FixedRateBond(
        0, 100000, schedule, [0.05], basis, ql.Unadjusted, 102.5, qdate(start)
    )
    actual = price_bond(bond, snapshot(curve), context(settlement))
    d = qdate(settlement)
    assert actual.eligible_cash_flow_count == count
    assert_close(
        actual.dirty_monetary_price,
        ql.CashFlows.npv(oracle_bond.cashflows(), oracle_curve, False, d, d),
    )
    assert_close(actual.clean_per_100, ql.BondFunctions.cleanPrice(oracle_bond, oracle_curve, d))
    assert_close(actual.accrued_per_100, oracle_bond.accruedAmount(d))


@pytest.mark.parametrize(
    "start,end,settlement,months,freq,stub,first,last,eom",
    [
        ("2024-02-29", "2026-02-28", "2025-03-14", 6, "SEMIANNUAL", "NONE", None, None, True),
        ("2024-01-15", "2025-01-15", "2024-03-18", 3, "QUARTERLY", "NONE", None, None, False),
        (
            "2024-04-15",
            "2025-01-15",
            "2024-05-15",
            6,
            "SEMIANNUAL",
            "SHORT_FRONT",
            "2024-07-15",
            None,
            False,
        ),
        (
            "2024-04-15",
            "2025-07-15",
            "2024-07-16",
            6,
            "SEMIANNUAL",
            "LONG_FRONT",
            "2025-01-15",
            None,
            False,
        ),
        (
            "2024-01-15",
            "2024-10-15",
            "2024-08-15",
            6,
            "SEMIANNUAL",
            "SHORT_BACK",
            None,
            "2024-07-15",
            False,
        ),
        (
            "2023-07-15",
            "2024-10-15",
            "2024-08-15",
            6,
            "SEMIANNUAL",
            "LONG_BACK",
            None,
            "2024-01-15",
            False,
        ),
    ],
)
def test_curve_settlement_npv_clean_dirty_and_icma_accrued(
    start,
    end,
    settlement,
    months,
    freq,
    stub,
    first,
    last,
    eom,
):
    bond = FixedRateBond(
        **terms(start, end),
        coupon_rate="0.0525",
        coupon_frequency=freq,
        stub_convention=stub,
        first_coupon_date=first,
        penultimate_coupon_date=last,
        end_of_month=eom,
    )
    schedule = ql.Schedule(
        qdate(start),
        qdate(end),
        ql.Period(months, ql.Months),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward if stub.endswith("FRONT") else ql.DateGeneration.Forward,
        eom,
        qdate(first) if first else ql.Date(),
        qdate(last) if last else ql.Date(),
    )
    calendar = ql.BespokeCalendar("Phase5 weekends")
    calendar.addWeekend(ql.Saturday)
    calendar.addWeekend(ql.Sunday)
    qbond = ql.FixedRateBond(
        0,
        100000,
        schedule,
        [0.0525],
        ql.ActualActual(ql.ActualActual.ISMA, schedule),
        ql.Following,
        102.5,
        qdate(start),
        calendar,
    )
    curve = ql.DiscountCurve(
        [qdate("2023-01-01"), qdate("2027-01-01")], [1, 0.84], ql.Actual365Fixed()
    )
    result = price_bond(bond, snapshot(curve_data("D", "2027-01-01", "0.84")), context(settlement))
    d = qdate(settlement)
    assert_close(
        result.dirty_monetary_price, ql.CashFlows.npv(qbond.cashflows(), curve, False, d, d)
    )
    assert_close(result.clean_per_100, ql.BondFunctions.cleanPrice(qbond, curve, d))
    assert_close(result.accrued_per_100, qbond.accruedAmount(d))


@pytest.mark.parametrize("rate", ["-0.03", "0.04"])
def test_time_based_negative_and_positive_yield_zero_coupon(rate):
    settlement, maturity = "2024-02-01", "2025-02-01"
    bond = ZeroCouponBond(**terms("2024-01-01", maturity))
    oracle = ql.ZeroCouponBond(0, ql.WeekendsOnly(), 100000, qdate(maturity), ql.Following, 102.5)
    flat = ql.FlatForward(qdate(settlement), float(rate), ql.Actual365Fixed(), ql.Continuous)
    result = price_from_yield(bond, Decimal(rate), context(settlement))
    d = qdate(settlement)
    assert_close(
        result.dirty_monetary_price, ql.CashFlows.npv(oracle.cashflows(), flat, False, d, d)
    )


@pytest.mark.parametrize("observed", [False, True])
def test_floating_coupon_and_settlement_value_with_distinct_curves(observed):
    start, end, anchor = "2024-01-15", "2024-04-15", "2024-01-15" if observed else "2024-01-10"
    settlement = "2024-02-15" if observed else "2024-01-12"
    bond = FloatingRateBond(
        **(
            terms(start, end)
            | {"issue_date": "2024-01-10", "dated_date": start, "day_count": "ACT/360"}
        ),
        coupon_frequency="QUARTERLY",
        reset_frequency="QUARTERLY",
        fixing_calendar_id="WEEKENDS_ONLY",
        fixing_lag=0,
        reference_index="INDEX",
        spread="0.002",
    )
    store = snapshot(
        curve_data("DISCOUNT", end, "0.96", anchor),
        projection_curves=[
            dict(
                index_name="INDEX",
                index_day_count="ACT/360",
                curve=curve_data("PROJECTION", end, "0.98", anchor),
            )
        ],
        fixings=[dict(index_name="INDEX", fixing_date=start, rate="0.035")] if observed else [],
    )
    discount = ql.DiscountCurve([qdate(anchor), qdate(end)], [1, 0.96], ql.Actual365Fixed())
    projection = ql.DiscountCurve([qdate(anchor), qdate(end)], [1, 0.98], ql.Actual365Fixed())
    basis = ql.Actual360()
    reference = (
        0.035
        if observed
        else projection.forwardRate(qdate(start), qdate(end), basis, ql.Simple).rate()
    )
    coupon = ql.FixedRateCoupon(
        qdate(end), 100000, reference + 0.002, basis, qdate(start), qdate(end)
    )
    leg = [coupon, ql.SimpleCashFlow(102500, qdate(end))]
    d = qdate(settlement)
    result = price_bond(bond, store, context(settlement))
    assert_close(result.accrued_interest, coupon.accruedAmount(d))
    assert_close(result.dirty_monetary_price, ql.CashFlows.npv(leg, discount, False, d, d))
    row = result.present_values[0]
    assert_close(row.cash_flow.reference_rate, reference)
    assert row.cash_flow.rate_provenance == ("OBSERVED" if observed else "PROJECTED")
    assert date.fromisoformat(end) == row.cash_flow.payment_date
