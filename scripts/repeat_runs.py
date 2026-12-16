"""Run the agent several times on the same data and report how much its
choices and scores vary. The model isn't deterministic, so one run alone
doesn't show how reliable it is.

    python scripts/repeat_runs.py                 # 5 runs on the car data, cheap model
    python scripts/repeat_runs.py --runs 3 --dataset package_log

Needs ANTHROPIC_API_KEY (see run_all.py) and asks before making API calls.
Every run is kept and counted, including bad ones.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dq_agent.agent import run_agent  # noqa: E402
from dq_agent.compare import (DATASETS, DESCRIPTIONS, estimated_cost, kg_caught, kg_weight_rows,  # noqa: E402
                              totals)
from dq_agent.config import DEV_MODEL, api_key_problem, load_dotenv  # noqa: E402
from dq_agent.fixes import numeric_pairs  # noqa: E402
from dq_agent.regression import X, Y, cleaned_fit, fit  # noqa: E402
from dq_agent.report import save_outputs  # noqa: E402
from dq_agent.tools import load_csv  # noqa: E402

MAX_STEPS = 30
NOT_CHECKS = ("log_issue", "finish", "profile_dataset")


def checks_made(run: dict) -> set[str]:
    """Which checks the agent chose, with its settings, e.g. check_numeric_range(column=mpg, max_value=60)."""
    return {f"{t['tool']}({', '.join(f'{k}={v}' for k, v in sorted((t['args'] or {}).items()))})"
            for t in run["tool_log"] if t["tool"] not in NOT_CHECKS and not t.get("error")}


def score_run(dataset: str, run: dict) -> dict:
    data = ROOT / "data"
    truth = pd.read_csv(data / f"{dataset}_ground_truth.csv")
    row = {**totals(run["issues"], truth), "issues": len(run["issues"]), "checks": len(checks_made(run)),
           "api_calls": run["usage"].get("api_calls", 0), "stop": run["stop_reason"],
           "cost": estimated_cost(run["model"], run["usage"]) or 0.0}
    if dataset == "mpg":
        messy = load_csv(data / "mpg_messy.csv")
        true_slope = fit(numeric_pairs(load_csv(data / "mpg_clean.csv"), X, Y))["slope"]
        row["kg_caught"] = kg_caught(run["issues"], kg_weight_rows(messy, truth))
        row["slope_error_pct"] = cleaned_fit(messy, run["issues"], true_slope)["slope_error_pct"]
    return row


def summarize(dataset: str, runs: list[dict]) -> str:
    rows = [score_run(dataset, r) for r in runs]
    n = len(runs)
    out = [f"# {n} agent runs on {dataset} with {runs[0]['model']}", "",
           "| Run | Caught | False alarms | Kg weights | Slope error | Issues | Checks | API calls | Cost | Ended |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for i, r in enumerate(rows, 1):
        slope = f"{r['slope_error_pct']:.1f}%" if "slope_error_pct" in r else "—"
        out.append(f"| {i} | {r['caught']} / {r['planted']} | {r['false_alarms']} | {r.get('kg_caught', '—')} | {slope} | "
                   f"{r['issues']} | {r['checks']} | {r['api_calls']} | ${r['cost']:.4f} | {r['stop']} |")
    out += ["", f"Total cost: about ${sum(r['cost'] for r in rows):.3f}", ""]

    checks = Counter(c for r in runs for c in checks_made(r))
    same = sorted(c for c, k in checks.items() if k == n)
    out += [f"Checks made in every run ({len(same)}):"] + [f"  - {c}" for c in same]
    out += [f"Checks made in only some runs ({len(checks) - len(same)}):"]
    out += [f"  - {k} of {n}: {c}" for c, k in checks.most_common() if k < n]

    logged: dict[tuple, list] = {}
    for r in runs:
        for i in r["issues"]:
            logged.setdefault((i["category"], i["column"]), []).append((i["severity"], len(i["rows"])))
    out += ["", "Issues logged (times logged, severities given, rows):"]
    for (category, column), seen in sorted(logged.items(), key=lambda kv: (-len(kv[1]), str(kv[0]))):
        severity = ", ".join(f"{s} x{k}" for s, k in Counter(s for s, _ in seen).most_common())
        out.append(f"  - {category} in {column}: {len(seen)} times in {n} runs; {severity}; "
                   f"rows {sorted({k for _, k in seen})}")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--dataset", choices=DATASETS, default="mpg")
    ap.add_argument("--yes", action="store_true", help="Don't ask before making API calls.")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    load_dotenv(ROOT / ".env")
    problem = api_key_problem(os.environ)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    model = os.environ.get("DQ_AGENT_MODEL") or DEV_MODEL
    print(f"About to run the agent {args.runs} times on {args.dataset} with {model}: "
          f"up to {args.runs * MAX_STEPS} API calls, billed to your key.")
    if not args.yes and input("Continue? [y/N] ").strip().lower() not in {"y", "yes"}:
        return 3

    out = ROOT / "outputs" / "repeats"
    description, reference_date = DESCRIPTIONS[args.dataset]
    runs = []
    for i in range(1, args.runs + 1):
        state = run_agent(load_csv(ROOT / "data" / f"{args.dataset}_messy.csv"), dataset_description=description,
                          model=model, max_steps=MAX_STEPS, reference_date=reference_date, verbose=False)
        folder = save_outputs(state, out / f"{args.dataset}_{i}", f"{args.dataset}_messy", "agent")
        runs.append(json.loads((folder / "run.json").read_text(encoding="utf-8")))
        print(f"run {i}: {len(state.issues)} issues, {state.stop_reason}", flush=True)
    text = summarize(args.dataset, runs)
    (out / f"{args.dataset}_summary.md").write_text(text, encoding="utf-8")
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
