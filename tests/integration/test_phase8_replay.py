"""End-to-end invariants and ordered cross-process replay."""

import json
import os
import subprocess
import sys
from decimal import ROUND_DOWN, Decimal, Inexact, Rounded, localcontext
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from bond_engine.analytics import YieldRequest, analyze_bond, prepare_yield, solve_implied_yield
from bond_engine.demand import (
    bond_demand_scenarios,
    fit_log_log,
    load_demand_models,
    load_demand_series,
)
from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec
from bond_engine.models.enums import DayCountConvention
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond, price_from_yield
from bond_engine.schedules import CashFlowType

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample"


def test_complete_portfolio_workflow_under_hostile_decimal_context():
    bonds = load_bonds_json(SAMPLE / "bonds.json")
    market = MarketDataStore(load_market_snapshot_json(SAMPLE / "market_snapshot.json"))
    saved = market.snapshot.model_dump()
    ctx = load_valuation_context_json(SAMPLE / "valuation_context.json").model_copy(
        update={"yield_day_count": DayCountConvention.ACT_365F}
    )
    fitted = fit_log_log(
        load_demand_series(SAMPLE / "demand_observations.json")[1], as_of=ctx.valuation_date
    )
    models = {
        model.scope.bond_id: model
        for model in (*load_demand_models(SAMPLE / "demand_models.json"), fitted)
    }
    shocks = (Decimal(100), Decimal(0), Decimal(-100))
    all_prices = []
    demand_count = 0
    for bond in bonds:
        price = price_bond(bond, market, ctx)
        analysis = analyze_bond(bond, market, ctx, compounding_frequency=2, shocks=shocks)
        demand = bond_demand_scenarios(
            price,
            models.get(bond.bond_id),
            context=ctx,
            compounding_frequency=2,
            rate_shocks=shocks,
        )
        assert analysis.base_price == demand.pricing == price
        assert price.dirty_monetary_price == sum(row.present_value for row in price.present_values)
        assert price.clean_monetary_price == price.dirty_monetary_price - price.accrued_interest
        assert abs(
            price.clean_monetary_price / bond.face_value * 100 - price.clean_per_100
        ) < Decimal("1e-22")
        rows = [entry.cash_flow for entry in price.present_values]
        keys = [(row.payment_date, row.contractual_date, row.flow_type) for row in rows]
        assert keys == sorted(keys)
        assert sum(row.flow_type is CashFlowType.PRINCIPAL for row in rows) == 1
        assert all(
            row.currency == bond.currency and row.payment_date > ctx.settlement_date for row in rows
        )
        assert analysis.implied_yield.status == "CONVERGED"
        assert abs(analysis.implied_yield.residual_per_100) < Decimal("2e-18")
        repriced = price_from_yield(
            bond, analysis.implied_yield.annual_yield, ctx, market=market, compounding_frequency=2
        )
        assert abs(repriced.dirty_per_100 - price.dirty_per_100) < Decimal("2e-18")
        assert analysis.curve_risk.scenarios[1].dirty_price == price.dirty_monetary_price
        assert analysis.yield_scenarios[1].dirty_price == repriced.dirty_monetary_price
        if demand.estimate:
            demand_count += 1
            assert demand.estimate.scope.currency == bond.currency
            assert demand.estimate.scope.quantity_unit in ("BOND_UNITS", "FACE_NOTIONAL")
            assert [row.shock for row in demand.rate_scenarios] == list(shocks) * 2
            assert all(
                row.scenario == demand.estimate for row in demand.rate_scenarios if row.shock == 0
            )
        else:
            assert demand.status == "NO_MODEL"
        with localcontext(prec=3, rounding=ROUND_DOWN) as ambient:
            ambient.traps[Inexact] = ambient.traps[Rounded] = True
            assert price_bond(bond, market, ctx) == price
            assert (
                analyze_bond(bond, market, ctx, compounding_frequency=2, shocks=shocks) == analysis
            )
            assert (
                bond_demand_scenarios(
                    price,
                    models.get(bond.bond_id),
                    context=ctx,
                    compounding_frequency=2,
                    rate_shocks=shocks,
                )
                == demand
            )
        all_prices.append(price)
    assert [row.bond_id for row in all_prices] == [bond.bond_id for bond in bonds]
    assert sum(row.eligible_cash_flow_count for row in all_prices) == 81
    assert demand_count == 3 and saved == market.snapshot.model_dump()


