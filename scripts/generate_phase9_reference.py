"""Regenerate a compact Decimal pricing baseline for Phase 9 comparisons."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from pydantic import TypeAdapter

from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingResult, price_bond, price_from_yield

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "reference" / "phase9_pricing.json"
BASE_TERMS = dict(
    currency="USD",
    face_value="1000",
    issue_date="2021-01-01",
    maturity_date="2023-01-01",
    day_count="30E/360",
    calendar_id="WEEKENDS_ONLY",
    business_day="PRECEDING",
    settlement_lag=0,
    bond_type="FIXED_RATE",
    coupon_rate="0.05",
    coupon_frequency="ANNUAL",
)


def expected(result: PricingResult) -> dict:
    sample_rows = result.present_values
    if len(sample_rows) > 2:
        sample_rows = (sample_rows[0], sample_rows[-1])
    return {
        "bond_id": result.bond_id,
        "currency": result.currency,
        "status": result.status,
        "dirty_monetary": str(result.dirty_monetary_price),
        "clean_monetary": str(result.clean_monetary_price),
        "accrued_monetary": str(result.accrued_interest),
        "dirty_per_100": str(result.dirty_per_100),
        "clean_per_100": str(result.clean_per_100),
        "eligible_cash_flow_count": result.eligible_cash_flow_count,
        "selected_payments": [
            {
                "type": row.cash_flow.flow_type,
                "contractual_date": row.cash_flow.contractual_date.isoformat(),
                "payment_date": row.cash_flow.payment_date.isoformat(),
                "amount": str(row.cash_flow.amount),
            }
            for row in sample_rows
        ],
    }


def independent_cases() -> list[dict]:
    cases = []
    zero = {
        key: value
        for key, value in BASE_TERMS.items()
        if key not in ("coupon_rate", "coupon_frequency")
    } | {"bond_type": "ZERO_COUPON", "maturity_date": "2022-01-01", "business_day": "UNADJUSTED"}

    def add(
        name, terms, settlement, annual_yield, validation, *, compounding="SIMPLE", frequency=None
    ):
        bond = TypeAdapter(BondSpec).validate_python(terms | {"bond_id": name})
        context = ValuationContext(
            valuation_date=settlement,
            settlement_date=settlement,
            snapshot_id="REFERENCE_NO_MARKET",
            yield_day_count="30E/360",
            yield_compounding=compounding,
        )
        result = price_from_yield(
            bond, Decimal(annual_yield), context, compounding_frequency=frequency
        )
        cases.append(
            {
                "method": "EXPLICIT_YIELD",
                "bond": bond.model_dump(mode="json"),
                "context": context.model_dump(mode="json"),
                "annual_yield": annual_yield,
                "compounding_frequency": frequency,
                "independent_check": validation,
                "expected": expected(result),
            }
        )

    add(
        "AUDIT-EOM-PAR",
        BASE_TERMS
        | dict(
            currency="EUR",
            face_value="5000",
            issue_date="2024-04-30",
            maturity_date="2026-04-30",
            coupon_frequency="SEMIANNUAL",
            end_of_month=True,
            coupon_rate="0.06",
        ),
        "2024-04-30",
        "0.06",
        "Semiannual par under matching 30E/360 and par redemption.",
        compounding="PERIODIC",
        frequency=2,
    )
    add(
        "AUDIT-NEGATIVE-NONPAR",
        zero | {"redemption_factor": "1.05"},
        "2021-01-01",
        "-0.2",
        "One-year simple discount: 1050 / 0.8 = 1312.5.",
    )
    add(
        "AUDIT-BEFORE-EARLY-PAYMENT",
        BASE_TERMS,
        "2021-12-30",
        "0",
        "Three eligible rows and accrued coupon 50 * 359 / 360.",
    )
    add(
        "AUDIT-ON-EARLY-PAYMENT",
        BASE_TERMS,
        "2021-12-31",
        "0",
        "Early-paid coupon leaves two eligible rows and no accrued interest.",
    )
    add(
        "AUDIT-AFTER-EARLY-PAYMENT",
        BASE_TERMS,
        "2022-01-02",
        "0",
        "Two eligible rows and new accrual 50 / 360.",
    )
    rolled = BASE_TERMS | {"business_day": "FOLLOWING", "maturity_date": "2022-01-01"}
    add(
        "AUDIT-ROLLED-FINAL-PENDING",
        rolled,
        "2022-01-02",
        "0",
        "Pending rolled coupon and principal are 50 and 1000. Full coupon accrued.",
    )
    add(
        "AUDIT-ROLLED-FINAL-PAID",
        rolled,
        "2022-01-03",
        "0",
        "Both obligations are excluded on final adjusted payment date.",
    )
    add(
        "AUDIT-SMALL-NOTIONAL",
        zero | {"face_value": "1e-80", "currency": "INR"},
        "2021-01-01",
        "0",
        "One eligible principal, monetary price equals notional.",
    )
    add(
        "AUDIT-LARGE-NOTIONAL",
        zero | {"face_value": "1e80", "maturity_date": "2101-01-01"},
        "2021-01-01",
        "0",
        "Long-dated zero at zero yield prices at its face value.",
    )
    return cases


def generate() -> str:
    bond_file = "data/sample/bonds.json"
    market_file = "data/sample/market_snapshot.json"
    context_file = "data/sample/valuation_context.json"
    market = MarketDataStore(load_market_snapshot_json(ROOT / market_file))
    context = load_valuation_context_json(ROOT / context_file)
    market_cases = [
        expected(price_bond(bond, market, context)) for bond in load_bonds_json(ROOT / bond_file)
    ]
    return (
        json.dumps(
            {
                "schema_version": 1,
                "provenance": (
                    "Decimal-engine regression fixtures. Synthetic inputs, not market prices."
                ),
                "decimal_policy": "28 significant digits, half-even, inexact underflow trapped",
                "market_portfolio": {
                    "method": "MARKET_CURVE",
                    "bonds_file": bond_file,
                    "market_file": market_file,
                    "context_file": context_file,
                    "expected_in_input_order": market_cases,
                },
                "explicit_yield_cases": independent_cases(),
            },
            indent=2,
        )
        + "\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify existing fixture without writing."
    )
    args = parser.parse_args()
    result = generate()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != result:
            print(f"Fixture missing or stale: {OUTPUT}")
            return 1
        print("Phase 9 reference fixture verified: 10 market and 9 explicit-yield cases.")
    else:
        OUTPUT.write_text(result, encoding="utf-8", newline="\n")
        print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
