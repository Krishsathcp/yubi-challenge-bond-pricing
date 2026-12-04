# High-Precision Bond Pricing Engine

Yubi Engineering Campus Challenge · Problem 1

The challenge asks for a deterministic, high-throughput engine that handles market data, complex term sheets, day counts, cash-flow schedules, and price elasticity of demand. This repository includes a Decimal reference engine, a qualified NumPy batch path, a CLI, a FastAPI service, and a nine-page React dashboard.

## Quick start

Install Docker with a running Linux engine. Build from the repository root with access to the image and package registries. Node and Python are packaged in the build and runtime stages respectively.

```powershell
docker build -t yubi-bond-engine .
docker run --rm -p 127.0.0.1:8000:8000 yubi-bond-engine
```

Open the [dashboard](http://127.0.0.1:8000/) or [Swagger UI](http://127.0.0.1:8000/docs). Use `make docker-build` and `make docker-run` where Make is installed.

### One-command reviewer demo

With Docker and uv available on the host, run this single command from the repository root in PowerShell or a POSIX shell. It builds the image, verifies the sample valuation and dashboard, and removes the temporary container. uv may provision Python 3.12.16 on first use.

```powershell
uv run --no-project --python 3.12.16 python scripts/docker_smoke.py --build
```

For an already-built image, run either command below.

```powershell
uv run --no-project --python 3.12.16 python scripts/docker_smoke.py
uv run --no-project --python 3.12.16 python scripts/docker_smoke.py --full
```

The smoke command without `--build` starts the existing image on a free loopback port, checks the dashboard and assets, prices a sample against a frozen Decimal result, and stops the container. The measured run took **3.718 seconds**, including shutdown. Full replay took **4.391 seconds**. The demo exits nonzero on failure. These measurements exclude image construction. [Deployment measurements](docs/BENCHMARKS.md#phase-11-deployment-measurements)

## Try a financial workflow

On **Bond Pricing**, select `SYNTH-USD-FIXED-ANNUAL-01`, keep market-curve pricing and the sample settlement date, then click **Price bond**. Clean price is approximately **102.234683 per 100**, dirty price **102.263450 per 100**, and accrued interest **USD 0.287671** for the USD 1,000 face value. Cash Flow Explorer shows four eligible obligations. The [reviewer guide](docs/REVIEWER_GUIDE.md) continues with an FRN, optimized batch pricing and demand elasticity.

### Dashboard screenshots

These captures are from the development frontend. The final Docker image passed HTTP replay and all eight candidate-performed manual browser checks.

| Overview | Bond Pricing | Risk Analytics |
| --- | --- | --- |
| [![Sample portfolio overview](docs/screenshots/overview.png)](docs/screenshots/overview.png) | [![Floating-rate bond pricing](docs/screenshots/bond-pricing.png)](docs/screenshots/bond-pricing.png) | [![Yield and curve risk](docs/screenshots/risk.png)](docs/screenshots/risk.png) |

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

These synthetic workloads compared equivalent compact pricing outputs. There were no tolerance violations across 222,220 full Decimal comparisons. Binary64 comparisons use a metric-specific bound of `1e-9 + 1e-12 * abs(reference)` and exact structural zeros. Phase 11 verified 381 backend and 36 frontend tests, including 97 QuantLib cases and 19 frozen financial fixtures. [Benchmarks](docs/BENCHMARKS.md) · [Validation](docs/VALIDATION_REPORT.md)

## Repository and API

- `src/bond_engine/` contains the custom engine and presentation adapters.
- `frontend/` contains the React and TypeScript dashboard.
- `tests/`, `data/sample/` and `data/reference/` contain the tests, synthetic inputs and frozen expectations.
- `benchmarks/`, `scripts/` and `docs/` contain measurement tools, reviewer automation and evidence.

The API is under `/api/v1`. Start with `GET /api/v1/samples`, then send the selected bond in `POST /api/v1/price`. The [frontend handoff](docs/FRONTEND_HANDOFF.md) describes all 18 endpoints. [OpenAPI](docs/openapi.json) · [Captured exchanges](docs/api_examples.json)

## Development setup

Install uv and use Python 3.12.16. For local frontend development install Node 20 or later and npm. Run the backend from the repository root, then the frontend in a second terminal.

```powershell
uv sync --locked --all-groups
uv run --locked uvicorn bond_engine.api.app:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

Vite serves [localhost port 5173](http://127.0.0.1:5173/) and proxies the relative API path.


## CLI Execution

Using `uv`:

```powershell
uv run --locked python -m bond_engine.cli --help
uv run --locked python -m bond_engine.cli --version
uv run --locked python -m bond_engine.cli doctor
uv run --locked python -m bond_engine.cli doctor --json
```

Or using `make run` (`make` on Linux/macOS/MinGW):

```bash
make run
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

Samples and holiday calendars are synthetic through their documented coverage. The engine uses generic time-based yield. Street-yield conventions, ex-coupon handling and projection-sensitive FRN risk are outside the supported scope. Economic demand estimates are associative. The local synchronous API permits 5,000 positions per request with four calculation slots per worker. The 100,000-position benchmarks ran through the Python engine. See the [submission report](SUBMISSION.md), [submission checklist](docs/SUBMISSION_CHECKLIST.md), [development record](docs/DEVELOPMENT_STATUS.md) and [AI assistance audit](docs/AI_AUDIT_LOG.md).
