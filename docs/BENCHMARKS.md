# Benchmarks & Performance Plan

Decimal pricing, analytics, demand, and hybrid market batch measurements appear below.

Docker image build and diagnostic CLI startup timings are recorded in [Development Status](DEVELOPMENT_STATUS.md#docker-verification-2026-12-04).

---

## Target Performance Envelope

- **Batch scale:** Phase 9 measures 100,000 bonds through schedule and cash-flow evaluation, clean and dirty prices, and accrued interest. Yield, risk and demand retain separate workflows and timings.
- **End-to-end demonstration budget:** Complete project demonstration run within 3 minutes (`180s`).

## Phase 5 Decimal Reference Baseline

Measured on Windows 11 build 26300 x86-64 with CPython 3.12.16, Pydantic 2.14.4, and an AMD Ryzen 7 7840HS. The process saw 16 logical processors. The benchmark ran single-threaded. It used the 10 synthetic sample bonds, 5 untimed warm-ups, and 31 timed repetitions.

| Statistic | Elapsed time for 10 bonds |
| --- | ---: |
| Median | 8.481 ms |
| Minimum | 6.273 ms |
| Maximum | 13.284 ms |

Timed work includes schedule generation, cash-flow generation, curve evaluation, accrued interest, and construction of detailed in-memory results. File parsing, store construction, and serialization are outside the timed interval.

## Phase 6 Decimal Analytics Baseline

Measured on Windows 11 build 26300 x86-64 with CPython 3.12.16, Pydantic 2.14.4, and an AMD Ryzen 7 7840HS with 16 logical processors visible. The benchmark ran single-threaded on all ten sample bonds at ACT/365F with semiannual periodic yield. It used 3 untimed warm-ups and 21 timed repetitions. Parsing, market pricing, schedule generation, frozen cash-flow preparation, and serialization were outside the timed intervals.

| Stage for all ten bonds | Median | Minimum | Maximum |
| --- | ---: | ---: | ---: |
| Implied-yield solving | 248.223 ms | 240.238 ms | 270.006 ms |
| Analytical duration, convexity, and yield DV01 | 11.595 ms | 10.073 ms | 14.247 ms |
| 180 yield and discount-only scenario rows, with curve PV01 | 39.186 ms | 36.244 ms | 43.142 ms |

Bisection iterations were 63/63/68 minimum/median/maximum. Bracket trials were 1/4/4. Scenario rows include a zero shock for each bond and mode.

## Phase 7 Demand Baseline

Measured on Windows 11 build 26300 x86-64, CPython 3.12.16, NumPy 2.5.5, and AMD Ryzen 7 7840HS (16 logical processors visible). Each workload used 3 untimed warm-ups and 21 timed repetitions. File parsing and serialization were excluded.

| Workload | Median | Minimum | Maximum |
| --- | ---: | ---: | ---: |
| Standalone constant model, 1,000 ordered price scenarios | 75.067 ms | 69.787 ms | 78.543 ms |
| Standalone OLS fit on six noisy synthetic observations | 0.433 ms | 0.275 ms | 0.818 ms |
| Integrated 10-bond pricing and 45 demand scenario rows | 48.248 ms | 43.859 ms | 69.648 ms |

The integrated run includes pricing, yield solving for three configured bonds, and 27 price and 18 rate-driven demand rows. The integrated workload reuses a pre-fitted model. These workloads do not measure the 100,000-bond target.

## Phase 9 Decimal Profile Before Optimization

`cProfile` recorded 200 repetitions for each representative instrument. Each repetition reloaded the ten sample terms, snapshot, and context, priced one bond with details, and encoded the result as JSON. The following cumulative seconds overlap when calls nest. Reference `price` self time includes Decimal PV multiplication and accumulation, result construction and other loop overhead. The profile did not separate those operations. `asdict` includes result-to-dictionary construction for serialization. Coupon products include their Decimal arithmetic and context setup.

| Stage (seconds per 200 runs) | Fixed | Zero | FRN |
| --- | ---: | ---: | ---: |
| Full profile | 0.8113 | 0.5520 | 1.3141 |
| Pydantic adapter validation | 0.0874 | 0.0876 | 0.0911 |
| Pricing | 0.1548 | 0.0617 | 0.4282 |
| Pricing self time | 0.0076 | 0.0054 | 0.0106 |
| Schedule generation | 0.0663 | 0.0025 | 0.1280 |
| Calendar adjustment | 0.0058 | 0.0011 | 0.0227 |
| Cash-flow generation | 0.0850 | 0.0070 | 0.2859 |
| FRN projection | 0 | 0 | 0.1111 |
| Discount evaluation, including calls from projection | 0.0474 | 0.0437 | 0.2103 |
| Decimal coupon products | 0.0116 | 0 | 0.0228 |
| Accrued interest | 0.0077 | 0.0002 | 0.0060 |
| Detail conversion and JSON encoding | 0.2031 | 0.0559 | 0.4406 |

Schedule and curve reuse address the measured reference bottlenecks. Compact output limits result construction when an audit trail is unnecessary. The NumPy kernel handles PV multiplication and reduction.

## Phase 9 Hybrid Batch Benchmark

Measured in the working tree with no Git `HEAD`, on Windows 11 build 26300 x86-64, AMD Ryzen 7 7840HS (16 visible logical processors), CPython 3.12.16, Pydantic 2.14.4 and NumPy 2.5.5. NumPy ships with OpenBLAS 0.3.34.237.2. The benchmark uses a single pricing worker and an elementwise and segmented kernel with no BLAS matrix operations.

Both deterministic generators use the same synthetic snapshot and the same repeating mix of seven fixed-rate, one zero-coupon, and two floating-rate positions per ten, across USD, INR, and EUR. Both vary face amounts from 1,000 through just under 100,000 currency units and fixed coupons from 1% through 7.49%. The repeated workload has ten fixed contractual signatures. The heterogeneous workload varies fixed-rate issue dates, frequencies from monthly through annual, six day counts, EOM, regular and short/long back-stub schedules, and maturity. It varies zero maturity and FRN tenor while preserving the initial fixing periods. There is no RNG. Identifiers are unique. Cash-flow totals count only eligible obligations.

Both timing columns cover market pricing from validated input objects to equivalent compact results. The NumPy timings include instrumentation, per-request cache initialization, schedule and cash-flow preparation, fallbacks if any, and materialization. Input generation, sample parsing, serialization, accuracy comparison, yield, risk, and demand are outside those timings. Chunk size was 1,000. For 10 and 100 bonds each mode used 3 warm-ups and 9 trials. For 1,000 each used 2 and 5. For 10,000 the hybrid used 2 and 5, and Decimal used 1 and 3. For 100,000 the hybrid used 1 and 3, and Decimal used one timed trial with no untimed warm-up due to its cost. A single trial has identical median, minimum, and maximum.

| Family | Bonds | Cash flows | Unique schedule signatures | Decimal s median [min–max] | Hybrid s median [min–max] | Speedup | Bonds/s | Flows/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeated | 10 | 81 | 10 | 0.007445 [0.005738–0.009385] | 0.007212 [0.006110–0.008146] | 1.03× | 1,387 | 11,232 |
| Repeated | 100 | 810 | 10 | 0.064880 [0.062016–0.072869] | 0.017755 [0.015633–0.020967] | 3.65× | 5,632 | 45,622 |
| Repeated | 1,000 | 8,100 | 10 | 0.649591 [0.629864–0.677135] | 0.130450 [0.118567–0.153963] | 4.98× | 7,666 | 62,093 |
| Repeated | 10,000 | 81,000 | 10 | 6.620142 [6.518719–6.694586] | 1.425360 [1.242174–1.500910] | 4.64× | 7,016 | 56,828 |
| Repeated | 100,000 | 810,000 | 10 | 66.496516 [66.496516–66.496516] | 16.393762 [15.962081–16.754646] | 4.06× | 6,100 | 49,409 |
| Heterogeneous | 10 | 49 | 10 | 0.004782 [0.003925–0.007005] | 0.004483 [0.003841–0.004792] | 1.07× | 2,231 | 10,930 |
| Heterogeneous | 100 | 596 | 100 | 0.053655 [0.048896–0.059372] | 0.046614 [0.041191–0.057911] | 1.15× | 2,145 | 12,786 |
| Heterogeneous | 1,000 | 8,799 | 828 | 0.719849 [0.698572–0.756969] | 0.420550 [0.403395–0.471841] | 1.71× | 2,378 | 20,923 |
| Heterogeneous | 10,000 | 131,872 | 8,028 | 10.619053 [10.450693–10.766300] | 5.172208 [5.091096–5.281744] | 2.05× | 1,933 | 25,496 |
| Heterogeneous | 100,000 | 1,368,959 | 69,999 | 106.018101 [106.018101–106.018101] | 54.433029 [50.553682–57.256029] | 1.95× | 1,837 | 25,149 |

All 222,220 positions across the ten workloads used the NumPy path and were compared in order to Decimal. They had zero fallback rows, pricing errors, or tolerance violations. The measured workloads contain ordinary synthetic terms. Boundary and explicit-yield coverage are recorded in the [validation report](VALIDATION_REPORT.md#phase-9-comparison-baseline).

| Stage at 100,000 | Repeated | Heterogeneous |
| --- | ---: | ---: |
| Input generation, single pass | 1,871.900 ms | 2,372.653 ms |
| Parsing ten templates, context, and snapshot, once per process | 2.913 ms | 2.624 ms |
| Financial preparation, median | 15,014.727 ms | 51,072.371 ms |
| Array construction, PV multiplication and reduction, median | 241.625 ms | 353.649 ms |
| Result materialization, median | 1,076.780 ms | 2,925.667 ms |
| Compact JSON conversion and encoding, single pass | 2,773.058 ms | 2,522.005 ms |
| Compact JSON size | 62,557,717 bytes | 62,777,154 bytes |
| First chunk with empty caches, median | 143.855 ms | 410.074 ms |
| Mean per subsequent chunk, from median warm total divided by 99 | 163.481 ms | 544.865 ms |

Phase medians are computed independently. The kernel has no separately timed equivalent Decimal kernel, so only end-to-end speedup is reported. NumPy arithmetic accounts for less than 2% of either measured median. The first 1,000 heterogeneous positions differ in shape from later positions, so the cold versus warm comparison describes the observed chunks rather than a controlled cache ablation. Later warm chunks still incur misses and allocation costs.

| Cache at 100,000 | Repeated hits / misses | Repeated hit rate | Heterogeneous hits / misses | Heterogeneous hit rate |
| --- | ---: | ---: | ---: | ---: |
| Schedule | 99,990 / 10 | 99.99% | 19,972 / 80,028 | 19.97% |
| Discount factor | 909,936 / 64 | 99.99% | 1,463,895 / 5,064 | 99.66% |
| Fixing or projection | 189,981 / 19 | 99.99% | 199,927 / 33 | 99.98% |

The repeated caches retained 10 schedules, 64 discount factors and 19 rates. Heterogeneous caches retained 2,048 schedules, 5,064 discount factors and 33 rates. Each JSON benchmark record includes the corresponding counts and misses at its own size.

### Memory and chunk size

Each measurement below came from a fresh Windows process. `GetProcessMemoryInfo` reported the working set and its lifetime peak after imports and sample parsing, after generating validated inputs, and after pricing while inputs and compact outputs were retained. Output JSON serialization was outside these measurements.

| At 100,000 positions (MiB) | Repeated | Heterogeneous |
| --- | ---: | ---: |
| Baseline working set | 41.14 | 41.07 |
| Working set with validated inputs | 230.92 | 237.95 |
| Working set with inputs and compact results | 327.15 | 358.85 |
| Process lifetime peak working set | 327.15 | 358.85 |
| Input tuple, model headers and dictionaries, shallow | 58.90 | 58.90 |
| Output tuple, rows and price records, shallow | 22.13 | 22.13 |
| Cache containers with immediate keys and values, shallow | 0.02 | 1.84 |
| Modeled per-chunk NumPy array payload upper bound | 0.20 | 0.44 |

Shallow totals exclude referenced Decimals, strings, nested coupon schedules, and other pointees. The kernel payload estimate covers the current chunk's arrays and offsets. It excludes Python staging lists, prior chunk arrays still live during replacement, and allocator overhead. Live prepared obligations and their transitive object graph were not isolated from process working set. The memory-only pricing times were 16.011 s repeated and 60.425 s heterogeneous. They are individual observations from the memory runs.

| Heterogeneous chunk size, 10,000 positions | Pricing, single run | Process peak MiB | Per-chunk array payload bound MiB |
| --- | ---: | ---: | ---: |
| 1,000 | 4.611 s | 99.00 | 0.40 |
| 5,000 | 5.183 s | 137.55 | 1.60 |
| 10,000 | 5.332 s | 192.21 | 3.17 |

The 1,000 default had the lowest working set and elapsed time in this sweep. Chunk staging scales with eligible cash flows in a single chunk plus the bounded caches. Compact results retain O(N) rows. Detailed results also retain O(total eligible cash flows) obligation and PV rows.

### Reproduction

```powershell
uv run --locked python benchmarks/profile_batch_baseline.py
uv run --locked python benchmarks/batch_pricing.py --family repeated --sizes 10 100 1000 10000 100000 --chunk-size 1000 --serialize
uv run --locked python benchmarks/batch_pricing.py --family heterogeneous --sizes 10 100 1000 10000 100000 --chunk-size 1000 --serialize
uv run --locked python benchmarks/batch_pricing.py --family repeated --sizes 100000 --chunk-size 1000 --memory-only
uv run --locked python benchmarks/batch_pricing.py --family heterogeneous --sizes 100000 --chunk-size 1000 --memory-only
foreach ($chunk in 1000, 5000, 10000) {
    uv run --locked python benchmarks/batch_pricing.py --family heterogeneous --sizes 10000 --chunk-size $chunk --memory-only
}
```

## Phase 11 deployment measurements

These wall-clock measurements describe deployment on Windows with Docker Desktop 28.5.1 and its Linux x86-64 engine. They are separate from the financial benchmark workloads above.

| Measurement | Elapsed | Conditions |
| --- | ---: | --- |
| First full-stack image | 41.336 s | Existing Python and uv base cache. Node base layers and dependencies downloaded. Node tag resolved to the digest subsequently pinned. |
| Final digest-pinned image | 10.480 s | Reused frontend build layers. Rebuilt the Python layer after the README changed and downloaded production dependencies. |
| Reviewer smoke readiness | 2.703 s | From Docker run invocation to HTTP health with an existing image. |
| Reviewer smoke total | 3.718 s | Existing image. Dashboard assets, nested route, sample Decimal price, and shutdown. |
| Full HTTP replay total | 4.391 s | Existing image. Readiness at 2.891 s. Reference and integration checks through shutdown. |

Both builds exited zero using `docker build --progress=plain -t yubi-bond-engine .`. Docker reported the final image size as 82,237,971 bytes. Build Node was 22.21.1. The runtime uses Python 3.12.16, uv 0.13.12 and UID/GID 10001. Build, download and startup times depend on the host and cache. A build with all caches absent was outside this measurement. The three-minute demonstration timing applies to the already-built image.

## Phase 14C evaluator execution

Measured externally from before invoking uv through launcher exit in a clean publication-source copy on Windows 11 build 26300, AMD Ryzen 7 7840HS (16 logical processors), Docker Desktop Linux engine 28.5.1, uv 0.13.12 and CPython 3.12.16. All runs exited zero against the 180-second requirement.

| Cache condition | Internal (s) | External (s) |
| --- | ---: | ---: |
| Application layers rebuilt, base and frontend dependency layers reused | 29.234 | 30.211 |
| Fully warm repeat | 6.000 | 6.494 |
| Fresh isolated BuildKit builder | 56.359 | 56.838 |

The fresh builder fetched pinned base layers, installed dependencies, built both stages and loaded the image. uv, Python and the BuildKit bootstrap image were available. The external timing includes report publication, HTTP readback and browser invocation where applicable. The internal timer starts before the launcher checks Docker and stops immediately before report publication.

The candidate's separate Windows acceptance run measured 21.344 s internally. The build reused several layers, rebuilt the frontend and reinstalled Python production dependencies. Historical 100,000-position Python pricing benchmarks above are independent of launcher timing.

## Hardened evaluator release candidate

On December 4, 2026, the documented command on Windows with a Linux Docker engine completed in **44.041496 s** external wall time, with **42.907 s** measured internally. Docker build took **37.938 s**, readiness **4.235 s** and frozen sample comparison **0.156 s**. The run reused the refreshed Node base from the preceding build attempt. npm installation, the Python environment and application layers were rebuilt, and the browser opened. The terminating full replay took **9.875 s**, including build and shutdown. These measurements are independent of the historical engine benchmark and the earlier **56.838 s** fresh isolated BuildKit run.

## v1.3 optimization measurements

Baseline commit `93c2f92856874dc77d5136c11c5a6947a047a151` and candidate used the same Windows host, Python 3.12.16, NumPy 2.5.5, 1,000-position chunks, seeded portfolio generator and precision policy. Rows show medians from the existing harness. The 100,000-position reference workload ran once per variant. The original series overlapped local verification activity. A sequential follow-up checked the inconsistent 10,000 repeated-template result. Treat the timing ratios as observations on this host.

| Family | Positions | Baseline optimized (s) | Candidate optimized (s) | Candidate Decimal (s) | Preparation before → after (s) | Candidate positions/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| repeated | 1,000 | 0.124 | 0.106 | 0.856 | 0.105 → 0.086 | 9,436 |
| repeated | 10,000 | 1.608 | 1.987 | 9.327 | 1.466 → 1.555 | 5,033 |
| repeated | 100,000 | 18.240 | 9.503 | 78.812 | 16.539 → 8.125 | 10,523 |
| heterogeneous | 1,000 | 0.500 | 0.413 | 0.762 | 0.474 → 0.393 | 2,419 |
| heterogeneous | 10,000 | 5.757 | 4.573 | 11.439 | 5.552 → 4.339 | 2,187 |
| heterogeneous | 100,000 | 60.486 | 48.299 | 118.120 | 57.836 → 44.912 | 2,070 |
| Repeated sequential recheck | 10,000 | 2.435 | 1.007 | 7.840 | 2.236 → 0.800 | 9,935 |

All 222,000 positions across the six candidate workloads were compared with Decimal using the existing metric bounds. There were zero tolerance violations. The [full observations](engine-optimization-benchmarks.json) include ranges, repetitions, phase timings, cache activity, fallback counts and maximum differences. Aggregate memory was not sampled in these runs. Historical Phase 9 results remain separate above.

Across 120 cases covering all ten instruments, all three yield conventions, negative and near-zero yields and higher rates, both solvers converged on all 480 timed solves. Median iterations fell from 62 to eight. Mean price evaluations fell from 67.44 to 20.58, including 15.63 derivative evaluations per solve in the candidate. Median latency fell from 3.2332 to 1.1194 ms (2.89×), and p95 from 52.3910 to 12.0112 ms. Maximum absolute residual per 100 fell from 2.7919671e-18 to 4.936123e-19.

The profiled 1,000-position baseline spent 0.463 of 0.490 s in full preparation; this instrumented result is distinct from wall-clock timings. It included 8,000 coupon products and only ten schedule generations. The uninstrumented batch timing gave 8,063 positions/s, compared with the audit's reported 5,031 on its unspecified workload. The compact path removes full cash-flow and accrual objects for eligible instruments and reuses settlement discount vectors. Reference profiling now records preparation, calculation and materialization. Optimized fallback time is included in its materialization phase. Array-byte reporting applies only to the NumPy kernel.
