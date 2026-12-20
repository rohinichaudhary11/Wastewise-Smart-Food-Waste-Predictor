"""Validate and normalise a manually downloaded demand/waste CSV.

Kaggle credentials are optional: download a licensed CSV manually and pass its
path here. The command never guesses columns and writes a source metadata file.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = {"date", "item_id", "item_category", "meal", "prepared_quantity", "sold_quantity", "leftover_quantity"}


def prepare(source: Path, output: Path, source_name: str, license_name: str, synthetic: bool) -> int:
    frame = pd.read_csv(source)
    missing = REQUIRED - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.date
    for column in ("plate_waste", "selling_price", "preparation_cost"):
        if column not in frame:
            frame[column] = 0.0
    for column in ("prepared_quantity", "sold_quantity", "leftover_quantity", "plate_waste", "selling_price", "preparation_cost"):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    # Optional values may be blank in public CSVs; blanks should not silently
    # discard otherwise valid service records.
    frame[["plate_waste", "selling_price", "preparation_cost"]] = frame[["plate_waste", "selling_price", "preparation_cost"]].fillna(0)
    frame = frame.dropna(subset=["date", "item_id", "item_category", "meal", "prepared_quantity", "sold_quantity", "leftover_quantity"])
    quantity_columns = ["prepared_quantity", "sold_quantity", "leftover_quantity", "plate_waste"]
    finite = np.isfinite(frame[quantity_columns].to_numpy(dtype=float)).all(axis=1)
    frame = frame.loc[finite & (frame[quantity_columns] >= 0).all(axis=1)]
    frame = frame.loc[
        (frame["sold_quantity"] <= frame["prepared_quantity"])
        & (frame["leftover_quantity"] <= frame["prepared_quantity"])
        & (frame["sold_quantity"] + frame["leftover_quantity"] <= frame["prepared_quantity"])
        & (frame["plate_waste"] <= frame["sold_quantity"])
    ]
    frame = frame.drop_duplicates(subset=["date", "item_id", "meal"], keep="last")
    frame["demand_quantity"] = frame["sold_quantity"]
    frame["waste_quantity"] = frame["leftover_quantity"] + frame["plate_waste"]
    frame["dataset_source"] = source_name
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    metadata = {"source_file": source.name, "source": source_name, "license": license_name, "synthetic": synthetic, "row_count": len(frame), "validation": "non-negative quantities, required columns, duplicate date-item-meal records removed"}
    output.with_suffix(output.suffix + ".metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return len(frame)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source-name", required=True)
    parser.add_argument("--license", required=True)
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    print(f"Prepared {prepare(args.source, args.output, args.source_name, args.license, args.synthetic)} validated records")


if __name__ == "__main__":
    main()
