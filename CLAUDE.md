# Headwaters Watchtower

Low-cost telemetry for the Headwaters site and records, with a read-only daily Claude digest.
Python 3.12 Azure Functions in `functions/` (logic in `functions/wt/`), Bicep in `infra/`, SQL in `sql/`, control scripts in `scripts/`.

- The agent only reads and reports. Never give the Function identity a write role outside its own host storage,
  and never give the digest model tools.
- Pick Claude models by task name in `functions/wt/settings.py`; never hardcode a model elsewhere.
- Every Function calls `skip_if_paused(...)` first.
- Every Watchtower resource goes in `rg-watchtower` (teardown deletes that group). Never deploy into the site's resource group.
- The records database lives in `rg-headwaters-records` and holds real data: never put it in `rg-watchtower`, and never
  give Watchtower more than SELECT on `dbo.records_health`.
- Keep it cheap: free tiers first, any paid piece gets a parameter to turn it down. Target $1 to $5 a month.
- Never commit personal data: owner email, site secrets and API keys come from deploy parameters or Key Vault.
- Checks: `ruff check . && pytest -q && bicep build infra/main.bicep && bicep build infra/records-db.bicep`.
