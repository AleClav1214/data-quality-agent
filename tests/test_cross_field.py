"""Test check_cross_field: rules that link two columns (IF ... THEN ...)."""

import json
from pathlib import Path

import pandas as pd
import pytest

from dq_agent.agent import SYSTEM_PROMPT
from dq_agent.registry import TOOL_SPECS, dispatch, to_model_text
from dq_agent.tools import AuditState, check_cross_field, load_csv

DATA = Path(__file__).resolve().parents[1] / "data"


def _state(rows: dict) -> AuditState:
    return AuditState(df=pd.DataFrame(rows, dtype=str))


ORDERS = {
    "status": ["Shipped", "shipped ", "Pending", "Shipped", "Cancelled"],
    "ship_date": ["2026-01-02", "", "", "2026-01-05", "2026-01-09"],
    "plan": ["Free", "Free", "Pro", "Free", "Pro"],
    "price": ["0", "9.99", "20", "n/a", "x"],
}


def test_required_value_missing():
    state = _state(ORDERS)
    r = check_cross_field(state, "status", "ship_date", "present", if_values=["Shipped"])
    (f,) = r["findings"]
    assert f["category"] == "missing" and f["column"] == "ship_date"
    assert state.findings[f["finding_id"]].rows == [1]  # ' shipped ' matches: trimmed, case-insensitive
    assert r["rows_meeting_condition"] == 3


def test_must_be_blank_and_one_of_are_inconsistent():
    state = _state(ORDERS)
    r = check_cross_field(state, "status", "ship_date", "blank", if_values=["Cancelled"])
    assert r["findings"][0]["category"] == "inconsistent"
    r = check_cross_field(state, "ship_date", "status", "one_of", if_present=True, then_values=["Shipped"])
    assert state.findings[r["findings"][0]["finding_id"]].rows == [4]


def test_between_skips_blanks_and_text_and_reports_counts():
    state = _state(ORDERS)
    r = check_cross_field(state, "plan", "price", "between", if_values=["Free"], then_min=0, then_max=0)
    (f,) = r["findings"]
    assert f["category"] == "out_of_range"
    assert state.findings[f["finding_id"]].rows == [1]  # 9.99 on a free plan; 'n/a' is skipped
    assert (r["rows_meeting_condition"], r["rows_checked_against_rule"], r["rows_skipped"]) == (3, 2, 1)


def test_numeric_condition():
    state = _state({"seats": ["2", "7", "8", "abc"], "kind": ["car", "car", "van", "van"]})
    r = check_cross_field(state, "seats", "kind", "one_of", if_min=7, then_values=["van"])
    assert state.findings[r["findings"][0]["finding_id"]].rows == [1]
    assert "at least 7" in r["rule"]


@pytest.mark.parametrize("args", [
    {"require": "present"},                                              # no condition
    {"require": "present", "if_values": ["a"], "if_present": True},      # two conditions
    {"require": "sometimes", "if_values": ["a"]},                        # unknown requirement
    {"require": "one_of", "if_values": ["a"]},                           # one_of without values
    {"require": "between", "if_values": ["a"]},                          # between without limits
])
def test_bad_rules_are_rejected(args):
    with pytest.raises(ValueError):
        check_cross_field(_state(ORDERS), "status", "ship_date", **args)


def test_errors_go_back_to_the_agent_as_data():
    state = _state(ORDERS)
    out = dispatch(state, "check_cross_field", {"if_column": "nope", "then_column": "status", "require": "present",
                                                "if_present": True})
    assert "Unknown column" in out["error"] and state.tool_log[-1]["error"]


def test_package_log_blanks_are_explained_by_status():
    """The decoy: blank pickup dates are expected for packages not picked up.
    A rule that holds on every row is the evidence the agent needs to skip them."""
    state = AuditState(df=load_csv(DATA / "package_log_messy.csv"))
    for args in ({"if_column": "status", "if_values": ["Picked Up"], "then_column": "pickup_date",
                  "require": "present"},
                 {"if_column": "pickup_date", "if_present": False, "then_column": "status",
                  "require": "one_of", "then_values": ["Waiting", "Returned"]}):
        r = json.loads(to_model_text(dispatch(state, "check_cross_field", args)))
        assert r["findings"] == [] and r["rows_meeting_condition"] > 0
    assert state.data_unchanged()


def test_a_sound_rule_raises_no_alarms_on_clean_data():
    """Real cars with 5+ cylinders all weigh at least 2,400 lbs, so on the clean
    data this rule flags nothing: the tool doesn't invent problems."""
    state = AuditState(df=load_csv(DATA / "mpg_clean.csv"))
    r = check_cross_field(state, "cylinders", "weight", "between", if_min=5, then_min=2400)
    assert r["findings"] == [] and r["rows_checked_against_rule"] > 150


def test_tool_is_offered_to_the_agent():
    spec = next(s for s in TOOL_SPECS if s["name"] == "check_cross_field")
    assert set(spec["input_schema"]["required"]) == {"if_column", "then_column", "require"}
    assert "check_cross_field" in SYSTEM_PROMPT
    # no hints about the test datasets' answers in what the model sees
    text = (json.dumps(spec) + SYSTEM_PROMPT).lower()
    assert "cylinder" not in text and "pickup" not in text
