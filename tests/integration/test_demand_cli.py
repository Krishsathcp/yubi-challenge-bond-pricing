import json

import pytest

from bond_engine.cli import main

pytestmark = pytest.mark.integration


def test_portfolio_preserves_all_priced_bonds_and_structured_provenance(capsys):
    assert (
        main(
            [
                "demand",
                "portfolio",
                "--bonds",
                "data/sample/bonds.json",
                "--market",
                "data/sample/market_snapshot.json",
                "--context",
                "data/sample/valuation_context.json",
                "--models",
                "data/sample/demand_models.json",
                "--observations",
                "data/sample/demand_observations.json",
                "--fit-series",
                "noisy-unit",
                "--yield-day-count",
                "ACT/365F",
                "--compounding-frequency",
                "2",
                "--rate-shock=0",
            ]
        )
        == 0
    )
    results = json.loads(capsys.readouterr().out)["bonds"]
    assert len(results) == 10
    available = [row for row in results if row["status"] == "AVAILABLE"]
    assert len(available) == 3
    assert {row["estimate"]["scope"]["source_type"] for row in available} == {
        "assumed",
        "synthetic",
    }
    assert all(row["pricing"]["status"] == "ACTIVE" for row in results)
    for row in available:
        assert all(scenario["scenario"] == row["estimate"] for scenario in row["rate_scenarios"])


def test_invalid_scenario_returns_error_row_and_nonzero(capsys):
    assert (
        main(
            [
                "demand",
                "scenarios",
                "--models",
                "data/sample/demand_models.json",
                "--source-id",
                "fixed-assumption",
                "--price",
                "100",
                "--shock=-100",
                "--shock=0",
            ]
        )
        == 1
    )
    invalid, valid = json.loads(capsys.readouterr().out)["scenarios"]
    assert invalid["scenario"] is None and invalid["error"]
    assert valid["percentage_quantity_change"] == "0"
