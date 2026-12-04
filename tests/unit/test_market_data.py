"""Unit tests for immutable market-data models and deterministic MarketDataStore."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from bond_engine.market_data import (
    CurveNode,
    FixingObservation,
    InterestRateCurve,
    MarketDataStore,
    MarketSnapshot,
    ProjectionCurveBinding,
)
from bond_engine.models import (
    CompoundingConvention,
    CurrencyMismatchError,
    CurveValueType,
    DayCountConvention,
    ExtrapolationPolicy,
    InterpolationPolicy,
    InvalidDateRangeError,
    MissingHistoricalFixingError,
    MissingMarketCurveError,
)


def _sample_snapshot() -> MarketSnapshot:
    usd_curve = InterestRateCurve(
        curve_id="SYNTH-USD-OIS",
        currency="USD",
        as_of_date=date(2026, 6, 15),
        value_type=CurveValueType.DISCOUNT_FACTOR,
        day_count=DayCountConvention.ACT_365F,
        compounding=CompoundingConvention.CONTINUOUS,
        interpolation=InterpolationPolicy.LOG_LINEAR_DF,
        extrapolation=ExtrapolationPolicy.FLAT_ZERO,
        nodes=(
            CurveNode(node_date=date(2026, 6, 15), value=Decimal("1")),
            CurveNode(node_date=date(2027, 6, 15), value=Decimal("0.955")),
        ),
    )
    eur_neg_curve = InterestRateCurve(
        curve_id="SYNTH-EUR-NEG",
        currency="EUR",
        as_of_date=date(2026, 6, 15),
        value_type=CurveValueType.DISCOUNT_FACTOR,
        day_count=DayCountConvention.ACT_365F,
        compounding=CompoundingConvention.CONTINUOUS,
        interpolation=InterpolationPolicy.LOG_LINEAR_DF,
        extrapolation=ExtrapolationPolicy.FLAT_ZERO,
        nodes=(
            CurveNode(node_date=date(2026, 6, 15), value=Decimal("1")),
            CurveNode(node_date=date(2027, 6, 15), value=Decimal("1.005")),
        ),
    )
    sofr_proj = InterestRateCurve(
        curve_id="SYNTH-SOFR-3M-FWD",
        currency="USD",
        as_of_date=date(2026, 6, 15),
        value_type=CurveValueType.ZERO_RATE,
        day_count=DayCountConvention.ACT_360,
        compounding=CompoundingConvention.SIMPLE,
        interpolation=InterpolationPolicy.LINEAR_ZERO,
        extrapolation=ExtrapolationPolicy.FLAT_ZERO,
        nodes=(CurveNode(node_date=date(2026, 9, 15), value=Decimal("0.044")),),
    )
    return MarketSnapshot(
        snapshot_id="SYNTH-SNAP-TEST",
        as_of_date=date(2026, 6, 15),
        provenance="synthetic-unit-test",
        discount_curves=(usd_curve, eur_neg_curve),
        projection_curves=(ProjectionCurveBinding(index_name="SYNTH_SOFR_3M", curve=sofr_proj),),
        fixings=(
            FixingObservation(
                index_name="SYNTH_SOFR_3M", fixing_date=date(2026, 6, 12), rate=Decimal("0.0442")
            ),
        ),
    )


@pytest.mark.unit
def test_negative_yield_increasing_discount_factors_allowed() -> None:
    """Discount factors > 1 (negative rates) are valid when strictly positive."""
    snapshot = _sample_snapshot()
    store = MarketDataStore(snapshot)
    eur = store.get_discount_curve("EUR")
    assert eur.nodes[1].value == Decimal("1.005")


@pytest.mark.unit
def test_curve_rejects_duplicate_unsorted_and_nonpositive_nodes() -> None:
    """Curves reject duplicate dates, unsorted dates, and non-positive discount factors."""
    with pytest.raises(ValidationError):
        InterestRateCurve(
            curve_id="DUP",
            currency="USD",
            as_of_date=date(2026, 6, 15),
            value_type=CurveValueType.ZERO_RATE,
            day_count=DayCountConvention.ACT_365F,
            compounding=CompoundingConvention.CONTINUOUS,
            interpolation=InterpolationPolicy.LINEAR_ZERO,
            extrapolation=ExtrapolationPolicy.FLAT_ZERO,
            nodes=(
                CurveNode(node_date=date(2027, 6, 15), value=Decimal("0.04")),
                CurveNode(node_date=date(2027, 6, 15), value=Decimal("0.05")),
            ),
        )

    with pytest.raises(ValidationError):
        InterestRateCurve(
            curve_id="UNSORTED",
            currency="USD",
            as_of_date=date(2026, 6, 15),
            value_type=CurveValueType.ZERO_RATE,
            day_count=DayCountConvention.ACT_365F,
            compounding=CompoundingConvention.CONTINUOUS,
            interpolation=InterpolationPolicy.LINEAR_ZERO,
            extrapolation=ExtrapolationPolicy.FLAT_ZERO,
            nodes=(
                CurveNode(node_date=date(2028, 6, 15), value=Decimal("0.04")),
                CurveNode(node_date=date(2027, 6, 15), value=Decimal("0.05")),
            ),
        )

    with pytest.raises(ValidationError):
        InterestRateCurve(
            curve_id="ZERO-DF",
            currency="USD",
            as_of_date=date(2026, 6, 15),
            value_type=CurveValueType.DISCOUNT_FACTOR,
            day_count=DayCountConvention.ACT_365F,
            compounding=CompoundingConvention.CONTINUOUS,
            interpolation=InterpolationPolicy.LOG_LINEAR_DF,
            extrapolation=ExtrapolationPolicy.FLAT_ZERO,
            nodes=(
                CurveNode(node_date=date(2026, 6, 15), value=Decimal("1")),
                CurveNode(node_date=date(2027, 6, 15), value=Decimal("0")),
            ),
        )


@pytest.mark.unit
def test_snapshot_rejects_conflicting_fixings_and_future_fixings() -> None:
    """Snapshots reject duplicate fixings and fixings dated after as_of_date."""
    with pytest.raises(ValidationError):
        MarketSnapshot(
            snapshot_id="BAD-FIX-DUP",
            as_of_date=date(2026, 6, 15),
            provenance="synthetic-test",
            fixings=(
                FixingObservation(
                    index_name="SOFR", fixing_date=date(2026, 6, 12), rate=Decimal("0.04")
                ),
                FixingObservation(
                    index_name="SOFR", fixing_date=date(2026, 6, 12), rate=Decimal("0.05")
                ),
            ),
        )

    with pytest.raises(ValidationError):
        MarketSnapshot(
            snapshot_id="BAD-FIX-FUTURE",
            as_of_date=date(2026, 6, 15),
            provenance="synthetic-test",
            fixings=(
                FixingObservation(
                    index_name="SOFR", fixing_date=date(2026, 6, 16), rate=Decimal("0.04")
                ),
            ),
        )


@pytest.mark.unit
def test_market_data_store_lookups_and_error_semantics() -> None:
    """MarketDataStore enforces strict currency, index, and fixing lookups."""
    store = MarketDataStore(_sample_snapshot())
    assert store.get_discount_curve("USD").curve_id == "SYNTH-USD-OIS"
    assert (
        store.get_projection_curve("SYNTH_SOFR_3M", expected_currency="USD").curve_id
        == "SYNTH-SOFR-3M-FWD"
    )
    assert store.get_fixing("SYNTH_SOFR_3M", date(2026, 6, 12)) == Decimal("0.0442")
    assert store.get_metadata()["snapshot_id"] == "SYNTH-SNAP-TEST"

    with pytest.raises(MissingMarketCurveError):
        store.get_discount_curve("GBP")

    with pytest.raises(CurrencyMismatchError):
        store.get_discount_curve("INR", curve_id="SYNTH-USD-OIS")

    with pytest.raises(MissingMarketCurveError):
        store.get_projection_curve("MISSING_IDX")

    with pytest.raises(CurrencyMismatchError):
        store.get_projection_curve("SYNTH_SOFR_3M", expected_currency="INR")

    with pytest.raises(MissingHistoricalFixingError):
        store.get_fixing("SYNTH_SOFR_3M", date(2026, 6, 10))

    with pytest.raises(InvalidDateRangeError):
        store.get_fixing("SYNTH_SOFR_3M", date(2026, 6, 16))


@pytest.mark.unit
def test_snapshot_and_nested_collections_are_immutable() -> None:
    """Snapshot, curves, nodes, and store metadata cannot be mutated in place."""
    snapshot = _sample_snapshot()
    store = MarketDataStore(snapshot)

    with pytest.raises(ValidationError):
        snapshot.snapshot_id = "MUTATED"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        snapshot.discount_curves.append(snapshot.discount_curves[0])  # type: ignore[attr-defined]

    with pytest.raises(TypeError):
        snapshot.discount_curves[0].nodes[0] = CurveNode(
            node_date=date(2026, 6, 15), value=Decimal("1")
        )  # type: ignore[index]

    with pytest.raises(TypeError):
        store.get_metadata()["snapshot_id"] = "MUTATED"  # type: ignore[index]
