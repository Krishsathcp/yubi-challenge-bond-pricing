from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext
from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bond_engine.calendars import HolidayCalendar
from bond_engine.conventions import ReferencePeriod, add_months
from bond_engine.models.bonds import FixedRateBond, ZeroCouponBond
from bond_engine.models.enums import BusinessDayConvention as BDC
from bond_engine.models.enums import CouponFrequency as CF
from bond_engine.models.enums import DayCountConvention as DC
from bond_engine.models.enums import StubConvention as Stub
from bond_engine.models.exceptions import (
    CalendarError,
    InvalidBondTermsError,
    InvalidDateRangeError,
)
from bond_engine.models.valuation import ValuationContext
from bond_engine.schedules import CashFlowType, generate_cash_flows, generate_coupon_schedule


def _fixed(**changes):
    terms = dict(
        bond_id="FIXED",
        currency="USD",
        face_value="1000",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 15),
        coupon_rate="0.06",
        coupon_frequency=CF.SEMIANNUAL,
        day_count=DC.ACT_ACT_ICMA,
        business_day=BDC.UNADJUSTED,
        calendar_id="WEEKENDS_ONLY",
        settlement_lag=0,
    )
    return FixedRateBond(**(terms | changes))


@pytest.mark.unit
@pytest.mark.parametrize(
    "stub,start,end,stub_start,stub_end,refs,expected",
    [
        (
            Stub.SHORT_FRONT,
            "2024-04-15",
            "2025-01-15",
            "2024-04-15",
            "2024-07-15",
            ("2024-01-15", "2024-07-15"),
            "0.25",
        ),
        (
            Stub.LONG_FRONT,
            "2024-04-15",
            "2025-07-15",
            "2024-04-15",
            "2025-01-15",
            ("2024-01-15", "2024-07-15", "2025-01-15"),
            "0.75",
        ),
        (
            Stub.SHORT_BACK,
            "2024-01-15",
            "2024-10-15",
            "2024-07-15",
            "2024-10-15",
            ("2024-07-15", "2025-01-15"),
            "0.25",
        ),
        (
            Stub.LONG_BACK,
            "2023-07-15",
            "2024-10-15",
            "2024-01-15",
            "2024-10-15",
            ("2024-01-15", "2024-07-15", "2025-01-15"),
            "0.75",
        ),
    ],
)
def test_icma_stub_exact_examples(stub, start, end, stub_start, stub_end, refs, expected):
    bond = _fixed(issue_date=start, maturity_date=end, stub_convention=stub)
    schedule = generate_coupon_schedule(bond)
    (period,) = [row for row in schedule.periods if not row.is_regular]
    assert period.stub is stub
    assert (str(period.accrual_start), str(period.accrual_end)) == (stub_start, stub_end)
    boundaries = [str(ref.start) for ref in period.reference_periods]
    boundaries.append(str(period.reference_periods[-1].end))
    assert tuple(boundaries) == refs
    assert period.year_fraction == Decimal(expected)
    assert generate_cash_flows(bond)[period.sequence - 1].amount == Decimal(expected) * 60


