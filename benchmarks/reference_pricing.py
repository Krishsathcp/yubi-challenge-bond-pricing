"""Warm Decimal reference latency for the ten synthetic sample instruments."""

from pathlib import Path
from statistics import median
from time import perf_counter_ns

from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.pricing import price_bond


def main() -> None:
    sample = Path(__file__).resolve().parents[1] / "data" / "sample"
    bonds = load_bonds_json(sample / "bonds.json")
    market = MarketDataStore(load_market_snapshot_json(sample / "market_snapshot.json"))
    context = load_valuation_context_json(sample / "valuation_context.json")
    warmups, repetitions = 5, 31
    elapsed = []
    for repetition in range(warmups + repetitions):
        start = perf_counter_ns()
        results = tuple(price_bond(bond, market, context) for bond in bonds)
        duration = perf_counter_ns() - start
        assert len(results) == len(bonds) and all(
            result.eligible_cash_flow_count for result in results
        )
        if repetition >= warmups:
            elapsed.append(duration / 1_000_000)
    print(f"{len(bonds)} bonds, {warmups} warm-ups, {repetitions} timed repetitions")
    print(f"Median {median(elapsed):.3f} ms, min {min(elapsed):.3f} ms, max {max(elapsed):.3f} ms")


if __name__ == "__main__":
    main()
