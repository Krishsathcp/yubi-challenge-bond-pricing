"""Tests for the Phase 1 CLI foundation."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from bond_engine import __version__
from bond_engine.cli import collect_diagnostics, main


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    """Invoke bond_engine.cli in a fresh Python subprocess."""
    return subprocess.run(
        [sys.executable, "-m", "bond_engine.cli", *args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.unit
def test_cli_help() -> None:
    """`python -m bond_engine.cli --help` exits cleanly and describes commands."""
    result = _run_cli("--help")
    assert result.returncode == 0
    assert "bond-engine" in result.stdout
    assert "doctor" in result.stdout
    assert "not implemented yet" in " ".join(result.stdout.lower().split())


@pytest.mark.unit
def test_cli_version() -> None:
    """`python -m bond_engine.cli --version` reports the installed package version."""
    result = _run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == f"bond-engine {__version__}"


@pytest.mark.unit
def test_cli_doctor_text() -> None:
    """`python -m bond_engine.cli doctor` prints runtime and dependency diagnostics."""
    result = _run_cli("doctor")
    assert result.returncode == 0
    output = result.stdout
    assert "yubi-challenge-bond-pricing" in output
    assert "Pricing implemented: True" in output
    for capability in (
        "yield solving",
        "risk analytics",
        "demand elasticity",
        "local Docker evaluator",
    ):
        assert capability.lower() in output.lower()
    assert "Python: 3.12." in output
    assert "pydantic:" in output
    assert "numpy:" in output


@pytest.mark.unit
def test_cli_doctor_json() -> None:
    """`python -m bond_engine.cli doctor --json` emits valid structured diagnostics."""
    result = _run_cli("doctor", "--json")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["package"]["name"] == "yubi-challenge-bond-pricing"
    assert payload["package"]["version"] == __version__
    assert payload["engine"]["pricing_implemented"] is True
    assert payload["engine"]["phase"] == "evaluator-release"
    assert payload["engine"]["demand_implemented"] is True
    assert payload["runtime"]["python_version"].startswith("3.12.")
    assert "pydantic" in payload["dependencies"]
    assert "numpy" in payload["dependencies"]


@pytest.mark.integration
def test_analytics_cli_ordered_shocks_and_clean_quote() -> None:
    result = _run_cli(
        "analytics",
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
        "--yield-day-count",
        "ACT/365F",
        "--compounding-frequency",
        "2",
        "--target-price",
        "100",
        "--quote-basis",
        "PER_100",
        "--price-type",
        "CLEAN",
        "--shock-bps=25",
        "--shock-bps=-25",
        "--shock-bps=0",
        "--json",
    )
    assert result.returncode == 0, result.stdout or result.stderr
    rows = json.loads(result.stdout)["bonds"]
    assert len(rows) == 10
    for row in rows:
        assert row["implied_yield"]["status"] == "CONVERGED"
        assert row["implied_yield"]["request"]["price_type"] == "CLEAN"
        assert [item["shock_bps"] for item in row["yield_scenarios"]] == ["25", "-25", "0"]
        if row["base_price"]["bond_type"] == "FLOATING_RATE":
            assert row["yield_assumption"] == "PROJECTED_CASH_FLOW_IMPLIED_YIELD"


@pytest.mark.unit
def test_cli_main_in_process_and_invalid_command() -> None:
    """In-process `main()` handles doctor and rejects unknown subcommands."""
    assert main(["doctor"]) == 0
    diagnostics = collect_diagnostics()
    assert diagnostics["engine"]["pricing_implemented"] is True
    with pytest.raises(SystemExit) as exc_info:
        main(["unknown-subcommand"])
    assert exc_info.value.code == 2


@pytest.mark.unit
def test_cli_without_command_prints_help() -> None:
    result = _run_cli()
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout == _run_cli("--help").stdout


@pytest.mark.unit
@pytest.mark.parametrize("args", [("--ver",), ("doctor", "--js"), ("doctor", "extra")])
def test_cli_rejects_undeclared_arguments(args: tuple[str, ...]) -> None:
    result = _run_cli(*args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "unrecognized arguments" in result.stderr


@pytest.mark.unit
def test_cli_validate_sample_datasets_json_and_text() -> None:
    """`bond_engine.cli validate` validates sample bonds, market snapshot, and context."""
    result = _run_cli(
        "validate",
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
        "--json",
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["valid"] is True
    assert payload["pricing_implemented"] is False
    assert payload["bonds"]["count"] == 10
    assert payload["market"]["snapshot_id"] == "SYNTH-SNAP-2026-06-15"
    assert payload["context"]["snapshot_id"] == "SYNTH-SNAP-2026-06-15"


@pytest.mark.unit
def test_cli_validate_missing_args_and_bad_file() -> None:
    """`validate` fails cleanly on missing arguments or nonexistent input files."""
    empty = _run_cli("validate")
    assert empty.returncode == 2

    missing = _run_cli("validate", "--bonds", "data/sample/does_not_exist.json", "--json")
    assert missing.returncode == 1
    payload = json.loads(missing.stdout)
    assert payload["valid"] is False
    assert payload["error_type"] == "InputParsingError"


@pytest.mark.integration
def test_cli_sample_cashflows_preserve_decimal_values_and_rate_provenance() -> None:
    result = _run_cli(
        "cashflows",
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
        "--json",
    )
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["pricing_implemented"] is False
    assert len(payload["bonds"]) == 10
    assert all(
        sum(flow["flow_type"] == "PRINCIPAL" for flow in bond["cash_flows"]) == 1
        for bond in payload["bonds"]
    )
    flows = [flow for bond in payload["bonds"] for flow in bond["cash_flows"]]
    assert len(flows) == 81
    assert {flow["currency"] for flow in flows} == {"USD", "INR", "EUR"}
    assert all(
        isinstance(flow["amount"], str) and flow["payment_date"] > "2026-06-17" for flow in flows
    )
    assert sum(flow["rate_provenance"] == "OBSERVED" for flow in flows) == 2
    assert sum(flow["rate_provenance"] == "PROJECTED" for flow in flows) == 17


@pytest.mark.integration
def test_cli_prices_sample_and_exposes_reconciled_breakdown() -> None:
    result = _run_cli(
        "price",
        "--bonds",
        "data/sample/bonds.json",
        "--market",
        "data/sample/market_snapshot.json",
        "--context",
        "data/sample/valuation_context.json",
        "--json",
        "--details",
    )
    assert result.returncode == 0, result.stdout or result.stderr
    payload = json.loads(result.stdout)
    assert payload["pricing_implemented"] is True
    assert len(payload["bonds"]) == 10
    assert sum(len(bond["present_values"]) for bond in payload["bonds"]) == 81
    assert all(
        bond["method"] == "MARKET_CURVE" and bond["status"] == "ACTIVE" for bond in payload["bonds"]
    )


@pytest.mark.integration
def test_cli_explicit_yield_and_atomic_error(tmp_path) -> None:
    context = tmp_path / "context.json"
    context.write_text(
        json.dumps(
            {
                "valuation_date": "2026-06-15",
                "settlement_date": "2026-06-17",
                "snapshot_id": "SYNTH-SNAP-2026-06-15",
                "yield_day_count": "ACT/365F",
                "yield_compounding": "PERIODIC",
            }
        ),
        encoding="utf-8",
    )
    arguments = (
        "price",
        "--bonds",
        "data/sample/bonds.json",
        "--context",
        str(context),
        "--yield",
        "0.05",
        "--compounding-frequency",
        "2",
        "--json",
    )
    failed = _run_cli(*arguments)
    assert failed.returncode == 1
    assert "bonds" not in json.loads(failed.stdout)
    result = _run_cli(*arguments, "--market", "data/sample/market_snapshot.json")
    assert result.returncode == 0, result.stdout or result.stderr
    assert all(row["method"] == "EXPLICIT_YIELD" for row in json.loads(result.stdout)["bonds"])
