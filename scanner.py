"""Flag delivery risks in a CSV export of the delivery tracker. See SPEC.md."""

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ITEM_COLUMNS = [
    "ID", "Title", "Workstream", "Owner", "Status", "Priority", "Start date",
    "Due date", "% complete", "Blocked by", "Last updated", "Notes",
]
ITEM_DATES = ["Start date", "Due date", "Last updated"]
MILESTONE_COLUMNS = ["Milestone", "Target date", "Forecast date", "Owner", "Status"]
MILESTONE_DATES = ["Target date", "Forecast date"]
OPTIONAL_DATES = ["Start date"]  # may be blank, but not invalid

DONE_STATUSES = ("done", "complete", "completed")
PRIORITIES = ("high", "medium", "low")

PAST_DUE = "Past due"
STALE = "Stale"
STALE_BLOCK = "Stale block"
OVERLOADED = "Overloaded owner"
MILESTONE_AT_RISK = "Milestone at risk"

OVERLOAD_LIMIT = 4
AMBER_LIMIT = 3
SUMMARY_PATH = Path("output") / "status-summary.md"


class InputError(Exception):
    """A problem in the input that the user needs to fix."""


# --- Loading ---------------------------------------------------------------

def parse_date(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


def load_csv(path, columns, date_columns):
    """Read a CSV into a list of dicts, with the date columns as dates."""
    # utf-8-sig also accepts the marker that Excel puts at the start of a file.
    with open(path, newline="", encoding="utf-8-sig") as f:
        lines = list(csv.reader(f))

    header = [name.strip() for name in lines[0]] if lines else []
    missing = [name for name in columns if name not in header]
    if missing:
        raise InputError(f"{path}: missing column(s): {', '.join(missing)}")

    rows = []
    for number, values in enumerate(lines[1:], start=2):  # row 1 is the header
        if not any(value.strip() for value in values):
            continue  # sheet exports can end with empty rows
        values += [""] * (len(header) - len(values))
        row = {name: value.strip() for name, value in zip(header, values)}
        for name in date_columns:
            if not row[name] and name in OPTIONAL_DATES:
                row[name] = None
                continue
            try:
                row[name] = parse_date(row[name])
            except ValueError:
                problem = f"invalid date '{row[name]}'" if row[name] else "blank date"
                raise InputError(
                    f"{path}: row {number}, column '{name}': {problem} "
                    "(expected YYYY-MM-DD)"
                ) from None
        rows.append(row)
    return rows


def load_items(path):
    return load_csv(path, ITEM_COLUMNS, ITEM_DATES)


def load_milestones(path):
    return load_csv(path, MILESTONE_COLUMNS, MILESTONE_DATES)


# --- Rules: each returns the rows it flags ---------------------------------

def is_done(row):
    """True for a finished work item or milestone."""
    return row["Status"].lower() in DONE_STATUSES


def past_due(items, today):
    return [i for i in items if not is_done(i) and i["Due date"] < today]


def stale(items, today, stale_days=10):
    return [
        i for i in items
        if not is_done(i) and (today - i["Last updated"]).days > stale_days
    ]


def stale_blocks(items):
    done_ids = {i["ID"] for i in items if is_done(i)}
    return [
        i for i in items
        if i["Status"].lower() == "blocked" and i["Blocked by"] in done_ids
    ]


def overloaded(items):
    """Return the open High items in any owner's week with 4 or more of them."""
    weeks = defaultdict(list)
    for i in items:
        if i["Owner"] and i["Priority"].lower() == "high" and not is_done(i):
            monday = i["Due date"] - timedelta(days=i["Due date"].weekday())
            weeks[i["Owner"], monday].append(i)
    return [i for week in weeks.values() if len(week) >= OVERLOAD_LIMIT for i in week]


def milestones_at_risk(milestones):
    return [
        m for m in milestones
        if not is_done(m) and m["Forecast date"] > m["Target date"]
    ]


def unknown_blockers(items):
    ids = {i["ID"] for i in items}
    return [i for i in items if i["Blocked by"] and i["Blocked by"] not in ids]


def unknown_priorities(items):
    return [i for i in items if i["Priority"].lower() not in PRIORITIES]


# --- Results ---------------------------------------------------------------

def scan(items, milestones, today, stale_days=10):
    """Run every rule. Returns {rule name: flagged rows}."""
    return {
        PAST_DUE: past_due(items, today),
        STALE: stale(items, today, stale_days),
        STALE_BLOCK: stale_blocks(items),
        OVERLOADED: overloaded(items),
        MILESTONE_AT_RISK: milestones_at_risk(milestones),
    }


def overall_status(flags):
    if flags[MILESTONE_AT_RISK]:
        return "Red"
    late = flags[PAST_DUE] + [i for i in flags[STALE] if i not in flags[PAST_DUE]]
    if len(late) >= AMBER_LIMIT or flags[STALE_BLOCK] or flags[OVERLOADED]:
        return "Amber"
    return "Green"


def count_flags(flags):
    """Count flagged rows per rule, except overloaded owners: count the owners."""
    counts = {rule: len(rows) for rule, rows in flags.items()}
    counts[OVERLOADED] = len({i["Owner"] for i in flags[OVERLOADED]})
    return counts


def report_rows(items, milestones, flags):
    """One (ID, Title, Owner, rules) row per flagged item or milestone."""
    rows = []
    for source in (items, milestones):
        for entry in source:
            rules = [rule for rule, flagged in flags.items() if entry in flagged]
            if rules:
                rows.append((
                    entry.get("ID", "Milestone"),
                    entry.get("Title") or entry.get("Milestone", ""),
                    entry["Owner"] or "(no owner)",
                    ", ".join(rules),
                ))
    return rows


def format_table(rows):
    if not rows:
        return "No risks flagged."
    header = ("ID", "Title", "Owner", "Rule")
    widths = [max(len(row[c]) for row in [header, *rows]) for c in range(4)]
    lines = [header, tuple("-" * width for width in widths), *rows]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip()
        for line in lines
    )


