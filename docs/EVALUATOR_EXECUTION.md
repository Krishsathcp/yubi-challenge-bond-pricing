# Evaluator execution contract

Run from the repository root with uv and a running Linux Docker engine.

```powershell
uv run --no-project --python 3.12.16 python scripts/run_evaluator.py
```

Use `--no-browser` on headless systems, or open the printed Demo Summary URL if the desktop launch fails. The evaluator uses Docker's dynamic port allocation on 127.0.0.1 and a uniquely named container per run. Independent runs can coexist. Stop an instance using the exact terminal command. Docker removes that container on exit. Successful report directories remain under the ignored `.evaluator-runs/` path for review and can be removed after shutdown. Docker Desktop needs permission to bind-mount that workspace path.

The launcher reuses the smoke test's HTTP client, readiness bound and frozen pricing checks. It compares three market-curve prices from the running container, including fixed, zero and floating samples. Comparison includes both quote bases, accrued interest, bond ID, currency and eligible cash-flow count. Exact quoted Decimal equality applies to these reference-path checks. A failure exits nonzero and stops only a container carrying the current run's ownership label. Browser availability does not change the financial verification result. The separate `docker_smoke.py` command remains the terminating automation path.

## Version 1 JSON

| Field | Type and meaning |
| --- | --- |
| `schema_version` | Integer, currently 1 |
| `execution_id` | Unique hexadecimal run ID |
| `started_at_utc` | ISO 8601 timestamp |
| `status` | `passed` for a published report. Failed runs exit nonzero and publish no success report. |
| `timings_seconds` | Numeric `docker_build`, `application_readiness`, `sample_evaluation`, and `total` |
| `time_limit` | `seconds` budget and `status` of `within_limit` or `exceeded` |
| `results[]` | `bond_id`, `bond_type`, `actual`, `expected`, `validation`, and `comparison` |
| `results[].actual`, `results[].expected` | `bond_id`, `currency`, integer `eligible_cash_flow_count`, plus string `dirty_monetary_price`, `clean_monetary_price`, `accrued_interest`, `clean_per_100`, and `dirty_per_100` |
| `application_url`, `swagger_url`, `demo_summary_url`, `report_url` | Absolute local URLs |
| `container` | Docker `id` and `name` |

Timing starts inside the launcher before the Docker engine check. Build includes BuildKit execution and downloads, if any. Readiness includes container startup, port discovery and the health wait. Evaluation includes sample retrieval and three reference pricing calls. Total also includes dashboard and summary route checks and is sampled immediately before the atomic report publication. It excludes uv's own startup, the subsequent HTTP readback check, and browser launch. A budget overrun is recorded independently of financial success. These metrics describe the current invocation. Historical benchmark evidence remains in the existing benchmark API.

## Demo Summary integration

Use same-origin `GET /api/v1/demo/execution` and handle an unavailable report on HTTP 404. Each container receives one read-only directory containing its own report. The report is published by atomic rename and served with `Cache-Control: no-store`. The backend serves a fixed filename and exposes no report writes or arbitrary file routes. A standard development backend without the report mount leaves the endpoint unavailable. The React `/demo-summary` route renders timings and comparison results from the current report. It links to Swagger, the raw report, JSON and CSV downloads, and **Enter Dashboard**. The dashboard navigation links back to the summary. FastAPI serves the React entry point on direct requests to `/demo-summary` whenever the frontend build is configured. Recorded benchmark and validation evidence comes from its existing API routes and is labeled historical.

## Final verification

The tested Windows desktop visibly opened Demo Summary via the default launcher during candidate acceptance. Navigation to the dashboard and back worked with the container still running after exit. The independent browser audit verified 15 actual/expected CSV value pairs and the exact JSON export. See [external command measurements and cache conditions](BENCHMARKS.md#phase-14c-evaluator-execution). Native Linux host execution remains unverified.
