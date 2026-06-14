# AI Usage

## Tool used

OpenAI Codex was used as the primary development collaborator.

## Key prompts

- "Create this project so I can deploy it on GitHub easily."
- The assignment PDF and CSV were inspected locally.
- Follow-up implementation direction was inferred from the assignment requirements: login, membership timeline, expense import, anomaly report, relational DB, balances, and docs.

## AI mistakes caught and corrected

1. Initial stack instinct was Node/Express, but Node was not installed on this machine. I switched to Python/Flask so the project can be run and verified locally.
2. PDF extraction initially failed because the Windows console could not print the rupee symbol. I reran extraction with UTF-8 output.
3. A generic import would have silently accepted the CSV. I added explicit anomaly policies and a persisted import report because the assignment evaluates messy-data handling, not just upload success.

## Responsibility note

The code is intentionally compact and direct so every route, table, and import policy can be explained in a live review.
