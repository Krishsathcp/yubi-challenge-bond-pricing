"""Structured API error models and FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.exceptions import HTTPException

from bond_engine.models.exceptions import (
    BondEngineError,
    CurrencyMismatchError,
    InputParsingError,
    InvalidBondTermsError,
    InvalidDateRangeError,
    InvalidMarketDataError,
    MissingHistoricalFixingError,
    MissingMarketCurveError,
    NumericalDomainError,
    UnsupportedConventionError,
    UnsupportedInterpolationError,
)


class ApiErrorResponse(BaseModel):
    """Consistent structured API error payload."""

    error_code: str
    message: str
    field: str | None = None
    bond_id: str | None = None
    position: int | None = None
    context: dict[str, Any] = Field(default_factory=dict)


_EXCEPTION_MAP: tuple[tuple[type[BondEngineError], str, int], ...] = (
    (InvalidBondTermsError, "INVALID_BOND_TERMS", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (UnsupportedConventionError, "UNSUPPORTED_CONVENTION", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (InvalidDateRangeError, "INVALID_DATE_RANGE", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (MissingMarketCurveError, "MISSING_MARKET_CURVE", status.HTTP_404_NOT_FOUND),
    (MissingHistoricalFixingError, "MISSING_HISTORICAL_FIXING", status.HTTP_404_NOT_FOUND),
    (
        UnsupportedInterpolationError,
        "UNSUPPORTED_INTERPOLATION",
        status.HTTP_422_UNPROCESSABLE_CONTENT,
    ),
    (CurrencyMismatchError, "CURRENCY_MISMATCH", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (NumericalDomainError, "NUMERICAL_DOMAIN_ERROR", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (InvalidMarketDataError, "INVALID_MARKET_DATA", status.HTTP_422_UNPROCESSABLE_CONTENT),
    (InputParsingError, "INPUT_PARSING_ERROR", status.HTTP_400_BAD_REQUEST),
    (BondEngineError, "BOND_ENGINE_ERROR", status.HTTP_400_BAD_REQUEST),
)


class ApiLimitExceededError(Exception):
    """Raised when request size or portfolio size exceeds prototype safeguards."""

    def __init__(self, error_code: str, message: str, status_code: int = 413) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


def _extract_error_meta(ctx: dict[str, Any]) -> tuple[str | None, str | None, int | None]:
    field = str(ctx["field"]) if "field" in ctx and ctx["field"] is not None else None
    bond_id = str(ctx["bond_id"]) if "bond_id" in ctx and ctx["bond_id"] is not None else None
    raw_pos = ctx.get("record", ctx.get("position"))
    position = int(raw_pos) if isinstance(raw_pos, int) else None
    return field, bond_id, position


def _validation_error_response(exc: RequestValidationError | ValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = tuple(first.get("loc", ()))
    filtered_loc = [str(part) for part in loc if part != "body"]
    field = ".".join(filtered_loc) if filtered_loc else None
    position = next((part for part in loc if isinstance(part, int)), None)
    msg = str(first.get("msg", "Request validation failed."))
    payload = ApiErrorResponse(
        error_code="VALIDATION_ERROR",
        message=msg,
        field=field,
        position=position,
        context={"error_count": len(errors)},
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=payload.model_dump(),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register structured exception handlers without exposing internal tracebacks."""

    @app.exception_handler(HTTPException)
    async def _handle_http(_: Request, exc: HTTPException) -> JSONResponse:
        payload = ApiErrorResponse(error_code=f"HTTP_{exc.status_code}", message=str(exc.detail))
        return JSONResponse(payload.model_dump(), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(ApiLimitExceededError)
    async def _handle_limit_error(_: Request, exc: ApiLimitExceededError) -> JSONResponse:
        payload = ApiErrorResponse(error_code=exc.error_code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(BondEngineError)
    async def _handle_engine_error(_: Request, exc: BondEngineError) -> JSONResponse:
        ctx = {
            str(k): str(v) if not isinstance(v, (int, bool)) else v for k, v in exc.context.items()
        }
        field, bond_id, position = _extract_error_meta(ctx)
        for cls, code, http_status in _EXCEPTION_MAP:
            if isinstance(exc, cls):
                payload = ApiErrorResponse(
                    error_code=code,
                    message=exc.message,
                    field=field,
                    bond_id=bond_id,
                    position=position,
                    context=ctx,
                )
                return JSONResponse(status_code=http_status, content=payload.model_dump())
        payload = ApiErrorResponse(error_code="BOND_ENGINE_ERROR", message=exc.message, context=ctx)
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def _handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _validation_error_response(exc)

    @app.exception_handler(ValidationError)
    async def _handle_pydantic_validation(_: Request, exc: ValidationError) -> JSONResponse:
        return _validation_error_response(exc)

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, __: Exception) -> JSONResponse:
        payload = ApiErrorResponse(
            error_code="INTERNAL_ERROR",
            message="An unexpected internal error occurred while processing the request.",
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )
