"""Check static import boundaries throughout the engine source tree."""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

import bond_engine

LEAF_PACKAGES = {"models", "calendars", "conventions"}
UPPER_PACKAGES = {"schedules", "pricing", "analytics", "demand", "batch"}
CORE_PACKAGES = LEAF_PACKAGES | UPPER_PACKAGES | {"market_data"}


@pytest.mark.unit
def test_engine_import_boundaries() -> None:
    source = Path(bond_engine.__file__).resolve().parent
    violations = []

    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source)
        package = ".".join(("bond_engine", *relative.parts[:-1]))
        component = relative.parts[0]
        forbidden = {"quantlib"}
        if component in CORE_PACKAGES:
            forbidden.update({"bond_engine.api", "bond_engine.cli", "fastapi", "frontend"})
            forbidden.update({"urllib", "requests", "httpx", "aiohttp", "socket", "http.client"})
        if component in LEAF_PACKAGES:
            forbidden.update(f"bond_engine.{name}" for name in UPPER_PACKAGES)

        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            if (
                component in CORE_PACKAGES
                and isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"today", "now", "utcnow"}
            ):
                violations.append(f"{relative}:{node.lineno}: implicit wall-clock call")
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    module = resolve_name("." * node.level + module, package)
                targets = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            else:
                continue

            for target in targets:
                name = target.lower()
                if any(name == prefix or name.startswith(f"{prefix}.") for prefix in forbidden):
                    violations.append(f"{relative}:{node.lineno}: prohibited import {target}")

    assert not violations, "\n".join(violations)
