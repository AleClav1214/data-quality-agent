"""Review app: upload a CSV, audit it, approve fixes one by one, download the
cleaned copy.

    streamlit run app.py

Works without an API key: the rule-based script needs none, and demo data is
included. The AI agent is offered once ANTHROPIC_API_KEY is set (environment
variable or .env file). The page never asks for the key or shows it.
"""

from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path

import streamlit as st

from dq_agent import dataset, mpg_data
from dq_agent.baseline import run_baseline
from dq_agent.config import DEV_MODEL, api_key_problem, load_dotenv
from dq_agent.fixes import apply_fixes
from dq_agent.report import SEVERITY_ORDER, build_html, issues_csv
from dq_agent.review import MAX_PREVIEW_ROWS, affected_rows, fix_effect, read_upload
from dq_agent.tools import fingerprint

ROOT = Path(__file__).resolve().parent
MAX_STEPS = 30
UPLOAD = "Upload my own CSV"
DEMOS = {
    "Demo: car specifications (Auto MPG)": ("mpg_messy", mpg_data.DESCRIPTION, None),
    "Demo: mailroom package log": ("package_log_messy", dataset.DESCRIPTION, dataset.REFERENCE_DATE),
}
SCRIPT, AGENT = "Rule-based script", "AI agent"


def plain(text) -> str:
    """Show text exactly as written. Values come from the uploaded file or the
    model, so they must not be able to add links, images or formatting."""
    return re.sub(r"([\\`*_\[\]{}$~#<>|:!])", r"\\\1", str(text))


def run_ai_agent(df, description: str, reference_date: str, model: str):
    """Run the agent with live progress. Returns None after showing an error."""
    import anthropic

    from dq_agent.agent import run_agent

    with st.status(f"The agent is auditing the data ({model})...", expanded=True) as status:
        try:
            state = run_agent(df, dataset_description=description, model=model, max_steps=MAX_STEPS,
                              reference_date=reference_date, log=lambda line: st.text(line[:300]))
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
load_dotenv(ROOT / ".env")
st.title("Data Quality Agent")
st.write("Find problems in a dataset, decide which fixes to accept, and download a cleaned copy. "
         "Your original file is never changed.")

# ---- 1. Data ---------------------------------------------------------------
st.header("1. Choose the data")
source = st.selectbox("Data", [*DEMOS, UPLOAD])
if source == UPLOAD:
    upload = st.file_uploader("CSV file", type="csv")
    if upload is None:
        st.info("Choose a CSV file to continue, or pick a demo dataset above.")
        st.stop()
    try:
        df = read_upload(upload.getvalue())
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    name, default_description, default_date = Path(upload.name).stem, "", None
else:
    name, default_description, default_date = DEMOS[source]
    df = read_upload((ROOT / "data" / f"{name}.csv").read_bytes())

st.caption(f"{len(df):,} rows, {len(df.columns)} columns")
st.dataframe(df.head(5), hide_index=True)
description = st.text_area(
    "What does this data represent?", default_description, key=f"description_{name}", height=140,
    help="Only the AI agent uses this. Say what one row is, which IDs are unique, and what values are realistic.")
audit_date = st.date_input("Today's date for the audit",
                           date.fromisoformat(default_date) if default_date else "today",
                           key=f"date_{name}", help="Dates after this day are flagged as being in the future.")

# ---- 2. Auditor ------------------------------------------------------------
st.header("2. Run the audit")
mode = st.radio("Auditor", [SCRIPT, AGENT], captions=[
    "Free and instant. Runs the same checks on every column and can't tell unusual from wrong.",
    "Chooses checks that fit the data and explains its findings. Uses a paid API."])
model = os.environ.get("DQ_AGENT_MODEL") or DEV_MODEL
ready = True
if mode == AGENT:
    problem = api_key_problem(os.environ)
    if problem:
        st.warning(f"{problem} Add it to a .env file in the project folder (see .env.example) and restart "
                   "the app. The rule-based script works without a key.")
        ready = False
    else:
        st.warning(f"This makes up to {MAX_STEPS} calls to {model}, billed to the API key on this computer. "
                   "Column names, counts and sample values, including a few whole rows, are sent to Anthropic.")
        ready = st.checkbox("I accept the cost, and this data may be sent")

data_id = fingerprint(df)
if st.button("Run audit", type="primary", disabled=not ready):
    if mode == AGENT:
        state = run_ai_agent(df, description, audit_date.isoformat(), model)
    else:
        state = run_baseline(df, reference_date=audit_date.isoformat())
    st.session_state.pop("audit", None)
    if state is not None:
        st.session_state["runs"] = st.session_state.get("runs", 0) + 1  # new run, fresh unticked boxes
        st.session_state["audit"] = {"state": state, "mode": mode, "data_id": data_id,
                                     "run": st.session_state["runs"]}

audit = st.session_state.get("audit")
if audit is None or audit["data_id"] != data_id:  # never show one file's findings next to another
    st.stop()
state = audit["state"]

# ---- 3. Review -------------------------------------------------------------
st.header("3. Review the issues")
st.caption(f"Audited by: {audit['mode']}" + (f" ({state.model})" if state.model else ""))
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
for issue in sorted(state.issues, key=lambda i: (SEVERITY_ORDER[i["severity"]], -len(i["rows"]))):
    iid = issue["issue_id"]
    with st.container(border=True):
        st.markdown(f"**{plain(issue['description'])}**")
        st.caption(f"{iid} · {issue['severity']} severity")
        if audit["mode"] == AGENT:
            st.write(f"Why it matters: {plain(issue['why_it_matters'])}")
        st.write(f"Advice: {plain(issue['suggested_fix'])}")
        with st.expander("See the rows"):
            if len(issue["rows"]) > MAX_PREVIEW_ROWS:
                st.caption(f"First {MAX_PREVIEW_ROWS} of {len(issue['rows']):,}")
            st.dataframe(affected_rows(df, issue))
        st.write(f"**If you approve:** {fix_effect(df, issue)}")
        if st.checkbox("Approve this fix", key=f"approve_{audit['run']}_{iid}"):
            approved.add(iid)

# ---- 4. Download -----------------------------------------------------------
st.header("4. Download")
cleaned, _ = apply_fixes(df, state.issues, approved=approved)
left, middle, right = st.columns(3)
left.metric("Fixes approved", f"{len(approved)} of {len(state.issues)}")
middle.metric("Rows before", f"{len(df):,}")
right.metric("Rows after", f"{len(cleaned):,}", delta=len(cleaned) - len(df) or None, delta_color="off")
if not approved:
    st.info("Approve at least one fix to download a cleaned copy.")
st.download_button("Download cleaned CSV", cleaned.to_csv(index=False).encode("utf-8-sig"),
                   f"{name}_cleaned.csv", "text/csv", type="primary", disabled=not approved)
st.download_button("Download the decisions (CSV)", issues_csv(state.issues, approved).encode("utf-8-sig"),
                   f"{name}_decisions.csv", "text/csv")
st.download_button("Download the full report (web page)", build_html(state, name, audit["mode"], approved),
                   f"{name}_report.html", "text/html")
st.caption("Original data unchanged: " + ("yes, verified by fingerprint." if state.data_unchanged() else "NO."))
