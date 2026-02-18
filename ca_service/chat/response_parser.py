"""
Response parser utilities for CA API chat responses.

Extracts structured data (SQL, tables, reasoning) from ChatEvent lists
for evaluation and logging purposes.
"""

from __future__ import annotations

from ..clients.ca_client import ChatEvent


def extract_sql(events: list[ChatEvent]) -> str | None:
    """Extract the SQL query from chat events."""
    for ev in events:
        if ev.event_type == "sql" and ev.sql:
            return ev.sql
    return None


def extract_text_response(events: list[ChatEvent]) -> str:
    """Extract the final text response."""
    texts = []
    for ev in events:
        if ev.event_type == "text" and ev.text:
            texts.append(ev.text)
    return "\n".join(texts)


def extract_reasoning(events: list[ChatEvent]) -> list[str]:
    """Extract reasoning/thought steps."""
    return [ev.text for ev in events if ev.event_type == "thought" and ev.text]


def extract_tables_used(events: list[ChatEvent]) -> list[str]:
    """
    Extract table names referenced in SQL.

    Simple heuristic: find FROM and JOIN clauses in the SQL.
    """
    sql = extract_sql(events)
    if not sql:
        return []

    tables = set()
    tokens = sql.replace("\n", " ").split()
    for i, tok in enumerate(tokens):
        upper = tok.upper()
        if upper in ("FROM", "JOIN") and i + 1 < len(tokens):
            table_ref = tokens[i + 1].strip("`").strip(",").strip("(").strip(")")
            # Get just the table name (last part of project.dataset.table)
            parts = table_ref.split(".")
            if parts:
                tables.add(parts[-1])
    return sorted(tables)


def extract_data_rows(events: list[ChatEvent]) -> list[dict]:
    """Extract result data rows."""
    for ev in events:
        if ev.event_type == "data" and ev.data:
            return ev.data.get("rows", [])
    return []


def extract_total_time_ms(events: list[ChatEvent]) -> int:
    """Extract total response time."""
    for ev in events:
        if ev.event_type == "done" and ev.raw:
            return ev.raw.get("total_time_ms", 0)
    return 0


def has_chart(events: list[ChatEvent]) -> bool:
    """Check if the response included a chart."""
    return any(ev.event_type == "chart" for ev in events)


def has_error(events: list[ChatEvent]) -> bool:
    """Check if the response included an error."""
    return any(ev.event_type == "error" for ev in events)
