# High-Precision Bond Pricing Engine

Yubi Engineering Campus Challenge · Problem 1

The challenge asks for a deterministic, high-throughput engine that handles market data, complex term sheets, day counts, cash-flow schedules, and price elasticity of demand. This repository includes a Decimal reference engine, a qualified NumPy batch path, a CLI, a FastAPI service, and a nine-page React dashboard.

## Quick Start

### Prerequisites

- Install uv.
- Install Docker with Linux-container support.
- On Windows and macOS, start Docker Desktop and wait until the Docker engine is ready.
- On Linux, ensure the Docker daemon is running.
- Internet access is required for initial image and dependency downloads.

### One-Command Execution (Equivalent to `make run`)

Run this command from the repository root in PowerShell or a POSIX shell:

```bash
uv run --no-project --python 3.12.16 python scripts/run_evaluator.py
```

This is the primary evaluator command. Docker assigns an available localhost port, so processes using host ports 8000, 3000 or 5173 do not interfere. Make is optional. The official execution requirement is 180 seconds. The v1.3 candidate completed in **26.662205 s** wall-clock with cached Node dependencies and frontend layers and a rebuilt Python environment.

The launcher checks Docker, builds the image, starts the application on a free localhost port, and verifies three sample bonds against frozen Decimal fixtures. It publishes a versioned JSON report, opens **Demo Summary**, and exits with the container running.

- **[Terminal output](docs/screenshots/evaluator-terminal.png)** includes the three calculated prices, verification status, build, readiness and evaluation timings, total and budget status, application access through the Demo Summary URL, Swagger URL, report location, and the exact `docker stop` command.
- **Browser output** shows the same run ID and measurements, expected and actual prices with expandable exact values in both quote bases, separate historical benchmark and validation evidence, JSON and CSV downloads, and Swagger access. **Enter Dashboard**, the close button and Escape dismiss the summary over the dashboard in the same tab. **Execution Summary** reopens it.

Pass `--no-browser` on headless hosts. If the browser does not open, use the printed Demo Summary URL. Each launch starts an independent container and uses a separate read-only report mount. Multiple instances can coexist. Use the printed stop command to remove that instance. The launcher retains the local JSON for review.

