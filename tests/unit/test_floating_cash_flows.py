from datetime import date
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext

import pytest

from bond_engine.calendars import WEEKENDS_ONLY, HolidayCalendar
from bond_engine.market_data import MarketDataStore, MarketSnapshot
from bond_engine.models.bonds import FloatingRateBond
from bond_engine.models.exceptions import MissingHistoricalFixingError, MissingMarketCurveError
from bond_engine.models.valuation import ValuationContext
from bond_engine.schedules import RateProvenance, generate_cash_flows, generate_coupon_schedule

pytestmark = pytest.mark.unit


def _frn(**changes):
    terms = dict(
        bond_id="FRN",
        currency="USD",
        face_value="1000",
        issue_date="2024-01-15",
        maturity_date="2024-04-15",
        coupon_frequency="QUARTERLY",
        reset_frequency="QUARTERLY",
        day_count="ACT/360",
        business_day="FOLLOWING",
        calendar_id="WEEKENDS_ONLY",
        fixing_calendar_id="WEEKENDS_ONLY",
        settlement_lag=0,
        reference_index="TEST",
        fixing_lag=0,
        spread="0.002",
        reset_convention="FOLLOWING",
    )
    return FloatingRateBond(**(terms | changes))


def _market(as_of, fixing_date=None, observed=None, *, projection=True):
    curve = dict(
        curve_id="PROJECTION",
        currency="USD",
        as_of_date=as_of,
        value_type="DISCOUNT_FACTOR",
        day_count="ACT/365F",
        compounding="CONTINUOUS",
        interpolation="LOG_LINEAR_DF",
        extrapolation="NONE",
        nodes=[{"node_date": "2024-07-15", "value": "1.02"}],
    )
    projection_curves = (
        [dict(index_name="TEST", index_day_count="ACT/360", curve=curve)] if projection else []
    )
    fixings = (
        [dict(index_name="TEST", fixing_date=fixing_date, rate=observed)] if fixing_date else []
    )
    return MarketDataStore(
        MarketSnapshot(
            snapshot_id="SNAP",
            as_of_date=as_of,
            provenance="test",
            projection_curves=projection_curves,
            fixings=fixings,
        )
    )


def test_zero_lag_and_historical_fixing_dates():
    (period,) = generate_coupon_schedule(_frn()).periods
    assert period.reset_date == period.fixing_date == date(2024, 1, 15)
    (period,) = generate_coupon_schedule(_frn(fixing_lag=2)).periods
    assert period.reset_date == date(2024, 1, 15)
    assert period.fixing_date == date(2024, 1, 11)
    assert period.projection_end == date(2024, 4, 15)


def test_fixing_calendar_is_independent_of_payment_calendar():
    fixing = HolidayCalendar("FIXING", holidays=frozenset({date(2024, 1, 15)}))
    calendars = {calendar.calendar_id: calendar for calendar in (fixing, WEEKENDS_ONLY)}
    bond = _frn(fixing_calendar_id="FIXING", fixing_lag=1)
    (period,) = generate_coupon_schedule(bond, calendar_lookup=calendars.__getitem__).periods
    assert period.accrual_start == date(2024, 1, 15)
    assert period.reset_date == date(2024, 1, 16)
    assert period.fixing_date == date(2024, 1, 12)
    assert period.payment_date == date(2024, 4, 15)


@pytest.mark.parametrize("as_of", ["2024-01-15", "2024-01-16"])
@pytest.mark.parametrize(
    "observed,spread,floor,cap,expected",
    [
        ("0.04", "-0.002", "0.015", "0.05", "0.038"),
        ("0.07", "0.002", "0.015", "0.05", "0.05"),
        ("-0.03", "0.002", "0.015", "0.05", "0.015"),
    ],
)
def test_observed_spreads_caps_and_floors(as_of, observed, spread, floor, cap, expected):
    flow, _ = generate_cash_flows(
        _frn(spread=spread, floor_rate=floor, cap_rate=cap),
        market=_market(as_of, "2024-01-15", observed, projection=False),
    )
    assert flow.coupon_rate == Decimal(expected)
    assert flow.reference_rate == Decimal(observed)
    assert flow.rate_provenance is RateProvenance.OBSERVED
    assert flow.projection_curve_id is None


@pytest.mark.parametrize("as_of", ["2024-01-14", "2024-01-15"])
def test_forward_and_unpublished_same_day_fixing_stay_projected(as_of):
    market = _market(as_of)
    context = ValuationContext(
        valuation_date="2024-01-16", settlement_date="2024-01-16", snapshot_id="SNAP"
    )
    normal = generate_cash_flows(_frn(), market=market, context=context)
    with localcontext(prec=2, rounding=ROUND_DOWN) as hostile:
        hostile.traps[Inexact] = True
        assert normal == generate_cash_flows(_frn(), market=market, context=context)
    flow, _ = normal
    assert flow.amount < 0 and flow.reference_rate < 0
    assert flow.rate_provenance is RateProvenance.PROJECTED
    assert flow.projection_curve_id == "PROJECTION"


def test_missing_fixing_and_missing_curve_never_substitute():
    with pytest.raises(MissingHistoricalFixingError):
        generate_cash_flows(_frn(), market=_market("2024-01-16"))
    with pytest.raises(MissingMarketCurveError):
        generate_cash_flows(_frn(), market=_market("2024-01-15", projection=False))


def test_paid_coupons_do_not_require_historical_fixings():
    bond = _frn(maturity_date="2024-07-15")
    market = _market("2024-04-15", "2024-04-15", "0.035", projection=False)
    with pytest.raises(MissingHistoricalFixingError):
        generate_cash_flows(bond, market=market)
    context = ValuationContext(
        valuation_date="2024-04-15", settlement_date="2024-04-15", snapshot_id="SNAP"
    )
    coupon, principal = generate_cash_flows(bond, market=market, context=context)
    assert coupon.period.accrual_start == date(2024, 4, 15)
    assert coupon.rate_provenance is RateProvenance.OBSERVED
    assert principal.amount == Decimal(1000)
