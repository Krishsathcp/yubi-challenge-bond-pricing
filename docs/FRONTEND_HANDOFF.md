# Frontend handoff for the local bond pricing API

Run the backend from the repository root in PowerShell. The checked-in synthetic data is loaded relative to the source tree.

```powershell
uv sync --locked --all-groups
uv run --locked uvicorn bond_engine.api.app:app --host 127.0.0.1 --port 8000
```

The base URL is `http://127.0.0.1:8000/api/v1`. Interactive documentation is available at [Swagger UI](http://127.0.0.1:8000/docs) and [ReDoc](http://127.0.0.1:8000/redoc). The server publishes [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). The [exported schema](openapi.json) includes required keys, defaults, nullability, enum values, discriminators, financial fields and nested response types. The [captured HTTP exchanges](api_examples.json) include complete request and response bodies for every POST route and both pricing methods. Each entry has method, path, request, status and response.

## Endpoint contract

All paths below follow `/api/v1`. POST endpoints accept JSON. Unlisted top-level request fields fail validation. All successful responses use HTTP 200. In the required column, “none” means the request object can be empty. A protocol error and an unsuccessful financial calculation have different representations, described below.

| Method and route | Request schema | Required input | Successful response schema |
| --- | --- | --- | --- |
| GET /health | — | — | HealthResponse |
| GET /capabilities | — | — | CapabilitiesResponse |
| GET /samples | — | — | SamplesResponse |
| GET /samples/bonds | — | — | SampleBondsResponse |
| GET /samples/market | — | — | MarketSnapshot-Output |
| GET /samples/context | — | — | ValuationContext |
| GET /benchmarks | — | — | BenchmarkEvidence |
| GET /validation | — | — | ValidationEvidence |
| POST /validate | ValidateRequest | At least one of bonds, bonds_csv, market, context | ValidateResponse |
| POST /cashflows | CashFlowsRequest | bond | CashFlowsResponse |
| POST /price | PriceRequestPayload | bond | PriceResponse |
| POST /batch | BatchRequestPayload | Exactly one of bonds, bonds_csv | BatchResponse |
| POST /analytics | AnalyticsRequestPayload | bond and applicable yield conventions | AnalyticsResponse |
| POST /scenarios | AnalyticsRequestPayload | Same as /analytics | AnalyticsResponse |
| POST /demand/evaluate | DemandEvaluateRequest | model, price | DemandEvaluationResponse |
| POST /demand/arc | DemandArcRequest | series, first_id, second_id | ArcElasticity |
| POST /demand/fit | DemandFitRequest | series | DemandFitResponse |
| POST /demand/portfolio | DemandPortfolioRequest | none | DemandPortfolioResponse |

## Loading data and preserving precision

Fetch `/samples` once to populate the bond selector and market, context, model and observation editors. Use `bond_type` to select the fixed-rate, zero-coupon or floating-rate schema. The narrower GET routes serve individual editors. Sample market and context defaults apply when omitted from market-pricing requests. To validate a custom complete bundle, send its bonds, market and context to `/validate`. A context-only request validates that object. Cross-checking against a snapshot requires supplying the market. CSV term sheets go in the JSON string `bonds_csv`.

Keep financial inputs as decimal strings from entry through submission. Raw JSON decimal tokens are parsed directly as Decimal, but JavaScript Number can lose precision before transmission. Authoritative prices, cash amounts, principal, coupon rates, discount factors, yield and Decimal risk outputs are strings. Preserve exponent notation such as `"0E+4"` and display zeros as zeros. Timing, throughput and binary64 OLS statistics are JSON numbers. Dates are ISO calendar dates. Use the returned currency and quote basis on every chart or table.

## Pricing and risk workflows

1. **Price a bond.** Send the selected sample bond to `/price`. Omit `annual_yield` for market pricing. A curve ID optionally selects a discount curve. For explicit yield pass an annual fraction, such as `"0.05"` for 5%, a yield day count such as `ACT/365F` and the compounding convention. Periodic compounding also requires a frequency, e.g. 2 for semiannual. For simple or continuous compounding omit the frequency. A sample USD zero returned dirty and clean monetary prices of `"933.2457951387130482381593527"`, dirty per 100 of `"93.32457951387130482381593527"`, and zero accrued interest.
2. **Explore cash flows.** `/cashflows` returns eligible undiscounted obligations in order, including coincident coupons and principal. Use payment date, flow type, amount, period and rate provenance. For a discounted trail request `/price` with `include_details: true` (default) and use `result.present_values` and `result.accruals`. Compact single pricing omits those arrays. An inactive instrument has status `INACTIVE`, zero eligible flows and zero price.
3. **Run a batch.** Send ordered bonds, one context and one snapshot. Defaults are `mode: "auto"`, `chunk_size: 1000`, `include_details: false`, and `error_policy: "collect-errors"`. Reference and optimized modes are also available. Use `rows[].index` as the row key since identifiers may repeat. Read `path`, `fallback_reason`, `error_type` and nullable `price`. Compact row detail fields can be null. Read `failed_positions` even on HTTP 200. Empty JSON portfolios return zero rows. Explicit-yield batches take yield conventions inside `context` and periodic frequency at the top level. The numeric `elapsed_ms` measures this engine invocation and throughput counts successful positions.
4. **Inspect rate risk.** With the sample context send `yield_day_count: "ACT/365F"` and `compounding_frequency: 2`. The engine computes a market base price, implied yield, duration, convexity, DV01, curve PV01 and scenario rows. An optional target price accepts `quote_basis` of `PER_100` or `TOTAL_MONETARY` and `price_type` of `CLEAN` or `DIRTY`. Use `implied_yield.status`, diagnostics and nullable results. Both routes return the same AnalyticsResponse. `shocks_bps: ["-100","0","100"]` means minus one percentage point, base, and plus one percentage point. Curve shocks are discount-only. FRN coupons are held fixed.

## Demand and evidence workflows

- For constant elasticity send a scoped model and price to `/demand/evaluate`. Optional `shocks` are price percentages, e.g. `"10"` raises price by 10%. For arc elasticity select two observation IDs from the same series. For log-log OLS send the series to `/demand/fit`, optionally with `as_of` and `predict_price`. Preserve returned `scope.source_type`, source ID, currency, price basis and quantity unit. Assumed model parameters, synthetic observations and user-supplied observed data have distinct provenance.
- For portfolio demand send a matching model per bond or fit selected series through `fit_series_ids`. An empty request uses sample bonds and sample demand inputs. Explicit custom bonds default to empty demand inputs. Optional `rate_shocks_bps` use basis points. Pass yield conventions for rate-driven scenarios. A `NO_MODEL` row still carries its price. Display its unavailable estimate separately from a measured zero.
- `/benchmarks` and `/validation` return historical Phase 9 records packaged with the API. Show benchmark environment, family, scope and units. The reported 100k speedups compare equivalent end-to-end pricing. Kernel timings are in milliseconds. Validation counts are historical. These endpoints perform no live benchmark. `/batch` supplies separate live timing fields.

## Errors and development environment

Handle 400 for malformed JSON or engine input errors, 404 for missing market data, 413 for oversized bodies, 415 for an unsupported media type, 422 for invalid terms, conventions or portfolios, 429 for saturated calculation slots and 500 for an unexpected server error. Display the error message and use nullable field, bond_id and position to mark the relevant input. Solve and scenario diagnostics may also appear in successful financial responses.

The API accepts localhost and 127.0.0.1 origins on ports 5173 and 4173, with GET, POST and OPTIONS. A Vite development server can alternatively proxy relative `/api` requests to `http://127.0.0.1:8000` without rewriting the prefix. Send `Content-Type: application/json`; credentials are unnecessary. Run one local backend worker. The limits per worker are 10 MiB per POST, 5,000 positions and four concurrent calculation requests. Honor HTTP 429 and keep the input available for retry. Historical 100k runs used the Python batch engine directly. Local synthetic calendars, generic time-based yield and frozen FRN projections bound the supported financial scope.

## Captured validation exchange


**Request**

```json
{
  "context": {
    "valuation_date": "2026-06-15",
    "settlement_date": "2026-06-17",
    "snapshot_id": "SYNTH-SNAP-2026-06-15",
    "snapshot_version": "1.0.0",
    "yield_compounding": "PERIODIC",
    "yield_day_count": null,
    "rounding_policy": {
      "working_precision": 28,
      "price_decimal_places": 6,
      "rate_decimal_places": 8,
      "amount_decimal_places": 4,
      "rounding_mode": "HALF_UP"
    },
    "price_quote_basis": "PER_100"
  }
}
```

**HTTP 200**

```json
{
  "valid": true,
  "bonds_count": null,
  "by_type": null,
  "currencies": null,
  "snapshot_id": null,
  "valuation_date": "2026-06-15",
  "settlement_date": "2026-06-17",
  "cross_check": null
}
```

**HTTP 422 for a negative face value**

```json
{
  "error_code": "VALIDATION_ERROR",
  "message": "Value error, Value must be strictly positive (got -1).",
  "field": "bond.ZERO_COUPON.face_value",
  "bond_id": null,
  "position": null,
  "context": {
    "error_count": 1
  }
}
```

### Form compatibility

The pricing, risk and batch forms reserve ACT/ACT ICMA for contractual accrual and require another convention for generic yields. Shared checks in `frontend/src/utils/compatibility.ts` cover Decimal syntax and sign, common term-sheet fields and periodic compounding frequency. Edited single-bond pricing requests first opt into `POST /validate` with `check_schedules: true`, which uses the backend schedule generator and its existing work limits. Portfolio imports retain their existing DTO preflight and row-level pricing behavior. The backend remains authoritative for market data, cash flows and pricing. Manual constant demand accepts assumed and synthetic provenance. Error panels wrap long messages and offer retry for transient API failures.

For explicit portfolio yield, enter the annual Decimal yield, then open the valuation context to set its day-count and compounding. ICMA is unavailable as a generic yield basis. A periodic yield must exceed minus its compounding frequency. Market-curve pricing keeps its existing input path. The same snapshot identity, version and date checks apply across calculation pages. The fixed and floating term sheets mark their invalid fields beside the controls, and FRN cap/floor comparisons use exact decimal input.

### Contextual option filtering

Generic yield selects share five bases, while contractual accrual retains ACT/ACT ICMA. Manual constant-model provenance lists assumed and synthetic. The second midpoint-arc choice excludes the selected observation and prices equal to the first. Batch shows periodic frequency only for periodic explicit yield. Cash Flow Explorer inherits instrument terms from the selected sample and validates the schedule before requesting results.

Bond Pricing checks all five coupon stub choices through the existing schedule validator after a short debounce. Only recognized grid incompatibilities remove choices. Pending checks block pricing, obsolete checks are cancelled, and unrelated API failures preserve backend-authoritative validation. An incompatible stub or discount selection clears and requires an explicit replacement. A missing discount curve removes market pricing for that currency while leaving explicit yield available.
