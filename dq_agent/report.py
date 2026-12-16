"""Turn an audit into files a person can review.

- report.md         readable summary for a manager
- issues.csv        one row per issue, with an empty 'approved' column for
                    the human reviewer (human-in-the-loop)
- flagged_rows.csv  every affected row, with its Excel row number
- run.json          everything, for evaluation and debugging
"""

from __future__ import annotations

import csv
import io
import json
from html import escape
from pathlib import Path

from .tools import AuditState

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def excel_row(row_index: int) -> int:
    return row_index + 2  # +1 for 1-based rows, +1 for the header row


def build_markdown(state: AuditState, title: str, mode: str) -> str:
    issues = sorted(state.issues, key=lambda i: (SEVERITY_ORDER[i["severity"]], -len(i["rows"])))
    n_rows = len({r for i in issues for r in i["rows"]})
    lines = [
        f"# Data Quality Report: {title}",
        "",
        f"**Mode:** {mode} · **Rows audited:** {len(state.df):,} · "
        f"**Issues:** {len(issues)} · **Rows affected:** {n_rows:,} "
        f"({n_rows / max(len(state.df), 1):.1%})",
        "",
        f"**Data unchanged during audit:** {'yes (verified by fingerprint)' if state.data_unchanged() else 'NO'}",
        "",
        "## Summary",
        "",
        state.summary or "_No summary provided._",
        "",
        "## Issues",
        "",
        "| ID | Severity | Column | Problem | Rows | Suggested fix |",
        "| --- | --- | --- | --- | ---: | --- |",
    ]
    for i in issues:
        lines.append(f"| {i['issue_id']} | {i['severity']} | {i['column'] or 'all'} | "
                     f"{i['description']} | {len(i['rows'])} | {i['suggested_fix']} |")
    lines += ["", "## Details", ""]
    for i in issues:
        rows_preview = ", ".join(str(excel_row(r)) for r in i["rows"][:10])
        more = f" (+{len(i['rows']) - 10} more)" if len(i["rows"]) > 10 else ""
        lines += [
            f"### {i['issue_id']} · {i['severity'].upper()} · {i['description']}",
            "",
            f"- **Why it matters:** {i['why_it_matters']}",
            f"- **Suggested fix:** {i['suggested_fix']}",
            f"- **Examples:** {'; '.join(str(e) for e in i['examples'][:5])}",
            f"- **Spreadsheet rows:** {rows_preview}{more}",
            "",
        ]
    lines += ["## Steps the auditor took", ""]
    for n, t in enumerate(state.tool_log, 1):
        note = f" → error: {t['error']}" if t.get("error") else \
            (f" → {', '.join(t['findings'])}" if t.get("findings") else "")
        lines.append(f"{n}. `{t['tool']}` {t.get('args') or ''}{note}")
    if state.stop_reason:
        lines += ["", f"_Stopped because: {state.stop_reason}_"]
    return "\n".join(lines) + "\n"


HTML_STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; color: #0b0b0b; background: #fcfcfb;
       max-width: 52rem; margin: 2.5rem auto; padding: 0 1rem; }
