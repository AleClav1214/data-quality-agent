"""Test the review app (app.py) and its helpers without a browser, an API key
or any API calls. Streamlit's AppTest runs the real page."""

import csv
import io
from pathlib import Path

import anthropic
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import dq_agent.agent
import dq_agent.config
from dq_agent import dataset, mpg_data
from dq_agent.baseline import run_baseline
from dq_agent.report import build_html, issues_csv
from dq_agent.review import affected_rows, fix_effect, read_upload, suggest_limits

APP = str(Path(__file__).resolve().parents[1] / "app.py")
SECRET = "sk-ant-test-DO-NOT-SHOW-1234"


@pytest.fixture
def app(monkeypatch, tmp_path):
    """The page with no usable key and its own empty feedback file. Set to empty (not deleted) so that a real
    .env file in the project can't fill it in during tests."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("DQ_AGENT_MEMORY", str(tmp_path / "feedback.json"))
    monkeypatch.delenv("DQ_AGENT_MODEL", raising=False)
    monkeypatch.setattr(dq_agent.config, "is_private", lambda: True)  # as started by start_app.py
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _click(at, label):
    next(b for b in at.button if b.label == label).click()
    at.run()
    assert not at.exception
    return at


def _approvals(at):
    return [c for c in at.checkbox if c.label == "Approve this fix"]


def _metrics(at):
    return {m.label: m.value for m in at.metric}


def _page_text(at):
    return "\n".join(str(e.value) for kind in (at.markdown, at.caption, at.warning, at.info, at.error, at.text)
                     for e in kind)


# ---- helpers ---------------------------------------------------------------

def test_read_upload_keeps_values_as_typed_and_reads_excel_files():
    df = read_upload("﻿id,when\n007,01/02/2026\n,N/A\n".encode("utf-8"))
    assert df.columns.tolist() == ["id", "when"] and df["id"].tolist() == ["007", ""]
    assert read_upload("name\nJosé\n".encode("cp1252"))["name"].tolist() == ["José"]


@pytest.mark.parametrize("data, message", [
    (b"", "empty"), (b"a,b\n", "no rows"), (b"a,b\n1,2,3\n", "more values"), (b'a,b\n"1,2\n', "valid CSV")])
def test_bad_uploads_get_a_readable_message(data, message):
    with pytest.raises(ValueError, match=message):
        read_upload(data)


def test_fix_effect_describes_what_really_happens():
    df = pd.DataFrame({"w": ["1", "2,000", "3", "4", "5", ""]})
    number = {"issue_id": "I01", "category": "invalid_format", "column": "w", "rows": [1]}
    blank = {"issue_id": "I02", "category": "missing", "column": "w", "rows": [5]}
    assert "plain number in 1 row" in fix_effect(df, number)
    assert fix_effect(df, blank).startswith("Remove 1 row")  # not "fill in", whatever the advice says
    assert affected_rows(df, blank).index.tolist() == [7]  # row 5 is line 7 in Excel


def test_flagged_columns_are_shown_first():
    df = pd.DataFrame({"id": ["1"], "start": ["b"], "end": ["a"]})
    assert list(affected_rows(df, {"column": "start -> end", "rows": [0]})) == ["start", "end", "id"]
    assert list(affected_rows(df, {"column": None, "rows": [0]})) == ["id", "start", "end"]


def test_decisions_file_records_yes_and_no():
    state = run_baseline(pd.DataFrame({"a": ["1", "", "3"], "b": ["x", "x", ""]}))
    rows = list(csv.DictReader(io.StringIO(issues_csv(state.issues, {"I01"}))))
    assert [r["approved"] for r in rows] == ["yes"] + ["no"] * (len(rows) - 1) and len(rows) > 1
    assert {r["approved"] for r in csv.DictReader(io.StringIO(issues_csv(state.issues)))} == {""}


def test_html_report_records_decisions_and_escapes_file_content():
    df = pd.DataFrame({"a": ["1", "", "3"], "<img src=x>": ["x", "x", ""]})
    state = run_baseline(df)
    state.summary = "<script>alert(1)</script>"
    page = build_html(state, "my <file>", "Rule-based script", {"I01"})
    assert "<script" not in page and "<img" not in page and "my &lt;file&gt;" in page
    assert page.count("<td>Approved</td>") == 1
    assert page.count("<td>Not approved</td>") == len(state.issues) - 1
    assert "Decision" not in build_html(state, "x", "agent")  # not reviewed yet, so none is claimed


# ---- the page --------------------------------------------------------------

def test_demo_works_without_a_key_and_nothing_is_preapproved(app):
    _click(app, "Run audit")
    boxes = _approvals(app)
    assert boxes and not any(b.value for b in boxes)
    assert _metrics(app)["Rows before"] == _metrics(app)["Rows after"] == "400"
    assert next(d for d in app.download_button if "cleaned" in d.label).disabled


def test_only_the_ticked_fix_is_applied(app):
    _click(app, "Run audit")
    state = app.session_state["audit"]["state"]
    dupes = next(i for i in state.issues if i["category"] == "duplicate_row")
    next(b for b in _approvals(app) if b.key.endswith(dupes["issue_id"])).check()
    app.run()
    assert _metrics(app)["Rows after"] == "392"  # the 8 extra copies and nothing else
    assert _metrics(app)["Fixes approved"] == f"1 of {len(state.issues)}"
    assert state.data_unchanged()
    assert not next(d for d in app.download_button if "cleaned" in d.label).disabled


def test_results_never_carry_over_to_other_data_or_a_new_run(app):
    _click(app, "Run audit")
    _approvals(app)[0].check()
    app.run()
    _click(app, "Run audit")
    assert not any(b.value for b in _approvals(app))  # new run, fresh decisions
    app.selectbox[0].select("Demo: mailroom package log").run()
    assert not _approvals(app) and not app.metric


def test_agent_is_blocked_without_a_key(app):
    app.radio[0].set_value("AI agent").run()
    assert next(b for b in app.button if b.label == "Run audit").disabled
    assert "ANTHROPIC_API_KEY is not set" in _page_text(app)


def test_agent_needs_consent_and_never_shows_the_key(app, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    seen = {}

    def fake_agent(df, **kw):
        seen.update(kw)
        kw["log"]("[step 1] profile_dataset({}) -> no problems")
        state = run_baseline(df)
        state.model, state.summary = kw["model"], "![x](http://example.com/leak) done"
        return state

    monkeypatch.setattr(dq_agent.agent, "run_agent", fake_agent)
    app.radio[0].set_value("AI agent").run()
    assert next(b for b in app.button if b.label == "Run audit").disabled  # not until the cost is accepted
    assert "up to 30 calls to claude-haiku-5-5" in _page_text(app)
    app.checkbox[0].check().run()
    _click(app, "Run audit")
    assert seen["model"] == "claude-haiku-5-5" and seen["max_steps"] == 30
    assert "car models" in seen["dataset_description"]
    assert _approvals(app)
    text = _page_text(app)
    assert SECRET not in text
    assert "![x](" not in text  # model output is shown as plain text, so it can't load images or links


def test_api_errors_are_explained_not_crashed(app, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)

    def no_network(df, **kw):
        raise anthropic.APIConnectionError(request=None)

    monkeypatch.setattr(dq_agent.agent, "run_agent", no_network)
    app.radio[0].set_value("AI agent").run()
    app.checkbox[0].check().run()
    _click(app, "Run audit")
    assert "internet connection" in _page_text(app) and not _approvals(app)


def test_uploading_a_file_with_awkward_content(app):
    """Symbols that mean something in Markdown, and a column that has the same
    name as the row preview's label (this once crashed the page)."""
    data = ("Row in file,price_$,note\n" + "".join(f"{i},{i}.5,*ok* [x](y)\n" for i in range(1, 30))
            + "30,,$5 $6\n30,,$5 $6\n").encode("utf-8")
    app.selectbox[0].select("Upload my own CSV").run()
    assert not app.button  # nothing to run until a file is chosen
    app.file_uploader[0].set_value(("mine.csv", data, "text/csv")).run()
    assert not app.exception
    _click(app, "Run audit")
    for box in _approvals(app):
        box.check()
    app.run()
    assert not app.exception and _metrics(app)["Rows before"] == "31"


