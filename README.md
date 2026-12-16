# Data Quality Agent

An AI agent that audits a dataset for quality problems such as missing values, duplicates, impossible numbers, bad dates, and misspelled categories. It writes a report a business user can act on.

Instead of running a fixed list of checks, the agent **decides which checks fit each column, runs them through real Python code, investigates anything suspicious, and judges which findings are actual problems**. A rule-based baseline script runs on the same data so the two can be compared. Both are graded against planted errors with known answers. A regression demo then shows how much each cleaning approach changes a real analysis.

![Raw vs. cleaned regression on Auto MPG](docs/regression_comparison_baseline.png)

*Car weight vs. fuel efficiency on the Auto MPG dataset with planted typos. Raw data gives a slope 93% off from the truth. After cleaning with the rule-based script, it is 4.5% off. The agent's panel appears once you run the agent (see Quick start).*

## Why an agent?

| Approach | How it works | Weakness |
| --- | --- | --- |
| Script | Runs every rule on every column | Can't tell *unusual* from *wrong*, so it raises false alarms and misses errors a business rule would catch |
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
   person approves fixes in issues.csv  ──►  apply_fixes()  ──►  cleaned copy for analysis
```

### Agent concepts this project uses

1. **Tools (function calling).** `dq_agent/registry.py` describes 12 tools to the model as JSON schemas. The model requests a tool by name, the code runs it in `dq_agent/tools.py`, and the result goes back to the model. One of them, `check_cross_field`, checks business rules that link two columns ("IF status is Shipped THEN ship_date is required"). The model chooses the rule, and code counts the rows that break it. A rule that holds on every row is evidence too. For example, it can show that every blank pickup date belongs to a package that hasn't been picked up.
2. **The agent loop.** `dq_agent/agent.py` repeats plan → call tool → read result until the model calls `finish`.
3. **State and memory.** `AuditState` stores every finding, logged issue, and tool call. Findings get IDs like `F003`, so the model can refer to rows without restating them.
4. **Context management.** Tool results show counts and at most 5 examples, never the whole table. Cost therefore barely depends on dataset size.
5. **Error recovery.** If the model asks for a column that doesn't exist, the error goes back to it as data so it can correct itself instead of crashing.
6. **Guardrails.**
   - **Read-only:** no tool can change the data. The table is fingerprinted with SHA-256 before and after each run to prove nothing changed.
   - **Human in the loop:** the agent only *recommends* fixes. `issues.csv` has an `approved` column, and `apply_fixes(..., approved={...})` applies only the fixes a person approved, always to a copy.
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
| Auto MPG | Baseline script | 66 / 72 | 92% | 0 | 100% | 4.5% |
| Auto MPG | AI agent | *run it* | | | | |
| Package log | Baseline script | 227 / 240 | 95% | 197 | 54% | — |
| Package log | AI agent | *run it* | | | | |

![Script vs. AI agent: recall, precision, and false alarms](docs/cleaning_comparison_baseline.png)

*Does the agent clean smarter? Recall and precision are percentages and false alarms is a count, so each has its own axis. The agent rows stay "pending" until a real run fills them in. `run_all.py` redraws this chart with the agent's bars.*

Where the script falls short:
- **Auto MPG:** it misses all 6 kilogram weights, because its outlier rule only flags values far from the rest. Adding a weight rule of 1,500–6,000 lbs, which is the kind of domain knowledge the agent is told to use, catches 4 of them and cuts the slope error from 4.5% to 2.5%. Two kilogram entries (1,601 and 1,794) look like real light cars and slip past both.
- **Package log:** it flags 192 blank pickup dates that are expected, and its outlier rule misses 13 of 20 impossible weights.

**What if a person gives the script the same ranges?** The script above gets no domain knowledge. The review app can give it the ranges stated in each dataset's description (for example, 0.1 to 150 lbs):

| Dataset | Script with ranges: caught | False alarms | Regression slope error |
| --- | ---: | ---: | ---: |
| Auto MPG | 70 / 72 | 0 | 2.5% |
| Package log | 240 / 240 | 192 | — |

So sensible ranges alone explain the step from 4.5% to 2.5%, and the agent should not get credit for that by itself. What is left for the agent to prove is that it works out the rules without being handed them, and that it recognizes the 192 blank pickup dates as normal. This is also a best case for the script, because the same people wrote the descriptions and planted the errors.

Fill in the agent rows with your own run, and only report numbers you actually got.

## Quick start

```bash
pip install -r requirements.txt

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

```bash
streamlit run app.py
```

![Reviewing one issue in the app](docs/app_review.jpg)

Upload a CSV or pick a demo dataset, run the script or the agent, look at the affected rows, tick the fixes you accept, and download the cleaned copy, a record of every decision, and a report that opens in any browser. The demo data and the script work without an API key.

- **Realistic ranges come from the description.** "Packages weigh between 0.1 and 150 lbs" fills in a small table the person can correct. Without a range, the script falls back on a statistical guess, and the app says so.
- **Feedback is remembered.** Tick the rows that are fine and say why. The fix skips them, and the next file with the same columns starts with those rows ticked and the reason shown. The agent also receives the reasons as context. Nothing is hidden, and any feedback can be forgotten.
- **Remembering is not training.** The model doesn't change. Feedback sits in a git-ignored file on this computer, with rows stored as fingerprints rather than contents, so a row that changes gets reviewed again. `run_all.py` never uses it, because corrections from someone who has seen the errors would inflate the scores.
- **Nothing is approved in advance.** Each issue says what approving it will really do ("Remove 6 rows"), worked out by applying the fix to a copy.
- **The agent asks first.** Before a run, the app states the maximum number of API calls and that sample values, including a few whole rows, are sent to Anthropic. Don't send data you aren't allowed to share.
- **The app opens only on your own computer** (`.streamlit/config.toml`), so nobody else on the network can spend your API credit.
- **Dates are never guessed.** `05-03-2026` is converted only when other dates in the column show whether the day or the month comes first. Otherwise the row is left out.

## Project layout

```
app.py          Streamlit review app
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
  config.py     API key check and model setting, shared by the app and run_all
  compare.py    agent vs. script vs. reference points, computed fresh each run
scripts/        run_all · make_dataset · run_audit · evaluate · regression_demo · cleaning_chart
tests/          87 tests, including an end-to-end loop test with a fake API client
data/source/    original Auto MPG file
```

## Talking points

- **What it is:** "An agent that audits datasets. It picks the right checks, runs them as Python functions, digs deeper when something looks off, and writes a prioritized report with suggested fixes."
- **Why data quality matters:** "On Auto MPG, a few typos turned a strong relationship (R² 0.69) into almost nothing (R² 0.01). The fitted slope was 93% wrong. After cleaning, it was within a few percent."
- **Why not a script:** "A script can't tell unusual from wrong. It missed weights entered in kilograms because they look like small cars, and on the package log it raised 192 false alarms. The agent can apply business rules and reason about what the data means."
- **How I prevented hallucination:** "The model never calculates anything. Every count comes from code, and issues reference finding IDs whose rows the code attaches."
- **Safety:** "It's read-only, verified with a fingerprint. A person approves every fix before it's applied to a copy, and a step limit caps cost."
- **How I know it works:** "I planted errors with an answer key, measured precision and recall, and checked how close each cleaned dataset's regression came to the true slope."
- **Where a client would use it:** Before a system migration, before building a dashboard, or as a recurring data-quality monitor.

## Ideas to extend it

- Run the agent several times and report how consistent its choices are
