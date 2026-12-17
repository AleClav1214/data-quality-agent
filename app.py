"""Review app: upload a CSV, audit it, approve fixes one by one, download the
cleaned copy.

    python start_app.py        on your own computer, with the AI agent
    streamlit run app.py       the public version, for a hosting service

Works without an API key: the rule-based script needs none, and demo data is
included. The AI agent is offered only on your own computer, once
ANTHROPIC_API_KEY is set (environment variable or .env file). The page never
asks for the key or shows it. The public version has no agent, so visitors
can't spend the owner's credit, and keeps nothing they upload or write.
"""

from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from dq_agent import dataset, memory, mpg_data
from dq_agent.baseline import run_baseline
from dq_agent.config import DEV_MODEL, api_key_problem, is_private, load_dotenv
from dq_agent.fixes import apply_fixes
from dq_agent.report import SEVERITY_ORDER, build_html, issues_csv
from dq_agent.review import (MAX_PREVIEW_ROWS, PUBLIC_MAX_BYTES, PUBLIC_MAX_COLUMNS, PUBLIC_MAX_ROWS,
                             affected_rows, fix_effect, numeric_columns, read_upload, suggest_limits,
                             without_rows)
from dq_agent.tools import fingerprint

ROOT = Path(__file__).resolve().parent
MAX_STEPS = 30
REPO = "https://github.com/AleClav1214/data-quality-agent"
LINKEDIN = "https://www.linkedin.com/in/aleclavijo/"
UPLOAD = "Upload my own CSV"
DEMOS = {
    "Demo: car specifications (Auto MPG)": ("mpg_messy", mpg_data.DESCRIPTION, None),
    "Demo: mailroom package log": ("package_log_messy", dataset.DESCRIPTION, dataset.REFERENCE_DATE),
}
SCRIPT, AGENT = "Rule-based script", "AI agent"


def end_page() -> None:
    """Show who made the app, then stop. Every path through the page ends here."""
    st.divider()
    st.caption(f"Created by Alejandro Clavijo · [LinkedIn]({LINKEDIN}) · [GitHub]({REPO})", text_alignment="center")
    st.stop()


def plain(text) -> str:
    """Show text exactly as written. Values come from the uploaded file or the
    model, so they must not be able to add links, images or formatting."""
    return re.sub(r"([\\`*_\[\]{}$~#<>|:!])", r"\\\1", str(text))


def feedback_store() -> Path | list:
    """A file on your own computer; on the public version, this visit only."""
    if not PRIVATE:
        return st.session_state.setdefault("feedback", [])
    return Path(os.environ.get("DQ_AGENT_MEMORY") or ROOT / "memory" / "feedback.json")


def edit_limits(df, data_id: str, description: str, name: str) -> dict[str, tuple]:
    """A small table of realistic ranges, filled in from the description."""
    if st.session_state.get("columns_of") != data_id:  # work this out once per file, not on every click
        st.session_state["numeric_columns"] = numeric_columns(df)
        st.session_state["columns_of"] = data_id
    columns = st.session_state["numeric_columns"]
    if not columns:
        return {}
    found = suggest_limits(description, columns)
    st.markdown("**Realistic range for each number column**")
    st.caption("Filled in from your description where it gives a range. Check the numbers and correct them if needed. "
               "A column left blank is checked with a statistical guess, which flags unusual values even when "
               "they are normal.")
    start = pd.DataFrame({"Column": columns, "Lowest": [found.get(c, (None, None))[0] for c in columns],
                          "Highest": [found.get(c, (None, None))[1] for c in columns]})
    start[["Lowest", "Highest"]] = start[["Lowest", "Highest"]].astype(float)
    table = st.data_editor(start, hide_index=True, disabled=["Column"], key=f"limits_{name}_{sorted(found.items())}",
                           column_config={c: st.column_config.NumberColumn(format="plain", step=0.01)
                                          for c in ("Lowest", "Highest")})
    limits = {}
    for c, lo, hi in table.itertuples(index=False):
        lo, hi = (None if pd.isna(v) else float(v) for v in (lo, hi))
        if lo is not None and hi is not None and lo >= hi:
            st.error(f"For {plain(c)}, the lowest value must be below the highest.")
            end_page()
        if lo is not None or hi is not None:
            limits[c] = (lo, hi)
    return limits


