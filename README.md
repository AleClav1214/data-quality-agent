# Data Quality Agent

An AI agent that audits a dataset for quality problems such as missing values, duplicates, impossible numbers, bad dates, and misspelled categories. A person reviews every finding, says which rows are actually fine, approves the fixes, and downloads a cleaned copy.

Instead of running a fixed list of checks, the agent **decides which checks fit each column, runs them through real Python code, investigates anything suspicious, and judges which findings are actual problems**. A rule-based script runs on the same data for comparison, and both are graded against planted errors with known answers.

**Status:** the checks, the script, the review app, and the evaluation are built and tested. The agent has been tested with a fake AI client only. Its real results are still to come, and they are marked as pending everywhere below.

<img src="docs/app_2_review_issue.png" width="680" alt="One issue in the review app: five cars with impossible fuel efficiency, such as 288 mpg, and a ticked box to approve removing them">

*The review app showing one issue: five cars with impossible fuel efficiency, such as 288 mpg. It says exactly what approving the fix will do, and a person decides.*

## Try it

You need Python 3.12 or newer. No API key is needed for the demo data or the rule-based script.

```bash
git clone https://github.com/AleClav1214/data-quality-agent.git
cd data-quality-agent
pip install -r requirements.txt
python start_app.py
```

The app opens in your browser. Pick a demo dataset and click **Run audit**.

## Does cleaning change the answer?

![Raw vs. cleaned regression on Auto MPG](docs/regression_comparison_baseline.png)

*Car weight vs. fuel efficiency, with typos planted in the data. On the raw data the slope is 93% off from the truth. The script brings the error down to 4.5%, and the same script given realistic ranges brings it to 2.5%. The agent's panel appears after a real run.*

## Why an agent?

| Approach | How it works | Weakness |
| --- | --- | --- |
| Script | Runs every rule on every column | Can't tell *unusual* from *wrong*, so it raises false alarms and misses errors, unless a person gives it the right rules |
| Chatbot | Reads pasted data and guesses | Can't calculate reliably and may invent numbers |
| **Agent** | Chooses checks, calls code to run them, reasons about the results | Costs API calls and needs guardrails, both handled below |

**Core design rule: the code does the counting, and the AI does the reasoning.** Every number in the report comes from a Python function. The model never computes a count itself, so it cannot make one up.

## How it works

```
          goal + dataset description
                     │
                     ▼
   ┌──────────────── Claude (agent) ◄──────────────┐
   │  plans which check to run next                │
   │                                               │
   ▼                                               │
 tool call  ──►  Python check (pandas, read-only) ──► result: counts + examples + finding ID
                                                   │
   log_issue(finding_id, severity, why, fix)  ◄────┘   (rows are attached by code, not the model)
                     │
                     ▼
        finish(summary)  ──►  report.md · issues.csv · flagged_rows.csv · run.json
                     │
                     ▼
   person reviews and approves in the app  ──►  apply_fixes()  ──►  cleaned copy for analysis
```

### Agent concepts this project uses

1. **Tools (function calling).** `dq_agent/registry.py` describes 12 tools to the model as JSON schemas. The model requests a tool by name, the code runs it in `dq_agent/tools.py`, and the result goes back to the model. One of them, `check_cross_field`, checks business rules that link two columns ("IF status is Shipped THEN ship_date is required"). The model chooses the rule, and code counts the rows that break it. A rule that holds on every row is evidence too. For example, it can show that every blank pickup date belongs to a package that hasn't been picked up.
2. **The agent loop.** `dq_agent/agent.py` repeats plan → call tool → read result until the model calls `finish`.
3. **State and memory.** Within a run, `AuditState` stores every finding, logged issue, and tool call. Findings get IDs like `F003`, so the model can refer to rows without restating them. Between runs, `dq_agent/memory.py` keeps the reviewer's feedback and passes the reasons to the agent as context.
4. **Context management.** Tool results show counts and at most 5 examples, never the whole table. Cost therefore barely depends on dataset size.
5. **Error recovery.** If the model asks for a column that doesn't exist, the error goes back to it as data so it can correct itself instead of crashing.
6. **Guardrails.**
   - **Read-only:** no tool can change the data. The table is fingerprinted with SHA-256 before and after each run to prove nothing changed.
   - **Human in the loop:** the agent only *recommends* fixes. A person approves each fix in the review app, can mark single rows as fine, and the approved fixes are always applied to a copy.
   - **Step limit:** the loop stops after 30 steps to cap cost.
   - **No invented numbers:** `log_issue` takes a finding ID, and the rows are attached by code.
