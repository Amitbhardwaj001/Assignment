# Shared Expenses App

A Flask + SQLite shared expenses app for the Spreetail assignment. It imports the provided `expenses_export.csv`, detects messy data, records an import report, computes balances, and generates a settlement plan.

## Features

- Login module with a seeded demo user
- Group membership timeline with join and leave dates
- Expense creation and listing
- Payment/settlement recording
- CSV import without hand-editing the source file
- Import report with every anomaly detected and action taken
- INR balance summary, settlement plan, and per-person trace view
- Relational schema using SQLite

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python run_server.py
```

Open `http://127.0.0.1:5000`.

Demo login:

- Email: `demo@example.com`
- Password: `password`

Upload `sample_data/expenses_export.csv` from the Import page.

## Deploy from GitHub

This repo includes `Procfile` and `runtime.txt`, so it can be deployed on Render, Railway, or a similar Python host.

For Render:

1. Push the repository to GitHub.
2. Create a new Web Service from the GitHub repo.
3. Set build command: `pip install -r requirements.txt`
4. Set start command: `gunicorn app:app`
5. Add environment variable `SECRET_KEY` to any long random string.
6. Optional: set `USD_TO_INR=83` if you want the conversion rate to be explicit.

SQLite is used for assignment simplicity. On ephemeral hosts, uploaded data may reset on redeploy unless a persistent disk is configured.

## AI used

Built with Codex as the development collaborator. See `AI_USAGE.md` for prompts, mistakes caught, and corrections.
