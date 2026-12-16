"""Helpers for the review app (app.py): read an uploaded file, and say in
plain words what approving a fix will do. Kept apart from the page so they
can be tested without a browser.
"""

from __future__ import annotations

import io
import re

import pandas as pd

from .fixes import apply_fixes
from .report import excel_row
from .tools import AuditState, profile_dataset

MAX_PREVIEW_ROWS = 1000

# Limits for the public version, so one visitor's huge file can't slow the
# app down for everyone. There are none on your own computer.
PUBLIC_MAX_BYTES, PUBLIC_MAX_ROWS, PUBLIC_MAX_COLUMNS, PUBLIC_MAX_CELL = 5_000_000, 10_000, 30, 2_000

# What each entry in apply_fixes' log means to the person approving it.
EFFECTS = {
    "rows excluded": "remove {n} (the right value isn't known)",
    "duplicate copies removed": "remove {n} that are extra copies, keeping the first of each",
    "labels standardized": "correct the spelling in {n}",
    "dates reformatted": "rewrite the date as YYYY-MM-DD in {n}, keeping any time",
    "numbers recovered from text": "turn the text into a plain number in {n}",
}


def read_upload(data: bytes, public: bool = False) -> pd.DataFrame:
    """Read an uploaded CSV as raw text, like tools.load_csv. Raises ValueError
    with a message a non-technical person can act on."""
    if public and len(data) > PUBLIC_MAX_BYTES:
        raise ValueError(f"The public demo takes files up to {PUBLIC_MAX_BYTES / 1e6:.0f} MB.")
    for encoding in ("utf-8-sig", "cp1252"):  # cp1252: CSVs saved by older Excel
        try:
            df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
        except pd.errors.EmptyDataError:
            raise ValueError("The file is empty.") from None
        except pd.errors.ParserError as exc:
            raise ValueError(f"This doesn't look like a valid CSV file ({exc}).") from None
    else:
        raise ValueError("Couldn't read the text in this file. Save it as 'CSV UTF-8' and try again.")
    if not isinstance(df.index, pd.RangeIndex):
        raise ValueError("Some rows have more values than there are column names. Check the header row.")
    if df.empty:
        raise ValueError("The file has column names but no rows.")
    if public:
        if len(df) > PUBLIC_MAX_ROWS or len(df.columns) > PUBLIC_MAX_COLUMNS:
            raise ValueError(f"The public demo takes files up to {PUBLIC_MAX_ROWS:,} rows and "
                             f"{PUBLIC_MAX_COLUMNS} columns. This one has {len(df):,} rows and "
                             f"{len(df.columns):,} columns.")
        longest = max([len(str(c)) for c in df.columns] + [int(df[c].str.len().max()) for c in df.columns])
        if longest > PUBLIC_MAX_CELL:
            raise ValueError(f"The public demo takes values up to {PUBLIC_MAX_CELL:,} characters long.")
    return df


def _rows(n: int) -> str:
    return "1 row" if n == 1 else f"{n:,} rows"


def fix_effect(df: pd.DataFrame, issue: dict) -> str:
    """What approving this issue does. Found by applying the fix to a copy,
    so the description can't disagree with what really happens."""
    _, log = apply_fixes(df, [issue])
    parts = [EFFECTS[k].format(n=_rows(n)) for k, n in log.items() if n]
    if not parts:
        return "Change nothing: there is no automatic fix for this."
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


def without_rows(issue: dict, fine: list[int]) -> dict:
    """The issue minus the rows a person marked fine, so its fix skips them."""
    return {**issue, "rows": [r for r in issue["rows"] if r not in set(fine)]}


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c["column"] for c in profile_dataset(AuditState(df=df))["columns"] if c["inferred_type"] == "numeric"]


_NUM = r"(-?\d[\d,]*(?:\.\d+)?)"
_RANGE = re.compile(rf"between {_NUM} and {_NUM}|(?<![\d.,-]){_NUM}\s*(?:-|\u2013|to)\s*{_NUM}(?![\d-])")


def suggest_limits(description: str, columns: list[str]) -> dict[str, tuple[float, float]]:
    """Ranges the description states for a column, such as "weight_lbs ...
    between 0.1 and 150". Simple text matching, so the app shows the result
    for the person to confirm or correct before it is used."""
    if not columns:
        return {}
    names = "|".join(re.escape(c) for c in sorted(columns, key=len, reverse=True))
    out: dict[str, tuple[float, float]] = {}
    for sentence in re.split(r"\.\s|[;\n]", description):
        parts = re.split(rf"(?<!\w)({names})(?!\w)", sentence)
        for column, text in zip(parts[1::2], parts[2::2]):
            m = _RANGE.search(text)
            if m and column not in out:
                lo, hi = (float(g.replace(",", "")) for g in m.groups() if g is not None)
                if lo < hi:
                    out[column] = (lo, hi)
    return out


def affected_rows(df: pd.DataFrame, issue: dict) -> pd.DataFrame:
    """The flagged rows, labelled with the row number the person sees in Excel.
    The number is the index, not a column, so it can't clash with the file's own.
    The flagged column comes first, so the reviewer doesn't have to scroll to it."""
    rows = issue["rows"][:MAX_PREVIEW_ROWS]
    flagged = [c for c in (issue["column"] or "").split(" -> ") if c in df.columns]  # date_order names two
    order = flagged + [c for c in df.columns if c not in flagged]
    return df.loc[rows, order].set_axis(pd.Index([excel_row(r) for r in rows], name="Row in file"))
