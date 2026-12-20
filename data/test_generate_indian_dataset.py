from datetime import date

import pytest
from generate_indian_dataset import MENU, generate


def test_synthetic_menu_dataset_is_deterministic_and_vegetarian():
    first = generate(41, date(2025, 1, 1), 3)
    second = generate(41, date(2025, 1, 1), 3)

    assert first == second
    assert len(first) == len(MENU) * 3
    assert {row["meal"] for row in first} == {"breakfast", "lunch", "snacks", "dinner"}
    assert all(row["dataset_source"] == "synthetic_indian_vegetarian" for row in first)
    assert all(row["waste_quantity"] == pytest.approx(row["leftover_quantity"] + row["plate_waste"]) for row in first)


def test_synthetic_dataset_rejects_empty_date_windows():
    with pytest.raises(ValueError, match="positive integer"):
        generate(41, date(2025, 1, 1), 0)
