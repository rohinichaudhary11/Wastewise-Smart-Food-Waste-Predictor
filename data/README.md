# Data directory

`generate_demo_data.py` creates a reproducible six-month JSON fixture with two outlets, menu items, weekday demand patterns, holiday/exam/event/vacation context and censored sell-outs. Output is labelled **Synthetic demo data** and is suitable only for demonstrations or pipeline checks, never claims about real-world model accuracy.

Run `python data/generate_demo_data.py --output data/synthetic_demo.json` to write the fixture, or pass `--seed` and `--end-date YYYY-MM-DD` to reproduce a specific date window. The generated JSON is not imported into a production organisation automatically. Public benchmark data remains out of the repository until each source licence and its permitted use are documented in [docs/DATA.md](../docs/DATA.md).

`indian_vegetarian_synthetic.csv` is a deterministic 240-day, 30-item vegetarian menu fixture (7,200 rows). It contains breakfast, snacks, lunch and dinner items with service dates, quantities, costs, prices, shelf-life context and derived demand/waste labels. It is synthetic—not a public benchmark or observed canteen history—and must not be used to claim production accuracy. Regenerate it with `python data/generate_indian_dataset.py --seed 20261211 --days 240`.

Before fitting a model to a manually sourced CSV, run `python data/prepare_training_dataset.py INPUT.csv OUTPUT.csv --source-name NAME --license LICENSE`. The cleaner drops invalid required values, non-finite/negative quantities and rows where sold plus leftover exceeds prepared; blanks in optional plate-waste and cost/price fields default to zero. Duplicate date/item/meal rows are reduced to the last row, and a JSON sidecar records provenance and validation metadata. Review the source licence and generated rows before training.

## Training and evaluation separation

The synthetic fixture is for pipeline checks only and is not automatically
merged into outlet training history. Each outlet model uses its own historical
records, split chronologically by whole service date into disjoint training,
validation and final test windows. Candidate parameters are selected using
validation; the test window is reserved for reporting MAE, RMSE, R² and WAPE
alongside a same-weekday/rolling baseline. Never combine generated rows with
real outlet records when reporting model performance.

The CSV normalizer's sidecar reports input, rejected, duplicate and accepted
row counts, plus the declared source, license and synthetic-data flag.
