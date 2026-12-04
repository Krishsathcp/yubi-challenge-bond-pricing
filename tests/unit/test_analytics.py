from decimal import ROUND_DOWN, Decimal, Inexact, localcontext
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bond_engine.analytics import (
    SolverStatus,
    YieldRequest,
    analyze_bond,
    current_yield,
    discount_curve_risk,
    implied_yield,
    prepare_yield,
    solve_implied_yield,
    yield_risk,
    yield_scenarios,
)
from bond_engine.market_data import MarketDataStore, load_bonds_json, load_market_snapshot_json
from bond_engine.models.bonds import FixedRateBond, FloatingRateBond, ZeroCouponBond
from bond_engine.models.exceptions import (
    InvalidMarketDataError,
    MissingHistoricalFixingError,
    NumericalDomainError,
    UnsupportedConventionError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_from_yield

BASE = dict(
    bond_id="TEST",
    currency="USD",
    face_value="1000",
    issue_date="2021-01-01",
    maturity_date="2023-01-01",
    day_count="ACT/365F",
    calendar_id="WEEKENDS_ONLY",
    business_day="UNADJUSTED",
    settlement_lag=0,
)


def fixed(**updates):
    return FixedRateBond(**(BASE | {"coupon_rate": "0.05", "coupon_frequency": "ANNUAL"} | updates))


def context(compounding="CONTINUOUS", settlement="2021-01-01", **changes):
    return ValuationContext(
        **(
            dict(
                valuation_date=settlement,
                settlement_date=settlement,
                snapshot_id="TEST",
                yield_day_count="ACT/365F",
                yield_compounding=compounding,
            )
            | changes
        )
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "convention,freq",
    [
        ("CONTINUOUS", None),
        ("SIMPLE", None),
        ("PERIODIC", 1),
        ("PERIODIC", 2),
        ("PERIODIC", 12),
    ],
)
@pytest.mark.parametrize("rate", ["-0.03", "0", "0.11"])
def test_clean_monetary_round_trip_on_irregular_bond(convention, freq, rate):
    bond = fixed(
        issue_date="2021-04-01",
        coupon_frequency="SEMIANNUAL",
        day_count="ACT/ACT ICMA",
        stub_convention="SHORT_FRONT",
        redemption_factor="1.05",
    )
    ctx = context(convention, "2021-08-15")
    original = price_from_yield(bond, Decimal(rate), ctx, compounding_frequency=freq)
    request = YieldRequest(original.clean_monetary_price, "TOTAL_MONETARY", "CLEAN")
    solved = implied_yield(bond, ctx, request, compounding_frequency=freq)
    assert solved.status is SolverStatus.CONVERGED
    assert abs(solved.annual_yield - Decimal(rate)) < Decimal("1e-19")
    repriced = price_from_yield(bond, solved.annual_yield, ctx, compounding_frequency=freq)
    assert abs(repriced.clean_monetary_price - original.clean_monetary_price) < Decimal("1e-15")


@pytest.mark.unit
@pytest.mark.parametrize(
    "convention,freq", [("CONTINUOUS", None), ("SIMPLE", None), ("PERIODIC", 2)]
)
def test_risk_matches_finite_differences_and_duration_identities(convention, freq):
    bond, ctx, rate = fixed(), context(convention), Decimal("0.04")
    result = price_from_yield(bond, rate, ctx, compounding_frequency=freq)
    book = prepare_yield(result, ctx, compounding_frequency=freq)
    risk = yield_risk(book, rate)
    h = Decimal("0.000001")
    down, up = (
        price_from_yield(
            bond, rate + sign * h, ctx, compounding_frequency=freq
        ).dirty_monetary_price
        for sign in (-1, 1)
    )
    center = result.dirty_monetary_price
    assert abs(risk.yield_duration - (down - up) / (2 * h * center)) < Decimal("1e-10")
    assert abs(risk.convexity - (up + down - 2 * center) / (h * h * center)) < Decimal("1e-9")
    assert abs(risk.dv01_analytic - (down - up) / (2 * h) * Decimal("0.0001")) < Decimal("1e-10")
    assert risk.convexity > 0
    if convention != "SIMPLE":
        denominator = 1 + rate / freq if freq else 1
        assert abs(risk.yield_duration - risk.macaulay_duration / denominator) < Decimal("1e-25")
    assert current_yield(bond, result) == Decimal(50) / result.clean_monetary_price


@pytest.mark.adversarial
def test_solver_failure_statuses_and_domain_crossing():
    bond = ZeroCouponBond(**(BASE | {"maturity_date": "2022-01-01"}))
    ctx = context("PERIODIC")
    book = prepare_yield(
        price_from_yield(bond, Decimal(0), ctx, compounding_frequency=1),
        ctx,
        compounding_frequency=1,
    )
    for target in ("NaN", "Infinity", "-1", "0"):
        assert (
            solve_implied_yield(book, YieldRequest(Decimal(target))).status
            is SolverStatus.INVALID_TARGET
        )
    assert (
        solve_implied_yield(book, YieldRequest(Decimal(81), max_expansions=0)).status
        is SolverStatus.NO_BRACKET
    )
    assert (
        solve_implied_yield(book, YieldRequest(Decimal(81), max_iterations=0)).status
        is SolverStatus.ITERATION_LIMIT
    )
    solved = solve_implied_yield(book, YieldRequest(Decimal(125)))
    assert abs(solved.annual_yield - Decimal("-0.2")) < Decimal("1e-19")
    for trial in ("-0.999999", "1e20"):
        rate = Decimal(trial)
        target = price_from_yield(bond, rate, ctx, compounding_frequency=1).dirty_per_100
        solved = solve_implied_yield(book, YieldRequest(target))
        assert solved.status is SolverStatus.CONVERGED
        assert abs(solved.annual_yield - rate) <= Decimal("1e-19") * max(1, abs(rate))
    close = Decimal("-0.99999")
    risk = yield_risk(book, close)
    assert risk.macaulay_duration == 1
    assert risk.dv01_central is None and risk.dv01_analytic > 0
    rows = yield_scenarios(book, close, (Decimal(-1), Decimal(0), Decimal(1)), risk=risk)
    assert rows[0].error and rows[0].dirty_price is None
    assert rows[1].monetary_change == 0
    assert rows[2].monetary_change < 0
    with pytest.raises(NumericalDomainError):
        yield_scenarios(book, close, (Decimal("NaN"),))
    with pytest.raises(NumericalDomainError):
        prepare_yield(book.base_price, ctx, compounding_frequency=0)
    with pytest.raises(UnsupportedConventionError):
        prepare_yield(
            book.base_price,
            context("PERIODIC", yield_day_count="ACT/ACT ICMA"),
            compounding_frequency=1,
        )
    with pytest.raises(UnsupportedConventionError):
        discount_curve_risk(book.base_price)
    maturity = context("CONTINUOUS", "2022-01-01")
    assert implied_yield(bond, maturity, YieldRequest(Decimal(100))).status is SolverStatus.INACTIVE


@pytest.mark.invariants
@given(st.integers(-400, 3000), st.sampled_from(("1e-80", "1e80", "1000")))
def test_round_trip_scaling_and_hostile_context(bp, face):
    rate = Decimal(bp).scaleb(-4)
    ctx = context()
    bond = fixed(face_value=face, maturity_date="2071-01-01")
    priced = price_from_yield(bond, rate, ctx)
    book = prepare_yield(priced, ctx)
    request = YieldRequest(priced.dirty_per_100)
    result = solve_implied_yield(book, request)
    assert abs(result.annual_yield - rate) < Decimal("1e-19")
    assert abs(book.dirty_price(result.annual_yield) / priced.dirty_monetary_price - 1) < Decimal(
        "1e-16"
    )
    with localcontext(prec=2, rounding=ROUND_DOWN) as hostile:
        hostile.traps[Inexact] = True
        assert solve_implied_yield(book, request) == result


@pytest.mark.integration
def test_floating_sample_frozen_projection_and_signed_rejection():
    sample = Path(__file__).resolve().parents[2] / "data" / "sample"
    frn = next(
        bond
        for bond in load_bonds_json(sample / "bonds.json")
        if isinstance(bond, FloatingRateBond)
    )
    snapshot = load_market_snapshot_json(sample / "market_snapshot.json")
    store = MarketDataStore(snapshot)
    saved = snapshot.model_dump()
    ctx = context(settlement="2026-06-17", snapshot_id=snapshot.snapshot_id)
    result = analyze_bond(frn, store, ctx, shocks=(Decimal(0), Decimal(100)))
    assert result.implied_yield.status is SolverStatus.CONVERGED
    assert result.current_yield is None
    assert result.yield_risk.diagnostics[0].startswith("Frozen")
    assert result.curve_risk.scenarios[0].dirty_price == result.base_price.dirty_monetary_price
    assert result.curve_risk.scenarios[1].dirty_price < result.base_price.dirty_monetary_price
    assert {
        row.cash_flow.rate_provenance
        for row in result.base_price.present_values
        if row.cash_flow.rate_provenance
    } == {"OBSERVED", "PROJECTED"}
    round_trip = price_from_yield(frn, result.implied_yield.annual_yield, ctx, market=store)
    assert abs(round_trip.dirty_monetary_price - result.base_price.dirty_monetary_price) < Decimal(
        "1e-12"
    )
    signed = frn.model_copy(update={"spread": Decimal("-0.2"), "floor_rate": None})
    negative = analyze_bond(signed, store, ctx, shocks=())
    assert negative.implied_yield.status is SolverStatus.UNSUPPORTED_CASH_FLOWS
    assert negative.yield_risk is None
    assert negative.curve_risk.pv01 is not None
    assert store.snapshot.model_dump() == saved
    with pytest.raises(InvalidMarketDataError):
        implied_yield(frn, ctx, YieldRequest(Decimal(100)))
    with pytest.raises(MissingHistoricalFixingError):
        implied_yield(
            frn,
            ctx,
            YieldRequest(Decimal(100)),
            market=MarketDataStore(snapshot.model_copy(update={"fixings": ()})),
        )


@pytest.mark.parametrize(
    "convention,frequency", [("SIMPLE", None), ("PERIODIC", 4), ("CONTINUOUS", None)]
)
def test_solver_slope_matches_independent_price_difference(convention, frequency):
    from bond_engine.analytics.yields import _price_and_slope

    bond, ctx, rate = fixed(), context(convention), Decimal("-0.011")
    result = price_from_yield(bond, rate, ctx, compounding_frequency=frequency)
    book = prepare_yield(result, ctx, compounding_frequency=frequency)
    with localcontext() as ctx:
        ctx.prec = 28
        step = Decimal("1e-8")
        value, slope = _price_and_slope(book, rate)
        numerical = (book.dirty_price(rate + step) - book.dirty_price(rate - step)) / (2 * step)
        assert value == result.dirty_monetary_price
        assert abs(slope - numerical) <= abs(slope) * Decimal("1e-14")


@pytest.mark.parametrize("target_type", ["CLEAN", "DIRTY"])
@pytest.mark.parametrize("target", [Decimal("-0.01"), Decimal(0)])
def test_nonpositive_target_rejected_even_with_positive_accrual(target_type, target):
    ctx = context(settlement="2021-07-01")
    result = price_from_yield(fixed(), Decimal("0.03"), ctx)
    assert result.accrued_per_100 > abs(target)
    solved = solve_implied_yield(
        prepare_yield(result, ctx), YieldRequest(target, price_type=target_type)
    )
    assert solved.status is SolverStatus.INVALID_TARGET


def test_safeguard_rejects_unsuitable_steps_and_bisects(monkeypatch):
    from bond_engine.analytics import yields

    for slope in (None, Decimal("0"), Decimal("-1e-999999"), Decimal("NaN")):
        assert (
            yields._newton_candidate(Decimal("0.1"), Decimal(1), slope, Decimal(0), Decimal("0.2"))
            is None
        )
    monkeypatch.setattr(yields, "_newton_candidate", lambda *_: None)
    ctx, rate = context(), Decimal("0.045123456789")
    result = price_from_yield(fixed(), rate, ctx)
    book = prepare_yield(result, ctx)
    request = YieldRequest(result.dirty_per_100)
    solved = solve_implied_yield(book, request)
    assert solved == solve_implied_yield(book, request)
    assert solved.status is SolverStatus.CONVERGED
    assert abs(solved.annual_yield - rate) < Decimal("1e-19")
