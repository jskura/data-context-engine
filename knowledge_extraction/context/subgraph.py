"""
Subgraph extraction and graph triple rendering for context generation.

This module implements Phase C of the Graph-Informed Context Generation:
extracting a relevant subgraph from traversal results and rendering it
as human-readable graph triples for LLM prompts.

The subgraph captures relational structure (joins, column roles, metrics,
lineage) that would otherwise be lost in a flat table listing.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from .models import (
    BusinessConcept,
    ColumnRole,
    JoinPath,
    MetricDefinition,
    TableRecommendation,
)


@dataclass
class SubgraphNode:
    """A node in the context subgraph."""
    id: str
    label: str                          # Display name
    node_type: str                      # table, column, metric
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SubgraphEdge:
    """An edge in the context subgraph."""
    source_id: str
    target_id: str
    edge_type: str                      # JOIN, HAS_COLUMN, COMPUTED_FROM
    label: str                          # Human-readable label
    confidence: float = 1.0
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextSubgraph:
    """A relevant subgraph extracted for context generation."""
    nodes: List[SubgraphNode] = field(default_factory=list)
    edges: List[SubgraphEdge] = field(default_factory=list)
    focus_node_ids: Set[str] = field(default_factory=set)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": [
                {"id": n.id, "label": n.label, "node_type": n.node_type,
                 "properties": n.properties}
                for n in self.nodes
            ],
            "edges": [
                {"source_id": e.source_id, "target_id": e.target_id,
                 "edge_type": e.edge_type, "label": e.label,
                 "confidence": e.confidence, "properties": e.properties}
                for e in self.edges
            ],
            "focus_node_ids": list(self.focus_node_ids),
        }


class SubgraphExtractor:
    """Extracts a relevant subgraph from traversal results."""

    def extract(
        self,
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        metric_definitions: List[MetricDefinition],
        concepts: List[BusinessConcept],
    ) -> ContextSubgraph:
        """
        Build a context subgraph from traversal results.

        Algorithm:
        1. Add table nodes
        2. Add relevant column nodes (is_relevant=True only)
        3. Add HAS_COLUMN edges (table -> relevant columns)
        4. Add JOIN edges from join paths
        5. Add metric nodes
        6. Add COMPUTED_FROM edges (metric -> measure columns)
        """
        nodes: List[SubgraphNode] = []
        edges: List[SubgraphEdge] = []
        node_ids: Set[str] = set()
        focus_ids: Set[str] = set()

        # Concept terms for focus detection (include synonyms)
        concept_terms = set()
        for c in concepts:
            concept_terms.add(c.concept.lower())
            for syn in c.synonyms:
                concept_terms.add(syn.lower())

        # 1. Add table nodes
        for table in tables:
            table_node_id = table.canonical_id
            nodes.append(SubgraphNode(
                id=table_node_id,
                label=table.name,
                node_type="table",
                properties={"relevance_score": table.relevance_score},
            ))
            node_ids.add(table_node_id)

            # Check if table is focus (high relevance or concept match)
            if table.relevance_score >= 0.8:
                focus_ids.add(table_node_id)

            # 2-3. Add relevant column nodes + HAS_COLUMN edges
            for col in table.columns:
                if not col.is_relevant:
                    continue

                col_node_id = col.canonical_id
                col_props: Dict[str, Any] = {
                    "data_type": col.data_type,
                }
                if col.role and col.role != ColumnRole.ATTRIBUTE:
                    col_props["role"] = col.role.value
                if col.measure_agg:
                    col_props["agg"] = col.measure_agg

                nodes.append(SubgraphNode(
                    id=col_node_id,
                    label=col.name,
                    node_type="column",
                    properties=col_props,
                ))
                node_ids.add(col_node_id)

                # HAS_COLUMN edge
                edge_label = col.name
                if col.role and col.role != ColumnRole.ATTRIBUTE:
                    if col.role == ColumnRole.MEASURE and col.measure_agg:
                        edge_label = f"{col.name} [{col.role.value.upper()}: {col.measure_agg.upper()}]"
                    else:
                        edge_label = f"{col.name} [{col.role.value.upper()}]"

                edges.append(SubgraphEdge(
                    source_id=table_node_id,
                    target_id=col_node_id,
                    edge_type="HAS_COLUMN",
                    label=edge_label,
                ))

        # 4. Add JOIN edges from join paths
        for jp in join_paths:
            if len(jp.tables) < 2:
                continue
            source_table = jp.tables[0]
            target_table = jp.tables[1]

            # Build join label from conditions
            cond_labels = []
            for cond in jp.conditions:
                left = cond.left_column_name or cond.left_column.split(".")[-1]
                right = cond.right_column_name or cond.right_column.split(".")[-1]
                cond_labels.append(f"{left} = {right}")

            join_label = ", ".join(cond_labels) if cond_labels else "?"

            edges.append(SubgraphEdge(
                source_id=source_table,
                target_id=target_table,
                edge_type="JOIN",
                label=join_label,
                confidence=jp.path_confidence,
            ))

        # 5-6. Add metric nodes + COMPUTED_FROM edges
        for metric in metric_definitions:
            metric_node_id = metric.id
            nodes.append(SubgraphNode(
                id=metric_node_id,
                label=metric.name,
                node_type="metric",
                properties={
                    "metric_type": metric.metric_type,
                    "description": metric.description,
                },
            ))
            node_ids.add(metric_node_id)

            # COMPUTED_FROM edges to measure columns
            for measure in metric.measures:
                target_id = measure.column_id or measure.id
                target_label = measure.expr
                if measure.semantic_model:
                    target_label = f"{measure.semantic_model}.{measure.expr}"

                # Ensure the target node exists (add if not)
                if target_id not in node_ids:
                    nodes.append(SubgraphNode(
                        id=target_id,
                        label=measure.expr,
                        node_type="column",
                        properties={
                            "agg": measure.agg,
                            "semantic_model": measure.semantic_model,
                        },
                    ))
                    node_ids.add(target_id)

                edges.append(SubgraphEdge(
                    source_id=metric_node_id,
                    target_id=target_id,
                    edge_type="COMPUTED_FROM",
                    label=f"{target_label} [{measure.agg.upper()}]" if measure.agg else target_label,
                ))

        return ContextSubgraph(
            nodes=nodes,
            edges=edges,
            focus_node_ids=focus_ids,
        )

    def render_triples(self, subgraph: ContextSubgraph) -> str:
        """Render subgraph as graph triples for LLM prompt."""
        if not subgraph.edges:
            return ""

        lines: List[str] = []
        node_lookup = {n.id: n for n in subgraph.nodes}

        # Group edges by source for readability
        edges_by_source: Dict[str, List[SubgraphEdge]] = defaultdict(list)
        for edge in subgraph.edges:
            edges_by_source[edge.source_id].append(edge)

        for source_id in sorted(edges_by_source.keys()):
            source = node_lookup.get(source_id)
            if not source:
                continue

            for edge in edges_by_source[source_id]:
                target = node_lookup.get(edge.target_id)
                if not target:
                    continue

                source_label = self._format_node(source)
                target_label = self._format_node(target)
                edge_label = self._format_edge(edge)

                lines.append(f"{source_label} --[{edge_label}]--> {target_label}")

        return "\n".join(lines)

    @staticmethod
    def _format_node(node: SubgraphNode) -> str:
        """Format a node for triple rendering."""
        if node.node_type == "metric":
            return f"{node.label} (metric)"
        if node.node_type == "column":
            role = node.properties.get("role")
            agg = node.properties.get("agg")
            if role and agg:
                return f"{node.label} [{role.upper()}: {agg.upper()}]"
            elif role:
                return f"{node.label} [{role.upper()}]"
            elif agg:
                return f"{node.label} [{agg.upper()}]"
            return node.label
        # table or other
        return node.label

    @staticmethod
    def _format_edge(edge: SubgraphEdge) -> str:
        """Format an edge for triple rendering."""
        if edge.edge_type == "JOIN":
            return f"JOIN: {edge.label}"
        if edge.edge_type == "COMPUTED_FROM":
            return "COMPUTED_FROM"
        if edge.edge_type == "DEPENDS_ON":
            return "DEPENDS_ON"
        # HAS_COLUMN, etc.
        return edge.edge_type
