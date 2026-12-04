"""Profile the pre-optimization reference workflow on three instrument types."""

import cProfile
import json
import pstats
from dataclasses import asdict

from portfolio_generator import load_inputs

from bond_engine.pricing import price_bond


def main():
    names = {
        "validate_python",
        "generate_coupon_schedule",
        "adjust",
        "generate_cash_flows",
        "project_reference_rate",
        "discount_factor",
        "coupon_amount",
        "_accruals",
        "price",
        "asdict",
        "dumps",
    }
    modules = {
        "engine.py",
        "cash_flows.py",
        "coupons.py",
        "holidays.py",
        "curves.py",
        "dataclasses.py",
        "__init__.py",
        "type_adapter.py",
    }
    for index in (0, 3, 4):
        profiler = cProfile.Profile()
        with profiler:
            for _ in range(200):
                bonds, market, context = load_inputs()
                result = price_bond(bonds[index], market, context)
                json.dumps(asdict(result), default=str)
        stats = pstats.Stats(profiler).strip_dirs()
        rows = {
            f"{module}:{name}": {"cumulative_s": row[3], "self_s": row[2]}
            for (module, _, name), row in stats.stats.items()
            if module in modules and name in names
        }
        print(
            json.dumps(
                {"bond_id": bonds[index].bond_id, "profile_total_s": stats.total_tt, "rows": rows},
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
