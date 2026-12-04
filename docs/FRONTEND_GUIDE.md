# Frontend Guide — Phase 10B + 10C

Application name: **BondEngine – Fixed Income Analytics**. React 18 + TypeScript + Vite dashboard over the verified Phase 10A FastAPI backend. Not an official Yubi product. All data shown is synthetic.

## Exact startup

Backend (repository root, PowerShell):

```powershell
uv run --locked uvicorn bond_engine.api.app:app --host 127.0.0.1 --port 8000
```

Verify: `http://127.0.0.1:8000/api/v1/health`, `http://127.0.0.1:8000/docs`, `http://127.0.0.1:8000/openapi.json`.

Frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Frontend: `http://127.0.0.1:5173`. The Vite dev server proxies `/api` → `http://127.0.0.1:8000` without rewriting the `/api/v1` prefix. Production `npm run build` emits `frontend/dist/`; `npm run preview` serves it on `127.0.0.1:4173`. Same-origin `/api` routing is used so Phase 11 Docker deployment can serve static assets + proxy `/api`.

## Backend contract source

Frontend integration is built strictly against `docs/FRONTEND_HANDOFF.md`, `docs/openapi.json`, and `docs/api_examples.json`. Types in `frontend/src/api/types.ts` mirror the OpenAPI schemas. No field names or response shapes are invented.

## 18 verified endpoints used

| Group | Endpoints |
| --- | --- |
| System | `GET /health`, `GET /capabilities`, `GET /benchmarks`, `GET /validation` |
| Samples | `GET /samples`, `GET /samples/bonds`, `GET /samples/market`, `GET /samples/context` |
| Validation | `POST /validate` |
| Pricing | `POST /cashflows`, `POST /price`, `POST /batch` |
| Analytics | `POST /analytics`, `POST /scenarios` |
| Demand | `POST /demand/evaluate`, `POST /demand/arc`, `POST /demand/fit`, `POST /demand/portfolio` |

(18 routes total; the app uses those listed. `GET /samples/bonds`, `/samples/market`, `/samples/context` are available though `GET /samples` returns the full bundle.)

## Pages

