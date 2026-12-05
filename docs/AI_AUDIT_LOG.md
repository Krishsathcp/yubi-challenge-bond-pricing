# AI Assistance Audit Log

This file tracks all significant AI-assisted engineering work performed in `yubi-challenge-bond-pricing`, including tool/model identity, verification steps, and any actual errors encountered and resolved.

---

## Entry 001 — Phase 1 Repository Foundation, Tooling, CLI, and Documentation

- **Date:** 2026-12-04
- **AI Tool & Model:** Antigravity IDE Agent (Gemini 4 Hydrogen)
- **Task Performed:**
  - Inspected local Windows development environment (OS, Python versions, Git, `uv`, Docker, Node.js/npm).
  - Provisioned `uv` (`0.13.12`) and isolated Python `3.12.16` runtime after user approval.
  - Created complete repository directory layout, `pyproject.toml`, pinned dependencies, generated `uv.lock`, implemented `bond_engine.cli` (`--help`, `--version`, `doctor`), wrote unit tests (`tests/unit/`), `Dockerfile`, `Makefile`, architecture/math/determinism docs, and `SUBMISSION.md`.
- **Generated Approach:**
  - `src/`-layout Python 3.12 package using `hatchling`, PEP 735 `[dependency-groups]` (`dev`, `reference`), and `argparse`-based CLI emitting runtime and dependency diagnostics without fake pricing stubs.
- **Verification Performed:**
  - Ran `.venv\Scripts\python.exe -m bond_engine.cli --help`, `--version`, `doctor`, and `doctor --json`.
  - Ran `.venv\Scripts\python.exe -m pytest` (17 tests collected and passed).
  - Ran `.venv\Scripts\ruff.exe check .` and `ruff format --check .`.
  - Docker build and run remained unverified during initial setup. See Entry 002 for the subsequent verification.
- **Actual Errors Discovered:**
  1. **Editable package build failed before `README.md` creation:** During initial `uv add pydantic numpy fastapi`, `hatchling.build.build_editable` raised `OSError: Readme file does not exist: README.md` because `pyproject.toml` declared `readme = "README.md"` prior to `README.md` being written.
- **Technical Diagnosis:**
  - `hatchling` validates `project.readme` existence when building editable metadata during `uv add`.
- **Correction:**
  - Authored `README.md` before re-running `uv add`, `uv lock`, and `uv sync --frozen --all-groups`, after which package resolution, editable installation, and lockfile generation succeeded cleanly.
- **Regression Tests Added:**
  - `tests/unit/test_package.py` verifies distribution metadata resolution (`importlib.metadata.version("yubi-challenge-bond-pricing")`) and clean imports of all declared subpackages.

