# System Architecture — `yubi-challenge-bond-pricing`

> The Decimal reference and qualified NumPy batch paths serve the CLI and the 18-endpoint FastAPI contract. One Uvicorn worker serves the API and nine-page React dashboard in Docker. See [validation](VALIDATION_REPORT.md) and the [frontend handoff](FRONTEND_HANDOFF.md).

---

## 1. Project Objectives

Build a deterministic, high-throughput, institutional-grade fixed-income pricing and analytics engine capable of:

- Valuing fixed-rate, zero-coupon, and floating-rate bonds across sovereign (government) and corporate issuances.
- Supporting both Indian (e.g., FIMMDA / Indian G-Sec conventions) and international market conventions.
- Computing clean price, dirty price, accrued interest, yield-to-maturity (YTM), Macaulay duration, modified duration, convexity, and DV01 with high numerical precision.
- Modeling economic price elasticity of demand from observed or explicitly labelled simulated price-demand datasets.
- Scaling deterministically to batch workloads targeting 100,000 bonds within the competition's three-minute end-to-end execution envelope.
- Independently validating core pricing calculations against QuantLib as an external reference oracle (never as the primary pricing engine).

---

## 2. Functional and Non-Functional Requirements

### Functional Requirements

1. **Instrument Coverage:** Fixed-rate bullet bonds, zero-coupon bonds, and floating-rate notes (FRNs) with explicit spread, reset frequency, and reference index mapping.
2. **Term-Sheet Conventions:** Explicit day-count fractions (`ACT/360`, `ACT/365F`, `ACT/ACT ISDA`, `ACT/ACT ICMA`, `30U/360`, `30E/360`), business-day adjustments (`Following`, `Modified Following`, `Preceding`, `Modified Preceding`, `Unadjusted`), end-of-month (EOM) scheduling, short/long first and final stub periods, and holiday calendars.
3. **Market Data:** Versioned, immutable market-data snapshots containing explicit valuation timestamps/dates, zero/discount curves, yield curves, and historical/projected reference-rate fixings.
4. **Pricing & Risk Outputs:** Cash-flow schedules, accrued interest, clean price, dirty price, YTM, Macaulay duration, modified duration, convexity, and DV01.
5. **Demand Elasticity:** Estimation of price elasticity of demand from empirical or explicitly tagged simulated price-quantity observations, cleanly separated from interest-rate price sensitivity.
6. **Interfaces:** Deterministic Python library API, CLI (`bond_engine.cli`), REST API (`FastAPI`), and web dashboard (`React` + `TypeScript`).

### Non-Functional Requirements

1. **Determinism:** Exact reference replay within a qualified runtime and tolerance-based NumPy agreement across supported environments, as specified in Section 10. Valuation is independent of wall-clock time, live network calls, LLMs, and trained ML models.
2. **Modular Monolith:** Clean single-repository layered architecture without premature microservices, databases, Redis, or external brokers.
3. **Throughput:** Batch execution path vectorized with NumPy targeting 100,000 bonds within a single-node three-minute demonstration window.
4. **Correctness Assurance:** Layered verification using unit tests, Hypothesis property-based invariants, adversarial edge-case tests, and QuantLib reference cross-checks.
5. **Traceability & Auditability:** Explicit error taxonomy, structured validation failures, and strict provenance tracking for simulated vs. observed demand inputs.

---

## 3. Layered Separation & Module Responsibilities

The architecture enforces strict separation across eight conceptual concerns:

| Layer | Package(s) | Responsibility |
| --- | --- | --- |
| 1. Contractual Bond Terms | `bond_engine.models` | Immutable Pydantic/dataclass domain models for bond term sheets, valuation contexts, cash-flow rows, and pricing results. |
| 2. Market Observations | `bond_engine.market_data` | Versioned market-data snapshots, zero/par curves, discount-factor interpolation, and reference-rate fixings. |
| 3. Financial Conventions & Calendars | `bond_engine.conventions`, `bond_engine.calendars` | Day-count fraction calculators, business-day roll rules, and deterministic holiday calendars (India & global). |
| 4. Cash-Flow Generation | `bond_engine.schedules` | Coupon date rolling, EOM alignment, short/long stub handling, and deterministic cash-flow schedules. |
| 5. Pricing Mathematics | `bond_engine.pricing` | Present value discounting, accrued interest, clean/dirty price, and YTM root-finding. |
| 6. Risk Analytics | `bond_engine.analytics` | Macaulay duration, modified duration, convexity, and DV01. |
| 7. Demand Analytics | `bond_engine.demand` | Price elasticity of demand from observed or explicitly labelled simulated price-demand observations. |
| 8. Batch & Presentation Layers | `bond_engine.batch`, `bond_engine.api`, `bond_engine.cli`, `frontend/` | Order-preserving batch orchestration, FastAPI REST endpoints, CLI entrypoint, and React/TypeScript UI. |

