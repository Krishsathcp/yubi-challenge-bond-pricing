# Yubi Engineering Campus Challenge

- **Problem 1** — High-Precision Bond Pricing Engine
- **Candidate** — Krishsath C P
- **Institution** — Madras Institute of Technology Campus, Anna University
- **Degree** — B.E. Computer Science and Engineering
- **Register number** — 2023503578
- **GitHub repository URL** — https://github.com/Krishsathcp/yubi-challenge-bond-pricing
- **Evaluated implementation SHA** — `6ed290143fbf8dd4b2cc5af978f4437f9d7a0ce0` (frozen evaluation target). Repository HEAD adds only this metadata. The organizer has not explicitly approved this arrangement.

## 1. Problem Definition

Settlement, rolls, day counts, stubs and fixings change payment amounts and timing. Desks need reproducible, fast repricing. Economic demand elasticity measures how quantity demanded changes with price. Yield sensitivity measures how a bond valuation changes with rates.

## 2. Solution Approach with Use Case

A desk can reconcile accrual on the sample USD bond and inspect observed and projected FRN coupons. The engine supports fixed-rate, zero-coupon and simple reset-in-advance floating-rate bonds. Market pricing uses versioned discount and projection curves with historical fixings. Explicit yields support simple, continuous and periodic compounding. Rolls, EOM and stubs determine eligible flows.

Exact yield and curve scenarios feed compatible demand models. The engine supports constant elasticity, midpoint arc elasticity and log-log demand regression.

## 3. User Interface Design

One evaluator command builds Docker, verifies three frozen valuations, publishes JSON, and opens Demo Summary while the container stays running. Terminal and browser share the run report. A keyboard-dismissible summary separates live and historical evidence over the nine-page dashboard. Batch pricing validates equivalent JSON and CSV templates before valuation.

## 4. System Architecture & Technical Approach

Validated terms and an immutable market snapshot feed the convention, schedule and cash-flow modules. Dirty value sums eligible cash flows times payment-date discount factors divided by the settlement factor. The reference uses an isolated 28-digit Decimal context. The hybrid path shares contractual preparation and caches schedules, discount factors, and historical fixings and projected rates within each request. It reduces qualified cash-flow segments with NumPy binary64 and reports a Decimal fallback for unsafe cases. Analytics and demand consume engine results. FastAPI preserves financial values as decimal strings for React. QuantLib 1.44 is an independent test oracle.

## 5. Invariants, Concurrency & Edge Conditions

Clean price equals dirty price minus accrued interest within each quote basis. Only payments strictly after settlement enter present value. Principal is represented once as a separate obligation. Batch results preserve input order and duplicate positions. Strict parsing, snapshot checks and typed errors support replay. Decimal context isolation and inexact-underflow traps protect positive amounts from silently becoming zero. Negative rates are supported within valid compounding domains. Request-local caches isolate snapshot state. Each worker admits four calculations.

## 6. Empirical Benchmarks & Performance Metrics

Equivalent compact Python-engine market pricing at 100,000 positions per workload on Windows 11, Ryzen 7 7840HS, Python 3.12.16 and NumPy 2.5.5. Single worker, 1,000-position chunks, three hybrid trials and one Decimal trial. Timings exclude parsing and serialization.

| Synthetic portfolio | Decimal median (s) | Hybrid median (s) | Speedup | Positions/s |
| --- | ---: | ---: | ---: | ---: |
| Repeated templates | 66.496516 | 16.393762 | 4.06× | 6,100 |
| Heterogeneous terms | 106.018101 | 54.433029 | 1.95× | 1,837 |

Across 222,220 comparisons, zero violations were observed against the metric-specific bound of 1e−9 + 1e−12 × abs(reference). Structural zeros matched exactly. Verification passed 444 automated tests, including 97 QuantLib cases, and checked 19 frozen fixtures. Each launch checks three sample valuations.

The hardened evaluator completed in 44.041496 s end to end against 180 s. Earlier fresh BuildKit execution took 56.838 s with host uv, Python and the bootstrap image available. See [benchmarks](docs/BENCHMARKS.md).

## 7. Trade-Off Analysis & Scalability Limits

Market data and calendars are synthetic. Generic time-based yield covers the supported instruments. Street-yield conventions, ex-coupon handling and unique YTM for mixed-sign cash flows are outside scope. FRN risk holds projected coupons fixed. Demand estimates describe associations. Unsafe valuations fall back to Decimal. The loopback API bounds request work and runs with a read-only container filesystem. Spreadsheet exports neutralize formula-like text. At 10× scale, schedule preparation and retained results would dominate heterogeneous workloads. Proposed scaling uses bounded streaming batches and process workers with immutable snapshots and ordered reassembly.

## 8. AI Assistance Audit Log

ChatGPT assisted with project coordination. Antigravity scaffolded the project and backend, Codex audited and implemented engine and integration work, and OpenCode built the dashboard. In the AI-assisted API, middleware cached parsed Decimal JSON on a different request object from the one FastAPI validated. The audit sent an unquoted face value with 21 fractional digits and checked exact preservation, covering a gap in the original string-only test. Parsing now occurs on the route request FastAPI reads. The regression `test_wire_decimal_tokens_and_duplicate_keys` checks precision and duplicate-key rejection. See the [AI audit](docs/AI_AUDIT_LOG.md).
