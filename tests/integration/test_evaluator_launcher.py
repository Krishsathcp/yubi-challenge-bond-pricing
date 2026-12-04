"""Orchestration tests without requiring a Docker daemon."""

import importlib
import io
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def launcher(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    module = importlib.import_module("run_evaluator")
    monkeypatch.setattr(module, "RUN_ROOT", tmp_path / "reports")
    monkeypatch.setattr(module.shutil, "which", lambda _: "docker")
    return module


def fake_engine(launcher, monkeypatch):
    calls = []

    def docker(*args):
        calls.append(args)
        responses = {"info": "linux", "run": "container-id", "port": "127.0.0.1:8010"}
        if args[0] == "inspect":
            name = args[-1]
            return name.removeprefix("yubi-evaluator-")
        return responses.get(args[0], "")

    def build(args, *, check):
        assert check
        Path(args[args.index("--iidfile") + 1]).write_text("sha256:test", encoding="utf-8")

    def request(path):
        if path == launcher.REPORT_PATH:
            report = next(launcher.RUN_ROOT.glob("*/report.json"))
            return json.loads(report.read_text(encoding="utf-8"))
        return '<main id="root">Demo Summary</main>'

    monkeypatch.setattr(launcher, "docker", docker)
    monkeypatch.setattr(launcher.subprocess, "run", build)
    monkeypatch.setattr(launcher, "make_request", lambda _: request)
    monkeypatch.setattr(launcher, "wait_ready", lambda *_: None)
    return calls


def test_success_keeps_container_and_serves_report(launcher, monkeypatch):
    calls = fake_engine(launcher, monkeypatch)
    prices = [{"actual": {"clean_per_100": "102.2346828352815474415585502"}}]
    monkeypatch.setattr(launcher, "verify_prices", lambda _: prices)
    report, path = launcher.run("test-image")
    assert report["schema_version"] == 1 and report["status"] == "passed"
    assert report["time_limit"]["status"] == "within_limit"
    assert report["results"] == prices
    assert json.loads(path.read_text(encoding="utf-8")) == report
    assert calls[1][-1] == "sha256:test"
    assert "127.0.0.1::8000" in calls[1]
    assert not any(call[0] == "stop" for call in calls)


def test_failed_evaluation_stops_owned_container_without_success_report(launcher, monkeypatch):
    calls = fake_engine(launcher, monkeypatch)

    def fail(_request):
        raise RuntimeError("Frozen price mismatch")

    monkeypatch.setattr(launcher, "verify_prices", fail)
    with pytest.raises(RuntimeError, match="Frozen price mismatch"):
        launcher.run("test-image")
    assert calls[-1] == ("stop", calls[-2][-1])
    assert not list(launcher.RUN_ROOT.iterdir())


def test_missing_docker_and_foreign_container_are_safe(launcher, monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="Docker CLI is unavailable"):
        launcher.run("test-image")
    calls = []
    monkeypatch.setattr(launcher, "docker", lambda *args: calls.append(args) or "foreign-id")
    launcher.stop_owned("other-container", "own-id")
    assert [call[0] for call in calls] == ["inspect"]


@pytest.mark.parametrize("total", [26.125, 185.25])
def test_headless_summary_uses_report_values(launcher, monkeypatch, capsys, total):
    price = "102.2346828352815474415585502"
    report = {
        "execution_id": "test-run",
        "timings_seconds": {
            "docker_build": 18.123456,
            "application_readiness": 3.25,
            "sample_evaluation": 0.125,
            "total": total,
        },
        "time_limit": {"seconds": 180, "status": "within_limit" if total < 180 else "exceeded"},
        "results": [
            {
                "bond_type": "FIXED_RATE",
                "bond_id": "fixture-id",
                "actual": {"clean_per_100": price},
                "comparison": "exact",
                "validation": "passed",
            }
        ],
        "demo_summary_url": "http://localhost/demo-summary",
        "swagger_url": "http://localhost/docs",
        "container": {"name": "test-container"},
    }
    monkeypatch.setattr(sys, "argv", ["run_evaluator.py", "--no-browser"])
    monkeypatch.setattr(launcher, "run", lambda _: (report, Path("report.json")))
    monkeypatch.setattr(
        launcher, "open_browser", lambda _: pytest.fail("Unexpected browser launch")
    )
    assert launcher.main() == 0
    output = capsys.readouterr().out
    for value in (
        "EVALUATOR PASSED",
        "[7/7] Headless execution complete",
        "18.123456 s",
        "1 bonds",
        price,
        "PASSED (exact)",
        "test-run",
        "docker stop test-container",
    ):
        assert value in output
    assert "\x1b" not in output
    assert ("EXCEEDED" if total > 180 else "WITHIN LIMIT") in output
    assert ("Budget overrun" in output) == (total > 180)


def test_failed_validation_displays_only_failure_summary(launcher, monkeypatch, capsys):
    calls = fake_engine(launcher, monkeypatch)

    def fail(_request):
        raise RuntimeError("Frozen price mismatch")

    monkeypatch.setattr(sys, "argv", ["run_evaluator.py"])
    monkeypatch.setattr(launcher, "verify_prices", fail)
    assert launcher.main() == 1
    out, err = capsys.readouterr()
    assert "EVALUATOR FAILED" in err and "Frozen price mismatch" in err
    assert "EVALUATOR PASSED" not in out
    assert calls[-1][0] == "stop"


@pytest.mark.parametrize("disabled_by", [None, "NO_COLOR", "CI", "dumb"])
def test_terminal_color_opt_out(launcher, monkeypatch, disabled_by):
    stream = io.StringIO()
    monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("TERM", "dumb" if disabled_by == "dumb" else "xterm-256color")
    if disabled_by in {"CI", "NO_COLOR"}:
        monkeypatch.setenv(disabled_by, "1")
    launcher.present("Verified", "success", stream=stream)
    assert stream.getvalue() == ("\x1b[1;32mVerified\x1b[0m\n" if not disabled_by else "Verified\n")
