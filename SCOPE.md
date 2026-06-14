# Scope, Anomalies, and Schema

## Import policies

- Amounts are stored in INR with two decimal places using half-up rounding.
- USD rows are converted with `1 USD = ₹83`, configurable by `USD_TO_INR`.
- Blank currency defaults to INR and is reported.
- Negative amounts are treated as refunds and imported because they affect balances.
- Zero-amount rows are skipped because they do not affect balances.
- Settlement-like rows are recorded in `payments`, not `expenses`.
- Duplicate rows are not silently deleted: exact duplicates are skipped and reported; conflicting possible duplicates are imported and flagged for review.
- Known aliases and casing issues are normalized, for example `priya`, `Priya S`, and `rohan `.
- Inactive members are reported. If the CSV explicitly named them, the row is kept for auditability.
- Percentage splits that do not total 100 are normalized proportionally and reported.
- If `split_type` conflicts with `split_details`, `split_type` wins and the conflict is reported.

## Data problems detected in the provided CSV

- Duplicate dinner row: `Dinner at Marina Bites` and `dinner - marina bites`.
- Amount with comma formatting: `"1,200"`.
- Lowercase payer: `priya`.
- Amount with too many decimals: `899.995`.
- Payer alias: `Priya S`.
- Missing payer on `House cleaning supplies`.
- Settlement logged as an expense: `Rohan paid Aisha back`.
- Percentage totals 110 instead of 100 on `Pizza Friday`.
- Mixed date formats such as `01/03/2026`.
- USD expenses on the Goa trip.
- Share split for scooter rentals.
- Guest participant `Dev's friend Kabir`.
- Conflicting duplicate dinners: `Dinner at Thalassa` and `Thalassa dinner`.
- Negative refund: `Parasailing refund`.
- Payer with trailing space: `rohan `.
- Missing currency on `Groceries DMart`.
- Amount padded with spaces: ` 1450 `.
- Zero amount row: `Dinner order Swiggy`.
- Ambiguous date: `04/05/2026`.
- Meera included after moving out on April groceries.
- Sam deposit share is a payment-style row.
- Sam appears around move-in timing.
- Equal split row with share details on furniture.

## Schema

`users`

- `id`, `email`, `password_hash`

`groups`

- `id`, `name`, `base_currency`

`people`

- `id`, `name`

`memberships`

- `id`, `group_id`, `person_id`, `joined_on`, `left_on`

`expenses`

- `id`, `group_id`, `expense_date`, `description`, `payer_id`, `amount_original`, `currency`, `amount_inr`, `split_type`, `source_row`, `status`, `notes`

`expense_splits`

- `id`, `expense_id`, `person_id`, `share_amount_inr`

`payments`

- `id`, `group_id`, `paid_on`, `from_person_id`, `to_person_id`, `amount_inr`, `source_row`, `notes`

`import_reports`

- `id`, `created_at`, `filename`, `rows_seen`, `expenses_created`, `payments_created`, `anomalies_count`

`import_anomalies`

- `id`, `report_id`, `row_number`, `severity`, `code`, `message`, `action`
