from datetime import date, timedelta

import pandas as pd
from app.forecasting import _feature_row, _metrics, _split


def test_chronological_split_keeps_each_service_date_in_one_fold():
    start = date(2025, 1, 1)
    frame = pd.DataFrame(
        [
            {"date": start + timedelta(days=day), "item": item, "target": day + item}
            for day in range(30)
            for item in range(12)
        ]
    )

    train, validation, test = _split(frame)
    folds = [set(fold["date"]) for fold in (train, validation, test)]

    assert all(folds)
    assert not (folds[0] & folds[1] or folds[0] & folds[2] or folds[1] & folds[2])
    assert max(folds[0]) < min(folds[1]) < max(folds[1]) < min(folds[2])
    assert len(train) + len(validation) + len(test) == len(frame)


def test_short_history_is_not_split_within_service_dates():
    frame = pd.DataFrame([{"date": day, "item": item, "target": 1} for day in (date(2025, 1, 1), date(2025, 1, 2)) for item in range(8)])

    train, validation, test = _split(frame)

    assert len(train) == len(frame)
    assert validation.empty and test.empty


def test_metrics_report_mae_rmse_and_r2_for_held_out_rows():
    result = _metrics([1, 2, 3], [1, 2, 4])

    assert result["mae"] == 1 / 3
    assert result["rmse"] > result["mae"]
    assert result["r2"] < 1


def test_metrics_leave_r2_undefined_for_single_observation():
    assert _metrics([2], [1])["r2"] is None


def test_features_are_calendar_cyclical_and_use_only_prior_item_history():
    history = [
        {"date": "2025-01-01", "item_id": "rice", "meal": "lunch", "prepared": 20, "unserved_leftover": 4},
        {"date": "2025-01-08", "item_id": "rice", "meal": "lunch", "prepared": 30, "unserved_leftover": 5},
        {"date": "2025-01-14", "item_id": "dal", "meal": "lunch", "prepared": 90, "unserved_leftover": 8},
    ]
    record = {"date": "2025-01-15", "item_id": "rice", "meal": "lunch"}

    features = _feature_row(record, history, "demand")

    assert features["lag_previous"] == 25
    assert features["same_weekday_mean_4"] == 20.5
    assert features["days_since_last"] == 7
    assert abs(features["weekday_sin"]) <= 1
    assert abs(features["year_day_cos"]) <= 1


def test_features_capture_historical_per_customer_demand_and_waste_rate():
    history = [
        {"date": "2025-01-01", "item_id": "rice", "meal": "lunch", "prepared": 20, "unserved_leftover": 4, "plate_waste": 2, "expected_customer_count": 10},
        {"date": "2025-01-02", "item_id": "rice", "meal": "lunch", "prepared": 30, "unserved_leftover": 6, "plate_waste": 0, "expected_customer_count": 12},
    ]
    record = {"date": "2025-01-03", "item_id": "rice", "meal": "lunch"}

    features = _feature_row(record, history, "demand")

    assert features["demand_per_customer_28"] == 1.8
    assert features["waste_rate_28"] == 0.25
