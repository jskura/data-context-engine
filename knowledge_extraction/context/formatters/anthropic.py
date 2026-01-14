"""
Anthropic Claude formatter for context packages.

Formats context for Anthropic's Claude models, optimizing for
Claude's strengths in structured reasoning and code generation.

Supports:
- XML-structured prompts (Claude's preferred format)
- Tool use with structured schemas
- System prompts with detailed context
"""

from typing import Any, Dict, List

from ..packaging import PromptFormatter
from ..models import ContextPackage


class AnthropicFormatter(PromptFormatter):
    """
    Formats context for Anthropic Claude consumption.

    Uses XML-structured prompts which Claude handles particularly well,
    and structures context for optimal reasoning and SQL generation.
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """
        Format context for Claude consumption.

        Args:
            context: The context package

        Returns:
            Claude-optimized output with XML-structured prompts
        """
        return {
            "system_prompt": self._generate_system_prompt(context),
            "user_prompt": self._generate_user_prompt(context),
            "tools": self._generate_tools(context),
            "metadata": {
                "confidence": context.confidence,
                "confidence_level": context.confidence_level.value,
                "tables": [t.name for t in context.recommended_tables],
                "warnings": context.warnings,
            },
        }

    def _generate_system_prompt(self, context: ContextPackage) -> str:
        """Generate a Claude-optimized system prompt."""
        parts = [
            "You are an expert SQL analyst with deep knowledge of database schemas "
            "and business intelligence. Your task is to convert natural language "
            "questions into accurate, efficient SQL queries.",
            "",
            "Key responsibilities:",
            "1. Analyze the question to understand the user's intent",
            "2. Use the provided schema and context to construct queries",
            "3. Apply business definitions and semantic mappings accurately",
            "4. Consider user context for implicit filters and preferences",
            "5. Generate well-formatted, readable SQL",
            "",
            "Important guidelines:",
            "- Only use tables and columns from the provided schema",
            "- Follow the specified join paths for multi-table queries",
            "- Apply business term definitions when interpreting concepts",
            "- Include appropriate aggregations based on question intent",
            "- Consider data quality and freshness warnings",
            "",
        ]

        return "\n".join(parts)

    def _generate_user_prompt(self, context: ContextPackage) -> str:
        """Generate the user prompt with XML-structured context."""
        parts = []

        # Question
        parts.append("<question>")
        parts.append(context.question)
        parts.append("</question>")
        parts.append("")

        # Intents
        if context.intents:
            parts.append("<detected_intents>")
            for intent in context.intents:
                parts.append(f"  <intent>{intent.value}</intent>")
            parts.append("</detected_intents>")
            parts.append("")

        # User context
        if context.user_context:
            parts.append("<user_context>")
            if context.user_context.role:
                parts.append(f"  <role>{context.user_context.role}</role>")
            if context.user_context.department:
                parts.append(f"  <department>{context.user_context.department}</department>")
            if context.user_context.implicit_filters:
                parts.append("  <implicit_filters>")
                for k, v in context.user_context.implicit_filters.items():
                    parts.append(f"    <filter column=\"{k}\" value=\"{v}\" />")
                parts.append("  </implicit_filters>")
            parts.append("</user_context>")
            parts.append("")

        # Schema
        parts.append("<database_schema>")
        for table in context.recommended_tables:
            parts.append(f"  <table name=\"{table.name}\">")
            if table.description:
                parts.append(f"    <description>{table.description}</description>")
            if table.row_count:
                parts.append(f"    <row_count>{table.row_count:,}</row_count>")

            parts.append("    <columns>")
            for col in table.columns:
                attrs = [
                    f"name=\"{col.name}\"",
                    f"type=\"{col.data_type}\"",
                ]
                if col.is_primary_key:
                    attrs.append("primary_key=\"true\"")
                if col.is_foreign_key:
                    attrs.append(f"foreign_key=\"{col.foreign_key_target}\"")

                if col.description:
                    parts.append(f"      <column {' '.join(attrs)}>")
                    parts.append(f"        <description>{col.description}</description>")
                    if col.sample_values:
                        samples = ", ".join(str(v) for v in col.sample_values[:3])
                        parts.append(f"        <sample_values>{samples}</sample_values>")
                    parts.append("      </column>")
                else:
                    parts.append(f"      <column {' '.join(attrs)} />")

            parts.append("    </columns>")
            parts.append("  </table>")

        parts.append("</database_schema>")
        parts.append("")

        # Join paths
        if context.join_paths:
            parts.append("<join_paths>")
            for jp in context.join_paths:
                path = " -> ".join(jp.table_names)
                parts.append(f"  <path tables=\"{path}\" confidence=\"{jp.path_confidence:.2f}\">")
                for cond in jp.conditions:
                    parts.append(
                        f"    <join type=\"{cond.join_type}\" "
                        f"left=\"{cond.left_column_name}\" "
                        f"right=\"{cond.right_column_name}\" />"
                    )
                parts.append("  </path>")
            parts.append("</join_paths>")
            parts.append("")

        # Business definitions
        if context.semantic_mappings:
            parts.append("<business_definitions>")
            for m in context.semantic_mappings:
                if m.glossary_term:
                    parts.append(f"  <term name=\"{m.glossary_term.term_name}\">")
                    parts.append(f"    <definition>{m.glossary_term.definition}</definition>")
                    if m.sql_expression:
                        parts.append(f"    <sql_expression>{m.sql_expression}</sql_expression>")
                    parts.append("  </term>")
            parts.append("</business_definitions>")
            parts.append("")

        # Example queries
        if context.example_queries:
            parts.append("<example_queries>")
            for ex in context.example_queries:
                parts.append("  <example>")
                parts.append(f"    <question>{ex.natural_language}</question>")
                parts.append(f"    <sql><![CDATA[{ex.sql}]]></sql>")
                if ex.verified:
                    parts.append("    <verified>true</verified>")
                parts.append("  </example>")
            parts.append("</example_queries>")
            parts.append("")

        # Warnings
        if context.warnings:
            parts.append("<warnings>")
            for warning in context.warnings:
                parts.append(f"  <warning>{warning}</warning>")
            parts.append("</warnings>")
            parts.append("")

        # Instructions
        parts.append("<instructions>")
        parts.append("  Generate a SQL query to answer the question.")
        parts.append("  Use only the tables and columns from the schema above.")
        parts.append("  Apply the join paths and business definitions as needed.")
        parts.append("  Explain your reasoning before providing the SQL.")
        parts.append("</instructions>")

        return "\n".join(parts)

    def _generate_tools(self, context: ContextPackage) -> List[Dict[str, Any]]:
        """Generate Anthropic tool definitions."""
        # SQL generation tool
        sql_tool = {
            "name": "generate_sql",
            "description": "Generate a SQL query to answer the user's question based on the provided schema and context",
            "input_schema": {
                "type": "object",
                "properties": {
                    "reasoning": {
                        "type": "string",
                        "description": "Step-by-step reasoning about how to answer the question",
                    },
                    "sql": {
                        "type": "string",
                        "description": "The SQL query to execute",
                    },
                    "tables_used": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of tables used in the query",
                    },
                    "columns_used": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of columns used in the query",
                    },
                    "joins_applied": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Join conditions applied",
                    },
                    "confidence": {
                        "type": "number",
                        "description": "Confidence level (0-1) in the query correctness",
                    },
                },
                "required": ["reasoning", "sql", "tables_used"],
            },
        }

        return [sql_tool]

    def format_for_sql_generation(self, context: ContextPackage) -> str:
        """
        Format context for direct SQL generation.

        Args:
            context: The context package

        Returns:
            Formatted prompt string
        """
        parts = [
            self._generate_system_prompt(context),
            "",
            "---",
            "",
            self._generate_user_prompt(context),
        ]

        return "\n".join(parts)

    def format_as_messages(
        self,
        context: ContextPackage,
    ) -> List[Dict[str, Any]]:
        """
        Format context as Anthropic message format.

        Args:
            context: The context package

        Returns:
            List of message dicts for Claude API
        """
        messages = [
            {
                "role": "user",
                "content": self._generate_user_prompt(context),
            },
        ]

        return messages

    def get_system_prompt(self, context: ContextPackage) -> str:
        """
        Get the system prompt separately (for Anthropic API).

        Args:
            context: The context package

        Returns:
            System prompt string
        """
        return self._generate_system_prompt(context)

    def format_with_prefill(
        self,
        context: ContextPackage,
        prefill: str = "Let me analyze this step by step:",
    ) -> Dict[str, Any]:
        """
        Format with Claude's prefill capability for better responses.

        Args:
            context: The context package
            prefill: The prefill text for the assistant response

        Returns:
            Messages with prefill
        """
        messages = [
            {
                "role": "user",
                "content": self._generate_user_prompt(context),
            },
            {
                "role": "assistant",
                "content": prefill,
            },
        ]

        return {
            "system": self._generate_system_prompt(context),
            "messages": messages,
        }
