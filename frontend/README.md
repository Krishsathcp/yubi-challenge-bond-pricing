# BondEngine frontend

React 18 + TypeScript + Vite dashboard for the verified BondEngine FastAPI backend (Phase 10B + 10C).

Application name: **BondEngine – Fixed Income Analytics**. This is a local engineering prototype using synthetic data; it is **not** an official Yubi product.

## Prerequisites

- Node.js 20+
- A running backend on `127.0.0.1:8000` (see repository root `README.md`).

## Develop

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. The Vite dev server proxies `/api` → `http://127.0.0.1:8000` (no prefix rewriting). The frontend uses **relative** `/api/v1` URLs, so the production build can be served same-origin behind a reverse proxy that forwards `/api`. No account, API key, external service, or fonts are required.

### Start backend (repository root)

```powershell
uv run --locked uvicorn bond_engine.api.app:app --host 127.0.0.1 --port 8000
```

## Scripts

| Script | Purpose |
| --- | --- |
| `npm ci` | Reproducible install from pinned `package-lock.json`. |
| `npm run dev` | Vite dev server on 127.0.0.1:5173 with `/api` proxy. |
| `npm run typecheck` | `tsc -b` strict type check. |
| `npm run build` | `tsc -b && vite build` → `dist/`. |
| `npm run preview` | Serve `dist/` on 127.0.0.1:4173 with `/api` proxy. |
| `npm run lint` | ESLint flat config (TypeScript + React hooks). |
| `npm test` | Vitest + Testing Library. |

## Structure

```
src/
  api/        centralized typed API client + error types + OpenAPI-mirrored types
  hooks/      useAsync (cancellation + stale protection), useBackendStatus, WorkspaceContext
  components/ layout, panels, BondForm, ContextEditor, tables, states
  pages/      9 routed pages
  utils/      Decimal-string helpers, CSV, downloads, export, units
  styles/     CSS tokens + app stylesheet
```

## Financial precision

All authoritative monetary values, rates, prices, discount factors and Decimal risk outputs remain **decimal strings** end-to-end. Form inputs are strings. JavaScript `Number` is used **only** for chart pixels, integer counts, timing and binary64 statistics. Unavailable values render as `—`/`unavailable`, never silently as `0`, and exports leave unavailable cells empty.
