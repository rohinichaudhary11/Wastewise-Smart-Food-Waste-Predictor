"""Independent XGBoost demand and waste forecasting pipelines."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from app.model_store import persist_outlet, restore_outlet

CAT_FEATURES = ["item_id", "item_category", "meal", "storage_condition"]
NUM_FEATURES = [
    "weekday", "month", "day_of_month", "is_weekend", "holiday", "exam", "event",
    "weekday_sin", "weekday_cos", "year_day_sin", "year_day_cos",
    "demand_per_customer_28", "waste_rate_28",
    "expected_customer_count", "selling_price", "preparation_cost", "capacity",
    "shelf_life_hours", "lag_previous", "lag_same_weekday", "rolling_mean_7",
    "rolling_mean_28", "rolling_median_7", "same_weekday_mean_4",
    "days_since_last", "previous_prepared", "previous_waste", "demand_variation",
]
FEATURES = CAT_FEATURES + NUM_FEATURES
MIN_RECORDS = int(os.getenv("MIN_MODEL_RECORDS", "28"))
LOWER_RECORDS = int(os.getenv("MIN_BASELINE_RECORDS", "7"))


def _get(record, field, default=None):
    return record.get(field, default) if isinstance(record, dict) else getattr(record, field, default)


def _day(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def _key(outlet_id: str) -> str:
    return hashlib.sha256(outlet_id.encode("utf-8")).hexdigest()


def model_root() -> Path:
    default = "/tmp/wastewise-models" if os.getenv("VERCEL") else str(Path(__file__).resolve().parents[1] / "models")
    root = Path(os.getenv("MODEL_DIR", default))
    root.mkdir(parents=True, exist_ok=True)
    return root


def _number(record, field, default=0.0):
    value = _get(record, field, default)
    return default if value is None else float(value)


def _target(record, task: str) -> float:
    prepared = max(0.0, _number(record, "prepared"))
    leftover = max(0.0, _number(record, "unserved_leftover"))
    plate_waste = max(0.0, _number(record, "plate_waste"))
    return max(0.0, prepared - leftover) if task == "demand" else max(0.0, leftover + plate_waste)


def _group_history(records, target_date, item_id, meal):
    rows = [row for row in records if str(_get(row, "item_id")) == item_id and _get(row, "meal") == meal and _day(_get(row, "date")) < target_date]
    return sorted(rows, key=lambda row: _day(_get(row, "date")))


def _feature_row(record, records, task: str, *, target_date=None, item_id=None, meal=None, context=None):
    target_date = target_date or _day(_get(record, "date"))
    item_id = item_id or str(_get(record, "item_id"))
    meal = meal or str(_get(record, "meal"))
    context = context or record
    group = _group_history(records, target_date, item_id, meal)
    demand_rows = [row for row in group if not bool(_get(row, "sold_out", False))]
    demands = [_target(row, "demand") for row in demand_rows]
    wastes = [_target(row, "waste") for row in group]
    prepared = [_number(row, "prepared") for row in group]
    demand_per_customer = [
        demand / _number(row, "expected_customer_count", _number(row, "customer_count"))
        for row, demand in zip(demand_rows, demands)
        if _number(row, "expected_customer_count", _number(row, "customer_count")) > 0
    ]
    waste_rates = [
        waste / _number(row, "prepared")
        for row, waste in zip(group, wastes)
        if _number(row, "prepared") > 0
    ]
    same_weekday = [_target(row, "demand") for row in demand_rows if _day(_get(row, "date")).weekday() == target_date.weekday()]
    recent = demands[-7:]
    prior_dates = [_day(_get(row, "date")) for row in group]
    day_of_year = target_date.timetuple().tm_yday
    weekday_angle = 2 * np.pi * target_date.weekday() / 7
    year_angle = 2 * np.pi * (day_of_year - 1) / (366 if target_date.year % 4 == 0 else 365)
    return {
        "item_id": item_id,
        "item_category": str(_get(context, "item_category", "Uncategorised") or "Uncategorised"),
        "meal": meal,
        "storage_condition": str(_get(context, "storage_condition", "ambient") or "ambient"),
        "weekday": target_date.weekday(), "month": target_date.month, "day_of_month": target_date.day,
        "is_weekend": int(target_date.weekday() >= 5), "holiday": int(bool(_get(context, "holiday", False))),
        "weekday_sin": float(np.sin(weekday_angle)), "weekday_cos": float(np.cos(weekday_angle)),
        "year_day_sin": float(np.sin(year_angle)), "year_day_cos": float(np.cos(year_angle)),
        "demand_per_customer_28": float(np.median(demand_per_customer[-28:])) if demand_per_customer else 0.0,
        "waste_rate_28": float(np.median(waste_rates[-28:])) if waste_rates else 0.0,
        "exam": int(bool(_get(context, "exam", False))), "event": int(bool(_get(context, "event", False))),
        "expected_customer_count": _number(context, "expected_customer_count", _number(context, "customer_count")),
        "selling_price": _number(context, "selling_price"), "preparation_cost": _number(context, "preparation_cost"),
        "capacity": _number(context, "capacity"), "shelf_life_hours": _number(context, "shelf_life_hours"),
        "lag_previous": demands[-1] if demands else 0.0,
        "lag_same_weekday": same_weekday[-1] if same_weekday else 0.0,
        "rolling_mean_7": float(np.mean(recent)) if recent else 0.0,
        "rolling_mean_28": float(np.mean(demands[-28:])) if demands else 0.0,
        "rolling_median_7": float(np.median(recent)) if recent else 0.0,
        "same_weekday_mean_4": float(np.mean(same_weekday[-4:])) if same_weekday else 0.0,
        "days_since_last": float((target_date - prior_dates[-1]).days) if prior_dates else 0.0,
        "previous_prepared": prepared[-1] if prepared else 0.0,
        "previous_waste": wastes[-1] if wastes else 0.0,
        "demand_variation": float(np.std(recent)) if len(recent) > 1 else 0.0,
    }


def _frame(records, task: str) -> pd.DataFrame:
    ordered = sorted(records, key=lambda row: _day(_get(row, "date")))
    rows = []
    for record in ordered:
        if task == "demand" and bool(_get(record, "sold_out", False)):
            continue
        row = _feature_row(record, ordered, task)
        row["date"] = _day(_get(record, "date"))
        row["target"] = _target(record, task)
        rows.append(row)
    return pd.DataFrame(rows, columns=[*FEATURES, "date", "target"])


def _metrics(actual, predicted) -> dict:
    y = np.asarray(actual, dtype=float)
    p = np.maximum(0.0, np.asarray(predicted, dtype=float))
    denominator = float(np.sum(np.abs(y)))
    return {"mae": float(mean_absolute_error(y, p)), "rmse": float(np.sqrt(mean_squared_error(y, p))), "r2": float(r2_score(y, p)) if len(y) > 1 else None, "wape": float(np.sum(np.abs(y - p)) / denominator) if denominator else None}


def _baseline(frame: pd.DataFrame) -> np.ndarray:
    return frame["lag_same_weekday"].where(frame["lag_same_weekday"] > 0, frame["rolling_mean_7"]).fillna(0).to_numpy(dtype=float)


def _preprocessor() -> ColumnTransformer:
    return ColumnTransformer([
        ("categorical", Pipeline([("impute", SimpleImputer(strategy="most_frequent")), ("encode", OneHotEncoder(handle_unknown="ignore"))]), CAT_FEATURES),
        ("numeric", SimpleImputer(strategy="median"), NUM_FEATURES),
    ])


def _candidate_params() -> list[dict]:
    return [
        {"n_estimators": 180, "max_depth": 3, "learning_rate": 0.05, "min_child_weight": 2, "subsample": 0.9, "colsample_bytree": 0.9},
        {"n_estimators": 260, "max_depth": 4, "learning_rate": 0.035, "min_child_weight": 3, "subsample": 0.9, "colsample_bytree": 0.85},
    ]


def _pipeline(params: dict) -> Pipeline:
    return Pipeline([("preprocess", _preprocessor()), ("model", XGBRegressor(objective="reg:squarederror", tree_method="hist", random_state=41, n_jobs=1, reg_lambda=1.0, **params))])


def _split(frame: pd.DataFrame):
    frame = frame.sort_values("date").reset_index(drop=True)
    dates = np.array(sorted(frame["date"].dropna().unique()))
    if len(dates) < 3:
        # Never split records from the same service date across folds. With
        # fewer than three dates there is no honest three-way evaluation.
        return frame, frame.iloc[0:0], frame.iloc[0:0]
    train_end = max(1, min(len(dates) - 2, int(len(dates) * 0.70)))
    validation_end = max(train_end + 1, min(len(dates) - 1, int(len(dates) * 0.85)))
    train_dates = set(dates[:train_end])
    validation_dates = set(dates[train_end:validation_end])
    test_dates = set(dates[validation_end:])
    return (
        frame.loc[frame["date"].isin(train_dates)],
        frame.loc[frame["date"].isin(validation_dates)],
        frame.loc[frame["date"].isin(test_dates)],
    )


def _date_range(frame: pd.DataFrame) -> dict | None:
    if frame.empty:
        return None
    dates = frame["date"]
    return {"start": min(dates).isoformat(), "end": max(dates).isoformat()}


def _fit_task(frame: pd.DataFrame, task: str, stage: Path) -> dict:
    if frame.empty:
        raise ValueError(f"No valid {task} records were supplied.")
    if len(frame) < 4:
        return {"task": task, "algorithm": "XGBoostRegressor", "features": FEATURES, "params": {}, "training_records": len(frame), "fit_records": len(frame), "validation_records": 0, "test_records": 0, "split_dates": {"train": _date_range(frame), "validation": None, "test": None}, "validation_metrics": {}, "test_metrics": {}, "baseline_metrics": {}, "baseline": "insufficient-history", "promoted": False, "residual_quantiles": {"p80": 0.0, "p90": 0.0}}
    train, validation, test = _split(frame)
    candidates = []
    for params in _candidate_params():
        candidate = _pipeline(params)
        candidate.fit(train[FEATURES], train["target"])
        predicted = np.maximum(0.0, candidate.predict(validation[FEATURES])) if len(validation) else np.array([])
        score = _metrics(validation["target"], predicted) if len(validation) else {"mae": float("inf")}
        candidates.append((score["mae"], params, candidate, score))
    candidates.sort(key=lambda row: row[0])
    _, params, selected, validation_metrics = candidates[0]
    baseline_metrics = _metrics(validation["target"], _baseline(validation)) if len(validation) else {}
    fit_frame = pd.concat([train, validation], ignore_index=True)
    selected.fit(fit_frame[FEATURES], fit_frame["target"])
    test_prediction = np.maximum(0.0, selected.predict(test[FEATURES])) if len(test) else np.array([])
    test_metrics = _metrics(test["target"], test_prediction) if len(test) else {}
    test_baseline_metrics = _metrics(test["target"], _baseline(test)) if len(test) else {}
    residuals = validation["target"].to_numpy(dtype=float) - np.maximum(0.0, candidates[0][2].predict(validation[FEATURES])) if len(validation) else np.array([0.0])
    residual_quantiles = {"p80": max(0.0, float(np.quantile(residuals, 0.8))), "p90": max(0.0, float(np.quantile(residuals, 0.9)))}
    joblib.dump({"pipeline": selected, "features": FEATURES, "task": task}, stage / f"{task}_xgboost_pipeline.joblib", compress=3)
    selected.named_steps["model"].get_booster().save_model(str(stage / f"{task}_xgboost_model.json"))
    return {"task": task, "algorithm": "XGBoostRegressor", "features": FEATURES, "params": params, "training_records": len(train), "fit_records": len(fit_frame), "validation_records": len(validation), "test_records": len(test), "split_dates": {"train": _date_range(train), "validation": _date_range(validation), "test": _date_range(test)}, "validation_metrics": validation_metrics, "test_metrics": test_metrics, "baseline_metrics": baseline_metrics, "test_baseline_metrics": test_baseline_metrics, "baseline": "same-weekday lag / seven-day rolling mean", "promoted": bool(validation_metrics.get("mae", float("inf")) <= baseline_metrics.get("mae", float("inf"))), "residual_quantiles": residual_quantiles}


def train_outlet(request):
    outlet_id = str(_get(request, "outlet_id"))
    records = list(_get(request, "records", []))
    dates = [_day(_get(row, "date")) for row in records]
    if not dates:
        raise ValueError("At least one dated record is required.")
    version = f"ww-xgb-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    outlet_hash = _key(outlet_id)
    root = model_root()
    restore_outlet(root, outlet_hash, force=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{outlet_hash}-", dir=root))
    try:
        demand = _frame(records, "demand")
        waste = _frame(records, "waste")
        tasks = {"demand": _fit_task(demand, "demand", stage), "waste": _fit_task(waste, "waste", stage)}
        manifest = {"outlet_id": outlet_id, "model_version": version, "algorithm": "XGBoostRegressor", "trained_at": datetime.now(UTC).isoformat(), "data_start": min(dates).isoformat(), "data_end": max(dates).isoformat(), "row_count": len(records), "dataset_source": "outlet historical records", "synthetic": False, "tasks": tasks}
        (stage / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
        destination = root / f"{outlet_hash}-{version}"
        stage.replace(destination)
        active = root / f"{outlet_hash}-active.json"
        tmp_active = active.with_suffix(".tmp")
        tmp_active.write_text(json.dumps({"directory": destination.name, "model_version": version}), encoding="utf-8")
        tmp_active.replace(active)
        persist_outlet(root, outlet_hash)
        confidence = "none" if tasks["demand"]["training_records"] < LOWER_RECORDS else ("high" if tasks["demand"]["promoted"] else "medium")
        return {key: value for key, value in manifest.items() if key != "tasks"} | {"tasks": tasks, "entries": [{"item_id": "all", "meal": "all", "promoted": tasks["demand"]["promoted"], "method": "xgboost_demand" if confidence != "none" else "insufficient-history", "confidence": confidence, "metrics": tasks["demand"]["test_metrics"], "baseline_metrics": tasks["demand"]["baseline_metrics"]}]}
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def model_metadata(outlet_id):
    outlet_hash = _key(str(outlet_id))
    root = model_root()
    restore_outlet(root, outlet_hash)
    active = root / f"{outlet_hash}-active.json"
    if not active.is_file():
        return {"outlet_id": str(outlet_id), "model": None, "history": []}
    pointer = json.loads(active.read_text(encoding="utf-8"))
    manifest = json.loads((root / pointer["directory"] / "manifest.json").read_text(encoding="utf-8"))
    history = []
    for path in root.glob(f"{outlet_hash}-ww-*"):
        candidate = path / "manifest.json"
        if candidate.is_file():
            history.append(json.loads(candidate.read_text(encoding="utf-8")))
    history.sort(key=lambda item: item["trained_at"], reverse=True)
    return {"outlet_id": str(outlet_id), "model": manifest, "history": history[:20]}


def _load_task(outlet_id: str, task: str):
    metadata = model_metadata(outlet_id)
    manifest = metadata.get("model")
    if not manifest:
        return None, None
    pointer = json.loads((model_root() / f"{_key(outlet_id)}-active.json").read_text(encoding="utf-8"))
    artifact = joblib.load(model_root() / pointer["directory"] / f"{task}_xgboost_pipeline.joblib")
    return artifact, manifest["tasks"][task]


def _prediction(request, task: str):
    outlet_id = str(_get(request, "outlet_id"))
    item_id = str(_get(request, "item_id"))
    meal = str(_get(request, "meal"))
    target_date = _day(_get(request, "prediction_date"))
    history = list(_get(request, "history", []))
    matching = [row for row in history if str(_get(row, "item_id")) == item_id and _get(row, "meal") == meal and _day(_get(row, "date")) < target_date]
    if task == "waste":
        waste_values = [_target(row, "waste") for row in matching]
        if len(waste_values) < MIN_RECORDS:
            if not waste_values:
                return {"prediction": None, "unit": "recorded serving unit", "method": "insufficient-history", "confidence": "none", "model_version": "insufficient-history", "history_count": 0, "reasons": ["No prior service records are available for a waste estimate."]}
            recent_waste = waste_values[-28:]
            return {"prediction": float(np.median(recent_waste)), "p80": float(np.quantile(recent_waste, 0.8)), "p90": float(np.quantile(recent_waste, 0.9)), "unit": "recorded serving unit", "method": "historical_waste_median", "confidence": "low", "model_version": "waste-baseline-v1", "history_count": len(waste_values), "reasons": [f"Historical waste median used because fewer than {MIN_RECORDS} matching records are available for XGBoost."]}
    if task == "demand":
        usable = [row for row in matching if not bool(_get(row, "sold_out", False))]
        demands = [_target(row, "demand") for row in usable]
        if len(usable) < LOWER_RECORDS:
            estimate = _get(request, "manual_estimate")
            value = float(estimate) if estimate is not None else None
            return {"p50": value, "p80": value, "p90": value, "method": "manual_estimate", "confidence": "none", "model_version": "manual-estimate" if value is not None else "insufficient-history", "unit": "recorded serving unit", "reasons": [f"Manager estimate used because fewer than {LOWER_RECORDS} uncensored records are available." if value is not None else f"Fewer than {LOWER_RECORDS} uncensored records are available; enter a manager estimate."]}
        if len(usable) < MIN_RECORDS:
            same_weekday = [_target(row, "demand") for row in usable if _day(_get(row, "date")).weekday() == target_date.weekday()]
            center = float(np.median(same_weekday[-4:] if same_weekday else demands[-7:]))
            p80, p90 = np.quantile(demands, [0.8, 0.9])
            return {"p50": center, "p80": max(center, float(p80)), "p90": max(center, float(p90)), "method": "same_weekday_median", "confidence": "low", "model_version": "baseline-v1", "unit": "recorded serving unit", "reasons": [f"Baseline retained until {MIN_RECORDS} uncensored records are available for XGBoost."]}
    artifact, task_info = _load_task(outlet_id, task)
    if artifact is None:
        if task == "waste":
            waste_values = [_target(row, "waste") for row in matching[-28:]]
            return {"prediction": float(np.median(waste_values)), "p80": float(np.quantile(waste_values, 0.8)), "p90": float(np.quantile(waste_values, 0.9)), "unit": "recorded serving unit", "method": "historical_waste_median", "confidence": "low", "model_version": "waste-baseline-v1", "history_count": len(matching), "reasons": ["Historical waste median used because no trained waste model is available."]}
        raise ValueError("No trained XGBoost model is available. Train the outlet model first.")
    features = _feature_row(request, history, task, target_date=target_date, item_id=item_id, meal=meal, context=request)
    value = max(0.0, float(artifact["pipeline"].predict(pd.DataFrame([features], columns=FEATURES))[0]))
    version = model_metadata(outlet_id)["model"]["model_version"]
    if task == "demand":
        p80 = value + task_info["residual_quantiles"]["p80"]
        p90 = value + task_info["residual_quantiles"]["p90"]
        return {"p50": value, "p80": max(value, p80), "p90": max(p80, p90), "method": "xgboost_demand", "confidence": "high" if task_info["promoted"] else "medium", "model_version": version, "unit": "recorded serving unit", "reasons": ["Independent XGBoost demand model trained with chronological validation."]}
    return {"prediction": value, "unit": "recorded serving unit", "method": "xgboost_waste", "confidence": "high" if task_info["promoted"] else "medium", "model_version": version, "reasons": ["Independent XGBoost waste model predicts unserved leftovers plus plate waste."]}


def predict(request):
    return _prediction(request, "demand")


def predict_demand(request):
    return _prediction(request, "demand")


def predict_waste(request):
    return _prediction(request, "waste")


def model_metrics(outlet_id):
    metadata = model_metadata(outlet_id)
    model = metadata.get("model") or {}
    return {"outlet_id": str(outlet_id), "model_version": model.get("model_version"), "metrics": model.get("tasks", {})}
