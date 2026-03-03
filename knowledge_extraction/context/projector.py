"""
Component projector for context packages.

Post-processes a ContextPackage dict to produce a `projected` section
based on the consumer's ComponentSelection. The original context_package
is never modified.

The projector is stateless — instantiated per-request with an optional
Neo4j storage for SAME_AS resolution queries.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .projection_models import ComponentSelection

logger = logging.getLogger(__name__)

# BigQuery canonical_id prefix
_BQ_PREFIX = "bigquery:"

# FQN regex: bigquery:project.dataset.table
_FQN_RE = re.compile(
    r"^bigquery:(?P<project>[^.]+)\.(?P<dataset>[^.]+)\.(?P<table>.+)$"
)


class ComponentProjector:
    """
    Projects a context package dict into consumer-specific components.

    Args:
        storage: Optional Neo4jAdapter for SAME_AS resolution queries.
                 When None, only direct bigquery: IDs are kept (no resolution).
    """

    def __init__(self, storage: Optional[Any] = None):
        self._storage = storage

    def project(
        self,
        context_package: Dict[str, Any],
        components: ComponentSelection,
    ) -> Dict[str, Any]:
        """
        Project a context_package dict according to ComponentSelection.

        Returns a dict with only the requested component keys.
        """
        # Build resolution map once (used by tables and joins)
        resolution_map: Dict[str, str] = {}
        needs_resolution = (
            (components.tables is not None and components.tables.layer == "physical")
            or (components.joins is not None and components.joins.physical_only)
        )
        if needs_resolution:
            non_physical_ids = self._collect_non_physical_ids(context_package)
            if non_physical_ids:
                resolution_map = self._resolve_to_physical(non_physical_ids)

        projected: Dict[str, Any] = {}

        if components.tables is not None:
            projected["tables"] = self._project_tables(
                context_package.get("recommended_tables", []),
                components.tables,
                resolution_map,
            )

        if components.joins is not None:
            projected["joins"] = self._project_joins(
                context_package.get("join_paths", []),
                components.joins,
                resolution_map,
            )

        if components.glossary is not None:
            projected["glossary"] = self._project_glossary(
                context_package.get("semantic_mappings", []),
                components.glossary,
            )

        if components.metrics is not None:
            projected["metrics"] = self._project_metrics(
                context_package.get("metric_definitions", []),
                components.metrics,
            )

        if components.examples is True:
            projected["examples"] = context_package.get("example_queries", [])

        if components.subgraph is True:
            projected["subgraph"] = context_package.get("subgraph")

        # Provenance summary
        projected["provenance"] = self._build_provenance(
            context_package, projected, components
        )

        return projected

    # ------------------------------------------------------------------
    # Internal: collect non-physical IDs from context
    # ------------------------------------------------------------------

    def _collect_non_physical_ids(
        self, context_package: Dict[str, Any]
    ) -> Set[str]:
        """Collect all canonical_ids that are NOT bigquery: prefixed."""
        ids: Set[str] = set()

        for table in context_package.get("recommended_tables", []):
            cid = table.get("canonical_id", "")
            if cid and not cid.startswith(_BQ_PREFIX):
                ids.add(cid)

        for join_path in context_package.get("join_paths", []):
            for table_id in join_path.get("tables", []):
                if table_id and not table_id.startswith(_BQ_PREFIX):
                    ids.add(table_id)

        return ids

    # ------------------------------------------------------------------
    # Internal: SAME_AS resolution via single Cypher roundtrip
    # ------------------------------------------------------------------

    def _resolve_to_physical(
        self, non_physical_ids: Set[str]
    ) -> Dict[str, str]:
        """
        Resolve non-physical IDs to physical BigQuery IDs via SAME_AS links.

        Returns {non_physical_id: physical_bigquery_id} map.
        Uses a single Cypher query following SAME_AS bidirectionally.
        """
        if not self._storage or not non_physical_ids:
            return {}

        try:
            query = """
            MATCH (source:Entity)-[sa]-(target:Entity)
            WHERE source.id IN $source_ids
              AND type(sa) CONTAINS 'SAME_AS'
              AND target.type IN ['table', 'view']
              AND target.id STARTS WITH 'bigquery:'
            RETURN source.id AS source_id, target.id AS target_id
            """
            results = self._storage.query(
                query, {"source_ids": list(non_physical_ids)}
            )
            return {r["source_id"]: r["target_id"] for r in results if r.get("source_id") and r.get("target_id")}
        except Exception:
            logger.warning("SAME_AS resolution query failed, proceeding without resolution", exc_info=True)
            return {}

    # ------------------------------------------------------------------
    # Internal: table projection
    # ------------------------------------------------------------------

    def _project_tables(
        self,
        tables: List[Dict[str, Any]],
        selection: Any,  # TableSelection
        resolution_map: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """Project tables according to TableSelection."""
        if selection.layer == "all":
            return tables

        if selection.layer == "physical":
            return self._project_tables_physical(tables, selection, resolution_map)

        if selection.layer == "logical":
            return self._project_tables_logical(tables)

        return tables

    def _project_tables_physical(
        self,
        tables: List[Dict[str, Any]],
        selection: Any,
        resolution_map: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """Keep only physical (bigquery:) tables, resolving others via SAME_AS."""
        seen_fqns: Set[str] = set()
        result: List[Dict[str, Any]] = []

        for table in tables:
            cid = table.get("canonical_id", "")
            physical_id: Optional[str] = None
            resolved_from: Optional[str] = None

            if cid.startswith(_BQ_PREFIX):
                physical_id = cid
            elif cid in resolution_map:
                physical_id = resolution_map[cid]
                resolved_from = cid
            else:
                continue  # Cannot resolve to physical — skip

            # Decompose FQN
            fqn_parts = _decompose_fqn(physical_id)
            if not fqn_parts:
                continue  # Malformed FQN — skip

            fqn = fqn_parts["fqn"]

            # Deduplicate by physical FQN
            if fqn in seen_fqns:
                continue
            seen_fqns.add(fqn)

            projected_table: Dict[str, Any] = {
                **fqn_parts,
                "canonical_id": physical_id,
                "name": table.get("name", ""),
                "description": table.get("description"),
                "relevance_score": table.get("relevance_score", 0.0),
            }

            if resolved_from:
                projected_table["resolved_from"] = resolved_from

            if selection.include_columns:
                projected_table["columns"] = table.get("columns", [])
            else:
                projected_table["columns"] = []

            # Carry over optional fields
            for field in ("row_count", "quality_score", "discovery_source"):
                if field in table:
                    projected_table[field] = table[field]

            result.append(projected_table)

        return result

    def _project_tables_logical(
        self, tables: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Keep only logical-layer tables (dbt_model:, dataform:)."""
        logical_prefixes = ("dbt_model:", "dbt_source:", "dataform:")
        return [
            t for t in tables
            if any(t.get("canonical_id", "").startswith(p) for p in logical_prefixes)
        ]

    # ------------------------------------------------------------------
    # Internal: join projection
    # ------------------------------------------------------------------

    def _project_joins(
        self,
        join_paths: List[Dict[str, Any]],
        selection: Any,  # JoinSelection
        resolution_map: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """Project join paths according to JoinSelection."""
        if not selection.physical_only:
            return join_paths[:selection.max_paths]

        seen_pairs: Set[Tuple[str, str]] = set()
        result: List[Dict[str, Any]] = []

        for path in join_paths:
            tables = path.get("tables", [])
            if len(tables) < 2:
                continue

            # Resolve endpoints to physical
            left = self._to_physical(tables[0], resolution_map)
            right = self._to_physical(tables[-1], resolution_map)

            if not left or not right:
                continue  # Can't resolve both endpoints

            # Skip if both resolve to same table
            if left == right:
                continue

            # Deduplicate by sorted pair
            pair = tuple(sorted([left, right]))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            projected_path = dict(path)
            projected_path["tables"] = [left, right]

            # Track collapsed intermediates
            if len(tables) > 2:
                projected_path["collapsed_through"] = [
                    t for t in tables[1:-1]
                    if not t.startswith(_BQ_PREFIX)
                ]

            result.append(projected_path)

            if len(result) >= selection.max_paths:
                break

        return result

    def _to_physical(
        self, table_id: str, resolution_map: Dict[str, str]
    ) -> Optional[str]:
        """Resolve a table ID to physical, or return as-is if already physical."""
        if table_id.startswith(_BQ_PREFIX):
            return table_id
        return resolution_map.get(table_id)

    # ------------------------------------------------------------------
    # Internal: glossary projection
    # ------------------------------------------------------------------

    def _project_glossary(
        self,
        semantic_mappings: List[Dict[str, Any]],
        selection: Any,  # GlossarySelection
    ) -> List[Dict[str, Any]]:
        """Project glossary/semantic mappings according to GlossarySelection."""
        if not selection.grounded:
            return semantic_mappings

        # Only include mappings where the glossary term has sql_expression
        # or the mapping has column_references
        grounded: List[Dict[str, Any]] = []
        for mapping in semantic_mappings:
            glossary_term = mapping.get("glossary_term")
            has_sql = glossary_term and glossary_term.get("sql_expression")
            has_cols = bool(mapping.get("column_references"))
            if has_sql or has_cols:
                grounded.append(mapping)

        return grounded

    # ------------------------------------------------------------------
    # Internal: metric projection (Phase 1: pass-through)
    # ------------------------------------------------------------------

    def _project_metrics(
        self,
        metrics: List[Dict[str, Any]],
        selection: Any,  # MetricSelection
    ) -> List[Dict[str, Any]]:
        """Project metrics. Phase 1: pass-through. Phase 2: bind to physical tables."""
        return metrics

    # ------------------------------------------------------------------
    # Internal: provenance
    # ------------------------------------------------------------------

    def _build_provenance(
        self,
        context_package: Dict[str, Any],
        projected: Dict[str, Any],
        components: ComponentSelection,
    ) -> Dict[str, Any]:
        """Build provenance summary for the projection."""
        requested = []
        if components.tables is not None:
            requested.append("tables")
        if components.joins is not None:
            requested.append("joins")
        if components.glossary is not None:
            requested.append("glossary")
        if components.metrics is not None:
            requested.append("metrics")
        if components.examples is not None:
            requested.append("examples")
        if components.subgraph is not None:
            requested.append("subgraph")

        provenance: Dict[str, Any] = {
            "components_requested": requested,
        }

        # Table stats
        original_tables = len(context_package.get("recommended_tables", []))
        projected_tables = len(projected.get("tables", []))
        if "tables" in projected:
            provenance["tables_original"] = original_tables
            provenance["tables_projected"] = projected_tables

        # Join stats
        original_joins = len(context_package.get("join_paths", []))
        projected_joins = len(projected.get("joins", []))
        if "joins" in projected:
            provenance["join_paths_original"] = original_joins
            provenance["join_paths_projected"] = projected_joins

        return provenance


def _decompose_fqn(canonical_id: str) -> Optional[Dict[str, str]]:
    """
    Decompose a bigquery: canonical_id into FQN components.

    Returns dict with fqn, project_id, dataset_id, table_id, or None if malformed.
    """
    match = _FQN_RE.match(canonical_id)
    if not match:
        return None

    project = match.group("project")
    dataset = match.group("dataset")
    table = match.group("table")

    return {
        "fqn": f"{project}.{dataset}.{table}",
        "project_id": project,
        "dataset_id": dataset,
        "table_id": table,
    }
