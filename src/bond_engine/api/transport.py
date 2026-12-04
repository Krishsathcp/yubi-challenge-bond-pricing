"""Bound request bodies and preserve Decimal tokens on the request FastAPI actually reads."""

from fastapi import Request
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from bond_engine.api.config import CORS_ORIGINS, MAX_REQUEST_BODY_BYTES
from bond_engine.api.errors import ApiLimitExceededError
from bond_engine.api.serialization import parse_decimal_safe_json


class FinancialRequest(Request):
    async def body(self) -> bytes:
        if not hasattr(self, "_body"):
            data = bytearray()
            async for chunk in self.stream():
                if len(data) + len(chunk) > MAX_REQUEST_BODY_BYTES:
                    raise ApiLimitExceededError("REQUEST_TOO_LARGE", "Request exceeds 10 MiB.")
                data.extend(chunk)
            self._body = bytes(data)
        return self._body

    async def json(self):
        return self.parsed


class FinancialRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def bounded(request: Request):
            origins = request.headers.getlist("origin")
            same_origin = f"{request.url.scheme}://{request.url.netloc}"
            if len(origins) > 1 or any(
                origin != same_origin and origin not in CORS_ORIGINS for origin in origins
            ):
                raise ApiLimitExceededError(
                    "ORIGIN_NOT_ALLOWED", "Calculations accept only trusted local origins.", 403
                )
            length = request.headers.get("content-length")
            if length and length.isdecimal() and int(length) > MAX_REQUEST_BODY_BYTES:
                raise ApiLimitExceededError("REQUEST_TOO_LARGE", "Request exceeds 10 MiB.")
            mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if mime != "application/json" and not (
                mime.startswith("application/") and mime.endswith("+json")
            ):
                raise ApiLimitExceededError(
                    "UNSUPPORTED_MEDIA_TYPE", "Supply a JSON content type.", 415
                )
            slots = request.app.state.cpu_slots
            if not slots.acquire(blocking=False):
                raise ApiLimitExceededError("BUSY", "All calculation slots are occupied.", 429)
            try:
                incoming = FinancialRequest(request.scope, request.receive)
                raw = await incoming.body()
                if raw:
                    incoming.parsed = await run_in_threadpool(parse_decimal_safe_json, raw)
                return await handle(incoming)
            finally:
                slots.release()

        return bounded
