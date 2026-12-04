"""Command-line interface for the bond pricing engine."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, fields
from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, DecimalException, localcontext
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from bond_engine import __version__
from bond_engine.analytics import DEFAULT_SHOCKS, SolverStatus, YieldRequest, analyze_bond
from bond_engine.batch import BatchMode, ErrorPolicy, ExecutionPath, price_batch
from bond_engine.demand import (
    arc_elasticity,
    bond_demand_scenarios,
    evaluate_demand,
    fit_log_log,
    load_demand_models,
    load_demand_series,
    price_scenarios,
)
from bond_engine.market_data.access import MarketDataStore
from bond_engine.market_data.ingestion import (
    load_bonds_csv,
    load_bonds_json,
    load_market_snapshot_json,
    load_valuation_context_json,
)
from bond_engine.models.bonds import BondSpec, FloatingRateBond
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.enums import CompoundingConvention, DayCountConvention
from bond_engine.models.exceptions import (
    BondEngineError,
    InvalidMarketDataError,
    NumericalDomainError,
)
from bond_engine.models.types import ImmutableModel
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import price_bond, price_from_yield
from bond_engine.schedules import generate_cash_flows

PACKAGE_NAME = "yubi-challenge-bond-pricing"
ENGINE_PHASE = "phase-9-hybrid-batch-pricing"
ENGINE_STATUS = (
    "Phase 9 audited Decimal pricing and hybrid NumPy market batch pricing are available. "
    "Optimized yield solving and risk analytics are not implemented yet."
)
MONITORED_PACKAGES = (
    "pydantic",
    "numpy",
    "fastapi",
    "QuantLib",
    "pytest",
    "hypothesis",
    "ruff",
)


def _installed_version(dist_name: str) -> str:
    """Return the installed version of a distribution or 'not installed'."""
    try:
        return version(dist_name)
    except PackageNotFoundError:
        return "not installed"


def collect_diagnostics() -> dict[str, object]:
    """Collect runtime, environment, and package diagnostics for this installation."""
    in_venv = sys.prefix != sys.base_prefix
    return {
        "package": {
            "name": PACKAGE_NAME,
            "version": __version__,
            "module_path": str(Path(__file__).resolve().parent),
        },
        "engine": {
            "phase": ENGINE_PHASE,
            "pricing_implemented": True,
            "batch_implemented": True,
            "demand_implemented": True,
            "status": ENGINE_STATUS,
        },
        "runtime": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "python_executable": sys.executable,
            "virtual_env": sys.prefix if in_venv else None,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "dependencies": {pkg: _installed_version(pkg) for pkg in MONITORED_PACKAGES},
    }


def format_diagnostics_text(info: dict[str, object]) -> str:
    """Format diagnostic payload into human-readable lines."""
    package = info["package"]
    engine = info["engine"]
    runtime = info["runtime"]
    dependencies = info["dependencies"]
    assert isinstance(package, dict)
    assert isinstance(engine, dict)
    assert isinstance(runtime, dict)
    assert isinstance(dependencies, dict)

    lines = [
        f"Package: {package['name']} ({package['version']})",
        f"Module path: {package['module_path']}",
        f"Engine phase: {engine['phase']}",
        f"Pricing implemented: {engine['pricing_implemented']}",
        f"Status: {engine['status']}",
        "",
        "Runtime:",
        f"  Python: {runtime['python_version']} ({runtime['python_implementation']})",
        f"  Executable: {runtime['python_executable']}",
        f"  Virtualenv: {runtime['virtual_env'] or 'none'}",
        f"  Platform: {runtime['platform']} ({runtime['machine']})",
        "",
        "Dependencies:",
    ]
    for dep_name, dep_ver in dependencies.items():
        lines.append(f"  {dep_name}: {dep_ver}")
    return "\n".join(lines)


def _load_bonds_auto(path_str: str) -> tuple[BondSpec, ...]:
    path = Path(path_str)
    if path.suffix.lower() == ".csv":
        return load_bonds_csv(path)
    return load_bonds_json(path)


def _run_validate(args: argparse.Namespace) -> int:
    if args.bonds is None and args.market is None and args.context is None:
        print(
            "Validation error: provide at least one of --bonds, --market, or --context.",
            file=sys.stderr,
        )
        return 2

    summary: dict[str, Any] = {"valid": True, "pricing_implemented": False}
    try:
        bonds: tuple[BondSpec, ...] | None = None
        store: MarketDataStore | None = None
        context = None

        if args.bonds is not None:
            bonds = _load_bonds_auto(args.bonds)
            type_counts = Counter(b.bond_type.value for b in bonds)
            currencies = sorted({b.currency for b in bonds})
            summary["bonds"] = {
                "file": args.bonds,
                "count": len(bonds),
                "by_type": dict(sorted(type_counts.items())),
                "currencies": currencies,
            }

        if args.market is not None:
            snapshot = load_market_snapshot_json(args.market)
            store = MarketDataStore(snapshot)
            summary["market"] = {
                "file": args.market,
                "snapshot_id": snapshot.snapshot_id,
                "as_of_date": snapshot.as_of_date.isoformat(),
                "discount_curves": len(snapshot.discount_curves),
                "projection_curves": len(snapshot.projection_curves),
                "fixings": len(snapshot.fixings),
            }

        if args.context is not None:
            context = load_valuation_context_json(args.context)
            summary["context"] = {
                "file": args.context,
                "valuation_date": context.valuation_date.isoformat(),
                "settlement_date": context.settlement_date.isoformat(),
                "snapshot_id": context.snapshot_id,
            }

        if context is not None and store is not None:
            store.validate_context(context)

        if bonds is not None and store is not None:
            for bond in bonds:
                store.get_discount_curve(bond.currency)
                if isinstance(bond, FloatingRateBond):
                    store.get_projection_curve(
                        bond.reference_index,
                        expected_currency=bond.currency,
                    )
            summary["cross_check"] = "all bond currencies and FRN indices resolved in snapshot"

    except BondEngineError as exc:
        error_payload = {
            "valid": False,
            "error_type": type(exc).__name__,
            "message": exc.message,
            "context": dict(exc.context),
        }
        if args.as_json:
            print(json.dumps(error_payload, indent=2, sort_keys=True))
        else:
            print(f"Validation failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print("Validation passed (input contract).")
        if "bonds" in summary:
            binfo = summary["bonds"]
            print(f"  Bonds: {binfo['count']} loaded from {binfo['file']} ({binfo['by_type']})")
        if "market" in summary:
            minfo = summary["market"]
            print(
                f"  Market: {minfo['snapshot_id']} as_of={minfo['as_of_date']} "
                f"(discount={minfo['discount_curves']}, projection={minfo['projection_curves']}, "
                f"fixings={minfo['fixings']})"
            )
        if "context" in summary:
            cinfo = summary["context"]
            print(
                f"  Context: valuation={cinfo['valuation_date']}, "
                f"settlement={cinfo['settlement_date']}, snapshot={cinfo['snapshot_id']}"
            )
        if "cross_check" in summary:
            print(f"  Cross-check: {summary['cross_check']}")
    return 0


def _run_cashflows(args: argparse.Namespace) -> int:
    try:
        bonds = _load_bonds_auto(args.bonds)
        market = MarketDataStore(load_market_snapshot_json(args.market)) if args.market else None
        context = load_valuation_context_json(args.context) if args.context else None
        results = [
            (bond.bond_id, generate_cash_flows(bond, market=market, context=context))
            for bond in bonds
        ]
    except BondEngineError as exc:
        if args.as_json:
            print(json.dumps({"error_type": type(exc).__name__, "message": str(exc)}))
        else:
            print(f"Cash-flow generation failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        payload = {
            "pricing_implemented": False,
            "settlement_date": context.settlement_date if context else None,
            "bonds": [
                {"bond_id": bond_id, "cash_flows": [asdict(flow) for flow in flows]}
                for bond_id, flows in results
            ],
        }
        print(json.dumps(payload, default=str, indent=2))
    else:
        print("Undiscounted contractual cash flows")
        if context is not None:
            print(f"Payments strictly after settlement {context.settlement_date}")
        for bond_id, flows in results:
            print(f"{bond_id} ({len(flows)} obligations)")
            for flow in flows:
                detail = ""
                if flow.period is not None:
                    period = flow.period
                    detail = (
                        f" accrual={period.accrual_start}/{period.accrual_end}"
                        f" yf={period.year_fraction}"
                    )
                if flow.rate_provenance is not None:
                    detail += f" rate={flow.coupon_rate} source={flow.rate_provenance}"
                print(
                    f"  {flow.payment_date} {flow.flow_type} {flow.currency} {flow.amount}{detail}"
                )
    return 0


def _run_price(args: argparse.Namespace) -> int:
    try:
        bonds = _load_bonds_auto(args.bonds)
        market = MarketDataStore(load_market_snapshot_json(args.market)) if args.market else None
        context = load_valuation_context_json(args.context)
        if args.annual_yield is None:
            if market is None:
                raise InvalidMarketDataError("Supply --market for market-curve pricing.")
            if args.compounding_frequency is not None:
                raise NumericalDomainError("--compounding-frequency requires --yield.")
            results = [price_bond(bond, market, context) for bond in bonds]
        else:
            try:
                annual_yield = Decimal(args.annual_yield, context=working_context())
            except DecimalException as exc:
                raise NumericalDomainError("Invalid annualized Decimal yield.") from exc
            results = [
                price_from_yield(
                    bond,
                    annual_yield,
                    context,
                    market=market,
                    compounding_frequency=args.compounding_frequency,
                )
                for bond in bonds
            ]
        if args.as_json:
            payload = [
                {
                    field.name: getattr(result, field.name)
                    for field in fields(result)
                    if field.name not in {"present_values", "accruals"}
                }
                for result in results
            ]
            if args.details:
                for row, result in zip(payload, results, strict=True):
                    row["present_values"] = [asdict(item) for item in result.present_values]
                    row["accruals"] = [asdict(item) for item in result.accruals]
            print(
                json.dumps({"pricing_implemented": True, "bonds": payload}, default=str, indent=2)
            )
        else:
            per_100 = context.price_quote_basis == "PER_100"
            policy = context.rounding_policy
            places = policy.price_decimal_places if per_100 else policy.amount_decimal_places
            lines = [f"Settlement {context.settlement_date} | {context.price_quote_basis}"]
            with localcontext(working_context()) as display:
                display.rounding = (
                    ROUND_HALF_UP if policy.rounding_mode.value == "HALF_UP" else ROUND_HALF_EVEN
                )
                quantum = Decimal(1).scaleb(-places)
                for result in results:
                    dirty = result.dirty_per_100 if per_100 else result.dirty_monetary_price
                    accrued = result.accrued_per_100 if per_100 else result.accrued_interest
                    display.prec = max(
                        28, dirty.adjusted() + places + 4, accrued.adjusted() + places + 4
                    )
                    dirty, accrued = dirty.quantize(quantum), accrued.quantize(quantum)
                    lines.append(
                        f"{result.bond_id} {result.currency} {result.status} "
                        f"dirty={dirty:f} clean={dirty - accrued:f} accrued={accrued:f} "
                        f"flows={result.eligible_cash_flow_count}"
                    )
            print("\n".join(lines))
    except (BondEngineError, DecimalException) as exc:
        if args.as_json:
            print(json.dumps({"error_type": type(exc).__name__, "message": str(exc)}))
        else:
            print(f"Pricing failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


def _run_analytics(args: argparse.Namespace) -> int:
    try:
        bonds = _load_bonds_auto(args.bonds)
        market = MarketDataStore(load_market_snapshot_json(args.market))
        context = load_valuation_context_json(args.context)
        overrides = {}
        if args.yield_day_count is not None:
            overrides["yield_day_count"] = args.yield_day_count
        if args.yield_compounding is not None:
            overrides["yield_compounding"] = args.yield_compounding
        context = ValuationContext.model_validate(context.model_dump() | overrides)
        arithmetic = working_context()
        request = None
        if args.target_price is not None:
            request = YieldRequest(
                Decimal(args.target_price, context=arithmetic),
                args.quote_basis,
                args.price_type,
            )
        shocks = (
            DEFAULT_SHOCKS
            if args.shock_bps is None
            else tuple(Decimal(value, context=arithmetic) for value in args.shock_bps)
        )
        results = [
            analyze_bond(
                bond,
                market,
                context,
                request=request,
                compounding_frequency=args.compounding_frequency,
                shocks=shocks,
            )
            for bond in bonds
        ]
    except (BondEngineError, DecimalException) as exc:
        if args.as_json:
            print(json.dumps({"error_type": type(exc).__name__, "message": str(exc)}))
        else:
            print(f"Analytics failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    if args.as_json:
        rows = [asdict(result) for result in results]
        for row, result in zip(rows, results, strict=True):
            row["base_price"].pop("present_values")
            row["base_price"].pop("accruals")
            row["yield_assumption"] = result.yield_assumption
        print(json.dumps({"bonds": rows}, default=str, indent=2))
    else:
        for result in results:
            bond = result.base_price
            solved = result.implied_yield
            print(
                f"{bond.bond_id} {bond.currency} {solved.status} "
                f"{result.yield_assumption}={solved.annual_yield} "
                f"discount_PV01={result.curve_risk.pv01}"
            )
            for row in (*result.yield_scenarios, *result.curve_risk.scenarios):
                print(
                    f"  {row.shock_type} {row.shock_bps} bp "
                    f"dirty={row.dirty_price} {row.error or ''}"
                )
    return int(
        any(
            result.implied_yield.status is not SolverStatus.CONVERGED
            or any(row.error for row in (*result.yield_scenarios, *result.curve_risk.scenarios))
            for result in results
        )
    )


def _select_source(entries, source_id):
    if source_id is None and len(entries) == 1:
        return entries[0]
    for entry in entries:
        if entry.scope.source_id == source_id:
            return entry
    raise InvalidMarketDataError("Select an existing source ID with --source-id or --fit-series.")


def _print_demand_json(payload: dict) -> None:
    print(
        json.dumps(
            payload,
            default=lambda value: (
                value.model_dump() if isinstance(value, ImmutableModel) else str(value)
            ),
            indent=2,
            allow_nan=False,
        )
    )


def _run_demand(args: argparse.Namespace) -> int:
    try:
        arithmetic = working_context()
        mode = args.demand_mode
        if mode in {"arc", "fit"}:
            series = _select_source(load_demand_series(Path(args.observations)), args.source_id)
            if mode == "arc":
                payload = asdict(arc_elasticity(series, args.first, args.second, as_of=args.as_of))
            else:
                fitted = fit_log_log(series, as_of=args.as_of)
                payload = {"fit": asdict(fitted)}
                if args.price is not None:
                    payload["prediction"] = asdict(
                        evaluate_demand(fitted, Decimal(args.price, context=arithmetic))
                    )
        elif mode in {"evaluate", "scenarios"}:
            model = _select_source(load_demand_models(Path(args.models)), args.source_id)
            price_value = Decimal(args.price, context=arithmetic)
            face = Decimal(args.face_value, context=arithmetic) if args.face_value else None
            if mode == "evaluate":
                payload = asdict(evaluate_demand(model, price_value, face_value=face))
            else:
                kwargs = (
                    {}
                    if args.shock is None
                    else {
                        "shocks": tuple(Decimal(value, context=arithmetic) for value in args.shock)
                    }
                )
                rows = price_scenarios(model, price_value, face_value=face, **kwargs)
                payload = {"scenarios": [asdict(row) for row in rows]}
                _print_demand_json(payload)
                return int(any(row.error for row in rows))
        else:
            return _run_demand_portfolio(args)
        _print_demand_json(payload)
    except (BondEngineError, DecimalException) as exc:
        print(json.dumps({"error_type": type(exc).__name__, "message": str(exc)}))
        return 1
    return 0


def _run_demand_portfolio(args: argparse.Namespace) -> int:
    context = load_valuation_context_json(args.context)
    if args.yield_day_count is not None:
        context = context.model_copy(
            update={"yield_day_count": DayCountConvention(args.yield_day_count)}
        )
    if args.yield_compounding is not None:
        context = context.model_copy(
            update={"yield_compounding": CompoundingConvention(args.yield_compounding)}
        )
    market = MarketDataStore(load_market_snapshot_json(args.market))
    bonds = _load_bonds_auto(args.bonds)
    models = list(load_demand_models(Path(args.models))) if args.models else []
    if args.observations:
        series = load_demand_series(Path(args.observations))
        selected = (
            [_select_source(series, value) for value in args.fit_series]
            if args.fit_series
            else series
        )
        models.extend(fit_log_log(entry, as_of=context.valuation_date) for entry in selected)
    elif args.fit_series:
        raise InvalidMarketDataError("--fit-series requires --observations.")
    by_bond = {model.scope.bond_id: model for model in models}
    if len(by_bond) != len(models) or set(by_bond) - {bond.bond_id for bond in bonds}:
        raise InvalidMarketDataError(
            "Supply at most one demand model per portfolio bond and no extraneous models."
        )
    arithmetic = working_context()
    kwargs = (
        {}
        if args.rate_shock is None
        else {"rate_shocks": tuple(Decimal(value, context=arithmetic) for value in args.rate_shock)}
    )
    results = [
        bond_demand_scenarios(
            price_bond(bond, market, context),
            by_bond.get(bond.bond_id),
            context=context,
            compounding_frequency=args.compounding_frequency,
            convert_price=args.convert_price,
            **kwargs,
        )
        for bond in bonds
    ]
    rows = [asdict(result) for result in results]
    for row in rows:
        row["pricing"].pop("present_values")
        row["pricing"].pop("accruals")
    _print_demand_json({"bonds": rows})
    return int(
        any(
            result.status == "UNAVAILABLE"
            or bool(result.diagnostics)
            or any(row.error for row in (*result.price_scenarios, *result.rate_scenarios))
            for result in results
        )
    )


def _add_demand_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "demand",
        allow_abbrev=False,
        help="Evaluate and fit economic demand (JSON output).",
        epilog="Examples: demand arc --observations observations.json --first A --second B; "
        "demand evaluate --models models.json --price 125.",
    )
    modes = parser.add_subparsers(dest="demand_mode", required=True)
    for name in ("arc", "fit"):
        command = modes.add_parser(name, allow_abbrev=False)
        command.add_argument("--observations", required=True)
        command.add_argument("--source-id")
        command.add_argument("--as-of", type=date.fromisoformat)
        if name == "arc":
            command.add_argument("--first", required=True)
            command.add_argument("--second", required=True)
        else:
            command.add_argument("--price", help="Optional fitted prediction price.")
    for name in ("evaluate", "scenarios"):
        command = modes.add_parser(name, allow_abbrev=False)
        command.add_argument("--models", required=True)
        command.add_argument("--source-id")
        command.add_argument("--price", required=True)
        command.add_argument("--face-value")
        if name == "scenarios":
            command.add_argument("--shock", action="append", help="Percentage shock, repeatable.")
    portfolio = modes.add_parser("portfolio", allow_abbrev=False)
    for flag in ("--bonds", "--market", "--context"):
        portfolio.add_argument(flag, required=True)
    portfolio.add_argument("--models")
    portfolio.add_argument("--observations")
    portfolio.add_argument("--fit-series", action="append")
    portfolio.add_argument("--convert-price", action="store_true")
    portfolio.add_argument("--yield-day-count", choices=list(DayCountConvention))
    portfolio.add_argument("--yield-compounding", choices=list(CompoundingConvention))
    portfolio.add_argument("--compounding-frequency", type=int)
    portfolio.add_argument(
        "--rate-shock", action="append", help="Yield and curve shock in basis points."
    )


def _run_batch(args: argparse.Namespace) -> int:
    try:
        market = MarketDataStore(load_market_snapshot_json(args.market)) if args.market else None
        annual_yield = None
        if args.annual_yield is not None:
            try:
                annual_yield = Decimal(args.annual_yield, context=working_context())
            except DecimalException as exc:
                raise NumericalDomainError("Invalid annualized Decimal yield.") from exc
        report = price_batch(
            _load_bonds_auto(args.bonds),
            market,
            load_valuation_context_json(args.context),
            mode=BatchMode(args.mode),
            chunk_size=args.chunk_size,
            include_details=args.details,
            error_policy=ErrorPolicy(args.error_policy),
            annual_yield=annual_yield,
            compounding_frequency=args.compounding_frequency,
        )
    except (BondEngineError, DecimalException) as exc:
        if args.as_json:
            print(json.dumps({"error_type": type(exc).__name__, "message": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 1
    counts = Counter(row.path for row in report.rows)
    reasons = Counter(row.fallback_reason for row in report.rows if row.fallback_reason)
    if args.as_json:
        print(
            json.dumps(
                {"batch": asdict(report), "counts": counts, "fallback_reasons": reasons},
                default=str,
                indent=2,
            )
        )
    else:
        print(
            f"{len(report.rows)} positions in {report.requested_mode} mode. Paths: {dict(counts)}"
        )
        for row in report.rows:
            if row.error:
                print(f"{row.index} {row.bond_id} {row.error_type}: {row.error}", file=sys.stderr)
    return int(bool(counts[ExecutionPath.ERROR]))


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="bond-engine",
        allow_abbrev=False,
        description=(
            "Deterministic, high-precision bond pricing engine CLI. "
            "Phase 9 hybrid batch pricing. Optimized yield solving is not implemented yet."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")
    doctor_parser = subparsers.add_parser(
        "doctor",
        allow_abbrev=False,
        help="Inspect runtime environment, package installation, and engine status.",
    )
    doctor_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit diagnostics as formatted JSON.",
    )

    validate_parser = subparsers.add_parser(
        "validate",
        allow_abbrev=False,
        help="Validate bond term sheets, market snapshots, and valuation context files.",
    )
    validate_parser.add_argument("--bonds", help="Path to bonds JSON or CSV file.")
    validate_parser.add_argument("--market", help="Path to market snapshot JSON file.")
    validate_parser.add_argument("--context", help="Path to valuation context JSON file.")
    validate_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit validation summary or error details as JSON.",
    )
    cashflow_parser = subparsers.add_parser(
        "cashflows", allow_abbrev=False, help="Generate undiscounted contractual cash flows."
    )
    cashflow_parser.add_argument("--bonds", required=True, help="Path to bonds JSON or CSV.")
    cashflow_parser.add_argument("--market", help="Market snapshot JSON for floating coupons.")
    cashflow_parser.add_argument("--context", help="Valuation context for settlement eligibility.")
    cashflow_parser.add_argument("--json", action="store_true", dest="as_json")
    pricing_parser = subparsers.add_parser(
        "price", allow_abbrev=False, help="Calculate clean and dirty prices at settlement."
    )
    pricing_parser.add_argument("--bonds", required=True, help="Path to bonds JSON or CSV.")
    pricing_parser.add_argument("--context", required=True, help="Valuation context JSON.")
    pricing_parser.add_argument("--market", help="Market snapshot JSON.")
    pricing_parser.add_argument("--yield", dest="annual_yield", help="Annualized decimal yield.")
    pricing_parser.add_argument("--compounding-frequency", type=int, help="Periods per year.")
    pricing_parser.add_argument("--json", action="store_true", dest="as_json")
    pricing_parser.add_argument(
        "--details", action="store_true", help="Include PV and accrual rows in JSON."
    )
    analytics_parser = subparsers.add_parser(
        "analytics",
        allow_abbrev=False,
        help="Solve implied yield and calculate risk and scenarios.",
    )
    for flag in ("--bonds", "--market", "--context"):
        analytics_parser.add_argument(flag, required=True)
    analytics_parser.add_argument(
        "--target-price", help="Override each instrument's market target."
    )
    analytics_parser.add_argument(
        "--quote-basis", choices=("PER_100", "TOTAL_MONETARY"), default="PER_100"
    )
    analytics_parser.add_argument("--price-type", choices=("CLEAN", "DIRTY"), default="DIRTY")
    analytics_parser.add_argument("--yield-day-count", choices=list(DayCountConvention))
    analytics_parser.add_argument("--yield-compounding", choices=list(CompoundingConvention))
    analytics_parser.add_argument("--compounding-frequency", type=int)
    analytics_parser.add_argument(
        "--shock-bps", action="append", help="Repeat for ordered scenarios."
    )
    analytics_parser.add_argument("--json", action="store_true", dest="as_json")
    _add_demand_parser(subparsers)
    batch_parser = subparsers.add_parser(
        "batch", allow_abbrev=False, help="Price an ordered batch."
    )
    batch_parser.add_argument("--bonds", required=True)
    batch_parser.add_argument("--context", required=True)
    batch_parser.add_argument("--market")
    batch_parser.add_argument("--mode", choices=list(BatchMode), default=BatchMode.AUTO)
    batch_parser.add_argument("--chunk-size", type=int, default=1000)
    batch_parser.add_argument(
        "--error-policy", choices=list(ErrorPolicy), default=ErrorPolicy.FAIL_FAST
    )
    batch_parser.add_argument("--details", action="store_true")
    batch_parser.add_argument("--yield", dest="annual_yield")
    batch_parser.add_argument("--compounding-frequency", type=int)
    batch_parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX-compatible exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "doctor":
        diagnostics = collect_diagnostics()
        if args.as_json:
            print(json.dumps(diagnostics, indent=2, sort_keys=True))
        else:
            print(format_diagnostics_text(diagnostics))
        return 0

    if args.command == "validate":
        return _run_validate(args)
    if args.command == "cashflows":
        return _run_cashflows(args)
    if args.command == "price":
        return _run_price(args)
    if args.command == "analytics":
        return _run_analytics(args)
    if args.command == "demand":
        return _run_demand(args)
    if args.command == "batch":
        return _run_batch(args)

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
