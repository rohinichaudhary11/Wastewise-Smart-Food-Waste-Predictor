# Local verification checklist

Use this checklist when preparing a local WasteWise demo.

- [ ] Copy `.env.example` to `.env` and replace every placeholder secret locally.
- [ ] Start the MongoDB replica set and confirm the API can reach it.
- [ ] Start the ML service and check `http://127.0.0.1:8000/health`.
- [ ] Run `npm run lint` before sharing frontend or server changes.
- [ ] Run `npm test` when Mongo-backed test services are available.
- [ ] Run `npm run build` to verify the client build and server entry points.
- [ ] Use synthetic records for screenshots and demo accounts.

If a check cannot run because an external service is unavailable, record that limitation instead of treating the demo as fully verified.