---

## 4. Module Dependency Boundaries

Strict acyclic dependency rules govern imports inside `src/bond_engine/`:

- **Core engine isolation:** `models`, `market_data`, `conventions`, `calendars`, `schedules`, `pricing`, `analytics`, `demand`, and `batch` **MUST NEVER** import `bond_engine.api`, `bond_engine.cli`, `fastapi`, or any frontend component.
- **QuantLib isolation:** Imports of `QuantLib` are prohibited throughout `src/bond_engine/`. QuantLib is reserved for `tests/reference/` and `scripts/` validation harnesses.
- **Presentation as thin adapter:** `bond_engine.api` and `bond_engine.cli` only parse inputs, invoke domain services (`pricing`, `analytics`, `demand`, `batch`), and serialize results.
- **Leaf modules:** `models`, `calendars`, and `conventions` have no upward dependencies on `schedules`, `pricing`, `analytics`, `demand`, or `batch`.

`generate_coupon_schedule` consumes the month, year-fraction, and calendar primitives. It owns unadjusted and notional accrual boundaries and records payment and fixing rolls separately. `generate_cash_flows` applies settlement entitlement before resolving coupon amounts. It reads observations and index-specific projections through `MarketDataStore`, and delegates curve evaluation to `market_data.curves`. `calculate_settlement_date` remains available for callers constructing an explicit valuation context.

---

## 5. Data-Flow Diagram

```mermaid
flowchart LR
    Input["Validated bond terms and valuation context"] --> Schedule["Schedules and Decimal cash flows"]
    Conventions["Day counts, calendars and stub rules"] --> Schedule
    Snapshot["Immutable market snapshot"] --> Schedule
    Schedule --> Decimal["Decimal reference valuation"]
    Schedule --> Batch["Hybrid batch with request-local caches"]
    Snapshot --> Decimal
    Snapshot --> Batch
    Batch --> Qualified["Qualified NumPy PV reduction"]
    Batch -->|"Unsafe or explicit yield"| Decimal
    Decimal --> Risk["Yield and risk analytics"]
    Decimal --> Demand["Economic demand scenarios"]
    DemandData["Scoped observations and assumptions"] --> Demand
    Decimal --> Output["CLI and FastAPI responses"]
    Qualified --> Output
    Risk --> Output
    Demand --> Output
    Output --> Dashboard["React dashboard via FastAPI"]
```

---

## 6. Domain Model

All domain objects will be immutable (`frozen=True` Pydantic models or frozen dataclasses):

- **`BondSpec` (discriminated union / typed variants):**
  - `FixedRateBond`: ISIN/ID, currency, face value (`Decimal`), coupon rate (`Decimal`, decimal fraction e.g. `0.075` for 7.5%), coupon frequency, issue date, maturity date, dated date, first/penultimate coupon dates (optional for stubs), day-count convention, business-day convention, calendar IDs, EOM flag, stub rule.
  - `ZeroCouponBond`: face value, issue date, maturity date, day-count/compounding convention, business-day convention, calendar IDs.
  - `FloatingRateBond`: face value, reference index ID, quoted margin/spread (`Decimal`), reset/payment frequency, day-count convention, calendar IDs, cap/floor bounds (optional), fixing lag days.
