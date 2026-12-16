from pathlib import Path

import pandas as pd
import pytest

from dq_agent import dataset, mpg_data
from dq_agent.baseline import run_baseline
from dq_agent.dataset import INJECTIONS, REFERENCE_DATE, generate
from dq_agent.evaluate import score
from dq_agent.fixes import numeric_pairs
from dq_agent.regression import cleaned_fit, fit
from dq_agent.review import numeric_columns, suggest_limits
from dq_agent.tools import load_csv

ROOT = Path(__file__).resolve().parents[1]


def test_generation_is_reproducible():
    a, ta, _ = generate(1000, seed=5)
    b, tb, _ = generate(1000, seed=5)
    pd.testing.assert_frame_equal(a, b)
    pd.testing.assert_frame_equal(ta, tb)


def test_answer_key_matches_injections():
    messy, truth, clean = generate(2000, seed=3)
    counts = truth["category"].value_counts()
    assert counts["duplicate_row"] == 2 * INJECTIONS["duplicate_row"]
    assert counts["duplicate_key"] == 2 * INJECTIONS["duplicate_key"]
    assert counts["missing"] == INJECTIONS["missing"]
    assert len(messy) == len(clean) + INJECTIONS["duplicate_row"] + INJECTIONS["duplicate_key"]
    assert truth["row_index"].max() < len(messy)


def test_baseline_has_high_recall_but_false_alarms():
    messy, truth, _ = generate(3000, seed=4)
    state = run_baseline(messy, reference_date=REFERENCE_DATE)
    card = score(state.issues, truth).set_index("category")
    assert card.loc["ALL", "recall"] > 0.85
    assert card.loc["missing", "false_alarms"] > 50   # flags expected blank pickup dates
    assert card.loc["out_of_range", "recall"] < 1.0   # IQR rule misses negative weights
    assert state.data_unchanged()


@pytest.mark.parametrize("name, module, reference_date, caught, false_alarms", [
    ("mpg", mpg_data, None, 70, 0), ("package_log", dataset, REFERENCE_DATE, 240, 192)])
def test_script_with_ranges_from_the_description_matches_readme(name, module, reference_date, caught, false_alarms):
    df = load_csv(ROOT / f"data/{name}_messy.csv")
    truth = pd.read_csv(ROOT / f"data/{name}_ground_truth.csv")
    limits = suggest_limits(module.DESCRIPTION, numeric_columns(df))
    issues = run_baseline(df, reference_date, limits).issues
    found = {(r, i["category"]) for i in issues for r in i["rows"]}
    real = set(zip(truth["row_index"], truth["category"]))
    assert (len(found & real), len(found - real)) == (caught, false_alarms)
    if name == "mpg":
        true_slope = fit(numeric_pairs(load_csv(ROOT / "data/mpg_clean.csv"), "weight", "mpg"))["slope"]
        assert round(cleaned_fit(df, issues, true_slope)["slope_error_pct"], 1) == 2.5
