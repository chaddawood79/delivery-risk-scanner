# delivery-risk-scanner

Flags delivery risks in a CSV export of a delivery tracker and writes a status
summary. The rules are in [SPEC.md](SPEC.md).

## Run

```powershell
py scanner.py samples/work-items.csv --milestones samples/milestones.csv --today 2027-01-26
```

This prints a table and writes `output/status-summary.md`, replacing the last one.

- `--milestones FILE`: the milestones CSV (optional)
- `--today YYYY-MM-DD`: the date to check against (default: today)
- `--stale-days N`: flag items not updated for more than N days (default: 10)

## Test

```powershell
py -m pip install pytest
py -m pytest
```
