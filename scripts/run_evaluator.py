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

from docker_smoke import check, docker, make_request, verify_prices, wait_ready

ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / ".evaluator-runs"
LABEL = "org.yubi.evaluator.execution"
REPORT_FILE = "report.json"
REPORT_PATH = "/api/v1/demo/execution"
BUDGET_SECONDS = 180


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
    if shutil.which("docker") is None:
        raise RuntimeError("Docker CLI is unavailable. Install Docker and start its Linux engine.")
    if docker("info", "--format", "{{.OSType}}") != "linux":
        raise RuntimeError("A running Linux Docker engine is required.")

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
        readiness_started = monotonic()
        container_id = docker(
            "run",
            "--rm",
            "-d",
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
        wait_ready(request, readiness_started)
        readiness_seconds = monotonic() - readiness_started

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
    try:
        report, path = run(args.image)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Evaluator failed: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

    print(f"\nVerified {len(report['results'])} sample bonds against the frozen Decimal fixtures.")
    for field, seconds in report["timings_seconds"].items():
        print(f"  {field}: {seconds:.3f} s")
    print(f"180-second budget: {report['time_limit']['status']}")
    print(f"Demo Summary: {report['demo_summary_url']}\nSwagger: {report['swagger_url']}")
    print(f"Report: {path}")
    print(f"Stop this instance: docker stop {report['container']['name']}")
    if not args.no_browser and not open_browser(report["demo_summary_url"]):
        print("Browser launch unavailable. Open the Demo Summary URL manually.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
