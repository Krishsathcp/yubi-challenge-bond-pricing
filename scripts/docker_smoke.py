"""Start an existing image and check the dashboard and real financial API."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

_ROOT = Path(__file__).resolve().parents[1]
LOCAL_RUNTIME_FLAGS = (
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--read-only",
    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
    "--cpus=4",
    "--memory=4g",
    "--pids-limit=128",
)


def docker(*arguments):
    return subprocess.check_output(["docker", *arguments], text=True).strip()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def make_request(origin):
    opener = build_opener(ProxyHandler({}))

    def request(path, payload=None, status=200, timeout=20):
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(origin + path, data=data, headers={"Content-Type": "application/json"})
        try:
            response = opener.open(req, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            check(response.status == status, f"{path}: expected {status}, got {response.status}")
            content = response.read()
            if response.headers.get_content_type() == "application/json":
                return json.loads(content)
            return content.decode("utf-8")

    return request


def wait_ready(request, started):
    deadline = started + 45
    while monotonic() < deadline:
        try:
            health = request("/api/v1/health", timeout=1)
        except OSError:
            sleep(0.3)
        else:
            check(health["status"] == "ok", "Health endpoint did not report readiness")
            break
    else:
        raise TimeoutError("Container health was not reachable within 45 seconds")


def verify_prices(request, indices=(0, 3, 4)):
    samples = request("/api/v1/samples")
    frozen = json.loads((_ROOT / "data/reference/phase9_pricing.json").read_text(encoding="utf-8"))
    expected = frozen["market_portfolio"]["expected_in_input_order"]
    results = []
    for index in indices:
        price = request("/api/v1/price", {"bond": samples["bonds"][index]})["result"]
        actual, reference = {}, {}
        for metric, field in (
            ("dirty_monetary", "dirty_monetary_price"),
            ("clean_monetary", "clean_monetary_price"),
            ("accrued_monetary", "accrued_interest"),
            ("clean_per_100", "clean_per_100"),
            ("dirty_per_100", "dirty_per_100"),
            ("currency", "currency"),
            ("bond_id", "bond_id"),
            ("eligible_cash_flow_count", "eligible_cash_flow_count"),
        ):
            actual[field] = price[field]
            reference[field] = expected[index][metric]
            check(actual[field] == reference[field], f"Frozen price mismatch: {index}/{field}")
        results.append(
            {
                "bond_id": price["bond_id"],
                "bond_type": samples["bonds"][index]["bond_type"],
                "actual": actual,
                "expected": reference,
                "validation": "passed",
                "comparison": "exact",
            }
        )
        print(f"{price['bond_id']} clean per 100 = {price['clean_per_100']}")
    return results


def smoke(origin, started, full):
    request = make_request(origin)
    wait_ready(request, started)
    print(f"HTTP readiness after {monotonic() - started:.3f} s")

    html = request("/")
    check(html == request("/pricing") and 'id="root"' in html, "SPA entry point mismatch")
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    check({Path(asset).suffix for asset in assets} >= {".js", ".css"}, "Missing asset links")
    for asset in assets:
        check(request(asset) != html, f"Unexpected HTML for {asset}")
    verify_prices(request, (0, 3, 4) if full else (0,))
    if full:
        for path in (
            "/docs",
            "/openapi.json",
            "/api/v1/capabilities",
            "/api/v1/samples/bonds",
            "/api/v1/samples/market",
            "/api/v1/samples/context",
            "/api/v1/benchmarks",
            "/api/v1/validation",
        ):
            request(path)
            print(f"GET {path} passed")
        check(request("/api/v1/missing", status=404)["error_code"] == "HTTP_404", "API error")
        check(request("/assets/nonexistent.js", status=404) != html, "Asset fallback")
        examples = json.loads((_ROOT / "docs/api_examples.json").read_text(encoding="utf-8"))
        for name, case in examples.items():
            result = request(case["path"], case["request"], case["status"])
            if name == "batch":
                for metric in ("elapsed_ms", "throughput_bonds_per_sec"):
                    result.pop(metric)
                    case["response"].pop(metric)
            check(result == case["response"], f"Captured response mismatch: {name}")
            print(f"POST {case['path']} matched {name}")
        samples = request("/api/v1/samples")
        for mode, path in (
            ("reference", "DECIMAL_REFERENCE"),
            ("optimized", "NUMPY_FLOAT64"),
            ("auto", "NUMPY_FLOAT64"),
        ):
            batch = request("/api/v1/batch", {"bonds": samples["bonds"], "mode": mode})
            check(batch["path_counts"] == {path: 10}, f"Unexpected {mode} pricing paths")
            print(f"Batch {mode}: {batch['path_counts']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="yubi-bond-engine")
    parser.add_argument("--build", action="store_true", help="Build the image before starting it.")
    parser.add_argument(
        "--full", action="store_true", help="Replay the full captured API contract."
    )
    args = parser.parse_args()
    total_started = monotonic()
    if args.build:
        subprocess.run(
            ["docker", "build", "--progress=plain", "-t", args.image, str(_ROOT)], check=True
        )
        print(f"Docker build passed in {monotonic() - total_started:.3f} s", flush=True)
    started = monotonic()
    container = docker(
        "run", "--rm", "-d", *LOCAL_RUNTIME_FLAGS, "-p", "127.0.0.1::8000", args.image
    )
    try:
        address = docker("port", container, "8000/tcp")
        smoke(f"http://{address}", started, args.full)
    finally:
        docker("stop", container)
    print(f"Container smoke passed in {monotonic() - started:.3f} s including shutdown")
    if args.build:
        print(f"Build and demo passed in {monotonic() - total_started:.3f} s including shutdown")


if __name__ == "__main__":
    main()
