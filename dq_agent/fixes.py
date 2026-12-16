"""Apply the fixes for logged issues to produce a cleaned copy of the data.

Human-in-the-loop: pass `approved` (a set of issue IDs) to apply only the
fixes a person signed off on in issues.csv. The original DataFrame is
never modified; a new one is returned.

Fix policy by issue category:
  duplicate_row     keep the first copy, drop the rest
  category_variant  rename to the standard label
  date_format       convert to YYYY-MM-DD, keeping any time (drop the row if it can't be read, or if
                    day and month could be swapped and nothing in the column says which)
  invalid_format    numbers typed with units/commas ('3,504 lbs') -> 3504;
                    anything else is dropped
  everything else   (missing, out_of_range, bad dates, duplicate IDs)
                    the row is excluded, since the true value is unknown
"""

from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from .tools import _OFFSET, _TIME, _is_missing, _present, category_variant_map


def _numeric_column(df: pd.DataFrame, column: str) -> bool:
    present = _present(df, column)
    return len(present) > 0 and pd.to_numeric(present, errors="coerce").notna().mean() >= 0.8


_NUMERIC_DATE = re.compile(r"(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})")
_DATE_THEN_TIME = re.compile(rf"(.*?\d)(?:,?\s+|T)({_TIME})({_OFFSET})?")


def _split_time(text: str) -> tuple[str, str, str]:
    """'3/25/2026 4:05 PM' -> ('3/25/2026', '4:05 PM', ''). The last part is a time zone."""
    m = _DATE_THEN_TIME.fullmatch(text.strip())
    return (m[1], m[2], (m[3] or "").strip()) if m else (text.strip(), "", "")


def _day_first_by_separator(values: pd.Series) -> dict[str, bool]:
    """Is 05-03-2026 March 5 or May 3? Other dates in the column written with the
    same separator can tell: 25-03-2026 must be day first, 03/25/2026 month first.
    Separators with no evidence, or conflicting evidence, are left out."""
    seen: dict[str, set[bool]] = {}
    for v in values:
        m = _NUMERIC_DATE.fullmatch(_split_time(v)[0])
        if m and (int(m[1]) > 12) != (int(m[3]) > 12):
            seen.setdefault(m[2], set()).add(int(m[1]) > 12)
    return {sep: kinds.pop() for sep, kinds in seen.items() if len(kinds) == 1}


def _read_date(text: str, day_first: dict[str, bool]) -> pd.Timestamp:
    """The date, or NaT when it can't be read with certainty. Never guesses."""
    if re.fullmatch(_TIME, text.strip()):  # a time alone: pandas would fill in today's date
        return pd.NaT
    m = _NUMERIC_DATE.fullmatch(text.strip())
    if not m:
        return pd.to_datetime(text, format="mixed", errors="coerce")
    a, b, year = int(m[1]), int(m[3]), m[4]
    if len(year) == 2:  # 05-03-26 could even start with the year
        return pd.NaT
    if a > 12 or b > 12:
        is_day_first = a > 12
    elif a == b:
        is_day_first = True
    elif m[2] in day_first:
        is_day_first = day_first[m[2]]
    else:
        return pd.NaT
    day, month = (a, b) if is_day_first else (b, a)
    return pd.to_datetime(f"{year}-{month:02d}-{day:02d}", format="%Y-%m-%d", errors="coerce")


def _standard_date(text: str, day_first: dict[str, bool]) -> str | None:
    """The date as YYYY-MM-DD, followed by its time if it had one. None if unreadable."""
    date_part, time_part, offset = _split_time(text)
    date = _read_date(date_part, day_first)
    if pd.isna(date):
        return None
    result = date.strftime("%Y-%m-%d")
    if time_part:
        time = pd.to_datetime(f"2000-01-01 {time_part}", format="mixed", errors="coerce")
        if pd.isna(time):
            return None
        result += f" {time.time().isoformat()}{offset}"
    return result


def apply_fixes(df: pd.DataFrame, issues: list[dict],
                approved: set[str] | None = None) -> tuple[pd.DataFrame, Counter]:
    out = df.copy()
    exclude: set[int] = set()
    log: Counter = Counter()

    for issue in issues:
        if approved is not None and issue["issue_id"] not in approved:
            log["not approved (left as is)"] += len(issue["rows"])
            continue
        cat, col, rows = issue["category"], issue["column"], [r for r in issue["rows"] if r in out.index]

        if cat == "duplicate_row":
            group = out.loc[rows]
            extra = group[group.duplicated(keep="first")].index
            exclude.update(int(r) for r in extra)
            log["duplicate copies removed"] += len(extra)

        elif cat == "category_variant" and col in out.columns:
            mapping, _ = category_variant_map(_present(out, col))
            for r in rows:
                if out.at[r, col] in mapping:
                    out.at[r, col] = mapping[out.at[r, col]]
                    log["labels standardized"] += 1

        elif cat == "date_format" and col in out.columns:
            day_first = _day_first_by_separator(_present(df, col))
            for r in rows:
                d = _standard_date(str(out.at[r, col]), day_first)
                if d is None:
                    exclude.add(r)
                    log["rows excluded"] += 1
                else:
                    out.at[r, col] = d
                    log["dates reformatted"] += 1

        elif cat == "invalid_format" and col in out.columns and _numeric_column(df, col):
            for r in rows:
                cleaned = pd.to_numeric(pd.Series([out.at[r, col]]).str.replace(r"[^0-9.\-]", "", regex=True),
                                        errors="coerce").iloc[0]
                if pd.isna(cleaned):
                    exclude.add(r)
                    log["rows excluded"] += 1
                else:
                    out.at[r, col] = f"{cleaned:g}"
                    log["numbers recovered from text"] += 1

        else:  # value is unknown or impossible: leave it out of the analysis
            new = set(rows) - exclude
            exclude.update(new)
            log["rows excluded"] += len(new)

    return out.drop(index=sorted(exclude)), log


def numeric_pairs(df: pd.DataFrame, x: str, y: str) -> pd.DataFrame:
    """Rows where both x and y read as numbers (how most tools would treat raw data)."""
    xs = pd.to_numeric(df[x].where(~_is_missing(df[x])), errors="coerce")
    ys = pd.to_numeric(df[y].where(~_is_missing(df[y])), errors="coerce")
    pairs = pd.DataFrame({x: xs, y: ys}).dropna()
    return pairs
