"""Standalone demand and integrated pricing-to-demand baselines."""

from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from bond_engine.demand import (
    bond_demand_scenarios,
    fit_log_log,
    load_demand_models,
    load_demand_series,
    price_scenarios,
)
from bond_engine.market_data import (
    MarketDataStore,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.enums import DayCountConvention
from bond_engine.pricing import price_bond


def main():
    sample = Path(__file__).resolve().parents[1] / "data" / "sample"
    bonds = load_bonds_json(sample / "bonds.json")
    market = MarketDataStore(load_market_snapshot_json(sample / "market_snapshot.json"))
    context = load_valuation_context_json(sample / "valuation_context.json").model_copy(
        update={"yield_day_count": DayCountConvention.ACT_365F},
    )
    models = load_demand_models(sample / "demand_models.json")
    series = load_demand_series(sample / "demand_observations.json")[1]
    shocks = tuple(Decimal(value % 41 - 20) for value in range(1000))
    rate_shocks = (Decimal(-100), Decimal(0), Decimal(100))
    configured = {entry.scope.bond_id: entry for entry in (*models, fit_log_log(series))}

    def integrated():
        return tuple(
            bond_demand_scenarios(
                price_bond(bond, market, context),
                configured.get(bond.bond_id),
                context=context,
                compounding_frequency=2,
                rate_shocks=rate_shocks,
            )
            for bond in bonds
        )

    workloads = {
        "standalone_1000_scenarios": lambda: price_scenarios(models[0], Decimal(100), shocks),
        "fit_6_observations": lambda: fit_log_log(series),
        "integrated_10_bonds_45_rows": integrated,
    }
    warmups, repetitions = 3, 21
    print(f"{warmups} warm-ups, {repetitions} timed repetitions per workload")
    for name, run in workloads.items():
        elapsed = []
        for iteration in range(warmups + repetitions):
            start = perf_counter_ns()
            result = run()
            duration = (perf_counter_ns() - start) / 1_000_000
            assert result is not None
            if iteration >= warmups:
                elapsed.append(duration)
        print(
            f"{name}: median {median(elapsed):.3f} ms, "
            f"min {min(elapsed):.3f} ms, max {max(elapsed):.3f} ms"
        )


if __name__ == "__main__":
    main()
