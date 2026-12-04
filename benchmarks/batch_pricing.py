"""Measure equivalent compact output workloads and qualify binary64 accuracy."""

import argparse
import ctypes
import json
import os
import sys
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from statistics import median
from time import perf_counter_ns

from portfolio_generator import generate, load_inputs, portfolio_shape

from bond_engine.batch import BatchMode, ExecutionPath, price_batch

METRICS = (
    "dirty_monetary_price",
    "clean_monetary_price",
    "accrued_interest",
    "dirty_per_100",
    "clean_per_100",
    "accrued_per_100",
)


def stats(values):
    return {"median": median(values), "min": min(values), "max": max(values)}


def compare(decimal_rows, optimized_rows):
    maxima = {metric: {"absolute": Decimal(0), "relative": Decimal(0)} for metric in METRICS}
    worst = None
    violations = 0
    compared = 0
    for reference, trial in zip(decimal_rows, optimized_rows, strict=True):
        left, right = reference.price, trial.price
        assert (reference.bond_id, left.status, left.currency, left.eligible_cash_flow_count) == (
            trial.bond_id,
            right.status,
            right.currency,
            right.eligible_cash_flow_count,
        )
        compared += 1
        for metric in METRICS:
            expected, actual = getattr(left, metric), getattr(right, metric)
            difference = abs(expected - actual)
            if difference > maxima[metric]["absolute"]:
                maxima[metric].update(absolute=difference, worst_bond=trial.bond_id)
            if expected:
                maxima[metric]["relative"] = max(
                    maxima[metric]["relative"], difference / abs(expected)
                )
            if difference > Decimal("1e-9") + Decimal("1e-12") * abs(expected) or (
                not expected and actual
            ):
                violations += 1
                worst = (trial.bond_id, metric, actual, expected)
    return {
        "comparisons": compared,
        "violations": violations,
        "metrics": maxima,
        "last_violation": worst,
    }


def benchmark(bonds, market, context, chunk_size):
    size = len(bonds)
    rounds, warmups = (9, 3) if size <= 100 else ((5, 2) if size <= 10000 else (3, 1))
    phases = []
    result = None
    optimized_times = []
    for run in range(rounds + warmups):
        start = perf_counter_ns()
        result = price_batch(bonds, market, context, chunk_size=chunk_size, profile=True)
        elapsed = (perf_counter_ns() - start) / 1e9
        if run >= warmups:
            optimized_times.append(elapsed)
            phases.append(asdict(result.timings))
    reference_times = []
    reference = None
    reference_runs = rounds if size <= 1000 else (3 if size <= 10000 else 1)
    reference_warmups = warmups if size <= 1000 else (1 if size <= 10000 else 0)
    for run in range(reference_runs + reference_warmups):
        start = perf_counter_ns()
        reference = price_batch(
            bonds, market, context, mode=BatchMode.REFERENCE, chunk_size=chunk_size
        )
        elapsed = (perf_counter_ns() - start) / 1e9
        if run >= reference_warmups:
            reference_times.append(elapsed)
    counts = Counter(row.path for row in result.rows)
    successful = size - counts[ExecutionPath.ERROR]
    flows = sum(row.price.eligible_cash_flow_count for row in result.rows if row.price)
    accuracy = compare(reference.rows, result.rows)
    if accuracy["violations"]:
        raise AssertionError(accuracy)
    return dict(
        bonds=size,
        flows=flows,
        chunk_size=chunk_size,
        shape=portfolio_shape(bonds),
        optimized_s=stats(optimized_times),
        reference_s=stats(reference_times),
        optimized_repetitions=rounds,
        reference_repetitions=reference_runs,
        optimized_warmups=warmups,
        reference_warmups=reference_warmups,
        speedup=median(reference_times) / median(optimized_times),
        bonds_per_s=successful / median(optimized_times),
        cash_flows_per_s=flows / median(optimized_times),
        phase_median_ms={
            phase: median(row[phase] for row in phases) / 1e6
            for phase in phases[0]
            if phase.endswith("_ns")
        },
        paths=counts,
        fallback_reasons=Counter(row.fallback_reason for row in result.rows if row.fallback_reason),
        schedule_cache=asdict(result.schedule_cache),
        discount_cache=asdict(result.discount_cache),
        fixing_projection_cache=asdict(result.fixing_projection_cache),
        accuracy=accuracy,
    )


def memory():
    """Windows process working set and lifetime peak, in bytes."""
    if os.name != "nt":
        raise RuntimeError("This memory measurement uses Windows process counters.")

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t)
            for name in (
                "peak",
                "working",
                "peak_paged",
                "paged",
                "peak_nonpaged",
                "nonpaged",
                "pagefile",
                "peak_pagefile",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = (
        ctypes.c_void_p,
        ctypes.POINTER(Counters),
        ctypes.c_ulong,
    )
    if not psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return {"current": counters.working, "peak": counters.peak}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("repeated", "heterogeneous"), default="repeated")
    parser.add_argument("--sizes", nargs="+", type=int, default=[10, 100, 1000, 10000, 100000])
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--memory-only", action="store_true")
    parser.add_argument(
        "--serialize", action="store_true", help="Also time compact JSON for the size."
    )
    args = parser.parse_args()
    start = perf_counter_ns()
    template, market, context = load_inputs()
    parsing_ms = (perf_counter_ns() - start) / 1e6
    for size in args.sizes:
        before = memory() if args.memory_only else None
        start = perf_counter_ns()
        bonds = generate(size, args.family, template)
        generation_ms = (perf_counter_ns() - start) / 1e6
        if args.memory_only:
            loaded = memory()
            start = perf_counter_ns()
            result = price_batch(bonds, market, context, chunk_size=args.chunk_size, profile=True)
            record = dict(
                bonds=size,
                family=args.family,
                chunk_size=args.chunk_size,
                pricing_ms=(perf_counter_ns() - start) / 1e6,
                before=before,
                input_retained=loaded,
                input_and_output_retained=memory(),
                input_container_and_models_shallow=sys.getsizeof(bonds)
                + sum(sys.getsizeof(bond) + sys.getsizeof(bond.__dict__) for bond in bonds),
                output_rows_and_prices_shallow=sys.getsizeof(result.rows)
                + sum(sys.getsizeof(row) + sys.getsizeof(row.price) for row in result.rows),
                cash_flows=sum(row.price.eligible_cash_flow_count for row in result.rows),
                peak_kernel_array_bytes_bound=result.timings.peak_kernel_array_bytes_bound,
                cache_shallow_bytes=sum(
                    cache.shallow_bytes
                    for cache in (
                        result.schedule_cache,
                        result.discount_cache,
                        result.fixing_projection_cache,
                    )
                ),
            )
        else:
            record = benchmark(bonds, market, context, args.chunk_size)
            if args.serialize:
                batch = price_batch(bonds, market, context, chunk_size=args.chunk_size)
                start = perf_counter_ns()
                payload = json.dumps(asdict(batch), default=str)
                record["json_ms"] = (perf_counter_ns() - start) / 1e6
                record["json_bytes"] = len(payload.encode())
        print(
            json.dumps(
                dict(
                    record,
                    family=args.family,
                    input_generation_ms=generation_ms,
                    sample_parsing_ms=parsing_ms,
                ),
                default=str,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
