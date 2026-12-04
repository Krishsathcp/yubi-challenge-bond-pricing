"""Synthetic portfolios with shared or heterogeneous contractual grids."""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import TypeAdapter

from bond_engine.batch import schedule_signature
from bond_engine.conventions import add_months
from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec, FloatingRateBond
from bond_engine.models.enums import CouponFrequency, DayCountConvention

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"
_ADAPTER = TypeAdapter(BondSpec)
_FREQUENCIES = (
    CouponFrequency.MONTHLY,
    CouponFrequency.QUARTERLY,
    CouponFrequency.SEMIANNUAL,
    CouponFrequency.ANNUAL,
)
_DAY_COUNTS = tuple(DayCountConvention)


def load_inputs():
    return (
        load_bonds_json(SAMPLE / "bonds.json"),
        MarketDataStore(load_market_snapshot_json(SAMPLE / "market_snapshot.json")),
        load_valuation_context_json(SAMPLE / "valuation_context.json"),
    )


def generate(size: int, family: str, templates: tuple[BondSpec, ...]) -> tuple[BondSpec, ...]:
    if family not in {"repeated", "heterogeneous"} or size < 0:
        raise ValueError("Expected a nonnegative size and a supported portfolio family.")
    rows = []
    for index in range(size):
        template = templates[index % len(templates)]
        position = index // len(templates)
        data = template.model_dump()
        data["bond_id"] = f"SYNTH-{family}-{index:06d}"
        data["face_value"] = Decimal(1000 + (index * 337) % 99000)
        if "coupon_rate" in data:
            data["coupon_rate"] = Decimal(100 + (index * 19) % 650) / 10000
        if family == "heterogeneous":
            if isinstance(template, FloatingRateBond):
                # Keep the observed first/reset periods and change the number of later coupons.
                months = 3 * (6 + position % 14)
                data["maturity_date"] = add_months(template.issue_date, months)
            elif template.bond_type.value == "ZERO_COUPON":
                data["maturity_date"] = date(2027, 1, 1) + timedelta(days=(position * 31) % 1800)
            else:
                frequency = _FREQUENCIES[(position + index % 10) % 4]
                tenor = 12 // frequency.periods_per_year
                start = date(2024, 1, 1) + timedelta(days=(position * 7 + index % 10) % 544)
                periods = (36 + (position // 14) % 40) // tenor + 1
                eom = position % 3 == 0
                maturity = add_months(start, periods * tenor, preserve_end_of_month=eom)
                stub = ("NONE", "SHORT_BACK", "LONG_BACK")[position // 3 % 3]
                if stub != "NONE":
                    maturity += timedelta(days=7)
                data.update(
                    issue_date=start,
                    maturity_date=maturity,
                    dated_date=None,
                    first_coupon_date=None,
                    penultimate_coupon_date=None,
                    coupon_frequency=frequency,
                    day_count=_DAY_COUNTS[(position + index % 10) % len(_DAY_COUNTS)],
                    stub_convention=stub,
                    end_of_month=eom,
                )
        rows.append(_ADAPTER.validate_python(data))
    return tuple(rows)


def portfolio_shape(bonds):
    return {
        "unique_schedule_signatures": len({schedule_signature(bond) for bond in bonds}),
        "instruments": dict(Counter(bond.bond_type for bond in bonds)),
    }
