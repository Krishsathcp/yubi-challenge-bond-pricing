# Phase 8 Reference Validation

Scope covers fixed-rate, zero-coupon, and simple reset-in-advance FRN contracts. This audit covers the existing pricing, interest-rate analytics, and economic demand interfaces. QuantLib remains test-only. The repository environment did not include a coverage tool, so this report uses a functionality matrix.

**Verdict:** Ready for Phase 9 optimization and comparison. The full run passed 360 tests in 40.03 seconds, including 97 QuantLib cases. The five sample CLI workflow JSON hashes matched their pre-audit values.

## Coverage matrix

| Area | Existing verification | Audit additions | Remaining limits |
| --- | --- | --- | --- |
| Gregorian dates, six day counts, and five calendar rolls | `test_conventions`, `test_calendars`, Hypothesis date invariants, 67 QuantLib convention cases | Reviewed roll direction, exact ICMA partitioning, February rules, and coverage errors | Synthetic calendars cover fixture dates only. Production holiday data must be supplied. |
| Coupon schedules, fixing dates, and cash flows | `test_schedules`, `test_floating_cash_flows`, 12 QuantLib cash-flow cases | Hand checks before, on, and after an early nonfinal payment, plus rolled final entitlement, contiguous obligation ordering, and one principal per sample | One edge stub and one reset per coupon. Ex-coupon, overnight compounding, and reset-in-arrears are unsupported. |
| Market data, curves, and settlement pricing | `test_market_data`, `test_curve_projection`, `test_pricing`, input adversarial tests, 10 prior QuantLib pricing cases | Non-flat linear-zero curve across an ordinary coupon boundary, inexact underflow rejection, and strict malformed-input handling | Curve bootstrapping and undeclared extrapolation are unsupported. |
| Yield, duration, DV01, and scenarios | `test_analytics`, Hypothesis round trips, five QuantLib analytics cases | Full market-to-yield round trips, repricing reconciliation, and replay across all ten samples | Generic time yield, no street-yield solver or mixed-sign unique root. FRN projected coupons are frozen for risk. |
| Economic demand | `test_demand`, Hypothesis scaling and monotonicity, CLI integration, independent mathematical and OLS checks | Same-process hostile-context checks and independent-process replay together with pricing and rate scenarios | Calibrations are observational or synthetic. No causal inference or live order execution. |
| Architecture and data contracts | Static import rules, market and nested model validation, CLI regression suite | Static network and wall-clock checks and direct sample workflow comparisons | Static checks do not prove the absence of all possible dynamic effects. No new runtime or test dependency. |

## Financial and numerical findings

