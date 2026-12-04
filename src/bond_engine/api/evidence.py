"""Authoritative Phase 9 benchmark and validation evidence records.

Values are transcribed directly from docs/BENCHMARKS.md and docs/VALIDATION_REPORT.md.
No benchmark or pytest suite is executed automatically when serving these records.
"""

from __future__ import annotations

from typing import Any

PHASE9_BENCHMARK_EVIDENCE: dict[str, Any] = {
    "source_document": "docs/BENCHMARKS.md",
    "provenance": "phase-9-recorded-baseline",
    "environment": {
        "os": "Windows 11 build 26300 x86-64",
        "cpu": "AMD Ryzen 7 7840HS (16 visible logical processors)",
        "python": "CPython 3.12.16",
        "pydantic": "2.14.4",
        "numpy": "2.5.5 (OpenBLAS 0.3.34.237.2)",
        "chunk_size": 1000,
        "worker_count": 1,
    },
    "methodology": (
        "Both timing columns measure market pricing from validated input objects to equivalent "
        "compact results. Hybrid timings include instrumentation, per-request cache "
        "initialization, "
        "schedule and cash-flow preparation, fallbacks if any, and materialization. "
        "Input generation, parsing, serialization, accuracy comparison, yield, risk, and demand "
        "are outside the timed interval. NumPy arithmetic alone accounts for <2% of median time; "
        "only end-to-end hybrid vs Decimal speedup is claimed."
    ),
    "market_data": "synthetic",
    "kernel_median_ms_at_100k": {"repeated": 241.625, "heterogeneous": 353.649},
    "workloads": [
        {
            "family": "Repeated",
            "bonds": 10,
            "cash_flows": 81,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 0.007445,
            "hybrid_median_s": 0.007212,
            "speedup": 1.03,
            "bonds_per_sec": 1387,
            "flows_per_sec": 11232,
        },
        {
            "family": "Repeated",
            "bonds": 100,
            "cash_flows": 810,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 0.064880,
            "hybrid_median_s": 0.017755,
            "speedup": 3.65,
            "bonds_per_sec": 5632,
            "flows_per_sec": 45622,
        },
        {
            "family": "Repeated",
            "bonds": 1000,
            "cash_flows": 8100,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 0.649591,
            "hybrid_median_s": 0.130450,
            "speedup": 4.98,
            "bonds_per_sec": 7666,
            "flows_per_sec": 62093,
        },
        {
            "family": "Repeated",
            "bonds": 10000,
            "cash_flows": 81000,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 6.620142,
            "hybrid_median_s": 1.425360,
            "speedup": 4.64,
            "bonds_per_sec": 7016,
            "flows_per_sec": 56828,
        },
        {
            "family": "Repeated",
            "bonds": 100000,
            "cash_flows": 810000,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 66.496516,
            "hybrid_median_s": 16.393762,
            "speedup": 4.06,
            "bonds_per_sec": 6100,
            "flows_per_sec": 49409,
        },
        {
            "family": "Heterogeneous",
            "bonds": 10,
            "cash_flows": 49,
            "unique_schedule_signatures": 10,
            "decimal_median_s": 0.004782,
            "hybrid_median_s": 0.004483,
            "speedup": 1.07,
            "bonds_per_sec": 2231,
            "flows_per_sec": 10930,
        },
        {
            "family": "Heterogeneous",
            "bonds": 100,
            "cash_flows": 596,
            "unique_schedule_signatures": 100,
            "decimal_median_s": 0.053655,
            "hybrid_median_s": 0.046614,
            "speedup": 1.15,
            "bonds_per_sec": 2145,
            "flows_per_sec": 12786,
        },
        {
            "family": "Heterogeneous",
            "bonds": 1000,
            "cash_flows": 8799,
            "unique_schedule_signatures": 828,
            "decimal_median_s": 0.719849,
            "hybrid_median_s": 0.420550,
            "speedup": 1.71,
            "bonds_per_sec": 2378,
            "flows_per_sec": 20923,
        },
        {
            "family": "Heterogeneous",
            "bonds": 10000,
            "cash_flows": 131872,
            "unique_schedule_signatures": 8028,
            "decimal_median_s": 10.619053,
            "hybrid_median_s": 5.172208,
            "speedup": 2.05,
            "bonds_per_sec": 1933,
            "flows_per_sec": 25496,
        },
        {
            "family": "Heterogeneous",
            "bonds": 100000,
            "cash_flows": 1368959,
            "unique_schedule_signatures": 69999,
            "decimal_median_s": 106.018101,
            "hybrid_median_s": 54.433029,
            "speedup": 1.95,
            "bonds_per_sec": 1837,
            "flows_per_sec": 25149,
        },
    ],
    "memory_at_100k_mib": {
        "repeated_peak_working_set": 327.15,
        "heterogeneous_peak_working_set": 358.85,
        "repeated_per_chunk_array_bound": 0.20,
        "heterogeneous_per_chunk_array_bound": 0.44,
    },
    "numerical_verification": {
        "total_compared_positions": 222220,
        "optimized_path_coverage": 222220,
        "fallback_count": 0,
        "tolerance_violations": 0,
        "pricing_errors": 0,
    },
}

