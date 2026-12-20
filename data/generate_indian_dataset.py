"""Generate a labelled Indian vegetarian demand/waste training CSV.

This fixture is synthetic and intentionally deterministic. It is a pipeline
fallback when a licensed dish-level public dataset or Kaggle credentials are
not available; it must not be presented as observed restaurant performance.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

MENU = [
    ("Paneer Butter Masala", "Paneer Specialties", "lunch", "plate", 220, 90, 8, 0.18),
    ("Shahi Paneer", "Paneer Specialties", "dinner", "plate", 230, 95, 8, 0.15),
    ("Kadai Paneer", "Paneer Specialties", "lunch", "plate", 220, 90, 8, 0.16),
    ("Palak Paneer", "Paneer Specialties", "dinner", "plate", 210, 85, 8, 0.15),
    ("Dal Makhani", "Dal and Legumes", "lunch", "litre", 160, 55, 12, 0.16),
    ("Dal Tadka", "Dal and Legumes", "dinner", "litre", 140, 45, 12, 0.18),
    ("Chole", "Dal and Legumes", "lunch", "litre", 150, 48, 12, 0.17),
    ("Rajma", "Dal and Legumes", "dinner", "litre", 155, 50, 12, 0.15),
    ("Mix Veg", "North Indian", "lunch", "kg", 170, 62, 8, 0.12),
    ("Aloo Gobi", "North Indian", "dinner", "kg", 150, 48, 8, 0.11),
    ("Veg Biryani", "Rice and Biryani", "lunch", "kg", 190, 70, 10, 0.2),
    ("Paneer Biryani", "Rice and Biryani", "dinner", "kg", 230, 92, 10, 0.15),
    ("Jeera Rice", "Rice and Biryani", "lunch", "kg", 130, 42, 10, 0.2),
    ("Veg Pulao", "Rice and Biryani", "dinner", "kg", 150, 50, 10, 0.17),
    ("Tandoori Roti", "Indian Breads", "lunch", "piece", 35, 12, 4, 0.5),
    ("Butter Naan", "Indian Breads", "dinner", "piece", 60, 22, 4, 0.35),
    ("Masala Dosa", "South Indian", "breakfast", "plate", 140, 48, 4, 0.3),
    ("Idli", "South Indian", "breakfast", "piece", 80, 25, 8, 1.3),
    ("Uttapam", "South Indian", "breakfast", "plate", 130, 42, 4, 0.25),
    ("Poha", "Breakfast", "breakfast", "plate", 90, 28, 8, 0.25),
    ("Pav Bhaji", "Street Food", "snacks", "plate", 150, 50, 8, 0.18),
    ("Samosa", "Snacks and Starters", "snacks", "piece", 25, 8, 8, 0.8),
    ("Dhokla", "Snacks and Starters", "snacks", "plate", 100, 30, 8, 0.2),
    ("Chilli Paneer", "Indo-Chinese", "snacks", "plate", 210, 82, 8, 0.13),
    ("Veg Hakka Noodles", "Indo-Chinese", "dinner", "plate", 180, 65, 8, 0.18),
    ("Gulab Jamun", "Desserts and Sweets", "dinner", "piece", 90, 24, 24, 0.4),
    ("Rasmalai", "Desserts and Sweets", "dinner", "piece", 130, 46, 24, 0.25),
    ("Kheer", "Desserts and Sweets", "dinner", "litre", 110, 35, 24, 0.12),
    ("Lassi", "Beverages", "snacks", "litre", 90, 25, 8, 0.12),
    ("Masala Chai", "Beverages", "snacks", "litre", 45, 12, 4, 0.35),
]


def generate(seed: int, start: date, days: int) -> list[dict[str, object]]:
    if days < 1:
        raise ValueError("days must be a positive integer")
    rng = random.Random(seed)
    rows = []
    for offset in range(days):
        current = start + timedelta(days=offset)
        weekday_factor = [0.62, 1.0, 1.03, 1.05, 1.12, 0.94, 0.7][current.weekday()]
        seasonal_factor = 1 + 0.08 * ((current.timetuple().tm_yday % 90) / 90)
        for item_id, (name, category, meal, unit, price, cost, shelf, demand_rate) in enumerate(MENU, start=1):
            customers = 220 * weekday_factor * seasonal_factor * rng.uniform(0.9, 1.1)
            expected_demand = max(1.0, customers * demand_rate * rng.uniform(0.9, 1.1))
            prepared = round(expected_demand * rng.uniform(1.04, 1.2), 3)
            sold = round(min(prepared, expected_demand * rng.uniform(0.94, 1.04)), 3)
            leftover = round(max(0.0, prepared - sold), 3)
            plate_waste = round(min(sold, sold * rng.uniform(0.01, 0.05)), 3)
            rows.append({
                "record_id": f"synthetic-{offset:04d}-{item_id:03d}", "date": current.isoformat(),
                "item_id": f"indian-veg-{item_id:03d}", "item_name": name, "item_category": category,
                "meal": meal, "unit": unit, "selling_price": price, "preparation_cost": cost,
                "shelf_life_hours": shelf, "storage_condition": "refrigerated" if shelf > 8 else "covered hot holding",
                "customer_count": round(customers), "prepared_quantity": prepared, "sold_quantity": sold,
                "leftover_quantity": leftover, "plate_waste": plate_waste, "demand_quantity": sold,
                "waste_quantity": round(leftover + plate_waste, 3), "dataset_source": "synthetic_indian_vegetarian",
            })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/indian_vegetarian_synthetic.csv"))
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2025, 1, 1))
    parser.add_argument("--days", type=int, default=240)
    parser.add_argument("--seed", type=int, default=20261211)
    args = parser.parse_args()
    rows = generate(args.seed, args.start_date, args.days)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata = {"source": "synthetic_indian_vegetarian", "synthetic": True, "seed": args.seed, "row_count": len(rows), "disclaimer": "Generated values are not observed kitchen data and cannot establish real-world accuracy."}
    args.output.with_suffix(args.output.suffix + ".metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(rows)} synthetic records at {args.output}")


if __name__ == "__main__":
    main()
