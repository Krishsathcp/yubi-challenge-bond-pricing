"""Adversarial input tests verifying strict rejection of malformed and invalid fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from bond_engine.market_data import parse_bond_json, parse_bonds_csv
from bond_engine.models import BondSpec, FixedRateBond, InputParsingError

INVALID_SAMPLES_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "sample" / "invalid_samples.json"
)
_BOND_ADAPTER: TypeAdapter[BondSpec] = TypeAdapter(BondSpec)


@pytest.mark.adversarial
def test_invalid_sample_fixtures_all_fail_validation() -> None:
    """Every adversarial invalid fixture in data/sample/invalid_samples.json is rejected."""
    payload = json.loads(INVALID_SAMPLES_PATH.read_text(encoding="utf-8"))
    cases = payload["invalid_bonds"]
    assert len(cases) >= 4
    for case in cases:
        with pytest.raises(ValidationError):
            _BOND_ADAPTER.validate_python(case["payload"])


@pytest.mark.adversarial
@pytest.mark.parametrize("constant_literal", ["NaN", "Infinity", "-Infinity"])
def test_json_nonfinite_constants_rejected(constant_literal: str) -> None:
    """Non-standard JSON NaN/Infinity constants are rejected at parse time."""
    raw = f"""
    {{
      "bond_id": "ADV-NAN",
      "bond_type": "FIXED_RATE",
      "currency": "USD",
      "face_value": {constant_literal},
      "issue_date": "2024-01-01",
      "maturity_date": "2027-01-01",
      "coupon_rate": "0.05",
      "coupon_frequency": "ANNUAL",
      "day_count": "ACT/365F",
      "business_day": "FOLLOWING",
      "calendar_id": "USNY",
      "settlement_lag": 2
    }}
    """
    with pytest.raises(InputParsingError):
        parse_bond_json(raw)


@pytest.mark.adversarial
def test_binary_float_rejected_in_python_model_construction() -> None:
    """Direct Python float arguments are rejected to prevent silent precision loss."""
    with pytest.raises(ValidationError):
        FixedRateBond(
            bond_id="ADV-FLOAT",
            currency="USD",
            face_value=1000.0,  # type: ignore[arg-type]
            issue_date="2024-01-01",  # type: ignore[arg-type]
            maturity_date="2027-01-01",  # type: ignore[arg-type]
            coupon_rate=0.05,  # type: ignore[arg-type]
            coupon_frequency="ANNUAL",  # type: ignore[arg-type]
            day_count="ACT/365F",  # type: ignore[arg-type]
            business_day="FOLLOWING",  # type: ignore[arg-type]
            calendar_id="USNY",
            settlement_lag=2,
        )


@pytest.mark.adversarial
def test_jagged_csv_rows_are_not_silently_dropped() -> None:
    """CSV rows with missing or extra columns raise InputParsingError."""
    bad_csv = (
        "bond_id,bond_type,currency,face_value,issue_date,maturity_date,coupon_rate,"
        "coupon_frequency,day_count,business_day,calendar_id,settlement_lag\n"
        "B1,ZERO_COUPON,USD,1000,2024-01-01\n"
    )
    with pytest.raises(InputParsingError):
        parse_bonds_csv(bad_csv)
