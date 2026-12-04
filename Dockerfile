FROM node:22.21.1-bookworm-slim@sha256:25b3eb23a00590b7499f2a2ce939322727fcce1b15fdd69754fcd09536a3ae2c AS frontend-build

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN node --version && npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig*.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    BOND_ENGINE_SAMPLE_DIR=/app/data/sample \
    BOND_ENGINE_FRONTEND_DIR=/app/frontend

COPY --from=ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb /uv /uvx /usr/local/bin/

RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --create-home appuser

WORKDIR /app

COPY pyproject.toml uv.lock README.md .python-version ./
COPY src ./src

RUN uv sync --locked --no-default-groups --no-editable --no-cache

COPY data/sample/bonds.json data/sample/market_snapshot.json data/sample/valuation_context.json data/sample/demand_models.json data/sample/demand_observations.json /app/data/sample/
COPY --from=frontend-build /build/dist /app/frontend

USER appuser

ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "bond_engine.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
