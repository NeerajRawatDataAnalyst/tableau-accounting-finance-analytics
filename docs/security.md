# Security

| Layer | Control |
|---|---|
| Identity | SSO to Tableau Cloud; groups provisioned by SCIM from the IdP (`fin-corporate`, `fin-bu-na`, `fin-bu-eu`, `fin-bu-ap`, `fin-ap`, `fin-ar`) |
| Row-level security | Data source filter on `Bu Id` using `ISMEMBEROF` (see `tableau/data_source.md`); corporate finance sees all BUs |
| Object security | Projects locked to *managed by owner*; viewers cannot download full data on customer- and vendor-level sheets |
| Warehouse access | Read-only service account for Tableau; key-pair auth (Snowflake) or managed identity (SQL Server). Pipeline account can write only the `finance_mart` schema |
| Secrets | Held in the platform secret store and injected as environment variables; nothing in the repo (`.gitignore` blocks `.env*`, `*.pem`) |
| Segregation of duties | DQ14 enforces that manual journals carry a named poster (not a service account); a poster ≠ approver rule is on the roadmap once approval data is extracted |
| Data minimization | No personal data; customers and vendors are organizations. Bank details are not extracted |
| Encryption | TLS in transit; Tableau Cloud extracts and warehouse storage encrypted at rest |
| Audit | Tableau Cloud activity log (Admin Insights) for views and downloads; warehouse query history for service-account access |

Sensitive outputs: the duplicate-payment list and top-overdue customers are visible to `fin-ap` / `fin-ar`
and corporate finance only.