def test_uploading_an_empty_file_explains_the_problem(app):
    app.selectbox[0].select("Upload my own CSV").run()
    app.file_uploader[0].set_value(("mine.csv", b"", "text/csv")).run()
    assert not app.exception and "The file is empty" in _page_text(app)


# ---- realistic ranges and remembered feedback on the page ------------------

PACKAGES = "Demo: mailroom package log"


def _issue(at, category, column):
    return next(i for i in at.session_state["audit"]["state"].issues
                if (i["category"], i["column"]) == (category, column))


def _mark_fine(at, issue, positions, note):
    """Tick rows in the issue's table, write why, and save."""
    run = at.session_state["audit"]["run"]
    at.session_state[f"rows_{run}_{issue['issue_id']}"] = {"selection": {"rows": positions, "columns": [], "cells": []}}
    at.run()
    at.text_area(key=f"note_{run}_{issue['issue_id']}").set_value(note)
    at.button(key=f"save_{run}_{issue['issue_id']}").click()
    at.run()
    assert not at.exception


def test_realistic_weights_from_the_description_are_not_flagged(app):
    """21.5 lb was flagged as an error although the description says 0.1-150."""
    app.selectbox[0].select(PACKAGES).run()
    _click(app, "Run audit")
    issue = _issue(app, "out_of_range", "weight_lbs")
    weights = app.session_state["audit"]["state"].df.loc[issue["rows"], "weight_lbs"].astype(float)
    assert len(weights) == 20 and not weights.between(0.1, 150).any()
    assert "statistical guess, because" not in _page_text(app)


