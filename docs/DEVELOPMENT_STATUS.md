# Development Status Tracker

**Current Phase:** Phase 14 — Final evaluator release
**Last Updated:** 2026-12-04

---

## Phase 1 Summary

All Phase 1 foundation tasks (`T1`–`T12`) were completed and independently verified, including `uv.lock`, `pytest`, `ruff`, and Docker Desktop container build/execution.

### Docker Verification (2026-12-04)

The Phase 1 build and diagnostic timings remain the infrastructure baseline.

| Check | Elapsed |
| --- | ---: |
| User-reported initial build, initial cache state unverified | 26.0 s |
| Independently timed cached build | 3.267 s |
| Diagnostic run after cached build | 1.679 s |
| Independently timed no-cache build with base images already local | 17.516 s |
| Diagnostic run after no-cache build | 1.597 s |

Both diagnostic runs exited with code 0, and the production runtime excluded QuantLib and development tools. A later Phase 1 smoke test also verified digest-pinned images and locked dependency installation.

## Phase 2 Tasks

| ID | Task | Status | Notes |
| --- | --- | --- | --- |
| P2-T1 | Review existing contracts | Completed | Inspected `pyproject.toml`, `docs/`, `cli.py`, and `tests/unit/test_architecture.py` |
| P2-T2 | Financial exception taxonomy | Completed | `BondEngineError` + 10 specialized error classes in `bond_engine.models.exceptions` |
| P2-T3 | Financial enumerations | Completed | `BondType`, `DayCountConvention`, `BusinessDayConvention`, `CouponFrequency`, `StubConvention`, `CompoundingConvention`, `InterpolationPolicy`, `ExtrapolationPolicy`, `CurveValueType`, `RoundingMode`, `DemandSourceType` |
| P2-T4 | Immutable bond domain models | Completed | `FixedRateBond`, `ZeroCouponBond`, `FloatingRateBond`, and `BondSpec` discriminated union |
| P2-T5 | Contractual validation | Completed | Positive finite face value, date ordering, floor/cap, zero-coupon constraints, no-float `Decimal` parsing |
| P2-T6 | Valuation context | Completed | Explicit `valuation_date`, `settlement_date`, `snapshot_id`, `RoundingPolicy` |
| P2-T7 | Market data models | Completed | Immutable `MarketSnapshot`, `InterestRateCurve`, `FixingObservation`, `DemandDataset` interface |
| P2-T8 | Deterministic market data access | Completed | `MarketDataStore` with strict currency/index/fixing lookups and no silent fallbacks |
| P2-T9 | JSON and CSV ingestion | Completed | Decimal-safe `json.loads`, `NaN`/`Infinity` rejection, locale-independent `csv.DictReader` |
| P2-T10 | Synthetic sample datasets | Completed | 10 synthetic bonds, snapshot, context, CSVs, and invalid fixtures in `data/sample/` |
| P2-T11 | Automated testing | Completed | Unit, Hypothesis invariant, and adversarial tests added; architecture boundary tests preserved |
| P2-T12 | CLI integration | Completed | Added `validate` subcommand; updated `doctor` phase (`pricing_implemented: False`) |
| P2-T13 | Documentation | Completed | Added `docs/DOMAIN_AND_INPUT_SCHEMA.md`; updated `README.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `DEVELOPMENT_STATUS.md`, `AI_AUDIT_LOG.md` |
| P2-T14 | Final verification | Completed | `uv lock --check`, `uv sync --locked --all-groups`, `pytest`, `ruff`, `doctor`, and `validate` verified |

## Phase 3 Summary

- Implemented deterministic Gregorian date arithmetic, immutable holiday calendars, five business-day rolls, signed advancement, a settlement-date helper, and six day-count algorithms.
- Added hand-calculated examples, Hypothesis invariants, Phase 2 regression tests, and QuantLib 1.44 reference checks. See the [Phase 3 AI audit entry](AI_AUDIT_LOG.md#entry-005--phase-3-conventions-and-phase-2-review) for verification details.

## Phase 4 Summary

- Implemented immutable coupon schedules, all four edge stub types, ICMA reference periods, and separately dated coupon and principal obligations.
- Implemented observed and projected simple FRN cash flows with snapshot-based provenance and settlement filtering. Added limited curve interpolation and compounding conversion for future resets.
- Added `cashflows` text and JSON output. All 10 synthetic sample bonds generate settlement-eligible obligations. Full historical FRN generation still requires observations for every historical fixing.

## Phase 5 Summary

- Implemented market-curve and explicit-yield settlement-date pricing with clean and dirty quotes, accrued interest, and immutable per-payment PV rows.
- Added hand-calculated fixtures, property and adversarial tests, and QuantLib settlement-value comparisons. All ten sample bonds price successfully.
- Measured the [warm Decimal reference baseline](BENCHMARKS.md#phase-5-decimal-reference-baseline).

## Phase 6 Summary

- Implemented bracketed implied yields, current yield, analytical duration and convexity, yield DV01, discount-curve PV01, and exact ordered scenarios.
- All ten synthetic bonds converge under ACT/365F with semiannual periodic compounding. FRN risk freezes snapshot coupons.

## Planned Future Phases

- **Phase 7 completed:** Constant demand, arc elasticity, log-log calibration, exact repricing integration, and a ten-bond demonstration with three configured models.
- **Phase 8 completed:** Reference-math audit, replay and end-to-end tests, targeted QuantLib settlement checks, and [Phase 9 qualification fixtures](VALIDATION_REPORT.md#phase-9-comparison-baseline).
- **Phase 9 completed:** Ordered hybrid batch pricing, request-scoped caches, compact and detailed output, numerical fallback, and [measured portfolio qualification](BENCHMARKS.md).
- **Later phases:** React and TypeScript dashboard, and end-to-end demonstration.

## Phase 9 Verification

The final suite passed 367 tests in 42.73 seconds, including 97 QuantLib cases and seven new batch tests. The frozen comparison fixture still contains ten market prices and nine explicit-yield prices. All five preexisting sample CLI workflows matched the Phase 8 serialized output hashes. Each new CLI mode returned ten prices in compact and detailed JSON, with 81 PV entries when details were requested. See [accuracy and replay](VALIDATION_REPORT.md#phase-9-results).

```powershell
uv lock --check
uv sync --locked --all-groups
uv run --locked --all-groups pytest -v
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m bond_engine.cli doctor
uv run --locked python scripts/generate_phase9_reference.py --check

