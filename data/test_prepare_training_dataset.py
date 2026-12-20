import json

import pandas as pd
from prepare_training_dataset import prepare


def test_preparation_defaults_optional_fields_and_derives_targets(tmp_path):
    source = tmp_path / "source.csv"
    output = tmp_path / "clean.csv"
    pd.DataFrame(
        [
            {"date": "2025-01-01", "item_id": "rice", "item_category": "Rice", "meal": "lunch", "prepared_quantity": 20, "sold_quantity": 15, "leftover_quantity": 5},
            {"date": "2025-01-02", "item_id": "rice", "item_category": "Rice", "meal": "lunch", "prepared_quantity": 10, "sold_quantity": 15, "leftover_quantity": 1},
        ]
    ).to_csv(source, index=False)

    assert prepare(source, output, "fixture", "CC0", False) == 1
    result = pd.read_csv(output)
    assert result.loc[0, "plate_waste"] == 0
    assert result.loc[0, "demand_quantity"] == 15
    assert result.loc[0, "waste_quantity"] == 5
    metadata = json.loads(output.with_suffix(".csv.metadata.json").read_text(encoding="utf-8"))
    assert metadata["input_rows"] == 2
    assert metadata["rejected_rows"] == 1
    assert metadata["row_count"] == 1


def test_preparation_removes_non_finite_and_inconsistent_quantities(tmp_path):
    source = tmp_path / "source.csv"
    output = tmp_path / "clean.csv"
    pd.DataFrame(
        [
            {"date": "2025-01-01", "item_id": "rice", "item_category": "Rice", "meal": "lunch", "prepared_quantity": float("inf"), "sold_quantity": 4, "leftover_quantity": 1},
            {"date": "2025-01-02", "item_id": "rice", "item_category": "Rice", "meal": "lunch", "prepared_quantity": 10, "sold_quantity": 8, "leftover_quantity": 4},
        ]
    ).to_csv(source, index=False)

    assert prepare(source, output, "fixture", "CC0", False) == 0


def test_blank_optional_values_default_without_dropping_valid_record(tmp_path):
    source = tmp_path / "source.csv"
    output = tmp_path / "clean.csv"
    pd.DataFrame([{
        "date": "2025-01-01", "item_id": "rice", "item_category": "Rice", "meal": "lunch",
        "prepared_quantity": 20, "sold_quantity": 15, "leftover_quantity": 5,
        "plate_waste": None, "selling_price": None, "preparation_cost": None,
    }]).to_csv(source, index=False)

    assert prepare(source, output, "fixture", "CC0", False) == 1
    result = pd.read_csv(output)
    assert result.loc[0, "plate_waste"] == 0
    assert result.loc[0, "selling_price"] == 0