def test_rows_marked_fine_are_left_alone_and_remembered(app):
    app.selectbox[0].select(PACKAGES).run()
    _click(app, "Run audit")
    issue = _issue(app, "out_of_range", "weight_lbs")
    _mark_fine(app, issue, [0, 1], "scale was recalibrated")
    assert "Remove 18 rows" in _page_text(app) and "Saved." in "".join(s.value for s in app.success)

    _click(app, "Run audit")  # a later audit starts from the saved feedback
    assert "Remove 18 rows" in _page_text(app) and "scale was recalibrated" in _page_text(app)
    app.checkbox(key=f"approve_{app.session_state['audit']['run']}_{issue['issue_id']}").check().run()
    assert _metrics(app)["Rows before"] == "3,035" and _metrics(app)["Rows after"] == "3,017"

    app.button(key="forget_0").click().run()
    _click(app, "Run audit")
    assert "Remove 20 rows" in _page_text(app)


def test_feedback_needs_a_reason(app):
    _click(app, "Run audit")
    _mark_fine(app, app.session_state["audit"]["state"].issues[0], [0], "  ")
    assert "Write a reason first" in _page_text(app)
    assert "remembered for this kind" not in _page_text(app)


def test_agent_gets_the_feedback_and_the_ranges(app, monkeypatch):
    _click(app, "Run audit")
    _mark_fine(app, _issue(app, "missing", "horsepower"), [], "never published for these cars")
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    seen = {}

    def fake_agent(df, **kw):
        seen.update(kw)
        return run_baseline(df)

    monkeypatch.setattr(dq_agent.agent, "run_agent", fake_agent)
    app.radio[0].set_value("AI agent").run()
    assert "feedback remembered" in _page_text(app)  # the person is told it will be sent
    next(c for c in app.checkbox if "accept the cost" in c.label).check().run()
    _click(app, "Run audit")
    assert "never published for these cars" in seen["reviewer_notes"]
    assert "weight: lowest 1500.0, highest 6000.0" in seen["dataset_description"]


def test_damaged_feedback_file_is_reported_and_kept(app, tmp_path):
    (tmp_path / "feedback.json").write_text("{not json", encoding="utf-8")
    app.run()
    assert not app.exception and "damaged" in _page_text(app)
    assert (tmp_path / "feedback.json").read_text(encoding="utf-8") == "{not json"


@pytest.mark.parametrize("description, columns, expected", [
    (mpg_data.DESCRIPTION, ["mpg", "cylinders", "weight", "horsepower", "model_year"],
     {"mpg": (5, 60), "weight": (1500, 6000), "horsepower": (40, 300), "model_year": (70, 82)}),
    (dataset.DESCRIPTION, ["weight_lbs"], {"weight_lbs": (0.1, 150)}),
    ("temp goes from -5 to 40; speed is fast", ["temp", "speed"], {"temp": (-5, 40)}),
    ("weight was exported on 2026-04-30. age is 90-10", ["weight", "age"], {}),  # a date; backwards
    ("", ["weight"], {}),
])
def test_ranges_are_read_from_the_description(description, columns, expected):
    assert suggest_limits(description, columns) == expected