def save_feedback(df, issue: dict, table_key: str, note_key: str, unseen: list[int]) -> None:
    """Runs when "Save feedback" is clicked, before the page redraws. `unseen` are
    rows marked fine earlier that are too far down the list to be shown."""
    note = st.session_state[note_key].strip()
    if not note:
        st.session_state["feedback_result"] = (issue["issue_id"], "Write a reason first, so it makes sense next time.")
        return
    fine = [issue["rows"][p] for p in st.session_state[table_key]["selection"]["rows"]] + unseen
    try:
        memory.save(feedback_store(), df, issue, fine, note)
        st.session_state[note_key] = ""
        st.session_state["feedback_result"] = (issue["issue_id"], "")
    except (OSError, ValueError) as exc:
        st.session_state["feedback_result"] = (issue["issue_id"], f"Couldn't save the feedback. {exc}")


def run_ai_agent(df, description: str, reference_date: str, model: str, notes: str):
    """Run the agent with live progress. Returns None after showing an error."""
    import anthropic

    from dq_agent.agent import run_agent

    with st.status(f"The agent is auditing the data ({model})...", expanded=True) as status:
        try:
            state = run_agent(df, dataset_description=description, model=model, max_steps=MAX_STEPS,
                              reference_date=reference_date, reviewer_notes=notes,
                              log=lambda line: st.text(line[:300]))
        except anthropic.AuthenticationError:
            problem = "Anthropic didn't accept the API key. Check the value you saved."
        except anthropic.RateLimitError:
            problem = "The API is limiting requests right now. Wait a minute and try again."
        except anthropic.APIConnectionError:
            problem = "Couldn't reach the API. Check your internet connection."
        except anthropic.APIStatusError as exc:
            problem = f"The API returned an error (status {exc.status_code}). Check your credit balance and the model name."
        else:
            status.update(label="Audit finished", state="complete", expanded=False)
            return state
        status.update(label="The audit stopped", state="error")
    st.error(problem)
    return None


st.set_page_config(page_title="Data Quality Agent", layout="centered")
PRIVATE = is_private()
if PRIVATE:
    load_dotenv(ROOT / ".env")
st.title("Data Quality Agent")
st.write("Find problems in a dataset, decide which fixes to accept, and download a cleaned copy. "
         "Your original file is never changed.")
if not PRIVATE:
    st.caption(f"This is the public demo. [See how it works, or run it yourself with the AI agent]({REPO}).")

# ---- 1. Data ---------------------------------------------------------------
st.header("1. Choose the data")
source = st.selectbox("Data", [*DEMOS, UPLOAD])
if source == UPLOAD:
    upload = st.file_uploader("CSV file", type="csv")
    if not PRIVATE:
        st.caption("Your file goes to the server running this demo, is used for this visit only, and isn't saved by "
                   "the app. Please don't upload personal or confidential data. "
                   f"Limits: {PUBLIC_MAX_BYTES / 1e6:.0f} MB, {PUBLIC_MAX_ROWS:,} rows, {PUBLIC_MAX_COLUMNS} columns.")
    if upload is None:
        st.info("Choose a CSV file to continue, or pick a demo dataset above.")
        end_page()
    try:
        df = read_upload(upload.getvalue(), public=not PRIVATE)
    except ValueError as exc:
        st.error(str(exc))
        end_page()
    name, default_description, default_date = Path(upload.name).stem, "", None
else:
    name, default_description, default_date = DEMOS[source]
    df = read_upload((ROOT / "data" / f"{name}.csv").read_bytes())

st.caption(f"{len(df):,} rows, {len(df.columns)} columns")
st.dataframe(df.head(5), hide_index=True)
description = st.text_area(
    "What does this data represent?", default_description, key=f"description_{name}", height=140, max_chars=4000,
    help="The script uses only the realistic ranges given here. The AI agent uses all of it. "
         "Say what one row is, which IDs are unique, and what values are realistic.")
audit_date = st.date_input("Today's date for the audit",
                           date.fromisoformat(default_date) if default_date else "today",
                           key=f"date_{name}", help="Dates after this day are flagged as being in the future.")

data_id = fingerprint(df)
limits = edit_limits(df, data_id, description, name)

try:
    remembered = memory.for_file(memory.load(feedback_store()), df)
except ValueError as exc:
    st.error(str(exc))
    end_page()
