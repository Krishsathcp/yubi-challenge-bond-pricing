"""FastAPI application factory and local prototype middleware."""

from __future__ import annotations

from os import environ
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from bond_engine import __version__
from bond_engine.api.config import (
    API_DESCRIPTION,
    API_PREFIX,
    API_TITLE,
    CORS_ORIGINS,
    MAX_CONCURRENT_CPU_JOBS,
)
from bond_engine.api.errors import ApiErrorResponse, register_exception_handlers
from bond_engine.api.routes import analytics, demand, pricing, samples, system

_DASHBOARD_ROUTES = (
    "/",
    "/demo-summary",
    "/pricing",
    "/cashflows",
    "/batch",
    "/risk",
    "/demand",
    "/market",
    "/performance",
    "/validation",
)


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    app = FastAPI(
        title=API_TITLE,
        description=API_DESCRIPTION,
        version=__version__,
        responses={
            code: {"model": ApiErrorResponse} for code in (400, 404, 413, 415, 422, 429, 500)
        },
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.state.cpu_slots = BoundedSemaphore(MAX_CONCURRENT_CPU_JOBS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(CORS_ORIGINS),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1"],
        www_redirect=False,
    )

    register_exception_handlers(app)

    app.include_router(system.router, prefix=API_PREFIX)
    app.include_router(samples.router, prefix=API_PREFIX)
    app.include_router(pricing.router, prefix=API_PREFIX)
    app.include_router(analytics.router, prefix=API_PREFIX)
    app.include_router(demand.router, prefix=API_PREFIX)

    if report_directory := environ.get("BOND_ENGINE_EXECUTION_REPORT_DIR"):
        execution_report = Path(report_directory).resolve() / "report.json"

        @app.get("/api/v1/demo/execution", include_in_schema=False)
        def evaluator_report() -> FileResponse:
            if not execution_report.is_file():
                raise HTTPException(404, "Execution report is not available.")
            return FileResponse(
                execution_report,
                media_type="application/json",
                headers={"Cache-Control": "no-store"},
            )

    if directory := environ.get("BOND_ENGINE_FRONTEND_DIR"):
        frontend = Path(directory).resolve(strict=True)
        index = frontend / "index.html"
        if not index.is_file():
            raise FileNotFoundError(f"Dashboard entry point is missing: {index}")
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        def dashboard() -> FileResponse:
            return FileResponse(index, headers={"Cache-Control": "no-cache"})

        for route in _DASHBOARD_ROUTES:
            app.add_api_route(route, dashboard, methods=["GET", "HEAD"], include_in_schema=False)

    return app


app = create_app()
