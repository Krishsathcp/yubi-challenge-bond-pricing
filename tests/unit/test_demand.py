from dataclasses import replace
from datetime import date
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext
from math import log, sqrt
from pathlib import Path
from statistics import mean

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from bond_engine.demand import (
    DemandModelParameters,
    DemandScope,
    DemandSeries,
    PriceBasis,
    arc_elasticity,
    bond_demand_scenarios,
    demand_at_bond_price,
    evaluate_demand,
    fit_log_log,
    load_demand_models,
    load_demand_series,
    price_scenarios,
)
from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.enums import DayCountConvention
from bond_engine.models.exceptions import (
    InputParsingError,
    InvalidDateRangeError,
    NumericalDomainError,
    UnsupportedConventionError,
)
from bond_engine.pricing import PricingStatus, price_bond

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample"


def scope(**changes):
    return DemandScope.model_validate(
        dict(
            bond_id="TEST",
            currency="USD",
            quantity_unit="BOND_UNITS",
            investor_segment="demo",
            regime="demo",
            source_type="synthetic",
            source_id="test",
        )
        | changes
    )


def model(**changes):
    return DemandModelParameters.model_validate(
        dict(
            scope=scope(),
            baseline_price="100",
            baseline_quantity="10000",
            elasticity="-1",
        )
        | changes
    )


def data(points):
    return DemandSeries(
        scope=scope(),
        observations=[
            dict(
                observation_id=str(i),
                observation_date=date(2026, 6, i + 1),
                price=str(p),
                quantity=str(q),
            )
            for i, (p, q) in enumerate(points)
        ],
    )


@pytest.mark.unit
@pytest.mark.parametrize("price,expected", [("125", "8000"), ("80", "12500"), ("100", "10000")])
def test_unit_elasticity_hand_values_and_context(price, expected):
    params = model()
    standard = evaluate_demand(params, Decimal(price), face_value=Decimal(1000))
    assert standard.quantity == Decimal(expected)
    assert standard.derivative * standard.price / standard.quantity == -1
    assert standard.indicative_value == Decimal("10000000")
    with localcontext(prec=2, rounding=ROUND_DOWN) as host:
        host.traps[Inexact] = True
        assert evaluate_demand(params, Decimal(price), face_value=Decimal(1000)) == standard


@pytest.mark.invariants
@given(st.integers(1, 10000), st.integers(1, 1000))
def test_monotone_constant_and_scaling(price, change):
    low, high = Decimal(price), Decimal(price + change)
    result = evaluate_demand(model(), low)
    assert result.quantity > evaluate_demand(model(), high).quantity
    assert evaluate_demand(model(elasticity="0"), high).quantity == 10000
    assert evaluate_demand(model(baseline_price="1000"), low * 10).quantity == result.quantity
    assert abs(
        evaluate_demand(model(baseline_quantity="100000"), low).quantity - result.quantity * 10
    ) < Decimal("1e-19")


@pytest.mark.unit
def test_arc_hand_value_and_symmetry():
    series = data([(100, 1000), (110, 900), (120, 0)])
    direct = arc_elasticity(series, "0", "1")
    assert abs(direct.elasticity + Decimal(21) / 19) < Decimal("1e-26")
    assert direct.elasticity == arc_elasticity(series, "1", "0").elasticity
    assert (
        direct.elasticity
        == arc_elasticity(data([(1000, 10000), (1100, 9000)]), "0", "1").elasticity
    )
    assert arc_elasticity(series, "1", "2").quantity_midpoint_change == -2
    assert arc_elasticity(data([(80, 900), (90, 900)]), "0", "1").elasticity == 0


@pytest.mark.unit
@pytest.mark.parametrize(
    "points,slope",
    [
        ([(64, 10500), (100, 8400), (144, 7000), (196, 6000)], -0.5),
        ([(50, 25600), (100, 6400), (200, 1600), (400, 400)], -2),
        ([(50, 100), (100, 200), (150, 300)], 1),
        ([(50, 1), (60, 1), (70, 1)], 0),
    ],
)
def test_exact_log_log_and_unavailable_uncertainty(points, slope):
    result = fit_log_log(data(points))
    assert result.elasticity == pytest.approx(slope, abs=1e-13)
    assert result.elasticity_standard_error is None
    assert result.r_squared is None if slope == 0 else result.r_squared == pytest.approx(1)
    prediction = evaluate_demand(result, Decimal(points[-1][0]))
    assert float(prediction.quantity) == pytest.approx(points[-1][1], rel=1e-13)
    extrapolated = evaluate_demand(result, Decimal(600))
    assert any("calibration range" in msg for msg in extrapolated.diagnostics)
    assert (any("Positive-slope" in msg for msg in prediction.diagnostics)) == (slope > 0)


@pytest.mark.unit
def test_regression_noisy_coefficient_and_se_against_independent_calculation():
    series = load_demand_series(SAMPLE / "demand_observations.json")[1]
    x = [log(float(row.price)) for row in series.observations]
    y = [log(float(row.quantity)) for row in series.observations]
    xx = sum((a - mean(x)) ** 2 for a in x)
    slope = sum((a - mean(x)) * (b - mean(y)) for a, b in zip(x, y, strict=True)) / xx
    alpha = mean(y) - slope * mean(x)
    rss = sum((b - alpha - slope * a) ** 2 for a, b in zip(x, y, strict=True))
    result = fit_log_log(series, as_of=date(2026, 6, 15))
    assert result.elasticity == pytest.approx(slope, abs=1e-13)
    assert result.intercept == pytest.approx(alpha, abs=1e-12)
    assert result.residual_sum_squares == pytest.approx(rss, abs=1e-13)
    assert result.elasticity_standard_error == pytest.approx(
        sqrt(rss / (len(y) - 2) / xx), abs=1e-13
    )
    assert result.scope.source_type == "synthetic"
    assert result == fit_log_log(series)


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "points",
    [
        [(100, 1), (100, 2), (100, 3)],
        [(100, 1), (101, 2)],
        [(100, 0), (101, 2), (102, 3)],
        [("100", 4), ("100.00000000001", 5), ("100.00000000002", 6)],
    ],
)
def test_invalid_regression_samples(points):
    with pytest.raises(NumericalDomainError):
        fit_log_log(data(points))