PHASE9_VALIDATION_EVIDENCE: dict[str, Any] = {
    "source_document": "docs/VALIDATION_REPORT.md",
    "provenance": "phase-9-recorded-validation",
    "historical_phase9_counts": {
        "total_tests_passed": 367,
        "elapsed_seconds": 42.73,
        "quantlib_reference_cases": 97,
        "frozen_reference_fixtures": 19,
        "frozen_market_numpy_fixtures": 10,
        "frozen_explicit_yield_decimal_fallback_fixtures": 9,
        "compared_benchmark_positions": 222220,
        "benchmark_tolerance_violations": 0,
    },
    "tolerance_policy": {
        "per_100_quote_bound": "1e-9 + 1e-12 * abs(reference_per_100)",
        "monetary_and_pv_bound": "1e-9 + 1e-12 * abs(reference_monetary)",
        "structural_zeros": "Exact zero",
    },
    "determinism_and_precision": {
        "reference_engine": "28-digit Decimal working context with inexact underflow trapped",
        "batch_optimization": "Chunked NumPy binary64 PV kernel with request-scoped caches",
        "fallback_behavior": (
            "Explicit-yield requests use DECIMAL_FALLBACK (EXPLICIT_YIELD_REFERENCE_ONLY); "
            "out-of-range binary64 exponents fall back to DECIMAL_FALLBACK (BINARY64_RANGE)."
        ),
        "deterministic_replay": (
            "Qualified across altered Decimal contexts and separate CLI processes "
            "with PYTHONHASHSEED 7 and 319."
        ),
    },
    "supported_scope": [
        "Fixed-rate, zero-coupon, and simple reset-in-advance floating-rate bonds",
        "Six day-count conventions (ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, "
        "30U/360, 30E/360)",
        "Five business-day conventions and four edge stub types plus EOM",
        "Clean/dirty pricing, accrued interest, implied yield, duration, convexity, "
        "DV01, curve PV01",
        "Constant elasticity, midpoint arc elasticity, log-log OLS demand "
        "regression, and bond demand scenarios",
    ],
    "known_limitations": [
        "Synthetic calendars cover fixture dates only; production holiday calendars "
        "must be supplied",
        "FRN risk freezes snapshot/projected coupons (projection-sensitive FRN risk "
        "not implemented)",
        "Implied yield solver uses generic time-based compounding (not street-yield convention)",
        "Ex-coupon, overnight compounding, reset-in-arrears, and curve "
        "bootstrapping are unsupported",
        "Local competition prototype only; no auth, persistence, or internet-facing hardening",
    ],
}
