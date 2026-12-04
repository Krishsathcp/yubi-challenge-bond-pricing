"""System health, capability discovery, benchmark evidence, and validation metadata routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from bond_engine import __version__
from bond_engine.api.config import (
    MAX_CONCURRENT_CPU_JOBS,
    MAX_PORTFOLIO_BONDS,
    MAX_REQUEST_BODY_BYTES,
)
from bond_engine.api.evidence import PHASE9_BENCHMARK_EVIDENCE, PHASE9_VALIDATION_EVIDENCE
from bond_engine.api.schemas import (
    BenchmarkEvidence,
    CapabilitiesResponse,
    HealthResponse,
    ValidationEvidence,
)
from bond_engine.batch import BatchMode, ErrorPolicy
from bond_engine.models.enums import (
    BondType,
    BusinessDayConvention,
    CompoundingConvention,
    CouponFrequency,
    DayCountConvention,
    StubConvention,
)

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return service health and phase status."""
    return HealthResponse(
        status="ok",
        package_name="yubi-challenge-bond-pricing",
        version=__version__,
        engine_phase="phase-10a-api",
        prototype_notice=(
            "Local competition prototype only. Not hardened for public internet deployment."
        ),
    )


@router.get("/capabilities", response_model=CapabilitiesResponse)
async def get_capabilities() -> CapabilitiesResponse:
    """Return supported instruments, conventions, batch modes, and prototype limits."""
    return CapabilitiesResponse(
        phase="phase-10a-api",
        pricing_implemented=True,
        batch_implemented=True,
        demand_implemented=True,
        supported_bond_types=[item.value for item in BondType],
        supported_day_counts=[item.value for item in DayCountConvention],
        supported_business_day_conventions=[item.value for item in BusinessDayConvention],
        supported_frequencies=[item.value for item in CouponFrequency],
        supported_stubs=[item.value for item in StubConvention],
        supported_compounding=[item.value for item in CompoundingConvention],
        batch_modes=[item.value for item in BatchMode],
        error_policies=[item.value for item in ErrorPolicy],
        prototype_limits={
            "max_request_body_bytes": MAX_REQUEST_BODY_BYTES,
            "max_portfolio_bonds": MAX_PORTFOLIO_BONDS,
            "max_concurrent_cpu_jobs": MAX_CONCURRENT_CPU_JOBS,
        },
        known_limitations=PHASE9_VALIDATION_EVIDENCE["known_limitations"],
    )


@router.get("/benchmarks", response_model=BenchmarkEvidence)
async def get_benchmarks() -> dict[str, Any]:
    """Return authoritative recorded Phase 9 benchmark evidence without re-running 100k jobs."""
    return PHASE9_BENCHMARK_EVIDENCE


@router.get("/validation", response_model=ValidationEvidence)
async def get_validation() -> dict[str, Any]:
    """Return recorded Phase 9 validation, QuantLib, and tolerance policy evidence."""
    return PHASE9_VALIDATION_EVIDENCE
