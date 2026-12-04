"""QuantLib oracles for equivalent unadjusted schedules and dated cash flows."""

from datetime import date
from decimal import Decimal

import pytest

from bond_engine.calendars import HolidayCalendar
from bond_engine.market_data import MarketDataStore, MarketSnapshot
from bond_engine.models.bonds import FixedRateBond, FloatingRateBond, ZeroCouponBond
from bond_engine.schedules import RateProvenance, generate_cash_flows, generate_coupon_schedule

ql = pytest.importorskip("QuantLib")
pytestmark = pytest.mark.reference


def qdate(value):
    if isinstance(value, str):
        value = date.fromisoformat(value)
    return ql.Date(value.day, value.month, value.year)


def assert_amount(actual, expected):
    reference = Decimal(str(expected))
    assert abs(actual - reference) <= Decimal("1e-9") + Decimal("1e-12") * abs(reference)


@pytest.fixture
def calendars():
    holidays = frozenset({date(2024, 9, 2), date(2024, 9, 3), date(2024, 12, 25)})
    custom = HolidayCalendar("QTEST", holidays=holidays)
    oracle = ql.BespokeCalendar("QTEST")
    oracle.addWeekend(ql.Saturday)
    oracle.addWeekend(ql.Sunday)
    for day in sorted(holidays):
        oracle.addHoliday(qdate(day))
    return custom, oracle


@pytest.mark.parametrize(
    "frequency,months,start,end,eom,stub,explicit_first,explicit_last",
    [
        ("ANNUAL", 12, "2024-01-15", "2027-01-15", False, "NONE", None, None),
        ("SEMIANNUAL", 6, "2024-02-29", "2026-02-28", True, "NONE", None, None),
        ("QUARTERLY", 3, "2023-08-31", "2025-08-31", True, "NONE", None, None),
        ("MONTHLY", 1, "2024-01-31", "2025-01-31", True, "NONE", None, None),
        ("SEMIANNUAL", 6, "2024-04-15", "2025-01-15", False, "SHORT_FRONT", "2024-07-15", None),
        ("SEMIANNUAL", 6, "2024-04-15", "2025-07-15", False, "LONG_FRONT", "2025-01-15", None),
        ("SEMIANNUAL", 6, "2024-01-15", "2024-10-15", False, "SHORT_BACK", None, "2024-07-15"),
        ("SEMIANNUAL", 6, "2023-07-15", "2024-10-15", False, "LONG_BACK", None, "2024-01-15"),
        ("QUARTERLY", 3, "2024-08-31", "2025-08-31", True, "NONE", None, None),
    ],
)
def test_fixed_schedules_and_icma_amounts_match_quantlib(
    calendars,
    frequency,
    months,
    start,
    end,
    eom,
    stub,
    explicit_first,
    explicit_last,
):
    calendar, oracle = calendars
    bond = FixedRateBond(
        bond_id="FIXED",
        currency="USD",
        face_value="100000",
        issue_date=start,
        maturity_date=end,
        redemption_factor="1.025",
        coupon_rate="0.0525",
        coupon_frequency=frequency,
        day_count="ACT/ACT ICMA",
        business_day="FOLLOWING",
        calendar_id="QTEST",
        settlement_lag=0,
        end_of_month=eom,
        stub_convention=stub,
        first_coupon_date=explicit_first,
        penultimate_coupon_date=explicit_last,
    )
    schedule = ql.Schedule(
        qdate(start),
        qdate(end),
        ql.Period(months, ql.Months),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward if stub.endswith("FRONT") else ql.DateGeneration.Forward,
        eom,
        qdate(explicit_first) if explicit_first else ql.Date(),
        qdate(explicit_last) if explicit_last else ql.Date(),
    )
    qbond = ql.FixedRateBond(
        0,
        100000,
        schedule,
        [0.0525],
        ql.ActualActual(ql.ActualActual.ISMA, schedule),
        ql.Following,
        102.5,
        qdate(start),
        oracle,
    )
    actual = generate_coupon_schedule(bond, calendar_lookup=lambda _: calendar)
    assert [qdate(actual.accrual_anchor), *[qdate(p.accrual_end) for p in actual.periods]] == list(
        schedule
    )
    flows = generate_cash_flows(bond, calendar_lookup=lambda _: calendar)
    for flow, expected in zip(flows, qbond.cashflows(), strict=True):
        assert qdate(flow.payment_date) == expected.date()
        assert_amount(flow.amount, expected.amount())


