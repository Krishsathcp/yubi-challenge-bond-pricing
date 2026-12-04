from datetime import date
from decimal import ROUND_DOWN, Decimal, Inexact, InvalidOperation, localcontext
from pathlib import Path

import pytest
from pydantic import ValidationError

from bond_engine.calendars import get_calendar
from bond_engine.market_data.access import MarketDataStore
from bond_engine.market_data.ingestion import load_bonds_json, load_market_snapshot_json
from bond_engine.market_data.models import MarketSnapshot
from bond_engine.models.bonds import FixedRateBond, FloatingRateBond
from bond_engine.models.enums import CouponFrequency, CurveValueType
from bond_engine.models.exceptions import (
    InputParsingError,
    InvalidDateRangeError,
    InvalidMarketDataError,
)
from bond_engine.models.valuation import ValuationContext

pytestmark = pytest.mark.adversarial
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample"


@pytest.fixture
def snapshot():
    return load_market_snapshot_json(SAMPLE / "market_snapshot.json")


def test_nested_json_duplicate_key_is_rejected_before_model_validation(tmp_path):
    path = tmp_path / "ambiguous.json"
    path.write_text('{"discount_curves":[{"value":1,"value":0.95}]}', encoding="utf-8")
    with pytest.raises(InputParsingError, match="Duplicate JSON key 'value'"):
        load_market_snapshot_json(path)


def test_model_decimal_policy_and_invalid_input_ignore_caller_context():
    original = load_bonds_json(SAMPLE / "bonds.json")[0].model_dump()
    original.update(face_value="1234.56", redemption_factor="1.25")
    with localcontext(prec=2, rounding=ROUND_DOWN) as context:
        context.traps[Inexact] = True
        context.traps[InvalidOperation] = False
        assert FixedRateBond.model_validate(original).redemption_amount == Decimal("1543.2000")
        with pytest.raises(ValidationError, match="Invalid Decimal literal"):
            FixedRateBond.model_validate(original | {"face_value": "broken"})


def test_market_snapshot_has_frozen_nested_nodes(snapshot):
    assert isinstance(snapshot.discount_curves, tuple)
    assert isinstance(snapshot.discount_curves[0].nodes, tuple)
    with pytest.raises(ValidationError, match="frozen"):
        snapshot.discount_curves[0].nodes[0].value = Decimal("100")


def test_snapshot_version_lookahead_and_identity(snapshot):
    store = MarketDataStore(snapshot)
    values = {
        "valuation_date": snapshot.as_of_date,
        "settlement_date": snapshot.as_of_date,
        "snapshot_id": snapshot.snapshot_id,
        "snapshot_version": snapshot.schema_version,
    }
    store.validate_context(ValuationContext(**values))
    for changes, error in [
        ({"snapshot_id": "different"}, InvalidMarketDataError),
        ({"snapshot_version": "wrong"}, InvalidMarketDataError),
        ({"valuation_date": date(2000, 1, 1)}, InvalidDateRangeError),
    ]:
        with pytest.raises(error):
            store.validate_context(ValuationContext(**(values | changes)))


def test_forward_rate_nodes_are_not_a_discount_curve_representation(snapshot):
    payload = snapshot.model_dump()
    payload["discount_curves"][0]["value_type"] = CurveValueType.FORWARD_RATE
    with pytest.raises(ValidationError, match="must store DFs or zero rates"):
        MarketSnapshot.model_validate(payload)


def test_frn_requires_one_reset_per_coupon():
    bond = next(
        bond
        for bond in load_bonds_json(SAMPLE / "bonds.json")
        if isinstance(bond, FloatingRateBond)
    )
    with pytest.raises(ValidationError, match="one reset per coupon"):
        FloatingRateBond.model_validate(
            bond.model_dump() | {"reset_frequency": CouponFrequency.MONTHLY}
        )


def test_penultimate_coupon_cannot_be_the_accrual_start():
    fixed = load_bonds_json(SAMPLE / "bonds.json")[0]
    with pytest.raises(ValidationError, match="penultimate_coupon_date"):
        FixedRateBond.model_validate(
            fixed.model_dump() | {"penultimate_coupon_date": fixed.issue_date}
        )


def test_bundled_calendars_cover_the_synthetic_term_sheets():
    for bond in load_bonds_json(SAMPLE / "bonds.json"):
        calendar = get_calendar(bond.calendar_id)
        assert (
            calendar.valid_from <= bond.issue_date <= bond.maturity_date <= calendar.valid_through
        )
        if isinstance(bond, FloatingRateBond):
            assert calendar == get_calendar(bond.fixing_calendar_id)
