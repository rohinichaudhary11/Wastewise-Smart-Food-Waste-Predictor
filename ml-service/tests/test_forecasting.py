from datetime import date, timedelta

import pandas as pd

from app.forecasting import _metrics, _split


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


def test_metrics_report_mae_rmse_and_r2_for_held_out_rows():
    result = _metrics([1, 2, 3], [1, 2, 4])

    assert result["mae"] == 1 / 3
    assert result["rmse"] > result["mae"]
    assert result["r2"] < 1


def test_metrics_leave_r2_undefined_for_single_observation():
    assert _metrics([2], [1])["r2"] is None