7. **Evaluation.** Errors with an answer key are planted in clean data. Every run is scored on precision and recall, plus how close the cleaned data's regression slope comes to the true slope.

## Test data

### 1. Auto MPG (real data)

The classic [Auto MPG dataset](https://archive.ics.uci.edu/dataset/9/auto+mpg) (UCI, CC BY 4.0) has 392 cars after removing 6 with unknown horsepower. Heavier cars get fewer miles per gallon (r = −0.83, slope −7.65 mpg per 1,000 lbs). The published data serves as ground truth, and `dq_agent/mpg_data.py` plants realistic data-entry mistakes:

| Mistake | Example | Planted |
| --- | --- | ---: |
| Weight typed with an extra zero | 3,504 → 35,040 lbs | 6 |
| Weight entered in kilograms | 3,504 lbs → 1,589 | 6 |
| MPG decimal slip | 24.5 → 245 | 5 |
| Blank / `N/A` / `?` values | mpg, weight, horsepower | 16 |
| Numbers typed with units | `3,504` or `3504 lbs` | 8 |
| Inconsistent labels | `USA`, `U.S.A.`, `japan ` | 15 |
| Car entered twice | exact copy | 16 rows |

The kilogram entries are the hard case. They land between 828 and 1,794 here, low but not far enough from real cars for a statistical outlier rule to notice. Only a business rule ("a car weighs at least 1,500 lbs") catches most of them.

### 2. Mailroom package log (synthetic)

`dq_agent/dataset.py` generates 3,035 fake packages with 240 planted errors of 9 types: bad date formats, future dates, packages picked up before arrival, reused IDs, and more. It also includes **decoys that look wrong but aren't**. Packages still waiting have no pickup date, and a few heavy packages are statistical outliers but realistic. A good auditor should leave these alone.

## Results

| Dataset | Auditor | Caught | Recall | False alarms | Precision | Regression slope error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Auto MPG | No cleaning | — | — | — | — | 93.1% |
| Auto MPG | Script | 66 / 72 | 92% | 0 | 100% | 4.5% |
| Auto MPG | Script + ranges | 70 / 72 | 97% | 0 | 100% | 2.5% |
| Auto MPG | AI agent | *pending* | | | | |
| Package log | Script | 227 / 240 | 95% | 197 | 54% | — |
| Package log | Script + ranges | 240 / 240 | 100% | 192 | 56% | — |
| Package log | AI agent | *pending* | | | | |

![Script, script with ranges, and AI agent: recall, precision, and false alarms](docs/cleaning_comparison_baseline.png)

*Recall and precision are percentages and false alarms is a count, so each has its own axis. `run_all.py` redraws this chart with the agent's bars after a real run.*

**The two scripts.** "Script" knows nothing about the data, so it uses a statistical rule to guess which numbers are wrong. "Script + ranges" is the same script given the realistic ranges stated in each dataset's description, such as 0.1 to 150 lbs for a package. The review app does this too.

What the ranges fix:
- **Auto MPG:** the plain script misses all 6 weights entered in kilograms. A range of 1,500 to 6,000 lbs catches 4 of them. The other two (1,601 and 1,794) look like real light cars and slip past both.
- **Package log:** the plain script flags 5 normal heavy packages and misses 13 of 20 impossible weights. With the range, it catches all 20 and flags no normal ones.

What they don't fix: blank pickup dates. Both scripts flag all 199 of them, although every one belongs to a package that is still waiting or was returned. (192 count as false alarms. The other 7 rows also have a planted blank in another column, and scoring matches on row and error type.)

**What the agent has to prove.** A 2.5% slope error alone would not show that the agent is better, because the script gets there once someone hands it the ranges. The agent has to work out sensible rules from the description by itself and recognize that the blank pickup dates are normal. This is also a best case for "Script + ranges", because the descriptions and the planted errors were written together.

## Quick start

To use the AI agent, get an API key from [console.anthropic.com](https://console.anthropic.com), copy `.env.example` to `.env`, and put your key in it. Runs are billed to that key. Then start the app with `python start_app.py`, or use the command line:

```bash
# Everything in one command: baseline + agent on both datasets, scorecards,
# regression chart, and a summary table vs. the script and the reference points
python scripts/run_all.py --baseline-only   # no API key needed
python scripts/run_all.py                   # development run: claude-haiku-5-5 -> outputs/dev/
python scripts/run_all.py --final           # the run to report: default model -> outputs/final/
```

`run_all.py` stops with instructions if `ANTHROPIC_API_KEY` is missing, says how many API calls it may make and asks before making them (`--yes` skips the question), and never prints the key. The key can be an environment variable or a line in a git-ignored `.env` file (see `.env.example`). Each agent run records its model, API calls, and token counts in `run.json`. The summary recomputes every reference number (raw, script, projection, floor) from the data and warns if any no longer matches this README.

The individual steps, if you want to run them one at a time:

```bash
# 1. Make the test data and answer keys (Auto MPG + package log)
python scripts/make_dataset.py

# 2. Rule-based baseline (no API key needed)
python scripts/run_audit.py data/mpg_messy.csv --mode baseline

# 3. AI agent (needs an API key from console.anthropic.com; billed per run)
export ANTHROPIC_API_KEY=your-key-here
python scripts/run_audit.py data/mpg_messy.csv --mode agent
#    cheaper while experimenting:  export DQ_AGENT_MODEL=claude-haiku-5-5

# 4. Score both against the answer key
python scripts/evaluate.py outputs/mpg_baseline/run.json outputs/mpg_agent/run.json

# 5. Regression chart: raw vs. script-cleaned vs. agent-cleaned
python scripts/regression_demo.py        # -> outputs/regression_comparison.png

# 6. Cleaning chart: script vs. agent on recall, precision, false alarms
python scripts/cleaning_chart.py --runs-dir outputs/dev   # -> outputs/dev/cleaning_comparison.png

# Tests (no API key; the agent loop is tested with a fake client)
pytest
```

The same commands work for the package log (`data/package_log_messy.csv`). To audit your own CSV, describe what the data represents so the agent can use business sense:

```bash
python scripts/run_audit.py my_data.csv --mode agent \
  --description "Monthly sales by store. order_id must be unique. quantity is 1-500."
```

## Review app

1. **Choose the data:** a demo dataset or your own CSV. Describe what it represents, and check the realistic ranges the app read from your description.
2. **Run the audit** with the rule-based script or the AI agent.
3. **Review each issue:** see the affected rows, tick any that are fine, say why, and approve the fixes you accept.
4. **Download** the cleaned copy, a record of every decision, and a report that opens in any browser.

| Choose the data and check the ranges | Say which rows are fine, and why |
| --- | --- |
| <img src="docs/app_1_choose_data.png" width="420" alt="Choosing the car dataset, with realistic ranges filled in from its description"> | <img src="docs/app_3_feedback.png" width="420" alt="199 blank pickup dates marked as fine, with the reason saved for next time"> |

On the right, the script flagged 199 blank pickup dates. The reviewer marked them all as fine, because those packages are still waiting or were returned. No rows are removed, and the app remembers the reason for next time.

<img src="docs/app_4_download.png" width="680" alt="Download step: 5 of 8 fixes approved, 400 rows before and 377 after">

The same app has two versions:

| | On your own computer | Public demo |
| --- | --- | --- |
| Start it with | `python start_app.py` | `streamlit run app.py` (what a hosting service runs) |
| Who can open it | Only you | Anyone with the link |
| Rule-based script | Yes | Yes |
| AI agent | Yes, with your own API key | No, so visitors can't spend the owner's credit |
| Feedback | Remembered in a file on your computer | Kept for that visit only |
| Upload size | Up to 20 MB | Up to 5 MB, 10,000 rows, and 30 columns |

The public version is the default, so forgetting a setting can't expose the API key. Don't upload confidential data to a public copy: the file goes to the server running it.

**Design choices**

- **Realistic ranges come from the description.** "Packages weigh between 0.1 and 150 lbs" fills in a small table the person can correct. Without a range, the script falls back on a statistical guess, and the app says so.
- **Feedback is remembered.** Tick the rows that are fine and say why. The fix skips them, and the next file with the same columns starts with those rows ticked and the reason shown. The agent also receives the reasons as context. Nothing is hidden, and any feedback can be forgotten.
- **Remembering is not training.** The model doesn't change. Feedback sits in a git-ignored file on your computer, with rows stored as fingerprints rather than contents, so a row that changes gets reviewed again. `run_all.py` never uses it, because corrections from someone who has seen the errors would inflate the scores.
- **Nothing is approved in advance.** Each issue says what approving it will really do ("Remove 6 rows"), worked out by applying the fix to a copy.
- **The agent asks first.** Before a run, the app states the maximum number of API calls and that sample values, including a few whole rows, are sent to Anthropic. Don't send data you aren't allowed to share.
- **Dates are never guessed.** `05-03-2026` is converted only when other dates in the column show whether the day or the month comes first. Otherwise the row is left out.

**Host a public demo for free.** Fork this repo, sign in to [Streamlit Community Cloud](https://share.streamlit.io) with GitHub, and create an app from your fork with branch `main` and main file `app.py`. Don't add an API key there; the public version doesn't use one.

## Project layout

```
app.py          the review app
start_app.py    starts it on your own computer, with the AI agent
dq_agent/
  tools.py      read-only check functions + AuditState (the agent's memory)
  registry.py   tool schemas for the model + dispatcher
  agent.py      the agent loop and system prompt
  baseline.py   rule-based script for comparison
  fixes.py      apply approved fixes to a copy of the data
  report.py     report.md, issues.csv, flagged_rows.csv, run.json
  mpg_data.py   Auto MPG with planted errors (real data)
  dataset.py    synthetic package log with planted errors
  evaluate.py   precision / recall scoring
  regression.py slope fit and slope error, shared by the chart and the summary
  review.py     upload reading and plain-language fix descriptions for the app
  memory.py     reviewer feedback remembered between audits
  config.py     API key, model and privacy settings, shared by the app and run_all
  compare.py    agent vs. script vs. reference points, computed fresh each run
scripts/        run_all · make_dataset · run_audit · evaluate · regression_demo · cleaning_chart
tests/          96 tests, including an end-to-end loop test with a fake API client
data/source/    original Auto MPG file
```

## Talking points

- **What it is:** "An agent that audits datasets. It picks the right checks, runs them as Python functions, digs deeper when something looks off, and writes a prioritized report with suggested fixes."
- **Why data quality matters:** "On Auto MPG, a few typos turned a strong relationship (R² 0.69) into almost nothing (R² 0.01). The fitted slope was 93% wrong. After cleaning, it was within a few percent."
- **Why not a script:** "I tested that. A script with no knowledge of the data missed weights entered in kilograms. Once I gave it realistic ranges, it caught almost everything, so ranges alone don't justify an agent. What the script still can't do is tell that 199 blank pickup dates are normal. Whether the agent can, and whether it finds the ranges by itself, is what my evaluation measures."
- **How I prevented hallucination:** "The model never calculates anything. Every count comes from code, and issues reference finding IDs whose rows the code attaches."
- **Safety:** "The audit is read-only, verified with a fingerprint. A person approves every fix before it's applied to a copy. The public demo can't use my API key, and a step limit caps cost."
- **How it uses feedback:** "Reviewers mark rows as fine and say why. The app remembers that and gives the reasons to the agent as context. The model itself isn't retrained, and my evaluation never uses the feedback, because that would inflate the scores."
- **How I know it works:** "I planted errors with an answer key, measured precision and recall, and checked how close each cleaned dataset's regression came to the true slope."
- **Where a client would use it:** Before a system migration, before building a dashboard, or as a recurring data-quality monitor.

## Ideas to extend it

- Run the agent several times and report how consistent its choices are
