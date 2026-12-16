"""Reviewer feedback that is remembered between audits.

A person can mark flagged rows as fine and say why. That is saved in a small
file on this computer (git-ignored) and used the next time a file with the
same columns is audited:
  - code matches the exact rows marked fine, so they start out protected
  - the AI agent gets the written reasons as extra context

This is not model training: the model itself never changes. A row is stored
as a fingerprint, not as its contents, so if any value in it changes it no
longer matches and gets reviewed again. The accuracy evaluation
(scripts/run_all.py) never reads this file, because feedback from a person
who has seen the errors would inflate the scores.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import date
from pathlib import Path

import pandas as pd


def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value).encode("utf-8")).hexdigest()[:20]


def file_kind(df: pd.DataFrame) -> str:
    """Files with the same column names count as the same kind of file."""
    return _hash(sorted(map(str, df.columns)))


def row_keys(df: pd.DataFrame, rows: list[int]) -> list[str]:
    cols = sorted(df.columns, key=str)
    return [_hash([str(v) for v in values]) for values in df.loc[rows, cols].itertuples(index=False, name=None)]


def load(path: Path | list) -> list[dict]:
    """All saved feedback. Raises ValueError if the file is damaged, so that a
    later save can't overwrite feedback that might still be recoverable.

    `path` can also be a list, which keeps the feedback in memory only. The
    public app uses that, so nothing a visitor writes is stored or shared."""
    if isinstance(path, list):
        return copy.deepcopy(path)
    if not path.exists():
        return []
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        if all({"kind", "category", "column", "fine_rows", "notes"} <= set(e) for e in entries):
            return entries
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        pass
    raise ValueError(f"The feedback file ({path}) is damaged. Fix it, or delete it to start again.")


def _write(path: Path | list, entries: list[dict]) -> None:
    if isinstance(path, list):
        path[:] = entries
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")  # write fully, then swap in, so a crash can't leave half a file
    tmp.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def for_file(entries: list[dict], df: pd.DataFrame) -> list[dict]:
    kind = file_kind(df)
    return [e for e in entries if e["kind"] == kind]


def find(entries: list[dict], issue: dict) -> dict | None:
    """Earlier feedback on the same check of the same column. Being fine for
    one check says nothing about another: a normal weight can have a bad date."""
    return next((e for e in entries if (e["category"], e["column"]) == (issue["category"], issue["column"])), None)


def save(path: Path | list, df: pd.DataFrame, issue: dict, fine: list[int], note: str) -> None:
    """Remember which of this issue's rows are fine, and why. Rows from this
    issue that are no longer marked are forgotten; rows from other files stay."""
    entries = load(path)
    entry = find(for_file(entries, df), issue)
    if entry is None:
        entry = {"kind": file_kind(df), "category": issue["category"], "column": issue["column"],
                 "fine_rows": [], "notes": []}
        entries.append(entry)
    here = set(row_keys(df, issue["rows"]))
    entry["fine_rows"] = sorted((set(entry["fine_rows"]) - here) | set(row_keys(df, fine)))
    entry["notes"].append({"date": date.today().isoformat(), "text": note.strip()})
    _write(path, entries)


def forget(path: Path | list, entry: dict) -> None:
    same = ("kind", "category", "column")
    _write(path, [e for e in load(path) if any(e[k] != entry[k] for k in same)])


def remembered_rows(df: pd.DataFrame, issue: dict, entry: dict | None) -> list[int]:
    """The rows in this issue that were marked fine before."""
    if entry is None:
        return []
    known = set(entry["fine_rows"])
    return [r for r, k in zip(issue["rows"], row_keys(df, issue["rows"])) if k in known]


def notes_text(entry: dict | None) -> str:
    return " / ".join(n["text"] for n in entry["notes"]) if entry else ""


def notes_for_agent(entries: list[dict]) -> str:
    """The written feedback, as context for the agent."""
    return "\n".join(f"- {e['category']} in {e['column'] or 'whole rows'} "
                     f"({len(e['fine_rows'])} rows marked fine): {notes_text(e)}" for e in entries)
