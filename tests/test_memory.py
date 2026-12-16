"""Test the remembered feedback: what it matches, what it doesn't, and that the
accuracy evaluation never uses it."""

import json
from pathlib import Path

import pandas as pd
import pytest

from dq_agent import memory
from dq_agent.agent import run_agent

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def df():
    return pd.DataFrame({"id": ["a", "b", "c"], "w": ["21.5", "999", "23.8"], "email": ["x@y.z"] * 3})


def _issue(rows, category="out_of_range", column="w"):
    return {"issue_id": "I01", "category": category, "column": column, "rows": rows}


def _entry(path, df, issue):
    return memory.find(memory.for_file(memory.load(path), df), issue)


def test_feedback_follows_the_row_not_its_position(df, tmp_path):
    path = tmp_path / "m" / "f.json"
    memory.save(path, df, _issue([0, 1, 2]), [0, 2], "heavy but normal")
    later = pd.concat([pd.DataFrame({"id": ["new"], "w": ["800"], "email": ["q@y.z"]}), df], ignore_index=True)
    later = later[["w", "id", "email"]]  # new row on top, columns in another order
    issue = _issue([0, 1, 2, 3])
    assert memory.remembered_rows(later, issue, _entry(path, later, issue)) == [1, 3]


def test_a_changed_row_or_another_check_is_reviewed_again(df, tmp_path):
    path = tmp_path / "f.json"
    memory.save(path, df, _issue([0, 1]), [0], "ok")
    assert _entry(path, df, _issue([0], category="missing")) is None
    assert _entry(path, df.rename(columns={"w": "weight"}), _issue([0])) is None  # a different kind of file
    changed = df.copy()
    changed.at[0, "w"] = "215"
    assert memory.remembered_rows(changed, _issue([0]), _entry(path, changed, _issue([0]))) == []


def test_saving_again_replaces_this_files_marks_and_keeps_others(df, tmp_path):
    path = tmp_path / "f.json"
    other = df.assign(id=["p", "q", "r"])
    memory.save(path, other, _issue([0]), [0], "from another file")
    memory.save(path, df, _issue([0, 1]), [0, 1], "both fine")
    memory.save(path, df, _issue([0, 1]), [0], "row b was wrong after all")
    entry = _entry(path, df, _issue([0, 1]))
    assert memory.remembered_rows(df, _issue([0, 1]), entry) == [0]
    assert memory.remembered_rows(other, _issue([0]), entry) == [0]
    assert [n["text"] for n in entry["notes"]] == ["from another file", "both fine", "row b was wrong after all"]
    memory.forget(path, entry)
    assert memory.load(path) == []


def test_row_contents_are_not_stored(df, tmp_path):
    path = tmp_path / "f.json"
    memory.save(path, df, _issue([0]), [0], "ok")
    text = path.read_text(encoding="utf-8")
    assert "x@y.z" not in text and "21.5" not in text


def test_damaged_file_is_never_overwritten(df, tmp_path):
    path = tmp_path / "f.json"
    for bad in ("{oops", "[1, 2]", json.dumps([{"kind": "x"}])):
        path.write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError, match="damaged"):
            memory.save(path, df, _issue([0]), [0], "ok")
        assert path.read_text(encoding="utf-8") == bad


def test_agent_prompt_has_feedback_only_when_given(df):
    class Stop(Exception):
        pass

    class Client:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            self.goal = kw["messages"][0]["content"]
            raise Stop

    goals = []
    for notes in ("", "- weight is fine"):
        client = Client()
        with pytest.raises(Stop):
            run_agent(df, client=client, reviewer_notes=notes, verbose=False)
        goals.append(client.goal)
    assert "feedback" not in goals[0] and "- weight is fine" in goals[1]


def test_evaluation_never_uses_feedback_or_limits():
    """Scores must come from the auditor alone, not from a person's corrections."""
    for name in ("scripts/run_all.py", "scripts/run_audit.py", "scripts/cleaning_chart.py", "dq_agent/compare.py"):
        code = (ROOT / name).read_text(encoding="utf-8")
        assert not any(word in code for word in ("reviewer_notes", "memory", "limits=", "suggest_limits")), name