- The implementation preserves its existing adjusted-payment entitlement. Payments strictly after settlement remain eligible. An earned coupon awaiting payment contributes full accrued interest. A paid early coupon is excluded even while its original accrual interval has not ended. The next coupon accrues from its own contractual start. Inactive results exclude all paid obligations. In the early-payment fixture, Dec 30 to Dec 31 has zero 30E/360 time. The future coupon is still included in price, while the solver reports its documented positive-time limitation.
- The reference context previously allowed inexact underflow. The audit reproduced zero coupon amount and an `ACTIVE` zero PV from strictly positive operands below representability. The working context now traps underflow and the financial entry points return the existing typed numerical-domain errors. An exactly representable small positive price remains valid. See [Python Decimal signals](https://docs.python.org/3.12/library/decimal.html#signals).
- The CSV adapter previously accepted an unterminated quoted discount-factor field as a valid number. It now uses strict parsing with typed input errors. Invalid UTF-8 and unrepresentable JSON Decimal exponents also receive typed input errors. Parsing an invalid Decimal exponent no longer depends on an ambient caller trap.
- Existing independent hand fixtures and property checks were retained. Three new QuantLib cases use the same non-flat continuously compounded zero curve and settlement before, on, and after an unadjusted coupon. They compare settlement NPV, clean price, and accrued interest using the existing tolerance of `1e-9 + 1e-12 * abs(reference)`. Generic time-based yield was compared only with equivalent assumptions. See [QuantLib term structures](https://www.quantlib.org/slides/dima-ql-intro-2.pdf#page=92).

## Replay and portfolio integration

The audit tests repeat pricing, analytics, and demand under altered Decimal precision, rounding, and Inexact and Rounded traps. Separate CLI processes use hash seeds 7 and 319 and compare complete ordered JSON bytes for pricing, analytics, and demand. Baseline hashes from before the fixes are compared against the five sample CLI workflows. This qualifies exact replay for the tested Python 3.12 and NumPy environment. QuantLib and other independent implementations are checked within numerical tolerances. The binary64 OLS outputs have no cross-platform bitwise guarantee.

The end-to-end test checks a single principal per bond, 81 eligible cash-flow rows, stable row order, payment eligibility, money and per-100 identities, implied-yield repricing, distinct zero-shock baselines, unchanged coupon amounts and fixings, three compatible demand models, and prices for the seven bonds without a model. Monetary outputs stay in their own currencies.

## Phase 9 comparison baseline

[phase9_pricing.json](../data/reference/phase9_pricing.json) holds ten market prices and nine embedded explicit-yield cases, including early and rolled payments, inactive instruments, a par EOM case, negative yield and non-par redemption, and notionals from `1e-80` through `1e80`. The explicit cases have hand checks in `test_phase8_replay.py`. The sample references are generated by the Decimal engine. QuantLib independently checks matching contract families in the reference suite. The fixture stores decimal strings and selected first and last obligations.

```powershell
uv run --locked python scripts/generate_phase9_reference.py
uv run --locked python scripts/generate_phase9_reference.py --check
```

Compare dates, IDs, currency, status, obligations, counts, and order exactly. Keep the 28-digit Decimal engine as the reference. Candidate binary64 bounds for ordinary cases are:

| Metric | Candidate bound |
| --- | --- |
| Each per-100 price and accrued quote | `1e-9 + 1e-12 * abs(reference_per_100)` |
| Monetary price, accrued interest, and individual PV | `1e-9 + 1e-12 * abs(reference_monetary)` in the bond currency |
| Structural zeros, such as inactive values and zero-coupon accrued coupon interest | Exact zero |

Both quote and monetary checks apply in their respective units. Per-100 errors normalize by notional, including near-zero quotations. Relative errors omit exact-zero references, which must match exactly. These bounds apply unchanged to Phase 9 qualification.

## Phase 9 Results

The frozen fixture check passed all 19 cases. The ten market fixtures used NumPy. The nine explicit-yield cases used Decimal fallback with `EXPLICIT_YIELD_REFERENCE_ONLY` and produced exact agreement with the direct Decimal path. Those cases include inactive instruments, early and rolled payments, negative yields, and extreme notionals. Additional market tests exercise clean-price cancellation, signed FRN coupons, an extreme notional, and empty segments adjacent to active or fallback rows. A separate zero-coupon check with a `1e-400` discount factor used `BINARY64_RANGE` fallback and preserved the positive `1e-397` price exactly. Detailed qualification compares cash-flow records, dates, indices, accrued amounts, and discount factors exactly, and applies the bound to each PV.

| Metric | Frozen market, max absolute / relative | Repeated 100k, max absolute / relative | Heterogeneous 100k, max absolute / relative |
| --- | ---: | ---: | ---: |
| Dirty monetary | 7.135e-12 / 1.107e-16 | 3.696e-11 / 4.348e-16 | 3.822e-11 / 4.546e-16 |
| Clean monetary | 7.135e-12 / 1.108e-16 | 3.696e-11 / 4.348e-16 | 3.822e-11 / 4.552e-16 |
| Monetary accrued | 0 / 0 | 0 / 0 | 0 / 0 |
| Dirty per 100 | 1.133e-14 / 1.107e-16 | 4.454e-14 / 4.348e-16 | 4.785e-14 / 4.546e-16 |
| Clean per 100 | 1.133e-14 / 1.108e-16 | 4.454e-14 / 4.348e-16 | 4.785e-14 / 4.552e-16 |
| Accrued per 100 | 0 / 0 | 0 / 0 | 0 / 0 |
| Detailed payment PV | 1.265e-11 / 2.276e-16 | Compact comparison | Compact comparison |

Absolute and relative maxima can occur on different rows. In the market fixture, the largest absolute monetary error was `SYNTH-INR-LONG-BACK-09`, the largest quote error was `SYNTH-USD-FIXED-ANNUAL-01`, and the largest payment PV error was `SYNTH-INR-FIXED-QTR-03`. In the repeated 100k portfolio, the absolute monetary maxima came from `SYNTH-repeated-065467`, a USD fixed short-front stub. The absolute quote maxima came from `SYNTH-repeated-019729`, a regular EUR fixed bond. In the heterogeneous 100k portfolio, absolute monetary maxima came from `SYNTH-heterogeneous-014631`, a USD monthly ACT/360 fixed bond with a short back stub. Absolute quote maxima came from `SYNTH-heterogeneous-053489`, a EUR quarterly fixed bond with a regular 30E/360 schedule.

All 222,220 positions across the ten timed workloads were compared without sampling and stayed on NumPy. There were no tolerance violations and no pricing failures. The compact comparisons verified ordered IDs, currencies, statuses, eligible counts and exact zero values. A separate detailed comparison covered all 1,000 positions and 8,799 cash flows in the 1,000-bond heterogeneous workload with chunk size 37. It matched obligations, accruals, provenance and discount factors exactly. The largest absolute payment PV error was `1.670e-11` on `SYNTH-heterogeneous-000509`. See [workloads and timings](BENCHMARKS.md#phase-9-hybrid-batch-benchmark).

## Final evaluator verification

The Phase 14C source audit passed 385 backend and 42 frontend tests. The backend total includes the 97 QuantLib cases. All 19 frozen financial fixtures verified. The launcher verifies three live sample valuations against the frozen Decimal values. It does not execute the full regression suite. Browser exports matched the execution report, including all 15 actual/expected CSV pairs across both quote bases and accrued interest. See the [evaluator contract](EVALUATOR_EXECUTION.md).

## Hardened release candidate

The isolated locked suites passed 398 backend and 46 frontend tests, including 97 QuantLib cases. The 19 frozen cases comprise 10 market-price and nine explicit-yield rows. The prospective Docker evaluator exactly matched fixed-rate 102.2346828352815474415585502, zero-coupon 93.32457951387130482381593527 and floating-rate 101.5460445644935116486053222 clean per 100. Equivalent JSON and CSV templates produced identical normalized terms and detailed NumPy batch rows at the same settings. Those binary64 results are distinct from the exact Decimal reference checks.

The browser sweep checked nine dashboard routes plus the summary at 1920, 1440, 1280, 1024, 768 and 390 pixels at 100% zoom. All 60 views fit without page-level horizontal overflow. The controlled browser run also verified automatic recovery after a temporary failure of health requests. Five concurrent small calculation requests returned four successes and one 429. The service remained healthy after input and request-limit checks.

The hardened container also stayed healthy at 0, 1, 5, 10 and 15 minutes with the evaluator tab in the background after the first minute. On return, the browser obtained a new Decimal reference quote matching the fixed-rate fixture exactly. The original intermittent disconnect did not recur, so its cause remains unconfirmed.

## v1.3 verification

The isolated suites passed 413 backend and 46 frontend tests, including 97 QuantLib comparisons. All 19 frozen cases verified unchanged. The inactive replay asserts rejection of a zero target and independently checks INACTIVE for a positive target on the same empty book. The captured informational API examples reflect six iterations instead of 63 and changes of at most 1e-15 in derived analytics values. The replay still compares every captured response exactly outside timing fields. The benchmark compared every candidate row against Decimal without tolerance violations.

### Local Phase 25 compatibility cases

The schedule API regression covers a regular contractual grid, a false LONG_FRONT declaration, a genuine long-front stub, a valid first-coupon date and a first-coupon date before issuance. It also checks the default DTO-only validation path. Frontend unit tests cover Decimal sign at extreme exponents, separation of generic yield conventions from contractual ICMA accrual and manual demand provenance.

The local Phase 25 verification passed 418 Python tests, including 97 QuantLib comparisons and the 19 frozen market and explicit-yield fixtures, plus 51 frontend tests. The full Docker HTTP replay matched the recorded contract. All three evaluator prices matched exactly. The final browser-opening evaluator run took 15.503 seconds of external wall time on Docker 28.5.1. BuildKit reused the base and dependency layers and rebuilt the frontend. An earlier fully cached run took 8.094 seconds with ports 8000, 3000 and 5173 occupied and selected another loopback port. These timings are local Phase 25 observations and are separate from the published performance record.

### Phase 26 contextual filtering

The final candidate passed 418 backend and 53 frontend tests. The financial checks include 97 QuantLib comparisons, 19 frozen fixtures and three exact evaluator prices. The full HTTP replay matched the captured contract. Browser verification exercised 45 accepted risk combinations, 15 blocked risk attempts, sample reset, irregular schedule selection, JSON and CSV imports, all four demand tabs, all nine dashboard pages and 60 viewport checks. Schedule compatibility uses the backend, so calendar and market-data errors still return authoritative guidance.

The candidate evaluator ran in 13.356 seconds of external wall time with cached base and dependency layers and a rebuilt frontend. A separate occupied-port check selected a free loopback port while ports 8000, 3000 and 5173 were occupied. These measurements leave the historical v1.3 financial performance results unchanged.
