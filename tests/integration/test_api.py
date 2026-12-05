"""Integration tests for the FastAPI REST API against the real pricing engine."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from bond_engine.api import create_app
from bond_engine.api.services import (
    get_sample_bonds,
    get_sample_market_snapshot,
    get_sample_valuation_context,
)
from bond_engine.market_data import MarketDataStore
from bond_engine.pricing import price_bond
from bond_engine.schedules import generate_cash_flows


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(), base_url="http://127.0.0.1")


def test_calculations_require_trusted_host_and_browser_origin(client: TestClient) -> None:
    payload = {"bond": client.get("/api/v1/samples").json()["bonds"][0]}
    assert client.get("/api/v1/health", headers={"Host": "untrusted.example"}).status_code == 400
    for origin in ("null", "https://untrusted.example", "http://127.0.0.1:9999"):
        rejected = client.post("/api/v1/price", json=payload, headers={"Origin": origin})
        assert rejected.status_code == 403
        assert rejected.json()["error_code"] == "ORIGIN_NOT_ALLOWED"
    for origin in ("http://127.0.0.1:18123", "http://localhost:5173"):
        accepted = client.post(
            "/api/v1/price",
            json=payload,
            headers={"Host": "127.0.0.1:18123", "Origin": origin},
        )
        assert accepted.status_code == 200


def test_api_bounds_schedule_work_and_json_nesting(client: TestClient) -> None:
    bond = client.get("/api/v1/samples").json()["bonds"][0]
    too_long = dict(bond, maturity_date="9900-06-15")
    assert client.post("/api/v1/price", json={"bond": too_long}).status_code == 422
    long_bond = dict(bond, maturity_date="2990-06-15")
    response = client.post(
        "/api/v1/batch", json={"bonds": [long_bond] * 105, "include_details": True}
    )
    assert response.status_code == 422
    assert response.json()["error_code"] == "PORTFOLIO_WORK_LIMIT_EXCEEDED"
    response = client.post(
        "/api/v1/price",
        content="[" * 1500 + "0" + "]" * 1500,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code in (400, 422)  # Parser or request-schema rejection.


@pytest.mark.integration
def test_health_capabilities_benchmarks_and_validation(client: TestClient) -> None:
    """System metadata endpoints return valid phase, capabilities, and Phase 9 evidence."""
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    caps = client.get("/api/v1/capabilities")
    assert caps.status_code == 200
    assert caps.json()["pricing_implemented"] is True
    assert "FIXED_RATE" in caps.json()["supported_bond_types"]

    bench = client.get("/api/v1/benchmarks")
    assert bench.status_code == 200
    assert len(bench.json()["workloads"]) == 10
    assert bench.json()["numerical_verification"]["total_compared_positions"] == 222220

    val = client.get("/api/v1/validation")
    assert val.status_code == 200
    assert val.json()["historical_phase9_counts"]["total_tests_passed"] == 367
    assert val.json()["historical_phase9_counts"]["quantlib_reference_cases"] == 97


@pytest.mark.integration
def test_sample_endpoints_and_openapi(client: TestClient) -> None:
    """Sample endpoints and OpenAPI schema load cleanly."""
    assert client.get("/openapi.json").status_code == 200

    all_samples = client.get("/api/v1/samples")
    assert all_samples.status_code == 200
    body = all_samples.json()
    assert len(body["bonds"]) == 10
    assert body["market"]["snapshot_id"] == "SYNTH-SNAP-2026-06-15"

    assert client.get("/api/v1/samples/bonds").json()["count"] == 10
    assert client.get("/api/v1/samples/market").json()["snapshot_id"] == "SYNTH-SNAP-2026-06-15"
    assert client.get("/api/v1/samples/context").json()["valuation_date"] == "2026-06-15"


@pytest.mark.integration
def test_validate_json_and_csv(client: TestClient) -> None:
    """Validation endpoint accepts JSON and CSV bond inputs and checks snapshot alignment."""
    samples = client.get("/api/v1/samples").json()
    res = client.post(
        "/api/v1/validate",
        json={
            "bonds": samples["bonds"],
            "market": samples["market"],
            "context": samples["context"],
        },
    )
    assert res.status_code == 200
    assert res.json()["valid"] is True
    assert res.json()["bonds_count"] == 10

    csv_text = (
        "bond_id,bond_type,currency,face_value,issue_date,maturity_date,coupon_rate,"
        "coupon_frequency,day_count,business_day,calendar_id,settlement_lag\n"
        "CSV-1,FIXED_RATE,USD,1000.00,2024-06-15,2029-06-15,0.0525,ANNUAL,ACT/ACT ISDA,"
        "MODIFIED_FOLLOWING,USNY,2\n"
    )
    csv_res = client.post("/api/v1/validate", json={"bonds_csv": csv_text})
    assert csv_res.status_code == 200
    assert csv_res.json()["bonds_count"] == 1


@pytest.mark.integration
def test_price_fixed_zero_frn_and_engine_equivalence(client: TestClient) -> None:
    """API /price matches direct engine Decimal output across fixed, zero, and FRN bonds."""
    samples = client.get("/api/v1/samples").json()
    sample_bonds = get_sample_bonds()
    store = MarketDataStore(get_sample_market_snapshot())
    ctx = get_sample_valuation_context()

    # 0: fixed, 3: zero, 4: FRN
    for idx in (0, 3, 4):
        bond_json = samples["bonds"][idx]
        api_res = client.post("/api/v1/price", json={"bond": bond_json})
        assert api_res.status_code == 200
        api_data = api_res.json()["result"]

        direct = price_bond(sample_bonds[idx], store, ctx)
        assert api_data["bond_id"] == direct.bond_id
        assert api_data["dirty_monetary_price"] == str(direct.dirty_monetary_price)
        assert api_data["clean_monetary_price"] == str(direct.clean_monetary_price)
        assert api_data["accrued_interest"] == str(direct.accrued_interest)
        assert api_data["dirty_per_100"] == str(direct.dirty_per_100)
        assert api_data["clean_per_100"] == str(direct.clean_per_100)
        assert api_data["eligible_cash_flow_count"] == direct.eligible_cash_flow_count

    # Explicit yield pricing
    yield_res = client.post(
        "/api/v1/price",
        json={
            "bond": samples["bonds"][0],
            "annual_yield": "0.06",
            "yield_day_count": "ACT/365F",
            "yield_compounding": "PERIODIC",
            "compounding_frequency": 2,
        },
    )
    assert yield_res.status_code == 200
    assert yield_res.json()["result"]["method"] == "EXPLICIT_YIELD"


@pytest.mark.integration
def test_decimal_safe_json_precision_and_cashflows(client: TestClient) -> None:
    """Decimal strings and numeric literals preserve precision; cashflows match engine."""
    samples = client.get("/api/v1/samples").json()
    bond = dict(samples["bonds"][0])
    bond["face_value"] = "1000.123456789012345678"

    res = client.post(
        "/api/v1/price",
        json={
            "bond": bond,
            "annual_yield": "0.05",
            "yield_day_count": "ACT/365F",
            "compounding_frequency": 1,
        },
    )
    assert res.status_code == 200
    assert res.json()["result"]["face_value"] == "1000.123456789012345678"

    cf_res = client.post("/api/v1/cashflows", json={"bond": samples["bonds"][4]})
    assert cf_res.status_code == 200
    direct_flows = generate_cash_flows(
        get_sample_bonds()[4],
        market=MarketDataStore(get_sample_market_snapshot()),
        context=get_sample_valuation_context(),
    )
    assert cf_res.json()["eligible_count"] == len(direct_flows)
    assert cf_res.json()["cash_flows"][0]["amount"] == str(direct_flows[0].amount)


@pytest.mark.integration
def test_batch_modes_and_duplicate_positions(client: TestClient) -> None:
    """Batch endpoint handles reference/optimized/auto modes and duplicate bond IDs."""
    samples = client.get("/api/v1/samples").json()
    bonds_with_dup = [*samples["bonds"], samples["bonds"][0]]

    for mode in ("reference", "optimized", "auto"):
        res = client.post(
            "/api/v1/batch",
            json={"bonds": bonds_with_dup, "mode": mode, "chunk_size": 4},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total_positions"] == 11
        assert body["succeeded_positions"] == 11
        assert body["failed_positions"] == 0
        assert (
            body["rows"][0]["price"]["dirty_monetary_price"]
            == body["rows"][10]["price"]["dirty_monetary_price"]
        )


@pytest.mark.integration
def test_structured_errors(client: TestClient) -> None:
    """Invalid inputs, missing curves/fixings, and malformed JSON return structured errors."""
    samples = client.get("/api/v1/samples").json()

    # Missing currency curve
    bad_ccy = dict(samples["bonds"][0])
    bad_ccy["currency"] = "GBP"
    r1 = client.post("/api/v1/price", json={"bond": bad_ccy})
    assert r1.status_code == 404
    assert r1.json()["error_code"] == "MISSING_MARKET_CURVE"

    # Missing historical fixing
    bad_frn = dict(samples["bonds"][4])
    bad_frn["issue_date"] = "2026-05-01"
    bad_frn["maturity_date"] = "2028-05-01"
    r2 = client.post("/api/v1/price", json={"bond": bad_frn})
    assert r2.status_code == 404
    assert r2.json()["error_code"] == "MISSING_HISTORICAL_FIXING"

    # Invalid bond terms
    bad_face = dict(samples["bonds"][0])
    bad_face["face_value"] = "-100"
    r3 = client.post("/api/v1/price", json={"bond": bad_face})
    assert r3.status_code == 422
    assert r3.json()["error_code"] == "VALIDATION_ERROR"

    # Malformed JSON NaN
    r4 = client.post(
        "/api/v1/price",
        content='{"bond": {"face_value": NaN}}',
        headers={"Content-Type": "application/json"},
    )
    assert r4.status_code == 400
    assert r4.json()["error_code"] == "INPUT_PARSING_ERROR"


@pytest.mark.integration
def test_analytics_scenarios_and_demand_endpoints(client: TestClient) -> None:
    """Verify risk scenarios, demand estimates and missing-model status."""
    samples = client.get("/api/v1/samples").json()

    ana = client.post(
        "/api/v1/analytics",
        json={
            "bond": samples["bonds"][0],
            "yield_day_count": "ACT/365F",
            "yield_compounding": "PERIODIC",
            "compounding_frequency": 2,
        },
    )
    assert ana.status_code == 200
    assert ana.json()["result"]["implied_yield"]["status"] == "CONVERGED"
    assert len(ana.json()["result"]["yield_scenarios"]) == 9

    scen = client.post(
        "/api/v1/scenarios",
        json={
            "bond": samples["bonds"][0],
            "yield_day_count": "ACT/365F",
            "compounding_frequency": 2,
            "shocks_bps": ["-100", "0", "100"],
        },
    )
    assert scen.status_code == 200
    assert len(scen.json()["result"]["yield_scenarios"]) == 3

    ev = client.post(
        "/api/v1/demand/evaluate",
        json={"model": samples["demand_models"][0], "price": "100", "shocks": ["-10", "0", "10"]},
    )
    assert ev.status_code == 200
    assert ev.json()["estimate"]["quantity"] == "8400"
    assert len(ev.json()["scenarios"]) == 3

    arc = client.post(
        "/api/v1/demand/arc",
        json={"series": samples["demand_observations"][0], "first_id": "A", "second_id": "B"},
    )
    assert arc.status_code == 200
    assert Decimal(arc.json()["elasticity"]) < 0

    fit = client.post(
        "/api/v1/demand/fit",
        json={"series": samples["demand_observations"][1], "predict_price": "100"},
    )
    assert fit.status_code == 200
    assert fit.json()["fit"]["sample_size"] == 6
    assert "prediction" in fit.json()

    port = client.post(
        "/api/v1/demand/portfolio",
        json={
            "fit_series_ids": ["noisy-unit"],
            "rate_shocks_bps": ["-100", "0", "100"],
        },
    )
    assert port.status_code == 200
    rows = port.json()["bonds"]
    assert len(rows) == 10
    statuses = {r["pricing"]["bond_id"]: r["status"] for r in rows}
    assert statuses["SYNTH-USD-FIXED-ANNUAL-01"] == "AVAILABLE"
    assert statuses["SYNTH-USD-FIXED-SEMI-02"] == "NO_MODEL"


def test_wire_decimal_tokens_and_duplicate_keys(client):
    import json

    bond = client.get("/api/v1/samples/bonds").json()["bonds"][0]
    bond["face_value"] = "raw-token"
    raw = json.dumps({"bond": bond}).replace('"raw-token"', "1000.123456789012345678901")
    headers = {"Content-Type": "application/vnd.bond+json"}
    result = client.post("/api/v1/price", content=raw, headers=headers)
    assert result.status_code == 200
    assert result.json()["result"]["face_value"] == "1000.123456789012345678901"
    duplicate = client.post("/api/v1/validate", content='{"bonds":[],"bonds":[]}', headers=headers)
    assert duplicate.status_code == 400
    assert duplicate.json()["error_code"] == "INPUT_PARSING_ERROR"


def test_limits_and_cors(monkeypatch):
    from threading import BoundedSemaphore

    from bond_engine.api import transport
    from bond_engine.api.config import MAX_CONCURRENT_CPU_JOBS, MAX_PORTFOLIO_BONDS

    client = TestClient(create_app(), base_url="http://127.0.0.1")
    url = "/api/v1/validate"
    headers = {"Origin": "http://localhost:5173", "Content-Type": "application/json"}
    bond = client.get("/api/v1/samples/bonds").json()["bonds"][3]
    too_many = client.post(url, json={"bonds": [bond] * (MAX_PORTFOLIO_BONDS + 1)})
    assert too_many.json()["error_code"] == "PORTFOLIO_LIMIT_EXCEEDED"
    slots = BoundedSemaphore(MAX_CONCURRENT_CPU_JOBS)
    for _ in range(MAX_CONCURRENT_CPU_JOBS):
        slots.acquire()
    monkeypatch.setattr(client.app.state, "cpu_slots", slots)
    assert client.post(url, json={"bonds": []}).status_code == 429
    assert client.get("/api/v1/health").status_code == 200
    slots.release()
    monkeypatch.setattr(transport, "MAX_REQUEST_BODY_BYTES", 12)
    oversized = client.post(url, content=iter([b'{"bonds":', b" [] }"]), headers=headers)
    assert oversized.status_code == 413
    assert oversized.headers["access-control-allow-origin"] == headers["Origin"]
    assert client.post(url, json={"bonds": []}).status_code == 200
    assert (
        "access-control-allow-origin"
        not in client.get("/api/v1/health", headers={"Origin": "http://unlisted.local"}).headers
    )


def test_batch_fallback_inactive_and_financial_failures(client):
    sample = client.get("/api/v1/samples").json()
    zero = sample["bonds"][3]
    inactive = zero | {"maturity_date": "2026-01-10"}
    ctx = sample["context"] | {"yield_day_count": "ACT/365F"}
    fallback = client.post(
        "/api/v1/batch",
        json={
            "bonds": [zero, inactive],
            "context": ctx,
            "annual_yield": "0.05",
            "compounding_frequency": 2,
        },
    ).json()
    assert fallback["fallback_reasons"] == {"EXPLICIT_YIELD_REFERENCE_ONLY": 2}
    assert fallback["rows"][1]["price"]["status"] == "INACTIVE"
    assert Decimal(fallback["rows"][1]["price"]["dirty_per_100"]) == 0
    failed = client.post("/api/v1/batch", json={"bonds": [zero | {"currency": "GBP"}]}).json()
    assert failed["failed_positions"] == 1 and failed["throughput_bonds_per_sec"] == 0
    assert failed["rows"][0]["price"] is None
    assert client.post("/api/v1/batch", json={"bonds": []}).json()["rows"] == []
    mismatch = client.post(
        "/api/v1/price", json={"bond": zero, "context": ctx | {"snapshot_id": "wrong"}}
    )
    assert mismatch.json()["error_code"] == "INVALID_MARKET_DATA"
    bad_yield = client.post(
        "/api/v1/price",
        json={"bond": zero, "context": ctx, "annual_yield": "-2", "compounding_frequency": 2},
    )
    assert bad_yield.json()["error_code"] == "NUMERICAL_DOMAIN_ERROR"


def test_risk_and_demand_match_engine(client):
    from bond_engine.analytics import analyze_bond
    from bond_engine.api.serialization import serialize_value
    from bond_engine.api.services import get_sample_demand_models, get_sample_demand_series
    from bond_engine.demand import evaluate_demand, fit_log_log
    from bond_engine.models.enums import DayCountConvention

    sample = client.get("/api/v1/samples").json()
    context = get_sample_valuation_context().model_copy(
        update={"yield_day_count": DayCountConvention.ACT_365F}
    )
    reference = analyze_bond(
        get_sample_bonds()[0],
        MarketDataStore(get_sample_market_snapshot()),
        context,
        compounding_frequency=2,
        shocks=(Decimal(0), Decimal(100)),
    )
    expected = serialize_value(reference)
    del expected["base_price"]["accruals"], expected["base_price"]["present_values"]
    payload = {
        "bond": sample["bonds"][0],
        "yield_day_count": "ACT/365F",
        "compounding_frequency": 2,
        "shocks_bps": ["0", "100"],
    }
    assert client.post("/api/v1/scenarios", json=payload).json()["result"] == expected
    estimate = client.post(
        "/api/v1/demand/evaluate", json={"model": sample["demand_models"][0], "price": "100"}
    ).json()
    assert estimate["estimate"] == serialize_value(
        evaluate_demand(get_sample_demand_models()[0], Decimal(100))
    )
    assert client.post(
        "/api/v1/demand/fit", json={"series": sample["demand_observations"][1]}
    ).json()["fit"] == serialize_value(fit_log_log(get_sample_demand_series()[1]))


def test_shared_yield_overrides_are_validated_and_immutable():
    from bond_engine.api.services import apply_yield_overrides
    from bond_engine.models.enums import CompoundingConvention, DayCountConvention

    context = get_sample_valuation_context()
    assert apply_yield_overrides(context, None, None) is context
    changed = apply_yield_overrides(
        context, DayCountConvention.ACT_360, CompoundingConvention.SIMPLE
    )
    assert changed.yield_day_count is DayCountConvention.ACT_360
    assert changed.yield_compounding is CompoundingConvention.SIMPLE
    assert changed.model_dump(
        exclude={"yield_day_count", "yield_compounding"}
    ) == context.model_dump(exclude={"yield_day_count", "yield_compounding"})


@pytest.mark.integration
@pytest.mark.parametrize(
    ("overrides", "expected_status", "expected_code"),
    [
        ({}, 200, None),
        ({"stub_convention": "LONG_FRONT"}, 422, "INVALID_BOND_TERMS"),
        ({"stub_convention": "LONG_FRONT", "issue_date": "2021-07-15"}, 200, None),
        ({"first_coupon_date": "2025-06-15"}, 200, None),
        ({"first_coupon_date": "2023-06-15"}, 422, "VALIDATION_ERROR"),
    ],
)
def test_opt_in_schedule_validation(
    client: TestClient,
    overrides: dict[str, str],
    expected_status: int,
    expected_code: str | None,
) -> None:
    bond = client.get("/api/v1/samples").json()["bonds"][0] | overrides
    result = client.post("/api/v1/validate", json={"bonds": [bond], "check_schedules": True})
    assert result.status_code == expected_status
    if expected_code:
        assert result.json()["error_code"] == expected_code
    if expected_code == "INVALID_BOND_TERMS":
        dto_only = client.post("/api/v1/validate", json={"bonds": [bond]})
        assert dto_only.status_code == 200
        assert "no partial period" in result.json()["message"]
