# XGBoost ML service and training

WasteWise keeps the existing FastAPI architecture. Express is the only caller
of the private ML service and authenticates with `X-Internal-API-Key`.

## Production models

Two independent `XGBRegressor` pipelines are trained per outlet:

1. **Demand** predicts the next service's consumed quantity: `prepared - unserved_leftover`.
2. **Waste** predicts unused quantity: `unserved_leftover + plate_waste`.

Demand sell-outs are censored and excluded from demand fitting; waste rows are
retained. Both targets are non-negative and use the menu item's recorded unit
(kg, litre, plate or piece). The service stores the unit with waste predictions;
the application must not silently convert pieces or plates to kilograms.

Features include item/category/meal, weekday/month/weekend, calendar flags,
historical lags and rolling demand, previous preparation/waste, attendance,
price/cost, capacity, shelf life and storage condition. Same-day actual
attendance is never used as a future feature.

Candidate XGBoost parameter sets are selected on a chronological validation
split, then refit on train plus validation and scored on a held-out test split.
Metrics include MAE, RMSE, R² and WAPE. A same-weekday/rolling baseline is
recorded for comparison. Metrics are outlet-history measurements, not a claim
of real-world accuracy.

Artifacts are versioned in the configured model directory/GridFS store:

- `demand_xgboost_model.json` and `demand_xgboost_pipeline.joblib`
- `waste_xgboost_model.json` and `waste_xgboost_pipeline.joblib`
- `manifest.json` with training date, source, feature configuration, split sizes,
  parameters and validation/test metrics

Models are trained on demand through `POST /api/v1/model-runs/:outletId/train`
or by the weekly scheduler. They are loaded at prediction time and are not
retrained during application startup.

## ML endpoints

- `GET /health` — public liveness check
- `POST /train` — internal outlet training
- `POST /predict/demand` — independent demand prediction with P50/P80/P90
- `POST /predict/waste` — independent waste prediction and unit
- `POST /predict` — compatibility alias for demand
- `GET /model/info?outlet_id=...` — model manifest and history
- `GET /model/metrics?outlet_id=...` — demand/waste metrics

## Data workflow

Production training receives MongoDB historical records. For manual CSV
fallbacks, validate and normalise a licensed file with
`data/prepare_training_dataset.py`. Kaggle API credentials are optional; raw
downloads remain outside the repository until licensing is reviewed. When no
licensed dish-level dataset is available, generate the clearly labelled 7,200
record fixture with `data/generate_indian_dataset.py`. Synthetic data is for
pipeline checks only and must never be presented as measured restaurant
performance.
