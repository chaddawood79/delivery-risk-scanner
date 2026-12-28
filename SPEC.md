# Delivery Risk Scanner - Spec

## Goal
A command-line tool that reads a CSV export of my delivery tracker and flags delivery risks, so I can write a weekly status report in minutes.

## Input
- A CSV export of the "Work Items" tab of my Mock Delivery Tracker (Google Sheet).
- Columns: ID, Title, Workstream, Owner, Status (Not started, In progress, Blocked, Done), Priority (High, Medium, Low), Start date, Due date, % complete, Blocked by (ID), Last updated, Notes.
- Dates in YYYY-MM-DD format.
- Sample data: `samples/work-items.csv` and `samples/milestones.csv`.
- Optional second CSV: the "Milestones" tab (Milestone, Target date, Forecast date, Owner, Status), passed with --milestones.
- Start date may be blank. Due date and Last updated are required, as are both milestone dates.
- An invalid date, a blank required date or a missing column stops the run with an error. Date errors name the row and column.
- Capitalization of Status and Priority does not matter.
- A priority that is not High, Medium or Low (including blank) prints a warning. The item is still checked, but does not count as High.
- If "Blocked by" is blank or names an unknown ID, the item is not flagged as a stale block. An unknown ID also prints a warning.

## Rules
- "Done" in these rules means a status of Done, Complete or Completed, for work items and milestones.
- Past due: Due date is before today and Status is not Done.
- Stale: Last updated is more than --stale-days before today and Status is not Done.
- Stale block: Status is Blocked but the item in "Blocked by" is Done.
- Overloaded owner: one owner has 4 or more High-priority items due in the same calendar week (Monday to Sunday). Done items are left out.
- Milestone at risk: Forecast date is later than Target date. Done milestones are ignored.
- Overall status: Red if any milestone is at risk; Amber if 3 or more items are past due or stale, or if there is any stale block or overloaded owner; otherwise Green. An item that is both past due and stale counts once toward Amber.

## Output
- A table in the terminal: ID, Title, Owner, rule that flagged it.
- An item that breaks more than one rule gets one row listing every rule, and counts once under each rule.
- An overloaded owner gets one row per item, but counts as one owner under that rule.
- A milestone shows `Milestone` in the ID column and its name in the Title column.
- A Markdown file output/status-summary.md, replaced on each run (the output/ folder is created if missing and ignored by Git): overall status, counts per rule, and the flagged items grouped by owner.

## Options
- --milestones FILE: the milestones CSV (optional).
- --today YYYY-MM-DD: the date to check against (default: today).
- --stale-days N: default 10.

## Tech
- Python, run with `py`: `py scanner.py samples/work-items.csv --milestones samples/milestones.csv --today 2027-01-26`.
- Standard library only, plus pytest for the tests.

## Out of scope
No web app, no database, no Jira, no sending messages.

## Done when
- Each rule has at least one passing test.
- Running it on both sample files with `--today 2027-01-26` flags exactly the problems I planted.
