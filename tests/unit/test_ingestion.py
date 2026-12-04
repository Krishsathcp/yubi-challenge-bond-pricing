"""Unit tests for Decimal-safe JSON and CSV ingestion and sample dataset loading."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_csv,
    load_bonds_json,
    load_fixings_csv,
    load_market_snapshot_json,
    load_valuation_context_json,
    parse_bond_json,
    parse_bonds_csv,
    parse_bonds_json,
    parse_curve_nodes_csv,
    parse_market_snapshot_json,
)
from bond_engine.models import InputParsingError

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"


@pytest.mark.unit
def test_decimal_safe_json_parsing_and_round_trip() -> None:
    """JSON numeric literals and strings parse into exact Decimal without float precision loss."""
    raw = """
    {
      "bond_id": "DEC-PRECISION-01",
      "bond_type": "FIXED_RATE",
      "currency": "USD",
      "face_value": 1000.123456789012345678,
      "issue_date": "2024-01-15",
      "maturity_date": "2029-01-15",
      "coupon_rate": 0.07123456789012345678,
      "coupon_frequency": "ANNUAL",
      "day_count": "ACT/365F",
      "business_day": "FOLLOWING",
      "calendar_id": "USNY",
      "settlement_lag": 2
    }
    """
    bond = parse_bond_json(raw)
    assert bond.face_value == Decimal("1000.123456789012345678")
    assert bond.coupon_rate == Decimal("0.07123456789012345678")

    round_tripped = parse_bond_json(bond.model_dump_json())
    assert round_tripped == bond


@pytest.mark.unit
def test_sample_datasets_load_and_preserve_order() -> None:
    """All valid Phase 2 sample datasets load cleanly and cross-reference consistently."""
    bonds = load_bonds_json(SAMPLE_DIR / "bonds.json")
    assert len(bonds) == 10
    assert [b.bond_id for b in bonds[:3]] == [
        "SYNTH-USD-FIXED-ANNUAL-01",
        "SYNTH-USD-FIXED-SEMI-02",
        "SYNTH-INR-FIXED-QTR-03",
    ]

    csv_bonds = load_bonds_csv(SAMPLE_DIR / "bonds.csv")
    assert len(csv_bonds) == 3
    assert csv_bonds[0] == bonds[0]

    snapshot = load_market_snapshot_json(SAMPLE_DIR / "market_snapshot.json")
    assert snapshot == parse_market_snapshot_json(snapshot.model_dump_json())
    store = MarketDataStore(snapshot)

    context = load_valuation_context_json(SAMPLE_DIR / "valuation_context.json")
    assert context.snapshot_id == snapshot.snapshot_id

    fixings = load_fixings_csv(SAMPLE_DIR / "fixings.csv")
    assert fixings == snapshot.fixings

    for bond in bonds:
        store.get_discount_curve(bond.currency)


@pytest.mark.unit
def test_csv_curve_nodes_and_malformed_inputs() -> None:
    """CSV curve nodes parse cleanly and malformed JSON/CSV inputs raise InputParsingError."""
    nodes_csv = "curve_id,node_date,value\nC1,2026-06-15,1.0\nC1,2027-06-15,0.95\n"
    grouped = parse_curve_nodes_csv(nodes_csv)
    assert len(grouped["C1"]) == 2
    assert grouped["C1"][1].value == Decimal("0.95")

    with pytest.raises(InputParsingError):
        parse_bonds_json('{"unknown_key": []}')

    with pytest.raises(InputParsingError):
        parse_bonds_csv("bond_id,unknown_col\nB1,123\n")
