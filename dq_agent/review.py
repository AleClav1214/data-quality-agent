"""Helpers for the review app (app.py): read an uploaded file, and say in
plain words what approving a fix will do. Kept apart from the page so they
can be tested without a browser.
"""

from __future__ import annotations

import io

import pandas as pd

from .fixes import apply_fixes
from .report import excel_row

MAX_PREVIEW_ROWS = 200

# What each entry in apply_fixes' log means to the person approving it.
EFFECTS = {
    "rows excluded": "remove {n} (the right value isn't known)",
    "duplicate copies removed": "remove {n} that are extra copies, keeping the first of each",
    "labels standardized": "correct the spelling in {n}",
    "dates reformatted": "rewrite the date as YYYY-MM-DD in {n}",
    "numbers recovered from text": "turn the text into a plain number in {n}",
}


def read_upload(data: bytes) -> pd.DataFrame:
    """Read an uploaded CSV as raw text, like tools.load_csv. Raises ValueError
    with a message a non-technical person can act on."""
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


def affected_rows(df: pd.DataFrame, issue: dict) -> pd.DataFrame:
    """The flagged rows, labelled with the row number the person sees in Excel.
    The number is the index, not a column, so it can't clash with the file's own."""
    rows = issue["rows"][:MAX_PREVIEW_ROWS]
    return df.loc[rows].set_axis(pd.Index([excel_row(r) for r in rows], name="Row in file"))
