# Domain & Input Schema Specification

> **Implementation status:** Phase 7 complete. Independent demand inputs supplement the existing term-sheet and market snapshot schemas.

---

## 1. Supported Bond Types (`BondSpec`)

`BondSpec` is a Pydantic v2 discriminated union keyed on `bond_type`:

| `bond_type` | Model Class | Required Coupon / Reset Fields |
| --- | --- | --- |
| `FIXED_RATE` | `FixedRateBond` | `coupon_rate` (`>= 0`), `coupon_frequency` (`ANNUAL`, `SEMIANNUAL`, `QUARTERLY`, `MONTHLY`) |
| `ZERO_COUPON` | `ZeroCouponBond` | `coupon_frequency = "ZERO"`, `stub_convention = "NONE"`, no coupon dates |
| `FLOATING_RATE` | `FloatingRateBond` | `coupon_frequency`, `reference_index`, `spread`, `reset_frequency`, `fixing_lag`, `fixing_calendar_id`, `reset_convention`, optional `floor_rate` / `cap_rate` |

### Shared Contractual Fields (`BaseBond`)

- `bond_id`: Non-empty string identifier.
- `currency`: 3-letter uppercase ISO-4217 code (e.g., `"USD"`, `"INR"`, `"EUR"`).
- `face_value`: Strictly positive finite `Decimal` monetary notional.
- `redemption_factor`: Strictly positive finite `Decimal` multiplier on `face_value` (default `"1"`). `redemption_amount = face_value * redemption_factor` uses the explicit 28-digit half-even working context.
- `issue_date`, `maturity_date`: Strict ISO-8601 `YYYY-MM-DD` dates with `issue_date < maturity_date`.
- `dated_date` (optional): `issue_date <= dated_date < maturity_date`.
- `first_coupon_date`, `penultimate_coupon_date` (optional): Both must follow the accrual anchor (`dated_date` or `issue_date`). The first coupon may be at maturity. The penultimate coupon must precede maturity. Both dates must match the grid implied by the accrual anchor, contractual maturity, frequency, and declared stub.
- `day_count`: `ACT/360`, `ACT/365F`, `ACT/ACT ISDA`, `ACT/ACT ICMA`, `30U/360`, `30E/360`.
- `business_day`: `UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`, `MODIFIED_PRECEDING`.
- `calendar_id`: Non-empty contractual identifier. Bundled examples use `SYNTH_USD`, `SYNTH_INR`, and `SYNTH_EUR`. The built-in registry also provides `WEEKENDS_ONLY`. Contract validation accepts custom identifiers, which must be resolved with supplied calendars before use. Built-in lookup rejects unknown IDs.
- `settlement_lag`: Non-negative integer (`>= 0`).
- `end_of_month`: Boolean (default `false`). For `30U/360`, it enables the February rules as well as specifying the contractual month-end roll policy for schedule generation.
- `stub_convention`: `NONE`, `SHORT_FRONT`, `LONG_FRONT`, `SHORT_BACK`, `LONG_BACK`.
- FRNs require matching periodic `reset_frequency` and `coupon_frequency` for the supported one-reset-per-coupon model.

---

## 2. Rate, Price, and Monetary Units

- **Rates & Spreads:** Annualized decimal fractions (`"0.08"` = 8% coupon rate; `"0.015"` = 150 bps FRN spread). Negative spreads and negative market yields are permitted; non-finite (`NaN`, `Infinity`) and binary Python `float` inputs are rejected.
- **Face Value & Redemption:** Monetary amounts in `bond.currency`.
- **Quoted Basis (`ValuationContext.price_quote_basis`):** `"PER_100"` (clean/dirty price quoted per 100 face value) or `"TOTAL_MONETARY"` (full monetary value scaled to `face_value`).

---

## 3. Valuation Context (`ValuationContext`)

- `valuation_date` (`YYYY-MM-DD`, required; never defaults to `date.today()`).
- `settlement_date` (`YYYY-MM-DD`, required; must satisfy `settlement_date >= valuation_date`). The lag-based settlement helper is available separately and leaves this explicit date in force.
- `snapshot_id` (non-empty string), optional `snapshot_version` (checked against snapshot `schema_version` under the existing schema). `MarketDataStore.validate_context` checks the ID, the version when supplied, and `as_of_date <= valuation_date`. An earlier snapshot is allowed.
- `yield_compounding` (`SIMPLE`, `PERIODIC`, `CONTINUOUS`), optional `yield_day_count`.
- `rounding_policy` defaults to 28 working digits. Pricing rejects other working precisions because the underlying pipeline uses 28 digits. Text pricing uses `price_decimal_places` for per-100 quotes or `amount_decimal_places` for monetary values and honors `rounding_mode`. JSON retains working values.

---

## 4. Market Snapshot & Curve Representation (`MarketSnapshot`)

All nested collections (`discount_curves`, `projection_curves`, `fixings`, `nodes`) are stored as immutable `tuple`s inside frozen Pydantic models.

