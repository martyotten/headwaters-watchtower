# Headwaters Watchtower

A small observability stack for the Headwaters site and its records, built to learn telemetry and
Azure infrastructure. Target run cost: about $1 to $5 a month. Plan: see the project's
"Headwaters Watchtower plan" doc.

```
Headwaters site ──► availability test (2 regions, 15 min) ─┐
                └─► probe Function (5 min)  ───────────────┤
                └─► browser snippet (page views, errors) ──┼──► Log Analytics + App Insights ──► alert rules ──► email
records DB (SQL) ─► records Function (daily) ──────────────┘                                └─► daily digest (Haiku 5.5) ──► email
```

| Function | Schedule (UTC) | What it does |
| --- | --- | --- |
| `site_probe` | every 5 min | GETs each URL, writes an `availabilityResults` row |
| `expiry_check` | daily 11:15 | certificate and domain days left (`customMetrics`) |
| `records_scan` | daily 12:40 | retention due/overdue, missing owner, legal holds, growth from the records database (`customMetrics`) |
| `daily_digest` | daily 13:00 (7 AM CST) | runs the KQL in `functions/wt/queries/`, asks Claude for a note, emails it |

## Deploy (first time)

You need the Azure CLI (`az login`), [Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local),
and an Anthropic Console API key.

```bash
SITE_URLS='["https://www.your-site.com"]' OWNER_EMAIL=you@example.com ANTHROPIC_API_KEY=sk-ant-... \
  scripts/deploy.sh
```

### Records database

Records live in an Azure SQL Database on the [free tier](https://learn.microsoft.com/azure/azure-sql/database/free-offer-faq)
(serverless, Entra ID sign-in only, auto-pauses for the rest of the month instead of billing if the free allowance runs out).
It sits in its own resource group, `rg-headwaters-records`, so Watchtower's teardown never touches it.

```bash
scripts/deploy_records_db.sh                                   # database + schema (sql/schema.sql)
RECORDS_SQL_SERVER=<printed server> ... scripts/deploy.sh      # point Watchtower at it
scripts/deploy_records_db.sh                                   # run again to grant Watchtower read access
```

Watchtower's identity can read only the `dbo.records_health` view, which returns counts. The scan runs once a
day because each connection wakes the serverless database for an hour of its free allowance.

After deploy, the Azure-managed email domain sends from a `DoNotReply@...azurecomm.net` address. Check your spam
folder for the first digest.

### Real user telemetry

Add the Application Insights browser snippet to the site's pages, using the connection string printed by
`az deployment sub show --name watchtower --query properties.outputs.appInsightsConnectionString.value -o tsv`.
See [the JavaScript SDK docs](https://learn.microsoft.com/azure/azure-monitor/app/javascript-sdk).

## Dashboard

`scripts/deploy.sh` prints a link to the **Headwaters Watchtower** Azure Workbook: uptime by check, response time
by region, failed checks, page views and load times, top pages, browser errors, records health, certificate and
domain countdowns, Claude spend and Watchtower's own Function runs. It's free and opens in the Azure portal.
The layout is `infra/workbook.json`; change it in the portal, then copy the JSON back from "Advanced editor".

The Application Insights resource (`wt-appi`) also has built-in Availability, Performance, Failures and Usage pages.

## Stop, resume, delete

| Command | Effect |
| --- | --- |
| `scripts/pause.sh` / `scripts/pause.sh off` | Functions skip all work / resume |
| `scripts/stop_all.sh` | pause, stop the Function app, disable availability tests and alerts |
| `scripts/resume.sh` | undo `stop_all.sh` |
| `scripts/teardown.sh` | delete `rg-watchtower` and purge the vault (the records database is kept) |

## Cost guardrails

- Log Analytics daily cap `dailyCapGb` (default 0.15 GB); the first 5 GB a month are free.
- Managed availability tests are billed per region-run: tune `availabilityLocations` and `availabilityFrequencySeconds`.
- A $10 Azure budget on the resource group emails you at 50%, 80% and a forecast of 100%.
- The digest stops itself once Claude spend this month reaches `MONTHLY_CLAUDE_BUDGET_USD` (default $2).

## Learn with it

- Open Log Analytics, paste any file from `functions/wt/queries/`, and change it.
- Build a Workbook from those queries; later try Azure Managed Grafana (extra cost).
- `functions/wt/telemetry.py` shows both ways data gets in: raw `AvailabilityData` envelopes and OpenTelemetry metrics.

## Automate deploys (GitHub Actions + OIDC)

1. Create an app registration with a federated credential for this repo's `watchtower` environment, and give it
   Contributor and User Access Administrator on the subscription (needed to create the group and its role assignments).
2. Repo variables: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `WATCHTOWER_SITE_URLS`
   (JSON array), optional `WATCHTOWER_RECORDS_SQL_SERVER`, and finally
   `WATCHTOWER_DEPLOY=true`.
3. Repo secrets: `WATCHTOWER_OWNER_EMAIL`, `ANTHROPIC_API_KEY`.

Pull requests run lint, tests and `bicep build`; pushes to `main` deploy.

## Local checks

```bash
pip install -r functions/requirements.txt pytest ruff && ruff check . && pytest -q && az bicep build --file infra/main.bicep && az bicep build --file infra/records-db.bicep
```