def test_cross_process_json_replay_with_different_hash_seeds():
    base = [
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
    ]
    ytm = ["--yield-day-count", "ACT/365F", "--compounding-frequency", "2"]
    workflows = (
        ["price", *base, "--json", "--details"],
        ["analytics", *base, *ytm, "--json"],
        [
            "demand",
            "portfolio",
            *base,
            *ytm,
            "--models",
            "data/sample/demand_models.json",
            "--observations",
            "data/sample/demand_observations.json",
            "--fit-series",
            "noisy-unit",
            "--rate-shock=25",
            "--rate-shock=0",
            "--rate-shock=-25",
        ],
    )
    for args in workflows:
        outputs = [
            subprocess.run(
                [sys.executable, "-m", "bond_engine.cli", *args],
                cwd=ROOT,
                env=os.environ | {"PYTHONHASHSEED": seed},
                capture_output=True,
                check=True,
            ).stdout
            for seed in ("7", "319")
        ]
        assert outputs[0] == outputs[1]


def test_reference_cases_match_independent_amounts_and_entitlement():
    fixture = json.loads((ROOT / "data/reference/phase9_pricing.json").read_text(encoding="utf-8"))
    # Independent mathematical cases. The JSON is a pricing regression baseline, not the oracle.
    checks = (
        ("AUDIT-EOM-PAR", "5000", Decimal(0), 5),
        ("AUDIT-NEGATIVE-NONPAR", "1312.5", Decimal(0), 1),
        ("AUDIT-BEFORE-EARLY-PAYMENT", "1100", Decimal(50) * 359 / 360, 3),
        ("AUDIT-ON-EARLY-PAYMENT", "1050", Decimal(0), 2),
        ("AUDIT-AFTER-EARLY-PAYMENT", "1050", Decimal(50) / 360, 2),
        ("AUDIT-ROLLED-FINAL-PENDING", "1050", Decimal(50), 2),
        ("AUDIT-ROLLED-FINAL-PAID", "0", Decimal(0), 0),
        ("AUDIT-SMALL-NOTIONAL", "1e-80", Decimal(0), 1),
        ("AUDIT-LARGE-NOTIONAL", "1e80", Decimal(0), 1),
    )
    for entry, (identity, dirty, accrued, count) in zip(
        fixture["explicit_yield_cases"], checks, strict=True
    ):
        bond = TypeAdapter(BondSpec).validate_python(entry["bond"])
        ctx = ValuationContext.model_validate(entry["context"])
        frequency = entry["compounding_frequency"]
        price = price_from_yield(
            bond, Decimal(entry["annual_yield"]), ctx, compounding_frequency=frequency
        )
        assert bond.bond_id == identity
        assert price.dirty_monetary_price == Decimal(dirty)
        assert abs(price.accrued_interest - accrued) <= Decimal("1e-25")
        assert price.eligible_cash_flow_count == count
        assert price.dirty_monetary_price == Decimal(entry["expected"]["dirty_monetary"])
        book = prepare_yield(price, ctx, compounding_frequency=frequency)
        solution = solve_implied_yield(book, YieldRequest(price.dirty_per_100))
        if identity == "AUDIT-BEFORE-EARLY-PAYMENT":
            # Dec 30 to Dec 31 has zero 30E/360 time despite the payment being eligible.
            assert book.terms[0][1] == 0
            assert solution.status == "UNSUPPORTED_CASH_FLOWS"
            assert solution.annual_yield is None
        elif count:
            assert solution.status == "CONVERGED"
            assert abs(solution.annual_yield - Decimal(entry["annual_yield"])) < Decimal("1e-18")
        else:
            assert price.dirty_per_100 == 0
            assert solution.status == "INVALID_TARGET"
            assert solve_implied_yield(book, YieldRequest(Decimal(1))).status == "INACTIVE"
            assert bond_demand_scenarios(price, None).status == "INACTIVE_BOND"
