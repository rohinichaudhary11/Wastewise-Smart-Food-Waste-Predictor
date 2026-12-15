# Troubleshooting quick reference

## The API cannot connect to MongoDB

Confirm that MongoDB is running, the replica set is initialized, and `MONGODB_URI` points to the intended local or Atlas database. The API does not use an in-memory persistence fallback.

## The ML health check fails

Check the ML service logs, verify its Python dependencies, and confirm that the service is listening on the URL configured in `ML_SERVICE_URL`. Keep `ML_INTERNAL_API_KEY` consistent between the Express API and ML service.

## Mutating requests return a CSRF error

Bootstrap a session through the auth flow and send the CSRF cookie value in the `X-CSRF-Token` header. Do not disable CSRF checks to make a demo request succeed.

## Forecasts are unavailable

Check whether the organisation has enough history for the configured model and baseline thresholds. A cold-start estimate or insufficient-history response is expected for a new menu item.