def format_summary(rows, counts, status, today, milestones_checked):
    lines = [
        "# Status summary", "",
        f"**Overall status: {status}**", "",
        f"Checked against {today}.", "",
        "## Counts per rule", "",
        "| Rule | Count |", "|---|---|",
    ]
    for rule, count in counts.items():
        if rule == MILESTONE_AT_RISK and not milestones_checked:
            count = "Not checked (no milestones file)"
        lines.append(f"| {rule} | {count} |")

    lines += ["", "## Flagged items by owner", ""]
    by_owner = defaultdict(list)
    for row in rows:
        by_owner[row[2]].append(row)
    for owner in sorted(by_owner):
        lines += [f"### {owner}", ""]
        lines += [f"- **{id_}** {title}: {rules}" for id_, title, _, rules in by_owner[owner]]
        lines.append("")
    if not rows:
        lines += ["No risks flagged.", ""]
    return "\n".join(lines)


# --- Command line ----------------------------------------------------------

def date_option(text):
    try:
        return parse_date(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a YYYY-MM-DD date") from None


def days_option(text):
    if not text.isdecimal():
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number of days")
    return int(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Flag delivery risks in a tracker CSV.")
    parser.add_argument("items", metavar="WORK_ITEMS_CSV", help="the Work Items export")
    parser.add_argument("--milestones", metavar="FILE", help="the Milestones export")
    parser.add_argument("--today", type=date_option, default=date.today(),
                        metavar="YYYY-MM-DD", help="date to check against (default: today)")
    parser.add_argument("--stale-days", type=days_option, default=10, metavar="N",
                        help="flag items not updated for more than N days (default: 10)")
    args = parser.parse_args(argv)

    try:
        items = load_items(args.items)
        milestones = load_milestones(args.milestones) if args.milestones else []
    except (InputError, OSError, UnicodeDecodeError, csv.Error) as error:
        sys.exit(f"Error: {error}")

    for i in unknown_blockers(items):
        print(f"Warning: {i['ID']} is blocked by unknown ID '{i['Blocked by']}'",
              file=sys.stderr)

    for i in unknown_priorities(items):
        print(f"Warning: {i['ID']} has priority '{i['Priority']}', "
              "expected High, Medium or Low", file=sys.stderr)

    flags = scan(items, milestones, args.today, args.stale_days)
    status = overall_status(flags)
    rows = report_rows(items, milestones, flags)
    summary = format_summary(rows, count_flags(flags), status, args.today,
                             milestones_checked=bool(args.milestones))

    try:
        SUMMARY_PATH.parent.mkdir(exist_ok=True)
        SUMMARY_PATH.write_text(summary, encoding="utf-8")
    except OSError as error:
        sys.exit(f"Error: could not write the summary: {error}")

    print(format_table(rows))
    print(f"\nOverall status: {status}")
    print(f"Summary written to {SUMMARY_PATH}")


if __name__ == "__main__":
    # Some Windows consoles can't show every character: print "?" and carry on.
    sys.stdout.reconfigure(errors="replace")
    main()
