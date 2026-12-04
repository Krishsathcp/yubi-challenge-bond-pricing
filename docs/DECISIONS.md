# Architectural Decisions Log (`DECISIONS.md`)

This log records key architectural decisions, trade-offs, and rationale for `yubi-challenge-bond-pricing`.

## Phase 9 Hybrid Batch Decisions

- Profile parsing, preparation, pricing, and formatting separately. Optimize repeated contractual and market calculations before interpreting the PV kernel's timing.
- Use bounded per-request caches and ordered flattened float64 segments for market PV accumulation. Keep Decimal obligations, accrued interest, and explicit-yield pricing.
- Preserve exact structural outputs, expose every execution path and fallback cause, and keep compact end-to-end timing separate from detailed serialization.

## Phase 8 Reference Baseline

- Trap inexact Decimal underflow instead of degrading a positive contractual amount or price to zero.
- Use deterministic Decimal fixture regeneration and test exact structural replay. Use metric-specific tolerances for independent numerical comparisons and later binary64 qualification. See the [validation report](VALIDATION_REPORT.md).

## Phase 7 Demand Decisions

- Attach demand scope to one explicitly homogeneous series. Keep provenance and assumptions independent of the pricing snapshot.
- Use Decimal for modeled demand and scenarios, and centered binary64 OLS for statistical calibration. Label direct fitted predictions as geometric-scale and report classical coefficient standard errors only above the numerical floor.
- Pass exact clean prices into demand models. Retain the fair-value result unchanged and report missing models explicitly.

## Phase 6 Analytics Decisions

- Solve the generic time-based yield model with a bracketed Decimal solver. Require nonnegative eligible flows, at least one positive payment, and positive times for a unique yield.
- Build one frozen yield cash-flow book per instrument. Derive risk directly from the same yield discount function and report central and analytical DV01 separately.
- Use representation-independent continuous zero-rate shocks with ACT/365F. Hold FRN coupon amounts fixed and report the resulting risk as discount-only.

## Phase 5 Pricing Decisions

- Use settlement-relative discount factors and compute the fixed-income quote from settlement-eligible obligations. Keep index projection and currency discounting separate.
- Define accrued interest as coupon interest earned through settlement on obligations still payable after settlement. Keep the accrual cut on unadjusted dates and apply entitlement using adjusted payment dates.
- Use the existing 28-digit reference arithmetic throughout the pipeline and reject unsupported working precision. Preserve full calculation values in JSON and reconcile rounded text quotations by deriving displayed clean from displayed dirty and accrued.

## Phase 4 Schedule and Curve Decisions