@pytest.mark.adversarial
@pytest.mark.parametrize("points", [[(100, 1), (100, 2)], [(100, 0), (101, 0)]])
def test_undefined_arc(points):
    with pytest.raises(NumericalDomainError):
        arc_elasticity(data(points), "0", "1")


@pytest.mark.adversarial
def test_future_invalid_duplicates_and_cross_series_metadata_are_rejected(tmp_path):
    series = data([(100, 5), (105, 4), (111, 3)])
    with pytest.raises(InvalidDateRangeError):
        fit_log_log(series, as_of=date(2026, 6, 2))
    with pytest.raises(InvalidDateRangeError):
        arc_elasticity(series, "0", "1", as_of=date(2026, 6, 2))
    for field, value in (
        ("currency", "EUR"),
        ("quantity_unit", "FACE_NOTIONAL"),
        ("price_basis", "CLEAN_MONETARY"),
        ("regime", "new"),
    ):
        raw = series.model_dump()
        raw["observations"][0][field] = value
        with pytest.raises(ValidationError):
            DemandSeries.model_validate(raw)
    with pytest.raises(ValidationError, match="Duplicate"):
        DemandSeries(scope=series.scope, observations=(series.observations[0],) * 2)
    path = tmp_path / "duplicate.json"
    path.write_text('[{"scope": {}, "scope": {}}]', encoding="utf-8")
    with pytest.raises(InputParsingError, match="Duplicate JSON key"):
        load_demand_series(path)


@pytest.mark.adversarial
@pytest.mark.parametrize("price", ["0", "-1", "Infinity", "NaN"])
def test_invalid_prices_and_model_domains(price):
    with pytest.raises(NumericalDomainError):
        evaluate_demand(model(), Decimal(price))
    with pytest.raises(ValidationError):
        model(baseline_quantity="0")
    with pytest.raises(ValidationError):
        data([(100, -1)])


@pytest.mark.adversarial
def test_numerical_range_and_price_scenario_error():
    extreme = evaluate_demand(model(baseline_price="1e100"), Decimal("1e-100"))
    assert extreme.quantity == Decimal("1e204")
    with pytest.raises(NumericalDomainError):
        evaluate_demand(model(elasticity="1e6"), Decimal(100000))
    rows = price_scenarios(model(), Decimal(100), (Decimal(20), Decimal(-100), Decimal(0)))
    assert [row.shock for row in rows] == [20, -100, 0]
    assert rows[1].scenario is None and rows[1].error
    assert rows[2].base == rows[2].scenario


@pytest.mark.integration
def test_pricing_integration_curve_and_yield_and_unit_conversion():
    market = MarketDataStore(load_market_snapshot_json(SAMPLE / "market_snapshot.json"))
    original = market.snapshot.model_dump()
    ctx = load_valuation_context_json(SAMPLE / "valuation_context.json").model_copy(
        update={"yield_day_count": DayCountConvention.ACT_365F}
    )
    params = load_demand_models(SAMPLE / "demand_models.json")[1]
    bond = next(
        row for row in load_bonds_json(SAMPLE / "bonds.json") if row.bond_id == params.scope.bond_id
    )
    priced = price_bond(bond, market, ctx)
    result = bond_demand_scenarios(
        priced, params, context=ctx, compounding_frequency=2, rate_shocks=(Decimal(0), Decimal(100))
    )
    assert result.pricing is priced
    assert result.status == "AVAILABLE"
    assert [row.shock_type for row in result.rate_scenarios] == [
        "YIELD",
        "YIELD",
        "DISCOUNT_ONLY",
        "DISCOUNT_ONLY",
    ]
    for zero, positive in (result.rate_scenarios[:2], result.rate_scenarios[2:]):
        assert zero.scenario == result.estimate
        assert positive.scenario.price < zero.base.price
        assert positive.scenario.quantity > zero.base.quantity
    assert market.snapshot.model_dump() == original
    assert priced == price_bond(bond, market, ctx)
    assert bond_demand_scenarios(priced, None).status == "NO_MODEL"
    assert (
        bond_demand_scenarios(replace(priced, status=PricingStatus.INACTIVE), params).status
        == "INACTIVE_BOND"
    )
    with pytest.raises(UnsupportedConventionError):
        demand_at_bond_price(replace(priced, currency="EUR"), params)
    money_scope = params.scope.model_copy(update={"price_basis": PriceBasis.CLEAN_MONETARY})
    monetary = DemandModelParameters.model_validate(
        params.model_dump()
        | {
            "scope": money_scope.model_dump(),
            "baseline_price": str(params.baseline_price * bond.face_value / 100),
        }
    )
    with pytest.raises(UnsupportedConventionError):
        demand_at_bond_price(priced, monetary)
    converted = demand_at_bond_price(priced, monetary, convert_price=True)
    assert converted.quantity == pytest.approx(result.estimate.quantity, rel=Decimal("1e-25"))
    assert converted.indicative_value == pytest.approx(
        result.estimate.indicative_value, rel=Decimal("1e-25")
    )
