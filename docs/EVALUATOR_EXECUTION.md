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

## Local security controls

Both Docker launchers publish only on 127.0.0.1. The application accepts localhost and 127.0.0.1 Host headers, including dynamic ports. Calculation routes accept same-origin browser requests and the documented local Vite origins. Requests without Origin remain supported for CLI clients. Origin checks are browser protections and do not authenticate local processes. The evaluator is intended for synthetic data on a trusted workstation.

Docker runs as appuser with all capabilities dropped, no-new-privileges, a read-only root filesystem, a 64 MiB restricted temporary filesystem, four CPUs, 4 GiB memory and a 128-process limit. The per-run report bind mount is read-only. The production image serves the prebuilt frontend without running Node or any development server.

The HTTP boundary limits request bodies to 10 MiB, positions to 5,000, and concurrent calculations to four. It rejects excessive JSON nesting, more than 1,200 estimated coupon periods per bond, and floating-rate fixing lags above 366 business days. Aggregate estimates are capped at 1,000,000 coupon periods for compact bond batches and 100,000 for detailed batches and demand portfolios. CLI benchmark workloads use the underlying engine directly. CSV result downloads protect formula-like text without changing numeric Decimal strings or authoritative JSON.

The December 4, 2026 audit returned zero npm findings in both full and production scopes and zero pip-audit findings for the locked Python dependencies. Trivy 0.69.3 reported one critical and 81 high builder entries after switching to Node 22 on Debian trixie, down from 10 critical and 107 high entries. The residual critical entry concerns Windows command spawning in cross-spawn 7.0.6, while the builder runs Linux. The shipped runtime scan reported zero critical, 54 high, 85 medium, 90 low and 12 unknown entries, including six medium or low advisories in the inherited pip wheel. The evaluator never runs pip or serves QUIC. The Python 3.12.16 slim trixie digest was already current for the maintained 3.12 tag. These scanner entries do not establish reachable application vulnerabilities. The pinned uv scan returned no findings. The runtime has no application authentication or production network perimeter, and Docker network egress is not globally restricted.

## v1.3 audit

On Windows and macOS, start Docker Desktop and wait for the Linux engine. On Linux, ensure the daemon is ready and reachable. The launcher reports missing Docker, engine connection failures and the wrong container mode separately. Two live hardened evaluators used distinct loopback ports while 8000, 3000 and 5173 were occupied. The candidate took 26.662205 s wall-clock and 25.891 s internally (build 19.953 s, readiness 4.453 s, evaluation 0.188 s). npm and frontend build layers were cached, while Python dependencies were installed in a rebuilt layer. The existing successful persistence and cleanup semantics are preserved.

The v1.3 audit repeated dependency and container scanning. npm and the locked Python scopes returned zero findings. Trivy reported zero critical and 54 high entries in the runtime, and one critical and 81 high in the Linux builder. The builder critical entry remains the Windows-only cross-spawn advisory. The runtime does not operate a QUIC server or invoke the inherited package installer. The localhost controls and Docker limits above were verified against the running candidate; these scans do not establish reachability for every entry.

### Local Phase 25 security verification

The fresh npm production and full-tree audits and locked Python dependency audits reported zero known findings. The Trivy runtime package findings matched the published v1.3.0 scan: 0 critical, 54 high, 85 medium, 90 low and 12 unknown package-advisory entries. All high findings were in inherited Debian packages. Six medium or low findings were in the inherited pip installation, which the evaluator never invokes. Debian had fix versions for some OpenSSL and zstd entries. The local evaluator serves HTTP on loopback and does not operate a QUIC server. These deployment facts limit exposure without establishing that every base-library finding is unreachable. Runtime inspection confirmed a read-only root, non-root user, all capabilities dropped, no-new-privileges and loopback-only port mapping. The image base digests and dependency locks are unchanged from v1.3.0.