h1 { line-height: 1.2; } h2 { margin-top: 2.5rem; } h3 { margin: 0 0 .25rem; font-size: 1.05rem; }
.note { color: #52514e; } .summary { white-space: pre-line; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: .5rem .75rem .5rem 0; border-bottom: 1px solid #e6e5e1; }
td.n, th.n { text-align: right; }
td:last-child { white-space: nowrap; }
section.issue { border-top: 1px solid #e6e5e1; padding: 1.25rem 0; break-inside: avoid; }
dl { display: grid; grid-template-columns: 9rem 1fr; gap: .35rem 1rem; margin: .75rem 0 0; }
dt { color: #52514e; } dd { margin: 0; overflow-wrap: anywhere; }
li { overflow-wrap: anywhere; }
@media print { body { margin: 0; max-width: none; background: none; } }
"""


def build_html(state: AuditState, title: str, mode: str, approved: set[str] | None = None,
               kept: dict[str, int] | None = None, notes: dict[str, str] | None = None) -> str:
    """The report as one web page that opens in any browser and prints cleanly.
    With `approved`, it also records the reviewer's decision on each issue;
    `kept` is how many rows they marked fine and `notes` is why, by issue ID.
    All text is escaped: it comes from the audited file or the model."""
    issues = sorted(state.issues, key=lambda i: (SEVERITY_ORDER[i["severity"]], -len(i["rows"])))
    n_rows = len({r for i in issues for r in i["rows"]})
    reviewed = approved is not None
    kept, notes = kept or {}, notes or {}

    def decision(i: dict) -> str:
        return "Approved" if i["issue_id"] in approved else "Not approved"

    facts = [f"Audited by: {mode}" + (f" ({state.model})" if state.model else ""),
             f"{len(state.df):,} rows audited", f"{len(issues)} issues",
             f"{n_rows:,} rows affected ({n_rows / max(len(state.df), 1):.1%})"]
    if reviewed:
        facts.append(f"{sum(i['issue_id'] in approved for i in issues)} of {len(issues)} fixes approved")
    unchanged = "yes, verified by fingerprint" if state.data_unchanged() else "NO"

    table, details = [], []
    for i in issues:
        table.append(f"<tr><td>{escape(i['issue_id'])}</td><td>{escape(i['severity'].capitalize())}</td>"
                     f"<td>{escape(i['column'] or 'all')}</td><td>{escape(i['description'])}</td>"
                     f"<td class='n'>{len(i['rows']):,}</td>"
                     + (f"<td>{decision(i)}</td>" if reviewed else "") + "</tr>")
        shown = ", ".join(str(excel_row(r)) for r in i["rows"][:10])
        more = f" and {len(i['rows']) - 10:,} more" if len(i["rows"]) > 10 else ""
        fields = [("Why it matters", i["why_it_matters"]), ("Suggested fix", i["suggested_fix"]),
                  ("Examples", "; ".join(str(e) for e in i["examples"][:5])),
                  ("Spreadsheet rows", shown + more)]
        if reviewed:
            fields.append(("Decision", decision(i)))
            if kept.get(i["issue_id"]):
                fields.append(("Rows marked fine", f"{kept[i['issue_id']]:,} (left as they are)"))
            if notes.get(i["issue_id"]):
                fields.append(("Reviewer's note", notes[i["issue_id"]]))
        details.append(f"<section class='issue'><h3>{escape(i['issue_id'])}: {escape(i['description'])}</h3>"
                       f"<div class='note'>{escape(i['severity'].capitalize())} severity</div><dl>"
                       + "".join(f"<dt>{k}</dt><dd>{escape(str(v))}</dd>" for k, v in fields) + "</dl></section>")

    steps = []
    for t in state.tool_log:
        args = ", ".join(f"{k}={v}" for k, v in (t.get("args") or {}).items())
        found = f"error: {t['error']}" if t.get("error") else ", ".join(t.get("findings") or [])
        steps.append(f"<li>{escape(t['tool'])}" + (f" ({escape(args)})" if args else "")
                     + (f": {escape(found)}" if found else "") + "</li>")

    issues_html = ("<div class='scroll'><table><thead><tr><th>ID</th><th>Severity</th><th>Column</th><th>Problem</th>"
                   "<th class='n'>Rows</th>" + ("<th>Decision</th>" if reviewed else "") + "</tr></thead><tbody>"
                   + "".join(table) + "</tbody></table></div><h2>Details</h2>" + "".join(details)
                   if issues else "<p>No issues were logged.</p>")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>Data Quality Report: {escape(title)}</title><style>{HTML_STYLE}</style></head><body>"
            f"<h1>Data Quality Report: {escape(title)}</h1><p class='note'>{escape(' · '.join(facts))}<br>"
            f"Original data unchanged: {unchanged}</p>"
            f"<h2>Summary</h2><p class='summary'>{escape(state.summary or 'No summary provided.')}</p>"
            f"<h2>Issues</h2>{issues_html}"
            f"<h2>Steps the auditor took</h2><ol>{''.join(steps)}</ol>"
            + (f"<p class='note'>Stopped because: {escape(state.stop_reason)}</p>" if state.stop_reason else "")
            + "</body></html>\n")


def issues_csv(issues: list[dict], approved: set[str] | None = None,
               kept: dict[str, int] | None = None, notes: dict[str, str] | None = None) -> str:
    """One row per issue. `approved` stays empty until a person has reviewed
    the issues; after that it records yes or no for each one, how many rows
    they marked fine (`kept`) and why (`notes`)."""
    reviewed = approved is not None
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["issue_id", "severity", "category", "column", "description",
                "rows_affected", "why_it_matters", "suggested_fix", "approved"]
               + (["rows_marked_fine", "reviewer_note"] if reviewed else []))
    for i in issues:
        decision = "" if approved is None else "yes" if i["issue_id"] in approved else "no"
        w.writerow([i["issue_id"], i["severity"], i["category"], i["column"], i["description"],
                    len(i["rows"]), i["why_it_matters"], i["suggested_fix"], decision]
                   + ([(kept or {}).get(i["issue_id"], 0), (notes or {}).get(i["issue_id"], "")] if reviewed else []))
    return buf.getvalue()


def save_outputs(state: AuditState, out_dir: str | Path, title: str, mode: str) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    (out / "report.md").write_text(build_markdown(state, title, mode), encoding="utf-8")

    with open(out / "issues.csv", "w", newline="", encoding="utf-8") as f:
        f.write(issues_csv(state.issues))

    with open(out / "flagged_rows.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["row_index", "excel_row", "issue_id", "category", "column"])
        for i in state.issues:
            for r in i["rows"]:
                w.writerow([r, excel_row(r), i["issue_id"], i["category"], i["column"]])

    run = {
        "mode": mode,
        "model": state.model,
        "usage": state.usage,
        "title": title,
        "rows": len(state.df),
        "summary": state.summary,
        "stop_reason": state.stop_reason,
        "data_unchanged": state.data_unchanged(),
        "issues": state.issues,
        "skipped_findings": [f.summary() for fid, f in state.findings.items()
                             if fid not in {i["finding_id"] for i in state.issues}],
        "tool_log": state.tool_log,
    }
    (out / "run.json").write_text(json.dumps(run, indent=2, default=str), encoding="utf-8")
    transcript = getattr(state, "transcript", None)
    if transcript:  # the agent's full conversation, to see why it made each choice
        (out / "transcript.json").write_text(json.dumps(transcript, indent=2, default=str), encoding="utf-8")
    return out