# ---- the public version ----------------------------------------------------

@pytest.fixture
def public_app(app, monkeypatch):
    """As a hosting service runs it, with a key present by mistake."""
    monkeypatch.undo()
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def test_public_is_the_default():
    """No address is set in config.toml, so only start_app.py makes it private."""
    assert dq_agent.config.is_private() is False


def test_public_visitors_cannot_run_the_agent(public_app, monkeypatch):
    def must_not_run(*a, **kw):
        raise AssertionError("the agent ran on the public version")

    monkeypatch.setattr(dq_agent.agent, "run_agent", must_not_run)
    public_app.radio[0].set_value("AI agent").run()
    button = next(b for b in public_app.button if b.label == "Run audit")
    assert button.disabled and "isn't available in the public demo" in _page_text(public_app)
    assert SECRET not in _page_text(public_app)


def test_public_feedback_is_kept_for_one_visit_and_not_written(public_app, monkeypatch, tmp_path):
    monkeypatch.setenv("DQ_AGENT_MEMORY", str(tmp_path / "feedback.json"))
    public_app.selectbox[0].select(PACKAGES).run()
    _click(public_app, "Run audit")
    _mark_fine(public_app, _issue(public_app, "out_of_range", "weight_lbs"), [0], "seen on the scale")
    _click(public_app, "Run audit")
    assert "Remove 19 rows" in _page_text(public_app) and "seen on the scale" in _page_text(public_app)
    assert not (tmp_path / "feedback.json").exists()

    someone_else = AppTest.from_file(APP, default_timeout=60).run()
    someone_else.selectbox[0].select(PACKAGES).run()
    _click(someone_else, "Run audit")
    assert "seen on the scale" not in _page_text(someone_else)


@pytest.mark.parametrize("data, message", [
    (b"a\n" + b"1\n" * 10_001, "10,000 rows"),
    (",".join(f"c{i}" for i in range(31)).encode() + b"\n" + b",".join([b"1"] * 31), "30 columns"),
    (b"a,b\n" + b"x" * 2_001 + b",1\n", "2,000 characters"),
    (b"a\n" + b"x" * 5_000_000, "5 MB")], ids=["rows", "columns", "long value", "size"])
def test_public_version_limits_huge_files_and_private_does_not(data, message):
    with pytest.raises(ValueError, match=message):
        read_upload(data, public=True)
    assert len(read_upload(data)) > 0


def test_public_app_applies_the_limits(public_app):
    public_app.selectbox[0].select("Upload my own CSV").run()
    public_app.file_uploader[0].set_value(("big.csv", b"a\n" + b"1\n" * 10_001, "text/csv")).run()
    assert not public_app.exception and "10,000 rows" in _page_text(public_app) and not public_app.button


def test_hostile_text_in_a_file_is_shown_as_plain_text(public_app):
    """Column names and values can't add scripts, links or images to the page."""
    data = ("<script>alert(1)</script>,![x](http://evil.test/a.png),[c](javascript:alert(1))\n"
            + "<img src=x>,=1+1,\n" * 5).encode()
    public_app.selectbox[0].select("Upload my own CSV").run()
    public_app.file_uploader[0].set_value(("../../x.csv", data, "text/csv")).run()
    _click(public_app, "Run audit")
    text = _page_text(public_app)
    assert not any(bad in text for bad in ("<script>", "![x](", "[c](", "<img"))


def test_every_page_ends_with_the_author_credit(app):
    def credits(at):
        return [c.value for c in at.caption if "Created by Alejandro Clavijo" in c.value]

    assert len(credits(app)) == 1  # before an audit
    assert "https://www.linkedin.com/in/aleclavijo/" in credits(app)[0]
    assert len(credits(_click(app, "Run audit"))) == 1  # with results
    app.selectbox[0].set_value("Upload my own CSV").run()
    assert not app.exception
    assert len(credits(app)) == 1  # waiting for a file
