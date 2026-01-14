"""
OpenAI formatter for context packages.

Formats context for OpenAI's function calling and chat completion APIs,
optimizing for GPT-4 and GPT-3.5 models.

Supports:
- Function calling format with schema definitions
- Chat completion system prompts
- Structured tool definitions
"""

from typing import Any, Dict, List

from ..packaging import PromptFormatter
from ..models import ContextPackage


class OpenAIFormatter(PromptFormatter):
    """
    Formats context for OpenAI API consumption.

    Provides formats optimized for:
    - Function calling with tool definitions
    - Chat completion with system prompts
    - Structured output schemas
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """
        Format context for OpenAI consumption.

        Args:
            context: The context package

        Returns:
            OpenAI-optimized output with system prompt and tools
        """
        return {
            "system_prompt": self._generate_system_prompt(context),
            "tools": self._generate_tools(context),
            "context_message": self._generate_context_message(context),
            "metadata": {
                "confidence": context.confidence,
                "confidence_level": context.confidence_level.value,
                "tables": [t.name for t in context.recommended_tables],
            },
        }

    def _generate_system_prompt(self, context: ContextPackage) -> str:
        """Generate an optimized system prompt for OpenAI."""
        prompt_parts = [
            "You are an expert SQL analyst. Your task is to convert natural language "
            "questions into accurate SQL queries using the provided database schema.",
            "",
            "Guidelines:",
            "- Use only the tables and columns provided in the context",
            "- Follow the join paths specified for multi-table queries",
            "- Apply business definitions when interpreting terms",
            "- Use appropriate aggregations based on the question intent",
            "- Always include relevant filters from the user context",
            "",
        ]

        # Add table summary
        prompt_parts.append("Available Tables:")
        for table in context.recommended_tables:
            col_count = len(table.columns)
            prompt_parts.append(f"- {table.name} ({col_count} columns)")

        prompt_parts.append("")

        # Add business context
        if context.semantic_mappings:
            prompt_parts.append("Business Definitions:")
            for m in context.semantic_mappings:
                if m.glossary_term:
                    prompt_parts.append(
                        f"- {m.glossary_term.term_name}: {m.glossary_term.definition[:100]}"
                    )
            prompt_parts.append("")

        # Add user context
        if context.user_context:
            prompt_parts.append("User Context:")
            if context.user_context.role:
                prompt_parts.append(f"- Role: {context.user_context.role}")
            if context.user_context.department:
                prompt_parts.append(f"- Department: {context.user_context.department}")
            if context.user_context.implicit_filters:
                for k, v in context.user_context.implicit_filters.items():
                    prompt_parts.append(f"- Default filter: {k} = {v}")
            prompt_parts.append("")

        return "\n".join(prompt_parts)

    def _generate_tools(self, context: ContextPackage) -> List[Dict[str, Any]]:
        """Generate OpenAI function/tool definitions."""
        # Define the SQL generation tool
        sql_tool = {
            "type": "function",
            "function": {
                "name": "generate_sql",
                "description": "Generate a SQL query to answer the user's question",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql": {
                            "type": "string",
                            "description": "The SQL query to execute",
                        },
                        "explanation": {
                            "type": "string",
                            "description": "Brief explanation of what the query does",
                        },
                        "tables_used": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of tables used in the query",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "Confidence level (0-1) in the query correctness",
                        },
                    },
                    "required": ["sql", "explanation", "tables_used"],
                },
            },
        }

        # Define schema exploration tool
        schema_tool = {
            "type": "function",
            "function": {
                "name": "explore_schema",
                "description": "Get detailed information about a specific table",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table_name": {
                            "type": "string",
                            "description": "Name of the table to explore",
                            "enum": [t.name for t in context.recommended_tables],
                        },
                    },
                    "required": ["table_name"],
                },
            },
        }

        return [sql_tool, schema_tool]

    def _generate_context_message(self, context: ContextPackage) -> str:
        """Generate the context message with schema details."""
        parts = []

        # Schema section
        parts.append("# Database Schema\n")
        for table in context.recommended_tables:
            parts.append(f"## {table.name}")
            if table.description:
                parts.append(f"*{table.description}*\n")

            parts.append("| Column | Type | Description |")
            parts.append("|--------|------|-------------|")

            for col in table.columns:
                desc = col.description or ""
                if col.is_primary_key:
                    desc = "[PK] " + desc
                if col.is_foreign_key:
                    desc = f"[FK -> {col.foreign_key_target}] " + desc
                parts.append(f"| {col.name} | {col.data_type} | {desc} |")

            parts.append("")

        # Join paths section
        if context.join_paths:
            parts.append("# Table Relationships\n")
            for jp in context.join_paths:
                path = " -> ".join(jp.table_names)
                parts.append(f"**{path}**")
                for cond in jp.conditions:
                    parts.append(f"- {cond.join_type} JOIN: {cond.to_sql()}")
                parts.append("")

        # Examples section
        if context.example_queries:
            parts.append("# Example Queries\n")
            for i, ex in enumerate(context.example_queries[:3], 1):
                parts.append(f"**Example {i}:** {ex.natural_language}")
                parts.append(f"```sql\n{ex.sql}\n```")
                parts.append("")

        return "\n".join(parts)

    def format_for_sql_generation(self, context: ContextPackage) -> str:
        """
        Format context for direct SQL generation prompts.

        Args:
            context: The context package

        Returns:
            Formatted prompt string
        """
        parts = [
            "You are an expert SQL analyst. Generate a SQL query to answer "
            "the following question using the provided schema.\n",
        ]

        # Question
        parts.append(f"**Question:** {context.question}\n")

        # Intents
        if context.intents:
            intent_str = ", ".join(i.value for i in context.intents)
            parts.append(f"**Detected Intent:** {intent_str}\n")

        # Schema (condensed)
        parts.append("**Schema:**\n")
        for table in context.recommended_tables:
            cols = []
            for col in table.columns:
                col_str = f"{col.name}"
                if col.is_primary_key:
                    col_str += " (PK)"
                if col.is_foreign_key:
                    col_str += " (FK)"
                cols.append(col_str)
            parts.append(f"- {table.name}: {', '.join(cols)}")
        parts.append("")

        # Joins
        if context.join_paths:
            parts.append("**Joins:**")
            for jp in context.join_paths:
                for cond in jp.conditions:
                    parts.append(f"- {cond.to_sql()}")
            parts.append("")

        # Business definitions
        if context.semantic_mappings:
            defs = []
            for m in context.semantic_mappings:
                if m.sql_expression:
                    defs.append(f"- {m.concept.concept}: {m.sql_expression}")
            if defs:
                parts.append("**Business Definitions:**")
                parts.extend(defs)
                parts.append("")

        parts.append("**Generate SQL:**")

        return "\n".join(parts)

    def format_as_messages(
        self,
        context: ContextPackage,
    ) -> List[Dict[str, str]]:
        """
        Format context as OpenAI chat messages.

        Args:
            context: The context package

        Returns:
            List of message dicts for chat completion
        """
        messages = [
            {
                "role": "system",
                "content": self._generate_system_prompt(context),
            },
            {
                "role": "user",
                "content": self._generate_context_message(context),
            },
            {
                "role": "user",
                "content": f"Question: {context.question}\n\nPlease generate a SQL query to answer this question.",
            },
        ]

        return messages
