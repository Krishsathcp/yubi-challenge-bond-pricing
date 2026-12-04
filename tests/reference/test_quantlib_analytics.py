"""QuantLib references under equivalent settlement and time conventions."""

from decimal import Decimal

import pytest

from bond_engine.analytics import (
    YieldRequest,
    analyze_bond,
    prepare_yield,
    solve_implied_yield,
    yield_risk,
)
from bond_engine.market_data import MarketDataStore, MarketSnapshot
from bond_engine.models.bonds import FixedRateBond
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_from_yield

ql = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference


def contract(settlement="2021-01-01", compounding="PERIODIC"):
    bond = FixedRateBond(
        bond_id="REFERENCE",
        currency="USD",
        face_value="1000",
        issue_date="2021-01-01",
        maturity_date="2024-01-01",
        coupon_rate="0.05",
        coupon_frequency="ANNUAL",
        day_count="ACT/365F",
        calendar_id="WEEKENDS_ONLY",
        business_day="UNADJUSTED",
        settlement_lag=0,
    )
    context = ValuationContext(
        valuation_date=settlement,
        settlement_date=settlement,
        snapshot_id="REF",
        yield_compounding=compounding,
        yield_day_count="ACT/365F",
    )
    leg = [
        ql.SimpleCashFlow(50, ql.Date(1, 1, 2022)),
        ql.SimpleCashFlow(50, ql.Date(1, 1, 2023)),
        ql.SimpleCashFlow(1050, ql.Date(1, 1, 2024)),
    ]
    return bond, context, leg


def close(actual, expected, tolerance):
    assert abs(actual - Decimal(str(expected))) <= Decimal(tolerance)


@pytest.mark.parametrize("rate", ["-0.03", "0.04", "0.20"])
def test_annual_periodic_implied_yield_and_metrics_match_ql(rate):
    bond, context, leg = contract()
    start = ql.Date(1, 1, 2021)
    basis = ql.Actual365Fixed()
    oracle_yield = float(rate)
    pricing = price_from_yield(bond, Decimal(rate), context, compounding_frequency=1)
    book = prepare_yield(pricing, context, compounding_frequency=1)
    oracle_price = ql.CashFlows.npv(
        leg, oracle_yield, basis, ql.Compounded, ql.Annual, False, start, start
    )
    solved = solve_implied_yield(book, YieldRequest(Decimal(str(oracle_price)), "TOTAL_MONETARY"))
    expected = ql.CashFlows.yieldRate(
        leg, oracle_price, basis, ql.Compounded, ql.Annual, False, start, start, 1e-13
    )
    close(solved.annual_yield, expected, "1e-11")
    risk = yield_risk(book, solved.annual_yield)
    macaulay = ql.CashFlows.duration(
        leg, expected, basis, ql.Compounded, ql.Annual, ql.Duration.Macaulay, False, start, start
    )
    modified = ql.CashFlows.duration(
        leg, expected, basis, ql.Compounded, ql.Annual, ql.Duration.Modified, False, start, start
    )
    convexity = ql.CashFlows.convexity(
        leg, expected, basis, ql.Compounded, ql.Annual, False, start, start
    )
    close(risk.macaulay_duration, macaulay, "1e-10")
    close(risk.yield_duration, modified, "1e-10")
    close(risk.convexity, convexity, "1e-9")
    close(risk.dv01_analytic, modified * oracle_price * 0.0001, "1e-9")
    down, up = [
        ql.CashFlows.npv(
            leg, expected + sign * 0.0001, basis, ql.Compounded, ql.Annual, False, start, start
        )
        for sign in (-1, 1)
    ]
    close(risk.dv01_central, (down - up) / 2, "1e-9")


@pytest.mark.parametrize("representation", ["DISCOUNT_FACTOR", "ZERO_RATE"])
def test_curve_pv01_normalizes_at_settlement_under_flat_quantlib_curve(representation):
    bond, context, leg = contract("2021-07-01", "CONTINUOUS")
    anchor, settlement, last = ql.Date(1, 1, 2021), ql.Date(1, 7, 2021), ql.Date(1, 1, 2024)
    basis = ql.Actual365Fixed()
    qcurve = ql.FlatForward(anchor, -0.01, basis, ql.Continuous)
    factors = representation == "DISCOUNT_FACTOR"
    market = MarketDataStore(
        MarketSnapshot(
            snapshot_id="REF",
            as_of_date="2021-01-01",
            provenance="reference",
            discount_curves=[
                dict(
                    curve_id="D",
                    currency="USD",
                    as_of_date="2021-01-01",
                    value_type=representation,
                    day_count="ACT/365F",
                    compounding="CONTINUOUS",
                    interpolation="LOG_LINEAR_DF" if factors else "LINEAR_ZERO",
                    extrapolation="FLAT_ZERO",
                    nodes=[
                        dict(
                            node_date="2024-01-01",
                            value=str(qcurve.discount(last)) if factors else "-0.01",
                        )
                    ],
                )
            ],
        )
    )
    result = analyze_bond(
        bond, market, context, shocks=(Decimal(-1), Decimal(0), Decimal(1), Decimal(200))
    )
    expected = [
        ql.CashFlows.npv(
            leg,
            ql.FlatForward(anchor, -0.01 + shock, basis, ql.Continuous),
            False,
            settlement,
            settlement,
        )
        for shock in (-0.0001, 0, 0.0001, 0.02)
    ]
    for row, price in zip(result.curve_risk.scenarios, expected, strict=True):
        close(row.dirty_price, price, "1e-9")
    close(result.curve_risk.pv01, (expected[0] - expected[2]) / 2, "1e-9")