- Generate unadjusted coupon boundaries from a single stable roll anchor. Infer one edge stub from the grid and require any explicit coupon dates to agree with it. Preserve notional reference boundaries for ICMA.
- Keep adjusted payments, adjusted reset dates, contractual accrual dates, and settlement entitlement separate. Filter paid obligations before resolving rates. Preserve coincident cash flows as distinct records.
- Use snapshot as-of dates for observations. Prefer supplied same-day fixings and mark a same-day projection as `PROJECTED` when the observation is absent. Bind each projected index to an explicit quotation basis and curve.
- Evaluate discount factors and zero quotes under defined interpolation and compounding combinations. Restrict direct period quotes to their declared tenor. Refer to [Financial Mathematics](FINANCIAL_MATH.md#10-implemented-schedules-and-cash-flows) for limits.

## Phase 3 Convention Decisions

- Adopt ordered date-only intervals and a fully specified 28-digit Decimal context. Combine exact rational day-count contributions before Decimal conversion to avoid intermediate rounding.
- Require Phase 4 to supply explicit unadjusted ICMA reference periods and coupon frequency. Keep adjusted payment dates separate and roll each contractual offset directly from its anchor.
- Use immutable, explicitly named calendars with declared coverage. Provide only synthetic currency examples and an opt-in weekends-only calendar. Exhausted coverage is a typed failure.
- Use `30U/360` with the February rules controlled by `end_of_month`. Compare the enabled mode to QuantLib USA and the disabled mode to QuantLib Bond Basis for equivalent day counts. Record naming and variant details in [Financial Mathematics](FINANCIAL_MATH.md#9-implemented-market-conventions).

---

## ADR-001: Modular Monolith Architecture

- **Status:** Accepted (Phase 1)
- **Decision:** Structure the application as a single-repository modular monolith under `src/bond_engine/` with strict acyclic package boundaries (`models`, `market_data`, `conventions`, `calendars`, `schedules`, `pricing`, `analytics`, `demand`, `batch`, `api`).
- **Rationale:** The challenge demands deterministic, high-throughput single-node pricing (100k bonds in <3 minutes) and clean auditability. Introducing PostgreSQL, Redis, Kubernetes, or microservices adds operational overhead, non-determinism, and network serialization latency with zero quantitative benefit.
- **Boundary Rule:** Core domain/pricing modules must never import `bond_engine.api`, `fastapi`, or frontend code.

## ADR-002: Dual-Precision Numerical Architecture (`Decimal` + `NumPy`)

- **Status:** Accepted (Phase 1)
- **Decision:** Implement a high-precision `decimal.Decimal` reference engine with an explicit local context alongside a `numpy.float64` vectorized batch engine cross-checked against the `Decimal` path.
- **Rationale:** Single-bond institutional accounting (accrued interest, odd stubs, YTM verification) benefits from arbitrary-precision decimal arithmetic free of IEEE-754 binary representation drift, while 100,000-bond batch throughput requires contiguous vectorized NumPy kernels.
- **Trade-off:** Maintaining two execution paths requires automated equivalence tests (`tests/invariants/` and `tests/reference/`) to guarantee bounded numerical agreement.

## ADR-003: QuantLib as Independent Oracle Only

- **Status:** Accepted (Phase 1)
- **Decision:** Isolate `QuantLib` to the `reference` dependency group and `tests/reference/` validation suites; prohibit importing `QuantLib` inside `src/bond_engine/`.
- **Rationale:** Wrapping QuantLib as the primary engine defeats the engineering goal of owning the schedule, convention, and pricing math, and limits custom NumPy batch vectorization. Using QuantLib solely as an independent external oracle strengthens correctness verification (35% evaluation weight).

## ADR-004: Explicit Dates, Immutable Inputs, and Offline Market Snapshots

- **Status:** Accepted (Phase 1)
- **Decision:** Prohibit implicit system clocks (`date.today()`, `datetime.now()`) and live network calls inside pricing logic. Require explicit `valuation_date`, `settlement_date`, and immutable versioned `MarketSnapshot` inputs.
- **Rationale:** Explicit inputs support audit replay under the runtime and numerical agreement criteria defined in the architecture.

## ADR-005: Dependency Isolation with `uv`, `src/` Layout, and PEP 735 Groups

- **Status:** Accepted (Phase 1)
- **Decision:** Use `hatchling` with `src/bond_engine`, pin direct dependency versions in `pyproject.toml`, commit `uv.lock`, and separate runtime dependencies (`pydantic`, `numpy`, `fastapi`) from `dev` (`pytest`, `hypothesis`, `ruff`) and `reference` (`quantlib`) dependency groups.
- **Rationale:** Prevents accidental import of uninstalled source trees, keeps production Docker images lean when excluding dev/reference tools if desired, and guarantees reproducible environments across Windows development and Linux containers.

## ADR-006: Standard Library `argparse` for Phase 1 CLI

- **Status:** Accepted (Phase 1)
- **Decision:** Build `bond_engine.cli` with Python's standard `argparse` rather than adding Click/Typer dependencies in Phase 1.
- **Rationale:** Minimizes runtime dependency surface while supporting `--help`, `--version`, `doctor`, and `doctor --json` cleanly with deterministic exit codes.

---

## ADR-007: Discriminated `BondSpec` Union and Strict `Decimal` Parsing (No Binary `float`)

- **Status:** Accepted (Phase 2)
- **Decision:** Model `BondSpec` as a Pydantic v2 discriminated union (`FixedRateBond | ZeroCouponBond | FloatingRateBond`) keyed on `bond_type`, reject Python `float` values in `FiniteDecimal` fields, and parse JSON numeric literals via `json.loads(..., parse_float=Decimal, parse_constant=_reject_json_constant)`.
- **Rationale:** Prevents IEEE-754 binary float precision drift on rates and notionals, rejects non-standard JSON `NaN`/`Infinity` tokens at parse time, and enforces bond-type-specific contractual invariants cleanly without deep inheritance.

## ADR-008: Deep Immutability via `tuple` and `MappingProxyType`

- **Status:** Accepted (Phase 2)
- **Decision:** Store nested collections (`nodes`, `discount_curves`, `projection_curves`, `fixings`, `demand_datasets`, `observations`) as `tuple`s inside frozen Pydantic models, and expose internal lookup indices in `MarketDataStore` and `BondEngineError.context` via `MappingProxyType`.
- **Rationale:** `frozen=True` on a Pydantic model only prevents attribute reassignment, not in-place mutation of nested `list` or `dict` fields. Using `tuple` and `MappingProxyType` guarantees true immutability.

## ADR-009: Strict No-Fallback `MarketDataStore` Lookup Semantics

- **Status:** Accepted (Phase 2)
- **Decision:** Prohibit cross-currency discount curve substitution, reject future fixing lookups (`fixing_date > as_of_date`) with `InvalidDateRangeError`, and raise `MissingHistoricalFixingError` instead of substituting projected forward rates.
- **Rationale:** Silent fallbacks mask configuration bugs and produce plausible-looking but financially invalid valuations.

## v1.3 performance decisions

Retain Python and Decimal for authoritative yields. Safeguard the analytical Newton step with a sign-changing bracket and retain bisection. Keep compact fixed-rate and zero-coupon preparation request-local, and reuse only schedule-derived metadata. Keep floating-rate projection and detailed materialization on the existing general path.
