"""Exercise the same three sample bond families through both portfolio input formats."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from bond_engine.api import create_app
from bond_engine.api.serialization import serialize_value
from bond_engine.api.services import get_sample_bonds
from bond_engine.market_data.ingestion import _BOND_CSV_COLUMNS, parse_bonds_csv


def test_equivalent_portfolio_json_and_csv_on_real_batch_api():
    portfolio = tuple(get_sample_bonds()[index] for index in (0, 3, 4))
    # Deliberately retain a notional with more digits than binary64 can preserve.
    rows = serialize_value(portfolio)
    rows[0]["face_value"] = "1000.123456789012345678901"
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=sorted(_BOND_CSV_COLUMNS))
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue()
    parsed = parse_bonds_csv(raw)
    assert serialize_value(parsed) == rows
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    settings = {"mode": "reference", "include_details": True}
    left = client.post("/api/v1/batch", json=settings | {"bonds": rows})
    right = client.post("/api/v1/batch", json=settings | {"bonds_csv": raw})
    assert left.status_code == right.status_code == 200
    assert left.json()["rows"] == right.json()["rows"]
    assert left.json()["path_counts"] == {"DECIMAL_REFERENCE": 3}
    assert left.json()["rows"][0]["price"]["face_value"] == rows[0]["face_value"]


@pytest.mark.parametrize("kind", ["unknown_column", "malformed", "unsupported_type"])
def test_invalid_portfolio_csv_reports_the_parse_failure(kind):
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    header = (
        "bond_id,bond_type,currency,face_value,issue_date,maturity_date,"
        "day_count,business_day,calendar_id,settlement_lag,coupon_frequency"
    )
    row = "TEST,ZERO_COUPON,USD,1000,2024-01-10,2028-01-10,ACT/365F,FOLLOWING,SYNTH_USD,2,ZERO"
    raw = {
        "unknown_column": header + ",bad\n" + row + ",yes",
        "malformed": header + '\n"unterminated',
        "unsupported_type": header + "\n" + row.replace("ZERO_COUPON", "UNKNOWN"),
    }[kind]
    response = client.post("/api/v1/validate", json={"bonds_csv": raw})
    assert response.status_code in (400, 422)
    assert response.json()["message"]
