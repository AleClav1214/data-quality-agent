"""Test the summary of repeated agent runs, without API calls."""

import json
import sys
from pathlib import Path

from dq_agent.baseline import run_baseline
from dq_agent.report import save_outputs
from dq_agent.tools import load_csv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import repeat_runs  # noqa: E402


def test_summary_counts_every_run_and_shows_what_varied(tmp_path):
    state = run_baseline(load_csv(ROOT / "data/mpg_messy.csv"))
    state.usage, state.model = {"api_calls": 4}, "m-test"
    good = json.loads((save_outputs(state, tmp_path, "mpg_messy", "agent") / "run.json").read_text(encoding="utf-8"))
    bad = {**good, "issues": good["issues"][1:], "tool_log": good["tool_log"][:-1]}

    text = repeat_runs.summarize("mpg", [good, bad])
    assert "| 1 | 66 / 72 | 0 | 0 | 4.5% |" in text
    assert "| 2 | " in text  # the worse run is reported too
    assert "Checks made in only some runs (1):" in text and "1 of 2: " in text
    assert "2 times in 2 runs" in text and "1 times in 2 runs" in text
