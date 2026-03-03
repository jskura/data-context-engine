"""
Context Builder — the core pipeline that translates knowledge graph
metadata into Google CA API structured context format.

Pipeline steps:
1. Discover tables from graph matching BQ project/datasets
2. Enrich each table with column descriptions, tags, synonyms
3. Resolve glossary terms (definitions, synonyms)
4. Map relationships (join paths) to YAML
5. Inject example question/SQL pairs
6. Apply optional role-based filtering
7. Assemble into CA API Context object
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from ..clients.graph_client import GraphAPIClient
from . import table_enricher, glossary_resolver, relationship_mapper, example_query_provider, role_filter

logger = logging.getLogger(__name__)


@dataclass
class ContextSnapshot:
    """A snapshot of assembled context, suitable for inspection/diff."""
    tables: list[dict] = field(default_factory=list)
    glossary: list[dict] = field(default_factory=list)
    relationships: list[dict] = field(default_factory=list)
    example_queries: list[dict] = field(default_factory=list)
    system_instruction: str = ""
    role: Optional[str] = None
    stats: dict = field(default_factory=dict)


class ContextBuilder:
    """Assembles CA API structured context from the knowledge graph."""

    def __init__(
        self,
        graph_client: GraphAPIClient,
        bq_project: str,
        bq_datasets: list[str],
    ):
        self.graph = graph_client
        self.bq_project = bq_project
        self.bq_datasets = bq_datasets

    async def build_snapshot(
        self,
        role: Optional[str] = None,
        include_glossary: bool = True,
        include_relationships: bool = True,
        include_example_queries: bool = True,
        max_tables: int = 50,
    ) -> ContextSnapshot:
        """
        Build a ContextSnapshot by querying the knowledge graph.

        This is the raw metadata; call build_ca_context() to convert
        it into a geminidataanalytics.Context object.
        """
        # Step 1: Discover tables
        tables = await table_enricher.discover_tables(
            self.graph, self.bq_project, self.bq_datasets, max_tables
        )
        logger.info("Discovered %d tables from graph", len(tables))

        # Step 2: Enrich with columns
        enriched = await table_enricher.enrich_tables(self.graph, tables)
        logger.info("Enriched %d tables with column metadata", len(enriched))

        # Step 3: Glossary
        glossary = []
        if include_glossary:
            glossary = await glossary_resolver.resolve_all(self.graph)
            logger.info("Resolved %d glossary terms", len(glossary))

        # Step 4: Relationships
        rels = []
        if include_relationships:
            table_ids = [t["entity_id"] for t in enriched if "entity_id" in t]
            rels = await relationship_mapper.map_relationships(self.graph, table_ids)
            logger.info("Mapped %d relationships", len(rels))

        # Step 5: Example queries
        examples = []
        if include_example_queries:
            examples = example_query_provider.get_example_queries(self.bq_project)

        # Step 6: Role filter
        if role:
            enriched = role_filter.filter_for_role(enriched, role)

        # Step 7: Build system instruction YAML
        sys_instr = _build_system_instruction(enriched, glossary, rels, role)

        snapshot = ContextSnapshot(
            tables=enriched,
            glossary=glossary,
            relationships=rels,
            example_queries=examples,
            system_instruction=sys_instr,
            role=role,
            stats={
                "table_count": len(enriched),
                "column_count": sum(len(t.get("columns", [])) for t in enriched),
                "glossary_term_count": len(glossary),
                "relationship_count": len(rels),
                "example_query_count": len(examples),
            },
        )
        return snapshot

    def build_ca_context(self, snapshot: ContextSnapshot):
        """
        Convert a ContextSnapshot into a geminidataanalytics.Context object.

        Returns None if the SDK is not available.
        """
        try:
            from google.cloud import geminidataanalytics  # type: ignore[import-untyped]
        except ImportError:
            logger.error("google-cloud-geminidataanalytics not installed")
            return None

        # Build table references with structured context
        table_refs = []
        for table in snapshot.tables:
            dataset_id = table.get("dataset_id", "")
            if not dataset_id:
                logger.debug("Skipping table with empty dataset_id: %s", table.get("name", ""))
                continue

            ref = geminidataanalytics.BigQueryTableReference()
            ref.project_id = table.get("project_id", self.bq_project)
            ref.dataset_id = dataset_id
            ref.table_id = table.get("table_id", table.get("name", ""))

            schema = geminidataanalytics.Schema()
            schema.description = table.get("description", "")
            if table.get("synonyms"):
                schema.synonyms = table["synonyms"]
            if table.get("tags"):
                schema.tags = table["tags"]

            # Column-level fields
            fields = []
            for col in table.get("columns", []):
                f = geminidataanalytics.Field(
                    name=col.get("name", ""),
                    description=col.get("description", ""),
                )
                if col.get("synonyms"):
                    f.synonyms = col["synonyms"]
                if col.get("tags"):
                    f.tags = col["tags"]
                fields.append(f)
            if fields:
                schema.fields = fields

            ref.schema = schema
            table_refs.append(ref)

        datasource_refs = geminidataanalytics.DatasourceReferences(
            bq=geminidataanalytics.BigQueryTableReferences(
                table_references=table_refs
            )
        )

        # Build example queries
        example_objs = []
        for eq in snapshot.example_queries:
            example_objs.append(
                geminidataanalytics.ExampleQuery(
                    natural_language_question=eq["question"],
                    sql_query=eq["sql"],
                )
            )

        context = geminidataanalytics.Context(
            system_instruction=snapshot.system_instruction,
            datasource_references=datasource_refs,
            options=geminidataanalytics.ConversationOptions(
                analysis=geminidataanalytics.AnalysisOptions(
                    python=geminidataanalytics.AnalysisOptions.Python(enabled=False)
                )
            ),
        )

        if example_objs:
            context.example_queries = example_objs

        return context

    async def build_inline_context(
        self,
        question: str,
        role: Optional[str] = None,
    ) -> "tuple":
        """
        Build dynamic inline context for a specific question.

        Uses the Graph API's full context assembly pipeline with
        component projection for physical-layer tables and grounded
        glossary terms. Falls back to a full snapshot if no tables found.

        Returns:
            Tuple of (ca_context_proto, ContextSnapshot). The snapshot
            is JSON-serializable and can be surfaced to callers for
            inspection/display.
        """
        components = {
            "tables": {"layer": "physical"},
            "glossary": {"grounded": True},
        }
        response = await self.graph.generate_context(
            question=question, user_role=role, components=components,
        )
        projected = response.get("projected")

        # Read tables from projected section (physical, FQN-decomposed)
        tables = []
        if projected and projected.get("tables"):
            for pt in projected["tables"]:
                columns = []
                for col in pt.get("columns", []):
                    columns.append({
                        "name": col.get("name", ""),
                        "description": col.get("description", ""),
                    })
                tables.append({
                    "project_id": pt.get("project_id", self.bq_project),
                    "dataset_id": pt.get("dataset_id", ""),
                    "table_id": pt.get("table_id", pt.get("name", "")),
                    "name": pt.get("table_id", pt.get("name", "")),
                    "description": pt.get("description", ""),
                    "columns": columns,
                    "tags": pt.get("tags", []),
                    "synonyms": [],
                })

        # Read glossary from projected section (pre-filtered to grounded)
        glossary = []
        if projected and projected.get("glossary"):
            for mapping in projected["glossary"]:
                gt = mapping.get("glossary_term", {})
                if gt:
                    glossary.append({
                        "term": gt.get("term_name", ""),
                        "definition": gt.get("definition", ""),
                        "synonyms": [],
                    })

        # Fallback: if no tables found, build a full snapshot
        if not tables:
            logger.warning("No tables from projection; falling back to full snapshot")
            snapshot = await self.build_snapshot(role=role)
            return self.build_ca_context(snapshot), snapshot

        examples = example_query_provider.get_example_queries(self.bq_project)

        snapshot = ContextSnapshot(
            tables=tables,
            glossary=glossary,
            relationships=[],
            example_queries=examples,
            system_instruction=_build_system_instruction(tables, glossary, [], role),
            role=role,
            stats={
                "table_count": len(tables),
                "column_count": sum(len(t.get("columns", [])) for t in tables),
                "glossary_term_count": len(glossary),
                "relationship_count": 0,
                "example_query_count": len(examples),
            },
        )
        return self.build_ca_context(snapshot), snapshot


def _build_system_instruction(
    tables: list[dict],
    glossary: list[dict],
    relationships: list[dict],
    role: Optional[str] = None,
) -> str:
    """Build the YAML-formatted system instruction string."""
    lines = []

    # Agent persona
    role_desc = f" specializing in {role.lower()} analytics" if role else ""
    lines.append(f"system_instruction: >-")
    lines.append(f"  You are a data analyst{role_desc} for a SaaS analytics platform.")
    lines.append(f"  Answer questions about revenue, churn, customers, and usage metrics.")
    lines.append(f"  Always show your reasoning. Use precise column names.")
    lines.append("")

    # Relationships
    if relationships:
        lines.append("relationships:")
        for rel in relationships:
            lines.append("  - relationship:")
            lines.append(f"      - name: {rel.get('name', '')}")
            lines.append(f"      - description: >-")
            lines.append(f"          {rel.get('description', '')}")
            if rel.get("relationship_type"):
                lines.append(f"      - relationship_type: {rel['relationship_type']}")
            if rel.get("join_type"):
                lines.append(f"      - join_type: {rel['join_type']}")
            if rel.get("left_table"):
                lines.append(f"      - left_table: {rel['left_table']}")
            if rel.get("right_table"):
                lines.append(f"      - right_table: {rel['right_table']}")
            if rel.get("left_column") and rel.get("right_column"):
                lines.append(f"      - relationship_columns:")
                lines.append(f"          - left_column: {rel['left_column']}")
                lines.append(f"          - right_column: {rel['right_column']}")
        lines.append("")

    # Glossary
    if glossary:
        lines.append("glossaries:")
        for term in glossary:
            lines.append("  - glossary:")
            lines.append(f"      - term: {term.get('term', '')}")
            lines.append(f"      - description: {term.get('definition', '')}")
            syns = term.get("synonyms", [])
            if syns:
                lines.append(f"      - synonyms: '{', '.join(syns)}'")
        lines.append("")

    # Additional descriptions
    lines.append("additional_descriptions:")
    lines.append("  - text: All data pertains to a SaaS analytics demo platform.")
    if role:
        lines.append(f"  - text: Prioritize {role.lower()}-relevant metrics and tables.")

    return "\n".join(lines)