- **Snapshot metadata:** `snapshot_id`, `schema_version`, `as_of_date`, `provenance`.
- **Curves (`InterestRateCurve`):**
  - Unique `curve_id`, 3-letter `currency`, `as_of_date` matching the snapshot, `value_type` (`DISCOUNT_FACTOR`, `ZERO_RATE`, `FORWARD_RATE`), `day_count`, `compounding`, `interpolation`, `extrapolation`, and strictly increasing `nodes` (`node_date >= as_of_date`, no duplicates).
  - `DISCOUNT_FACTOR` curves require strictly positive node values (`> 0`) and exact `1` at `as_of_date` if anchored on `as_of_date`. Increasing discount factors (`> 1`) are allowed to support negative-yield scenarios.
  - Discount curve entries require discount factors or zero rates. Periodic zero-rate curves require `compounding_frequency` (positive periods per year) when converted to discount factors. A direct period forward quote requires `forward_tenor_months` (positive calendar months), simple compounding, step interpolation, and no extrapolation.
  - Each `ProjectionCurveBinding` used to forecast a rate must declare `index_day_count` (`ACT/360`, `ACT/365F`, or `ACT/ACT ISDA`). Projection lookup enforces bond currency in cash-flow generation. The optional fields preserve the ability to load older snapshots, and evaluation rejects ambiguous inputs when the fields are required.
- **Historical Fixings (`FixingObservation`):**
  - Keyed by `(index_name, fixing_date)`.
  - `fixing_date <= snapshot.as_of_date` is enforced (future observations cannot be stored as known historical fixings).
  - Duplicate `(index_name, fixing_date)` entries are rejected.
  - `MarketDataStore.get_fixing()` never substitutes projected forward rates for missing historical fixings.

---

## 5. Input Formats (JSON & CSV)

- **JSON:** Fractional numeric literals are parsed directly as `Decimal`. Nonfinite literals and duplicate keys anywhere in the document raise `InputParsingError`.
  - `bonds.json`: JSON array `[...]` or envelope `{"schema_version": ..., "provenance": ..., "bonds": [...]}`.
  - `market_snapshot.json`: `MarketSnapshot` object.
  - `valuation_context.json`: `ValuationContext` object.
- **CSV:** Parsed via `csv.DictReader` (UTF-8, locale-independent) preserving input row order. Unknown columns, missing required columns, and jagged rows raise `InputParsingError` with file, row number, and field context.

---

## 6. Unsupported Features

- Callable, putable, convertible, inflation-linked, and amortizing schedules.
- Unspecified official Indian G-Sec market presets (deferred until verified against primary rules).
- Curve bootstrapping, reset-in-arrears, averaging, overnight compounding, ex-coupon entitlement, street yields, projection-curve shocks, and causal demand inference.

## Demand Series and Model Inputs

`demand_observations.json` is an array of series. Each `scope` declares `bond_id`, `currency`, `price_basis` (`CLEAN_PER_100` or `CLEAN_MONETARY`), `quantity_unit` (`BOND_UNITS` or `FACE_NOTIONAL`), `investor_segment`, `regime`, `source_type`, and unique `source_id`. Each observation carries `observation_id`, `observation_date`, `price`, and `quantity`. IDs and date-price-quantity triples are unique inside a series. Metadata is shared by the series. Row-level overrides, duplicate JSON keys, and future observations at an explicit as-of cut are rejected.

`demand_models.json` is an array of supplied constant-elasticity parameters with the same scope and `baseline_price`, `baseline_quantity`, `elasticity`, and optional `effective_date`. A portfolio may select one model or calibration series per bond. Market snapshots and ordinary valuation do not require a demand input.

The sample series use fictional June 2026 observations. The exact inelastic series uses $84000/\sqrt{P}$ and the exact elastic series uses $64000000/P^2$. The approximately unit-elastic series uses deliberately perturbed $1000000/P$ values stored explicitly in the fixture. No random generator or real investor data is used. The assumed fixed model and synthetic FRN model provide separate demonstration parameters.

## Batch Pricing Contract

`price_batch` accepts an iterable of immutable bond specifications, a valuation context, and one market store for market-curve pricing. It preserves positional identity, including duplicate bond IDs. An empty valid request returns an empty tuple. Shared context or snapshot validation failures reject the request. Position failures follow `fail-fast` or `collect-errors`. Failure rows report a typed cause and no price.

The modes are `reference`, `optimized`, and `auto`. The latter two qualify market prices for float64 and report Decimal fallback with a reason. Explicit Decimal yields can be supplied via `annual_yield` or CLI `--yield`, with explicit periodic frequency where required. Compact output retains both quote bases. `include_details` adds ordered obligations, discount ratios, contributions, and accruals. CLI Decimal fields are strings.

## Analytics Inputs and Outputs

`YieldRequest` accepts a finite Decimal target, `PER_100` or `TOTAL_MONETARY` quote basis, `CLEAN` or `DIRTY` price type, and optional bracket and bisection limits. The context supplies yield day count and compounding, and periodic requests also supply an integer frequency. CLI overrides use `--yield-day-count` and `--yield-compounding`.

The analytics response carries the market base price, solver status, residual per 100, scenario rows, and nullable metrics with diagnostics. Shocks are ordered finite Decimal basis points. JSON amounts and rates are Decimal strings. Solver and scenario failures are visible in the response and yield a nonzero exit code. Invalid file or configuration inputs fail the command before a partial portfolio response is emitted.

---

## 7. Example

See synthetic sample files in `data/sample/`:
- [bonds.json](../data/sample/bonds.json)
- [bonds.csv](../data/sample/bonds.csv)
- [market_snapshot.json](../data/sample/market_snapshot.json)
- [valuation_context.json](../data/sample/valuation_context.json)
- [fixings.csv](../data/sample/fixings.csv)
