"""Audit regressions for representability and malformed financial inputs."""

from decimal import Decimal, InvalidOperation, localcontext

import pytest

from bond_engine.market_data.ingestion import load_bonds_json, parse_curve_nodes_csv
from bond_engine.models.bonds import ZeroCouponBond
from bond_engine.models.exceptions import InputParsingError, NumericalDomainError
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingStatus, price_from_yield
from bond_engine.schedules.cash_flows import coupon_amount

pytestmark = pytest.mark.adversarial


def test_unrepresentable_coupon_and_pv_fail_instead_of_silently_going_to_zero():
    with pytest.raises(NumericalDomainError, match="Coupon amount"):
        coupon_amount(Decimal("1e-600000"), Decimal("1e-600000"), Decimal(1))
    bond = ZeroCouponBond(
        bond_id="UNDERFLOW",
        currency="USD",
        face_value="1e-600000",
        issue_date="2021-01-01",
        maturity_date="2022-01-01",
        day_count="ACT/365F",
        calendar_id="WEEKENDS_ONLY",
        business_day="UNADJUSTED",
        settlement_lag=0,
    )
    context = ValuationContext(
        valuation_date="2021-01-01",
        settlement_date="2021-01-01",
        snapshot_id="NO_MARKET",
        yield_compounding="SIMPLE",
        yield_day_count="ACT/365F",
    )
    with pytest.raises(NumericalDomainError, match="Price exceeds"):
        price_from_yield(bond, Decimal("1e600000"), context)
    exact = price_from_yield(bond, Decimal(0), context)
    assert exact.status is PricingStatus.ACTIVE and exact.dirty_per_100 == 100


def test_unterminated_csv_quote_is_not_a_valid_financial_value():
    with pytest.raises(InputParsingError, match="Malformed CSV"):
        parse_curve_nodes_csv('curve_id,node_date,value\nX,2027-01-01,"0.95')
    assert parse_curve_nodes_csv('curve_id,node_date,value\nX,2027-01-01,"0.95"')["X"][
        0
    ].value == Decimal("0.95")


@pytest.mark.parametrize("bad_utf8", [True, False])
def test_json_encoding_and_unrepresentable_exponent_have_typed_errors(tmp_path, bad_utf8):
    source = tmp_path / "invalid.json"
    source.write_bytes(
        b"\xff" if bad_utf8 else b'[{"face_value":1e999999999999999999999999999999}]'
    )
    for trap in (True, False):
        with localcontext() as caller:
            caller.traps[InvalidOperation] = trap
            with pytest.raises(InputParsingError) as error:
                load_bonds_json(source)
        assert error.value.context["file"] == str(source)
