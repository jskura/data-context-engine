"""
Column Overlap Matcher.

Matches table-like entities based on the overlap of their column sets.
This is particularly useful for matching tables across systems where
names might differ but columns remain similar.
"""

from typing import Set, Optional, List
from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class ColumnOverlapMatcher(Matcher):
    """
    Match entities based on column set overlap.

    Compares the columns of two table-like entities using Jaccard
    similarity (intersection over union). This is effective when:
    - Tables have different names but same structure
    - Tables are renamed during transformation
    - Source and target tables in ETL processes

    Attributes:
        threshold: Minimum Jaccard similarity for a match (0.0 to 1.0)
        min_columns: Minimum columns required for comparison
        normalize_names: Whether to normalize column names
        ignore_columns: Column names to ignore in comparison

    Example:
        ```python
        matcher = ColumnOverlapMatcher(threshold=0.7)
        result = await matcher.match(EntityPair(
            entity1={"columns": ["id", "name", "email", "created_at"], ...},
            entity2={"columns": ["id", "name", "email", "updated_at"], ...}
        ))
        # Jaccard = 3/5 = 0.6, below threshold -> no match
        ```
    """

    # Common metadata columns to ignore by default
    # These are stored WITHOUT underscore prefixes since _normalize_column strips them
    DEFAULT_IGNORE_COLUMNS = {
        "metadata",
        "ingested_at",
        "loaded_at",
        "etl_timestamp",
        "partition_date",
        "partition_time",
        "file_name",
        "row_number",
        "hevo_id",
        "hevo__ingested_at",
    }

    def __init__(
        self,
        threshold: float = 0.7,
        min_columns: int = 3,
        normalize_names: bool = True,
        ignore_columns: Optional[Set[str]] = None
    ):
        """
        Initialize the column overlap matcher.

        Args:
            threshold: Minimum Jaccard similarity for a match
            min_columns: Minimum columns required to attempt matching
            normalize_names: Whether to normalize column names
            ignore_columns: Column names to ignore (None = use defaults)
        """
        self.threshold = threshold
        self.min_columns = min_columns
        self.normalize_names = normalize_names
        self.ignore_columns = ignore_columns if ignore_columns is not None \
            else self.DEFAULT_IGNORE_COLUMNS

    def can_match(self, pair: EntityPair) -> bool:
        """
        Check if entities have columns to compare.

        Args:
            pair: Entity pair to check

        Returns:
            True if both entities have column information
        """
        cols1 = self._get_columns(pair.entity1)
        cols2 = self._get_columns(pair.entity2)

        return (
            len(cols1) >= self.min_columns and
            len(cols2) >= self.min_columns
        )

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare entities based on column overlap.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with Jaccard similarity as confidence
        """
        # Extract columns
        cols1 = self._get_columns(pair.entity1)
        cols2 = self._get_columns(pair.entity2)

        # Check minimum column requirement
        if len(cols1) < self.min_columns or len(cols2) < self.min_columns:
            return self._no_match(
                pair,
                f"Insufficient columns (need {self.min_columns}, "
                f"got {len(cols1)} and {len(cols2)})"
            )

        # Normalize column names
        if self.normalize_names:
            cols1 = {self._normalize_column(c) for c in cols1}
            cols2 = {self._normalize_column(c) for c in cols2}

        # Filter out ignored columns
        cols1 = {c for c in cols1 if c.lower() not in self.ignore_columns}
        cols2 = {c for c in cols2 if c.lower() not in self.ignore_columns}

        # Compute Jaccard similarity
        intersection = cols1.intersection(cols2)
        union = cols1.union(cols2)

        if not union:
            return self._no_match(pair, "No columns after filtering")

        jaccard = len(intersection) / len(union)

        if jaccard >= self.threshold:
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=jaccard,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="column_jaccard",
                    score=jaccard,
                    details=f"Column overlap: {len(intersection)}/{len(union)} "
                           f"({jaccard:.0%})",
                    raw_data={
                        "entity1_columns": sorted(cols1),
                        "entity2_columns": sorted(cols2),
                        "matching_columns": sorted(intersection),
                        "jaccard_similarity": jaccard,
                    }
                )],
                metadata={
                    "match_reason": "column_overlap",
                    "matching_columns": list(intersection),
                }
            )

        return self._no_match(
            pair,
            f"Column overlap ({jaccard:.0%}) below threshold ({self.threshold:.0%})"
        )

    def _get_columns(self, entity: dict) -> Set[str]:
        """
        Extract column names from an entity.

        Looks for columns in multiple locations:
        - entity["columns"] as list of names or dicts with "name" key
        - entity["properties"]["columns"]
        - entity["schema"]["columns"]

        Args:
            entity: Entity dictionary

        Returns:
            Set of column names
        """
        columns: Set[str] = set()

        # Try direct columns
        cols = entity.get("columns")
        if cols:
            columns.update(self._extract_column_names(cols))

        # Try properties.columns
        props = entity.get("properties", {})
        if "columns" in props:
            columns.update(self._extract_column_names(props["columns"]))

        # Try schema.columns
        schema = props.get("schema", {})
        if isinstance(schema, dict) and "columns" in schema:
            columns.update(self._extract_column_names(schema["columns"]))

        # Try fields (for views or models)
        fields = props.get("fields")
        if fields:
            columns.update(self._extract_column_names(fields))

        return columns

    def _extract_column_names(self, columns) -> Set[str]:
        """
        Extract column names from various formats.

        Handles:
        - List of strings: ["col1", "col2"]
        - List of dicts: [{"name": "col1"}, {"name": "col2"}]
        - Dict mapping: {"col1": {...}, "col2": {...}}

        Args:
            columns: Column data in various formats

        Returns:
            Set of column names
        """
        names: Set[str] = set()

        if isinstance(columns, list):
            for col in columns:
                if isinstance(col, str):
                    names.add(col)
                elif isinstance(col, dict):
                    name = col.get("name") or col.get("column_name")
                    if name:
                        names.add(name)

        elif isinstance(columns, dict):
            # Column name -> details mapping
            names.update(columns.keys())

        return names

    def _normalize_column(self, name: str) -> str:
        """
        Normalize a column name for comparison.

        Steps:
        1. Lowercase
        2. Strip underscores from ends
        3. Remove common prefixes (c_, col_)

        Args:
            name: Original column name

        Returns:
            Normalized column name
        """
        normalized = name.lower().strip("_")

        # Remove common column prefixes
        for prefix in ["c_", "col_", "f_", "dim_", "fk_", "pk_"]:
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                break

        return normalized

    def _no_match(self, pair: EntityPair, reason: str) -> MatchResult:
        """Create a no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_match",
                score=0.0,
                details=reason,
                raw_data={}
            )]
        )

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "ColumnOverlapMatcher"
