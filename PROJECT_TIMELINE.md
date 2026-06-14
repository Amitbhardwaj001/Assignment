# Project Timeline

This timeline explains the development phases represented by the commit history. The commits are intentionally split by responsibility so the project can be reviewed and discussed during the live assignment session.

## Phase 1: Project setup

Commit: `Initialize Flask project skeleton`

- Chose Flask because Python is available locally and the app needed to be easy to run and explain.
- Added dependency files, deployment metadata, and the local server entry point.
- Prepared the project for GitHub and Render deployment.

## Phase 2: Core data model and import engine

Commit: `Build expense importer and balance engine`

- Built the SQLite schema for users, groups, people, memberships, expenses, splits, payments, import reports, and anomalies.
- Implemented CSV import using the provided file without manual editing.
- Added anomaly detection for duplicate rows, missing payer, missing currency, inconsistent names, USD conversion, refunds, zero amounts, ambiguous dates, inactive members, and split inconsistencies.
- Implemented balance calculation and settlement generation.

## Phase 3: User interface

Commit: `Add expense management interface`

- Added login, dashboard, CSV import, import report, expense management, membership timeline, payments, and per-person trace pages.
- Added styling focused on simple reviewability rather than heavy visual effects.
- Added traceability views so a reviewer can see which expenses contribute to a person’s balance.

## Phase 4: Assignment documentation

Commit: `Document import policies and deployment`

- Added setup and deployment instructions in `README.md`.
- Added anomaly policies and database schema in `SCOPE.md`.
- Added engineering decision log in `DECISIONS.md`.
- Added AI usage disclosure in `AI_USAGE.md`.
- Included the provided CSV in `sample_data/` for easy testing after deployment.

## Phase 5: Deployment configuration

Commit: `Add Render deployment config`

- Added `render.yaml` with Python build and Gunicorn start settings.
- Added environment variables needed by the deployed app.

## Review notes

- The project is intentionally compact so each file can be explained in a live session.
- The importer does not silently ignore messy data; it creates a persisted report for review.
- Commit history is separated by functional milestones, not by file type alone.
