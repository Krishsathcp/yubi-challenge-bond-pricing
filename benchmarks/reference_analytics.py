"""Measure separate Decimal solver, derivative, and exact scenario passes."""

from pathlib import Path
from statistics import median
from time import perf_counter_ns

from bond_engine.analytics import (
    DEFAULT_SHOCKS,
    SolverStatus,
    YieldRequest,
    discount_curve_risk,
    prepare_yield,
    solve_implied_yield,
    yield_risk,
    yield_scenarios,
)
from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.enums import DayCountConvention
from bond_engine.pricing import price_bond


def main() -> None:
    sample = Path(__file__).resolve().parents[1] / "data" / "sample"
    market = MarketDataStore(load_market_snapshot_json(sample / "market_snapshot.json"))
    context = load_valuation_context_json(sample / "valuation_context.json").model_copy(
        update={"yield_day_count": DayCountConvention.ACT_365F}
    )
    books = tuple(
        prepare_yield(price_bond(bond, market, context), context, compounding_frequency=2)
        for bond in load_bonds_json(sample / "bonds.json")
    )
    requests = tuple(YieldRequest(book.base_price.dirty_per_100) for book in books)
    warmups, repetitions = 3, 21
    measurements = {"yield_solve": [], "yield_risk": [], "scenarios": []}
    for repetition in range(warmups + repetitions):
        start = perf_counter_ns()
        solves = tuple(
            solve_implied_yield(book, request)
            for book, request in zip(books, requests, strict=True)
        )
        after_solve = perf_counter_ns()
        assert all(s.status is SolverStatus.CONVERGED for s in solves)
        rates = tuple(s.annual_yield for s in solves)
        risks = tuple(yield_risk(book, rate) for book, rate in zip(books, rates, strict=True))
        after_risk = perf_counter_ns()
        rows = tuple(
            (yield_scenarios(book, rate, risk=risk), discount_curve_risk(book.base_price).scenarios)
            for book, rate, risk in zip(books, rates, risks, strict=True)
        )
        end = perf_counter_ns()
        assert all(not row.error for pair in rows for group in pair for row in group)
        if repetition >= warmups:
            measurements["yield_solve"].append((after_solve - start) / 1_000_000)
            measurements["yield_risk"].append((after_risk - after_solve) / 1_000_000)
            measurements["scenarios"].append((end - after_risk) / 1_000_000)
    print(
        f"{len(books)} bonds, {len(DEFAULT_SHOCKS) * 2 * len(books)} scenario rows per repetition"
    )
    print(f"{warmups} warm-ups, {repetitions} timed repetitions")
    for name, values in measurements.items():
        print(
            f"{name}: median {median(values):.3f} ms, "
            f"min {min(values):.3f} ms, max {max(values):.3f} ms"
        )
    iterations = [s.iterations for s in solves]
    expansions = [s.bracket_expansions for s in solves]
    print(
        f"Bisection iterations min/median/max: "
        f"{min(iterations)}/{median(iterations)}/{max(iterations)}"
    )
    print(
        f"Bracket expansions min/median/max: "
        f"{min(expansions)}/{median(expansions)}/{max(expansions)}"
    )


if __name__ == "__main__":
    main()
