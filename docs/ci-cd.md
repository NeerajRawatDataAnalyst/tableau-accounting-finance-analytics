# CI/CD

## Continuous integration (in this repo)

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on every push and pull request:

1. Install `python/requirements.txt` on Python 3.12.
2. `python python/run_pipeline.py --memory` — builds the whole warehouse from `sample-data/`, runs DQ and the forecast.
3. `pytest python/tests` — KPI maths, DQ rules, reconciliation, planted-signal recovery, forecast back-test,
   generator determinism (regenerates the data and compares hashes with the committed CSVs).

Any SQL change therefore has to keep the trial balance at zero, the KPI SQL equal to the Python reference,
and the planted signals recoverable.

## Deployment (hosted design)

| Step | Tool | Notes |
|---|---|---|
| SQL objects | Pipeline runs `sql/*.sql` in order against the target schema | Same files; dialect swaps listed in each header |
| Scheduling | Any orchestrator (cron, Airflow, cloud scheduler) running `run_pipeline.py` | Nightly, plus hourly on close days 1–6 |
| Data source publish | Tableau REST API / `tableau-server-client` (Python) by the Finance Systems service principal | Publish to `Finance/Certified` only from the `main` branch |
| Workbook publish | `.twbx` committed under `tableau/` once built, published by the same job | Not present yet (design spec only) |
| Promotion | Dev site → Prod site, connection swapped by publish script | Content owner unchanged |

Branching: short-lived feature branches, PR review by a second Finance Systems engineer; KPI definition
changes also need FP&A approval in the PR.