@pytest.mark.unit
@pytest.mark.parametrize("frequency", [CF.ANNUAL, CF.SEMIANNUAL, CF.QUARTERLY, CF.MONTHLY])
def test_eom_regular_frequencies(frequency):
    start = date(2023, 8, 31)
    periods = generate_coupon_schedule(
        _fixed(
            issue_date=start,
            maturity_date=date(2025, 8, 31),
            coupon_frequency=frequency,
            end_of_month=True,
        )
    ).periods
    assert len(periods) == 2 * frequency.periods_per_year
    for index, period in enumerate(periods, 1):
        assert period.accrual_end == add_months(
            start, index * (12 // frequency.periods_per_year), preserve_end_of_month=True
        )
        assert period.reference_periods == (
            ReferencePeriod(period.accrual_start, period.accrual_end),
        )


@pytest.mark.unit
def test_dated_anchor_and_explicit_coupon_dates_without_february_drift():
    bond = _fixed(
        issue_date="2024-01-15",
        dated_date="2024-01-31",
        maturity_date="2024-04-30",
        coupon_frequency=CF.MONTHLY,
        first_coupon_date="2024-02-29",
        penultimate_coupon_date="2024-03-31",
    )
    schedule = generate_coupon_schedule(bond)
    assert schedule.accrual_anchor == date(2024, 1, 31)
    assert [p.accrual_end for p in schedule.periods] == [
        date(2024, 2, 29),
        date(2024, 3, 31),
        date(2024, 4, 30),
    ]


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "terms",
    [
        {"stub_convention": Stub.SHORT_FRONT},
        {"maturity_date": "2024-04-15", "stub_convention": Stub.LONG_BACK},
        {"maturity_date": "2024-10-15"},
        {"first_coupon_date": "2024-07-14"},
        {"first_coupon_date": "2024-04-15", "penultimate_coupon_date": "2024-07-14"},
        {
            "maturity_date": "2024-10-15",
            "stub_convention": Stub.LONG_BACK,
            "penultimate_coupon_date": "2024-07-15",
        },
    ],
)
def test_reject_inconsistent_grid(terms):
    with pytest.raises(InvalidBondTermsError):
        generate_coupon_schedule(_fixed(**terms))


@pytest.mark.unit
def test_very_short_single_coupon_has_full_reference_period():
    bond = _fixed(
        maturity_date="2024-01-16", stub_convention=Stub.SHORT_BACK, first_coupon_date="2024-01-16"
    )
    (period,) = generate_coupon_schedule(bond).periods
    assert period.reference_periods == (ReferencePeriod(date(2024, 1, 15), date(2024, 7, 15)),)
    assert period.year_fraction == Decimal("0.002747252747252747252747252747")


@pytest.mark.unit
def test_same_adjusted_date_preserves_three_obligations():
    closed = frozenset(date(2024, 2, 29) + timedelta(days=n) for n in range(32))
    calendar = HolidayCalendar("closed", holidays=closed)
    bond = _fixed(
        issue_date="2024-01-31",
        maturity_date="2024-03-31",
        coupon_frequency=CF.MONTHLY,
        business_day=BDC.FOLLOWING,
        calendar_id="closed",
        redemption_factor="1.025",
    )
    flows = generate_cash_flows(bond, calendar_lookup=lambda _: calendar)
    assert [f.payment_date for f in flows] == [date(2024, 4, 1)] * 3
    assert [f.contractual_date for f in flows] == [
        date(2024, 2, 29),
        date(2024, 3, 31),
        date(2024, 3, 31),
    ]
    assert [f.flow_type for f in flows] == [
        CashFlowType.COUPON,
        CashFlowType.COUPON,
        CashFlowType.PRINCIPAL,
    ]
    assert flows[-1].amount == Decimal("1025")


@pytest.mark.unit
@pytest.mark.parametrize(
    "convention,start,end,expected_payment",
    [
        (BDC.MODIFIED_FOLLOWING, date(2024, 5, 31), date(2024, 8, 31), date(2024, 8, 30)),
        (BDC.MODIFIED_PRECEDING, date(2024, 3, 1), date(2024, 6, 1), date(2024, 6, 3)),
        (BDC.FOLLOWING, date(2024, 9, 30), date(2024, 12, 30), date(2025, 1, 2)),
    ],
)
def test_payment_roll_leaves_contractual_dates_intact(convention, start, end, expected_payment):
    calendar = HolidayCalendar(
        "QTEST",
        holidays=frozenset(
            {
                date(2024, 12, 30),
                date(2024, 12, 31),
                date(2025, 1, 1),
            }
        ),
    )
    bond = _fixed(
        issue_date=start,
        maturity_date=end,
        coupon_frequency=CF.QUARTERLY,
        business_day=convention,
        calendar_id="QTEST",
    )
    (period,) = generate_coupon_schedule(bond, calendar_lookup=lambda _: calendar).periods
    assert (period.accrual_start, period.accrual_end, period.payment_date) == (
        start,
        end,
        expected_payment,
    )
    assert period.year_fraction == Decimal("0.25")