def test_zero_coupon_non_par_redemption_matches_quantlib(calendars):
    calendar, oracle = calendars
    bond = ZeroCouponBond(
        bond_id="ZERO",
        currency="USD",
        face_value="2500",
        issue_date="2024-01-15",
        maturity_date="2024-08-31",
        redemption_factor="1.05",
        day_count="ACT/365F",
        business_day="FOLLOWING",
        calendar_id="QTEST",
        settlement_lag=2,
    )
    expected = ql.ZeroCouponBond(2, oracle, 2500, qdate(bond.maturity_date), ql.Following, 105)
    (flow,) = generate_cash_flows(bond, calendar_lookup=lambda _: calendar)
    (redemption,) = expected.cashflows()
    assert qdate(flow.payment_date) == redemption.date() == ql.Date(4, 9, 2024)
    assert_amount(flow.amount, redemption.amount())


@pytest.mark.parametrize("observed", [False, True])
def test_floating_fixing_and_amount_match_equivalent_quantlib_index(calendars, observed):
    calendar, oracle = calendars
    as_of = "2024-01-16" if observed else "2024-01-10"
    bond = FloatingRateBond(
        bond_id="FRN",
        currency="USD",
        face_value="100000",
        issue_date="2024-01-15",
        maturity_date="2024-04-15",
        coupon_frequency="QUARTERLY",
        reset_frequency="QUARTERLY",
        day_count="ACT/360",
        calendar_id="QTEST",
        fixing_calendar_id="QTEST",
        business_day="FOLLOWING",
        reset_convention="FOLLOWING",
        settlement_lag=0,
        fixing_lag=2,
        reference_index="PHASE4_TEST",
        spread="0.002",
    )
    curve_node = "2024-07-15"
    curve = dict(
        curve_id="REF",
        currency="USD",
        as_of_date=as_of,
        value_type="DISCOUNT_FACTOR",
        day_count="ACT/365F",
        compounding="CONTINUOUS",
        interpolation="LOG_LINEAR_DF",
        extrapolation="NONE",
        nodes=[dict(node_date=curve_node, value="0.975")],
    )
    fixing = "2024-01-11"
    market = MarketDataStore(
        MarketSnapshot(
            snapshot_id="TEST",
            as_of_date=as_of,
            provenance="test",
            projection_curves=[
                dict(index_name=bond.reference_index, index_day_count="ACT/360", curve=curve)
            ],
            fixings=[dict(index_name=bond.reference_index, fixing_date=fixing, rate="0.039")]
            if observed
            else [],
        )
    )
    actual, _ = generate_cash_flows(bond, market=market, calendar_lookup=lambda _: calendar)
    qcurve = ql.DiscountCurve([qdate(as_of), qdate(curve_node)], [1, 0.975], ql.Actual365Fixed())
    index = ql.IborIndex(
        "YubiPhase4TestObserved" if observed else "YubiPhase4TestProjected",
        ql.Period(3, ql.Months),
        2,
        ql.USDCurrency(),
        oracle,
        ql.Following,
        False,
        ql.Actual360(),
        ql.YieldTermStructureHandle(qcurve),
    )
    settings = ql.Settings.instance()
    try:
        with ql.SavedSettings():
            settings.evaluationDate = qdate(as_of)
            if observed:
                index.addFixing(qdate(fixing), 0.039)
            expected_fixing = index.fixingDate(qdate(bond.issue_date))
            assert qdate(actual.period.fixing_date) == expected_fixing
            reference = index.fixing(expected_fixing)
            coupon = ql.FixedRateCoupon(
                qdate(bond.maturity_date),
                100000,
                reference + 0.002,
                ql.Actual360(),
                qdate(bond.issue_date),
                qdate(bond.maturity_date),
            )
            assert abs(actual.reference_rate - Decimal(str(reference))) <= Decimal("1e-14")
            assert_amount(actual.amount, coupon.amount())
    finally:
        if observed:
            index.clearFixings()
    assert actual.rate_provenance is (
        RateProvenance.OBSERVED if observed else RateProvenance.PROJECTED
    )
