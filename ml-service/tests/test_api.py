from datetime import date, timedelta

import anyio
from app.main import app
from httpx import ASGITransport, AsyncClient

KEY = {"X-Internal-API-Key": "test-only-internal-key"}


def api(method, path, **kwargs):
    async def send_request():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return anyio.run(send_request)


def _records(count=36):
    start = date(2025, 1, 1)
    records = []
    for offset in range(count):
        demand = 42 + (offset % 7) * 3 + (offset // 7) % 3
        records.append({
            "date": (start + timedelta(days=offset)).isoformat(), "item_id": "rice-id", "meal": "lunch",
            "prepared": demand + 8, "unserved_leftover": 8, "plate_waste": 1,
            "sold_out": offset in {8, 21}, "item_category": "Rice and Biryani",
            "selling_price": 120, "preparation_cost": 45, "shelf_life_hours": 8,
            "holiday": False, "exam": offset in {15, 16}, "event": False, "customer_count": 100,
        })
    return records


def test_health_is_public_and_mutating_model_api_requires_internal_key(monkeypatch):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    assert api("GET", "/health").json() == {"status": "ok", "service": "wastewise-ml"}
    response = api("POST", "/train", json={"outlet_id": "outlet-a", "records": _records()})
    assert response.status_code == 401


def test_training_saves_independent_xgboost_models_and_both_prediction_apis(monkeypatch, tmp_path):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    trained = api("POST", "/train", headers=KEY, json={"outlet_id": "outlet-a", "records": _records()})
    assert trained.status_code == 200, trained.text
    manifest = trained.json()["data"]
    assert manifest["algorithm"] == "XGBoostRegressor"
    assert set(manifest["tasks"]) == {"demand", "waste"}
    assert manifest["tasks"]["demand"]["test_metrics"]["mae"] >= 0
    assert manifest["tasks"]["waste"]["test_metrics"]["mae"] >= 0
    for task in manifest["tasks"].values():
        assert {"mae", "rmse", "r2"}.issubset(task["test_metrics"])
        assert {"mae", "rmse", "r2"}.issubset(task["test_baseline_metrics"])
        assert task["fit_records"] == task["training_records"] + task["validation_records"]
        assert task["split_dates"]["train"]["end"] < task["split_dates"]["validation"]["start"]
        assert task["split_dates"]["validation"]["end"] < task["split_dates"]["test"]["start"]
    prediction_body = {"outlet_id": "outlet-a", "item_id": "rice-id", "meal": "lunch", "prediction_date": "2025-02-06", "history": _records(), "expected_customer_count": 80, "item_category": "Rice and Biryani"}
    demand = api("POST", "/predict/demand", headers=KEY, json=prediction_body)
    waste = api("POST", "/predict/waste", headers=KEY, json=prediction_body)
    assert demand.status_code == 200, demand.text
    assert waste.status_code == 200, waste.text
    demand_result = demand.json()["data"]
    waste_result = waste.json()["data"]
    assert 0 <= demand_result["p50"] <= demand_result["p80"] <= demand_result["p90"]
    assert waste_result["prediction"] >= 0
    assert waste_result["method"] == "xgboost_waste"
    info = api("GET", "/model/info?outlet_id=outlet-a", headers=KEY)
    assert info.status_code == 200


def test_cold_start_preserves_manager_estimate_and_baseline(monkeypatch, tmp_path):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    cold = api("POST", "/predict", headers=KEY, json={"outlet_id": "outlet-b", "item_id": "new-item", "meal": "dinner", "prediction_date": "2025-01-08", "history": _records(6), "manual_estimate": 25})
    assert cold.status_code == 200
    assert cold.json()["data"]["p50"] == 25
    baseline = api("POST", "/predict", headers=KEY, json={"outlet_id": "outlet-b", "item_id": "rice-id", "meal": "lunch", "prediction_date": "2025-01-15", "history": _records(14)})
    assert baseline.status_code == 200
    assert baseline.json()["data"]["model_version"] == "baseline-v1"


def test_training_rejects_inconsistent_or_duplicate_service_records(monkeypatch):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    invalid = _records(1)
    invalid[0]["unserved_leftover"] = invalid[0]["prepared"] + 1
    response = api("POST", "/train", headers=KEY, json={"outlet_id": "outlet-a", "records": invalid})
    assert response.status_code == 422

    duplicate = _records(1) * 2
    response = api("POST", "/train", headers=KEY, json={"outlet_id": "outlet-a", "records": duplicate})
    assert response.status_code == 422


def test_prediction_rejects_history_on_or_after_prediction_date(monkeypatch):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    request = {"outlet_id": "outlet-a", "item_id": "rice-id", "meal": "lunch", "prediction_date": "2025-01-08", "history": _records(8)}
    response = api("POST", "/predict/demand", headers=KEY, json=request)
    assert response.status_code == 422


def test_waste_prediction_has_explicit_cold_start_and_historical_fallback(monkeypatch):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-only-internal-key")
    body = {"outlet_id": "new-outlet", "item_id": "rice-id", "meal": "lunch", "prediction_date": "2025-01-10", "history": []}
    empty = api("POST", "/predict/waste", headers=KEY, json=body)
    assert empty.status_code == 200
    assert empty.json()["data"]["prediction"] is None
    assert empty.json()["data"]["confidence"] == "none"

    body["history"] = _records(6)
    historical = api("POST", "/predict/waste", headers=KEY, json=body)
    assert historical.status_code == 200
    result = historical.json()["data"]
    assert result["prediction"] >= 0
    assert result["method"] == "historical_waste_median"
    assert result["confidence"] == "low"