@pytest.mark.adversarial
def test_unknown_calendar_and_coverage_failure():
    with pytest.raises(CalendarError):
        generate_coupon_schedule(_fixed(calendar_id="unknown"))
    short = HolidayCalendar("short", valid_through=date(2024, 12, 31))
    with pytest.raises(CalendarError):
        generate_coupon_schedule(
            _fixed(calendar_id="short", business_day=BDC.FOLLOWING), calendar_lookup=lambda _: short
        )


@pytest.mark.unit
@pytest.mark.parametrize("day_count", list(DC))
def test_fixed_coupon_and_decimal_replay(day_count):
    bond = _fixed(
        day_count=day_count,
        face_value="1234567890.1234567890123456789",
        coupon_rate="0.12345678901234567890123456789",
        redemption_factor="1.02",
    )
    normal = generate_cash_flows(bond)
    with localcontext(prec=2, rounding=ROUND_DOWN) as hostile:
        hostile.traps[Inexact] = True
        assert normal == generate_cash_flows(bond)
    for flow in normal[:-1]:
        with localcontext(prec=100):
            expected = bond.face_value * bond.coupon_rate * flow.period.year_fraction
        assert flow.amount == +expected


@pytest.mark.unit
def test_zero_coupon_rate_and_zero_coupon_bond_contracts():
    fixed = _fixed(coupon_rate="0")
    assert [flow.amount for flow in generate_cash_flows(fixed)] == [0, 0, 1000]
    zero = ZeroCouponBond(
        **(
            fixed.model_dump(exclude={"coupon_rate", "coupon_frequency", "bond_type"})
            | {"redemption_factor": "1.03"}
        )
    )
    assert not generate_coupon_schedule(zero).periods
    (flow,) = generate_cash_flows(zero)
    assert (flow.flow_type, flow.amount) == (CashFlowType.PRINCIPAL, Decimal(1030))


@pytest.mark.unit
@pytest.mark.parametrize(
    "settlement,count",
    [
        ("2024-07-15", 3),
        ("2024-07-16", 3),
        ("2025-01-18", 2),
        ("2025-01-19", 2),
        ("2025-01-20", 0),
        ("2025-01-21", 0),
    ],
)
def test_entitlement_uses_payment_dates(settlement, count):
    context = ValuationContext(
        valuation_date=settlement, settlement_date=settlement, snapshot_id="unused"
    )
    bond = _fixed(
        maturity_date="2025-01-18", stub_convention=Stub.SHORT_BACK, business_day=BDC.FOLLOWING
    )
    flows = generate_cash_flows(bond, context=context)
    assert len(flows) == count
    assert all(flow.payment_date > context.settlement_date for flow in flows)


@pytest.mark.adversarial
def test_pre_issue_settlement_fails_explicitly():
    context = ValuationContext(
        valuation_date="2024-01-01", settlement_date="2024-01-01", snapshot_id="unused"
    )
    with pytest.raises(InvalidDateRangeError, match="before issue"):
        generate_cash_flows(_fixed(), context=context)


@pytest.mark.invariants
@given(
    st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31)),
    st.sampled_from((CF.MONTHLY, CF.QUARTERLY, CF.SEMIANNUAL, CF.ANNUAL)),
    st.integers(1, 18),
    st.booleans(),
)
def test_regular_schedule_continuity_order_and_redemption(start, frequency, count, eom):
    months = 12 // frequency.periods_per_year
    end = add_months(start, count * months, preserve_end_of_month=eom)
    bond = _fixed(issue_date=start, maturity_date=end, coupon_frequency=frequency, end_of_month=eom)
    periods = generate_coupon_schedule(bond).periods
    assert len(periods) == count
    assert periods[0].accrual_start == start and periods[-1].accrual_end == end
    assert all(
        period.accrual_start < period.accrual_end and period.is_regular for period in periods
    )
    assert all(left.accrual_end == right.accrual_start for left, right in pairwise(periods))
    flows = generate_cash_flows(bond)
    assert len(flows) == count + 1
    assert sum(flow.flow_type is CashFlowType.PRINCIPAL for flow in flows) == 1