The hardened release candidate completed in **44.041496 s** external wall time and **42.907 s** internal time. Historical stopwatch measurements were **30.211 s** with application layers rebuilt, **6.494 s** fully warm, and **56.838 s** with a fresh isolated BuildKit builder. The fresh builder downloaded base layers and dependencies. Host uv, Python, and the BuildKit bootstrap image were available. These measurements start before invoking uv and end after launcher exit, including report publication, readback and browser invocation where used. The internal report starts before the Docker check and ends immediately before report publication. The candidate visibly confirmed automatic opening on Windows. Native Linux host execution and setup on a completely fresh machine remain unverified. [Timing and cache details](docs/BENCHMARKS.md#phase-14c-evaluator-execution) · [Report contract](docs/EVALUATOR_EXECUTION.md)

### Terminating automation

```powershell
uv run --no-project --python 3.12.16 python scripts/docker_smoke.py --build
uv run --no-project --python 3.12.16 python scripts/docker_smoke.py --full
```

The first command builds and validates a sample. The second replays the full HTTP contract against an existing image. Both remove their temporary containers.

## Try a financial workflow

On **Bond Pricing**, select `SYNTH-USD-FIXED-ANNUAL-01`, keep market-curve pricing and the sample settlement date, then click **Price bond**. Clean price is approximately **102.234683 per 100**, dirty price **102.263450 per 100**, and accrued interest **USD 0.287671** for the USD 1,000 face value. Cash Flow Explorer shows four eligible obligations. The [reviewer guide](docs/REVIEWER_GUIDE.md) continues with an FRN, optimized batch pricing and demand elasticity. Portfolio Batch Pricing offers equivalent JSON and CSV samples and in-page format guidance. Validation precedes pricing. The connection indicator automatically retries failed health checks without replaying calculations.

### Dashboard screenshots

The Docker-hosted evaluator captures show the [Execution Summary modal](docs/screenshots/demo-summary.png), [dashboard return](docs/screenshots/demo-summary-navigation.png), and [390 px layout](docs/screenshots/demo-summary-narrow.png). Shared typography and table-local scrolling apply across all nine modules.

| Overview | Bond Pricing | Risk Analytics |
| --- | --- | --- |
| [![Sample portfolio overview](docs/screenshots/overview.png)](docs/screenshots/overview.png) | [![Bond pricing workspace](docs/screenshots/bond-pricing.png)](docs/screenshots/bond-pricing.png) | [![Yield and curve risk](docs/screenshots/risk.png)](docs/screenshots/risk.png) |

## Architecture and financial scope

Frozen bond terms and versioned market snapshots feed the convention, schedule and cash-flow modules. The Decimal engine values eligible cash flows. Hybrid market batches reuse contractual preparation and cache schedules and market factors per request, reduce eligible segments with NumPy, and report Decimal fallback. Analytics and demand use engine outputs. The CLI exposes these results and FastAPI serves the same-origin dashboard and API from one non-root Uvicorn worker. [Architecture](docs/ARCHITECTURE.md) · [Financial math](docs/FINANCIAL_MATH.md) · [Input schema](docs/DOMAIN_AND_INPUT_SCHEMA.md)

- **Instruments:** Fixed-rate, zero-coupon and simple reset-in-advance FRNs. Market-curve and explicit-yield valuation.
- **Conventions:** ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, 30U/360 and 30E/360. Following, Modified Following, Preceding, Modified Preceding and Unadjusted. End-of-month schedules and four short or long edge stub types.
- **Analytics:** Clean and dirty prices, accrued interest, implied yield, duration, convexity, DV01, curve PV01, and exact yield and discount-curve scenarios.
- **Demand:** Constant elasticity, midpoint arc elasticity, log-log OLS, and price or rate-driven portfolio scenarios. Position amounts retain their own currency.

## Performance and validation

| Python engine workload | Positions | Decimal median (s) | Hybrid median (s) | Speedup | Positions/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Repeated templates | 100,000 | 66.496516 | 16.393762 | 4.06× | 6,100 |
| Heterogeneous terms | 100,000 | 106.018101 | 54.433029 | 1.95× | 1,837 |

These synthetic workloads compared equivalent compact pricing outputs. There were no tolerance violations across 222,220 full Decimal comparisons. Binary64 comparisons use a metric-specific bound of `1e-9 + 1e-12 * abs(reference)` and exact structural zeros. The optimization release audit passed 413 backend and 46 frontend tests, including 97 QuantLib cases, and verified all 19 frozen fixtures. [Benchmarks](docs/BENCHMARKS.md) · [Validation](docs/VALIDATION_REPORT.md)

The v1.3 solver and compact portfolio preparation measurements are reported separately from the historical benchmark above. [Optimization measurements](docs/BENCHMARKS.md#v13-optimization-measurements)

## Repository and API

- `src/bond_engine/` contains the custom engine and presentation adapters.
- `frontend/` contains the React and TypeScript dashboard.
- `tests/`, `data/sample/` and `data/reference/` contain the tests, synthetic inputs and frozen expectations.
- `benchmarks/`, `scripts/` and `docs/` contain measurement tools, reviewer automation and evidence.

The API is under `/api/v1`. Start with `GET /api/v1/samples`, then send the selected bond in `POST /api/v1/price`. The [frontend handoff](docs/FRONTEND_HANDOFF.md) describes all 18 endpoints. [OpenAPI](docs/openapi.json) · [Captured exchanges](docs/api_examples.json)

## Development setup

Install uv and use Python 3.12.16. For local frontend development install Node 20.19+ or 22.12+ and npm. Run the backend from the repository root, then the frontend in a second terminal.

```powershell
uv sync --locked --all-groups
uv run --locked uvicorn bond_engine.api.app:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

Vite 8.4.1 serves [localhost port 5173](http://127.0.0.1:5173/) and proxies the relative API path. The lockfile pins React Router 7.18.7 and Vitest 4.1.12. The image builder uses Node 22.23.5 and the runtime uses Python 3.12.16.


## CLI Execution

Using `uv`:

```powershell
uv run --locked python -m bond_engine.cli --help
uv run --locked python -m bond_engine.cli --version
uv run --locked python -m bond_engine.cli doctor
uv run --locked python -m bond_engine.cli doctor --json
```

Or use the separate diagnostics target (`make` on Linux/macOS/MinGW):

```bash
make doctor
```

Inspect the sample bonds' undiscounted payments strictly after settlement with the cash-flow command. JSON encodes Decimal amounts and rates as strings. Omit `--context` to request the full contractual history if the market snapshot supplies every required historical fixing.

```powershell
uv run --locked python -m bond_engine.cli cashflows --bonds data/sample/bonds.json --market data/sample/market_snapshot.json --context data/sample/valuation_context.json --json
```

Price the same portfolio at settlement and include the full PV and accrued-interest breakdown:

```powershell
uv run --locked python -m bond_engine.cli price --bonds data/sample/bonds.json --market data/sample/market_snapshot.json --context data/sample/valuation_context.json --json --details
```

Use `--yield` for an annualized decimal yield and add `--compounding-frequency` for periodic compounding. Explicit yields require a supported `yield_day_count` in the context. Floating coupons still use the supplied market snapshot. Pricing CLI requests fail atomically. JSON preserves Decimal values as strings.

Run implied yield and interest-rate scenarios for the sample portfolio:

```powershell
uv run --locked python -m bond_engine.cli analytics --bonds data/sample/bonds.json --market data/sample/market_snapshot.json --context data/sample/valuation_context.json --yield-day-count ACT/365F --compounding-frequency 2 --json
```

The default yield target is each bond's market dirty price per 100. Use `--target-price` with `--price-type` and `--quote-basis` to supply a common target quote. Repeat `--shock-bps` to select ordered shocks. FRN amounts remain frozen under yield and discount-curve shocks. See [analytics policy](docs/FINANCIAL_MATH.md#12-implemented-yield-and-interest-rate-risk).

### Demand demonstration

The demand command emits JSON. It supports `evaluate`, `arc`, `fit`, `scenarios`, and `portfolio`. Run `demand --help` to see examples. The portfolio demonstration prices all ten bonds and evaluates demand for a fixed-rate bond, a zero-coupon bond, and an FRN.

```powershell
uv run --locked python -m bond_engine.cli demand portfolio --bonds data/sample/bonds.json --market data/sample/market_snapshot.json --context data/sample/valuation_context.json --models data/sample/demand_models.json --observations data/sample/demand_observations.json --fit-series noisy-unit --yield-day-count ACT/365F --compounding-frequency 2 --rate-shock=-100 --rate-shock=0 --rate-shock=100
```

The fixtures represent fictional quantities. A bond without a demand model still receives its fair-value price.

### Batch pricing

```powershell
uv run --locked python -m bond_engine.cli batch --bonds data/sample/bonds.json --market data/sample/market_snapshot.json --context data/sample/valuation_context.json --mode auto --chunk-size 1000 --json
```

The JSON output includes one row per input position. Duplicate IDs are retained. `reference` runs Decimal for all positions. `auto` and `optimized` use reported Decimal fallback for unsafe binary64 inputs and explicit yields. Use `--details` for per-cash-flow PV rows or `--error-policy collect-errors` for typed failures alongside successful positions.

## Tests

```powershell
uv lock --check
uv run --locked --all-groups pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/generate_phase9_reference.py --check
cd frontend
npm run typecheck
npm run test
npm run lint
npm run build
```

## Limitations and disclosure

Samples and holiday calendars are synthetic through their documented coverage. The engine uses generic time-based yield. Street-yield conventions, ex-coupon handling and projection-sensitive FRN risk are outside the supported scope. Economic demand estimates are associative. The local API binds to loopback and permits 5,000 positions, 10 MiB per calculation request and four concurrent calculations. Trusted hosts, allowed browser origins, schedule work limits and a hardened non-root container reduce exposure. See [deployment controls and limitations](docs/EVALUATOR_EXECUTION.md#local-security-controls). The 100,000-position benchmarks ran through the Python engine. See the [submission report](SUBMISSION.md), [submission checklist](docs/SUBMISSION_CHECKLIST.md), [development record](docs/DEVELOPMENT_STATUS.md) and [AI assistance audit](docs/AI_AUDIT_LOG.md).

The evaluator builds from the checkout that contains its script. To verify the frozen dashboard, run the evaluator from the `v1.3.1-submission` checkout and open the Demo Summary URL printed for that run. Local ports are allocated dynamically. A dashboard left running from an earlier checkout can serve a different frontend.

Editable bond pricing checks contractual schedules with the backend before pricing. The dashboard invalidates outdated results when input changes, explains unavailable yield and demand choices, and shows corrective guidance for recognized API errors. See [the compatibility matrix and investigation](docs/PHASE25R_COMPATIBILITY.md).
