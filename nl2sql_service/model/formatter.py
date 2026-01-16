"""
Response Formatter - Format graph results as conversational responses (Phase 19)

Formats graph traversal results into natural language with:
- Concise bullet points
- Source citations
- Technical details (expandable)
- Follow-up suggestions

Design Principles:
- Concise bullets: Minimal prose, structured lists
- Always cite: Every fact links back to source (dbt), (glossary), etc.
- Always suggest 2-3: Follow-up questions after every answer
- Professional concise: Direct, factual, minimal personality
"""

import logging
from typing import List, Dict, Any, Optional

from .models import (
    ModelIntent,
    ModelMessageType,
    EntityType,
    EntityDetails,
    GraphResult,
    LineageResult,
    LineageStep,
    ComparisonResult,
    GraphStatsResult,
    CategorizedPath,
    Citation,
    ParsedIntent,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Suggestion Templates
# =============================================================================

FOLLOW_UP_TEMPLATES = {
    ModelIntent.SCHEMA_DISCOVERY: [
        "Show lineage for {entity}",
        "What joins to {entity}?",
        "Who owns {entity}?",
    ],
    ModelIntent.LINEAGE_QUERY: [
        "What else depends on {entity}?",
        "Show the downstream consumers",
        "What transformations happen at each step?",
    ],
    ModelIntent.RELATIONSHIP_QUERY: [
        "Show the lineage for {entity}",
        "Compare {entity} with a related table",
        "What columns are in {entity}?",
    ],
    ModelIntent.COMPARISON: [
        "Show lineage for both tables",
        "What joins these tables?",
        "Which one should I use for {purpose}?",
    ],
    ModelIntent.IMPACT_ANALYSIS: [
        "Who owns the affected tables?",
        "Show the full dependency graph",
        "What's the data flow to these dependents?",
    ],
    ModelIntent.DEFINITION_LOOKUP: [
        "Where is {term} calculated?",
        "Show tables using {term}",
        "What's the difference from {related_term}?",
    ],
    ModelIntent.GRAPH_STATS: [
        "Show the most connected tables",
        "Which tables have missing documentation?",
        "What tables don't have owners?",
    ],
    ModelIntent.NEGATION: [
        "Who should own these tables?",
        "Show me the orphan tables",
        "What's the coverage by dataset?",
    ],
}


# =============================================================================
# Popular Questions by Entity Type
# =============================================================================

POPULAR_QUESTIONS_BY_TYPE = {
    EntityType.TABLE: [
        "How does this table get populated?",
        "What joins to this table?",
        "Who owns this table?",
    ],
    EntityType.COLUMN: [
        "What table is this column in?",
        "Where is this column used?",
        "What does this column mean?",
    ],
    EntityType.GLOSSARY_TERM: [
        "Where is this term used?",
        "What tables implement this term?",
        "Show related terms",
    ],
}


# =============================================================================
# Response Formatter Class
# =============================================================================

class ResponseFormatter:
    """
    Format graph results into natural language responses.

    Handles:
    - Entity lists with bullet points
    - Lineage paths with transformation details
    - Comparisons with diff highlighting
    - Statistics with coverage metrics
    - Citations and follow-up suggestions
    """

    def __init__(self):
        self._logger = logger

    def format_response(
        self,
        intent: ParsedIntent,
        graph_result: GraphResult,
        user_role: Optional[str] = None
    ) -> tuple[str, str, List[str], List[str]]:
        """
        Format a complete response.

        Args:
            intent: The parsed intent
            graph_result: The graph traversal result
            user_role: Optional user role for adaptation

        Returns:
            Tuple of (content, technical_details, suggestions, related_insights)
        """
        # Route to specific formatter based on intent
        formatters = {
            ModelIntent.SCHEMA_DISCOVERY: self._format_schema_discovery,
            ModelIntent.LINEAGE_QUERY: self._format_lineage,
            ModelIntent.RELATIONSHIP_QUERY: self._format_relationships,
            ModelIntent.COMPARISON: self._format_comparison,
            ModelIntent.PATH_FINDING: self._format_paths,
            ModelIntent.IMPACT_ANALYSIS: self._format_impact,
            ModelIntent.DEFINITION_LOOKUP: self._format_definition,
            ModelIntent.GRAPH_STATS: self._format_stats,
            ModelIntent.NEGATION: self._format_negation,
            ModelIntent.COLUMN_CONTEXT: self._format_column_context,
            ModelIntent.OWNER_LOOKUP: self._format_owner,
        }

        formatter = formatters.get(intent.intent, self._format_generic)
        content, technical = formatter(graph_result, intent)

        # Add freshness warnings if data is stale
        freshness_warning = self._check_freshness(graph_result.entities)
        if freshness_warning:
            content = content + f"\n\n⚠️ {freshness_warning}"
            # Also set on graph_result for API consumers
            graph_result.freshness_warning = freshness_warning

        # Generate suggestions
        suggestions = self._generate_suggestions(intent, graph_result)

        # Generate related insights
        related = self._generate_related_insights(graph_result)

        return content, technical, suggestions, related

    # =========================================================================
    # Intent-Specific Formatters
    # =========================================================================

    def _format_schema_discovery(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format schema discovery results."""
        if not result.entities:
            return self._format_not_found(intent), ""

        # Group by type
        by_type: Dict[EntityType, List[EntityDetails]] = {}
        for entity in result.entities:
            by_type.setdefault(entity.type, []).append(entity)

        # Build content with concise bullets
        lines = [f"Found {result.entity_count} matching entities:"]
        lines.append("")

        for entity_type, entities in by_type.items():
            type_label = entity_type.value.replace("_", " ").title() + "s"
            lines.append(f"**{type_label}** ({len(entities)}):")

            for entity in entities[:10]:  # Show max 10 per type
                citation = self._format_citation(entity.citations)
                desc = f" - {entity.description[:50]}..." if entity.description else ""
                lines.append(f"- `{entity.name}`{desc} {citation}")

            if len(entities) > 10:
                lines.append(f"  ... and {len(entities) - 10} more")
            lines.append("")

        # Pagination info
        if result.has_more:
            lines.append(f"_Showing {len(result.entities)} of {result.total_count}. Ask to see more._")

        content = "\n".join(lines)

        # Technical details
        technical_lines = ["### Entity Details"]
        for entity in result.entities[:5]:
            technical_lines.append(f"\n**{entity.name}**")
            technical_lines.append(f"- ID: `{entity.id}`")
            if entity.database:
                technical_lines.append(f"- Database: {entity.database}")
            if entity.dataset:
                technical_lines.append(f"- Dataset: {entity.dataset}")
            if entity.owner:
                technical_lines.append(f"- Owner: {entity.owner}")
            if entity.tags:
                technical_lines.append(f"- Tags: {', '.join(entity.tags)}")

        technical = "\n".join(technical_lines)

        return content, technical

    def _format_lineage(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format lineage results."""
        lineage = result.lineage
        if not lineage or not lineage.steps:
            return self._format_not_found(intent), ""

        lines = [f"Lineage for `{lineage.target_entity}` ({lineage.direction}):"]
        lines.append("")

        # Build path visualization in text
        prev_step = None
        for i, step in enumerate(lineage.steps):
            indent = "  " * min(i, 5)
            citation = f"({step.source})" if step.source else ""

            if prev_step and step.relationship_type:
                arrow = "↓" if lineage.direction == "downstream" else "↑"
                rel_label = step.relationship_type.replace("_", " ").lower()
                lines.append(f"{indent}{arrow} {rel_label}")

            lines.append(f"{indent}**{step.entity_name}** {citation}")
            prev_step = step

        lines.append("")

        # Cycle warning
        if lineage.has_cycle:
            lines.append(f"⚠️ **Circular dependency detected** in: {', '.join(lineage.cycle_entities)}")
            lines.append("")

        # Freshness
        if result.freshness_warning:
            lines.append(f"_Note: {result.freshness_warning}_")

        content = "\n".join(lines)

        # Technical details with transformation logic
        technical_lines = ["### Transformation Details"]
        for step in lineage.steps:
            if step.transformation_logic:
                technical_lines.append(f"\n**{step.entity_name}**")
                technical_lines.append(f"```sql\n{step.transformation_logic}\n```")

        technical = "\n".join(technical_lines)

        return content, technical

    def _format_relationships(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format relationship query results."""
        if not result.entities:
            return self._format_not_found(intent), ""

        entity_name = intent.entities[0].name if intent.entities else "entity"

        lines = [f"Relationships for `{entity_name}`:"]
        lines.append("")

        # Group by relationship type
        # Note: For now we show entities, real impl would have relationship info
        for entity in result.entities[:20]:
            citation = self._format_citation(entity.citations)
            lines.append(f"- `{entity.name}` {citation}")

        if len(result.entities) > 20:
            lines.append(f"... and {len(result.entities) - 20} more")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_comparison(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format comparison results."""
        comparison = result.comparison
        if not comparison:
            return "Could not compare the specified entities.", ""

        lines = [f"Comparison: `{comparison.entity_a.name}` vs `{comparison.entity_b.name}`"]
        lines.append("")

        # Differences table
        if comparison.differences:
            lines.append("| Aspect | " + comparison.entity_a.name + " | " + comparison.entity_b.name + " |")
            lines.append("|--------|-------|-------|")
            for diff in comparison.differences[:10]:
                lines.append(f"| {diff['aspect']} | {diff['a_value']} | {diff['b_value']} |")
            lines.append("")

        # Similarities
        if comparison.similarities:
            lines.append("**Similarities:**")
            for sim in comparison.similarities[:5]:
                lines.append(f"- {sim}")
            lines.append("")

        # Summary
        if comparison.summary:
            lines.append(f"**Summary:** {comparison.summary}")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_paths(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format path finding results."""
        paths = result.paths
        if not paths:
            return "No paths found between the specified entities.", ""

        source = intent.compare_entity_a or "source"
        target = intent.compare_entity_b or "target"

        lines = [f"Paths between `{source}` and `{target}`:"]
        lines.append("")

        # Group by type
        by_type: Dict[str, List[CategorizedPath]] = {}
        for path in paths:
            by_type.setdefault(path.path_type, []).append(path)

        for path_type, type_paths in by_type.items():
            type_label = path_type.replace("_", " ").title()
            lines.append(f"**{type_label}:**")
            for path in type_paths:
                path_str = " → ".join(path.steps)
                rec = " ✓ Recommended" if path.recommended else ""
                lines.append(f"- {path_str} (confidence: {path.confidence:.0%}){rec}")
            lines.append("")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_impact(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """
        Format impact analysis results with governance info.

        Per TDD Section 4.5:
        - Show downstream dependency tree
        - Include governance tags (PII, retention, compliance)
        - Show HIGH IMPACT warning for widely-referenced assets
        - Show ownership information
        """
        if not result.entities:
            return "No downstream dependencies found.", ""

        entity_name = intent.entities[0].name if intent.entities else "entity"

        # Separate source entity from dependents
        # First entity is the source, rest are dependents
        source_entity = result.entities[0] if result.entities else None
        dependents = result.entities[1:] if len(result.entities) > 1 else []

        # Count by type
        by_type: Dict[EntityType, int] = {}
        for entity in dependents:
            by_type[entity.type] = by_type.get(entity.type, 0) + 1

        # Count governance-related items
        pii_entities = [e for e in dependents if "PII" in e.tags]
        sensitive_entities = [e for e in dependents
                             if any(t.lower() in ["sensitive", "confidential"] for t in e.tags)]
        entities_with_owners = [e for e in dependents if e.owner]

        # Get unique owners affected
        owners = set(e.owner for e in entities_with_owners if e.owner)

        lines = [f"Impact analysis for `{entity_name}`:"]
        lines.append("")

        # HIGH IMPACT warning per TDD
        dependent_count = len(dependents)
        if dependent_count >= 10:
            lines.append(f"⚠️ **HIGH IMPACT**: This asset is referenced by {dependent_count} downstream assets.")
            lines.append("")
        elif dependent_count >= 5:
            lines.append(f"⚠️ **MEDIUM IMPACT**: {dependent_count} downstream assets would be affected.")
            lines.append("")

        # Show source entity tags if any
        if source_entity and source_entity.tags:
            lines.append(f"**Source governance tags:** {', '.join(source_entity.tags)}")
            lines.append("")

        lines.append(f"**{dependent_count} downstream dependents would be affected:**")
        lines.append("")

        # Summary by type
        for entity_type, count in by_type.items():
            type_name = entity_type.value.title() if hasattr(entity_type, 'value') else str(entity_type).title()
            lines.append(f"- {type_name}s: {count}")
        lines.append("")

        # Governance summary - PER TDD: "Governance tags (PII, retention, compliance)"
        if pii_entities or sensitive_entities or owners:
            lines.append("**Governance impact:**")
            if pii_entities:
                lines.append(f"- ⚠️ **{len(pii_entities)}** entities contain **PII** data")
            if sensitive_entities:
                lines.append(f"- ⚠️ **{len(sensitive_entities)}** entities marked **sensitive/confidential**")
            if owners:
                lines.append(f"- {len(owners)} team(s) affected: {', '.join(sorted(owners))}")
            lines.append("")

        # List dependents with governance info
        lines.append("**Dependents:**")
        for entity in dependents[:15]:
            citation = self._format_citation(entity.citations)
            owner = f" (owner: {entity.owner})" if entity.owner else ""

            # Show governance tags inline
            gov_tags = ""
            if entity.tags:
                important_tags = [t for t in entity.tags
                                  if t.upper() in ["PII", "SENSITIVE", "CONFIDENTIAL", "GDPR", "SOX"]]
                if important_tags:
                    gov_tags = f" [{', '.join(important_tags)}]"

            lines.append(f"- `{entity.name}`{owner}{gov_tags} {citation}")

        if len(dependents) > 15:
            lines.append(f"... and {len(dependents) - 15} more")

        content = "\n".join(lines)

        # Technical details
        technical_lines = []
        if pii_entities:
            technical_lines.append("**PII-containing entities:**")
            for e in pii_entities[:10]:
                technical_lines.append(f"- {e.name}: {', '.join(e.tags)}")
        if sensitive_entities:
            technical_lines.append("")
            technical_lines.append("**Sensitive entities:**")
            for e in sensitive_entities[:10]:
                technical_lines.append(f"- {e.name}: {', '.join(e.tags)}")

        technical = "\n".join(technical_lines) if technical_lines else ""

        return content, technical

    def _format_definition(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format definition lookup results."""
        if not result.entities:
            return self._format_not_found(intent), ""

        entity = result.entities[0]
        lines = [f"**{entity.name}**"]
        lines.append("")

        if entity.description:
            lines.append(entity.description)
            lines.append("")

        # Add citation
        for citation in entity.citations:
            lines.append(f"_Source: {citation.source}_")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_stats(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format graph statistics."""
        stats = result.stats
        if not stats:
            return "Could not retrieve graph statistics.", ""

        lines = ["**Knowledge Graph Statistics:**"]
        lines.append("")
        lines.append(f"- Tables: {stats.total_tables:,}")
        lines.append(f"- Columns: {stats.total_columns:,}")
        lines.append(f"- Relationships: {stats.total_relationships:,}")
        lines.append(f"- Avg edges per table: {stats.avg_edges_per_node:.1f}")
        lines.append(f"- Orphan tables: {stats.orphan_nodes}")
        lines.append("")

        lines.append("**Coverage:**")
        lines.append(f"- With descriptions: {stats.with_descriptions:.0%}")
        lines.append(f"- With owners: {stats.with_owners:.0%}")
        lines.append("")

        if stats.most_connected:
            lines.append("**Most Connected Tables:**")
            for item in stats.most_connected[:5]:
                lines.append(f"- `{item['name']}` ({item['edge_count']} edges)")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_negation(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format negation query results (entities WITHOUT something)."""
        if not result.entities:
            return "All entities have the specified property.", ""

        target = intent.negation_target or "the property"
        lines = [f"Entities without {target} ({result.entity_count} found):"]
        lines.append("")

        for entity in result.entities[:20]:
            citation = self._format_citation(entity.citations)
            lines.append(f"- `{entity.name}` {citation}")

        if len(result.entities) > 20:
            lines.append(f"... and {len(result.entities) - 20} more")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_column_context(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format full column context."""
        if not result.entities:
            return self._format_not_found(intent), ""

        entity = result.entities[0]
        lines = [f"**Column: {entity.name}**"]
        lines.append("")

        if entity.parent_table:
            lines.append(f"- Table: `{entity.parent_table}`")
        if entity.data_type:
            lines.append(f"- Type: {entity.data_type}")
        if entity.description:
            lines.append(f"- Description: {entity.description}")
        if entity.sample_values:
            lines.append(f"- Sample values: {', '.join(entity.sample_values[:5])}")
        lines.append("")

        # Citations
        for citation in entity.citations:
            lines.append(f"_Source: {citation.source}_")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_owner(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Format owner lookup results."""
        if not result.entities:
            return "No ownership information found.", ""

        entity = result.entities[0]
        lines = []

        if entity.owner:
            lines.append(f"**Owner:** {entity.owner}")
        else:
            lines.append("_No owner assigned_")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_generic(
        self,
        result: GraphResult,
        intent: ParsedIntent
    ) -> tuple[str, str]:
        """Generic formatter for unhandled intents."""
        if not result.entities:
            return self._format_not_found(intent), ""

        lines = [f"Found {result.entity_count} results:"]
        lines.append("")

        for entity in result.entities[:20]:
            citation = self._format_citation(entity.citations)
            lines.append(f"- `{entity.name}` {citation}")

        content = "\n".join(lines)
        technical = ""

        return content, technical

    def _format_not_found(self, intent: ParsedIntent) -> str:
        """Format not found message."""
        if intent.entities:
            names = ", ".join(e.name for e in intent.entities[:3])
            return f"I couldn't find `{names}` in the knowledge graph."
        return "I couldn't find any matching entities in the knowledge graph."

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _format_citation(self, citations: List[Citation]) -> str:
        """Format citations inline."""
        if not citations:
            return ""
        sources = [c.source for c in citations[:2]]
        return f"({', '.join(sources)})"

    def _generate_suggestions(
        self,
        intent: ParsedIntent,
        result: GraphResult
    ) -> List[str]:
        """Generate 2-3 follow-up suggestions."""
        templates = FOLLOW_UP_TEMPLATES.get(intent.intent, [])

        # Get entity name for templates
        entity_name = ""
        if result.entities:
            entity_name = result.entities[0].name
        elif intent.entities:
            entity_name = intent.entities[0].name

        suggestions = []
        for template in templates[:3]:
            try:
                suggestion = template.format(
                    entity=entity_name,
                    term=entity_name,
                    related_term="related term",
                    purpose="analysis"
                )
                suggestions.append(suggestion)
            except KeyError:
                suggestions.append(template)

        return suggestions[:3]  # Always max 3

    def _check_freshness(self, entities: List[EntityDetails]) -> Optional[str]:
        """
        Check entity freshness and return warning if stale.

        Per TDD: "raw_salesforce.accounts was last extracted 6 hours ago."

        Args:
            entities: List of entities to check

        Returns:
            Warning string if any entity is stale (>24h), None otherwise
        """
        from datetime import datetime, timezone

        if not entities:
            return None

        stale_entities = []
        STALE_THRESHOLD_HOURS = 24  # Warn if older than 24 hours

        for entity in entities:
            if not entity.last_extracted:
                continue

            # Parse the timestamp
            try:
                if isinstance(entity.last_extracted, datetime):
                    extracted_at = entity.last_extracted
                elif isinstance(entity.last_extracted, str):
                    # Handle ISO format string
                    extracted_at = datetime.fromisoformat(
                        entity.last_extracted.replace('Z', '+00:00')
                    )
                else:
                    continue

                # Make timezone-aware for comparison
                if extracted_at.tzinfo is None:
                    extracted_at = extracted_at.replace(tzinfo=timezone.utc)

                now = datetime.now(timezone.utc)
                hours_ago = (now - extracted_at).total_seconds() / 3600

                if hours_ago > STALE_THRESHOLD_HOURS:
                    stale_entities.append((entity.name, hours_ago))

            except (ValueError, TypeError) as e:
                self._logger.debug(f"Could not parse timestamp for {entity.name}: {e}")
                continue

        if not stale_entities:
            return None

        # Build warning message
        if len(stale_entities) == 1:
            name, hours = stale_entities[0]
            if hours >= 48:
                days = int(hours / 24)
                return f"`{name}` was last extracted {days} days ago."
            else:
                return f"`{name}` was last extracted {int(hours)} hours ago."
        else:
            # Multiple stale entities
            oldest = max(stale_entities, key=lambda x: x[1])
            name, hours = oldest
            if hours >= 48:
                days = int(hours / 24)
                return f"{len(stale_entities)} entities have stale metadata. Oldest: `{name}` ({days} days ago)."
            else:
                return f"{len(stale_entities)} entities have stale metadata. Oldest: `{name}` ({int(hours)}h ago)."

    def _generate_related_insights(self, result: GraphResult) -> List[str]:
        """Generate related insights (shown at end of response)."""
        insights = []

        # Freshness warning
        if result.freshness_warning:
            insights.append(f"Note: {result.freshness_warning}")

        # Truncation warning
        if result.visualization and result.visualization.truncated:
            insights.append(
                f"Graph visualization was simplified ({result.visualization.full_count} nodes total)"
            )

        return insights
