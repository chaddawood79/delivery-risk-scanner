from datetime import date
from pathlib import Path

import pytest

import scanner

DATA = Path(__file__).parent / "data"
SAMPLES = Path(__file__).parent.parent / "samples"
TODAY = date(2027, 1, 26)


def items(name):
    return scanner.load_items(DATA / name)


def ids(rows):
    return [row["ID"] for row in rows]


# --- One test per rule -----------------------------------------------------

def test_past_due():
    assert ids(scanner.past_due(items("past_due.csv"), TODAY)) == ["P-1"]


def test_stale():
    assert ids(scanner.stale(items("stale.csv"), TODAY)) == ["S-1"]


def test_stale_days_changes_the_limit():
    rows = items("stale.csv")
    assert ids(scanner.stale(rows, TODAY, stale_days=9)) == ["S-1", "S-2"]
    assert ids(scanner.stale(rows, TODAY, stale_days=11)) == []


def test_stale_block():
    assert ids(scanner.stale_blocks(items("stale_block.csv"))) == ["B-3"]


def test_overloaded_owner():
    flagged = scanner.overloaded(items("overloaded.csv"))
    assert ids(flagged) == ["O-1", "O-2", "O-3", "O-4"]


def test_milestone_at_risk():
    flagged = scanner.milestones_at_risk(scanner.load_milestones(DATA / "milestones.csv"))
    assert [m["Milestone"] for m in flagged] == ["Late"]


def test_done_complete_and_completed_all_count_as_done():
    rows = items("done_statuses.csv")
    assert ids(scanner.past_due(rows, TODAY)) == ["D-4"]
    assert ids(scanner.stale(rows, TODAY)) == ["D-4"]
    assert ids(scanner.stale_blocks(rows)) == ["D-5"]
    assert scanner.overloaded(rows) == []


def test_high_priority_in_any_capitalization():
    flagged = scanner.overloaded(items("priorities.csv"))
    assert ids(flagged) == ["R-1", "R-2", "R-3", "R-4"]


# --- Overall status --------------------------------------------------------

A, B, C = {"ID": "A"}, {"ID": "B"}, {"ID": "C"}


@pytest.mark.parametrize("flagged, expected", [
    ({}, "Green"),
    ({scanner.PAST_DUE: [A, B]}, "Green"),
    ({scanner.PAST_DUE: [A, B], scanner.STALE: [A, B]}, "Green"),  # 2 items, not 4
    ({scanner.PAST_DUE: [A, B], scanner.STALE: [C]}, "Amber"),
    ({scanner.STALE_BLOCK: [A]}, "Amber"),
    ({scanner.OVERLOADED: [A]}, "Amber"),
    ({scanner.MILESTONE_AT_RISK: [A]}, "Red"),
    ({scanner.PAST_DUE: [A, B, C], scanner.MILESTONE_AT_RISK: [A]}, "Red"),
])
def test_overall_status(flagged, expected):
    flags = {rule: [] for rule in scanner.scan([], [], TODAY)}
    assert scanner.overall_status(flags | flagged) == expected


# --- Bad input -------------------------------------------------------------

def test_blank_start_date_is_allowed():
    rows = items("blank_start.csv")
    assert rows[0]["Start date"] is None
    assert ids(scanner.past_due(rows, TODAY)) == ["N-1"]


@pytest.mark.parametrize("column, good, bad, problem", [
    ("Due date", "2027-01-25,50", "25/01/2027,50", "invalid date '25/01/2027'"),
    ("Due date", "2027-01-25,50", ",50", "blank date"),
    ("Last updated", ",,2027-01-26", ",,", "blank date"),
    ("Start date", "2027-01-04", "soon", "invalid date 'soon'"),
])
def test_bad_date_names_the_row_and_column(tmp_path, column, good, bad, problem):
    text = (DATA / "past_due.csv").read_text(encoding="utf-8")
    path = tmp_path / "bad.csv"
    path.write_text(text.replace(good, bad), encoding="utf-8")
    with pytest.raises(scanner.InputError) as error:
        scanner.load_items(path)
    assert f"row 2, column '{column}': {problem}" in str(error.value)


def test_missing_column(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("ID,Title\nX-1,Something\n", encoding="utf-8")
    with pytest.raises(scanner.InputError, match="missing column.*Owner"):
        scanner.load_items(path)


def test_empty_rows_are_skipped(tmp_path):
    text = (DATA / "past_due.csv").read_text(encoding="utf-8")
    path = tmp_path / "trailing.csv"
    path.write_text(text + "," * 11 + "\n\n", encoding="utf-8")
    assert len(scanner.load_items(path)) == 3


def test_unknown_blocker_prints_a_warning(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    scanner.main([str(DATA / "stale_block.csv"), "--today", "2027-01-26"])
    assert capsys.readouterr().err == "Warning: B-6 is blocked by unknown ID 'B-99'\n"


def test_unknown_priority_prints_a_warning(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    scanner.main([str(DATA / "priorities.csv"), "--today", "2027-01-26"])
    assert capsys.readouterr().err.splitlines() == [
        "Warning: R-6 has priority 'Urgent', expected High, Medium or Low",
        "Warning: R-7 has priority '', expected High, Medium or Low",
    ]


# --- Full runs on the samples ----------------------------------------------

EXPECTED_ITEMS = {
    "API-04": "Past due",
    "SEC-03": "Past due",
    "TST-02": "Past due, Stale",
    "TST-03": "Stale block",
    "SEC-05": "Overloaded owner",
    "TST-04": "Overloaded owner",
    "TST-05": "Overloaded owner",
    "TST-06": "Overloaded owner",
    "REL-04": "Overloaded owner",
}


def test_sample_flags_exactly_the_planted_problems():
    work = scanner.load_items(SAMPLES / "work-items.csv")
    milestones = scanner.load_milestones(SAMPLES / "milestones.csv")
    flags = scanner.scan(work, milestones, TODAY)
    rows = scanner.report_rows(work, milestones, flags)

    assert {row[0]: row[3] for row in rows[:-1]} == EXPECTED_ITEMS
    assert len(rows) == len(EXPECTED_ITEMS) + 1
    assert rows[-1] == ("Milestone", "M2 Core payment routes live in staging",
                        "Marcus Bell", "Milestone at risk")
    assert scanner.count_flags(flags) == {
        "Past due": 3, "Stale": 1, "Stale block": 1,
        "Overloaded owner": 1, "Milestone at risk": 1,
    }


def test_command_line_with_milestones(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    scanner.main([str(SAMPLES / "work-items.csv"), "--today", "2027-01-26",
                  "--milestones", str(SAMPLES / "milestones.csv")])

    assert "Overall status: Red" in capsys.readouterr().out
    summary = (tmp_path / "output" / "status-summary.md").read_text(encoding="utf-8")
    assert "**Overall status: Red**" in summary
    assert "| Past due | 3 |" in summary
    marcus = summary.split("### Marcus Bell")[1].split("###")[0]
    assert "API-04" in marcus and "M2 Core payment" in marcus and "SEC-03" not in marcus


def test_command_line_without_milestones(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    scanner.main([str(SAMPLES / "work-items.csv"), "--today", "2027-01-26"])
    assert "Overall status: Amber" in capsys.readouterr().out
    summary = (tmp_path / "output" / "status-summary.md").read_text(encoding="utf-8")
    assert "Not checked (no milestones file)" in summary
