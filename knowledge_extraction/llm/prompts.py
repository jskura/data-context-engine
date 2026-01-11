"""
LLM prompts for SQL generation.

This module contains prompt templates optimized for SQL generation
across different LLM providers.
"""

# Main SQL generation prompt
SQL_GENERATION_PROMPT = """You are an expert SQL analyst. Generate a {dialect} SQL query to answer the user's question.

## User Question
{question}

## Available Context
{context}

## Instructions
1. Use ONLY the tables and columns provided in the context
2. Follow {dialect} syntax exactly
3. Include appropriate JOINs based on the join paths provided
4. Use business term definitions for calculated fields
5. Add comments explaining complex logic
6. Return results that directly answer the question
7. Add a LIMIT clause if the result set could be large
8. Use meaningful aliases for tables and columns

## Response Format
Provide your response in this exact format:

```sql
-- Your SQL query here
SELECT ...
```

**Explanation:** [Brief explanation of your approach]

**Confidence:** [0.0-1.0 based on how well the context matches the question]

**Caveats:** [Any assumptions or limitations, or "None" if none]
"""

# Prompt for simple questions
SQL_GENERATION_PROMPT_SIMPLE = """Generate a {dialect} SQL query for: {question}

Available tables and columns:
{context}

Return only the SQL query wrapped in ```sql``` code blocks.
"""

# Prompt for validating SQL
SQL_VALIDATION_PROMPT = """Analyze this SQL query for potential issues:

```sql
{sql}
```

Available tables: {tables}

Check for:
1. Syntax errors
2. References to non-existent tables/columns
3. SQL injection patterns
4. Performance issues (missing WHERE, CROSS JOIN, etc.)

Respond with JSON:
{{
  "is_valid": true/false,
  "issues": ["issue1", "issue2"],
  "suggestions": ["suggestion1"]
}}
"""

# Prompt for extracting business concepts
CONCEPT_EXTRACTION_PROMPT = """Extract business concepts from this question:

Question: {question}

Identify:
1. Metrics mentioned (revenue, count, average, etc.)
2. Dimensions mentioned (customer, product, time, etc.)
3. Filters implied (date ranges, categories, etc.)
4. Aggregation level (daily, monthly, per customer, etc.)

Respond with JSON:
{{
  "metrics": ["metric1", "metric2"],
  "dimensions": ["dim1", "dim2"],
  "filters": ["filter1", "filter2"],
  "aggregation_level": "level"
}}
"""

# System prompts for different providers
SYSTEM_PROMPTS = {
    "default": """You are an expert SQL analyst specializing in data warehousing and analytics.
You generate precise, optimized SQL queries based on provided schema context.
You always use the exact table and column names provided.
You never make up tables or columns that aren't in the context.""",

    "anthropic": """You are Claude, an expert SQL analyst. Your task is to generate precise,
production-ready SQL queries based on the provided schema context.

Key principles:
- Only use tables and columns explicitly provided in the context
- Follow BigQuery SQL syntax unless specified otherwise
- Include appropriate comments for complex logic
- Optimize for readability and performance
- Clearly state any assumptions or caveats""",

    "openai": """You are an expert SQL analyst. Generate precise SQL queries.

Rules:
1. Only use provided tables/columns
2. Follow the specified SQL dialect
3. Include comments for complex logic
4. Be explicit about assumptions""",

    "google": """You are a SQL expert. Generate accurate queries using only the provided context.
Follow BigQuery syntax. Include explanations for your approach.""",
}


def format_context_for_prompt(context_package: dict) -> str:
    """Format a context package for inclusion in a prompt.

    Args:
        context_package: The context package from context generator.

    Returns:
        Formatted string suitable for prompt inclusion.
    """
    lines = []

    # Tables
    if "recommended_tables" in context_package:
        lines.append("## Available Tables")
        for table in context_package["recommended_tables"][:10]:
            table_name = table.get("name", table.get("fqn", "unknown"))
            desc = table.get("description", "")
            lines.append(f"\n### {table_name}")
            if desc:
                lines.append(f"Description: {desc}")

            if "columns" in table:
                lines.append("Columns:")
                for col in table["columns"][:30]:
                    col_name = col.get("name", "unknown")
                    col_type = col.get("data_type", col.get("type", "unknown"))
                    col_desc = col.get("description", "")
                    col_line = f"  - {col_name}: {col_type}"
                    if col_desc:
                        col_line += f" -- {col_desc}"
                    lines.append(col_line)

    # Join paths
    if "join_paths" in context_package:
        lines.append("\n## Join Paths")
        for i, path in enumerate(context_package["join_paths"][:5], 1):
            tables = path.get("tables", [])
            if tables:
                lines.append(f"{i}. {' -> '.join(tables)}")
                if "condition" in path:
                    lines.append(f"   ON: {path['condition']}")

    # Business terms / Semantic mappings
    if "semantic_mappings" in context_package:
        lines.append("\n## Business Term Definitions")
        for mapping in context_package["semantic_mappings"][:10]:
            term = mapping.get("term", "")
            sql_expr = mapping.get("sql_expression", mapping.get("formula", ""))
            if term and sql_expr:
                lines.append(f"- {term}: `{sql_expr}`")

    # Example queries
    if "example_queries" in context_package:
        lines.append("\n## Example Queries")
        for example in context_package["example_queries"][:3]:
            question = example.get("question", "")
            sql = example.get("sql", "")
            if question and sql:
                lines.append(f"\nQuestion: {question}")
                lines.append(f"```sql\n{sql}\n```")

    return "\n".join(lines) if lines else "No context available."


def build_sql_prompt(
    question: str,
    context_package: dict,
    dialect: str = "bigquery"
) -> str:
    """Build the full SQL generation prompt.

    Args:
        question: The user's question.
        context_package: Context from context generator.
        dialect: SQL dialect to use.

    Returns:
        Formatted prompt string.
    """
    context_str = format_context_for_prompt(context_package)

    return SQL_GENERATION_PROMPT.format(
        question=question,
        context=context_str,
        dialect=dialect
    )


def build_simple_prompt(
    question: str,
    context_package: dict,
    dialect: str = "bigquery"
) -> str:
    """Build a simpler prompt for straightforward queries.

    Args:
        question: The user's question.
        context_package: Context from context generator.
        dialect: SQL dialect to use.

    Returns:
        Formatted simple prompt string.
    """
    context_str = format_context_for_prompt(context_package)

    return SQL_GENERATION_PROMPT_SIMPLE.format(
        question=question,
        context=context_str,
        dialect=dialect
    )


def get_system_prompt(provider: str = "default") -> str:
    """Get the system prompt for a provider.

    Args:
        provider: Provider name or "default".

    Returns:
        System prompt string.
    """
    return SYSTEM_PROMPTS.get(provider, SYSTEM_PROMPTS["default"])
