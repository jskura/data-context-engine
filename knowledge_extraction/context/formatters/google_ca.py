"""
Google Conversational Analytics formatter.

Formats context packages for Google's Conversational Analytics API,
which requires specific schema and semantic layer formats.

Google CA expects:
- Schema definitions (tables, columns, types, keys, relationships)
- Semantic layer (metrics, dimensions, business terms)
- Sample queries and patterns
- Business rules and restrictions
"""

from typing import Any, Dict, List

from ..packaging import PromptFormatter
from ..models import ContextPackage, JoinPath, TableRecommendation


class GoogleCAFormatter(PromptFormatter):
    """
    Formats context for Google Conversational Analytics.

    Google CA requires a structured format with:
    - dataSource: Schema information
    - semanticModel: Metrics and dimensions
    - conversationalSamples: Example queries
    - businessRules: Filters and restrictions
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """
        Format context for Google CA consumption.

        Args:
            context: The context package

        Returns:
            Google CA formatted output
        """
        return {
            "dataSource": self._format_data_source(context),
            "semanticModel": self._format_semantic_model(context),
            "conversationalSamples": self._format_samples(context),
            "businessRules": self._format_business_rules(context),
            "metadata": {
                "confidence": context.confidence,
                "confidence_level": context.confidence_level.value,
                "warnings": context.warnings,
            },
        }

    def _format_data_source(self, context: ContextPackage) -> Dict[str, Any]:
        """Format the data source schema."""
        tables = []

        for table in context.recommended_tables:
            columns = []
            primary_keys = []
            foreign_keys = []

            for col in table.columns:
                col_def = {
                    "name": col.name,
                    "dataType": self._map_data_type(col.data_type),
                    "description": col.description or "",
                }

                if col.sample_values:
                    col_def["sampleValues"] = col.sample_values[:5]

                columns.append(col_def)

                if col.is_primary_key:
                    primary_keys.append(col.name)

                if col.is_foreign_key and col.foreign_key_target:
                    foreign_keys.append({
                        "column": col.name,
                        "references": col.foreign_key_target,
                    })

            table_def = {
                "name": table.name,
                "description": table.description or "",
                "columns": columns,
            }

            if primary_keys:
                table_def["primaryKey"] = primary_keys

            if foreign_keys:
                table_def["foreignKeys"] = foreign_keys

            if table.row_count:
                table_def["approximateRowCount"] = table.row_count

            tables.append(table_def)

        # Format relationships
        relationships = self._format_relationships(context.join_paths)

        return {
            "tables": tables,
            "relationships": relationships,
        }

    def _format_relationships(
        self,
        join_paths: List[JoinPath],
    ) -> List[Dict[str, Any]]:
        """Format table relationships."""
        relationships = []

        for jp in join_paths:
            for cond in jp.conditions:
                relationships.append({
                    "type": "foreignKey",
                    "from": {
                        "table": jp.table_names[0] if jp.table_names else "",
                        "column": cond.left_column_name or cond.left_column,
                    },
                    "to": {
                        "table": jp.table_names[1] if len(jp.table_names) > 1 else "",
                        "column": cond.right_column_name or cond.right_column,
                    },
                    "joinType": cond.join_type,
                    "confidence": cond.confidence,
                })

        return relationships

    def _format_semantic_model(self, context: ContextPackage) -> Dict[str, Any]:
        """Format the semantic model layer."""
        metrics = []
        dimensions = []
        business_terms = []

        for mapping in context.semantic_mappings:
            concept = mapping.concept

            if concept.type.value == "metric":
                metric_def = {
                    "name": concept.concept,
                    "displayName": concept.original_text,
                    "description": "",
                }

                if mapping.sql_expression:
                    metric_def["expression"] = mapping.sql_expression

                if mapping.glossary_term:
                    metric_def["description"] = mapping.glossary_term.definition

                if mapping.column_references:
                    metric_def["columnReferences"] = mapping.column_references

                metrics.append(metric_def)

            elif concept.type.value == "dimension":
                dim_def = {
                    "name": concept.concept,
                    "displayName": concept.original_text,
                }

                if mapping.column_references:
                    dim_def["columnReferences"] = mapping.column_references

                dimensions.append(dim_def)

            # Add glossary term mapping
            if mapping.glossary_term:
                business_terms.append({
                    "term": mapping.glossary_term.term_name,
                    "definition": mapping.glossary_term.definition,
                    "sqlExpression": mapping.glossary_term.sql_expression,
                    "relatedTerms": mapping.glossary_term.related_terms,
                })

        return {
            "metrics": metrics,
            "dimensions": dimensions,
            "businessTerms": business_terms,
        }

    def _format_samples(self, context: ContextPackage) -> List[Dict[str, Any]]:
        """Format example queries."""
        samples = []

        for ex in context.example_queries:
            samples.append({
                "question": ex.natural_language,
                "query": ex.sql,
                "tables": ex.tables_used,
                "verified": ex.verified,
            })

        return samples

    def _format_business_rules(self, context: ContextPackage) -> Dict[str, Any]:
        """Format business rules and restrictions."""
        implicit_filters = []
        access_restrictions = []
        warnings = []

        # Extract from user context
        if context.user_context:
            for key, value in context.user_context.implicit_filters.items():
                implicit_filters.append({
                    "column": key,
                    "condition": f"= '{value}'",
                    "reason": f"User default: {key}",
                })

        # Add warnings
        for warning in context.warnings:
            warnings.append({
                "type": "warning",
                "message": warning,
            })

        return {
            "implicitFilters": implicit_filters,
            "accessRestrictions": access_restrictions,
            "warnings": warnings,
        }

    def _map_data_type(self, data_type: str) -> str:
        """Map internal data types to Google CA types."""
        type_mapping = {
            "STRING": "STRING",
            "VARCHAR": "STRING",
            "TEXT": "STRING",
            "INT": "INTEGER",
            "INT64": "INTEGER",
            "INTEGER": "INTEGER",
            "BIGINT": "INTEGER",
            "FLOAT": "FLOAT",
            "FLOAT64": "FLOAT",
            "DOUBLE": "FLOAT",
            "NUMERIC": "NUMERIC",
            "DECIMAL": "NUMERIC",
            "BOOL": "BOOLEAN",
            "BOOLEAN": "BOOLEAN",
            "DATE": "DATE",
            "DATETIME": "DATETIME",
            "TIMESTAMP": "TIMESTAMP",
            "TIME": "TIME",
            "ARRAY": "ARRAY",
            "STRUCT": "RECORD",
            "JSON": "JSON",
        }
        return type_mapping.get(data_type.upper(), "STRING")

    def format_for_sql_generation(self, context: ContextPackage) -> str:
        """
        Format context for SQL generation with Google CA conventions.

        Args:
            context: The context package

        Returns:
            Formatted prompt string for SQL generation
        """
        parts = [
            "You are a SQL expert helping with BigQuery queries.",
            "Use the following schema and context to generate a SQL query.\n",
        ]

        # Add question
        parts.append(f"Question: {context.question}\n")

        # Add schema
        parts.append("## Available Tables\n")
        for table in context.recommended_tables:
            parts.append(f"### {table.name}")
            if table.description:
                parts.append(f"Description: {table.description}")

            parts.append("Columns:")
            for col in table.columns:
                col_line = f"  - {col.name}: {col.data_type}"
                if col.is_primary_key:
                    col_line += " (PRIMARY KEY)"
                if col.is_foreign_key:
                    col_line += f" (FOREIGN KEY -> {col.foreign_key_target})"
                if col.description:
                    col_line += f" -- {col.description}"
                parts.append(col_line)
            parts.append("")

        # Add join hints
        if context.join_paths:
            parts.append("## Table Relationships\n")
            for jp in context.join_paths:
                path_str = " <-> ".join(jp.table_names)
                parts.append(f"- {path_str}")
                for cond in jp.conditions:
                    parts.append(f"  JOIN ON: {cond.to_sql()}")
            parts.append("")

        # Add semantic context
        if context.semantic_mappings:
            parts.append("## Business Definitions\n")
            for m in context.semantic_mappings:
                if m.glossary_term:
                    parts.append(f"- {m.glossary_term.term_name}: {m.glossary_term.definition}")
                    if m.sql_expression:
                        parts.append(f"  SQL: {m.sql_expression}")
            parts.append("")

        # Add examples
        if context.example_queries:
            parts.append("## Similar Queries\n")
            for ex in context.example_queries[:3]:
                parts.append(f"Q: {ex.natural_language}")
                parts.append(f"```sql\n{ex.sql}\n```\n")

        parts.append("Generate a BigQuery SQL query to answer the question.")

        return "\n".join(parts)
