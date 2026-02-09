"""
Exact ID Matcher.

Matches entities based on exact ID patterns extracted from canonical IDs
and properties. This is the highest confidence matcher.
"""

from typing import Optional, List, Set
from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class ExactIdMatcher(Matcher):
    """
    Match entities based on exact ID patterns.

    This matcher extracts various ID patterns from entities and checks
    for exact matches. When IDs match exactly, we have very high confidence
    that the entities represent the same asset.

    ID patterns extracted:
    - Fully qualified names (project.dataset.table)
    - Resource names (projects/x/datasets/y/tables/z)
    - Table names with dataset context
    - Custom identifiers from properties

    Attributes:
        confidence_on_match: Confidence score when IDs match (default: 0.99)
        id_properties: Property names to check for IDs

    Example:
        ```python
        matcher = ExactIdMatcher()
        result = await matcher.match(EntityPair(
            entity1={"canonical_id": "bigquery:proj.dataset.orders", ...},
            entity2={"canonical_id": "dbt:proj.dataset.orders", ...}
        ))
        # result.confidence = 0.99 (FQN match: proj.dataset.orders)
        ```
    """

    # Properties that may contain IDs
    DEFAULT_ID_PROPERTIES = [
        "fully_qualified_name",
        "fqn",
        "resource_name",
        "table_id",
        "unique_id",
        "ref",
    ]

    def __init__(
        self,
        confidence_on_match: float = 0.99,
        id_properties: Optional[List[str]] = None
    ):
        """
        Initialize the exact ID matcher.

        Args:
            confidence_on_match: Confidence score when IDs match exactly
            id_properties: Additional property names to check for IDs
        """
        self.confidence_on_match = confidence_on_match
        self.id_properties = id_properties or self.DEFAULT_ID_PROPERTIES

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare entities based on extracted ID patterns.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with high confidence if IDs match
        """
        # Extract IDs from both entities
        ids1 = self._extract_ids(pair.entity1)
        ids2 = self._extract_ids(pair.entity2)

        # Find matching IDs
        matching_ids = ids1.intersection(ids2)

        if matching_ids:
            # We have an exact ID match
            evidence = MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="exact_id_match",
                score=self.confidence_on_match,
                details=f"Exact ID match: {', '.join(sorted(matching_ids))}",
                raw_data={
                    "entity1_ids": list(ids1),
                    "entity2_ids": list(ids2),
                    "matching_ids": list(matching_ids),
                }
            )

            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=self.confidence_on_match,
                evidence=[evidence],
                metadata={"match_reason": "exact_id"}
            )

        # No match
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_id_match",
                score=0.0,
                details="No matching IDs found",
                raw_data={
                    "entity1_ids": list(ids1),
                    "entity2_ids": list(ids2),
                }
            )]
        )

    def _extract_ids(self, entity: dict) -> Set[str]:
        """
        Extract all possible IDs from an entity.

        Extracts:
        - Normalized FQN from canonical_id
        - Values from ID properties
        - Composite table identifiers

        Args:
            entity: Entity dictionary

        Returns:
            Set of normalized ID strings
        """
        ids: Set[str] = set()

        # Extract from canonical_id
        canonical_id = entity.get("canonical_id", entity.get("id", ""))
        if canonical_id:
            fqn = self._extract_fqn_from_canonical_id(canonical_id)
            if fqn:
                ids.add(fqn.lower())

        # Extract from properties
        properties = entity.get("properties", {})
        for prop in self.id_properties:
            value = entity.get(prop) or properties.get(prop)
            if value and isinstance(value, str):
                normalized = self._normalize_id(value)
                if normalized:
                    ids.add(normalized.lower())

        # Create composite table identifier
        table_id = self._create_table_identifier(entity)
        if table_id:
            ids.add(table_id.lower())

        return ids

    def _extract_fqn_from_canonical_id(self, canonical_id: str) -> Optional[str]:
        """
        Extract fully qualified name from canonical ID.

        Handles formats:
        - bigquery:project.dataset.table -> project.dataset.table
        - dbt:project.dataset.model -> project.dataset.model
        - dataplex:projects/p/... -> p.dataset.table (if extractable)

        Args:
            canonical_id: Canonical ID string

        Returns:
            Extracted FQN or None
        """
        if ":" in canonical_id:
            prefix, path = canonical_id.split(":", 1)

            # Handle resource path format
            if "/" in path:
                return self._extract_fqn_from_resource_path(path)

            # Handle dot-separated format
            return path

        return canonical_id

    def _extract_fqn_from_resource_path(self, path: str) -> Optional[str]:
        """
        Extract FQN from resource path format.

        Format: projects/project/datasets/dataset/tables/table

        Args:
            path: Resource path string

        Returns:
            Extracted FQN as project.dataset.table or None
        """
        parts = path.split("/")
        project = None
        dataset = None
        table = None

        for i, part in enumerate(parts):
            if part == "projects" and i + 1 < len(parts):
                project = parts[i + 1]
            elif part == "datasets" and i + 1 < len(parts):
                dataset = parts[i + 1]
            elif part == "tables" and i + 1 < len(parts):
                table = parts[i + 1]

        if project and dataset and table:
            return f"{project}.{dataset}.{table}"

        return None

    # Known entity-type prefixes used in canonical IDs / FQN properties
    ENTITY_TYPE_PREFIXES = frozenset({
        "bigquery", "dbt", "dataplex", "dataform",
        "dataplex_entry", "dbt_model", "dbt_source",
    })

    def _normalize_id(self, value: str) -> Optional[str]:
        """
        Normalize an ID value for comparison.

        Strips known entity-type prefixes (e.g. ``bigquery:X.Y.Z`` → ``X.Y.Z``)
        so that IDs from different systems can match.  Falls back to the
        BigQuery legacy format (``project:dataset.table`` → ``project.dataset.table``)
        only when the prefix is *not* a recognised entity type.

        Args:
            value: Raw ID value

        Returns:
            Normalized ID or None if invalid
        """
        if not value:
            return None

        if ":" in value:
            prefix, rest = value.split(":", 1)
            # Strip known entity-type prefixes
            if prefix.lower() in self.ENTITY_TYPE_PREFIXES:
                return rest.strip()
            # Handle BigQuery legacy format (project:dataset.table)
            if "." in rest:
                return f"{prefix}.{rest}"

        return value.strip()

    def _create_table_identifier(self, entity: dict) -> Optional[str]:
        """
        Create a composite table identifier from entity properties.

        Combines project, dataset, and table name into a standard format.

        Args:
            entity: Entity dictionary

        Returns:
            Composite identifier or None
        """
        properties = entity.get("properties", {})

        project = (
            entity.get("project_id") or
            properties.get("project_id") or
            properties.get("project")
        )
        dataset = (
            entity.get("dataset_id") or
            properties.get("dataset_id") or
            properties.get("dataset") or
            properties.get("schema")
        )
        name = entity.get("name")

        if project and dataset and name:
            return f"{project}.{dataset}.{name}"

        return None

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "ExactIdMatcher"