- **`ValuationContext`:** `valuation_date: date`, `settlement_date: date`, `snapshot_id: str`, `rounding_policy`.
- **`MarketSnapshot`:** `snapshot_id: str`, `snapshot_version: str`, `as_of_date: date`, immutable curve tables (tenors, zero rates or discount factors, compounding basis), and immutable `(index_id, fixing_date) -> rate` mapping.
- **`CashFlow`:** `period_index`, `accrual_start`, `accrual_end`, `payment_date`, `year_fraction`, `coupon_amount`, `principal_amount`, `total_amount`, `is_stub`.
- **`PricingResult`:** `instrument_id`, `valuation_date`, `settlement_date`, `clean_price`, `dirty_price`, `accrued_interest`, `ytm`, `macaulay_duration`, `modified_duration`, `convexity`, `dv01`, `currency`, `unit` (e.g., per 100 face value vs. currency amount), `snapshot_id`.
- **`DemandSeries` / `ElasticityEstimate`:** A calibration series declares one bond, currency, price basis, quantity unit, investor segment, regime, and source. Demand consumes immutable pricing and scenario outputs without feeding back into valuation. Legacy snapshot demand payloads retain their existing schema.

---

## 7. Pricing Execution Pipeline

For a single instrument under a given `ValuationContext` and `MarketSnapshot`:

1. **Validate Inputs:** Enforce schema constraints, positive face value, `settlement_date >= valuation_date`, `maturity_date > issue_date`, valid convention enums, and snapshot currency/index availability.
2. **Resolve Calendar & Conventions:** Load the explicit holiday calendar(s) and day-count/business-day rules without silent fallback.
3. **Generate Cash-Flow Schedule:** Roll accrual periods from maturity (or anchor) with EOM and stub handling, adjust payment dates via the business-day convention, and resolve floating-rate coupons from snapshot fixings/forward projection where applicable.
4. **Compute Accrued Interest:** Evaluate the accrual fraction from the current period start to `settlement_date` using the contractual day-count rule (noting special rules such as ACT/ACT ICMA period length).
5. **Discount Cash Flows:** Discount each cash flow with `payment_date > settlement_date` back to `settlement_date` (or `valuation_date` with explicit settlement adjustment) using the snapshot curve or flat yield.
6. **Derive Clean & Dirty Price:** `dirty_price = PV(future cash flows at settlement)`, `clean_price = dirty_price - accrued_interest`.
7. **Solve Yield & Risk Metrics:** Solve YTM via bounded deterministic root-finding (bracketed Newton-Raphson + Brent/bisection safeguard) when cash flows permit a well-defined yield, then compute Macaulay duration, modified duration, convexity, and DV01.
8. **Apply Output Rounding Policy:** Round reported fields only at the final presentation/output boundary.

---

## 8. Error-Handling Strategy

- **Fail-Fast Domain Exceptions:** Define a structured exception hierarchy (`BondEngineError` base class):
  - `ValidationError` — malformed term sheets, inverted dates, negative notional, invalid rate bounds.
  - `UnsupportedConventionError` — unknown or unimplemented day-count, business-day, or stub convention (never fall back silently).
  - `MissingMarketCurveError` and `MissingHistoricalFixingError` — missing required curve or observed fixing.
  - `InvalidMarketDataError` and `UnsupportedInterpolationError` — inconsistent snapshots or unsupported curve metadata and coverage.
  - `CalendarError` — unknown calendar identifier or date outside supported holiday horizon.
  - `NumericalConvergenceError` — YTM root-finder fails to converge within deterministic iteration/tolerance bounds (e.g., non-monotonic cash flows or pathological yields).
- **Batch resilience:** Batch APIs support `fail-fast` and `collect-errors`. Collected results and typed errors preserve their input indices.

---

## 9. Determinism Design Contract (Mandatory Principles)

Every module in `bond_engine` MUST obey the following thirteen principles:

