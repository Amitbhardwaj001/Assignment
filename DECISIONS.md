# Decision Log

## Flask with SQLite

Options considered: Flask + SQLite, Django, Node/Express, static frontend.

Chosen: Flask + SQLite. The assignment requires a relational DB and live code explanation. Flask keeps the moving parts small, while SQLite makes the schema and balance math easy to inspect.

## Import replaces current imported data

Options considered: append imports, version every import, replace current imported expenses.

Chosen: replace imported expenses and payments on each import. This avoids double-counting when the evaluator uploads the same CSV repeatedly. Reports are kept so import behavior remains auditable.

## INR as the base currency

Options considered: multi-currency balances, INR base ledger, store only original values.

Chosen: INR base ledger while preserving original currency and amount. The group is India-based and most rows are INR. USD rows are converted with a documented configurable rate.

## Keep explicitly named inactive members

Options considered: remove inactive members from splits, block the row, keep and flag.

Chosen: keep and flag. Removing people silently changes the spreadsheet owner’s intent. The import report makes the issue visible for approval.

## Duplicate handling

Options considered: always keep duplicates, always skip duplicates, skip exact duplicates and flag conflicting ones.

Chosen: skip exact duplicates, import conflicting possible duplicates, and surface both. This matches Meera’s request that cleanup should be approved rather than invisible.

## Settlement rows

Options considered: import as expenses, skip, record as payments.

Chosen: record as payments. These rows affect balances, but they are not shared expenses.

## Rounding

Options considered: banker's rounding, floor/ceil, half-up.

Chosen: half-up to two decimals. It is familiar for currency and easy to change in one helper function.
