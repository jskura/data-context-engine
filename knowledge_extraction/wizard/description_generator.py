"""
Description Generator.

Generates table and column descriptions using LLM with assembled
graph context. Uses YAML prompt templates and calculates confidence
scores based on the richness of the available context.

Part of Phase 25: Graph-Powered Metadata Wizard.
"""

from typing import Optional, Tuple, Union

from ..utils.logging import get_logger

logger = get_logger(__name__)


class DescriptionGenerator:
    """Generate descriptions using LLM with assembled graph context.

    The generator loads prompt templates from YAML files, fills them
    with the assembled context, calls the LLM, and returns the
    generated description along with a confidence score.

    Args:
        llm_client: A BaseLLMClient instance (Google, Anthropic, etc.).
        template_loader: Optional PromptTemplateLoader. If not provided,
            a default loader using the ``prompts/`` directory is created.
    """

    def __init__(self, llm_client, template_loader=None):
        self.llm_client = llm_client

        if template_loader is not None:
            self.template_loader = template_loader
        else:
            # Lazy import to avoid circular dependencies; the
            # PromptTemplateLoader lives in the same package.
            try:
                from .prompt_loader import PromptTemplateLoader

                self.template_loader = PromptTemplateLoader()
            except ImportError:
                logger.warning(
                    "PromptTemplateLoader not available; "
                    "template rendering will use fallback prompts"
                )
                self.template_loader = None

    async def generate_table_description(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> Tuple[str, float]:
        """Generate a table description from assembled context.

        Builds a prompt from the table context, calls the LLM, and
        returns the generated text along with a confidence score
        derived from the richness of the context.

        Args:
            context: A ``TableContext`` dataclass with assembled
                graph context for the target table.
            instructions: Optional custom instructions to append
                to the prompt.

        Returns:
            Tuple of (description_text, confidence_score).
        """
        confidence = self._calculate_confidence(context)

        # Build the prompt
        prompt = self._build_table_prompt(context, instructions)
        system_prompt = self._get_system_prompt()

        # Call the LLM
        try:
            description = await self.llm_client.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=512,
                temperature=0.3,
            )
        except Exception as e:
            logger.error(f"LLM call failed for table {context.entity_id}: {e}")
            raise

        # Clean up the response -- strip leading/trailing whitespace
        description = description.strip()

        return description, confidence

    async def generate_column_description(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> Tuple[str, float]:
        """Generate a column description from assembled context.

        Builds a prompt from the column context, calls the LLM, and
        returns the generated text along with a confidence score.

        Args:
            context: A ``ColumnContext`` dataclass with assembled
                graph context for the target column.
            instructions: Optional custom instructions to append
                to the prompt.

        Returns:
            Tuple of (description_text, confidence_score).
        """
        confidence = self._calculate_confidence(context)

        # Build the prompt
        prompt = self._build_column_prompt(context, instructions)
        system_prompt = self._get_system_prompt()

        # Call the LLM
        try:
            description = await self.llm_client.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=256,
                temperature=0.3,
            )
        except Exception as e:
            logger.error(
                f"LLM call failed for column {context.entity_id}: {e}"
            )
            raise

        description = description.strip()

        return description, confidence

    def _calculate_confidence(self, context) -> float:
        """Calculate generation confidence based on available context.

        Confidence scoring:
        - Base: 0.5
        - +0.1 if lineage available (upstream_tables/upstream_columns)
        - +0.1 if glossary terms linked
        - +0.1 if dbt description available
        - +0.1 if usage stats available (TableContext only)
        - +0.1 if quality info available (TableContext only)

        Args:
            context: A ``TableContext`` or ``ColumnContext`` dataclass.

        Returns:
            Confidence score between 0.0 and 1.0.
        """
        confidence = 0.5

        # Check for lineage
        if hasattr(context, "upstream_tables") and context.upstream_tables:
            confidence += 0.1
        elif hasattr(context, "upstream_columns") and context.upstream_columns:
            confidence += 0.1

        # Check for glossary terms
        if hasattr(context, "glossary_terms") and context.glossary_terms:
            confidence += 0.1

        # Check for dbt description
        if hasattr(context, "dbt_description") and context.dbt_description:
            confidence += 0.1

        # Check for usage stats (TableContext only)
        if hasattr(context, "usage_stats") and context.usage_stats:
            confidence += 0.1

        # Check for quality info (TableContext only)
        if hasattr(context, "quality_info") and context.quality_info:
            quality = context.quality_info
            if isinstance(quality, dict) and quality.get("test_count", 0) > 0:
                confidence += 0.1

        return min(confidence, 1.0)

    def _get_system_prompt(self) -> str:
        """Load the system prompt from the template loader or return a default.

        Returns:
            The system prompt string.
        """
        if self.template_loader:
            try:
                return self.template_loader.get_system_prompt()
            except Exception as e:
                logger.warning(
                    f"Failed to load system prompt from template: {e}"
                )

        # Fallback system prompt
        return (
            "You are a data documentation expert. "
            "You generate clear, accurate descriptions for data assets "
            "in a BigQuery data warehouse.\n\n"
            "Guidelines:\n"
            "- Write for data consumers (analysts, engineers, business users)\n"
            "- Focus on WHAT the data represents and WHY it exists\n"
            "- Be concise: 2-4 sentences for tables, 1-2 sentences for columns\n"
            "- Reference business context when available\n"
            "- Do NOT repeat the entity name in the description\n"
            "- Do NOT fabricate information not present in the provided context\n"
            "- For PII columns, note the sensitivity without revealing sample values"
        )

    def _build_table_prompt(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> str:
        """Build the prompt for table description generation.

        Attempts to use the template loader first. Falls back to
        a programmatic prompt if templates are unavailable.

        Args:
            context: A ``TableContext`` dataclass.
            instructions: Optional custom instructions.

        Returns:
            The rendered prompt string.
        """
        if self.template_loader:
            try:
                ctx_dict = self._table_context_to_dict(context)
                if instructions:
                    ctx_dict["instructions"] = instructions
                return self.template_loader.render(
                    "table_description", ctx_dict
                )
            except Exception as e:
                logger.warning(
                    f"Template rendering failed, using fallback: {e}"
                )

        # Fallback programmatic prompt
        return self._build_table_prompt_fallback(context, instructions)

    def _build_column_prompt(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> str:
        """Build the prompt for column description generation.

        Attempts to use the template loader first. Falls back to
        a programmatic prompt if templates are unavailable.

        Args:
            context: A ``ColumnContext`` dataclass.
            instructions: Optional custom instructions.

        Returns:
            The rendered prompt string.
        """
        if self.template_loader:
            try:
                ctx_dict = self._column_context_to_dict(context)
                if instructions:
                    ctx_dict["instructions"] = instructions
                return self.template_loader.render(
                    "column_description", ctx_dict
                )
            except Exception as e:
                logger.warning(
                    f"Template rendering failed, using fallback: {e}"
                )

        return self._build_column_prompt_fallback(context, instructions)

    def _table_context_to_dict(self, context) -> dict:
        """Convert a TableContext dataclass to a dict for template rendering."""
        result = {}
        for field_name in (
            "name",
            "dataset",
            "project",
            "current_description",
            "columns",
            "row_count",
            "size_bytes",
            "created_at",
            "partition_column",
            "partition_type",
            "clustering_columns",
            "upstream_tables",
            "downstream_tables",
            "glossary_terms",
            "dbt_description",
            "dbt_model_name",
            "usage_stats",
            "quality_info",
            "tags",
            "semantic_layer",
            "sample_data",
        ):
            if hasattr(context, field_name):
                result[field_name] = getattr(context, field_name)
        return result

    def _column_context_to_dict(self, context) -> dict:
        """Convert a ColumnContext dataclass to a dict for template rendering."""
        result = {}
        for field_name in (
            "name",
            "full_path",
            "data_type",
            "is_nullable",
            "is_repeated",
            "current_description",
            "table_name",
            "table_entity_id",
            "upstream_columns",
            "foreign_key_refs",
            "glossary_terms",
            "dbt_description",
            "tags",
            "pii_detected",
            "pii_types",
            "sample_values",
            "sibling_descriptions",
        ):
            if hasattr(context, field_name):
                result[field_name] = getattr(context, field_name)
        return result

    def _build_table_prompt_fallback(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> str:
        """Build a table description prompt without templates."""
        lines = ["Generate a description for the following BigQuery table.", ""]
        lines.append(f"## Table")
        lines.append(f"- Name: {context.name}")
        lines.append(f"- Dataset: {context.dataset}")
        lines.append(f"- Project: {context.project}")

        if context.row_count:
            lines.append(f"- Row count: {context.row_count:,}")
        if context.size_bytes:
            lines.append(f"- Size: {context.size_bytes:,} bytes")
        if context.created_at:
            lines.append(f"- Created: {context.created_at}")
        if context.partition_column:
            lines.append(
                f"- Partitioned by: {context.partition_column} "
                f"({context.partition_type})"
            )
        if context.clustering_columns:
            lines.append(
                f"- Clustered by: {', '.join(context.clustering_columns)}"
            )

        if context.columns:
            lines.append(f"")
            lines.append(f"## Columns ({len(context.columns)} total)")
            for col in context.columns:
                col_str = f"- `{col.get('name', '')}` ({col.get('data_type', '')})"
                desc = col.get("description")
                if desc:
                    col_str += f": {desc}"
                lines.append(col_str)

        if context.upstream_tables:
            lines.append("")
            lines.append("## Upstream Sources")
            for t in context.upstream_tables:
                lines.append(
                    f"- {t.get('name', '')} ({t.get('relationship_type', '')})"
                )

        if context.downstream_tables:
            lines.append("")
            lines.append("## Downstream Consumers")
            for t in context.downstream_tables:
                lines.append(
                    f"- {t.get('name', '')} ({t.get('relationship_type', '')})"
                )

        if context.glossary_terms:
            lines.append("")
            lines.append("## Business Glossary Terms")
            for term in context.glossary_terms:
                lines.append(
                    f"- **{term.get('term', '')}**: "
                    f"{term.get('definition', '')}"
                )

        if context.dbt_description:
            lines.append("")
            lines.append("## dbt Model Documentation")
            if context.dbt_model_name:
                lines.append(f"Model: {context.dbt_model_name}")
            lines.append(context.dbt_description)

        if context.usage_stats:
            lines.append("")
            lines.append("## Usage Patterns")
            qc = context.usage_stats.get("query_count")
            if qc:
                lines.append(f"- Query frequency: {qc} queries/day")
            co = context.usage_stats.get("co_queried_tables")
            if co:
                lines.append(f"- Commonly queried with: {', '.join(co)}")

        if context.tags:
            lines.append("")
            lines.append("## Tags")
            for tag in context.tags:
                lines.append(
                    f"- {tag.get('key', '')}: {tag.get('value', '')}"
                )

        if instructions:
            lines.append("")
            lines.append("## Additional Instructions")
            lines.append(instructions)

        lines.append("")
        lines.append("Write a 2-4 sentence description for this table.")

        return "\n".join(lines)

    def _build_column_prompt_fallback(
        self,
        context,
        instructions: Optional[str] = None,
    ) -> str:
        """Build a column description prompt without templates."""
        lines = [
            "Generate a description for the following BigQuery column.",
            "",
        ]
        lines.append("## Column")
        lines.append(f"- Name: {context.name}")
        lines.append(f"- Data type: {context.data_type}")
        lines.append(f"- Table: {context.table_name}")
        lines.append(f"- Nullable: {context.is_nullable}")

        if context.current_description:
            lines.append(
                f"- Current description: {context.current_description}"
            )

        if context.upstream_columns:
            lines.append("")
            lines.append("## Upstream Columns")
            for col in context.upstream_columns:
                lines.append(
                    f"- {col.get('name', '')} "
                    f"(table: {col.get('table', '')}, "
                    f"transformation: {col.get('transformation', 'unknown')})"
                )

        if context.foreign_key_refs:
            lines.append("")
            lines.append("## Foreign Key References")
            for ref in context.foreign_key_refs:
                lines.append(
                    f"- {ref.get('target_column', '')} in "
                    f"{ref.get('target_table', '')}"
                )

        if context.glossary_terms:
            lines.append("")
            lines.append("## Business Glossary Terms")
            for term in context.glossary_terms:
                lines.append(
                    f"- **{term.get('term', '')}**: "
                    f"{term.get('definition', '')}"
                )

        if context.dbt_description:
            lines.append("")
            lines.append("## dbt Column Documentation")
            lines.append(context.dbt_description)

        if context.pii_detected:
            lines.append("")
            lines.append("## PII Information")
            lines.append(
                f"- PII detected, types: {', '.join(context.pii_types)}"
            )

        if context.sample_values:
            lines.append("")
            lines.append("## Sample Values")
            lines.append(", ".join(context.sample_values[:5]))

        if context.sibling_descriptions:
            lines.append("")
            lines.append("## Other Column Descriptions (same table)")
            for sib in context.sibling_descriptions[:5]:
                lines.append(
                    f"- `{sib.get('column_name', '')}`: "
                    f"{sib.get('description', '')}"
                )

        if context.tags:
            lines.append("")
            lines.append("## Tags")
            for tag in context.tags:
                lines.append(
                    f"- {tag.get('key', '')}: {tag.get('value', '')}"
                )

        if instructions:
            lines.append("")
            lines.append("## Additional Instructions")
            lines.append(instructions)

        lines.append("")
        lines.append(
            "Write a 1-2 sentence description for this column."
        )

        return "\n".join(lines)
