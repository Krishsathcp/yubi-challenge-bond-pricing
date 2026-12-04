"""Build, verify, and leave a local evaluator instance running."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from docker_smoke import LOCAL_RUNTIME_FLAGS, check, docker, make_request, verify_prices, wait_ready

ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / ".evaluator-runs"
LABEL = "org.yubi.evaluator.execution"
REPORT_FILE = "report.json"
REPORT_PATH = "/api/v1/demo/execution"
BUDGET_SECONDS = 180
SEPARATOR = "=" * 72
COLORS = {"heading": "1;36", "success": "1;32", "warning": "1;33", "failure": "1;31"}


def supports_color(stream):
    if not stream.isatty() or any(key in os.environ for key in ("NO_COLOR", "CI")):
        return False
    term = os.environ.get("TERM", "")
    if term == "dumb":
        return False
    if sys.platform == "win32":
        return bool(os.environ.get("WT_SESSION") or os.environ.get("ANSICON") or term)
    return bool(term)


def present(message, style="heading", *, stream=None):
    stream = sys.stdout if stream is None else stream
    if supports_color(stream):
        message = f"\x1b[{COLORS[style]}m{message}\x1b[0m"
    print(message, file=stream, flush=True)


def heading(title, style="heading", *, stream=None):
    present(f"\n{SEPARATOR}\n{title}\n{SEPARATOR}", style, stream=stream)


def print_summary(report, path, browser_status):
    heading("EVALUATOR PASSED", "success")
    timings = report["timings_seconds"]
    budget = report["time_limit"]
    limit, total = budget["seconds"], timings["total"]
    within_limit = budget["status"] == "within_limit"
    labels = (
        ("Docker image build", f"{timings['docker_build']:.6f} s"),
        ("Application readiness", f"{timings['application_readiness']:.6f} s"),
        ("Frozen sample evaluation", f"{timings['sample_evaluation']:.6f} s"),
        ("Internal measured total", f"{total:.6f} s"),
        ("Official time budget", f"{limit} s"),
        ("Budget remaining", f"{max(0, limit - total):.6f} s"),
        ("Budget consumed", f"{total / limit:.2%}"),
    )
    for label, value in labels:
        print(f"  {label:<27} {value}")
    budget_status = "WITHIN LIMIT" if within_limit else "EXCEEDED"
    present(f"  {'Budget status':<27} {budget_status}", "success" if within_limit else "warning")
    if not within_limit:
        print(f"  {'Budget overrun':<27} {total - limit:.6f} s")
    print("  Internal timing excludes report publication, readback, and browser launch.")
    print("  Full command wall time is measured externally.")

    present(f"\nFROZEN FINANCIAL VALIDATION | {len(report['results'])} bonds")
    bond_labels = {
        "FIXED_RATE": "Fixed-rate bond",
        "ZERO_COUPON": "Zero-coupon bond",
        "FLOATING_RATE": "Floating-rate bond",
    }
    for result in report["results"]:
        kind = bond_labels.get(result["bond_type"], result["bond_type"])
        outcome = f"{result['validation'].upper()} ({result['comparison']})"
        print(f"  {kind:<27} {result['actual']['clean_per_100']} clean per 100")
        print(f"  {'':<27} {outcome} | {result['bond_id']}")

    present("\nAPPLICATION AND REPORT")
    links = (
        ("Execution ID", report["execution_id"]),
        ("Demo Summary", report["demo_summary_url"]),
        ("Swagger", report["swagger_url"]),
        ("Execution report", path),
        ("Shutdown command", f"docker stop {report['container']['name']}"),
        ("Browser", browser_status),
    )
    for label, value in links:
        print(f"  {label:<27} {value}")
    print("  Application served the verified report and is left running after launcher exit.")


def stop_owned(name, execution_id):
    """Stop only the uniquely named container carrying this run's ownership label."""
    try:
        actual = docker("inspect", "--format", f'{{{{index .Config.Labels "{LABEL}"}}}}', name)
    except subprocess.CalledProcessError:
        return
    if actual == execution_id:
        docker("stop", name)