# Always reserve this spot: if it appeared only after the first save, every panel below would shift by one.
memory_spot = st.container()
if remembered:
    with memory_spot.expander(f"Feedback remembered for this kind of file ({len(remembered)})"):
        st.caption(("Saved on this computer only." if PRIVATE else "Kept until you close or reload this page.")
                   + " It applies to any file with the same column names.")
        for n, entry in enumerate(remembered):
            st.write(f"**{plain(entry['column'] or 'Whole rows')}** ({entry['category'].replace('_', ' ')}): "
                     f"{len(entry['fine_rows'])} marked fine. {plain(memory.notes_text(entry))}")
            st.button("Forget this", key=f"forget_{n}", on_click=memory.forget, args=(feedback_store(), entry))

# ---- 2. Auditor ------------------------------------------------------------
st.header("2. Run the audit")
mode = st.radio("Auditor", [SCRIPT, AGENT], captions=[
    "Free and instant. Runs the same checks on every column and can't tell unusual from wrong.",
    "Chooses checks that fit the data and explains its findings. Uses a paid API."])
model = os.environ.get("DQ_AGENT_MODEL") or DEV_MODEL
ready = True
if mode == AGENT:
    problem = api_key_problem(os.environ)
    if not PRIVATE:
        st.info("The AI agent isn't available in the public demo, because every run is billed to the owner's API key. "
                f"To use it, [run the app on your own computer]({REPO}#quick-start) with your own key.")
        ready = False
    elif problem:
        st.warning(f"{problem} Add it to a .env file in the project folder (see .env.example) and restart "
                   "the app. The rule-based script works without a key.")
        ready = False
    else:
        st.warning(f"This makes up to {MAX_STEPS} calls to {model}, billed to the API key on this computer. "
                   "Column names, counts and sample values, including a few whole rows, are sent to Anthropic"
                   + (", along with the feedback remembered for this kind of file." if remembered else "."))
        ready = st.checkbox("I accept the cost, and this data may be sent")

if st.button("Run audit", type="primary", disabled=not ready) and ready:
    if mode == AGENT:
        ranges = "; ".join(f"{c}: lowest {'any' if lo is None else lo}, highest {'any' if hi is None else hi}"
                           for c, (lo, hi) in limits.items())
        state = run_ai_agent(df, description + (f" Realistic ranges confirmed by a person: {ranges}." if ranges else ""),
                             audit_date.isoformat(), model, memory.notes_for_agent(remembered))
    else:
        state = run_baseline(df, reference_date=audit_date.isoformat(), limits=limits)
    st.session_state.pop("audit", None)
    if state is not None:
        st.session_state["runs"] = st.session_state.get("runs", 0) + 1  # new run, fresh unticked boxes
        st.session_state["audit"] = {"state": state, "mode": mode, "data_id": data_id, "limits": limits,
                                     "run": st.session_state["runs"]}

audit = st.session_state.get("audit")
if audit is None or audit["data_id"] != data_id:  # never show one file's findings next to another
    end_page()
state = audit["state"]

# ---- 3. Review -------------------------------------------------------------
st.header("3. Review the issues")
st.caption(f"Audited by: {audit['mode']}" + (f" ({state.model})" if state.model else ""))
if audit["limits"] != limits:
    st.warning("You changed the realistic ranges after this audit. Run it again to use them.")
if audit["mode"] == AGENT and not state.done:
    st.warning(f"The agent stopped early ({plain(state.stop_reason)}), so this list may be incomplete.")
if audit["mode"] == AGENT and state.summary:
    st.write(plain(state.summary))
if audit["mode"] == SCRIPT:
    st.info("The script flags everything its rules match, including things that may be normal, such as a "
            "blank that is supposed to be blank. Look at the rows before you approve a fix.")
if not state.issues:
    st.success("No issues were logged.")

