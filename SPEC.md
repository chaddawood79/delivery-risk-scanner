# Delivery Risk Scanner - Spec

## Goal
A command-line tool that reads a CSV export of my delivery tracker and flags delivery risks, so I can write a weekly status report in minutes.

## Input
- A CSV export of the "Work Items" tab of my Mock Delivery Tracker (Google Sheet).
- Columns: ID, Title, Workstream, Owner, Status (Not started, In progress, Blocked, Done), Priority (High, Medium, Low), Start date, Due date, % complete, Blocked by (ID), Last updated, Notes.
- Dates in YYYY-MM-DD format.
- Sample data: `samples/work-items.csv` and `samples/milestones.csv`.
- Optional second CSV: the "Milestones" tab (Milestone, Target date, Forecast date, Owner, Status).

## Rules
- Past due: Due date is before today and Status is not Done.
- Stale: Last updated is more than --stale-days before today and Status is not Done.
- Stale block: Status is Blocked but the item in "Blocked by" is Done.
- Overloaded owner: one owner has 4 or more High-priority items due in the same calendar week (Monday to Sunday). Done items are left out.
- Milestone at risk: Forecast date is later than Target date. Milestones marked Done or Complete are ignored.
- Overall status: Red if any milestone is at risk; Amber if 3 or more items are past due or stale; otherwise Green. An item that is both past due and stale counts once toward Amber.

## Output
- A table in the terminal: ID, Title, Owner, rule that flagged it.
- A Markdown file status-summary.md: overall status, counts per rule, and the flagged items grouped by owner.

## Options
- --today YYYY-MM-DD: the date to check against (default: today).
- --stale-days N: default 10.

## Tech
- Python, run with `py`.
- Standard library only, plus pytest for the tests.

## Out of scope
No web app, no database, no Jira, no sending messages.

## Done when
- Each rule has at least one passing test.
- Running it on the sample data with `--today 2027-01-26` flags exactly the problems I planted.
