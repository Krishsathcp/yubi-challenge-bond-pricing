"""Configuration constants and local-prototype safety limits for the FastAPI service."""

from __future__ import annotations

API_TITLE = "BondEngine - Fixed Income Analytics API"
API_DESCRIPTION = (
    "Local competition prototype REST API exposing the deterministic Decimal & NumPy "
    "bond pricing, risk analytics, batch valuation, and economic demand engine. "
    "Intended for local demonstration only; not a production internet-facing service."
)
API_PREFIX = "/api/v1"

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_PORTFOLIO_BONDS = 5000
MAX_CONCURRENT_CPU_JOBS = 4

CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
)