approved: set[str] = set()
kept: dict[str, int] = {}    # issue ID -> rows the person marked fine
notes: dict[str, str] = {}   # issue ID -> why
to_fix: list[dict] = []      # the issues without the rows marked fine
for issue in sorted(state.issues, key=lambda i: (SEVERITY_ORDER[i["severity"]], -len(i["rows"]))):
    iid = issue["issue_id"]
    with st.container(border=True, key=f"issue_{audit['run']}_{iid}"):
        st.markdown(f"**{plain(issue['description'])}**")
        st.caption(f"{iid} · {issue['severity']} severity")
        if audit["mode"] == AGENT:
            st.write(f"Why it matters: {plain(issue['why_it_matters'])}")
        st.write(f"Advice: {plain(issue['suggested_fix'])}")
        if "statistical outlier rule" in issue["description"]:
            st.caption("This is only a statistical guess, because no realistic range is set for this column. "
                       "Set one in step 1 and run the audit again.")
        entry = memory.find(remembered, issue)
        table_key, note_key = f"rows_{audit['run']}_{iid}", f"note_{audit['run']}_{iid}"
        before = memory.remembered_rows(df, issue, entry)
        unseen = [r for r in before if r in set(issue["rows"][MAX_PREVIEW_ROWS:])]
        if table_key not in st.session_state:  # first time shown: start from what was marked fine before
            st.session_state[table_key] = {"selection": {"columns": [], "cells": [], "rows": [
                p for p, r in enumerate(issue["rows"][:MAX_PREVIEW_ROWS]) if r in set(before)]}}
        earlier = st.container()  # reserved for the same reason
        if entry:
            earlier.info(f"Your earlier feedback: {plain(memory.notes_text(entry))}"
                    + (f" ({len(before)} of these rows were marked fine.)" if before else ""))
        with st.expander("See the rows and give feedback", key=f"panel_{audit['run']}_{iid}", on_change="rerun"):
            st.caption("Tick the rows that are fine (the box in the header ticks them all). "
                       "The fix will leave them alone."
                       + (f" Showing the first {MAX_PREVIEW_ROWS:,} of {len(issue['rows']):,}."
                          if len(issue["rows"]) > MAX_PREVIEW_ROWS else ""))
            picked = st.dataframe(affected_rows(df, issue), key=table_key, on_select="rerun",
                                  selection_mode="multi-row")
            fine = [issue["rows"][p] for p in picked.selection.rows] + unseen
            st.text_area("Why are these rows fine, or why shouldn't this change be made?", key=note_key, height=80, max_chars=1000,
                         placeholder="For example: heavy, but a normal weight for a large box")
            st.button("Save feedback", key=f"save_{audit['run']}_{iid}", on_click=save_feedback,
                      args=(df, issue, table_key, note_key, unseen),
                      help="Remembered for the next file with the same columns"
                           + (", on this computer." if PRIVATE else ", until you close or reload this page."))
            result = st.session_state.get("feedback_result")
            if result and result[0] == iid:
                if result[1]:
                    st.error(result[1])
                else:
                    st.success("Saved. It will be used the next time you audit this kind of file"
                               + ("." if PRIVATE else " during this visit."))
        remaining = without_rows(issue, fine)
        to_fix.append(remaining)
        kept[iid], notes[iid] = len(fine), memory.notes_text(entry)
        if not remaining["rows"]:
            st.write("You marked every row here as fine, so there is nothing to fix.")
            continue
        st.write(f"**If you approve:** {fix_effect(df, remaining)}"
                 + (f" Rows marked fine and left alone: {len(fine)}." if fine else ""))
        if st.checkbox("Approve this fix", key=f"approve_{audit['run']}_{iid}"):
            approved.add(iid)
st.session_state.pop("feedback_result", None)  # shown once

# ---- 4. Download -----------------------------------------------------------
st.header("4. Download")
cleaned, _ = apply_fixes(df, to_fix, approved=approved)
left, middle, right = st.columns(3)
left.metric("Fixes approved", f"{len(approved)} of {len(state.issues)}")
middle.metric("Rows before", f"{len(df):,}")
right.metric("Rows after", f"{len(cleaned):,}", delta=len(cleaned) - len(df) or None, delta_color="off")
if not approved:
    st.info("Approve at least one fix to download a cleaned copy.")
st.download_button("Download cleaned CSV", cleaned.to_csv(index=False).encode("utf-8-sig"),
                   f"{name}_cleaned.csv", "text/csv", type="primary", disabled=not approved)
st.download_button("Download the decisions (CSV)", issues_csv(state.issues, approved, kept, notes).encode("utf-8-sig"),
                   f"{name}_decisions.csv", "text/csv")
st.download_button("Download the full report (web page)", build_html(state, name, audit["mode"], approved, kept, notes),
                   f"{name}_report.html", "text/html")
st.caption("Original data unchanged: " + ("yes, verified by fingerprint." if state.data_unchanged() else "NO."))

end_page()
