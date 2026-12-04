"""Qualification against frozen Phase 8 inputs and explicit batch contracts."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import TypeAdapter

from bond_engine.batch import BatchMode, BatchPricingError, ErrorPolicy, ExecutionPath, price_batch
from bond_engine.market_data import (
    MarketDataStore,
    MarketSnapshot,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec, FixedRateBond
from bond_engine.models.exceptions import InvalidMarketDataError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond, price_from_yield

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"
pytestmark = pytest.mark.integration


def inputs():
    return (
        load_bonds_json(SAMPLE / "bonds.json"),
        MarketDataStore(load_market_snapshot_json(SAMPLE / "market_snapshot.json")),
        load_valuation_context_json(SAMPLE / "valuation_context.json"),
    )


def close(trial, reference):
    assert (
        trial.currency,
        trial.status,
        trial.eligible_cash_flow_count,
        trial.discount_curve_id,
    ) == (
        reference.currency,
        reference.status,
        reference.eligible_cash_flow_count,
        reference.discount_curve_id,
    )
    for metric in (
        "dirty_monetary_price",
        "clean_monetary_price",
        "accrued_interest",
        "dirty_per_100",
        "clean_per_100",
        "accrued_per_100",
    ):
        actual, expected = getattr(trial, metric), getattr(reference, metric)
        assert abs(actual - expected) <= Decimal("1e-9") + Decimal("1e-12") * abs(expected)
        if not expected:
            assert not actual
    if trial.present_values is not None:
        assert trial.accruals == reference.accruals
        for row, expected in zip(trial.present_values, reference.present_values, strict=True):
            assert row.cash_flow == expected.cash_flow
            assert row.effective_discount_factor == expected.effective_discount_factor
            assert row.payment_discount_factor == expected.payment_discount_factor
            assert row.settlement_discount_factor == expected.settlement_discount_factor
            bound = Decimal("1e-9") + abs(expected.present_value) * Decimal("1e-12")
            assert abs(row.present_value - expected.present_value) <= bound


def frozen(trial, expected):
    assert (trial.status, trial.currency, trial.eligible_cash_flow_count) == (
        expected["status"],
        expected["currency"],
        expected["eligible_cash_flow_count"],
    )
    for attr, key in (
        ("dirty_monetary_price", "dirty_monetary"),
        ("clean_monetary_price", "clean_monetary"),
        ("accrued_interest", "accrued_monetary"),
        ("dirty_per_100", "dirty_per_100"),
        ("clean_per_100", "clean_per_100"),
    ):
        actual, reference = getattr(trial, attr), Decimal(expected[key])
        assert abs(actual - reference) <= Decimal("1e-9") + Decimal("1e-12") * abs(reference)
        if not reference:
            assert not actual
    rows = trial.present_values
    selected = (rows[0], rows[-1]) if len(rows) > 2 else rows
    for detail, expected_row in zip(selected, expected["selected_payments"], strict=True):
        flow = detail.cash_flow
        assert (
            flow.flow_type,
            flow.contractual_date.isoformat(),
            flow.payment_date.isoformat(),
            flow.amount,
        ) == (
            expected_row["type"],
            expected_row["contractual_date"],
            expected_row["payment_date"],
            Decimal(expected_row["amount"]),
        )


def test_phase8_frozen_market_and_yield_fixtures():
    fixture = json.loads((ROOT / "data/reference/phase9_pricing.json").read_text(encoding="utf-8"))
    bonds, market, context = inputs()
    report = price_batch(bonds, market, context, include_details=True, mode=BatchMode.OPTIMIZED)
    for bond, result, expected in zip(
        bonds, report.rows, fixture["market_portfolio"]["expected_in_input_order"], strict=True
    ):
        assert result.path is ExecutionPath.OPTIMIZED
        assert result.bond_id == expected["bond_id"]
        close(result.price, price_bond(bond, market, context))
        frozen(result.price, expected)
    for case in fixture["explicit_yield_cases"]:
        bond = TypeAdapter(BondSpec).validate_python(case["bond"])
        context = ValuationContext.model_validate(case["context"])
        rate = Decimal(case["annual_yield"])
        frequency = case["compounding_frequency"]
        (row,) = price_batch(
            (bond,),
            None,
            context,
            annual_yield=rate,
            compounding_frequency=frequency,
            include_details=True,
        ).rows
        assert (
            row.path is ExecutionPath.FALLBACK
            and row.fallback_reason == "EXPLICIT_YIELD_REFERENCE_ONLY"
        )
        close(row.price, price_from_yield(bond, rate, context, compounding_frequency=frequency))
        frozen(row.price, case["expected"])


def test_order_chunks_duplicates_empty_and_hostile_context():
    bonds, market, context = inputs()
    portfolio = (*reversed(bonds), *bonds, bonds[0].model_copy(update={"face_value": Decimal(123)}))
    before = price_batch(portfolio, market, context, chunk_size=5, include_details=True)
    with localcontext(prec=2, rounding=ROUND_DOWN) as caller:
        caller.traps[Inexact] = True
        after = price_batch(portfolio, market, context, chunk_size=1, include_details=True)
    assert before.rows == after.rows
    assert [r.bond_id for r in before.rows] == [bond.bond_id for bond in portfolio]
    assert before.rows[-1].price.face_value == 123
    assert before.schedule_cache.hits == 11
    assert not price_batch(iter(()), market, context).rows
    compact = price_batch((bonds[0],), market, context).rows[0]
    assert replace(before.rows[10].price, present_values=None, accruals=None) == compact.price


def test_errors_fallback_and_snapshot_isolation():
    bonds, market, context = inputs()
    signed = bonds[4].model_copy(update={"spread": Decimal("-0.2"), "floor_rate": None})
    extreme = bonds[3].model_copy(update={"face_value": Decimal("1e80")})
    bad = bonds[0].model_copy(update={"currency": "GBP"})
    out = price_batch(
        (bad, extreme, signed, bonds[0]), market, context, error_policy=ErrorPolicy.COLLECT_ERRORS
    )
    assert [(r.path, r.fallback_reason) for r in out.rows] == [
        (ExecutionPath.ERROR, None),
        (ExecutionPath.FALLBACK, "EXTREME_NOTIONAL"),
        (ExecutionPath.FALLBACK, "SIGNED_CASH_FLOWS"),
        (ExecutionPath.OPTIMIZED, None),
    ]
    assert out.rows[0].error_type == "MissingMarketCurveError" and out.rows[0].price is None
    with pytest.raises(BatchPricingError, match="Position 1"):
        price_batch((bonds[0], bad), market, context)
    updated = market.snapshot.model_copy(update={"fixings": ()})
    (missing,) = price_batch(
        (bonds[4],), MarketDataStore(updated), context, error_policy=ErrorPolicy.COLLECT_ERRORS
    ).rows
    assert missing.error_type == "MissingHistoricalFixingError"
    assert price_batch((bonds[4],), market, context).rows[0].path is ExecutionPath.OPTIMIZED
    new_id = updated.model_copy(update={"snapshot_id": "unrelated"})
    with pytest.raises(InvalidMarketDataError, match="snapshot_id"):
        price_batch((), MarketDataStore(new_id), context)


def test_payment_calendar_separates_schedule_cache_entries():
    bonds, market, context = inputs()
    holiday = bonds[3].model_copy(
        update={"maturity_date": bonds[3].maturity_date.replace(year=2028, month=7, day=4)}
    )
    weekdays = holiday.model_copy(update={"calendar_id": "WEEKENDS_ONLY"})
    portfolio = (holiday, weekdays, holiday)
    report = price_batch(portfolio, market, context, chunk_size=2, include_details=True)
    assert (report.schedule_cache.hits, report.schedule_cache.misses) == (1, 2)
    assert [row.price.present_values[0].cash_flow.payment_date.day for row in report.rows] == [
        5,
        4,
        5,
    ]
    for row, bond in zip(report.rows, portfolio, strict=True):
        close(row.price, price_bond(bond, market, context))


def test_clean_cancellation_fallback_and_inactive_segment():
    bond = FixedRateBond(
        bond_id="CANCELLATION",
        currency="USD",
        face_value="1000",
        issue_date="2021-01-01",
        maturity_date="2022-01-01",
        day_count="30E/360",
        calendar_id="WEEKENDS_ONLY",
        business_day="UNADJUSTED",
        settlement_lag=0,
        coupon_rate="0.1",
        coupon_frequency="ANNUAL",
    )
    context = ValuationContext(
        valuation_date="2021-07-01", settlement_date="2021-07-01", snapshot_id="test"
    )
    market = MarketDataStore(
        MarketSnapshot(
            snapshot_id="test",
            as_of_date="2021-07-01",
            provenance="test",
            discount_curves=[
                dict(
                    curve_id="D",
                    currency="USD",
                    as_of_date="2021-07-01",
                    day_count="ACT/365F",
                    value_type="DISCOUNT_FACTOR",
                    compounding="CONTINUOUS",
                    interpolation="LOG_LINEAR_DF",
                    extrapolation="NONE",
                    nodes=[dict(node_date="2022-01-01", value="0.04545454545454545")],
                )
            ],
        )
    )
    inactive = bond.model_copy(
        update={"issue_date": bond.issue_date.replace(year=2020), "maturity_date": bond.issue_date}
    )
    rows = price_batch((inactive, bond, inactive), market, context, include_details=True).rows
    assert [r.price.eligible_cash_flow_count for r in rows] == [0, 2, 0]
    assert rows[1].fallback_reason == "CLEAN_CANCELLATION"
    assert rows[0].price.dirty_monetary_price == rows[2].price.clean_per_100 == 0
    close(rows[1].price, price_bond(bond, market, context))


@settings(max_examples=12)
@given(st.integers(1, 1_000_000), st.integers(1, 1000))
def test_ordinary_scaling_and_coupon_changes(face, coupon):
    bonds, market, context = inputs()
    variant = bonds[0].model_copy(
        update={"face_value": Decimal(face), "coupon_rate": Decimal(coupon).scaleb(-4)}
    )
    row = price_batch((bonds[0], variant), market, context).rows[1]
    assert row.path is ExecutionPath.OPTIMIZED
    close(row.price, price_bond(variant, market, context))


def test_json_rows_replay_across_processes_and_chunk_sizes():
    base = [
        sys.executable,
        "-m",
        "bond_engine.cli",
        "batch",
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
        "--json",
        "--details",
    ]
    payloads = [
        json.loads(
            subprocess.run(
                [*base, "--chunk-size", str(chunk)],
                cwd=ROOT,
                env=os.environ | {"PYTHONHASHSEED": seed},
                capture_output=True,
                check=True,
            ).stdout
        )["batch"]["rows"]
        for seed, chunk in (("17", 1), ("321", 7))
    ]
    assert payloads[0] == payloads[1]

    invalid = subprocess.run([*base, "--yield="], cwd=ROOT, capture_output=True, check=False)
    assert invalid.returncode == 1
    assert json.loads(invalid.stdout)["error_type"] == "NumericalDomainError"


@pytest.mark.parametrize("mode", [BatchMode.REFERENCE, BatchMode.OPTIMIZED])
@pytest.mark.parametrize("size", [0, 1, 3])
def test_profile_chunk_accounting(mode, size):
    from bond_engine.api.services import (
        get_sample_bonds,
        get_sample_market_snapshot,
        get_sample_valuation_context,
    )

    bonds = get_sample_bonds()[:size]
    context = get_sample_valuation_context()
    market = MarketDataStore(get_sample_market_snapshot())
    timed = price_batch(bonds, market, context, mode=mode, chunk_size=2, profile=True)
    plain = price_batch(bonds, market, context, mode=mode, chunk_size=2)
    assert timed.rows == plain.rows and plain.timings is None
    profile = timed.timings
    phases = profile.preparation_ns + profile.kernel_ns + profile.materialization_ns
    assert bool(phases) is bool(size)
    assert bool(profile.first_chunk_ns) is bool(size)
    assert bool(profile.warmed_chunks_ns) is (size > 2)
    assert phases <= profile.first_chunk_ns + profile.warmed_chunks_ns
    if mode is BatchMode.REFERENCE:
        assert profile.peak_kernel_array_bytes_bound == 0