def run(image):
    started = monotonic()
    timestamp = datetime.now(UTC).isoformat()
    present("[1/7] Checking Docker availability")
    if shutil.which("docker") is None:
        raise RuntimeError("Docker CLI is unavailable. Install Docker and start its Linux engine.")
    try:
        engine = docker("info", "--format", "{{.OSType}}")
    except subprocess.CalledProcessError as exc:
        guidance = (
            "Start Docker Desktop and wait for its engine to be ready."
            if sys.platform in ("win32", "darwin")
            else "Start the Docker daemon and verify that your account can connect."
        )
        raise RuntimeError(f"Docker engine is unavailable. {guidance}") from exc
    if engine != "linux":
        raise RuntimeError("The evaluator requires Docker in Linux-container mode.")

    present("[2/7] Building the Docker image")
    build_started = monotonic()
    with TemporaryDirectory() as temporary:
        iid = Path(temporary) / "image-id"
        subprocess.run(
            ["docker", "build", "--progress=plain", "--iidfile", str(iid), "-t", image, str(ROOT)],
            check=True,
        )
        image_id = iid.read_text(encoding="utf-8").strip()
    build_seconds = monotonic() - build_started
    execution_id = uuid4().hex
    name = f"yubi-evaluator-{execution_id}"
    directory = RUN_ROOT / execution_id
    directory.mkdir(parents=True)
    directory.chmod(0o755)
    try:
        present("[3/7] Starting the application container")
        readiness_started = monotonic()
        container_id = docker(
            "run",
            "--rm",
            "-d",
            *LOCAL_RUNTIME_FLAGS,
            "--name",
            name,
            "--label",
            f"{LABEL}={execution_id}",
            "--mount",
            f"type=bind,source={directory},target=/run/yubi-evaluator,readonly",
            "--env",
            "BOND_ENGINE_EXECUTION_REPORT_DIR=/run/yubi-evaluator",
            "-p",
            "127.0.0.1::8000",
            image_id,
        )
        origin = "http://" + docker("port", container_id, "8000/tcp")
        request = make_request(origin)
        present("[4/7] Waiting for backend readiness")
        wait_ready(request, readiness_started)
        readiness_seconds = monotonic() - readiness_started

        present("[5/7] Validating frozen financial samples")
        evaluation_started = monotonic()
        results = verify_prices(request)
        evaluation_seconds = monotonic() - evaluation_started
        dashboard = request("/")
        check('id="root"' in dashboard, "Dashboard HTML is unavailable")
        check(request("/demo-summary") == dashboard, "Demo Summary entry point is unavailable")

        total_seconds = monotonic() - started
        report = {
            "schema_version": 1,
            "execution_id": execution_id,
            "started_at_utc": timestamp,
            "status": "passed",
            "timings_seconds": {
                "docker_build": round(build_seconds, 6),
                "application_readiness": round(readiness_seconds, 6),
                "sample_evaluation": round(evaluation_seconds, 6),
                "total": round(total_seconds, 6),
            },
            "time_limit": {
                "seconds": BUDGET_SECONDS,
                "status": "within_limit" if total_seconds <= BUDGET_SECONDS else "exceeded",
            },
            "results": results,
            "application_url": origin,
            "swagger_url": origin + "/docs",
            "demo_summary_url": origin + "/demo-summary",
            "report_url": origin + REPORT_PATH,
            "container": {"id": container_id, "name": name},
        }
        present("[6/7] Publishing and verifying the execution report")
        pending = directory / "report.tmp"
        pending.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        pending.chmod(0o644)
        pending.replace(directory / REPORT_FILE)
        check(request(REPORT_PATH) == report, "The application did not serve the generated report")
    except (Exception, KeyboardInterrupt):
        try:
            stop_owned(name, execution_id)
        finally:
            shutil.rmtree(directory)
        raise
    return report, directory / REPORT_FILE


def open_browser(url):
    if sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    ):
        return False
    try:
        return webbrowser.open(url, new=2)
    except (OSError, webbrowser.Error):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="yubi-bond-engine-evaluator")
    parser.add_argument("--no-browser", action="store_true", help="Skip desktop browser launch.")
    args = parser.parse_args()
    title = "PROBLEM 01 — HIGH-PRECISION BOND PRICING ENGINE"
    encoding = sys.stdout.encoding or "ascii"
    title = title.encode(encoding, errors="replace").decode(encoding)
    heading("YUBI ENGINEERING CAMPUS CHALLENGE\n" + title.replace("?", "-"))
    print("Building, starting, and validating the application.", flush=True)
    try:
        report, path = run(args.image)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        heading("EVALUATOR FAILED", "failure", stream=sys.stderr)
        present(f"Evaluator failed: {error}", "failure", stream=sys.stderr)
        return 1
    except KeyboardInterrupt:
        heading("EVALUATOR INTERRUPTED", "warning", stream=sys.stderr)
        return 130

    if args.no_browser:
        present("[7/7] Headless execution complete")
        browser_status = "Headless mode (--no-browser)."
    else:
        present("[7/7] Opening the Demo Summary")
        browser_status = "Demo Summary opened."
        if not open_browser(report["demo_summary_url"]):
            browser_status = "Launch unavailable. Open the Demo Summary URL manually."
            present(browser_status, "warning")
    print_summary(report, path, browser_status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