1. **No implicit current date in financial calculations:** Core engine functions never call `date.today()` or `datetime.now()`.
2. **Explicit valuation and settlement dates:** Every pricing request must specify `valuation_date` and `settlement_date` explicitly.
3. **Immutable or effectively immutable pricing inputs:** Term sheets, contexts, schedules, and snapshots are frozen and never mutated in place during pricing.
4. **Versioned market-data snapshots:** Every market-data bundle carries an explicit `snapshot_id`, `version`, and `as_of_date`, enabling exact audit replay.
5. **No live network dependency during evaluation:** Pricing, analytics, and batch execution run 100% offline against provided snapshot objects or local snapshot files.
6. **Explicit rate, price and currency units:** Rates are represented explicitly (decimal fraction vs. percent/bps documented in field metadata), prices specify whether quoted per 100 face value or in currency units, and every monetary output carries its ISO currency code.
7. **Defined numerical precision and rounding policies:** `Decimal` reference precision (e.g., `prec=28` internal context) and explicit rounding mode (e.g., `ROUND_HALF_UP` or convention-specific rounding at final output) are declared and configurable via a deterministic policy object.
8. **No premature rounding of intermediate financial calculations:** Year fractions, discount factors, intermediate coupon amounts, and solver iterates retain full internal precision until final output formatting.
9. **Explicit validation errors for invalid inputs:** Invalid dates, negative notionals, unknown currencies, or malformed curves raise explicit typed validation errors.
10. **No silent fallback for unsupported conventions:** Unsupported day-count rules, calendars, or bond structures must raise `UnsupportedConventionError` immediately.
11. **Stable output ordering for batch requests:** Batch outputs always preserve the exact input sequence, including duplicate identifiers, regardless of chunk size.
12. **Reproducible synthetic data:** Document deterministic generation rules. When generation uses a PRNG, record its algorithm and seed in the provenance.
13. **No fabricated benchmark results:** All reported throughput, latency, and accuracy figures must come directly from executed, reproducible benchmark scripts run on the target codebase.

---

## 10. Numerical Precision Strategy

The engine adopts a **dual-path architecture**:

1. **High-Precision Reference Path (`decimal.Decimal`):**
   - Uses `decimal.localcontext()` with a fully specified `Context` covering precision (default 28 significant digits), rounding, exponent bounds, clamp, and traps. Construct decimal values from exact strings or integers and use a fixed evaluation order.
   - Requires exact replay for identical inputs and policy within a qualified runtime. Verify cross-platform agreement with fixtures, especially for transcendental functions and noninteger powers. Finite-precision decimal operations can round internally.
2. **Vectorized Batch Path (`numpy.float64`):**
   - Converts Decimal obligations and settlement-relative factors into contiguous NumPy arrays for measured workloads through 100,000 bonds.
   - Preserves input order and uses a fixed evaluation strategy within the qualified runtime. Tests compare with `Decimal` using metric-specific absolute and relative tolerances.

---

## 11. Market-Data Snapshot Design

Market data is represented as an immutable JSON-serializable snapshot document:

- `snapshot_id` & `version`: Unique identifier and semantic/content hash.
- `as_of_date`: Explicit reference date of market observations.
- `curves`: Dictionary of named curves keyed by `(curve_id, currency)` containing sorted `(tenor_days / date, zero_rate or discount_factor)` nodes, explicit compounding convention, and deterministic interpolation method (e.g., log-linear on discount factors or linear on zero rates).
- `fixings`: Explicit lookup table of historical reference-rate observations keyed by `(index_name, fixing_date)`.

---

## 12. Batch-Processing Design

The optimized path reuses the reference schedule, obligation, accrual, fixing, and curve functions. Per-request bounded LRU caches store schedules (2,048), discounts (8,192), and combined fixing/projection resolutions (8,192). The schedule signature contains every bond field except ID and amount or rate terms that cannot affect dates. Built-in calendars are immutable. Discount keys are curve ID and date, and curve IDs are unique in the validated snapshot. Rate keys are currency, index, fixing date, reset date, and projection end. The request pins its snapshot and calendar registry and discards caches on return.

For each chunk, flatten eligible monetary amounts and settlement-relative factors in contractual order. Store offsets for nonempty segments and reduce using NumPy float64 multiplication and segmented addition. Empty instruments use explicit empty plans and have no offsets. This takes space proportional to eligible cash flows in the chunk. Padding would multiply chunk size by the longest instrument. Grouping by count would add regrouping and scattering for heterogeneous portfolios. Compact output retains O(N) rows, and detailed output additionally retains O(total eligible cash flows) rows.

Append one result per position. Detailed output retains the original cash-flow dates, amounts, provenance, Decimal discount factors, and per-payment PVs. Currency remains attached to each valuation. Each call starts with fresh caches, so snapshot and built-in calendar identities cannot leak between requests.

---

## 13. Independent QuantLib Validation Strategy

The public analytics layer prepares frozen amounts and settlement-relative times from a pricing result. It shares the pricing discount formula and performs root iterations and scenarios without regenerating schedules or resolving coupons. Discount-curve scenarios use existing settlement PVs multiplied by the ACT/365F shock factor over the settlement-to-payment interval. No scenario mutates the market snapshot.

