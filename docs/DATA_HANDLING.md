# Data handling guide

WasteWise is designed around organisation-scoped kitchen records. Keep those records safe while developing and demonstrating the project.

## Development rules

- Use `.env.example` as the configuration template and keep `.env` untracked.
- Use the deterministic synthetic-data generator for repeatable demos.
- Do not commit customer names, staff details, credentials, screenshots with private data, or production exports.
- Use a disposable MongoDB database for integration tests.
- Review `docs/DATA.md` before adding a public benchmark or external dataset.

## Interpreting sustainability figures

Environmental conversions and savings are estimates based on documented assumptions. They should be presented as directional indicators, not audited impact measurements.
