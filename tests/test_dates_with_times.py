"""Exported data often writes dates with a time, e.g. 2024-10-24T00:00:00.000.
The audit should accept that, and a fix should never lose or invent a time."""

import pandas as pd
import pytest

from dq_agent import tools
from dq_agent.baseline import run_baseline
from dq_agent.fixes import apply_fixes
from dq_agent.tools import AuditState


def make_state(**columns):
    return AuditState(df=pd.DataFrame(columns, dtype=str), reference_date=pd.Timestamp("2026-06-01"))


def flagged(state, category):
    return sorted(r for f in state.findings.values() if f.category == category for r in f.rows)


def test_standard_dates_with_a_time_are_not_flagged():
    state = make_state(d=["2024-10-24", "2024-10-24T00:00:00.000", "2024-10-24 09:30", "2024-10-24T09:30:00Z",
                          "2024-10-24T09:30:00-05:00", "10/24/2024", "2024-02-30T00:00:00", "soon"])
    tools.check_date_values(state, "d")
    assert flagged(state, "date_format") == [5, 6, 7]


def test_a_time_later_today_is_not_a_future_date():
    state = make_state(d=["2026-06-01T23:59:00", "2026-06-02T00:00:00", "2026-01-01T08:00:00", "2025-12-31T23:00:00"])
    tools.check_date_values(state, "d", min_date="2026-01-01")
    assert flagged(state, "date_out_of_range") == [1, 3]


def test_order_uses_times_only_when_both_dates_have_one():
    state = make_state(start=["2026-05-01T10:00:00", "2026-05-01T10:00:00", "2026-05-01T10:00:00"],
                       end=["2026-05-01T09:00:00", "2026-05-01", "2026-04-30"])
    tools.check_date_order(state, "start", "end")
    assert flagged(state, "date_order") == [0, 2]


def test_a_column_of_times_is_not_a_date_column():
    state = make_state(t=["07:44", "10:42", "8:43 PM"] * 10, d=["2026-05-01T07:44:00Z", "2026-05-01T07:44:00-05:00", ""] * 10)
    kinds = {c["column"]: c["inferred_type"] for c in tools.profile_dataset(state)["columns"]}
    assert kinds == {"t": "category", "d": "date"}


@pytest.mark.parametrize("before, after", [
    ("3/25/2026 4:05 PM", "2026-03-25 16:05:00"),
    ("3/25/2026, 12:00 AM", "2026-03-25 00:00:00"),
    ("Mar 25, 2026 16:05:09", "2026-03-25 16:05:09"),
    ("3/25/2026 16:05 -05:00", "2026-03-25 16:05:00-05:00"),
    ("2026-03-25T16:05:00.000", "2026-03-25 16:05:00"),
    ("3/25/2026", "2026-03-25"),
    ("5/3/2026 4:05 PM", None),   # March or May: nothing says which
    ("3/25/2026 29:05", None),    # no such time
    ("16:05", None),              # no date at all
])
def test_fix_keeps_the_time_and_never_guesses(before, after):
    df = pd.DataFrame({"d": [before]})
    issue = {"issue_id": "I01", "category": "date_format", "column": "d", "rows": [0]}
    cleaned, _ = apply_fixes(df, [issue])
    assert cleaned["d"].tolist() == ([after] if after else [])


def test_other_dates_with_times_settle_the_day_and_month():
    df = pd.DataFrame({"d": ["25/03/2026 10:00", "05/03/2026 11:30"]})
    issue = {"issue_id": "I01", "category": "date_format", "column": "d", "rows": [0, 1]}
    cleaned, _ = apply_fixes(df, [issue])
    assert cleaned["d"].tolist() == ["2026-03-25 10:00:00", "2026-03-05 11:30:00"]


def test_a_fixed_column_passes_the_next_audit():
    df = pd.DataFrame({"d": ["2026-03-01T08:00:00"] * 30 + ["3/25/2026 4:05 PM"], "n": [str(i) for i in range(31)]})
    issues = [i for i in run_baseline(df, "2026-06-01").issues if i["category"] == "date_format"]
    assert [i["rows"] for i in issues] == [[30]]
    cleaned, _ = apply_fixes(df, issues)
    assert not [i for i in run_baseline(cleaned, "2026-06-01").issues if i["category"].startswith("date")]