$inputs = @('--bonds','data/sample/bonds.json','--market','data/sample/market_snapshot.json','--context','data/sample/valuation_context.json')
$yieldArgs = @('--yield-day-count','ACT/365F','--compounding-frequency','2')
uv run --locked python -m bond_engine.cli validate @inputs --json
uv run --locked python -m bond_engine.cli cashflows @inputs --json
uv run --locked python -m bond_engine.cli price @inputs --json --details
uv run --locked python -m bond_engine.cli analytics @inputs @yieldArgs --json
uv run --locked python -m bond_engine.cli demand portfolio @inputs @yieldArgs --models data/sample/demand_models.json --observations data/sample/demand_observations.json --fit-series noisy-unit --rate-shock=-100 --rate-shock=0 --rate-shock=100
foreach ($mode in 'reference', 'optimized', 'auto') {
    uv run --locked python -m bond_engine.cli batch @inputs --mode $mode --chunk-size 7 --json
    uv run --locked python -m bond_engine.cli batch @inputs --mode $mode --chunk-size 7 --json --details
}
```

## Phase 10A verification

The recovered backend passed its eight existing API tests on the first independent run. Four new regressions cover numeric tokens, body/portfolio/concurrency limits, CORS, fallback, inactive pricing, typed failures, and direct-engine comparisons. The final suite passed 379 tests in 49.09 seconds, including all 367 Phase 9 tests. Starlette emitted one test-client transport deprecation warning. Locked sync and lock verification passed for 29 packages. Ruff lint and formatting passed for 95 Python files. The doctor command reports the Phase 9 financial engine and the HTTP health route reports the Phase 10A service.

All five legacy workflow JSON outputs matched the existing replay hashes. The three batch CLI modes each returned ten prices, and the frozen fixture check passed all 19 cases. A real Uvicorn process served all 18 routes, Swagger UI, OpenAPI, and the expected negative-face validation error on localhost. The [frontend handoff](FRONTEND_HANDOFF.md) links the exported schema and captured exchanges.

## Phase 10D independent integration audit

The recovered React dashboard contains nine backend-backed pages. Headless Edge loaded every route against the Vite production preview and completed a sample market-price interaction. Real HTTP calls through the relative API proxy covered fixed-rate, zero-coupon and floating-rate pricing, explicit yield, detailed cash flows, all batch modes, risk scenarios, the four demand workflows, benchmark and validation evidence, and a structured 422 error.

A clean npm installation from the lockfile succeeded in an isolated workspace directory after Windows held an esbuild binary open in the original installation. TypeScript, the production build, Vitest and ESLint all exited zero. The build took 10.24 seconds and produced 740.10 kB of JavaScript (203.65 kB gzip) and 12.40 kB CSS. Vitest passed 36 tests across six files. ESLint reported five React effect warnings. The backend passed 379 tests in 59.38 seconds with one existing test-client warning. The uv lock check, Ruff lint and formatting, and all 19 frozen reference fixtures passed.

Phase 11 can build the frontend with `npm ci` and `npm run build` in a Node builder and copy `dist` into the runtime image. The current Docker image launches the diagnostic CLI and omits sample data and static assets. Copy the sample files to an explicit runtime location and configure the sample loader to resolve it in a non-editable install. Start Uvicorn on `0.0.0.0`. Serve assets and known React routes with index fallback, keeping `/api`, documentation and unknown asset paths outside that fallback. Verify a hard refresh on a deep link, a same-origin pricing call and structured API errors in the built container.

## Phase 11 single-container deployment

Docker Desktop 28.5.1 started successfully after its Linux engine pipe was initially unavailable. The final digest-pinned image built successfully and served the complete frontend and API. The short smoke reached health in 2.703 seconds and exited after 3.718 seconds. The full replay took 4.391 seconds and checked the three instrument types against frozen prices, all three batch modes, every captured calculation/error example, static assets, nested navigation, sample and evidence endpoints, Swagger and OpenAPI. Missing API and asset routes returned 404. An isolated container reproduced the fixed bond price with `--network none`, zero mounts and a working directory of `/tmp`. CLI diagnostics ran from the installed wheel.

The host suite passed 381 backend tests in 52.03 seconds, including two deployment tests, and 36 frontend tests. TypeScript, Vite build, uv lock, Ruff, and all 19 frozen fixtures passed. The existing browser harness exited with code 13 before reporting a rendered page against the Docker host. HTTP and ASGI tests verified the routing and pricing behavior. See [deployment measurements](BENCHMARKS.md#phase-11-deployment-measurements).

## Phase 12 submission preparation

The report and reviewer guide reconcile the Phase 9 numerical evidence with the Phase 11 build and verification records. The latest combined total is 417 automated tests, comprising 381 backend and 36 frontend tests. The 18-route API contract and nine-page dashboard are documented separately from the Python-engine benchmark scale. The [submission checklist](SUBMISSION_CHECKLIST.md) records the pending publication, frozen SHA and clean-checkout checks.

## Phase 13 local release verification

The candidate working tree passed 381 backend tests in 61.54 seconds and 36 frontend tests. Locked sync, lock check, Ruff, frozen fixture verification, CLI diagnostics, frontend typecheck, lint and production build all returned exit 0. Frontend lint reported five existing warnings. The backend retained one test-client warning.

The release-candidate image built in 12.688 seconds on Docker Desktop 28.5.1 and measured 82,236,903 bytes. Frontend build layers were reused and the Python production dependencies were reinstalled. The already-built-image smoke reached HTTP readiness in 2.860 seconds and finished in 3.844 seconds including shutdown. Full HTTP replay took 4.204 seconds, matching all captured exchanges and the three frozen sample prices.

A local scan found no matches for common credential patterns or personal path patterns in 189 prospective release files. Generated TypeScript build metadata is now ignored. The report counts 780 whitespace-separated words with publication placeholders. GitHub identity was verified as Krishsathcp. Repository creation, the release commit, clean-checkout verification and publication await candidate authorization and the organizer's frozen-SHA requirement.

### Phase 13 manual browser verification

The candidate reported that all eight Docker-hosted browser checks passed on `yubi-bond-engine:latest` (image `7e59206def4b`). Host port 8000 was occupied, so the run used `docker run --rm -p 127.0.0.1:8001:8000 yubi-bond-engine`. The candidate observed successful startup, HTTP 200 responses for tested endpoints, graceful shutdown and automatic container removal. A favicon request returned a nonblocking HTTP 404. Docker Desktop remained running, and a subsequent `docker ps` showed no running containers. This manual run closes the browser check left open by the earlier Edge harness.

`docker image inspect --format '{{.Size}}'` returned **82,236,903 bytes** for the release image. `docker image ls --tree` confirmed **82.2 MB content size** and **331 MB local disk usage** for the same image. The ordinary `docker image ls` SIZE column showed **331 MB** and `docker system df -v` corroborated that figure. The earlier `phase1` image (`8f2562ce45d0`) showed **416 MB disk usage** and **101 MB content size**. Docker's containerd store retains compressed layers and unpacked snapshots. See [Docker image storage accounting](https://docs.docker.com/engine/storage/containerd/#disk-space-usage).

## Phase 14 final evaluator verification

The evaluator publishes a run-specific report and opens the React Demo Summary. The Phase 14C audit reported 385 backend tests in 67.97 s and 42 frontend tests in 7.11 s. The backend total includes 97 QuantLib comparisons. All 19 frozen fixtures verified, with zero reported test failures, errors or skips. Locked Python installation, fresh npm ci, Ruff, frontend typecheck, lint and build passed. The frontend build took 12.94 s.

The candidate completed Windows desktop acceptance. The default launcher visibly opened Demo Summary, all three Decimal comparisons matched, the run stayed within budget, and both dashboard navigation directions worked while the application remained accessible after launcher exit. The internal timing was 21.344 s, including 18.375 s build, 2.469 s readiness and 0.094 s financial evaluation. See [external timings](BENCHMARKS.md#phase-14c-evaluator-execution).

## Final security remediation

The release candidate pins React Router 7.18.7, Vite 8.4.1 and Vitest 4.1.12, refreshes the Node builder, and preserves Python 3.12.16 and the financial engine. It adds spreadsheet text protection, trusted hosts, browser-origin and work checks, and hardened Docker launch flags. The isolated suite passed 444 tests, including 97 QuantLib comparisons. See [validation](VALIDATION_REPORT.md#hardened-release-candidate), [benchmarks](BENCHMARKS.md#hardened-evaluator-release-candidate) and [deployment controls](EVALUATOR_EXECUTION.md#local-security-controls).

## v1.3 engine audit

All six findings were reproduced and addressed. The Decimal implied-yield solver uses safeguarded analytical Newton steps. Fixed-rate and zero-coupon compact batches reuse eligible schedule and discount metadata. Reference profiling records executed phases, and nonpositive targets are rejected before adding accrued interest. API yield overrides share one validated helper and CLI doctor reports the deployed capabilities. See [measured results](BENCHMARKS.md#v13-optimization-measurements).