1. **Overview** — portfolio priced via `POST /batch`; instrument-type & currency distributions; eligible CF count; pricing status; snapshot/valuation/settlement; charts (type, currency, clean/100, maturity); never sums across currencies; no FX.
2. **Bond Pricing** — load any of 10 synthetic bonds; edit all applicable fields incl. conditional FRN fields; valuation context + rounding; `MARKET_CURVE` vs `EXPLICIT_YIELD`; compounding + yield day-count; discount-curve selection; actual Decimal results; clean/dirty/accrued reconciliation; reset-to-sample; JSON/CSV export.
3. **Cash Flow Explorer** — `POST /cashflows` + `POST /price(include_details)`; accrual start/end; contractual vs adjusted payment date; coupon/principal; year fraction; coupon rate; amount; fixing date; OBSERVED/PROJECTED; discount factor; PV; settlement eligibility; timeline chart; CSV/JSON export. (May share workspace with Bond Pricing; implemented standalone sharing selection.)
4. **Portfolio Batch Pricing** — `POST /batch`; sample + JSON + CSV upload; strict backend ingestion (`bonds_csv` verbatim); client validation; `auto`/`reference`/`optimized`; chunk size; compact/detailed; `fail-fast`/`collect-errors`; totals; succeeded/failed; NumPy count; Decimal fallback; fallback reasons; actual `elapsed_ms` + `throughput_bonds_per_sec` + client elapsed; eligible CF; sort/filter/paginate; CSV/JSON export; request-scoped caches. **5,000-position / 10 MiB / 4-slot limits respected; 100k not sent through sync API.**
5. **Risk Analytics** — `POST /scenarios`; implied yield; current yield; Macaulay; yield duration; convexity; analytical + central DV01; curve PV01; solver status + residual + iterations + expansions; yield & discount-only shocks (−200..+200 bps incl. suggested); exact scenario Δ; duration & duration+convexity approximations; charts; CSV/JSON. **Generic time-based yield; frozen-cash-flow FRN sensitivity; no street-yield; no projection-sensitive FRN risk; unavailable metrics shown, not zero.**
6. **Demand Elasticity** — four tabs. **A** `POST /demand/evaluate` constant elasticity (base price/qty, coefficient, scenario price; predicted qty; classification; demand curve from backend); **B** `POST /demand/arc` midpoint arc; **C** `POST /demand/fit` log-log OLS (synthetic series + custom obs; fitted elasticity; intercept; R²; coef SE; calibration range; extrapolation warning; observed-vs-fitted); **D** `POST /demand/portfolio` integrated bond demand (base/shocked clean; base/shocked demand; Δ%; AVAILABLE/NO_MODEL). **Economic price elasticity ≠ bond price-yield sensitivity; association ≠ causality; demand never alters fair value; provenance observed/simulated/synthetic/assumed preserved.**
7. **Market Data** — actual snapshot; id; as-of; schema version; provenance; discount curves; projection curves; nodes; interpolation; extrapolation; fixings; separate DF vs rate axes with units; optional custom snapshot upload + `POST /validate`.
8. **Performance Benchmarks** — `GET /benchmarks`; **historical recorded Phase 9**, no live run, nothing on page-open; repeated + heterogeneous; Decimal vs hybrid; speedup; bonds/s; size; CF; unique schedules; peak memory; numerical comparison; fallback; tolerance violations; charts; **no measured kernel-only speedup claimed**; separate live `/batch` timing noted.
9. **Validation & Methodology** — `GET /validation` + `GET /capabilities`; Phase 9 count (367) vs verified Phase 10A total (379); QuantLib 97; frozen 19; compared 222,220; tolerance 0; tolerance policy; determinism; scope; known limitations; **no pytest per request**; hybrid architecture (Decimal reference, shared prep, request-scoped caches, NumPy PV, safety qualification, Decimal fallback).

## Precision preservation

- Decimal-string authoritative values preserved from entry → submission → tables → tooltips → exports.
- Form inputs are strings; no `Number()` on money/rates/prices/DF before sending.
- Exponent forms like `0E+4` preserved; zeros shown as zeros; unavailable → `—`/empty, never `0`.
- `toChartNumber` converts only for visualization; original string kept for authoritative display/export.
- Units labelled: annual decimal rate vs % vs bps vs monetary currency vs price/100 vs DF; currencies never summed; no FX.
- CSV escaping RFC-4180; raw Decimal strings; unavailable → empty.

## Error handling

Centralized `ApiError`. Structured `ApiErrorResponse` (`error_code`, `message`, `field`, `bond_id`, `position`, `context`); FastAPI `{detail}` protocol errors; HTTP 400/404/413/415/422/429/500 surfaced with message + field/bond/position; network failure (`NETWORK_ERROR`); abort (`ABORTED`); non-JSON; loading + empty states; request cancellation (`AbortController`); stale-response protection; 429 retry-friendly (input kept); no silent zero substitution; backend-offline indicator.

## Limits

Synchronous `/batch` ≤ 5,000 positions; POST body ≤ 10 MiB; ≤ 4 concurrent calc slots/worker; 100k history on Performance page only. No auth, persistence, external services, or live market data.

## Demonstration workflow

See `docs/FRONTEND_GUIDE.md` checklist in the final report / `docs/DEVELOPMENT_STATUS.md`. A reviewer can: open Overview; load sample portfolio; price a fixed-rate bond; inspect cash flows; change yield & reprice; view duration/convexity; price an FRN; inspect OBSERVED/PROJECTED; evaluate demand; fit synthetic series; run reference + optimized batch; inspect recorded 100k evidence. No account/key.

## Browser verification

See `docs/screenshots/` and `docs/DEVELOPMENT_STATUS.md` for actual in-app Chromium verification results and known limitations.

## Phase 11 readiness (not started)

Production build → `frontend/dist/`. Relative `/api`. Same-origin proxy contract documented. No Docker work performed here.
