"""Orchestration tests without requiring a Docker daemon."""

import importlib
import json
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
