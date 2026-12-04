"""Static dashboard routing and API isolation at the ASGI boundary."""

from fastapi.testclient import TestClient

from bond_engine.api.app import create_app


def test_deployed_dashboard_routes_are_isolated(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "main.js").write_text("export {};", encoding="utf-8")
    (tmp_path / "private.txt").write_text("private", encoding="utf-8")
    monkeypatch.setenv("BOND_ENGINE_FRONTEND_DIR", str(tmp_path))
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    html = client.get("/")
    assert html.status_code == 200
    for path in (
        "/pricing",
        "/demo-summary",
        "/cashflows",
        "/batch",
        "/risk",
        "/demand",
        "/market",
        "/performance",
        "/validation",
    ):
        assert client.get(path).content == html.content
    assert client.get("/assets/main.js").text == "export {};"
    for path in ("/assets/missing.js", "/assets/%2e%2e/private.txt", "/unknown"):
        assert client.get(path).status_code == 404
    assert client.get("/api/v1/missing").json()["error_code"] == "HTTP_404"
    assert client.post("/api/v1/price", json={}).status_code == 422
    assert client.get("/docs").status_code == 200
    assert "/pricing" not in client.get("/openapi.json").json()["paths"]


def test_api_starts_without_frontend(monkeypatch):
    monkeypatch.delenv("BOND_ENGINE_FRONTEND_DIR", raising=False)
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    assert client.get("/").status_code == 404
    assert client.get("/api/v1/health").status_code == 200


def test_execution_report_is_opt_in_read_only_and_uncached(tmp_path, monkeypatch):
    import json

    monkeypatch.delenv("BOND_ENGINE_EXECUTION_REPORT_DIR", raising=False)
    assert (
        TestClient(create_app(), base_url="http://127.0.0.1")
        .get("/api/v1/demo/execution")
        .status_code
        == 404
    )
    monkeypatch.setenv("BOND_ENGINE_EXECUTION_REPORT_DIR", str(tmp_path))
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    assert client.get("/api/v1/demo/execution").status_code == 404
    payload = {"schema_version": 1, "actual": "102.2346828352815474415585502"}
    (tmp_path / "report.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "private.txt").write_text("private", encoding="utf-8")
    response = client.get("/api/v1/demo/execution")
    assert response.json() == payload
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/api/v1/demo/execution", json={}).status_code == 405
    assert client.get("/api/v1/demo/private.txt").status_code == 404
    assert "/api/v1/demo/execution" not in client.get("/openapi.json").json()["paths"]