QuantLib (`QuantLib==1.44`) is installed exclusively in the `reference` dependency group. Pricing tests compare settlement-date NPVs, clean prices and accrued interest for matched conventions. Explicit-yield tests compare equivalent time-based discount factors. The reference pricing engine depends on schedules and market-data evaluation. The CLI translates inputs and outputs at the presentation boundary.

- Used in `tests/reference/` and `scripts/` to construct equivalent `ql.FixedRateBond`, `ql.ZeroCouponBond`, and `ql.FloatingRateBond` instruments with matching calendars, day counters, and yield curves.
- Compares our engine's schedule dates, accrued interest, clean price, dirty price, YTM, modified duration, and convexity against QuantLib within documented numerical tolerances.
- Any discrepancy triggers a root-cause investigation into convention definitions (e.g., ISMA vs. ISDA leap-year handling or settlement lag) rather than masking differences.

---

## 14. Testing Architecture

Tests under `tests/` are organized into five dedicated tiers:

- `tests/unit/`: Fast isolated tests for CLI, calendars, day-count fractions, schedules, and individual formulas.
- `tests/integration/`: End-to-end flows from JSON term sheets + market snapshots through pricing, analytics, and API serialization.
- `tests/invariants/`: Property-based tests using `Hypothesis` verifying financial axioms (e.g., zero-coupon price monotonicity in yield, clean price + accrued = dirty price, par bond price equals face value when coupon == yield, convexity > 0 for option-free fixed-rate bonds, deterministic replay).
- `tests/adversarial/`: Boundary dates (Feb 29, EOM Jan 31 -> Feb 28/29), zero/negative yields, ultra-long/ultra-short stubs, settlement on coupon date, malformed inputs, and unsupported conventions.
- `tests/reference/`: Differential cross-validation against `QuantLib`.

---

## 15. API and Dashboard Integration

- **REST API (`bond_engine.api`):** Stateless routes under `/api/v1` use the financial engine directly. The request reader bounds incoming bytes, preserves Decimal JSON tokens, and rejects duplicate keys. A per-application semaphore admits four simultaneous calculations. Synchronous financial handlers run in FastAPI worker threads. Sample data loads from the repository and recorded evidence ships in the API package. See the [frontend contract](FRONTEND_HANDOFF.md).
- **Web Dashboard (`frontend/`):** React 18 + TypeScript + Vite single-page app. Centralized typed API client; Decimal-string precision preservation; `Number` for chart coordinates and display sorting; structured error handling; request cancellation + stale protection; `/api` Vite proxy + relative same-origin URLs; no financial calculation logic in `frontend/`. Nine pages (Overview, Bond Pricing, Cash Flow Explorer, Portfolio Batch Pricing, Risk Analytics, Demand Elasticity, Market Data, Performance Benchmarks, Validation & Methodology). Recharts + Lucide. Vitest + Testing Library. **The dashboard renders backend valuations and uses binary64 chart coordinates for display. Its relative `/api/v1` client works through the Vite proxy in development and can use a same-origin server for deployment.** See [frontend guide](FRONTEND_GUIDE.md).

## Phase 11 single-container serving

The digest-pinned Node builder runs `npm ci` and `npm run build`. The Python image installs the package non-editably with uv and locked production dependencies. Its runtime serves both React and FastAPI using one Uvicorn worker and the existing four-slot calculation limit. The image has no Node runtime or development dependency groups.

`BOND_ENGINE_FRONTEND_DIR` points to `/app/frontend`. When set, startup checks for the dashboard entry point, mounts `/assets` through Starlette StaticFiles, and maps the nine known dashboard URLs to the entry point. This keeps missing API routes and static files on their own 404 paths. Local backend development without this variable stays API-only. `BOND_ENGINE_SAMPLE_DIR` points to `/app/data/sample` in Docker. The installed package serves recorded evidence directly, and the market snapshot contains the required historical fixings. The container uses UID/GID 10001 and a Python standard-library health probe against the API health route.


### Compact portfolio preparation

Compact market-curve batches reuse a bounded request-local plan of eligible coupon year fractions, earned fractions and binary64 discount factors for fixed-rate and zero-coupon schedules. The request fixes settlement and market data, and the signature captures the schedule and currency. Each position still computes its own Decimal coupon amounts, redemption and accrued interest. Floating-rate and detailed requests continue to build the full cash-flow and accrual objects. The numerical qualification and Decimal fallback protect unsupported inputs.
