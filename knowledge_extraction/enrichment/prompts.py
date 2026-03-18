"""LLM prompt templates for vocabulary enrichment."""

from typing import List, Dict, Any

VOCABULARY_SYSTEM_PROMPT = (
    "You are a data catalog enrichment assistant. "
    "You generate searchable metadata for database schema elements. "
    "Your output helps users find tables and columns using natural business language."
)

VOCABULARY_TABLE_PROMPT = """\
Given a database table and its columns, generate searchable metadata.

## Table
Name: {table_name}
Description: {table_description}
Tags: {table_tags}
Source system: {source_system}
Dataset: {dataset}

## Columns
{columns_text}

## Instructions

For THE TABLE, generate:
1. table_aliases: 5-8 alternative names or phrases a business user might use to refer \
to this table. Include domain synonyms, abbreviations, and natural language descriptions.
2. table_questions: 3-5 natural language questions that this table would help answer.

For EACH COLUMN, generate:
1. aliases: 2-4 alternative names a business user might use. Include the business \
concept the column represents.

Rules:
- Aliases must be lowercase, no underscores
- Include both technical and business terminology
- Include the domain area (e.g., "support", "billing", "product usage")
- Questions must be realistic business questions, not technical queries
- Keep aliases concise (1-4 words each)
- Do NOT repeat the original name as an alias

Respond in JSON:
{{
  "table_aliases": ["..."],
  "table_questions": ["..."],
  "columns": {{
    "column_name": ["alias1", "alias2"],
    ...
  }}
}}"""


def build_table_context(
    table_name: str,
    table_description: str,
    table_tags: List[str],
    source_system: str,
    dataset: str,
    columns: List[Dict[str, Any]],
) -> str:
    """Build the LLM prompt for a table + columns enrichment call.

    Args:
        table_name: Table name (e.g., "fct_tickets")
        table_description: Table description from metadata
        table_tags: Tags assigned to the table
        source_system: Source system name (e.g., "zendesk")
        dataset: Parent dataset name
        columns: List of column dicts with keys: name, data_type, description

    Returns:
        Formatted prompt string ready for LLM call.
    """
    columns_lines = []
    for col in columns:
        name = col.get("name", "")
        dtype = col.get("data_type", col.get("type", ""))
        desc = col.get("description", "")
        line = f"  - {name} ({dtype})"
        if desc:
            line += f": {desc}"
        columns_lines.append(line)

    columns_text = "\n".join(columns_lines) if columns_lines else "  (no columns)"

    return VOCABULARY_TABLE_PROMPT.format(
        table_name=table_name,
        table_description=table_description or "(no description)",
        table_tags=", ".join(table_tags) if table_tags else "(none)",
        source_system=source_system or "(unknown)",
        dataset=dataset or "(unknown)",
        columns_text=columns_text,
    )