## Entry 002 — Independent Docker Verification

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Verification:** After the user reported a successful initial build and run, Codex independently timed a cached rebuild, a rebuild with Dockerfile layer caching disabled, and the default `make docker-run` after each build. Both runs exited successfully and reported `Pricing implemented: False`. The runtime excluded QuantLib and the development tools. See [Development Status](DEVELOPMENT_STATUS.md#docker-verification-2026-12-04) for timings and cache conditions.

## Entry 003 — Independent Phase 1 Review

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Corrections:** Reused the existing WinGet `uv` installation by restoring its directory to the review shell PATH. Pinned Python, build dependency versions, and Docker image digests. Updated the lockfile and configured locked setup. Clarified the pricing formulas, numerical replay contract, and `source_type` field. Added static import boundary checks and CLI argument regressions.
- **Verification:** Checked the lockfile, installed all groups into a clean Windows environment, built the sdist and wheel, and ran the installed CLI. All 22 tests and both Ruff checks passed. A temporary source fixture confirmed rejection of forbidden absolute and relative imports. The updated Dockerfile built successfully and the diagnostic again exited 0 with development and reference tools absent. The original Docker timing record remains the Phase 1 timing baseline.

---

## Entry 004 — Phase 2 Domain Models, Market Data, Ingestion, Sample Data, and CLI Validation

- **Date:** 2026-12-04
- **AI Tool & Model:** Antigravity IDE Agent (Gemini 4 Hydrogen)
- **Task Performed:**
  - Implemented financial exception hierarchy (`bond_engine.models.exceptions`) and typed financial enumerations (`bond_engine.models.enums`).
  - Implemented `Decimal`-safe `FiniteDecimal`/`StrictDate`/`CurrencyCode` validators (`bond_engine.models.types`), immutable `BondSpec` discriminated union (`FixedRateBond`, `ZeroCouponBond`, `FloatingRateBond`), and `ValuationContext` / `RoundingPolicy`.
  - Implemented immutable `MarketSnapshot`, `InterestRateCurve`, `FixingObservation`, `DemandDataset` interface (`bond_engine.market_data.models`), deterministic `MarketDataStore` (`bond_engine.market_data.access`), and Decimal-safe JSON/CSV ingestion (`bond_engine.market_data.ingestion`).
  - Populated deterministic synthetic fixtures in `data/sample/` (10 valid bonds, market snapshot, valuation context, CSVs, and invalid adversarial fixtures).
  - Extended `bond_engine.cli` with `validate` subcommand and updated `doctor` phase status (`pricing_implemented: False`).
  - Authored `docs/DOMAIN_AND_INPUT_SCHEMA.md` and updated architecture/decision/status docs.
- **Verification Performed:**
  - Executed `uv lock --check`, `uv sync --locked --all-groups`, `uv run --locked --all-groups pytest`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `doctor`, and `validate` against `data/sample/`.
- **Actual Errors Discovered:**
  1. `test_cli_help` failed after adding `validate` because `argparse` wrapped `"not implemented yet"` across a line break in `--help` output.
  2. `ruff check` and `ruff format --check` reported E501 line-length (>100) and formatting issues in newly added files.
- **Technical Diagnosis:**
  1. `argparse` wraps description text to terminal width (~80 columns), inserting `\n` between `"not"` and `"implemented yet"`.
  2. Several long exception/test lines exceeded `line-length = 100`.
- **Correction:**
  1. Normalized whitespace in `test_cli_help` before substring matching (`" ".join(result.stdout.lower().split())`).
  2. Wrapped long lines and ran `ruff format .` across the codebase.
- **Regression Tests Added:**
  - Added 26 new tests across `tests/unit/test_models.py`, `tests/unit/test_market_data.py`, `tests/unit/test_ingestion.py`, `tests/unit/test_cli.py`, and `tests/adversarial/test_adversarial_inputs.py` (including Hypothesis property tests).

## Entry 005 — Phase 3 Conventions and Phase 2 Review

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Implementation:** Added Gregorian date utilities, immutable calendars with explicit coverage, business-day adjustment and settlement-date derivation, and six day counts using a caller-independent Decimal policy. Renamed bundled currency calendar IDs to `SYNTH_INR`, `SYNTH_USD`, and `SYNTH_EUR` in sample term sheets.
- **Defects corrected:** `redemption_amount` used the caller's arithmetic context, and malformed Decimal string handling depended on its trap settings. JSON object construction silently accepted duplicate keys. Context validation checked only the snapshot ID, allowing version mismatches and future snapshots. Discount entries could contain unqualified forward-rate nodes. FRN models allowed mismatched reset and coupon frequencies without aggregation terms. Penultimate coupon dates could equal the accrual anchor. Added focused regressions and preserved frozen nested models and currency checks.
- **Independent conventions:** Used ICMA and ISDA documentation and reviewed QuantLib 1.44 source for compatible day-count semantics. All 67 QuantLib comparisons passed with exact calendar dates and absolute year-fraction tolerance `1e-14`. Four Hypothesis tests cover additivity, business-day adjustment, and anchored month ends.
- **Verification:** `uv lock --check` and `uv sync --locked --all-groups` passed. The prescribed full pytest run passed 178 tests in 13.98 seconds. Ruff lint and format passed. The `doctor` CLI reports `Pricing implemented: False`. The `validate` CLI accepted all 10 sample bonds with their matching market and valuation inputs.

## Entry 006 — Phase 4 Schedules, Cash Flows, and FRN Projection

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Implementation:** Added anchored contractual schedules, four edge stub types, explicit ICMA references, dated coupon and redemption obligations, settlement filtering, and limited curve evaluation for FRN projection. Added the `cashflows` CLI with Decimal strings in JSON.
- **Schema and fixture corrections:** Existing projection records lacked an index quotation basis separate from curve time and coupon accrual. Added `index_day_count` to bindings and populated both synthetic projections. Added explicit curve metadata for periodic compounding and direct forward tenor. The eligible USD FRN's 2026-06-15 reset with a two-business-day fixing lag requires a 2026-06-11 fixing. Added that synthetic observation to JSON and CSV and retained the distinct 2026-06-12 observation.
- **Independent validation:** Added 12 QuantLib 1.44 reference cases for fixed and zero-coupon obligations and observed and projected floating coupons. Tests compare dates exactly and amounts with `1e-9 + 1e-12 * abs(reference)` in currency units. FRN reference rates additionally use `1e-14` absolute tolerance. Added property-based continuity and redemption checks and adversarial input and market-data cases. Corrected initial Ruff formatting and import-order findings.
- **Verification:** 250 tests passed in 16.65 seconds, including the 178 existing tests. Lock check, locked sync, Ruff lint and format, and both CLI input checks passed. The sample cash-flow command returned 81 obligations from 10 bonds as of settlement 2026-06-17, including 71 coupons and 10 principal payments. The floating coupons comprised 2 observed and 17 projected. The diagnostic and sample output both report `Pricing implemented: False`.

## Entry 007 — Phase 5 Decimal Reference Pricing

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Implementation:** Added settlement-date curve and explicit-yield pricing, earned interest on eligible coupons, clean and dirty quotes, PV breakdowns, the pricing CLI, and a reference benchmark.
- **Corrections:** The schema accepted configurable working precision even though underlying calculations use 28 digits. Pricing now rejects unsupported values. Reused one compounding implementation and added the periodic frequency and rate before dividing to preserve precision near the valid negative-yield boundary. An exact-equality test for coincident monthly coupons exposed a 3e-25 monetary rounding residual. The assertion now uses the existing hand-calculation tolerance. The sample inputs needed no edits.
- **Verification:** 298 tests passed in 22.28 seconds, including 10 new QuantLib cases. Lock and sync, Ruff, validation, pricing, and cash-flow CLI checks passed. All ten sample bonds priced with 81 PV rows. The reference benchmark measured 8.481 ms median, 6.273 ms minimum, and 13.284 ms maximum for the ten-bond portfolio.

## Entry 008 — Phase 6 Implied Yield and Interest-Rate Analytics

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Implementation:** Added frozen cash-flow books, bracketed implied yields, analytical duration and convexity, yield DV01, discount-only curve PV01, and ordered scenario repricing. Added the analytics CLI and reference benchmark.
- **Review:** Reused Phase 5 settlement eligibility, accrued interest, and discount functions. No synthetic data changes were needed. The mixed-sign FRN test initially retained the sample's zero floor. The test now removes that floor on an in-memory copy so it exercises signed coupons. Fixed initial benchmark line-length findings before final lint.
- **Validation:** Five QuantLib reference cases and all prior price references passed. All ten samples solved under ACT/365F with semiannual periodic yield, with 63–68 bisections and 180 scenario rows. The separate [analytics benchmark](BENCHMARKS.md#phase-6-decimal-analytics-baseline) records timing and exclusions.
- **Final checks:** 325 tests passed in 28.06 seconds. Lockfile and locked sync, Ruff lint and formatting, diagnostics, validation, pricing, and analytics passed. Existing sample pricing still returned ten bonds and 81 eligible PV rows.

## Entry 009 — Phase 7 Economic Demand Elasticity

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Implementation:** Added strict demand-series ingestion, Decimal point and midpoint elasticity, centered binary64 log-log OLS, geometric predictions, and standalone and price-driven demand scenarios. Existing valuation and analytics computations were preserved.
- **Corrections:** The initial demand JSON serializer rendered nested provenance metadata as opaque model strings. It now emits structured objects. The legacy snapshot provenance contract remains compatible. Validated series metadata is required for Phase 7 estimation.
- **Verification:** 350 tests passed in 32.14 seconds, including all 325 prior tests. The lockfile checks, locked sync, Ruff lint and format, pricing, analytics, and all five demand workflows passed. The exact synthetic fits recovered −0.5 and −2. The noisy fit was −1.02719707325 with coefficient SE 0.05358921. The portfolio preserved ten prices and returned demand for three compatible bonds. Benchmark results and exclusions are in [Benchmarks](BENCHMARKS.md#phase-7-demand-baseline).

## Entry 010 — Phase 8 Reference Validation and Adversarial Audit

- **Date:** 2026-12-04
- **AI Tool:** OpenAI Codex
- **Defects corrected:** Positive coupon products and present values could silently underflow to zero. The isolated Decimal context now traps inexact underflow. Unterminated quoted CSV values could be accepted, and invalid UTF-8 or malformed Decimal exponents could escape typed ingestion errors. Added strict CSV parsing, typed failures, and caller-independent literal parsing.
- **Audit checks:** Added three QuantLib settlement cases around a coupon date on a non-flat zero curve, full sample portfolio invariants, and exact replay in independent processes with different hash seeds. The early-payment hand test initially expected a solvable yield when the Dec 30–31 time is zero under 30E/360. Corrected the test expectation to preserve the documented positive-time solver policy.
- **Verification:** All 360 tests passed in 40.03 seconds, including 97 QuantLib cases. Lockfile, locked sync, Ruff lint, and formatting passed. SHA-256 hashes matched the pre-audit JSON for validation, cash flows, prices, analytics, and demand. Generated and verified 19 compact Decimal fixture cases. See the [validation report](VALIDATION_REPORT.md).

## Entry 011 — Phase 9 Hybrid Batch Pricing

- **Date:** 2026-12-04
- **AI tool:** OpenAI Codex
- **Implementation:** Profiled reference pricing and detail serialization, shared contractual preparation with the reference path, and added chunked market batch pricing with a float64 PV kernel, bounded request-local caches, typed failure policies, and explicit fallback. Added deterministic workload generation and equivalent-output benchmarks.
- **Defect corrected:** A supplied empty batch `--yield` was interpreted as omitted and could cause market pricing to run. Malformed or empty yield literals now return a typed numerical error. Added a CLI regression and a schedule-cache regression using calendars that disagree on the same July 4 payment date.
- **Verification:** 367 tests passed in 42.73 seconds, including 97 QuantLib comparisons. Lock check, locked sync, Ruff lint and formatting, diagnostics, all 19 frozen fixtures, and compact and detailed JSON in all three batch modes passed. The five preexisting sample workflows matched their Phase 8 SHA-256 hashes. Recovered both benchmark runs after interruption, including full comparisons at each size. Both 100,000-bond runs had zero violations and measured 4.06× and 1.95× equivalent end-to-end speedups. See [benchmarks](BENCHMARKS.md#phase-9-hybrid-batch-benchmark).

## Entry 012 — Phase 10A FastAPI recovery

On 2026-12-04 OpenAI Codex independently reviewed Antigravity's FastAPI adapter, its locked Uvicorn runtime and HTTPX test dependency. All eight recovered tests passed. The original precision test sent only quoted strings. The middleware cached Decimal JSON on a different request object from the one FastAPI validated. It also buffered entire chunked bodies before enforcing the ceiling. Recovery moved bounded reads and strict JSON parsing onto the route request, added duplicate-key rejection, and checked a long raw numeric literal over the wire.

Other corrections included counting only successful batch positions in throughput, preserving empty portfolios, supplying the sample projection snapshot to explicit-yield FRN batches, rejecting incompatible pricing selectors, and exposing concrete nested response schemas. Computation, CSV handling and financial result construction run in worker handlers with per-app admission limits. Verification passed 379 tests, all five legacy replay hashes, all 19 frozen fixtures, and live HTTP smoke checks. See the [handoff](FRONTEND_HANDOFF.md) for the frontend contract.

## Phase 10D independent frontend review

On 2026-12-04 Codex recovered the existing OpenCode dashboard. JSON import previously allowed numeric tokens through browser parsing in bond, snapshot and custom demand data. Financial fields in these imports now require quoted decimal strings. Custom market uploads are validated by the backend before rendering and stay scoped to the Market Data page. Custom demand observations use their own source ID instead of inheriting an unrelated sample source. Yield and discount-only demand scenario wording now describes two separate calculations.

An independent production-preview smoke test in headless Edge loaded all nine routes and priced a sample bond. Live requests covered the remaining workflows through the Vite proxy. All 36 frontend and 379 backend tests passed. Existing screenshots are in [the screenshot directory](screenshots/). See the [development status](DEVELOPMENT_STATUS.md#phase-10d-independent-integration-audit) for build results and container requirements.

## Phase 11 Docker deployment

On 2026-12-04 Codex replaced the Phase 1 CLI-only container startup with a single Uvicorn service that serves compiled frontend assets and the financial API. The installed sample loader now accepts an explicit resource directory, avoiding the source-relative path previously used in development. Dashboard routing is limited to known application paths, with regressions for missing assets, traversal and structured API failures. Docker Desktop initially had no Linux engine pipe and became available after starting the desktop client. The final image passed the full HTTP contract and an offline pricing check. The browser harness exited before it produced Docker-hosted browser evidence. The financial fixture outputs stayed exact.

## Phase 14 evaluator workflow and release

Codex implemented the launcher and its Decimal report checks in Phase 14A and the React Demo Summary and exports in Phase 14B. In Phase 14C, Codex independently audited an isolated source copy, measured the full command externally, compared JSON and CSV values against the live report, and injected build, readiness and pricing failures to verify cleanup. The candidate separately confirmed automatic Windows browser opening and interactive navigation. Phase 14D used Codex for documentation reconciliation, final isolated evaluator verification and publication. Phase 14D made no executable source changes.

## Final security and publication work

Codex reviewed the prospective release inventory and reachable Git history for credential patterns, reviewed application and build paths, and ran npm audit, pip-audit and Trivy. Codex updated the frontend toolchain from the advisory evidence, added focused security tests, applied local deployment controls and reran the locked suites and evaluator. Scanner reports describe affected components and cannot establish complete security. The quantitative algorithms, tolerances and frozen financial references retain their earlier independently verified behavior.

## v1.3 independent review

Codex reproduced the bisection and preparation profiles, implemented the numerical and Python hot-path changes, verified all portfolio rows and reran the financial, deployment and security regressions. The archived baseline and new results are distinguished in the benchmark report. The earlier frozen financial fixtures were preserved.

### Phase 25 local compatibility changes

Codex reviewed and edited the five calculation modules, extracted shared input checks, added opt-in backend schedule validation and added regression cases. The candidate confirmed the Google Form was already submitted. The Phase 25 work is local and the published submission remains v1.3.0.

### Phase 25R investigation

The candidate's manual Risk Analytics error exposed a launch-path gap in the previous verification. Codex reproduced the error from the root v1.3.0 evaluator and compared it with the independently built Phase 25 artifact using distinct ports, served asset names and recorded HTTP responses. The release checks use the isolated candidate and verify current form state against actual request payloads. See [the compatibility matrix](PHASE25R_COMPATIBILITY.md).

### Phase 26

Codex audited rendered option collections, moved generic yield options into shared compatibility utilities, and extracted cancellable schedule-option validation using the existing API. Codex updated regressions and verified the production and published Docker artifacts. Pricing algorithms, runtime security policy and frozen fixtures were preserved.
