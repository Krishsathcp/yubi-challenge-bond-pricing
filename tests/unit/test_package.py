"""Tests for installed package metadata and module importability."""

from __future__ import annotations

import importlib
from importlib.metadata import version

import pytest

import bond_engine

CORE_SUBPACKAGES = (
    "bond_engine.models",
    "bond_engine.market_data",
    "bond_engine.conventions",
    "bond_engine.calendars",
    "bond_engine.schedules",
    "bond_engine.pricing",
    "bond_engine.analytics",
    "bond_engine.demand",
    "bond_engine.batch",
)


@pytest.mark.unit
def test_package_version_matches_distribution_metadata() -> None:
    """Installed distribution version matches bond_engine.__version__."""
    dist_version = version("yubi-challenge-bond-pricing")
    assert bond_engine.__version__ == dist_version
    assert isinstance(bond_engine.__version__, str)
    assert len(bond_engine.__version__.split(".")) == 3


@pytest.mark.unit
@pytest.mark.parametrize("module_name", [*CORE_SUBPACKAGES, "bond_engine.api", "bond_engine.cli"])
def test_subpackages_import_cleanly(module_name: str) -> None:
    """Every declared package module can be imported without side-effect errors."""
    module = importlib.import_module(module_name)
    assert module.__name__ == module_name
